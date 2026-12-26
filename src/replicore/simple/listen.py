"""Sound -> power against cycles per turn of a visible shaft.

A hand never turns a crank evenly, which smears every tone. Measuring sound against shaft angle instead of time undoes
that: a mesh tone becomes a sharp line at the tooth count, whatever the speed did.
"""

from __future__ import annotations

from dataclasses import replace

import numpy as np
from scipy.ndimage import percentile_filter
from scipy.signal import butter, find_peaks, resample_poly, sosfiltfilt

from ..clip import Clip, Sound
from ..evidence import AngleTrack, Evidence, OrderPeak, OrderSpectrum

MAX_ORDER = 420
# Tooth knocks ring the case at several kHz. The envelope of each band pulses once per tooth even when the phone has
# filtered out the mesh tone itself.
BANDS = ((400, 1200), (1200, 3000), (3000, 7000))
ENVELOPE_RATE = 6000
SILENT = 1e-4  # a phone's quietest noise moves more than this


def listen(clip: Clip, evidence: Evidence) -> Evidence:
    if evidence.action == "reverse":
        return evidence  # its tones start over at every stroke, so they'd say less than they seem to
    turning = [t for t in evidence.tracks if t.turns >= 2]
    if not turning:
        return replace(evidence, warnings=(*evidence.warnings, "No part turned twice, so the sound wasn't used."))
    sound = clip.sound()
    first, last = min(t.t[0] for t in turning), max(t.t[-1] for t in turning)
    heard = sound.samples[(sound.t >= first) & (sound.t <= last)]
    if not len(heard) or np.ptp(heard) < SILENT:
        warning = "There is no sound while the parts turn, so only the picture was used. Check that the microphone was on."
        return replace(evidence, warnings=(*evidence.warnings, warning))
    return replace(evidence, spectra=tuple(order_spectrum(sound, t) for t in turning))


def order_spectrum(sound: Sound, track: AngleTrack) -> OrderSpectrum:
    turns = np.abs(track.angle - track.angle[0]) / (2 * np.pi)
    turns = np.maximum.accumulate(turns) + np.arange(len(turns)) * 1e-9
    per_turn = 2.5 * MAX_ORDER
    even = np.arange(turns[0], turns[-1], 1 / per_turn)
    when = np.interp(even, turns, track.t)
    window = np.hanning(len(even))
    size = 4 * len(even)  # zero padding, so a line can't fall between two bins
    orders = np.fft.rfftfreq(size, 1 / per_turn)
    keep = orders <= MAX_ORDER
    levels = []
    for signal, t in _signals(sound):
        x = np.interp(when, t, signal)
        power = np.abs(np.fft.rfft((x - x.mean()) * window, size)[keep]) ** 2
        levels.append(power / _floor(power, orders[keep]))
    level_db = 10 * np.log10(np.mean(levels, axis=0) + 1e-12)
    resolution = 1 / (turns[-1] - turns[0])
    return OrderSpectrum(track.part, orders[keep], level_db, resolution, _peaks(orders[keep], level_db, resolution))


def _signals(sound: Sound):
    """The low end as it is, then the loudness envelope of each band, all at a rate that is cheap to work with."""
    down = max(1, round(sound.rate / ENVELOPE_RATE))
    n = len(range(0, len(sound.samples), down))
    t = sound.start + np.arange(n) * down / sound.rate
    x = sound.samples.astype(float)
    yield resample_poly(x, 1, down)[:n], t
    for lo, hi in BANDS:
        if hi >= sound.rate / 2:
            continue  # recorded too coarsely to hold this band
        band = sosfiltfilt(butter(3, [lo, hi], "bandpass", fs=sound.rate, output="sos"), x)
        # Square root of the envelope: one loud bump shouldn't drown hundreds of quiet teeth.
        yield np.sqrt(np.maximum(resample_poly(np.abs(band), 1, down)[:n], 0)), t


def _floor(power: np.ndarray, orders: np.ndarray, width: float = 12.0) -> np.ndarray:
    """Typical power of the bins within a few orders: the median, which narrow lines can't move."""
    step = 8
    coarse = power[: len(power) // step * step].reshape(-1, step).mean(axis=1)
    size = max(3, int(width / (orders[1] - orders[0]) / step))
    smooth = percentile_filter(coarse, 40, size=size, mode="nearest")
    return np.interp(np.arange(len(power)), (np.arange(len(coarse)) + 0.5) * step, smooth) + 1e-30


def _peaks(orders: np.ndarray, level_db: np.ndarray, resolution: float, least_db: float = 12.0):
    step = orders[1] - orders[0]
    at, info = find_peaks(level_db, height=least_db, distance=max(1, int(1.5 * resolution / step)))
    strongest = at[np.argsort(-info["peak_heights"])][:60]
    return tuple(
        OrderPeak(float(orders[i]), resolution / 4, float(level_db[i])) for i in sorted(strongest) if orders[i] > 0.5
    )
