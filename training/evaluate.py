"""Fit the simple baseline on training days, set the alert threshold on validation days,
then score everything once on the later test days. Exports the ONNX model and model/meta.json."""
import itertools
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np
import torch

from dataset import load
from model import UNet
from strikecast import baseline, grid

BINS = 200  # probability histogram, enough for threshold, reliability and PR curves
N = len(grid.LEADS)


def fit_table(days, step=6):
    n = int(np.prod(baseline.SHAPE))
    hits, total = np.zeros((N, n)), np.zeros(n)
    for d in days:
        for b in d.issues(step):
            hist, _, y = d.sample(b)
            s = baseline.state(hist).ravel()
            total += np.bincount(s, minlength=n)
            for k in range(N):
                hits[k] += np.bincount(s, y[k].ravel(), n)
    return ((hits + 0.01) / (total + 1)).astype(np.float32)


def moved(hist, steps):
    """Shift the current storm pattern along its recent motion (dense optical flow)."""
    def img(a):
        g = cv2.GaussianBlur(np.log1p(a), (0, 0), 1.5)
        return (255 * np.clip(g / 2, 0, 1)).astype(np.uint8)

    flow = cv2.calcOpticalFlowFarneback(img(hist[-9:-3].sum(0)), img(hist[-6:].sum(0)), None, 0.5, 3, 25, 3, 7, 1.5, 0)
    flow = cv2.GaussianBlur(flow, (0, 0), 4) / 3  # per 5 minute step
    y, x = np.mgrid[0 : grid.SIZE, 0 : grid.SIZE].astype(np.float32)
    out = hist.copy()
    for i in range(6, 12):
        out[i] = cv2.remap(hist[i], x - flow[..., 0] * steps, y - flow[..., 1] * steps, cv2.INTER_NEAREST)
    return out


class Tally:
    def __init__(self):
        self.n = np.zeros((N, BINS))
        self.y = np.zeros((N, BINS))
        self.se = np.zeros(N)

    def add(self, p, y):
        for k in range(N):
            b = np.minimum((p[k] * BINS).astype(int), BINS - 1).ravel()
            self.n[k] += np.bincount(b, minlength=BINS)
            self.y[k] += np.bincount(b, y[k].ravel(), BINS)
            self.se[k] += ((p[k] - y[k]) ** 2).sum()

    def brier(self):
        return self.se / self.n.sum(1)

    def curve(self, k):
        tp = self.y[k][::-1].cumsum()[::-1]
        said = self.n[k][::-1].cumsum()[::-1]
        return tp, said - tp, self.y[k].sum() - tp

    def best_threshold(self, k):
        tp, fp, fn = self.curve(k)
        return int(np.argmax(tp / (tp + fp + fn))) / BINS

    def report(self, k, thr):
        tp, fp, fn = (v[round(thr * BINS)] for v in self.curve(k))
        return {"brier": self.brier()[k], "csi": tp / (tp + fp + fn), "caught": tp / (tp + fn),
                "correct_alarms": tp / (tp + fp), "threshold": thr}  # fmt: skip


def tally(days, step, model, table, extra=False):
    def one(job):
        d, b = job
        hist, t, y = d.sample(b)
        out = {"simple": baseline.predict(hist, table)}
        if extra:
            out["motion"] = np.stack([baseline.predict(moved(hist, s), table)[k] for k, s in enumerate((3, 9))])
        with torch.no_grad():
            out["model"] = torch.sigmoid(model(torch.from_numpy(grid.features(hist, t))[None]))[0].numpy()
        return d.name, out, y

    torch.set_num_threads(1)
    per_day = {}
    with ThreadPoolExecutor(4) as pool:
        for name, out, y in pool.map(one, [(d, b) for d in days for b in d.issues(step)]):
            for k, p in out.items():
                per_day.setdefault(name, {}).setdefault(k, Tally()).add(p, y)
    return per_day


def merge(per_day, key):
    t = Tally()
    for d in per_day.values():
        t.n, t.y, t.se = t.n + d[key].n, t.y + d[key].y, t.se + d[key].se
    return t


class WithSigmoid(torch.nn.Module):
    def __init__(self, m):
        super().__init__()
        self.m = m

    def forward(self, x):
        return torch.sigmoid(self.m(x))


if __name__ == "__main__":
    model = UNet()
    model.load_state_dict(torch.load("data/model.pt"))
    model.eval()
    table = fit_table(load("train"))
    val = tally(load("val"), 12, model, table)
    keys = ["model", "simple", "motion"]
    thr = {k: [merge(val, k).best_threshold(i) for i in range(N)] for k in ("model", "simple")}
    thr["motion"] = thr["simple"]
    test = tally(load("test"), 6, model, table, extra=True)
    rng = np.random.default_rng(0)
    result = {"days": len(test), "forecasts": int(merge(test, "model").n[0].sum() / grid.SIZE**2), "leads": []}
    names = sorted(test)
    for k, (a, e) in enumerate(grid.LEADS):
        row = {"minutes": [a // 60, e // 60], "base_rate": merge(test, "model").y[k].sum() / merge(test, "model").n[k].sum()}
        row |= {m: merge(test, m).report(k, thr[m][k]) for m in keys}
        for other in ("simple", "motion"):
            se = np.array([[test[d]["model"].se[k], test[d][other].se[k]] for d in names])
            boot = se[rng.integers(0, len(se), (4000, len(se)))].sum(1)
            gain = 1 - boot[:, 0] / boot[:, 1]
            row[f"error_vs_{other}"] = [1 - se[:, 0].sum() / se[:, 1].sum(), *np.percentile(gain, [2.5, 97.5])]
            row[f"days_beating_{other}"] = int((se[:, 0] < se[:, 1]).sum())
        t = merge(test, "model")
        edges = [0, 20, 60, 100, 140, 200]
        prob_mid = (np.arange(BINS) + 0.5) / BINS
        row["reliability"] = [
            {"n": int(t.n[k][i:j].sum()), "said": float((t.n[k] * prob_mid)[i:j].sum() / t.n[k][i:j].sum()),
             "happened": float(t.y[k][i:j].sum() / t.n[k][i:j].sum())} for i, j in itertools.pairwise(edges)]  # fmt: skip
        result["leads"].append(row)
    out = Path("model")
    out.mkdir(exist_ok=True)
    torch.onnx.export(WithSigmoid(model), (torch.zeros(1, grid.CHANNELS, grid.SIZE, grid.SIZE),), out / "model.onnx",
                      input_names=["x"], output_names=["p"], dynamo=False, opset_version=17)  # fmt: skip
    meta = {"threshold": thr["model"], "baseline_table": table.round(5).tolist(), "test": result}
    (out / "meta.json").write_text(json.dumps(meta, indent=1, default=float))
    print(json.dumps(result, indent=1, default=float))
