"""Which whole tooth counts on the visible wheels explain the lines in the spectra."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..evidence import OrderSpectrum
from ..simple.weigh import LineScore

TEETH = range(6, 101)
LEAST = 4.0  # log odds a tone has to add to be believed
MOST = 3


@dataclass(frozen=True)
class Tone:
    order: float  # per turn of the crank, or of the only visible shaft
    teeth: dict[str, int]  # by visible shaft: this many on its wheel, when that is a whole number


def find_tones(spectra: tuple[OrderSpectrum, ...], turns: dict[str, float]) -> list[Tone]:
    """The strongest first. turns: how far each visible shaft went, which is known far better than any tone."""
    first = spectra[0].reference
    speed = {s.reference: turns[s.reference] / turns[first] for s in spectra}  # turns of each per turn of the first
    score = LineScore(list(spectra), speed.get("output", 1.0) / speed.get("crank", 1.0))
    bases = lambda orders: [{name: o / v for name, v in speed.items()} for o in orders]
    orders = sorted({round(n * v, 6) for v in speed.values() for n in TEETH})
    found: list[float] = []
    total = 0.0
    for _ in range(MOST):
        gains = [(score(bases([*found, o])) - total, o) for o in orders if all(abs(o - f) > 0.01 * f for f in found)]
        gain, best = max(gains)
        if gain < LEAST:
            break
        found.append(best)
        total += gain
    return [Tone(o, _whole(o, speed, spectra)) for o in found]


def _whole(order: float, speed: dict[str, float], spectra) -> dict[str, int]:
    out = {}
    for s in spectra:
        teeth = order / speed[s.reference]
        if abs(teeth - round(teeth)) < 0.25 * s.resolution and round(teeth) in TEETH:
            out[s.reference] = round(teeth)
    return out
