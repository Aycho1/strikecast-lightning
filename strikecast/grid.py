"""The forecast grid and the model's input features. Training and serving both use this file."""
from __future__ import annotations

import numpy as np

CELL = 0.25  # degrees, about 28 km north to south
LAT_MAX, LON_MIN = 56.0, -132.0  # north-west corner
SIZE = 448  # 448 x 448 cells: 56N to 56S, 132W to 20W
BIN = 300  # seconds per input step
BINS = 12  # one hour of history
LEADS = ((0, 1800), (1800, 3600))  # forecast windows after the issue time, in seconds
CHANNELS = BINS + 5


def cells(lat: np.ndarray, lon: np.ndarray) -> np.ndarray:
    """Flat cell index for each point, with -1 for points outside the grid."""
    r = np.floor((LAT_MAX - lat) / CELL).astype(np.int64)
    c = np.floor((lon - LON_MIN) / CELL).astype(np.int64)
    ok = (r >= 0) & (r < SIZE) & (c >= 0) & (c < SIZE)
    return np.where(ok, r * SIZE + c, -1)


def count(cell_index: np.ndarray) -> np.ndarray:
    inside = cell_index[cell_index >= 0]
    return np.bincount(inside, minlength=SIZE * SIZE).reshape(SIZE, SIZE).astype(np.float32)


_lat = LAT_MAX - CELL * (np.arange(SIZE) + 0.5)
_lon = LON_MIN + CELL * (np.arange(SIZE) + 0.5)


def context(issue: int) -> np.ndarray:
    """Local solar time, season and latitude, which drive where storms start."""
    hour = (issue % 86400) / 3600 + _lon / 15
    day = 2 * np.pi * ((issue / 86400) % 365.25) / 365.25
    lat = np.repeat(_lat[:, None], SIZE, 1) / 56
    return np.stack(
        [
            np.repeat(np.sin(2 * np.pi * hour / 24)[None], SIZE, 0),
            np.repeat(np.cos(2 * np.pi * hour / 24)[None], SIZE, 0),
            lat,
            lat * np.cos(day),
            np.abs(lat) * np.sin(day),
        ]
    ).astype(np.float32)


def features(history: np.ndarray, issue: int) -> np.ndarray:
    """history: (BINS, SIZE, SIZE) flash counts, oldest first, ending at the issue time."""
    return np.concatenate([np.log1p(history), context(issue)]).astype(np.float32)
