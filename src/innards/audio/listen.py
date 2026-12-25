"""Sound -> evidence about teeth."""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np
from scipy.signal import find_peaks

from ..clip import Clip, Sound
from ..evidence import AngleTrack, Evidence, Measured, OrderPeak, OrderSpectrum
from .align import LONGEST, SLOWEST, Aligned, align
from .bands import Bands, split
from .clicks import Clicks, count, knocks
from .hidden import PARTNERS, Rhythm, rhythm, strengths
from .orders import MAX_ORDER, even_angles, power_over_floor
from .recording import complaints
from .tones import find_tones

SILENT = 1e-4  # a phone's quietest noise moves more than this
PAD = 4  # so a line can't fall between two bins
# A knock is loudest a little after the teeth meet, by an amount that depends on the case.
RING, RING_SPREAD = 0.0008, 0.0012  # seconds, from tuning machines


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
    sound = clip.sound()
    turning = [t for t in turning if _turns_heard(t, sound) >= 2]
    if not turning or np.ptp(sound.samples) < SILENT:
        return Heard(replace(evidence, warnings=(*evidence.warnings, "The sound is silent or misses the turning, so it wasn't used.")))
    bands = split(sound)
    aligned = align(bands, turning)
    spectra = tuple(order_spectrum(bands, t, aligned) for t in turning)
    turns = {t.part: _turns(*aligned.angle(t)) for t in turning}
    rhythms = _rhythms(bands, spectra, turns)
    clicks = tuple(count(knocks(bands), turns)) if evidence.action == "crank_slow" else ()
    warnings = [*evidence.warnings, *complaints(sound)]
    if not aligned.sure:
        warnings.append("The delay between sound and picture can't be told from this clip. Speed up and slow down as you turn.")
    delay = Measured(aligned.delay - RING, float(np.hypot(aligned.sigma, RING_SPREAD))) if aligned.sure else None
    heard = replace(evidence, spectra=spectra, audio_delay=delay, warnings=tuple(warnings))
    return Heard(heard, rhythms, clicks, aligned)


def _turns_heard(track: AngleTrack, sound: Sound) -> float:
    """Turns covered by the sound whatever the delay turns out to be."""
    ends = sound.start + LONGEST, sound.start + len(sound.samples) / sound.rate - LONGEST
    return float(np.ptp(track.at(np.array(ends))) / (2 * np.pi)) if ends[1] > ends[0] else 0.0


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
        when = np.interp(own, u, t)
        shafts = [(np.interp(when, *turns[n]), tone.teeth.get(n)) for n in turns]
        found = rhythm(knock, shafts, [o.order / tone.order for o in tones if o is not tone])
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
    """Bands count by how far their strongest lines stand out in this clip."""
    clear = np.sort(over[:, orders > SLOWEST], axis=1)[:, -200:].mean(axis=1)
    return clear / clear.sum()


def _peaks(orders: np.ndarray, level_db: np.ndarray, resolution: float, least_db: float = 12.0):
    step = orders[1] - orders[0]
    at, info = find_peaks(level_db, height=least_db, distance=max(1, int(1.5 * resolution / step)))
    strongest = at[np.argsort(-info["peak_heights"])][:60]
    return tuple(
        OrderPeak(float(orders[i]), resolution / 4, float(level_db[i])) for i in sorted(strongest) if orders[i] > 0.5
    )
