"""Line the sound up with the picture, using only how sharp the sound's tones become.

A tone made by teeth keeps a fixed number of cycles per turn. If the sound lags the picture, or the tracked angle is off
by a little that repeats every turn, the tone wanders whenever the hand speeds up or slows down, and its line smears. So
the best delay and angle correction are the ones that gather the most power into the lines. A crank turned at a constant
speed shows nothing about the delay, and doesn't need it.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np
from scipy.optimize import minimize

from ..evidence import AngleTrack
from .bands import Bands
from .orders import MAX_ORDER, even_angles, power_over_floor, top_hz

LONGEST = 0.1  # seconds of delay searched either way
USUAL_DELAY = 0.05  # one standard deviation, before listening
USUAL_WOBBLE = np.radians(0.5)  # the same for each part of the angle error: a centre 1% of the radius off
MOST_WOBBLE, MOST_LEFT = np.radians(5), np.radians(1)  # bigger differences between two shafts aren't tracking errors
LINES = 14  # strongest lines used
ASIDE = 2.5  # cycles per turn between them
BLOCKS = 16  # pieces per turn
SLOWEST = 6  # cycles per turn: slower than this, loudness follows the hand and not the teeth
FASTEST = 600  # cycles per second looked at in the coarse search, but always up to 100 per turn
TRUST = 0.02  # how much a unit of gathered power counts: the noise around a line rises and falls with the line itself
STARTS = (-0.012, -0.004, 0.004, 0.012)  # seconds either side of the best of the coarse search
WAVES = (1, 2)  # the error may repeat once and twice per turn
UNEXPLAINED = np.radians(0.02)  # mismatch of sound and angle left after the best fit, typical of tuning clips, fast and slow


@dataclass(frozen=True)
class Aligned:
    delay: float
    sigma: float  # of the delay
    wobble: dict[str, np.ndarray]  # by part: cosine and sine of the angle error, once per turn, then twice
    rival: float  # sharpness at the best delay somewhere else, as a share of the best
    power: float  # of everything that stands out, over noise

    @property
    def sure(self) -> bool:
        return self.sigma < 0.002 and self.rival < 0.9 and self.power > 500 and abs(self.delay) < 0.95 * LONGEST

    def angle(self, track: AngleTrack) -> tuple[np.ndarray, np.ndarray]:
        """When each angle was heard, and the corrected angle."""
        return track.t + self.delay, track.angle + _waves(track.angle) @ self.wobble[track.part]


def _waves(angle: np.ndarray) -> np.ndarray:
    return np.stack([f(k * angle) for k in WAVES for f in (np.cos, np.sin)], axis=-1)


class _Reference:
    """One shaft's tones, cut into short pieces that can be turned and added up again for any delay and correction."""

    def __init__(self, bands: Bands, track: AngleTrack, delay: float):
        per_turn = 1024
        self.track = track
        even, when = even_angles(track.t + delay, track.angle, per_turn, bands.t)
        orders, over = power_over_floor(bands.signals, bands.t, when, per_turn)
        total = over.sum(axis=0)
        peak = np.flatnonzero((total[1:-1] > total[:-2]) & (total[1:-1] >= total[2:])) + 1
        peak = peak[orders[peak] > SLOWEST]
        lines = []
        for i in peak[np.argsort(-total[peak])][:20 * LINES]:
            # An angle error splits a line into several, a turn apart. Only the strongest of them is the line.
            if all(abs(orders[i] - x) > ASIDE for x in lines) and len(lines) < LINES:
                lines.append(orders[i])
        self.lines = np.array(lines)
        at = np.searchsorted(orders, self.lines)
        # Work out each line's pieces for its exact order, which may lie between two bins.
        block = ((even - even[0]) * BLOCKS).astype(int)
        blocks = block[-1] + 1
        self.pieces = np.empty((len(self.lines), len(bands.signals), blocks), complex)
        starts = np.flatnonzero(np.r_[True, np.diff(block) > 0])
        window = np.hanning(len(even))
        rows = np.array([np.interp(when, bands.t, s) for s in bands.signals])
        rows = (rows - rows.mean(axis=1, keepdims=True)) * window
        for i, order in enumerate(self.lines):
            turned = rows * np.exp(-2j * np.pi * order * even)
            self.pieces[i] = np.add.reduceat(turned, starts, axis=1)
        # Power over noise at these lines is known from the spectrum, which fixes the scale.
        self.pieces *= np.sqrt(over[:, at].T / np.abs(self.pieces.sum(axis=2)) ** 2)[..., None]
        middle = when[np.minimum(starts + per_turn // BLOCKS // 2, len(when) - 1)]
        angle = np.interp(middle - delay, track.t, track.angle)
        far = 1.5 / BLOCKS / abs(np.polyfit(track.t, track.angle, 1)[0]) * 2 * np.pi + 0.05  # seconds, so jitter averages out
        speed = (np.interp(middle - delay + far, track.t, track.angle) - np.interp(middle - delay - far, track.t, track.angle)) / (2 * far)
        # The sound at `middle` was made when the shaft stood at angle(middle - delay) + wobble.
        self.effect = np.column_stack([-speed, _waves(angle)]) * np.sign(track.angle[-1] - track.angle[0])
        # A hand that speeds up once or twice every turn makes a delay look like an angle error. Only the rest of its changes,
        # in radians per second, tell the two apart.
        weight = np.sqrt(np.hanning(len(middle) + 2)[1:-1])[:, None]
        same = np.column_stack([np.ones(len(middle)), self.effect[:, 1:]]) * weight
        rest = self.effect[:, :1] * weight
        rest = rest - same @ np.linalg.lstsq(same, rest, rcond=None)[0]
        self.telling = float(np.sqrt((rest**2).sum() / (weight**2).sum()))

    def gathered(self, change: np.ndarray) -> tuple[float, np.ndarray]:
        """Power in the lines over noise after changing the delay and wobble, and its slope."""
        turn = np.exp(-1j * self.lines[:, None] * (self.effect @ change)[None, :])
        parts = self.pieces * turn[:, None, :]
        total = parts.sum(axis=2)
        slope = -1j * self.lines[:, None, None] * (parts @ self.effect)
        return float((np.abs(total) ** 2).sum()), 2 * (np.conj(total)[..., None] * slope).real.sum(axis=(0, 1))


def sharpness(bands: Bands, track: AngleTrack, delay: float, wobble: np.ndarray) -> float:
    """Power over noise in every bin that stands out."""
    angle = track.angle + _waves(track.angle) @ wobble
    top = _coarse_top(track)
    per_turn = 2.4 * top
    even, when = even_angles(track.t + delay, angle, per_turn, bands.t)
    orders, over = power_over_floor(bands.signals, bands.t, when, per_turn, top=top)
    # Noise adds up to 2 for each band, give or take 2, and its strongest bin among thousands reaches about this.
    least = 2 * len(over) + 10 * np.sqrt(len(over))
    return float(np.maximum(over[:, orders > SLOWEST].sum(axis=0) - least, 0).sum())


def _coarse_top(track: AngleTrack) -> float:
    return float(np.clip(FASTEST * (track.t[-1] - track.t[0]) / track.turns, 100, 250))


def align(bands: Bands, tracks: list[AngleTrack]) -> Aligned:
    wobble = _agree(tracks)
    coarse = {t.part: bands.below(top_hz(t, _coarse_top(t))) for t in tracks}
    fine = {t.part: bands.below(top_hz(t, MAX_ORDER)) for t in tracks}
    grid = np.arange(-LONGEST, LONGEST + 1e-9, _step(tracks))
    total = np.sum([[sharpness(coarse[t.part], t, d, wobble[t.part]) for d in grid] for t in tracks], axis=0)
    delay = float(grid[total.argmax()])
    for starts in (STARTS, (0.0,)):  # the second time, the lines are picked from a spectrum that is already sharp
        heard = [_Reference(fine[t.part], replace(t, angle=t.angle + _waves(t.angle) @ wobble[t.part]), delay) for t in tracks]
        change, spread = _climb(heard, wobble, delay, starts)
        delay += change[0]
        wobble = {t.part: wobble[t.part] + change[1 + 2 * len(WAVES) * i :][: 2 * len(WAVES)] for i, t in enumerate(tracks)}
    spread = float(np.hypot(spread, UNEXPLAINED / (max(h.telling for h in heard) + 1e-9)))
    elsewhere = total[np.abs(grid - grid[total.argmax()]) > 0.02].max()
    return Aligned(delay, spread, wobble, float(elsewhere / total.max()), float(total.max()))


def _agree(tracks: list[AngleTrack]) -> dict[str, np.ndarray]:
    """Two shafts geared together keep one ratio, so whatever repeats with one of them and not the other is that one's
    error. If their turns come round together the blame is split, and the sound has to settle it."""
    nothing = {t.part: np.zeros(2 * len(WAVES)) for t in tracks}
    if len(tracks) != 2:
        return nothing
    a, b = tracks
    if len(a.t) != len(b.t) or not np.allclose(a.t, b.t):
        return nothing
    ratio = np.polyfit(a.angle, b.angle, 1)[0]
    columns = np.column_stack([np.ones(len(a.t)), a.angle, ratio * _waves(a.angle), -_waves(b.angle)])
    noise = np.hypot(ratio * np.median(a.sigma), np.median(b.sigma)) + 1e-4
    hold = np.diag(np.r_[0, 0, np.full(columns.shape[1] - 2, noise / USUAL_WOBBLE)])
    fit = np.linalg.lstsq(np.vstack([columns, hold]), np.r_[b.angle, np.zeros(len(hold))], rcond=None)[0]
    left = np.std(b.angle - columns @ fit)
    if left > MOST_LEFT * np.hypot(ratio, 1) or np.abs(fit[2:]).max() > MOST_WOBBLE:
        return nothing  # something between them slips, or it isn't gears
    cut = 2 + 2 * len(WAVES)
    return {a.part: fit[2:cut], b.part: fit[cut:]}


def _step(tracks: list[AngleTrack]) -> float:
    """Seconds of delay that turn a tone of order 60 by about half a radian where the hand's speed is off its average."""
    change = max(np.std(np.gradient(t.angle, t.t)) * 60 / max(t.turns, 1) * min(x.turns for x in tracks) for t in tracks)
    return float(np.clip(0.5 / (change + 1e-9), 0.003, 0.008))


def _climb(heard: list[_Reference], wobble: dict, delay: float, starts) -> tuple[np.ndarray, float]:
    """Best change of the delay and of every wobble, and the delay's spread."""
    waves = 2 * len(WAVES)
    before = np.concatenate([wobble[h.track.part] for h in heard])
    scale = np.r_[USUAL_DELAY, np.full(len(before), USUAL_WOBBLE)]

    def cost(x):
        now = np.r_[delay, before] + x * scale
        value, slope = 0.5 * np.sum((now / scale) ** 2), now / scale
        for i, h in enumerate(heard):
            own = np.r_[0, 1 + i * waves + np.arange(waves)]
            power, up = h.gathered((x * scale)[own])
            value -= TRUST * power
            slope[own] = slope[own] - TRUST * up * scale[own]
        return value, slope

    best = min((minimize(cost, np.r_[d / scale[0], np.zeros(len(before))], jac=True, method="BFGS") for d in starts), key=lambda r: r.fun)
    step = 1e-3
    bend = np.array([(cost(best.x + step * e)[1] - cost(best.x - step * e)[1]) / (2 * step) for e in np.eye(len(best.x))])
    try:
        spread = float(np.sqrt(max(np.linalg.inv((bend + bend.T) / 2)[0, 0], 0)) * scale[0])
    except np.linalg.LinAlgError:
        spread = np.inf
    return best.x * scale, spread
