"""Turn saved flash positions into (history, label) pairs at any issue time."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parents[1]))
from strikecast import grid

FILES_PER_BIN = grid.BIN // 20


class Day:
    """One day as sparse 5 minute count maps."""

    def __init__(self, path):
        z = np.load(path)
        self.midnight = int(z["files"][0] // 86400 * 86400)
        self.name = Path(path).stem
        t = (z["t"] - self.midnight) // grid.BIN
        idx = grid.cells(z["lat"], z["lon"])
        ok = idx >= 0
        t, idx = t[ok], idx[ok]
        order = np.argsort(t, kind="stable")
        t, self.idx = t[order], idx[order].astype(np.int32)
        self.edges = np.searchsorted(t, np.arange(289))
        self.covered = np.bincount((z["files"] - self.midnight) // grid.BIN, minlength=288)

    def bin(self, b):
        return grid.count(self.idx[self.edges[b] : self.edges[b + 1]])

    def issues(self, step=1):
        """Bins b such that the hour before and the hour after b are inside the day and complete."""
        out = []
        for b in range(grid.BINS, 288 - grid.BINS + 1, step):
            if self.covered[b - grid.BINS : b + grid.BINS].min() >= FILES_PER_BIN - 1:
                out.append(b)
        return out

    def sample(self, b):
        hist = np.stack([self.bin(i) for i in range(b - grid.BINS, b)])
        y = np.stack(
            [
                grid.count(self.idx[self.edges[b + a // grid.BIN] : self.edges[b + e // grid.BIN]]) > 0
                for a, e in grid.LEADS
            ]
        )
        return hist, self.midnight + b * grid.BIN, y


def load(split):
    return [Day(p) for p in sorted(Path("data/days").glob(f"{split}_*.npz"))]
