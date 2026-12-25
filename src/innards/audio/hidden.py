"""The turning of a hidden shaft, heard as a pattern in how hard each tooth knocks.

No two teeth are quite alike. In a mesh between a visible wheel and a hidden one, the strength of the knocks repeats
every turn of the visible wheel and, separately, every turn of the hidden one: after as many knocks as it has teeth. So
each knock is measured, and each tooth count the hidden wheel could have is asked how much of the strengths it explains.

Things that repeat without any hidden unevenness have to go first, or they look like an answer:
- the visible shafts' own turns;
- the other mesh. Its knocks fall between these ones at places that repeat as well, even if every tooth is perfect.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.linalg import cho_factor, cho_solve, eigh

from .bands import Bands

PARTNERS = np.arange(8, 81)
SAMPLES = 24  # looks at each envelope per tooth
HARMONICS = 4
LEAST_TURNS = 2.5  # a pattern has to come round a few times to be a pattern
# How uneven a hidden wheel is compared with the visible ones: a lognormal spread around the same.
SPREAD = 0.5
UNHEARD = 0.3  # chance that a hidden wheel leaves no trace even so


@dataclass(frozen=True)
class Rhythm:
    """What the knocks of one mesh say about the wheel on its far side."""

    reference: str  # the visible shaft whose wheel is in the mesh
    teeth: int  # on that wheel, so the order of the tone
    partner: np.ndarray  # tooth counts tried for the other wheel
    log_odds: np.ndarray  # that the other wheel has this many, against hearing no other wheel at all
    unevenness: float  # of the visible wheel, as a share of a knock's strength
    noise: float  # what no turning explains, the same way


def strengths(bands: Bands, t: np.ndarray, turns: np.ndarray, teeth: int, speed: float) -> tuple[np.ndarray, np.ndarray]:
    """Strength of every knock, 1 on average, and the turns of the shaft at each. t, turns: when the shaft was where."""
    first, last = np.ceil(np.interp(bands.t[0], t, turns) * teeth), np.floor(np.interp(bands.t[-1], t, turns) * teeth)
    count = int(last - first)
    place = (first + (np.arange(count * SAMPLES) + 0.5) / SAMPLES) / teeth
    when = np.interp(place, turns, t)
    most = min(HARMONICS, max(1, int(0.4 / np.median(np.diff(bands.t)) / (speed * teeth))))
    wave = np.exp(-2j * np.pi * np.outer(np.arange(SAMPLES), np.arange(1, most + 1)) / SAMPLES)
    looks = []
    for signal in bands.signals[1:]:
        c = np.interp(when, bands.t, signal).reshape(count, SAMPLES) @ wave
        middle = c.mean(axis=0)
        looks.append((c * np.conj(middle)).real / np.abs(middle) ** 2)
    looks = np.concatenate(looks, axis=1)
    # Every look has the same signal, so the quietest mix whose weights add up to 1 keeps all of it.
    usual = np.median(looks, axis=0)
    spread = 1.4826 * np.median(np.abs(looks - usual), axis=0) + 1e-9
    calm = np.clip(looks, usual - 4 * spread, usual + 4 * spread)
    cover = np.cov(calm.T).reshape(looks.shape[1], -1)
    cover += np.diag(0.05 * np.diag(cover) + 1e-9)
    weight = np.linalg.solve(cover, np.ones(len(cover)))
    weight /= weight.sum()
    return looks @ weight, (first + np.arange(count) + 0.5) / teeth


def rhythm(knock, own, other, beside: list[np.ndarray], reference: str, teeth: int) -> Rhythm | None:
    """knock: strength of each. own, other: turns of the mesh's visible shaft and of the other visible shaft at each.
    beside: phase in cycles, at each knock, of other tones that could leak in."""
    steady = _steady(own, other, beside)
    keep = np.ones(len(knock), bool)
    for _ in range(3):  # bumps on the case aren't teeth
        fit = np.linalg.lstsq(steady[keep], knock[keep], rcond=None)[0]
        rest = knock - steady @ fit
        keep = np.abs(rest) < 4 * 1.4826 * np.median(np.abs(rest[keep]))
    q, _ = np.linalg.qr(steady[keep])
    clear = lambda x: x - q @ (q.T @ x)
    y = clear(knock[keep])
    if len(y) < 60:
        return None
    number = np.floor(own * teeth).astype(int)[keep]
    seen = clear(_places(number, teeth))
    knocks_per_turn = abs((own[-1] - own[0]) / (other[-1] - other[0])) * teeth
    far = clear(_waves(other[keep], min(int(knocks_per_turn / 2), 60)))
    scale = float(np.std(y))
    y = y / scale
    v, o, n = _variances(y, seen, far)
    base = _Background(np.column_stack([seen * np.sqrt(v), far * np.sqrt(o)]), n)
    odds = np.full(len(PARTNERS), 0.0)
    sizes = np.exp(SPREAD * np.linspace(-2, 2, 9))
    prior = np.exp(-0.5 * np.linspace(-2, 2, 9) ** 2)
    prior /= prior.sum()
    pull = base.solve(y)
    for i, teeth_there in enumerate(PARTNERS):
        if len(number) and (number[-1] - number[0]) < LEAST_TURNS * teeth_there:
            continue
        z = clear(_places(number, teeth_there))
        lam, vec = eigh(z.T @ base.solve(z))
        lam, score = np.maximum(lam, 0), vec.T @ (z.T @ pull)
        size = v * sizes**2
        gain = 1 + size[:, None] * lam[None, :]
        fit = 0.5 * (size[:, None] * score[None, :] ** 2 / gain).sum(axis=1) - 0.5 * np.log(gain).sum(axis=1)
        top = fit.max()
        odds[i] = np.logaddexp(np.log(1 - UNHEARD) + top + np.log(prior @ np.exp(fit - top)), np.log(UNHEARD))
    return Rhythm(reference, teeth, PARTNERS, odds, float(np.sqrt(v) * scale), float(np.sqrt(n) * scale))


def _steady(own: np.ndarray, other: np.ndarray, beside: list[np.ndarray]) -> np.ndarray:
    """What would be there if every tooth were perfect: slow changes, the hand's own rhythm, and the other mesh."""
    x = np.linspace(0, np.pi, len(own))
    turns = abs(own[-1] - own[0])
    columns = [np.cos(k * x) for k in range(1 + max(2, int(turns / 2)))]
    for phase in [own, 2 * own, other, 2 * other, *beside]:
        columns += [np.cos(2 * np.pi * phase), np.sin(2 * np.pi * phase)]
    return np.array(columns).T


