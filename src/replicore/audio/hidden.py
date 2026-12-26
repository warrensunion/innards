"""The turning of a hidden shaft, heard as a pattern in how hard each tooth knocks.

No two teeth are quite alike. In a mesh between a visible wheel and a hidden one, the strength of the knocks repeats
every turn of the visible wheel and, separately, every turn of the hidden one: after as many knocks as it has teeth. So
each knock is measured, and each tooth count the hidden wheel could have is asked how much of the strengths it explains.

Things that repeat without any hidden unevenness have to go first, or they look like an answer:
- the visible shafts' own turns, whose uneven teeth are heard in both meshes;
- the other mesh. Its knocks fall between these ones at places that repeat as well, even if every tooth is perfect. If
  the two tooth counts on the hidden shaft share no factor, those places repeat exactly as an uneven wheel would, so the
  whole pattern has to go, and such a wheel can't be heard this way. The tones alone settle its tooth count.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from math import lcm

import numpy as np
from scipy.linalg import cho_factor, cho_solve, cholesky, eigh, solve_triangular, toeplitz
from scipy.sparse import csr_array, diags_array
from scipy.special import logsumexp

from .bands import Bands

PARTNERS = np.arange(8, 81)
SAMPLES = 24  # looks at each envelope per tooth
HARMONICS = 4
LEAST_TURNS = 2.5  # a pattern has to come round a few times to be a pattern
# How uneven a hidden wheel is compared with the visible ones: a lognormal spread around the same.
SPREAD = 0.5
UNHEARD = 0.3  # chance that a whole hidden shaft leaves no trace even so
# And that one wheel doesn't, on a shaft that can be heard. In small machines both are often one moulded part, and then they're
# alike. But a cut steel pinion pressed into a moulded wheel is common too. This is a guess from that, not fitted to any score.
TOO_EVEN = 0.2
SHARES = (0.0, 0.003, 0.01, 0.03, 0.1, 0.3, 1.0, 3.0)  # sizes of a pattern tried, against the noise
SMALLER = (0.0, 0.1, 0.3, 1.0)  # sizes of the mixtures tried beside a wheel, against the best without one
LONGEST_MIXTURE = 400  # knocks. A wheel of 80 or fewer gets at most a fifth of the strength of a longer one
BEATS = 5  # cycles per knock up to which another tone's harmonics leak in strongly, and rise and fall with the hand
DRIFT = 1  # slow changes allowed in each of those. Left in, they sit beside the beat and look like whichever wheel is near
MOST_BEATS = PARTNERS[-1] // 2  # harmonics that make up any pattern that comes round within a hidden wheel's teeth


@dataclass(frozen=True)
class Rhythm:
    """What the knocks of one mesh say about the wheel on its far side.

    Only for choosing between tooth counts that the tones allow. The count the tones settle on their own scores about 0,
    and counts they rule out can score higher.

    Not ready to rely on. In short clips it's still too sure of itself: docs/swarm/results/04-audio.md has the numbers.
    """

    reference: str  # the visible shaft whose wheel is in the mesh
    teeth: int  # on that wheel, so the order of the tone
    partner: np.ndarray  # tooth counts tried for the other wheel
    log_odds: np.ndarray  # that it has this many, if its teeth are uneven enough to hear, against teeth too even. See together
    unevenness: float  # of the visible wheel, as a share of a knock's strength
    noise: float  # what no turning explains, the same way


def together(*wheels: np.ndarray) -> np.ndarray:
    """Log odds of the wheels on one hidden shaft, against hearing none of them.

    wheels: for each wheel, its log odds for the count that each choice gives it, added up over every clip of the machine. Always
    go through this, once, also for a single mesh. Adding meshes up without it counts silence once per wheel, and going through it
    once per clip counts it once per clip. Either way ties break without any sound of a hidden wheel, because the smallest pair in
    a tie can't be ruled out."""
    each = [np.logaddexp(np.log(TOO_EVEN), np.log(1 - TOO_EVEN) + w) for w in wheels]
    return np.logaddexp(np.log(UNHEARD), np.log(1 - UNHEARD) + sum(each))


