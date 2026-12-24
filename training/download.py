"""Save flash positions for sampled days. Raw files are parsed in memory and not kept.

Split is by date, so the test period is strictly later than anything used to fit or tune.
"""
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parents[1]))
from strikecast.glm import GlmClient

OUT = Path("data/days")


def every(start, end, step):
    while start <= end:
        yield start
        start += timedelta(days=step)


SPLITS = {
    "train": list(every(date(2025, 4, 10), date(2026, 3, 31), 8)),
    "val": list(every(date(2026, 4, 5), date(2026, 6, 25), 9)),
    "test": list(every(date(2026, 7, 2), date(2026, 12, 21), 10)),
}


def hour_of(args):
    d, h = args
    c = GlmClient(workers=16)
    t = int(datetime(d.year, d.month, d.day, h, tzinfo=UTC).timestamp())
    g = c.fetch_many(c.list_between(t, t + 3600))
    return (
        np.array([x.start for x in g], np.int64),
        np.concatenate([np.full(len(x.lat), x.start, np.int64) for x in g] or [np.array([], np.int64)]),
        np.concatenate([x.lat for x in g] or [np.array([], np.float32)]),
        np.concatenate([x.lon for x in g] or [np.array([], np.float32)]),
    )


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(6) as pool:
        for split, days in SPLITS.items():
            for d in days:
                path = OUT / f"{split}_{d}.npz"
                if path.exists():
                    continue
                parts = list(pool.map(hour_of, [(d, h) for h in range(24)]))
                files, t, lat, lon = (np.concatenate(p) for p in zip(*parts))
                np.savez(path, files=files, t=t, lat=lat, lon=lon)
                print(path.name, "files", len(files), "flashes", len(t), flush=True)
