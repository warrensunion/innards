"""Angle of each visible part, for a phone held still, given roughly where the parts are in the first frame.

Unwrap a ring around the part's centre into a strip where turning is sliding, take away everything that stays put, then
slide each strip to match a reference. Two things would otherwise add an error that repeats every turn and smears the
gear tones: shadows, so strips hold colour without brightness, and a centre that is a few pixels off, so the centre is
moved to where the aligned strips agree best.
"""

from __future__ import annotations

import cv2
import numpy as np
from scipy.optimize import minimize

from ..clip import Clip, VisiblePart
from ..evidence import AngleTrack, Evidence

BINS = 720  # half a degree each
KEEP = 120  # angular frequencies used; detail finer than 3 degrees is mostly compression noise
SAMPLES = 36  # frames used to find the still background and the centre
# A part stands still when its ring strays from its usual look by less than this share of all there is to see. Synthetic
# clips: at most 0.06 standing still, at least 0.70 turning. A part that rocks by up to about 3 degrees counts as still.
STILL = 0.25


def track(clip: Clip) -> Evidence:
    return Evidence(clip.folder.name, clip.info.action, tuple(_tracks(clip)))


def _tracks(clip: Clip) -> list[AngleTrack]:
    parts = [p for p in clip.info.parts if p.kind == "rotation"]
    if not parts:
        return []
    count = sum(1 for _ in clip.frames(gray=True))
    some = [image for i, (_, image) in enumerate(clip.frames()) if i % max(1, count // SAMPLES) == 0]
    still_ones = {p.name for p in parts if _stands_still(p, some)}  # or their noise would be read as turning
    parts = [p if p.name in still_ones else _recentre(p, some) for p in parts]
    maps = [_polar_map(p.centre, p.radius) for p in parts]
    backgrounds = [_background(some, m) for m in maps]
    times, spectra = [], [[] for _ in parts]
    for t, image in clip.frames():
        times.append(t)
        for p, m, background, out in zip(parts, maps, backgrounds, spectra):
            if p.name not in still_ones:
                out.append(_spectrum(image, m, background))
    t = np.array(times)
    return [_at_rest(p, t) if p.name in still_ones else _finish(p, t, _align(np.array(s))[0]) for p, s in zip(parts, spectra)]


def _stands_still(p: VisiblePart, images: list[np.ndarray]) -> bool:
    m = _polar_map(p.centre, p.radius)
    usual = _background(images, m)
    rms = lambda a: float(np.sqrt(np.mean(a**2)))
    moving, there = rms(np.array([_strip(i, m) - usual for i in images])), rms(usual - usual.mean(axis=1, keepdims=True))
    return moving <= STILL * (moving + there)


def _at_rest(p: VisiblePart, t: np.ndarray) -> AngleTrack:
    return AngleTrack(p.name, t, np.zeros(len(t)), np.full(len(t), 1e-4), drift=float(np.radians(3)))


def _polar_map(centre, radius: float, rings: int = 24) -> tuple[np.ndarray, np.ndarray]:
    radii = np.linspace(0.3, 0.95, rings)[:, None] * radius
    angle = np.arange(BINS)[None, :] * 2 * np.pi / BINS
    x = centre[0] + radii * np.cos(angle)
    y = centre[1] - radii * np.sin(angle)  # image y points down, angles go counterclockwise
    return x.astype(np.float32), y.astype(np.float32)


def _strip(image: np.ndarray, m) -> np.ndarray:
    strip = cv2.remap(image, *m, cv2.INTER_LINEAR).astype(np.float32)
    return strip - strip.mean(axis=2, keepdims=True)  # a shadow changes brightness, hardly colour


def _background(images: list[np.ndarray], m) -> np.ndarray:
    return np.median([_strip(i, m) for i in images], axis=0)


def _spectrum(image: np.ndarray, m, background: np.ndarray) -> np.ndarray:
    return np.fft.rfft(_strip(image, m) - background, axis=1)[:, :KEEP].astype(np.complex64)


def _align(spectra: np.ndarray, rounds: int = 3) -> tuple[np.ndarray, float]:
    """Shift of every strip against the first, in bins, and how well the aligned strips agree (1 is perfectly)."""
    turn = 2j * np.pi * np.arange(KEEP) / BINS
    reference = spectra[0]
    for _ in range(rounds):
        match = np.einsum("frkc,rkc->fk", spectra, np.conj(reference))
        match[:, 0] = 0
        shifts = np.array([_peak(c) for c in np.fft.irfft(match, BINS, axis=1)])
        # A strip shifted by s bins has its k-th coefficient turned by exp(-2 pi i k s / BINS). Undo that and average.
        reference = np.einsum("frkc,fk->rkc", spectra, np.exp(turn * shifts[:, None])) / len(spectra)
    agreement = np.sum(np.abs(reference) ** 2) / np.mean(np.sum(np.abs(spectra) ** 2, axis=(1, 2, 3)))
    return shifts, float(agreement)


def _peak(correlation: np.ndarray) -> float:
    """Position of the correlation peak in bins, refined between bins with a parabola."""
    i = int(correlation.argmax())
    left, mid, right = correlation[i - 1], correlation[i], correlation[(i + 1) % BINS]
    bend = left - 2 * mid + right
    return i + (0.5 * (left - right) / bend if bend else 0.0)


def _recentre(p: VisiblePart, images: list[np.ndarray]) -> VisiblePart:
    def disagreement(offset):
        m = _polar_map((p.centre[0] + offset[0], p.centre[1] + offset[1]), p.radius, rings=8)
        background = _background(images, m)
        return -_align(np.array([_spectrum(i, m, background) for i in images]), rounds=2)[1]

    simplex = 0.03 * p.radius * np.array([[-0.6, -0.6], [1.0, 0.0], [0.0, 1.0]])
    best = minimize(
        disagreement, [0, 0], method="Nelder-Mead",
        options={"initial_simplex": simplex, "xatol": 0.2, "fatol": 1e-5, "maxfev": 30},
    ).x
    return VisiblePart(p.name, (p.centre[0] + best[0], p.centre[1] + best[1]), p.radius)


def _finish(p: VisiblePart, t: np.ndarray, shifts: np.ndarray) -> AngleTrack:
    angle = np.unwrap(shifts * 2 * np.pi / BINS)
    # Frame-to-frame noise shows up as jitter in the third difference, which smooth turning barely has.
    jitter = np.median(np.abs(np.diff(angle, 3))) / 0.6745 / np.sqrt(20) if len(angle) > 6 else 0.01
    return AngleTrack(p.name, t, angle, np.full(len(t), max(jitter, 1e-4)), drift=float(np.radians(0.5)))