def strengths(bands: Bands, t: np.ndarray, turns: np.ndarray, teeth: int, speed: float) -> tuple[np.ndarray, np.ndarray]:
    """Strength of every knock, 1 on average, and the turns of the shaft at each. t, turns: when the shaft was where."""
    bands = bands.below(10 * teeth * speed)  # SAMPLES looks per tooth can hold 12 waves
    first, last = np.ceil(np.interp(bands.t[0], t, turns) * teeth), np.floor(np.interp(bands.t[-1], t, turns) * teeth)
    count = int(last - first) - 1
    most = min(HARMONICS, max(1, int(0.4 / np.median(np.diff(bands.t)) / (speed * teeth))))
    around = np.arange(-SAMPLES, SAMPLES)
    # Two teeth wide, fading to nothing where the neighbours knock. A sharp cut would turn the other mesh's knocks into
    # steps, which repeat with the hidden shaft and look like uneven teeth.
    wave = np.exp(-2j * np.pi * np.outer(around, np.arange(1, most + 1)) / SAMPLES) * (0.5 + 0.5 * np.cos(np.pi * around / SAMPLES))[:, None]
    grid = np.interp((first + np.arange((count + 2) * SAMPLES) / SAMPLES) / teeth, turns, t)
    rows = np.array([np.interp(grid, bands.t, signal) for signal in bands.signals[1:]])
    folded = rows[:, : (count + 1) * SAMPLES].reshape(len(rows), count + 1, SAMPLES).mean(axis=1)
    lead = np.fft.fft(folded, axis=1)[:, 1]
    lead = (lead * np.abs(lead) / rows.var(axis=1)).sum()
    shift = int(round(-np.angle(lead) / (2 * np.pi) * SAMPLES)) % SAMPLES  # where in the tooth the knock is loudest
    looks = []
    for row in rows:
        near = np.lib.stride_tricks.sliding_window_view(row, 2 * SAMPLES)[shift :: SAMPLES][:count]
        c = near @ wave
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
    return looks @ weight, (first + 1 + shift / SAMPLES + np.arange(count)) / teeth


