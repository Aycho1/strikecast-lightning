"""The simple forecast the neural network has to beat.

Storms tend to stay near where they are. So look up how often a cell flashed next, given how many
flashes it had in the last 10 minutes and how many of its neighbours were active in the last 30.
"""
import numpy as np

OWN_EDGES = np.array([1, 3, 10])  # 0, 1-2, 3-9, 10+
NEAR_EDGES = np.array([1, 3, 6, 12, 20])  # active cells in the surrounding 5 x 5 block
SHAPE = (len(OWN_EDGES) + 1, 2, len(NEAR_EDGES) + 1)


def box_sum(a: np.ndarray, radius: int) -> np.ndarray:
    k = 2 * radius + 1
    c = np.pad(a, ((radius + 1, radius), (radius + 1, radius))).cumsum(0).cumsum(1)
    return c[k:, k:] - c[:-k, k:] - c[k:, :-k] + c[:-k, :-k]


def state(history: np.ndarray) -> np.ndarray:
    """Index of each cell's situation in the lookup table."""
    own = np.digitize(history[-2:].sum(0), OWN_EDGES)
    active = history[-6:].sum(0) > 0
    near = np.digitize(box_sum(active.astype(np.int32), 2), NEAR_EDGES)
    return np.ravel_multi_index((own, active.astype(int), near), SHAPE)


def predict(history: np.ndarray, table: np.ndarray) -> np.ndarray:
    """table: (leads, states). Returns (leads, SIZE, SIZE) probabilities."""
    return table[:, state(history)]
