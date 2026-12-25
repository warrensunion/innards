"""Sound -> evidence about teeth."""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np
from scipy.signal import find_peaks

from ..clip import Clip
from ..evidence import AngleTrack, Evidence, OrderPeak, OrderSpectrum
from .align import Aligned, align
from .bands import Bands, split
from .clicks import Clicks, count, knocks
from .hidden import PARTNERS, Rhythm, rhythm, strengths
from .orders import MAX_ORDER, even_angles, power_over_floor
from .tones import find_tones

PAD = 4  # so a line can't fall between two bins


@dataclass(frozen=True)
class Heard:
    """What the sound says. rhythms and clicks have no place in Evidence yet."""

    evidence: Evidence
    rhythms: tuple[Rhythm, ...] = ()
    clicks: tuple[Clicks, ...] = ()
    aligned: Aligned | None = None


def listen(clip: Clip, evidence: Evidence) -> Evidence:
    return hear(clip, evidence).evidence


def hear(clip: Clip, evidence: Evidence) -> Heard:
    turning = [t for t in evidence.tracks if t.turns >= 2]
    if not turning:
        return Heard(replace(evidence, warnings=(*evidence.warnings, "No part turned twice, so the sound wasn't used.")))
    bands = split(clip.sound())
    aligned = align(bands, turning)
    spectra = tuple(order_spectrum(bands, t, aligned) for t in turning)
    turns = {t.part: _turns(*aligned.angle(t)) for t in turning}
    rhythms = _rhythms(bands, spectra, turns)
    clicks = tuple(count(knocks(bands), turns)) if evidence.action == "crank_slow" else ()
    return Heard(replace(evidence, spectra=spectra), rhythms, clicks, aligned)


def _turns(t: np.ndarray, angle: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    turned = np.abs(angle - angle[0]) / (2 * np.pi)
    return t, np.maximum.accumulate(turned) + np.arange(len(turned)) * 1e-9


def _rhythms(bands: Bands, spectra, turns: dict[str, tuple[np.ndarray, np.ndarray]]) -> tuple[Rhythm, ...]:
    span = {name: u[-1] - u[0] for name, (_, u) in turns.items()}
    tones = find_tones(spectra, span)
    first = spectra[0].reference
    out = []
    for tone in tones:
        if not tone.teeth:
            continue
        name, teeth = next(iter(tone.teeth.items()))
        t, u = turns[name]
        knock, own = strengths(bands, t, u, teeth, span[name] / (t[-1] - t[0]))
        when = np.interp(own, u, t)
        shafts = [(np.interp(when, *turns[n]), tone.teeth.get(n)) for n in turns]
        ahead = np.interp(when, *turns[first])
        others = [o.order for o in tones if o is not tone]
        beside = [k * o * ahead for o in others for k in range(1, int(np.ceil(5 * tone.order / o)) + 1)]
        found = rhythm(knock, shafts, beside)
        if found:
            out += [Rhythm(n, count_, PARTNERS, *found) for n, count_ in tone.teeth.items()]
    return tuple(out)


def order_spectrum(bands: Bands, track: AngleTrack, aligned: Aligned) -> OrderSpectrum:
    per_turn = 2.5 * MAX_ORDER
    even, when = even_angles(*aligned.angle(track), per_turn, bands.t)
    orders, over = power_over_floor(bands.signals, bands.t, when, per_turn, PAD)
    level_db = 10 * np.log10(np.tensordot(_weights(over, orders), over, 1) + 1e-12)
    resolution = 1 / (even[-1] - even[0])
    return OrderSpectrum(track.part, orders, level_db, resolution, _peaks(orders, level_db, resolution))


def _weights(over: np.ndarray, orders: np.ndarray) -> np.ndarray:
    return np.full(len(over), 1 / len(over))


def _peaks(orders: np.ndarray, level_db: np.ndarray, resolution: float, least_db: float = 12.0):
    step = orders[1] - orders[0]
    at, info = find_peaks(level_db, height=least_db, distance=max(1, int(1.5 * resolution / step)))
    strongest = at[np.argsort(-info["peak_heights"])][:60]
    return tuple(
        OrderPeak(float(orders[i]), resolution / 4, float(level_db[i])) for i in sorted(strongest) if orders[i] > 0.5
    )