def rhythm(knock: np.ndarray, shafts: list[tuple[np.ndarray, int | None]], others: list[tuple[float, list[int]]]):
    """Log odds of every partner, the visible wheel's unevenness, and the noise. None if there are too few knocks.

    knock: strength of each. shafts: turns of each visible shaft at each knock, and how many teeth its wheel has if it is
    in this mesh. others: for every other tone, how often it sounds per knock, which the gears keep exact, and the teeth on
    the visible wheels that make it.
    """
    if len(knock) < 60:
        return None
    beats, rest, faint = [], [], []
    for rate, _ in others:
        cycles = rate * np.arange(len(knock))
        strong = min(int(np.ceil(BEATS / rate)), MOST_BEATS)
        beats += [k * cycles for k in range(1, strong + 1)]
        rest += [k * cycles for k in range(strong + 1, MOST_BEATS + 1)]
        faint.append(_waves(cycles, range(strong + 1, MOST_BEATS + 1)))  # in case the clip is too short to take out the rest
    steady = _steady([turns for turns, _ in shafts], beats, rest, len(knock) // 5)
    knock = _without_bumps(knock, steady)
    near, far = [], []
    for turns, teeth in shafts:
        if teeth:
            near.append(_places(np.arange(len(knock)), teeth))
        else:
            per_turn = len(knock) / abs(turns[-1] - turns[0])
            far.append(_waves(turns, range(1, 1 + int(np.clip(per_turn / 2, MOST_BEATS, 60)))))
    mixtures = _mixtures([n for _, n in shafts if n], others, len(knock))
    # Each with a size of its own. A tone can fit whole teeth on both visible shafts, when only one of them is in this mesh.
    kinds = near + [np.column_stack(x) for x in (far, faint) if x] + [_places(np.arange(len(knock)), n) for n in mixtures]
    scale = float(np.std(knock))
    y, white = knock / scale, None
    for _ in range(2):  # first as if the noise were new at every knock, then with what that leaves
        q = _basis(steady if white is None else white @ steady)
        clear = lambda x: (x if white is None else white @ x) - q @ (q.T @ (x if white is None else white @ x))
        y1, kinds1 = clear(y), [clear(x) for x in kinds]
        *sizes, noise = _variances(y1, kinds1)
        along, pull, _ = _undo(q, y1, kinds1, sizes, noise)
        if white is None:
            white = _whitener(pull)
    # The mixtures' sizes were fitted without a hidden wheel, so they take the credit for one that fits the same places. For those
    # wheels, average over smaller mixtures, with the wheel and without.
    known = len(kinds) - len(mixtures)
    smaller = [_undo(q, y1, kinds1, [*sizes[:known], *(x * v for v in sizes[known:])], noise) for x in SMALLER] if mixtures else []
    odds = np.zeros(len(PARTNERS))
    steps = np.linspace(-2, 2, 9)
    prior = np.exp(-0.5 * steps**2) / np.exp(-0.5 * steps**2).sum()
    visible = max(sizes[: len(near)])
    size = visible * np.exp(2 * SPREAD * steps)
    for i, teeth in enumerate(PARTNERS):
        if len(knock) < LEAST_TURNS * teeth:
            continue
        number = np.arange(len(knock))
        place = csr_array((np.ones(len(number)), (number % teeth, number)), (teeth, len(number))) @ white.T
        if any(n % teeth == 0 for n in mixtures):
            fits = np.array([fit for *_, fit in smaller])
            odds[i] = logsumexp([_gain(place, *x, noise, size, prior) + fit for *x, fit in smaller]) - logsumexp(fits)
        else:
            odds[i] = _gain(place, along, pull, noise, size, prior)
    return odds, float(np.sqrt(visible) * scale), float(np.sqrt(noise) * scale)


def _undo(q: np.ndarray, y: np.ndarray, kinds: list[np.ndarray], sizes: list[float], noise: float) -> tuple[np.ndarray, np.ndarray, float]:
    """Undoing the background is the same as taking away its share along a few directions. Those, then what is left of y for
    each knock over the noise, and the log likelihood of y, all but a constant."""
    patterns = np.column_stack([x * np.sqrt(v) for x, v in zip(kinds, sizes)])
    inner = np.linalg.cholesky(noise * np.eye(patterns.shape[1]) + patterns.T @ patterns)
    along = np.column_stack([q, solve_triangular(inner, patterns.T, lower=True).T])
    pull = (y - along @ (along.T @ y)) / noise
    return along, pull, float(-0.5 * (y @ pull) - np.log(np.diag(inner)).sum())


def _gain(place, along: np.ndarray, pull: np.ndarray, noise: float, size: np.ndarray, prior: np.ndarray) -> float:
    """Log odds that the knocks also have a pattern over these places, of one of these sizes."""
    shared = place @ along
    weight, turn = eigh(((place @ place.T).toarray() - shared @ shared.T) / noise)
    weight, score = np.maximum(weight, 0), turn.T @ (place @ pull)
    gain = 1 + size[:, None] * weight
    fit = 0.5 * (size[:, None] * score**2 / gain).sum(axis=1) - 0.5 * np.log(gain).sum(axis=1)
    return float(logsumexp(fit, b=prior))


def _without_bumps(knock: np.ndarray, steady: np.ndarray) -> np.ndarray:
    """Bumps on the case aren't teeth, so whatever stands far out is put back in line."""
    keep = np.ones(len(knock), bool)
    for _ in range(3):
        some = steady[keep]
        square = some.T @ some
        expected = steady @ cho_solve(cho_factor(square + 1e-6 * np.trace(square) * np.eye(len(square))), some.T @ knock[keep])
        rest = np.abs(knock - expected)
        keep = rest < 4 * 1.4826 * np.median(rest[keep])
    return np.where(keep, knock, expected)


def _whitener(rest: np.ndarray, order: int = 4) -> csr_array:
    """Takes away what each knock's noise shares with the few before it, because neighbours overlap and echo."""
    n = len(rest)
    alike = np.array([rest[: n - k] @ rest[k:] for k in range(order + 1)]) / (rest @ rest)
    past = np.linalg.solve(toeplitz(alike[:-1]) + 1e-3 * np.eye(order), alike[1:])
    return csr_array(diags_array([np.ones(n), *(np.full(n - k, -past[k - 1]) for k in range(1, order + 1))], offsets=range(0, -order - 1, -1)))


def _steady(shafts: list[np.ndarray], beside: list[np.ndarray], rest: list[np.ndarray], most: int) -> np.ndarray:
    """What would be there if every tooth were perfect: slow changes, the hand's own rhythm, and the other meshes, which
    get a little louder and quieter as the hand does and over the clip."""
    x = np.linspace(0, np.pi, len(shafts[0]))
    turns = max(abs(s[-1] - s[0]) for s in shafts[:1])
    columns = [np.cos(k * x) for k in range(1 + max(2, int(turns / 2)))]
    waves = [(k * s, 0) for s in shafts for k in (1, 2)] + [(b, k) for b in beside for k in range(1 + DRIFT)]
    waves += [(b + sign * s, 0) for b in beside for s in shafts for sign in (-1, 1)] + [(r, 0) for r in rest]
    for phase, k in waves[: max(0, most - len(columns)) // 2]:
        columns += [np.cos(k * x) * np.cos(2 * np.pi * phase), np.cos(k * x) * np.sin(2 * np.pi * phase)]
    return np.array(columns).T


def _mixtures(wheels: list[int], others: list[tuple[float, list[int]]], knocks: int) -> list[int]:
    """After how many knocks each mixture of two known patterns repeats: a visible wheel's teeth, and where the two meshes knock
    together. Two knocks at once are less than twice as loud, so the patterns multiply as well as add. And the wheel heard
    there may be the other mesh's.

    One that repeats every 132 knocks also looks like a wheel of 66, with half its strength. As a pattern of 132 it doesn't
    hide a real 66, which leaves the other half empty."""
    out = set()
    for rate, teeth in others:
        joint = Fraction(rate).limit_denominator(int(PARTNERS[-1]))
        if abs(rate - joint) * knocks >= 0.25:
            continue
        every = joint.denominator
        out |= {lcm(n, every) for n in (*wheels, *((joint / n).denominator for n in teeth))} - {*wheels, every}
    return sorted(n for n in out if n <= min(LONGEST_MIXTURE, knocks / LEAST_TURNS))


def _basis(x: np.ndarray) -> np.ndarray:
    """Orthonormal columns that span x's, without the ones that repeat others."""
    u, size, _ = np.linalg.svd(x, full_matrices=False)
    return u[:, size > 1e-6 * size[0]]


def _places(number: np.ndarray, teeth: int) -> np.ndarray:
    return (number[:, None] % teeth == np.arange(teeth)[None, :]).astype(float)


def _waves(turns: np.ndarray, harmonics: range) -> np.ndarray:
    """A pattern that repeats each turn and is made of these harmonics, with unit variance at each knock."""
    angle = 2 * np.pi * turns[:, None] * np.array(harmonics, float)
    return np.column_stack([np.cos(angle), np.sin(angle)]) / np.sqrt(max(len(harmonics), 1))


def _variances(y: np.ndarray, kinds: list[np.ndarray]) -> list[float]:
    """How much each kind of pattern varies, the visible wheels' own teeth first, and the noise: most likely values."""
    every = np.column_stack(kinds)
    which = np.repeat(np.arange(len(kinds)), [x.shape[1] for x in kinds])
    square, along, total, size = every.T @ every, every.T @ y, float(y @ y), len(y)

    def cost(shares):
        root = np.sqrt(np.asarray(shares)[which])
        low = cholesky(np.eye(len(root)) + root[:, None] * square * root[None, :], lower=True, check_finite=False)
        half = solve_triangular(low, root * along, lower=True, check_finite=False)
        noise = (total - half @ half) / size
        return size * np.log(noise) + 2 * np.log(np.diag(low)).sum(), noise

    # Shares of the noise. One hardly affects another, so look for them in turn.
    shares = [0.03] + [0.01] * (len(kinds) - 1)
    for i in [*range(len(kinds)), 0]:
        tries = [(*shares[:i], x, *shares[i + 1 :]) for x in SHARES[i == 0 :]]
        shares = list(min(tries, key=lambda x: cost(x)[0]))
    # Then in finer steps. What a size leaves out would pass for a hidden wheel with as many teeth as the visible one.
    for step in (1.8, 1.3):
        for i in range(len(kinds)):
            tries = [(*shares[:i], shares[i] * x, *shares[i + 1 :]) for x in (1.0, step, 1 / step)]
            shares = list(min(tries, key=lambda x: cost(x)[0]))
    noise = cost(shares)[1]
    return [x * noise for x in shares] + [noise]
