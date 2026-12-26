"""Slow cranking: hear each tooth knock on its own, and count the knocks in a turn.

Order spectra can mistake a count for its half or double, because a tone's harmonics are shared. Separate knocks can't be
mistaken that way: there are as many per turn as there are teeth meeting. It only works while they stay apart.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.ndimage import gaussian_filter1d, median_filter
from scipy.signal import find_peaks

from .bands import Bands

RING = 0.012  # seconds: knocks closer than this run together
TEETH = np.arange(6, 121)
CATCH = 0.006  # seconds: a knock this close to a train's place belongs to it,
WIDEST = 0.15  # as long as that is no more than this share of a tooth
LEAST_FILLED = 0.6  # share of a train's places that have to have a knock


@dataclass(frozen=True)
class Train:
    """Knocks that come a whole number of times per turn of a visible shaft."""

    reference: str
    teeth: int
    filled: float  # share of its places where a knock was heard
    chance: float  # the same if the knocks fell anywhere


@dataclass(frozen=True)
class Clicks:
    reference: str
    per_turn: float  # knocks heard, of every kind
    sigma: float
    trains: tuple[Train, ...]  # the regular ones, the surest first


def knocks(bands: Bands) -> np.ndarray:
    """Times at which something knocked."""
    step = float(np.median(np.diff(bands.t)))
    loud = np.zeros(len(bands.t))
    weight = 0.0
    for signal in bands.signals[1:]:
        smooth = gaussian_filter1d(signal, 0.0008 / step)
        thin = smooth[:: max(1, int(0.002 / step))]
        usual = np.interp(np.arange(len(smooth)), np.arange(len(thin)) * max(1, int(0.002 / step)), median_filter(thin, 101, mode="nearest"))
        excess = smooth - usual
        noise = 1.4826 * np.median(np.abs(excess - np.median(excess))) + 1e-12
        z = excess / noise
        w = max(np.percentile(z, 98) - 2.0, 0.0)  # knocks are rare and loud, so a band that has them has a long tail
        loud, weight = loud + w * z, weight + w
    if not weight:
        return np.empty(0)
    loud /= weight
    rise = np.maximum(loud, 0)
    noise = 1.4826 * np.median(np.abs(loud - np.median(loud))) + 1e-12
    at, info = find_peaks(rise, height=4 * noise, prominence=3 * noise, distance=max(1, int(RING / step)))
    return bands.t[at]


def count(times: np.ndarray, turns: dict[str, tuple[np.ndarray, np.ndarray]]) -> list[Clicks]:
    """turns: by visible shaft, when it had turned how far."""
    found = []
    trains = _trains(times, turns)
    for name, (t, u) in turns.items():
        inside = times[(times > t[0]) & (times < t[-1])]
        total = u[-1] - u[0]
        if total < 1 or len(inside) < 10:
            continue
        found.append(Clicks(name, len(inside) / total, max(np.sqrt(len(inside)), 1) / total, tuple(x for x in trains if x.reference == name)))
    return found


def _trains(times: np.ndarray, turns: dict) -> list[Train]:
    left, out = times, []
    for _ in range(3):
        best, hit = _best_train(left, turns)
        if best is None:
            break
        out.append(best)
        for name, (t, u) in turns.items():  # a mesh between two visible wheels is a whole number on both
            order = best.teeth * _span(turns[best.reference]) / _span((t, u))
            if name != best.reference and abs(order - round(order)) * _span((t, u)) < 0.15 and round(order) in TEETH:
                out.append(Train(name, round(order), best.filled, best.chance))
        left = left[~hit]
    return out


def _span(turned: tuple[np.ndarray, np.ndarray]) -> float:
    return float(turned[1][-1] - turned[1][0])


def _best_train(times: np.ndarray, turns: dict) -> tuple[Train | None, np.ndarray]:
    best, lead, hits = None, 0.0, np.zeros(len(times), bool)
    for name, (t, u) in turns.items():
        inside = (times > t[0]) & (times < t[-1])
        at, span = np.interp(times, t, u), u[-1] - u[0]
        for n in TEETH:
            phase = np.exp(2j * np.pi * n * at[inside])
            if n * span < 10 or not inside.any():
                continue
            where = np.angle(phase.sum()) / (2 * np.pi)
            off = np.abs((n * at - where + 0.5) % 1 - 0.5)
            reach = min(WIDEST, CATCH * n * span / (t[-1] - t[0]))
            hit = inside & (off < reach)
            places = np.unique(np.round(n * at[hit] - where))
            filled = len(places) / (n * span)
            by_chance = 1 - np.exp(-inside.sum() * 2 * reach / (n * span))
            # Sure when far more places are filled than luck would fill. Counts every place, so more teeth isn't free.
            sure = n * span * _surprise(min(filled, 0.999), min(max(by_chance, 1e-3), 0.999))
            if filled >= LEAST_FILLED and filled > by_chance and sure > max(lead, 12):
                best, lead, hits = Train(name, int(n), float(min(filled, 1.0)), float(by_chance)), sure, hit
    return best, hits


def _surprise(seen: float, expected: float) -> float:
    a, b = max(seen, 1e-6), max(1 - seen, 1e-6)
    return a * np.log(a / expected) + b * np.log(b / (1 - expected))
