"""A small U-Net: enough receptive field to see a storm system, small enough for a free CPU host."""
import sys
from pathlib import Path

import torch
import torch.nn.functional as F
from torch import nn

sys.path.insert(0, str(Path(__file__).parents[1]))
from strikecast import grid


def block(a, b):
    return nn.Sequential(
        nn.Conv2d(a, b, 3, padding=1, bias=False), nn.BatchNorm2d(b), nn.ReLU(inplace=True),
        nn.Conv2d(b, b, 3, padding=1, bias=False), nn.BatchNorm2d(b), nn.ReLU(inplace=True),
    )  # fmt: skip


class UNet(nn.Module):
    """Works on 2 x 2 cell patches folded into channels, then unfolds to full resolution.

    That costs a quarter of a full resolution U-Net and loses no input detail.
    """

    def __init__(self, width=32, channels=grid.CHANNELS):
        super().__init__()
        w = [width, width * 2, width * 3, width * 4]
        self.down = nn.ModuleList([block(channels * 4, w[0]), block(w[0], w[1]), block(w[1], w[2])])
        self.mid = block(w[2], w[3])
        self.up = nn.ModuleList([block(w[3] + w[2], w[2]), block(w[2] + w[1], w[1]), block(w[1] + w[0], w[0])])
        self.head = nn.Conv2d(w[0], len(grid.LEADS) * 4, 1)
        nn.init.constant_(self.head.bias, -5.0)  # lightning is rare, so start near the base rate

    def forward(self, x):
        x = F.pixel_unshuffle(x, 2)
        skips = []
        for d in self.down:
            x = d(x)
            skips.append(x)
            x = F.max_pool2d(x, 2)
        x = self.mid(x)
        for u, s in zip(self.up, reversed(skips)):
            x = u(torch.cat([F.interpolate(x, scale_factor=2.0, mode="nearest"), s], 1))
        return F.pixel_shuffle(self.head(x), 2)
