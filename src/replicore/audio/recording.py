"""Signs that the phone changed the sound: clipping, noise suppression, and gain that moves by itself.

All three are read off the parts of the spectrum the machine leaves alone, where a plain recording holds steady noise.
"""

from __future__ import annotations

import numpy as np
from scipy.ndimage import percentile_filter
from scipy.signal import stft

from ..clip import Sound

FRAME = 0.02  # seconds
BANGS = 0.08  # share of the clip left out because it is the loudest: claps and bumps
CALM = 0.15  # share of the spectrum taken as the machine's quietest
PILED = 1.2  # samples near the top against samples a little below: under 1 unless the tops were cut off
PATCHY = 3.0  # mean square over squared mean of a pitch's power: 2 for steady noise, more once a suppressor has cut holes in it
DIP = 2.7  # dB the background gets quieter now and then: gain is cut after something loud


def complaints(sound: Sound) -> list[str]:
    piled, patchy, dip = signs(sound)
    out = []
    if piled > PILED:
        out.append("The sound is clipped. Film again with the phone a little further away.")
    if patchy > PATCHY:
        out.append("The phone seems to have suppressed noise, which can remove gear tones. Turn that off if you can.")
    elif dip > DIP:
        out.append("The background gets louder and quieter, so the phone may have changed its gain. Don't compare loudness in this clip.")
    return out


def signs(sound: Sound) -> tuple[float, float, float]:
    """How far samples pile up at the top, how patchy the background is, and how far its loudness dips in dB."""
    x = sound.samples.astype(float)
    if not np.any(x):
        return 0.0, 2.0, 0.0
    n = int(FRAME * sound.rate)
    f, _, z = stft(x, sound.rate, nperseg=n, noverlap=n // 2, boundary=None)
    power = np.abs(z[(f > 120) & (f < min(15_000, 0.45 * sound.rate))]) ** 2 + 1e-20
    level = np.log(power).mean(axis=0)  # a bang is loud at every pitch, a knock only where the case rings
    steady = level <= np.quantile(level, 1 - BANGS)
    usual = power[:, steady]
    patchy = np.mean(usual**2, axis=1) / np.mean(usual, axis=1) ** 2
    calm = patchy <= np.quantile(patchy, CALM)
    background = 10 * np.mean(np.log10(power[calm]), axis=0)
    width = int(0.35 / (FRAME / 2))  # a gain change lasts far longer than a frame
    smooth = percentile_filter(background, 25, width)[width // 2 : -width // 2]  # between bangs and knocks
    return _piled(np.abs(x)), float(np.quantile(patchy, CALM)), float(np.median(smooth) - np.quantile(smooth, 0.03))


def _piled(size: np.ndarray) -> float:
    """Fewer and fewer samples reach each higher level, unless something stops them. Compression blurs the edge."""
    top = np.quantile(size, 1 - 3e-5)
    count = np.histogram(size, np.linspace(0.5 * top, 1.04 * top, 19))[0]
    few = 1e-4 * len(size)
    rise = (count[2:] + few) / (np.maximum(count[1:-1], count[:-2]) + few)
    return float(rise[6:].max())
