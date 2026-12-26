"""How likely each candidate is, given the video's ratio and the sound."""

from __future__ import annotations

import numpy as np

from ..evidence import Evidence, OrderSpectrum
from ..posterior import Candidate, Hypothesis, Posterior
from .search import combined_ratio

PRIOR_NONE = 0.02
MAX_RATIO = 20.0  # "none of these" spreads its bet evenly over ratios up to this, either way round
TEMPER = 0.5  # harmonics of one tone rise and fall together, so they count for less than independent evidence
KEEP = 200
BINOMIAL = np.array([1, 4, 6, 4, 1]) / 16


def weigh(candidates: list[Candidate], evidence: list[Evidence]) -> Posterior:
    ratio, sigma = combined_ratio(evidence)
    spectra = [max(e.spectra, key=lambda s: 1 / s.resolution) for e in evidence if e.spectra]
    sound = LineScore(spectra, ratio)
    logs, looks, heard = [], [], {}
    for c in candidates:
        speed = {name: abs(v) for name, v in c.mechanism.speeds().items()}
        output = c.mechanism.speeds()["output"]
        tones = tuple(sorted({round(order, 6) for _, order in c.mechanism.mesh_orders()}))
        look = round(output, 6), tones
        if look not in heard:
            heard[look] = sound([{"crank": o, "output": o / speed["output"]} for o in tones])
        fit = c.log_tracks
        if fit is None:
            fit = -0.5 * ((output - ratio) / sigma) ** 2 - np.log(sigma * np.sqrt(2 * np.pi))
        logs.append(np.log(1 - PRIOR_NONE) + c.log_prior + fit + heard[look])
        looks.append(look)
    logs = np.array([*logs, np.log(PRIOR_NONE / (2 * MAX_RATIO))])
    p = np.exp(logs - logs.max())
    p /= p.sum()
    groups: dict[tuple, int] = {}
    kept = [
        Hypothesis(candidates[i].mechanism, float(p[i]), groups.setdefault(looks[i], len(groups)))
        for i in np.argsort(-p[:-1])[:KEEP]
    ]
    return Posterior(tuple(kept), float(p[-1]), max(0.0, float(p[:-1].sum() - sum(h.probability for h in kept))))


class LineScore:
    """How much more likely the sound is if a mechanism really makes tones at the given orders, as a log ratio.

    Three things have to hold for a set of tooth counts to score well:

    - its lines are louder than that kind of order usually is. Uneven teeth repeat every turn, so every whole multiple
      of a shaft's own speed carries some sound whatever the tooth counts are, and is judged against its own kind.
    - its harmonics follow a smooth curve. If every other one is much weaker, the real count is twice as high and the
      weak ones only show that neighbouring teeth differ.
    - lines half or a third of the way between them are much weaker. If they aren't, the real count is lower.
    """

    WIDTH = 1.5  # dB per histogram bin
    EDGES = np.arange(-30, 80, WIDTH)

    def __init__(self, spectra: list[OrderSpectrum], ratio: float):
        self.combs = [_Comb(s, ratio, self.WIDTH, self.EDGES) for s in spectra]

    def __call__(self, bases: list[dict[str, float]]) -> float:
        """bases: for each mesh, its order against each visible shaft."""
        return TEMPER * sum(c.score([b[c.reference] for b in bases]) for c in self.combs)


class _Comb:
    def __init__(self, s: OrderSpectrum, ratio: float, width: float, edges: np.ndarray):
        self.reference, self.top = s.reference, s.orders[-1]
        self.step = s.orders[1] - s.orders[0]
        reach = max(1, int(round(s.resolution / self.step)))
        windows = np.lib.stride_tricks.sliding_window_view(np.pad(s.level_db, reach, mode="edge"), 2 * reach + 1)
        self.level = windows.max(axis=1)
        self.width, self.edges, self.reach = width, edges, reach
        output = abs(ratio) if s.reference == "crank" else 1.0  # turns of the output per turn of the reference
        self.kind = np.zeros(len(self.level), int)  # 0 in the gaps, 1 at multiples of the crank, 2 of the output
        for number, speed in ((1, output / abs(ratio)), (2, output)):
            off = np.abs(s.orders / speed - np.round(s.orders / speed)) * speed
            self.kind[off <= s.resolution] = number
        self.chance = np.array([self._chance(self.level[self.kind == k]) for k in range(3)])
        self.known: dict[float, tuple] = {}

    def _chance(self, level: np.ndarray) -> np.ndarray:
        """Density of the level a line-sized window holds at an order of this kind, from this very recording."""
        counts = np.histogram(level, self.edges)[0].astype(float)
        counts = np.convolve(counts, np.exp(-0.5 * (np.arange(-4, 5) / 1.5) ** 2), "same")
        counts += 0.02 * counts.sum() / len(counts) + 1e-9
        return counts / (counts.sum() * self.width)

    def score(self, bases: list[float]) -> float:
        total, taken = 0.0, np.empty(0, int)
        gears = [self._gear(round(b, 6)) for b in bases if b < self.top]
        for cells, worth, start, _, _ in gears:
            total += start + float(worth[~self._near(cells, taken)].sum())  # a line two meshes share counts once
            taken = np.concatenate([taken, cells])
        for cells, _, _, between, drop in gears:
            for m in between:
                free = ~self._near(between[m], taken)
                if free.any():
                    short = max(0.0, 14 - float(np.median(drop[m][free])))
                    total -= min(int(free.sum()), 10) * 0.5 * (short / 7) ** 2
        return total

    def _near(self, cells: np.ndarray, taken: np.ndarray) -> np.ndarray:
        if not len(taken):
            return np.zeros(len(cells), bool)
        return np.abs(cells[:, None] - taken[None, :]).min(axis=1) <= self.reach

    def _gear(self, base: float) -> tuple:
        """Everything about one gear's lines that doesn't depend on the other gears."""
        if base in self.known:
            return self.known[base]
        at = lambda orders: np.minimum(np.round(orders / self.step).astype(int), len(self.level) - 1)
        k = np.arange(1, int(self.top / base) + 1)
        cells = at(k * base)
        seen = self.level[cells]
        # These weights cancel any every-second or every-third pattern, so such a pattern shows up as a misfit.
        curve = np.convolve(np.pad(seen, 2, mode="reflect" if len(seen) > 2 else "edge"), BINOMIAL, "valid")
        bins = np.clip(((seen - self.edges[0]) / self.width).astype(int), 0, self.chance.shape[1] - 1)
        noise = self.chance[self.kind[cells], bins]
        missing = np.minimum(0.1 + 0.1 * (k - 1), 0.8)  # higher harmonics often drown
        worth = np.log(((1 - missing) * _normal(seen - curve, 5.0) + missing * noise) / noise)
        start = -0.5 * ((curve[0] - 25) / 10) ** 2  # how loud a gear's first few lines usually are
        between, drop = {}, {}
        for m in (2, 3):
            part = np.arange(1, int(self.top / base * m) + 1)
            orders = part[part % m != 0] * base / m
            expected = np.interp(orders, k * base, curve)
            loud = expected > 18  # further up, both kinds of line sink into the noise
            between[m] = at(orders[loud])
            drop[m] = expected[loud] - self.level[between[m]]
        self.known[base] = cells, worth, float(start), between, drop
        return self.known[base]


def _normal(x: np.ndarray, sigma: float) -> np.ndarray:
    return np.exp(-0.5 * (x / sigma) ** 2) / (sigma * np.sqrt(2 * np.pi))
