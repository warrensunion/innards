"""The clip generator, checked against sums done by hand and against MuJoCo, never against its own code."""

from dataclasses import replace

import numpy as np
import pytest

from innards.generator.simulate import simulate
from innards.mechanism import Clutch, Dynamics, Linkage, Mechanism, Mesh, Planetary, Shaft
from innards.shot import Shot

TURN = 2 * np.pi
ROLLING = Dynamics(viscous=0.4, coulomb=2.0, inertia=3e-4)


def train(*couplings, dynamics=ROLLING) -> Mechanism:
    names = dict.fromkeys(n for c in couplings for n in _ends(c) if n != "ground")
    return Mechanism(tuple(Shaft(n, not n.startswith("s")) for n in names), couplings, dynamics=dynamics)


def _ends(c):
    return (c.sun, c.ring, c.carrier) if isinstance(c, Planetary) else (c.a, c.b)


def drift_deg(m: Mechanism, angles: dict) -> float:
    """Furthest any shaft strays from what the input says it should do."""
    ideal = m.motion(angles[m.input])
    return max(float(np.degrees(np.abs(angles[k] - ideal[k])).max()) for k in ideal)


def lost_motion(crank, output, ratio) -> float:
    return float(np.ptp(crank - output / ratio))


TWO = train(Mesh("crank", "s1", 48, 16), Mesh("s1", "output", 36, 12))
LOCKED = {
    "two meshes": TWO,
    "idler": train(Mesh("crank", "s1", 30, 14), Mesh("s1", "output", 14, 22)),
    "internal, crown, chain": train(
        Mesh("crank", "s1", 14, 50, "internal"), Mesh("s1", "s2", 60, 12, "crown"), Mesh("s2", "output", 20, 11, "chain")
    ),
    "planetary": train(Planetary("crank", "ground", "output", 18, 54)),
    "planetary, ring turned": train(Mesh("crank", "s1", 12, 72, "internal"), Planetary("output", "s1", "ground", 20, 60)),
    "crank-slider": train(Mesh("crank", "s1", 20, 40), Linkage("s1", "output", (0.02, 0.07, 0.004))),
    "four-bar": train(Linkage("crank", "output", (0.06, 0.02, 0.055, 0.04), "four_bar", phase=0.7)),
}


@pytest.mark.parametrize("name", LOCKED)
@pytest.mark.parametrize("action", ["crank_steady", "reverse", "coast"])
def test_without_play_shafts_follow_the_equations(name, action):
    m = LOCKED[name]
    run = simulate(m, Shot(action, seconds=3, crank_hz=1.0), seed=4)
    assert np.ptp(run.angles["crank"]) > 0.5
    assert drift_deg(m, run.angles) < 0.1


def test_the_drift_check_can_fail():
    """The simple version's soft coupling is known to be off by over a degree, so the check has to say so."""
    from innards.simple.generate import simulate as soft

    _, angles = soft(TWO, 1.0, 1.5, 0)
    assert drift_deg(TWO, angles) > 0.1


@pytest.mark.parametrize("action", ["reverse", "hold_output"])
def test_lost_motion_is_the_play_that_was_set(action):
    plays = (0.05, 0.03)
    m = replace(TWO, couplings=tuple(replace(c, backlash=p) for c, p in zip(TWO.couplings, plays)))
    total = plays[0] + plays[1] / 3  # s1 turns three times as far as the crank
    run = simulate(m, Shot(action, seconds=6, crank_hz=0.3), seed=2)
    assert lost_motion(run.angles["crank"], run.angles["output"], 9) == pytest.approx(total, rel=0.02)

    run = simulate(TWO, Shot(action, seconds=6, crank_hz=0.3), seed=2)
    assert lost_motion(run.angles["crank"], run.angles["output"], 9) < 1e-6


def test_held_output_stays_put_while_the_crank_takes_up_the_play():
    m = replace(TWO, couplings=(replace(TWO.couplings[0], backlash=0.08), TWO.couplings[1]))
    run = simulate(m, Shot("hold_output", seconds=6, crank_hz=0.3), seed=5)
    assert np.ptp(run.angles["output"]) < np.radians(6)
    assert np.ptp(run.angles["crank"]) == pytest.approx(0.08, abs=np.radians(2))


