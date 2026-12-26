"""Loudness envelopes of a recording in several frequency bands.

A tooth knock rings the case for a few milliseconds, at pitches nobody knows in advance. Which bands carry the knocks
and which carry the room differs from clip to clip, so every band is kept and later weighed by what it turned out to hold.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np
from scipy.signal import butter, resample_poly, sosfiltfilt

from ..clip import Sound

EDGES = (350, 700, 1200, 2000, 3200, 5000, 8000, 13_000)  # Hz
RATE = 6000  # of the envelopes


@dataclass(frozen=True)
class Bands:
    t: np.ndarray  # clip time of each column
    signals: np.ndarray  # one row for the sound itself below half of RATE, then one per band
    names: tuple[tuple[float, float], ...]

    def below(self, hz: float) -> Bands:
        """Without anything faster than this. Sampled by angle, it would fold back and look like something slower."""
        rate = 1 / (self.t[1] - self.t[0])
        if hz > 0.45 * rate:
            return self
        return replace(self, signals=sosfiltfilt(butter(8, hz, fs=rate, output="sos"), self.signals, axis=1))


def split(sound: Sound) -> Bands:
    down = max(1, round(sound.rate / RATE))
    n = len(range(0, len(sound.samples), down))
    x = sound.samples.astype(float)
    x = x - x.mean()
    rows, names = [resample_poly(x, 1, down)[:n]], [(0.0, sound.rate / down / 2)]
    for low, high in zip(EDGES, EDGES[1:]):
        if high > 0.45 * sound.rate:
            break
        band = sosfiltfilt(butter(3, [low, high], "bandpass", fs=sound.rate, output="sos"), x)
        # Square root of the envelope: one loud bump shouldn't drown hundreds of quiet teeth.
        rows.append(np.sqrt(np.maximum(resample_poly(np.abs(band), 1, down)[:n], 0)))
        names.append((low, high))
    return Bands(sound.start + np.arange(n) * down / sound.rate, np.array(rows), tuple(names))
