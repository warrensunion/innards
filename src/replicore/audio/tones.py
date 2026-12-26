"""Which whole tooth counts on the visible wheels explain the lines in the spectra."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..evidence import OrderSpectrum
from ..simple.weigh import LineScore

TEETH = range(8, 101)
LEAST = 5.0  # log odds a tone has to add to be believed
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
    alone = {o: score(bases([o])) for o in orders}
    top = sorted(orders, key=alone.get, reverse=True)[:12]
    worth = {(o,): alone[o] - LEAST for o in top}
    # Pairs are tried as pairs. One low count can explain two tones badly, and would otherwise be taken first.
    worth |= {(a, b): score(bases([a, b])) - _price(a, b) for a in top for b in top if a != b}
    found = list(max(worth, key=worth.get))
    total = max(worth.values())
    if total < 0:
        return []
    while len(found) < MOST:
        gain = {o: score(bases([*found, o])) - sum(_price(f, o) for f in found) - LEAST for o in orders if o not in found}
        best = max(gain, key=gain.get)
        if gain[best] < total:
            break
        found.append(best)
        total = gain[best]
    return [Tone(o, _whole(o, speed, spectra)) for o in found]


def _price(a: float, b: float) -> float:
    """A second tone at a simple multiple of the first is usually the first one's own harmonics."""
    ratio = max(a, b) / min(a, b)
    return 2 * LEAST + (6.0 if min(abs(ratio - k) for k in (1, 2, 3, 4)) < 0.01 else 0.0)


def _whole(order: float, speed: dict[str, float], spectra) -> dict[str, int]:
    out = {}
    for s in spectra:
        teeth = order / speed[s.reference]
        if abs(teeth - round(teeth)) < 0.25 * s.resolution and round(teeth) in TEETH:
            out[s.reference] = round(teeth)
    return out
