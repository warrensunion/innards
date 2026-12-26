"""Backlash from clips that reverse, friction from clips that coast."""

from __future__ import annotations

from dataclasses import replace

import numpy as np

from ..evidence import Evidence, Measured
from ..posterior import Posterior


NO_COAST = "The crank never slows down, so there's no friction to measure. Spin it, let go, and film until it stops."


def measure_dynamics(e: Evidence) -> Evidence:
    """Fill in lost_motion or the coast numbers when the clip's action shows them. Other clips pass through."""
    names = {t.part for t in e.tracks}
    if e.action == "reverse" and {"crank", "output"} <= names:
        return replace(e, lost_motion=_lost_motion(e))
    if e.action == "coast" and "crank" in names:
        measured = _coast(e)
        if measured is None:
            return replace(e, warnings=e.warnings + (NO_COAST,))
        return replace(e, coast_viscous=measured[0], coast_coulomb=measured[1])
    return e


def fit_dynamics(posterior: Posterior, evidence: list[Evidence]) -> Posterior:
    """Put the measured friction on every hypothesis. It is lumped at the crank, so it is the same for all of them."""
    viscous = next((e.coast_viscous.value for e in evidence if e.coast_viscous), None)
    coulomb = next((e.coast_coulomb.value for e in evidence if e.coast_coulomb), None)
    if viscous is None and coulomb is None:
        return posterior
    fitted = lambda m: replace(m, dynamics=replace(m.dynamics, viscous=viscous, coulomb=coulomb))
    return replace(posterior, hypotheses=tuple(replace(h, mechanism=fitted(h.mechanism)) for h in posterior.hypotheses))


def _lost_motion(e: Evidence) -> Measured:
    """While a hand turns the crank one way the output trails by half the play; the other way it leads by half."""
    crank, output = e.track("crank"), e.track("output")
    x = crank.at(output.t)
    speed = np.gradient(x, output.t)
    way = np.sign(speed) * (np.abs(speed) > 0.3 * np.abs(speed).max())
    moving = way != 0
    # output = ratio x crank + offset - ratio x play / 2 x way
    columns = np.stack([x, np.ones_like(x), way], axis=1)[moving]
    (ratio, _, side), left, *_ = np.linalg.lstsq(columns, output.angle[moving], rcond=None)
    sigma = float(np.sqrt(left[0] / moving.sum())) if len(left) else float(output.sigma[0])
    return Measured(float(-2 * side / ratio), max(abs(2 * sigma / ratio) / np.sqrt(moving.sum() / 10), 1e-4))


def _coast(e: Evidence) -> tuple[Measured, Measured] | None:
    """Fit acceleration = -(coulomb + viscous x speed) while the crank runs down."""
    crank = e.track("crank")
    even = np.linspace(crank.t[0], crank.t[-1], len(crank.t))
    width = max(5, len(even) // 40)
    speed = np.abs(np.gradient(np.convolve(crank.at(even), np.ones(width) / width, "valid"), even[1] - even[0]))
    peak, turning = int(speed.argmax()), speed > 0.05 * speed.max()
    turning[:peak] = False
    if turning.sum() < 5:
        return None
    slowing = -np.gradient(speed, even[1] - even[0])
    columns = np.stack([speed, np.ones_like(speed)], axis=1)[turning]
    solution, left, *_ = np.linalg.lstsq(columns, slowing[turning], rcond=None)
    noise = left[0] / max(1, turning.sum() - 2) if len(left) else 0.0
    spread = np.sqrt(np.diag(np.linalg.inv(columns.T @ columns)) * noise * width)  # smoothing ties neighbours together
    return tuple(Measured(float(v), float(max(s, 1e-4))) for v, s in zip(solution, spread))
