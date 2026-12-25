"""Which clip to film next, by rule of thumb rather than by simulating what each clip would show.

More of the same clip separates groups, which look or sound different. Inside a group, only the hidden wheel's own rhythm
could tell the mechanisms apart, and weigh doesn't use that yet, so no clip is worth filming for it.
"""

from __future__ import annotations

import numpy as np

from ..evidence import Evidence
from ..posterior import Posterior
from ..shot import Advice, Shot


def advise(posterior: Posterior, evidence: list[Evidence]) -> list[Advice]:
    """Every shot worth filming, best first. None when there is nothing left to learn."""
    groups = np.array([posterior.group_probability(g) for g in {h.group for h in posterior.hypotheses}])
    between = _bits(groups)
    steady = Advice(Shot("crank_steady", seconds=20), 0.6 * between, "Turn the crank steadily for 20 seconds, so the gear tones stand out.")
    slow = Advice(Shot("crank_slow", seconds=30, crank_hz=0.4), 0.3 * between, "Turn the crank slowly for 30 seconds, so quick ticks stay apart.")
    if not posterior.hypotheses:
        return [steady]
    # These say nothing about which mechanism it is, but they measure something new.
    others = [
        Advice(Shot("reverse", seconds=10, crank_hz=0.5), 0.0, "Rock the crank back and forth, to show how much play there is."),
        Advice(Shot("coast", seconds=10, crank_hz=2.0), 0.0, "Spin it up and let go, to show the friction."),
    ]
    done = {e.action for e in evidence}
    return [a for a in (steady, slow) if round(a.gain_bits, 3) > 0] + [a for a in others if a.shot.action not in done]


def _bits(p: np.ndarray) -> float:
    p = p[p > 0] / p.sum()
    return float(-(p * np.log2(p)).sum())
