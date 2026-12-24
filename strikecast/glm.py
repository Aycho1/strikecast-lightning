"""Read GOES-19 Geostationary Lightning Mapper files from NOAA's public bucket.

One file covers 20 seconds and appears roughly 15 to 30 seconds after its window ends.
"""
from __future__ import annotations

import io
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import h5py
import numpy as np
import requests

BUCKET = "https://noaa-goes19.s3.amazonaws.com"
PRODUCT = "GLM-L2-LCFA"
_START = re.compile(r"_s(\d{4})(\d{3})(\d{2})(\d{2})(\d{2})\d_")
_KEY = re.compile(r"<Key>([^<]+\.nc)</Key>")


@dataclass(frozen=True)
class Granule:
    """The flashes in one 20 second file. `start` is unix seconds."""

    start: int
    lat: np.ndarray
    lon: np.ndarray


def key_start(key: str) -> int:
    """Unix start time encoded in a file name such as OR_GLM-L2-LCFA_G19_s20263581917000_e..."""
    m = _START.search(key)
    if not m:
        raise ValueError(f"not a GLM file name: {key}")
    year, doy, hh, mm, ss = map(int, m.groups())
    t = datetime(year, 1, 1, hh, mm, ss, tzinfo=UTC) + timedelta(days=doy - 1)
    return int(t.timestamp())


def parse(content: bytes, start: int) -> Granule:
    with h5py.File(io.BytesIO(content), "r") as f:
        lat = np.asarray(f["flash_lat"][:], dtype=np.float32)
        lon = np.asarray(f["flash_lon"][:], dtype=np.float32)
        good = np.asarray(f["flash_quality_flag"][:]) == 0
    good &= np.isfinite(lat) & np.isfinite(lon)
    return Granule(start, lat[good], lon[good])


class GlmClient:
    def __init__(self, workers: int = 16, timeout: float = 20):
        self.timeout = timeout
        self.workers = workers
        self.http = requests.Session()
        self.http.mount(
            "https://", requests.adapters.HTTPAdapter(pool_maxsize=workers, max_retries=3)
        )

    def list_hour(self, hour: datetime, after: str | None = None) -> list[str]:
        prefix = f"{PRODUCT}/{hour:%Y/%j/%H}/"
        params = {"list-type": "2", "prefix": prefix}
        if after and after.startswith(prefix):
            params["start-after"] = after
        r = self.http.get(BUCKET, params=params, timeout=self.timeout)
        r.raise_for_status()
        return _KEY.findall(r.text)

    def list_between(self, start: int, end: int) -> list[str]:
        """Keys whose window starts in [start, end)."""
        keys: list[str] = []
        t = start - start % 3600
        while t < end:
            keys += self.list_hour(datetime.fromtimestamp(t, UTC))
            t += 3600
        return [k for k in keys if start <= key_start(k) < end]

    def fetch(self, key: str) -> Granule | None:
        """Download and parse one file. A corrupt or missing file is a gap, not a crash."""
        try:
            r = self.http.get(f"{BUCKET}/{key}", timeout=self.timeout)
            r.raise_for_status()
            return parse(r.content, key_start(key))
        except (requests.RequestException, OSError, KeyError):
            return None

    def fetch_many(self, keys: list[str]) -> list[Granule]:
        with ThreadPoolExecutor(self.workers) as pool:
            return [g for g in pool.map(self.fetch, keys) if g is not None]