@pytest.mark.parametrize("viscous, coulomb", [(0.4, 2.0), (0.1, 5.0), (1.5, 0.5)])
def test_coasting_matches_the_closed_form(viscous, coulomb):
    m = replace(TWO, dynamics=Dynamics(viscous, coulomb, 3e-4))
    run = simulate(m, Shot("coast", seconds=8, crank_hz=1.5), seed=1)
    free = run.t >= run.released
    t, angle = run.t[free] - run.released, np.abs(run.angles["crank"][free])  # the hand picks either direction
    start = (angle[1] - angle[0]) / (t[1] - t[0])
    k = coulomb / viscous
    stop = np.log(1 + start / k) / viscous
    tau = np.minimum(t, stop)
    curve = (start + k) * (1 - np.exp(-viscous * tau)) / viscous - k * tau
    assert abs(curve[-1]) > 1
    assert np.abs(angle - angle[0] - curve).max() < 0.01 * abs(curve[-1])


def test_without_friction_a_coast_never_slows():
    m = replace(TWO, dynamics=Dynamics(0.0, 0.0, 3e-4))
    run = simulate(m, Shot("coast", seconds=6, crank_hz=1.0), seed=1)
    speed = np.gradient(run.angles["crank"], run.t)[run.t > run.released + 0.01]
    assert np.ptp(speed) < 1e-6 * abs(speed[0])


def test_a_hung_weight_accelerates_the_crank_as_newton_says():
    m = replace(TWO, dynamics=Dynamics(0.0, 2.0, 3e-4))
    kg, radius = 0.02, 0.015
    run = simulate(m, Shot("hang_weight", seconds=4, weight_kg=kg, weight_radius_m=radius), seed=3)
    falling = (run.t > run.released + 0.05) & (run.t < min(run.landed or 9, run.released + 1))
    rate = 2 * np.polyfit(run.t[falling], np.abs(run.angles["crank"][falling]), 2)[0]
    assert rate == pytest.approx((kg * 9.81 * radius - 2.0 * 3e-4) / (3e-4 + kg * radius**2), rel=0.01)


def test_a_weight_too_light_to_beat_friction_moves_nothing():
    m = replace(TWO, dynamics=Dynamics(0.4, 20.0, 3e-4))
    run = simulate(m, Shot("hang_weight", seconds=4, weight_kg=0.01, weight_radius_m=0.015), seed=3)
    assert np.degrees(np.ptp(run.angles["crank"])) < 0.1


def test_a_clutch_carries_the_output_one_way_and_lets_it_run_on():
    m = train(Mesh("crank", "s1", 40, 10), Clutch("s1", "output", direction=-1), dynamics=Dynamics(0.3, 2.0, 3e-4))
    run = simulate(m, Shot("reverse", seconds=6, crank_hz=0.4), seed=6)
    ahead = np.diff(run.angles["output"]) - np.diff(run.angles["s1"])
    assert ahead.max() < 1e-9  # the output never falls behind in the driving direction, which is negative here
    assert np.ptp(run.angles["output"] - run.angles["s1"]) > 1
    assert np.diff(run.angles["output"]).max() < 1e-9  # and it never turns backwards


def test_the_hand_starts_from_rest_and_dips_once_per_turn():
    run = simulate(train(Mesh("crank", "output", 45, 15)), Shot(seconds=10, crank_hz=1.5), seed=7)
    speed = np.gradient(run.angles["crank"], run.t) / TURN
    assert abs(speed[run.t < 0.1]).max() < 0.01
    going = run.t > 3
    assert abs(speed[going]).mean() == pytest.approx(1.5, rel=0.15)
    turns = np.abs(run.angles["crank"][going]) / TURN
    even = np.linspace(turns[0], turns[0] + int(turns[-1] - turns[0]), 4096, endpoint=False)
    lines = np.abs(np.fft.rfft(np.interp(even, turns, abs(speed[going])))) / 2048
    once = lines[round(even[-1] - even[0])]
    assert 0.03 < once / 1.5 < 0.4
