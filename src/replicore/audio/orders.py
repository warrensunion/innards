"""Power against cycles per turn of a visible shaft."""

from __future__ import annotations

import numpy as np
from scipy.fft import next_fast_len, rfft, rfftfreq
from scipy.ndimage import percentile_filter

from ..evidence import AngleTrack

MAX_ORDER = 420


def even_angles(t: np.ndarray, angle: np.ndarray, per_turn: float, heard: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Turns at regular steps, and when the shaft was there, for as long as there is sound (`heard`: its times)."""
    turns = np.abs(angle - angle[0]) / (2 * np.pi)
    turns = np.maximum.accumulate(turns) + np.arange(len(turns)) * 1e-9
    even = np.arange(turns[0], turns[-1], 1 / per_turn)
    when = np.interp(even, turns, t)
    inside = (when >= heard[0]) & (when <= heard[-1])
    return even[inside], when[inside]


def top_hz(track: AngleTrack, top: float) -> float:
    """How fast the highest order goes by. A little over, because the hand's speed varies."""
    return 1.1 * top * track.turns / (track.t[-1] - track.t[0])


def power_over_floor(signals: np.ndarray, t: np.ndarray, when: np.ndarray, per_turn: float, pad: int = 1, top: float = MAX_ORDER):
    """Orders, and for each signal its power at each order over the usual power nearby."""
    n = len(when)
    window = np.hanning(n)
    size = next_fast_len(pad * n, real=True)
    orders = rfftfreq(size, 1 / per_turn)
    keep = orders <= top
    orders = orders[keep]
    rows = []
    for signal in signals:
        x = np.interp(when, t, signal)
        power = np.abs(rfft((x - x.mean()) * window, size)[keep]) ** 2
        rows.append(power / floor(power, orders))
    return orders, np.array(rows)


def floor(power: np.ndarray, orders: np.ndarray, width: float = 12.0) -> np.ndarray:
    """Average power between the lines, within a few orders of each order.

    Read off the 40th percentile, which narrow lines can't move. For plain noise, whose power is spread exponentially,
    the average is about twice that.
    """
    step = max(1, int(round(0.05 / (orders[1] - orders[0]))))
    coarse = power[: len(power) // step * step].reshape(-1, step).mean(axis=1)
    size = max(3, int(width / (orders[1] - orders[0]) / step))
    smooth = percentile_filter(coarse, 40, size=size, mode="reflect")
    return np.interp(np.arange(len(power)), (np.arange(len(coarse)) + 0.5) * step, smooth) + 1e-30
