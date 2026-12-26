"""Everything the sound says, with the hidden shaft's rhythm and the clicks. The pipeline doesn't use those two yet."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..clip import Clip
from ..evidence import Evidence
from .align import Aligned
from .bands import Bands
from .clicks import Clicks, count, knocks
from .hidden import PARTNERS, Rhythm, rhythm, strengths
from .listen import tones
from .tones import find_tones

MOST_KNOCKS = 8000  # of one mesh, or a long clip needs gigabytes: these take 250 MB. The hidden shaft has had its say long before


@dataclass(frozen=True)
class Heard:
    """What the sound says. rhythms and clicks have no place in Evidence yet."""

    evidence: Evidence
    rhythms: tuple[Rhythm, ...] = ()
    clicks: tuple[Clicks, ...] = ()
    aligned: Aligned | None = None


def hear(clip: Clip, evidence: Evidence) -> Heard:
    heard, bands, aligned, turning = tones(clip, evidence)
    if bands is None:
        return Heard(heard)
    turns = {t.part: _turns(*aligned.angle(t)) for t in turning}
    clicks = tuple(count(knocks(bands), turns)) if evidence.action == "crank_slow" else ()
    return Heard(heard, _rhythms(bands, heard.spectra, turns), clicks, aligned)


def _turns(t: np.ndarray, angle: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    turned = np.abs(angle - angle[0]) / (2 * np.pi)
    return t, np.maximum.accumulate(turned) + np.arange(len(turned)) * 1e-9


def _ratio(a: tuple[np.ndarray, np.ndarray], b: tuple[np.ndarray, np.ndarray]) -> float:
    """Turns of b per turn of a, from the whole of both tracks. Their ends alone are off by too much over many turns."""
    return float(np.polyfit(a[1], np.interp(*a[:1], *b), 1)[0])


def _rhythms(bands: Bands, spectra, turns: dict[str, tuple[np.ndarray, np.ndarray]]) -> tuple[Rhythm, ...]:
    first = spectra[0].reference
    whole = turns[first][1][-1] - turns[first][1][0]
    span = {name: whole * _ratio(turns[first], turns[name]) for name in turns}
    tones = find_tones(spectra, span)
    out = []
    for tone in tones:
        if not tone.teeth:
            continue
        name, teeth = next(iter(tone.teeth.items()))
        t, u = turns[name]
        knock, own = strengths(bands, t, u, teeth, span[name] / (t[-1] - t[0]))
        knock, own = knock[:MOST_KNOCKS], own[:MOST_KNOCKS]
        when = np.interp(own, u, t)
        shafts = [(np.interp(when, *turns[n]), tone.teeth.get(n)) for n in turns]
        found = rhythm(knock, shafts, [(o.order / tone.order, list(o.teeth.values())) for o in tones if o is not tone])
        if found:
            out += [Rhythm(n, count_, PARTNERS, *found) for n, count_ in tone.teeth.items()]
    return tuple(out)
