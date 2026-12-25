"""From what was measured to the odds. In a file of its own for the same reason as measure.py."""

from __future__ import annotations

from . import stages
from .evidence import Evidence
from .posterior import Posterior


def infer(evidence: list[Evidence]) -> Posterior:
    return stages.weigh(stages.candidates(evidence), evidence)
