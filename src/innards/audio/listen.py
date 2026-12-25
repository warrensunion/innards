"""Sound -> evidence about teeth."""

from __future__ import annotations

from dataclasses import replace

import numpy as np
from scipy.signal import find_peaks

from ..clip import Clip
from ..evidence import AngleTrack, Evidence, OrderPeak, OrderSpectrum
from .align import Aligned, align
from .bands import Bands, split
from .orders import MAX_ORDER, even_angles, power_over_floor

PAD = 4  # so a line can't fall between two bins


def listen(clip: Clip, evidence: Evidence) -> Evidence:
    turning = [t for t in evidence.tracks if t.turns >= 2]
    if not turning:
        return replace(evidence, warnings=(*evidence.warnings, "No part turned twice, so the sound wasn't used."))
    bands = split(clip.sound())
    aligned = align(bands, turning)
    spectra = tuple(order_spectrum(bands, t, aligned) for t in turning)
    return replace(evidence, spectra=spectra)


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
