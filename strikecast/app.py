"""HTTP API, live event stream and the background worker that follows the satellite feed."""
from __future__ import annotations

import asyncio
import json
import logging
import os
import threading
import time
from collections import deque
from contextlib import asynccontextmanager
from pathlib import Path

import numpy as np
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles

from . import grid
from .engine import FILE_SECONDS, Engine, Model
from .glm import GlmClient, Granule, key_start
from .ledger import Ledger, summarise

log = logging.getLogger("strikecast")
ROOT = Path(__file__).parents[1]
SHOW = 0.03  # probabilities below this are not sent to the browser
MAX_LISTENERS = 200


def pack_points(g: Granule) -> list[float]:
    ok = grid.cells(g.lat, g.lon) >= 0
    return np.stack([g.lat[ok], g.lon[ok]], 1).round(2).ravel().astype(float).round(2).tolist()


class Hub:
    """Fan-out of events to connected browsers. A browser that stops reading is dropped."""

    def __init__(self):
        self.queues: set[asyncio.Queue] = set()
        self.loop: asyncio.AbstractEventLoop | None = None

    def publish(self, event: str, data) -> None:
        if self.loop:
            message = f"event: {event}\ndata: {json.dumps(data, separators=(',', ':'))}\n\n"
            self.loop.call_soon_threadsafe(self._send, message)

    def _send(self, message: str) -> None:
        for q in list(self.queues):
            try:
                q.put_nowait(message)
            except asyncio.QueueFull:
                self.queues.discard(q)
                q.dead = True


