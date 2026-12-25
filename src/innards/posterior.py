"""What inference hands to the twin, the viewer and the next-clip advice."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from .mechanism import Mechanism


@dataclass(frozen=True)
class Candidate:
    """A mechanism the search thinks is possible. exp(log_prior) summed over the whole space, listed or not, is 1."""

    mechanism: Mechanism
    log_prior: float
    # How well it fits the tracks, when the search has worked that out, with its play, slip or lengths averaged over: the
    # log density of the ratio that was measured, once for all the clips together. None leaves that to weigh, which compares the two ratios.
    log_tracks: float | None = None


@dataclass(frozen=True)
class Hypothesis:
    mechanism: Mechanism
    probability: float
    group: int  # hypotheses in the same group predict the same observations for every clip seen so far


@dataclass(frozen=True)
class Posterior:
    """Sorted, most likely first. The probabilities, plus none_of_these, plus dropped, add up to 1."""

    hypotheses: tuple[Hypothesis, ...]
    none_of_these: float  # chance that the real mechanism isn't in the space we searched
    dropped: float = 0.0  # probability of hypotheses left out of the list to keep it short

    @property
    def best(self) -> Hypothesis:
        """The likeliest mechanism in the likeliest group. One in a smaller group can be likelier on its own."""
        totals: dict[int, float] = {}
        for h in self.hypotheses:
            totals[h.group] = totals.get(h.group, 0.0) + h.probability
        top = max(totals, key=totals.get)
        return next(h for h in self.hypotheses if h.group == top)

    def group(self, number: int) -> tuple[Hypothesis, ...]:
        return tuple(h for h in self.hypotheses if h.group == number)

    def group_probability(self, number: int) -> float:
        return sum(h.probability for h in self.group(number))

    def to_json(self) -> dict:
        return {
            "none_of_these": self.none_of_these,
            "dropped": self.dropped,
            "hypotheses": [
                {"probability": h.probability, "group": h.group, "mechanism": h.mechanism.to_json()}
                for h in self.hypotheses
            ],
        }

    def save(self, path: Path) -> None:
        path.write_text(json.dumps(self.to_json(), indent=1), encoding="utf-8")

    @staticmethod
    def load(path: Path) -> Posterior:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return Posterior(
            tuple(
                Hypothesis(Mechanism.from_json(h["mechanism"]), h["probability"], h["group"])
                for h in raw["hypotheses"]
            ),
            raw["none_of_these"],
            raw["dropped"],
        )
