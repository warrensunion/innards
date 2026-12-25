"""List every one- and two-mesh gear train whose ratio fits the video.

Trains considered: one external mesh, one internal mesh, one mesh through an idler, and two external meshes through a
hidden shaft. Anything else is left to "none of these".
"""

from __future__ import annotations

from itertools import product

import numpy as np

from ..evidence import AngleTrack, Evidence
from ..media import ClipError
from ..mechanism import Mechanism, Mesh, Shaft
from ..posterior import Candidate

TEETH = np.arange(8, 81)
PRIOR = {"external": 0.5, "internal": 0.1, "idler": 0.1, "two_stage": 0.3}
WIDTH = 6  # keep ratios within this many standard errors

CRANK, OUTPUT, HIDDEN = Shaft("crank", True), Shaft("output", True), Shaft("s1", False)


def candidates(evidence: list[Evidence]) -> list[Candidate]:
    ratio, sigma = combined_ratio(evidence)
    return _one_mesh(ratio, sigma) + _two_stage(ratio, sigma)


def combined_ratio(evidence: list[Evidence]) -> tuple[float, float]:
    """Output turns per crank turn from every clip that turned one way, and its standard error."""
    clips = [e for e in evidence if e.action in ("crank_steady", "crank_slow")]
    if not clips:
        raise ClipError(
            "None of these clips shows the crank turning one way at a steady speed, and at least one has to. Film one, and "
            'put "action": "crank_steady" in its clip.json.'
        )
    return _combine([measure_ratio(e.track("crank"), e.track("output")) for e in clips])


def measure_ratio(crank: AngleTrack, output: AngleTrack) -> tuple[float, float]:
    """Output turns per crank turn, and its standard error, from the slope of one angle against the other."""
    x = crank.at(output.t)
    slope = np.polyfit(x, output.angle, 1)[0]
    error = np.hypot(np.hypot(output.drift, output.sigma[0]), slope * np.hypot(crank.drift, crank.sigma[0]))
    return float(slope), float(error / np.ptp(x))


def _combine(measured: list[tuple[float, float]]) -> tuple[float, float]:
    value, sigma = np.array(measured).T
    weight = 1 / sigma**2
    return float((value * weight).sum() / weight.sum()), float(weight.sum() ** -0.5)


def _one_mesh(ratio: float, sigma: float) -> list[Candidate]:
    found = []
    per_gear = -np.log(len(TEETH))
    for a, b in product(TEETH.tolist(), TEETH.tolist()):
        if abs(a / b - abs(ratio)) > WIDTH * sigma:
            continue
        if ratio < 0:
            train = Mechanism((CRANK, OUTPUT), (Mesh("crank", "output", a, b),))
            found.append(Candidate(train, float(np.log(PRIOR["external"]) + 2 * per_gear)))
            continue
        if abs(a - b) >= 8:  # closer than this and the teeth of an internal pair foul each other
            train = Mechanism((CRANK, OUTPUT), (Mesh("crank", "output", a, b, "internal"),))
            found.append(Candidate(train, float(np.log(PRIOR["internal"]) + 2 * per_gear)))
        for idler in TEETH.tolist():
            meshes = (Mesh("crank", "s1", a, idler), Mesh("s1", "output", idler, b))
            train = Mechanism((CRANK, OUTPUT, HIDDEN), meshes)
            found.append(Candidate(train, float(np.log(PRIOR["idler"]) + 3 * per_gear)))
    return found


def _two_stage(ratio: float, sigma: float) -> list[Candidate]:
    if ratio < 0:
        return []  # two external meshes turn the output the same way as the crank
    found = []
    b, c = np.meshgrid(TEETH, TEETH, indexing="ij")
    middle = c / b
    prior = float(np.log(PRIOR["two_stage"]) - 4 * np.log(len(TEETH)))
    for a, d in product(TEETH.tolist(), TEETH.tolist()):
        fits = (np.abs(middle * a / d - ratio) < WIDTH * sigma) & (b != c)  # b == c is an idler
        for tb, tc in zip(b[fits].tolist(), c[fits].tolist()):
            meshes = (Mesh("crank", "s1", a, tb), Mesh("s1", "output", tc, d))
            found.append(Candidate(Mechanism((CRANK, OUTPUT, HIDDEN), meshes), prior))
    return found
