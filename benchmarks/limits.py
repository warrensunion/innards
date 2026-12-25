"""What belts, planetary sets and linkages can show from outside, at best. Pure calculation, no clips.

python benchmarks/limits.py
"""

import math

import numpy as np

RATIO, TONE = 1e-3, 3e-3  # how well the ratio and a tone's pitch are known
FRAMES, PIXELS, DEGREES = 300, 0.5, 0.3  # frames in a clip, and tracking noise in each


def belts() -> None:
    a, b = np.meshgrid(np.arange(8, 81), np.arange(8, 81))
    pairs = np.unique((b / a).ravel())
    ratio = np.exp(np.random.default_rng(0).uniform(math.log(0.2), math.log(5), 20_000))
    at = np.clip(np.searchsorted(pairs, ratio), 1, len(pairs) - 1)
    miss = np.minimum(abs(pairs[at] / ratio - 1), abs(pairs[at - 1] / ratio - 1))
    for known in (1e-4, 1e-3):
        print(f"belt: with the ratio known to {known:.2%}, {np.mean(miss < known):.0%} of belts also fit a pair of gears")


def planetary_sets() -> list[tuple[int, int, int]]:
    """Sun teeth, ring teeth and planets for every set that can be put together, with planets that don't touch."""
    return [
        (sun, ring, n)
        for sun in range(8, 41)
        for ring in range(sun + 16, 121, 2)
        for n in (3, 4, 5, 6)
        if (sun + ring) % n == 0 and (sun + ring) / 2 * math.sin(math.pi / n) > (ring - sun) / 2 + 2
    ]


def planetaries() -> None:
    """Sun turned, ring fixed, carrier out, microphone on the case: lines only at multiples of the number of planets."""
    sets = planetary_sets()
    sun, ring, n = np.array(sets, float).T
    ratio = 1 + ring / sun
    lines = [{m * math.floor(r / m + 0.5), m * math.ceil(r / m - 0.5)} for r, m in zip(ring, n)]  # two if it's a tie
    left = []
    for k in range(len(sets)):
        fits = np.flatnonzero(abs(ratio / ratio[k] - 1) < RATIO)
        left.append(len({(sun[j], ring[j]) for j in fits if lines[j] & lines[k]}))
    print(f"planetary: the strongest line isn't the ring's tooth count for {np.mean(ring % n != 0):.0%} of {len(sets)} sets")
    print(f"planetary: one pair of tooth counts is left for {np.mean(np.array(left) == 1):.0%}, and at most {max(left)}")
    pinion = np.arange(8, 81)[:, None]
    wheel = pinion * ratio
    heard = np.array([[min(l), max(l)] for l in lines]).T / ratio  # per turn of the sun
    same_tone = (abs(pinion / heard[0] - 1) < TONE) | (abs(pinion / heard[1] - 1) < TONE)
    mimic = same_tone & (abs(np.round(wheel) / wheel - 1) < RATIO)
    print(f"planetary: one internal gear pair has the same ratio, direction and tone for {np.mean(mimic.any(0)):.0%}")


def errors(motion, truth: list[float], noise: float) -> np.ndarray:
    """One-sigma error of each number behind a motion, if noise were the only problem (Cramér-Rao)."""
    truth, step = np.array(truth, float), 1e-6
    slopes = [(motion(truth + d) - motion(truth - d)) / (2 * step) for d in np.eye(len(truth)) * step]
    slopes = np.stack(slopes, 1) / noise
    return np.sqrt(np.diag(np.linalg.inv(slopes.T @ slopes)))


def linkages() -> None:
    turn = np.linspace(0, 6 * math.pi, FRAMES, endpoint=False)

    def slider(p: np.ndarray) -> np.ndarray:  # crank, rod, offset, phase, zero, for a crank 40 pixels long
        angle = turn + p[3]
        return 40 * (p[0] * np.cos(angle) + np.sqrt(p[1] ** 2 - (p[0] * np.sin(angle) - p[2]) ** 2) + p[4])

    def four_bar(p: np.ndarray) -> np.ndarray:  # input, coupler, output, phase, zero, in units of the ground link
        x, y = p[0] * np.cos(turn + p[3]) - 1, p[0] * np.sin(turn + p[3])
        d = np.hypot(x, y)
        return np.degrees(np.unwrap(np.arctan2(y, x)) - np.arccos((p[2] ** 2 + d**2 - p[1] ** 2) / (2 * p[2] * d))) + p[4]

    for rod in (2, 3, 5, 8):
        e = errors(slider, [1, rod, 0.3, 0.4, 0], PIXELS)
        print(f"slider: a rod {rod} cranks long is known to {e[1] / rod:.1%}, and the offset to {e[2]:.3f} cranks")
    rng, worst = np.random.default_rng(0), []
    while len(worst) < 400:
        links = rng.uniform((0.15, 0.4, 0.4), (0.6, 1.5, 1.5))
        size = sorted([*links, 1.0])
        if links[0] == size[0] and size[0] + size[3] < size[1] + size[2] - 0.05:  # the input can turn all the way round
            worst.append((errors(four_bar, [*links, 0.4, 0], DEGREES)[:3] / links).max())
    print(f"four-bar: the worst length is known to {np.median(worst):.1%} for a typical one, {np.quantile(worst, 0.9):.1%} at p90")


if __name__ == "__main__":
    belts()
    planetaries()
    linkages()
