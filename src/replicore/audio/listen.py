"""Sound -> evidence about teeth.

Evidence is saved under a label made from the code behind it, so what the pipeline can't use yet is in `hear`. Work on that
doesn't mean measuring every clip again.
"""

from __future__ import annotations

from dataclasses import replace

import numpy as np
from scipy.signal import find_peaks

from ..clip import Clip, Sound
from ..evidence import AngleTrack, Evidence, Measured, OrderPeak, OrderSpectrum
from .align import LONGEST, SLOWEST, Aligned, align
from .bands import Bands, split
from .orders import MAX_ORDER, even_angles, power_over_floor, top_hz
from .recording import complaints

SILENT = 1e-4  # a phone's quietest noise moves more than this
TURNED_BACK = 0.6  # radians. Less than this is an unsteady hand or a tracking error
ENOUGH = 120  # seconds used of a long clip. Ten minutes would need gigabytes
PAD = 4  # so a line can't fall between two bins
# A knock is loudest a little after the teeth meet, by an amount that depends on the case.
RING, RING_SPREAD = 0.0008, 0.0012  # seconds, from tuning machines


def listen(clip: Clip, evidence: Evidence) -> Evidence:
    return tones(clip, evidence)[0]


def tones(clip: Clip, evidence: Evidence) -> tuple[Evidence, Bands | None, Aligned | None, list[AngleTrack]]:
    """The evidence, and what `hear` needs to go on from there. No bands when the sound wasn't used."""
    if evidence.action == "reverse":
        return evidence, None, None, []  # rocked back and forth for its play, a stroke too short to hear teeth in
    turning = [t for t in evidence.tracks if t.turns >= 2]
    if not turning:
        return _unused(evidence, "No part turned twice, so the sound wasn't used.")
    turning, sound = _one_way(turning, clip.sound())
    if not turning or _silent(sound, turning):
        return _unused(evidence, "The sound is silent or misses the turning, so it wasn't used.")
    bands = split(sound)
    aligned = align(bands, turning)
    spectra = tuple(order_spectrum(bands, t, aligned) for t in turning)
    delay = Measured(aligned.delay - RING, float(np.hypot(aligned.sigma, RING_SPREAD))) if aligned.sure else None
    warnings = (*evidence.warnings, *complaints(sound))
    return replace(evidence, spectra=spectra, audio_delay=delay, warnings=warnings), bands, aligned, turning


def _unused(evidence: Evidence, why: str) -> tuple[Evidence, None, None, list[AngleTrack]]:
    return replace(evidence, warnings=(*evidence.warnings, why)), None, None, []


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


def _silent(sound: Sound, tracks: list[AngleTrack]) -> bool:
    """Only while the film ran. `_one_way` keeps a little more, and a hiss out there says nothing about the turning."""
    since, until = min(t.t[0] for t in tracks), max(t.t[-1] for t in tracks)
    filmed = sound.samples[(sound.t >= since) & (sound.t <= until)]
    return not len(filmed) or np.ptp(filmed) < SILENT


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
