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
from .orders import MAX_ORDER, even_angles, power_over_floor, top_hz
from .recording import complaints
from .tones import find_tones

SILENT = 1e-4  # a phone's quietest noise moves more than this
TURNED_BACK = 0.6  # radians. Less than this is an unsteady hand or a tracking error
ENOUGH = 120  # seconds used of a long clip. Ten minutes would need gigabytes
MOST_KNOCKS = 8000  # of one mesh, for the same reason: these take 250 MB. The hidden shaft has had its say long before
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
    """Without the rhythm and the clicks, because Evidence has no place for them yet and the rhythm takes most of the time."""
    return hear(clip, evidence, only_evidence=True).evidence


def hear(clip: Clip, evidence: Evidence, only_evidence: bool = False) -> Heard:
    if evidence.action == "reverse":
        return Heard(evidence)  # rocked back and forth for its play, a stroke too short to hear teeth in
    turning = [t for t in evidence.tracks if t.turns >= 2]
    if not turning:
        return Heard(replace(evidence, warnings=(*evidence.warnings, "No part turned twice, so the sound wasn't used.")))
    sound = clip.sound()
    turning, sound = _one_way(turning, sound)
    if not turning or _silent(sound, turning[0]):
        return Heard(replace(evidence, warnings=(*evidence.warnings, "The sound is silent or misses the turning, so it wasn't used.")))
    bands = split(sound)
    aligned = align(bands, turning)
    spectra = tuple(order_spectrum(bands, t, aligned) for t in turning)
    rhythms = clicks = ()
    if not only_evidence:
        turns = {t.part: _turns(*aligned.angle(t)) for t in turning}
        rhythms = _rhythms(bands, spectra, turns)
        clicks = tuple(count(knocks(bands), turns)) if evidence.action == "crank_slow" else ()
    warnings = [*evidence.warnings, *complaints(sound)]
    if not aligned.sure:
        warnings.append("The delay between sound and picture can't be told from this clip. Speed up and slow down as you turn.")
    delay = Measured(aligned.delay - RING, float(np.hypot(aligned.sigma, RING_SPREAD))) if aligned.sure else None
    heard = replace(evidence, spectra=spectra, audio_delay=delay, warnings=tuple(warnings))
    return Heard(heard, rhythms, clicks, aligned)


def _one_way(tracks: list[AngleTrack], sound: Sound) -> tuple[list[AngleTrack], Sound]:
    """The longest stretch turned one way with sound to go with it, whatever the delay turns out to be. When the turning
    reverses, lost motion shifts where the teeth meet, so the tones of two stretches don't join up."""
    first = max(tracks, key=lambda t: t.turns)
    end = sound.start + len(sound.samples) / sound.rate
    heard = np.flatnonzero((first.t >= sound.start + LONGEST) & (first.t <= end - LONGEST))
    if not len(heard):
        return [], sound
    angle = first.angle[heard]
    back = [find_peaks(way * angle, prominence=TURNED_BACK)[0] for way in (1, -1)]
    corners = np.concatenate([[0], np.sort(np.concatenate(back)), [len(heard) - 1]])
    longest = np.abs(np.diff(angle[corners])).argmax()
    ends = heard[corners[longest : longest + 2]]
    since, until = first.t[ends]
    until = min(until, since + ENOUGH)
    # Where only the sound's own ends cut the stretch short, a delay may have left it a little more.
    early = since - 2 * LONGEST * (ends[0] == heard[0])
    late = until + 2 * LONGEST * (until == first.t[heard[-1]])
    out = []
    for t in tracks:
        keep = (t.t >= early) & (t.t <= late)
        if np.ptp(t.at(np.array([since, until]))) >= 2 * 2 * np.pi:
            out.append(replace(t, t=t.t[keep], angle=t.angle[keep], sigma=t.sigma[keep]))
    a, b = (int(np.clip((x - sound.start) * sound.rate, 0, len(sound.samples))) for x in (early - LONGEST, late + LONGEST))
    return out, replace(sound, samples=sound.samples[a:b], start=sound.start + a / sound.rate)


def _silent(sound: Sound, track: AngleTrack) -> bool:
    """Only while the film ran. `_one_way` keeps a little more, and a hiss out there says nothing about the turning."""
    filmed = sound.samples[(sound.t >= track.t[0]) & (sound.t <= track.t[-1])]
    return not len(filmed) or np.ptp(filmed) < SILENT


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


def order_spectrum(bands: Bands, track: AngleTrack, aligned: Aligned) -> OrderSpectrum:
    per_turn = 2.5 * MAX_ORDER
    bands = bands.below(top_hz(track, MAX_ORDER))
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
