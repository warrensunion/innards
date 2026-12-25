"""List every one- and two-mesh gear train whose ratio fits the video.

Trains considered: one external mesh, one internal mesh, one mesh through an idler, and two external meshes through a
hidden shaft. Anything else is left to "none of these".
"""

from __future__ import annotations

from itertools import chain, combinations, islice, product
from typing import Iterator

import numpy as np

from ..evidence import AngleTrack, Evidence
from ..media import ClipError
from ..mechanism import Mechanism, Mesh, Shaft
from ..posterior import Candidate

TEETH = np.arange(8, 81)
PRIOR = {"external": 0.5, "internal": 0.1, "idler": 0.1, "two_stage": 0.3}
WIDTH = 6  # keep ratios within this many standard errors
MOST_LAG = np.radians(45)  # the most that play may put the output behind. In 2,000 synthetic machines it was 26 degrees
MOST = 200_000  # trains to list before giving up. Ten turns of the crank leave about 34,000, and a twentieth of one, millions

CRANK, OUTPUT, HIDDEN = Shaft("crank", True), Shaft("output", True), Shaft("s1", False)


def candidates(evidence: list[Evidence]) -> list[Candidate]:
    ratio, sigma = combined_ratio(evidence)
    found = list(islice(chain(_one_mesh(ratio, sigma), _two_stage(ratio, sigma)), MOST + 1))
    if len(found) > MOST:
        or_else = ", or leave out a clip that doesn't match the others" if len(evidence) > 1 else ""
        raise ClipError(
            f"The clips only show that the output turns {ratio:.3g} times per turn of the crank, give or take "
            f"{WIDTH * sigma:.2g}. Over {MOST:,} gear trains fit that. Film more turns of the crank, at least ten{or_else}."
        )
    return found


def combined_ratio(evidence: list[Evidence]) -> tuple[float, float]:
    """Output turns per crank turn from every clip that turned one way, and its standard error."""
    clips = [e for e in evidence if e.action in ("crank_steady", "crank_slow")]
    if not clips:
        raise ClipError(
            "None of these clips shows the crank turning one way at a steady speed, and at least one has to. Film one, and "
            'put "action": "crank_steady" in its clip.json.'
        )
    measured = [measure_ratio(e.track("crank"), e.track("output")) for e in clips]
    turned = [np.ptp(e.track("crank").angle) for e in clips]
    for i, j in combinations(range(len(clips)), 2):
        (a, error_a), (b, error_b) = measured[i], measured[j]
        if abs(a - b) > WIDTH * np.hypot(error_a, error_b) + MOST_LAG / min(turned[i], turned[j]):
            raise ClipError(
                "These clips contradict each other. They have to show one machine in one gear, but per turn of the crank the "
                f"output turns {a:.4g} times in {clips[i].clip} and {b:.4g} times in {clips[j].clip}. Run them separately, "
                "or check that both name the same part as the crank."
            )
    return _combine(measured)


def measure_ratio(crank: AngleTrack, output: AngleTrack) -> tuple[float, float]:
    """Output turns per crank turn, and its standard error, from the slope of one angle against the other."""
    x = crank.at(output.t)
    slope = np.polyfit(x, output.angle, 1)[0]
    if output.end_to_end is None or crank.end_to_end is None:
        error = np.hypot(np.hypot(output.drift, output.sigma[0]), slope * np.hypot(crank.drift, crank.sigma[0]))
    else:
        error = np.hypot(output.end_to_end, slope * crank.end_to_end)
    return float(slope), float(error / np.ptp(x))


def _combine(measured: list[tuple[float, float]]) -> tuple[float, float]:
    value, sigma = np.array(measured).T
    weight = 1 / sigma**2
    mean = float((value * weight).sum() / weight.sum())
    spread = np.sqrt((weight * (value - mean) ** 2).sum() / max(1, len(value) - 1))  # over 1 when errors were set too small
    return mean, float(weight.sum() ** -0.5 * max(1.0, spread))


def _one_mesh(ratio: float, sigma: float) -> Iterator[Candidate]:
    per_gear = -np.log(len(TEETH))
    for a, b in product(TEETH.tolist(), TEETH.tolist()):
        if abs(a / b - abs(ratio)) > WIDTH * sigma:
            continue
        if ratio < 0:
            train = Mechanism((CRANK, OUTPUT), (Mesh("crank", "output", a, b),))
            yield Candidate(train, float(np.log(PRIOR["external"]) + 2 * per_gear))
            continue
        if abs(a - b) >= 8:  # closer than this and the teeth of an internal pair foul each other
            train = Mechanism((CRANK, OUTPUT), (Mesh("crank", "output", a, b, "internal"),))
            yield Candidate(train, float(np.log(PRIOR["internal"]) + 2 * per_gear))
        for idler in TEETH.tolist():
            meshes = (Mesh("crank", "s1", a, idler), Mesh("s1", "output", idler, b))
            train = Mechanism((CRANK, OUTPUT, HIDDEN), meshes)
            yield Candidate(train, float(np.log(PRIOR["idler"]) + 3 * per_gear))


def _two_stage(ratio: float, sigma: float) -> Iterator[Candidate]:
    if ratio < 0:
        return  # two external meshes turn the output the same way as the crank
    b, c = np.meshgrid(TEETH, TEETH, indexing="ij")
    middle = c / b
    prior = float(np.log(PRIOR["two_stage"]) - 4 * np.log(len(TEETH)))
    for a, d in product(TEETH.tolist(), TEETH.tolist()):
        fits = (np.abs(middle * a / d - ratio) < WIDTH * sigma) & (b != c)  # b == c is an idler
        for tb, tc in zip(b[fits].tolist(), c[fits].tolist()):
            meshes = (Mesh("crank", "s1", a, tb), Mesh("s1", "output", tc, d))
            yield Candidate(Mechanism((CRANK, OUTPUT, HIDDEN), meshes), prior)
