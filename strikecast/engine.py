"""Rolling state: recent flashes in, forecasts out, and a score for every forecast that comes due."""
from __future__ import annotations

import json
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import onnxruntime as ort

from . import baseline, grid
from .glm import Granule

ort.disable_telemetry_events()  # recent wheels report usage to Microsoft by default

FILE_SECONDS = 20
KEEP = 3 * 3600  # seconds of flashes held in memory
MIN_COVERAGE = 0.95  # refuse to forecast or score with more missing data than this allows


@dataclass
class Forecast:
    issue: int
    prob: np.ndarray  # (leads, SIZE, SIZE)
    simple: np.ndarray  # baseline probabilities, same shape
    issued_at: float
    replayed: bool  # made after the fact from archived data at start-up
    scores: list = field(default_factory=lambda: [None] * len(grid.LEADS))


class Model:
    def __init__(self, folder: Path):
        self.meta = json.loads((folder / "meta.json").read_text())
        self.table = np.array(self.meta["baseline_table"], dtype=np.float32)
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 1
        self.session = ort.InferenceSession(
            str(folder / "model.onnx"), opts, providers=["CPUExecutionProvider"]
        )

    def predict(self, history: np.ndarray, issue: int) -> np.ndarray:
        x = grid.features(history, issue)[None]
        return self.session.run(None, {"x": x})[0][0]


class Engine:
    def __init__(self, model: Model, ledger=None):
        self.model = model
        self.ledger = ledger
        self.granules: OrderedDict[int, np.ndarray] = OrderedDict()  # start -> cell indexes
        self.forecasts: OrderedDict[int, Forecast] = OrderedDict()

    # data in -----------------------------------------------------------------------------
    def add(self, g: Granule) -> bool:
        if g.start in self.granules:
            return False
        self.granules[g.start] = grid.cells(g.lat, g.lon).astype(np.int32)
        newest = max(self.granules)
        for k in [k for k in self.granules if k < newest - KEEP]:
            del self.granules[k]
        for k in [k for k in self.forecasts if k < newest - KEEP]:
            del self.forecasts[k]
        return True

    def window(self, start: int, end: int) -> tuple[np.ndarray, float]:
        """Flash counts in [start, end) and the share of its files that arrived."""
        got = [self.granules[t] for t in range(start, end, FILE_SECONDS) if t in self.granules]
        expected = (end - start) // FILE_SECONDS
        cells = np.concatenate(got) if got else np.empty(0, np.int32)
        return grid.count(cells), len(got) / expected

    # forecasts out -----------------------------------------------------------------------
    def issue(self, t: int, replayed: bool = False) -> Forecast | None:
        """Forecast from issue time t using only data before t."""
        if t % grid.BIN:
            raise ValueError("issue times fall on 5 minute marks")
        if t in self.forecasts:
            return self.forecasts[t]
        bins = [self.window(s, s + grid.BIN) for s in range(t - grid.BINS * grid.BIN, t, grid.BIN)]
        if np.mean([c for _, c in bins]) < MIN_COVERAGE:
            return None
        history = np.stack([b for b, _ in bins])
        f = Forecast(
            t,
            self.model.predict(history, t),
            baseline.predict(history, self.model.table),
            time.time(),
            replayed,
        )
        self.forecasts[t] = f
        return f

    def observed(self, f: Forecast, lead: int) -> np.ndarray | None:
        a, b = grid.LEADS[lead]
        counts, coverage = self.window(f.issue + a, f.issue + b)
        return counts > 0 if coverage >= MIN_COVERAGE else None

    def score_due(self) -> list[dict]:
        """Score every forecast window that has fully arrived. Each is scored once."""
        if not self.granules:
            return []
        now = max(self.granules) + FILE_SECONDS
        done = []
        for f in self.forecasts.values():
            for lead, (_, end) in enumerate(grid.LEADS):
                if f.scores[lead] is not None or f.issue + end > now:
                    continue
                y = self.observed(f, lead)
                if y is None:
                    continue
                row = score(f.prob[lead], f.simple[lead], y, self.model.meta["threshold"][lead])
                row |= {"issue": f.issue, "lead": lead, "replayed": f.replayed}
                f.scores[lead] = row
                done.append(row)
                if self.ledger:
                    self.ledger.add(row)
        return done


def score(p: np.ndarray, simple: np.ndarray, y: np.ndarray, threshold: float) -> dict:
    said = p >= threshold
    edges = np.array([0.1, 0.3, 0.5, 0.7])
    b = np.digitize(p, edges).ravel()
    n = len(edges) + 1
    return {
        "sq_error": float(((p - y) ** 2).sum()),
        "sq_error_simple": float(((simple - y) ** 2).sum()),
        "hits": int((said & y).sum()),
        "misses": int((~said & y).sum()),
        "false_alarms": int((said & ~y).sum()),
        "bin_n": np.bincount(b, minlength=n).tolist(),
        "bin_p": np.bincount(b, p.ravel(), n).round(3).tolist(),
        "bin_y": np.bincount(b, y.ravel(), n).astype(int).tolist(),
    }
