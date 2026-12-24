"""Train on random crops, keep the checkpoint with the lowest validation Brier score."""
import argparse
import json
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F

from dataset import load
from model import UNet
from strikecast import grid

CROP = 192


class Crops(torch.utils.data.IterableDataset):
    def __init__(self, days, seed):
        self.days, self.seed = days, seed

    def __iter__(self):
        info = torch.utils.data.get_worker_info()
        rng = np.random.default_rng(self.seed + (info.id if info else 0))
        issues = [d.issues() for d in self.days]
        while True:
            i = rng.integers(len(self.days))
            if not issues[i]:
                continue
            hist, t, y = self.days[i].sample(rng.choice(issues[i]))
            x = grid.features(hist, t)
            for _ in range(4):  # four crops per map keeps the loader ahead of the CPU
                r, c = rng.integers(0, grid.SIZE - CROP + 1, 2)
                yield (
                    torch.from_numpy(x[:, r : r + CROP, c : c + CROP].copy()),
                    torch.from_numpy(y[:, r : r + CROP, c : c + CROP].astype(np.float32)),
                )


@torch.no_grad()
def brier(model, days, step=24):
    model.eval()
    se, n = 0.0, 0
    for d in days:
        for b in d.issues(step):
            hist, t, y = d.sample(b)
            p = torch.sigmoid(model(torch.from_numpy(grid.features(hist, t))[None]))[0].numpy()
            se, n = se + ((p - y) ** 2).sum(), n + y.size
    model.train()
    return se / n


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--steps", type=int, default=3500)
    ap.add_argument("--batch", type=int, default=12)
    ap.add_argument("--lr", type=float, default=3e-3)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", default="data/model.pt")
    a = ap.parse_args()
    torch.manual_seed(a.seed)
    model = UNet().to(memory_format=torch.channels_last)
    print("parameters", sum(p.numel() for p in model.parameters()))
    val = load("val")
    loader = iter(torch.utils.data.DataLoader(Crops(load("train"), a.seed), a.batch, num_workers=1, prefetch_factor=8))
    opt = torch.optim.AdamW(model.parameters(), a.lr, weight_decay=1e-4)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, a.lr, total_steps=a.steps, pct_start=0.1)
    best, log, t0, run = 1.0, [], time.time(), 0.0
    for s in range(1, a.steps + 1):
        x, y = next(loader)
        loss = F.binary_cross_entropy_with_logits(model(x.contiguous(memory_format=torch.channels_last)), y)
        opt.zero_grad()
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        opt.step()
        sched.step()
        run += loss.item()
        if s % 250 == 0 or s == a.steps:
            v = float(brier(model, val))
            log.append({"step": s, "train_loss": run / 250, "val_brier": v, "minutes": (time.time() - t0) / 60})
            run = 0.0
            print(log[-1], flush=True)
            if v < best:
                best = v
                torch.save(model.state_dict(), a.out)
    Path("data/train_log.json").write_text(json.dumps(log, indent=1))
