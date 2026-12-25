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
LEAST_TURNS = 0.2  # a still part seems to turn a tenth of the way round if the phone is nudged
# Two parts turn in step when one angle is a straight line against the other: with at least this r squared, and never
# further off, as a spread in either part's own degrees, than this. A tracker that misses a whole turn is off by about 90.
# Over 60 small synthetic clips, right ratios had 0.997 and 58 degrees or better. Still parts had at most 0.96, and lost
# turns at least 100 degrees. A light that fades over still parts makes both seem to turn in step too, but by 0.82 turns
# at most in about 30 fades, so it only counts once the crank has gone round this far.
IN_STEP, OFF_STEP, GONE_ROUND = 0.99, np.radians(75), 1.0
# Where parts needn't turn in step, one is followed when a single turning picture explains this share of what moves in its
# ring. Still parts got at most 0.56. It is no proof: a sticker much like what's behind it got 0.4 with the right angle.
FOLLOWED = 0.6


def track(clip: Clip) -> Evidence:
    tracks, agreement = _tracks(clip)
    good = _followed(clip.info.action, tracks, agreement)
    warnings = tuple(
        f"Couldn't see the {t.part} turn. It may stand still, turn too little, or be hidden." for t in tracks if t.part not in good
    )
    return Evidence(clip.folder.name, clip.info.action, tuple(t for t in tracks if t.part in good), warnings=warnings)


def _followed(action: str, tracks: list[AngleTrack], agreement: list[float]) -> set[str]:
    """The parts whose angle can be believed. For the others it would be made of noise.

    Noise doesn't turn in step with anything, so a part that turns in step with the crank was followed, and so was the
    crank, however poor the picture. While the crank turns steadily gears keep them in step, so of the parts that aren't,
    at most the clearest is right.
    """
    steady = action in ("crank_steady", "crank_slow")
    least = {"crank": GONE_ROUND} if steady else {}
    far = {t.part: (t, a) for t, a in zip(tracks, agreement) if t.turns >= least.get(t.part, LEAST_TURNS)}
    together = set()
    if "crank" in far and far["crank"][0].turns >= GONE_ROUND:
        together = {name for name, (t, _) in far.items() if name != "crank" and _in_step(far["crank"][0], t)}
        together |= {"crank"} if together else set()
    clear = sorted((name for name in far if far[name][1] >= FOLLOWED), key=lambda name: far[name][1])
    if steady:
        return together or set(clear[-1:])
    return together | set(clear)


def _in_step(a: AngleTrack, b: AngleTrack) -> bool:
    if np.corrcoef(a.angle, b.angle)[0, 1] ** 2 < IN_STEP:
        return False
    slope, start = np.polyfit(a.angle, b.angle, 1)
    off = np.std(b.angle - slope * a.angle - start)
    return bool(max(off, off / abs(slope)) <= OFF_STEP)


def _tracks(clip: Clip) -> tuple[list[AngleTrack], list[float]]:
    """The angle of every part, right or not, and how well its picture agreed with itself."""
    parts = [p for p in clip.info.parts if p.kind == "rotation"]
    if not parts:
        return [], []
    count = sum(1 for _ in clip.frames(gray=True))
    some = [image for i, (_, image) in enumerate(clip.frames()) if i % max(1, count // SAMPLES) == 0]
    parts = [_recentre(p, some) for p in parts]
    maps = [_polar_map(p.centre, p.radius) for p in parts]
    still = [_background(some, m) for m in maps]
    times, spectra = [], [[] for _ in parts]
    for t, image in clip.frames():
        times.append(t)
        for m, background, out in zip(maps, still, spectra):
            out.append(_spectrum(image, m, background))
    aligned = [_align(np.array(s)) for s in spectra]
    tracks = [_finish(p, np.array(times), shifts) for p, (shifts, _) in zip(parts, aligned)]
    return tracks, [agreement for _, agreement in aligned]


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
    everything = np.mean(np.sum(np.abs(spectra) ** 2, axis=(1, 2, 3)))
    return shifts, float(np.sum(np.abs(reference) ** 2) / everything) if everything else 0.0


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