class Service:
    def __init__(self, model_dir: Path, db: str = ":memory:", client: GlmClient | None = None,
                 replay_hours: float = 2, poll_seconds: float = 4):  # fmt: skip
        self.client = client or GlmClient()
        self.ledger = Ledger(db)
        self.engine = Engine(Model(model_dir), self.ledger)
        self.replay_hours, self.poll_seconds = replay_hours, poll_seconds
        self.hub = Hub()
        self.lock = threading.RLock()
        self.recent: deque[tuple[int, list[float]]] = deque(maxlen=45)  # 15 minutes
        self.latest: int | None = None
        self.delay: float | None = None
        self.last_ok: float | None = None
        self.phase = "starting"
        self.stop = threading.Event()

    # worker ------------------------------------------------------------------------------
    def ingest(self, granules: list[Granule], live: bool) -> None:
        for g in sorted(granules, key=lambda g: g.start):
            with self.lock:
                if not self.engine.add(g):
                    continue
                points = pack_points(g)
                self.recent.append((g.start, points))
            if live:
                self.delay = time.time() - (g.start + FILE_SECONDS)
                self.hub.publish("flashes", {"start": g.start, "points": points})
        self.last_ok = time.time()

    def advance(self, live: bool) -> None:
        """Issue the newest forecast whose data has arrived, then score what has come due."""
        with self.lock:
            if not self.engine.granules:
                return
            t = (max(self.engine.granules) + FILE_SECONDS) // grid.BIN * grid.BIN
            fresh = t not in self.engine.forecasts
            f = self.engine.issue(t, replayed=not live) if fresh else None
            if f:
                self.latest = t
            scored = self.engine.score_due()
        if f and live:
            self.hub.publish("forecast", self.forecast_payload())
        if scored and live:
            self.hub.publish("scores", self.score_payload())

    def backfill(self) -> None:
        """Rebuild recent state from the archive, newest hour first so a forecast is up quickly."""
        now = int(time.time())
        self.phase = "loading"
        hour = self.client.list_between(now - 3900, now)
        self.ingest(self.client.fetch_many(hour), live=False)
        self.advance(live=True)
        self.phase = "live"

    def replay(self) -> None:
        """Re-run past issue times in order. Each uses only data from before its issue time."""
        with self.lock:
            end = min(self.engine.granules)
        start = end - int(self.replay_hours * 3600)
        for a in range(start, end, 1200):
            if self.stop.is_set():
                return
            got = self.client.fetch_many(self.client.list_between(a, min(a + 1200, end)))
            with self.lock:
                for g in got:
                    self.engine.add(g)
        with self.lock:
            first = min(self.engine.granules) + grid.BINS * grid.BIN
        for t in range(-(-first // grid.BIN) * grid.BIN, self.latest or 0, grid.BIN):
            if self.stop.is_set():
                return
            with self.lock:
                self.engine.issue(t, replayed=True)
                self.engine.score_due()
        self.hub.publish("scores", self.score_payload())

    def follow(self) -> None:
        after = None
        while not self.stop.is_set():
            try:
                now = int(time.time())
                with self.lock:
                    newest = max(self.engine.granules, default=now - 3900)
                # look back two minutes too: files sometimes land out of order
                keys = [k for k in self.client.list_between(newest - 120, now)
                        if key_start(k) not in self.engine.granules]  # fmt: skip
                if keys:
                    self.ingest(self.client.fetch_many(keys), live=True)
                    self.advance(live=True)
                else:
                    self.last_ok = time.time()
                after = None
            except Exception as e:  # noqa: BLE001 - keep following the feed through any one failure
                log.warning("feed error: %s", e)
                after = 15
            self.stop.wait(after or self.poll_seconds)

    def run(self) -> None:
        while not self.stop.is_set():
            try:
                self.backfill()
                break
            except Exception as e:  # noqa: BLE001 - the worker must outlive any one failure
                log.warning("start-up failed, retrying: %s", e)
                self.stop.wait(10)
        threading.Thread(target=self._replay_safely, daemon=True).start()
        self.follow()

    def _replay_safely(self) -> None:
        try:
            self.replay()
        except Exception as e:  # noqa: BLE001 - the worker must outlive any one failure
            log.warning("replay failed: %s", e)

    # payloads ----------------------------------------------------------------------------
    def forecast_payload(self) -> dict | None:
        with self.lock:
            f = self.engine.forecasts.get(self.latest)
        if not f:
            return None
        leads = []
        for lead, (a, b) in enumerate(grid.LEADS):
            p = f.prob[lead].ravel()
            i = np.flatnonzero(p >= SHOW)
            leads.append({"from": f.issue + a, "to": f.issue + b, "cells": i.tolist(),
                          "percent": (p[i] * 100).round().astype(int).tolist(),
                          "likely": int((p >= 0.5).sum())})  # fmt: skip
        return {"issue": f.issue, "issued_at": f.issued_at, "leads": leads}

    def check_payload(self) -> dict | None:
        """The newest forecast whose first half hour is over, cell by cell against what happened."""
        with self.lock:
            due = [f for f in self.engine.forecasts.values() if f.scores[0]]
            if not due:
                return None
            f = max(due, key=lambda f: f.issue)
            y = self.engine.observed(f, 0)
        if y is None:
            return None
        said = f.prob[0] >= self.engine.model.meta["threshold"][0]
        a, b = grid.LEADS[0]
        return {"issue": f.issue, "from": f.issue + a, "to": f.issue + b, "replayed": f.replayed,
                "hit": np.flatnonzero(said & y).tolist(),
                "missed": np.flatnonzero(~said & y).tolist(),
                "false_alarm": np.flatnonzero(said & ~y).tolist()}  # fmt: skip

    def score_payload(self) -> dict:
        since = int(time.time()) - 7 * 86400
        return {
            "leads": [summarise(self.ledger.rows(i, since)) for i in range(len(grid.LEADS))],
            "threshold": self.engine.model.meta["threshold"],
        }


def create_app(service: Service | None = None, static: Path = ROOT / "web/dist") -> FastAPI:
    svc = service or Service(
        Path(os.environ.get("STRIKECAST_MODEL", ROOT / "model")),
        os.environ.get("STRIKECAST_DB", ":memory:"),
        replay_hours=float(os.environ.get("STRIKECAST_REPLAY_HOURS", "2")),
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        svc.hub.loop = asyncio.get_running_loop()
        threading.Thread(target=svc.run, daemon=True).start()
        yield
        svc.stop.set()

    app = FastAPI(title="Strikecast", lifespan=lifespan)
    app.add_middleware(GZipMiddleware, minimum_size=2000, compresslevel=5)
    app.state.service = svc

    @app.get("/healthz")
    def health():
        age = time.time() - svc.last_ok if svc.last_ok else None
        ok = svc.phase != "live" or (age is not None and age < 180)
        return {"ok": ok, "phase": svc.phase, "seconds_since_feed": age, "feed_delay": svc.delay}

    @app.get("/api/now")
    def now():
        with svc.lock:
            recent = [{"start": s, "points": p} for s, p in sorted(svc.recent)]
        return {"phase": svc.phase, "forecast": svc.forecast_payload(), "scores": svc.score_payload(),
                "flashes": recent, "test": svc.engine.model.meta["test"]}  # fmt: skip

    @app.get("/api/check")
    def check():
        return svc.check_payload()

    @app.get("/api/point")
    def point(lat: float = Query(ge=-90, le=90), lon: float = Query(ge=-180, le=180)):
        i = int(grid.cells(np.array([lat]), np.array([lon]))[0])
        if i < 0:
            raise HTTPException(404, "This place is outside the satellite's forecast area.")
        with svc.lock:
            f = svc.engine.forecasts.get(svc.latest)
            if not f:
                raise HTTPException(503, "The first forecast is still loading.")
            counts, _ = svc.engine.window(f.issue - 3600, f.issue)
        r, c = divmod(i, grid.SIZE)
        near = counts[max(r - 2, 0) : r + 3, max(c - 2, 0) : c + 3].sum()
        return {"issue": f.issue, "probability": [round(float(p[r, c]), 4) for p in f.prob],
                "flashes_last_hour": int(counts[r, c]), "flashes_nearby": int(near)}  # fmt: skip

    @app.get("/api/stream")
    async def stream():
        if len(svc.hub.queues) >= MAX_LISTENERS:
            raise HTTPException(503, "Too many live viewers right now.")
        q: asyncio.Queue = asyncio.Queue(maxsize=50)
        q.dead = False
        svc.hub.queues.add(q)

        async def events():
            try:
                yield "retry: 3000\n\n"
                while not q.dead:
                    try:
                        yield await asyncio.wait_for(q.get(), 15)
                    except TimeoutError:
                        yield ": still here\n\n"
            finally:
                svc.hub.queues.discard(q)

        return StreamingResponse(events(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})  # fmt: skip

    if static.exists():
        app.mount("/", StaticFiles(directory=static, html=True))
    return app
