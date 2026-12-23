"""Which clip to film next, by rule of thumb rather than by simulating what each clip would show.

Uncertainty comes in two kinds. Between groups: mechanisms that look or sound different, which more of the same clip
separates. Inside the best group: mechanisms that match on everything seen so far, which only the hidden shaft's own
rhythm separates, and that needs a long slow clip.
"""

from __future__ import annotations

import numpy as np

from ..evidence import Evidence
from ..posterior import Posterior
from ..shot import Advice, Shot


def advise(posterior: Posterior, evidence: list[Evidence]) -> list[Advice]:
    """Every shot worth filming, best first."""
    groups = np.array([posterior.group_probability(g) for g in {h.group for h in posterior.hypotheses}])
    between = _bits(groups)
    inside = max(0.0, _bits(np.array([h.probability for h in posterior.hypotheses])) - between)
    done = {e.action for e in evidence}
    options = [
        Advice(Shot("crank_steady", seconds=20), 0.6 * between, "Turn the crank steadily for 20 seconds, so the gear tones stand out."),
        Advice(Shot("crank_slow", seconds=30, crank_hz=0.4), 0.3 * inside, "Turn the crank very slowly for 30 seconds, so the ticks of the hidden shaft can be told apart."),
        Advice(Shot("reverse", seconds=10, crank_hz=0.5), 0.0, "Rock the crank back and forth, to show how much play there is."),
        Advice(Shot("coast", seconds=10, crank_hz=2.0), 0.0, "Spin it up and let go, to show the friction."),
    ]
    # Clips that say nothing about which mechanism it is still help the twin, so they come last, new ones first.
    return sorted(options, key=lambda a: (-round(a.gain_bits, 3), a.shot.action in done))


def _bits(p: np.ndarray) -> float:
    p = p[p > 0] / p.sum()
    return float(-(p * np.log2(p)).sum())
