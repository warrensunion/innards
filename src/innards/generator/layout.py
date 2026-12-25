"""Where everything sits inside the case, and how big the parts outside it are."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..mechanism import Mechanism
from ..simple.mjcf import place


@dataclass(frozen=True)
class Layout:
    mechanism: Mechanism  # every shaft has a position
    outside: dict[str, float]  # radius of the part on each visible shaft; half its length for a slide
    case_centre: np.ndarray
    case_half: np.ndarray  # half width and half height; both the radius when it is round
    round: bool
    depth: float


def arrange(m: Mechanism, rng: np.random.Generator) -> Layout:
    m = place(m)
    at = {s.name: np.array(s.position) for s in m.shafts}
    gap = float(np.hypot(*(at["output"] - at[m.input])))
    outside = {m.input: gap * rng.uniform(0.4, 0.56), "output": gap * rng.uniform(0.32, 0.42)}
    reach = {k: m.module * (max(t for c in m.couplings for n, t in ((c.a, c.teeth_a), (c.b, c.teeth_b)) if n == k) / 2 + 3) for k in at}
    lo = np.min([at[k] - max(reach[k], 1.1 * outside.get(k, 0)) for k in at], axis=0)
    hi = np.max([at[k] + max(reach[k], 1.1 * outside.get(k, 0)) for k in at], axis=0)
    return Layout(m, outside, (lo + hi) / 2, (hi - lo) / 2, False, 0.009 * len(m.couplings) + 0.006)