def _places(number: np.ndarray, teeth: int) -> np.ndarray:
    return (number[:, None] % teeth == np.arange(teeth)[None, :]).astype(float)


def _waves(turns: np.ndarray, most: int) -> np.ndarray:
    """A pattern that repeats each turn, for a wheel whose tooth count isn't known, with unit variance at each knock."""
    k = np.arange(1, most + 1)
    angle = 2 * np.pi * turns[:, None] * k
    return np.column_stack([np.cos(angle), np.sin(angle)]) / np.sqrt(max(most, 1))


class _Background:
    """Covariance of the strengths without the hidden wheel: a few patterns plus noise that is new at every knock."""

    def __init__(self, patterns: np.ndarray, noise: float):
        self.patterns, self.noise = patterns, noise
        self.inner = cho_factor(noise * np.eye(patterns.shape[1]) + patterns.T @ patterns)

    def solve(self, x: np.ndarray) -> np.ndarray:
        return (x - self.patterns @ cho_solve(self.inner, self.patterns.T @ x)) / self.noise


def _variances(y: np.ndarray, seen: np.ndarray, far: np.ndarray) -> tuple[float, float, float]:
    """How uneven the visible wheel is, how much repeats with the other visible shaft, and the rest: most likely values."""
    both = np.column_stack([seen, far])
    square, along, total, size = both.T @ both, both.T @ y, float(y @ y), len(y)
    cut = seen.shape[1]
    best = (np.inf, 0.0, 0.0, 1.0)
    for v in (0.003, 0.01, 0.03, 0.1, 0.3, 1.0, 3.0):  # shares of the noise
        for o in (0.0, 0.03, 0.1, 0.3, 1.0):
            root = np.sqrt(np.r_[np.full(cut, v), np.full(len(along) - cut, o)])
            inner = np.eye(len(root)) + root[:, None] * square * root[None, :]
            low = np.linalg.cholesky(inner)
            half = np.linalg.solve(low, root * along)
            noise = (total - half @ half) / size
            cost = size * np.log(noise) + 2 * np.log(np.diag(low)).sum()
            if cost < best[0]:
                best = (cost, v * noise, o * noise, noise)
    return best[1:]
