import json
import time
from datetime import UTC, datetime

import numpy as np
import pytest
from fastapi.testclient import TestClient

from strikecast import baseline, grid
from strikecast.app import Service, create_app
from strikecast.engine import Engine, score
from strikecast.glm import Granule, key_start, parse
from strikecast.ledger import Ledger, summarise

T0 = 1_780_000_200  # a 5 minute mark
KEY = "GLM-L2-LCFA/2026/358/19/OR_GLM-L2-LCFA_G19_s20263581917000_e20263581917200_c20263581917216.nc"


class FakeModel:
    """Forecasts 0.8 wherever there was lightning in the last hour. Records what it was shown."""

    def __init__(self):
        n = int(np.prod(baseline.SHAPE))
        self.meta = {"threshold": [0.4, 0.4], "test": {}}
        self.table = np.full((2, n), 0.1, np.float32)
        self.seen = []

    def predict(self, history, issue):
        self.seen.append(history.copy())
        return np.repeat((history.sum(0) > 0)[None] * 0.8, 2, 0).astype(np.float32)


def granule(t, lat=(10.1,), lon=(-70.1,)):
    return Granule(t, np.array(lat, np.float32), np.array(lon, np.float32))


def fill(engine, start, end, **kw):
    for t in range(start, end, 20):
        engine.add(granule(t, **kw))


def test_start_time_comes_from_the_file_name():
    expected = datetime(2026, 12, 24, 19, 17, 0, tzinfo=UTC).timestamp()
    assert key_start(KEY) == expected
    with pytest.raises(ValueError):
        key_start("something-else.nc")


def test_corrupt_file_raises_oserror_which_the_client_treats_as_a_gap():
    with pytest.raises(OSError):
        parse(b"not a netcdf file", 0)


def test_cells_at_corners_and_outside():
    lat = np.array([55.99, -55.99, 56.5, 0, 0])
    lon = np.array([-131.99, -20.01, -100, -132.5, -19.9])
    assert grid.cells(lat, lon).tolist() == [0, grid.SIZE**2 - 1, -1, -1, -1]


def test_box_sum_matches_direct_sum():
    a = np.random.default_rng(0).integers(0, 3, (9, 9))
    got = baseline.box_sum(a, 2)
    assert got[4, 4] == a[2:7, 2:7].sum()
    assert got[0, 0] == a[:3, :3].sum()


def test_forecast_never_sees_data_from_its_own_future():
    e = Engine(FakeModel())
    fill(e, T0 - 3600, T0)
    fill(e, T0, T0 + 600, lat=(-30.0,), lon=(-60.0,))
    e.issue(T0)
    future_cell = np.unravel_index(grid.cells(np.array([-30.0]), np.array([-60.0]))[0], (grid.SIZE,) * 2)
    shown = e.model.seen[0]
    assert shown.sum() == 180
    assert shown[:, *future_cell].sum() == 0


def test_no_forecast_when_too_much_data_is_missing():
    e = Engine(FakeModel())
    fill(e, T0 - 3000, T0)
    assert e.issue(T0) is None


def test_each_window_is_scored_once_and_only_when_complete():
    ledger = Ledger()
    e = Engine(FakeModel(), ledger)
    fill(e, T0 - 3600, T0)
    e.issue(T0)
    fill(e, T0, T0 + 1780)
    assert e.score_due() == []
    fill(e, T0 + 1780, T0 + 1800)
    rows = e.score_due()
    assert [r["lead"] for r in rows] == [0]
    assert (rows[0]["hits"], rows[0]["misses"], rows[0]["false_alarms"]) == (1, 0, 0)
    assert e.score_due() == []
    assert summarise(ledger.rows(0, 0))["forecasts"] == 1


def test_duplicate_files_do_not_double_count():
    e = Engine(FakeModel())
    assert e.add(granule(T0)) and not e.add(granule(T0))
    assert e.window(T0, T0 + 20)[0].sum() == 1


def test_score_numbers():
    p = np.array([[0.9, 0.2], [0.6, 0.0]])
    y = np.array([[True, True], [False, False]])
    s = score(p, np.zeros((2, 2)), y, 0.5)
    assert s["sq_error"] == pytest.approx(0.01 + 0.64 + 0.36)
    assert s["sq_error_simple"] == 2
    assert (s["hits"], s["misses"], s["false_alarms"]) == (1, 1, 1)
    assert sum(s["bin_n"]) == 4


class FakeClient:
    """An archive with one steady storm. Listing honours the time range, like the real bucket."""

    def list_between(self, start, end):
        return list(range(-(-start // 20) * 20, end - 20, 20))

    def fetch_many(self, keys):
        return [granule(k) for k in keys]


@pytest.fixture
def service(monkeypatch, tmp_path):
    monkeypatch.setattr("strikecast.app.Model", lambda _: FakeModel())
    monkeypatch.setattr("strikecast.app.key_start", lambda k: k)
    return Service(tmp_path, client=FakeClient(), replay_hours=1, poll_seconds=0.2)


def wait(check, seconds=20):
    end = time.time() + seconds
    while time.time() < end:
        if check():
            return
        time.sleep(0.05)
    raise AssertionError("timed out")


def test_api_from_start_up_to_scored_forecasts(service, tmp_path):
    with TestClient(create_app(service, tmp_path / "none")) as c:
        wait(lambda: (c.get("/api/now").json()["scores"]["leads"][0] or {}).get("forecasts", 0) > 3)
        now = c.get("/api/now").json()
        assert now["phase"] == "live" and now["forecast"]["leads"][0]["percent"] == [80]
        assert c.get("/healthz").json()["ok"]
        assert c.get("/api/point?lat=10.1&lon=-70.1").json()["probability"][0] == pytest.approx(0.8)
        assert c.get("/api/point?lat=10.1&lon=50").status_code == 404
        assert c.get("/api/point?lat=999&lon=0").status_code == 422
        check = c.get("/api/check").json()
        assert len(check["hit"]) == 1 and not check["missed"] and not check["false_alarm"]


def test_slow_listener_is_dropped_not_buffered_forever(service):
    import asyncio

    async def go():
        q = asyncio.Queue(maxsize=1)
        q.dead = False
        service.hub.queues.add(q)
        service.hub._send("a")
        service.hub._send("b")
        assert q.dead and q not in service.hub.queues

    asyncio.run(go())


def test_payload_is_plain_json(service):
    service.ingest([granule(T0 - 3600 + i * 20) for i in range(180)], live=False)
    service.advance(live=False)
    json.dumps(service.forecast_payload())
