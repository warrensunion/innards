"""The simple stages on made-up inputs: no video, so these run in seconds. test_pipeline.py covers the real thing."""

from dataclasses import replace
from types import SimpleNamespace

import mujoco
import numpy as np
import pytest

from replicore import stages
from replicore.clip import Sound
from replicore.evidence import AngleTrack, Evidence, OrderSpectrum
from replicore.mechanism import Mechanism, Mesh, Shaft
from replicore.media import ClipError
from replicore.inference import infer
from replicore.posterior import Candidate, Hypothesis, Posterior
from replicore.simple.advise import advise
from replicore.simple.dynamics import measure_dynamics
from replicore.simple.generate import one_mesh, simulate, two_mesh
from replicore.simple.listen import listen
from replicore.simple.mjcf import to_mjcf
from replicore.simple.search import combined_ratio, measure_ratio
from replicore.simple.twin import build
from replicore.simple.weigh import weigh

DRIFT = np.radians(0.5)


def heard(m: Mechanism, reference: str = "output", turns: float = 50, clutter: float = 6.0, seed: int = 0):
    """A spectrum with a line of 24 +/- 6 dB at each harmonic of each mesh, and clutter at whole shaft orders."""
    rng = np.random.default_rng(seed)
    speed = {k: abs(v) for k, v in m.speeds().items()}
    orders = np.arange(0, 420, 0.25 / turns)
    level = rng.normal(0, 2, len(orders))
    at = lambda o: np.round(np.arange(1, int(420 / o) + 1) * o * 4 * turns).astype(int).clip(0, len(orders) - 1)
    for s in ("crank", "output"):
        level[at(speed[s] / speed[reference])] += clutter
    for _, order in m.mesh_orders():
        lines = at(order / speed[reference])
        level[lines] = np.maximum(level[lines], rng.normal(24, 6, len(lines)))
    return OrderSpectrum(reference, orders, level, 1 / turns)


def steady(m: Mechanism, name: str = "made-up", late: float = 0.0) -> Evidence:
    """late: how far the output lags, in radians, because play was taken up during the clip."""
    t = np.arange(480) / 60
    angle = {p: 9 * t * m.speeds()[p] for p in ("crank", "output")}
    angle["output"] = angle["output"] - np.sign(m.speeds()["output"]) * late * (t > t[-1] / 2)
    tracks = [AngleTrack(p, t, angle[p], np.full(480, 1e-3), DRIFT) for p in angle]
    return Evidence(name, "crank_steady", tuple(tracks), (heard(m),))


@pytest.mark.parametrize("a, b", [(45, 15), (30, 10), (60, 20), (17, 41), (24, 24)])
def test_one_mesh_is_found_exactly(a, b):
    p = infer([steady(one_mesh(a, b))])
    assert (p.best.mechanism.couplings[0].teeth_a, p.best.mechanism.couplings[0].teeth_b) == (a, b)
    assert p.best.probability > 0.9


def test_two_stage_train_leaves_exactly_seven_that_no_one_could_tell_apart():
    p = infer([steady(two_mesh(48, 16, 36, 12))])
    same = p.group(p.best.group)
    assert p.group_probability(p.best.group) > 0.9
    pairs = {(h.mechanism.couplings[0].teeth_b, h.mechanism.couplings[1].teeth_a) for h in same}
    assert pairs == {(4 * k, 9 * k) for k in range(2, 9)}  # the hidden shaft's scale is free
    total = sum(h.probability for h in p.hypotheses) + p.none_of_these + p.dropped
    assert total == pytest.approx(1)


@pytest.mark.parametrize("other", [one_mesh(60, 20), one_mesh(44, 16), two_mesh(48, 16, 36, 12)])
@pytest.mark.parametrize("order", [1, -1])
def test_clips_that_contradict_each_other_are_refused(other, order):
    """Averaging a bike's ratio over two of its gears gave 95% to a pair of gears that isn't on it."""
    clips = [steady(one_mesh(45, 16), "low"), steady(one_mesh(45, 16), "low again"), steady(other, "high")]
    for stage in (stages.candidates, infer):
        with pytest.raises(ClipError, match="one gear.*low.*high|one gear.*high.*low"):
            stage(clips[::order])


def test_too_many_trains_from_clips_that_disagree_a_little_says_to_leave_one_out():
    train = two_mesh(20, 30, 15, 30)
    with pytest.raises(ClipError, match="leave out"):
        infer([steady(train), steady(train, late=np.radians(6))])


def test_the_ratio_uses_the_error_over_the_whole_clip_when_both_parts_give_it():
    e = steady(one_mesh(45, 15))
    turned = np.ptp(e.track("crank").angle)
    crank, output = (replace(e.track(p), end_to_end=x) for p, x in (("crank", 0.01), ("output", 0.04)))
    assert measure_ratio(crank, output)[1] == pytest.approx(np.hypot(0.04, 3 * 0.01) / turned)
    assert measure_ratio(e.track("crank"), output) == measure_ratio(*e.tracks)  # one alone isn't enough


def test_play_taken_up_in_one_clip_is_not_a_contradiction():
    p = infer([steady(one_mesh(45, 15)), steady(one_mesh(45, 15), late=np.radians(26))])  # as loose as machines get
    assert (p.best.mechanism.couplings[0].teeth_a, p.best.mechanism.couplings[0].teeth_b) == (45, 15)


def test_clips_that_disagree_a_little_make_the_ratio_less_certain():
    alone, loose = steady(one_mesh(45, 15)), steady(one_mesh(45, 15), late=np.radians(26))
    ratio, sigma = combined_ratio([alone, loose])
    apart = abs(combined_ratio([alone])[0] - combined_ratio([loose])[0])
    assert sigma == pytest.approx(apart / 2, rel=0.05)
    agreed = combined_ratio([alone, alone])
    assert agreed == pytest.approx((-3, combined_ratio([alone])[1] / np.sqrt(2)))  # and no surer than before when they agree


def test_silence_leaves_the_tooth_count_open():
    e = steady(one_mesh(45, 15))
    quiet = OrderSpectrum("output", e.spectra[0].orders, np.random.default_rng(1).normal(0, 2, len(e.spectra[0].orders)), 0.02)
    p = infer([Evidence("quiet", "crank_steady", e.tracks, (quiet,))])
    assert p.best.probability < 0.5


@pytest.mark.parametrize("sound", ["silent", "almost silent", "over before the turning starts"])
def test_a_clip_without_sound_is_not_evidence_against_the_true_gears(sound):
    """Silence used to count as every gear's tones being absent: beside a good clip, it took the true pair below 1%."""
    good = steady(one_mesh(45, 15))
    first, last = good.tracks[0].t[[0, -1]]
    samples = np.zeros(int((last - first) * 8000), np.float32)
    if sound == "almost silent":
        samples += np.random.default_rng(0).choice([0, 1 / 32768], len(samples)).astype(np.float32)
    start = first if "silent" in sound else first - 2 * (last - first)
    if start < first:
        samples += np.random.default_rng(0).normal(0, 0.1, len(samples)).astype(np.float32)
    quiet = listen(SimpleNamespace(sound=lambda: Sound(samples, 8000, start)), replace(good, clip="quiet", spectra=()))
    assert quiet.spectra == () and "sound" in quiet.warnings[-1]
    alone, both = infer([good]), infer([good, quiet])
    assert both.best.mechanism == alone.best.mechanism
    assert both.best.probability == pytest.approx(alone.best.probability, abs=0.02)


def test_simulated_gears_keep_their_ratio():
    t, angle = simulate(two_mesh(48, 16, 36, 12), seconds=2, crank_hz=0.8, seed=3)
    assert angle["output"][-1] / angle["crank"][-1] == pytest.approx(9, rel=1e-3)
    assert angle["crank"][-1] / (2 * np.pi) == pytest.approx(1.6, rel=0.2)


def test_play_and_friction_are_measured():
    t = np.arange(600) / 60
    crank = 2 * np.sin(2 * np.pi * 0.3 * t)
    output = np.empty_like(crank)  # follows only once the play of 0.1 rad is taken up
    held = crank[0]
    for i, c in enumerate(crank):
        held = np.clip(held, c - 0.05, c + 0.05)
        output[i] = -3 * held
    noise = np.full(600, 1e-3)
    e = Evidence("r", "reverse", (AngleTrack("crank", t, crank, noise), AngleTrack("output", t, output, noise)))
    assert measure_dynamics(e).lost_motion.value == pytest.approx(0.1, rel=0.1)

    speed = (12 + 5) * np.exp(-0.4 * t) - 5  # viscous 0.4 /s, coulomb 2 rad/s^2
    angle = np.cumsum(np.maximum(speed, 0)) / 60
    e = measure_dynamics(Evidence("c", "coast", (AngleTrack("crank", t, angle, noise),)))
    assert e.coast_viscous.value == pytest.approx(0.4, rel=0.15)
    assert e.coast_coulomb.value == pytest.approx(2.0, rel=0.15)


def test_odds_that_the_search_worked_out_replace_the_plain_ratio():
    """A slipping belt fits tracks that its own ratio doesn't, and only the search knows by how much."""
    e = steady(one_mesh(20, 60))
    far = Candidate(one_mesh(20, 50), 0.0)
    assert weigh([far], [e]).none_of_these > 0.99
    assert weigh([replace(far, log_tracks=3.0)], [replace(e, spectra=())]).none_of_these < 0.01


def test_trains_with_the_same_crank_tone_but_other_ratios_are_heard_apart():
    """The sound was scored once per crank tone, so the first of the two decided for both."""
    e = steady(one_mesh(61, 60))
    pair = [Candidate(one_mesh(61, b), -5.0, log_tracks=0.0) for b in (60, 61)]
    odds = lambda candidates: {h.mechanism: h.probability for h in weigh(candidates, [e]).hypotheses}
    assert odds(pair) == pytest.approx(odds(pair[::-1]))
    assert odds(pair)[pair[0].mechanism] > 0.99


def test_advice_promises_nothing_for_a_tie_that_no_clip_can_break_yet():
    """weigh gives trains with the same tones the same odds whatever is filmed. Their one difference is the hidden wheel's
    own rhythm, and it doesn't use that."""
    tie = [Hypothesis(two_mesh(48 // k, 16 // k, 36, 12), 0.4 / k, 0) for k in (1, 2)]
    seen = [Evidence("clip", "crank_steady")]
    tied = advise(Posterior(tuple(tie), 0.4), seen)
    assert [(a.shot.action, a.gain_bits) for a in tied] == [("reverse", 0), ("coast", 0)]  # which measure play and friction
    filmed = [*seen, Evidence("rock", "reverse"), Evidence("spin", "coast")]
    assert advise(Posterior(tuple(tie), 0.4), filmed) == []
    assert [a.shot.action for a in advise(Posterior((), 1.0), filmed)] == ["crank_steady"]  # nothing fits, so start again
    apart = Posterior((*tie, Hypothesis(one_mesh(20, 60), 0.3, 1)), 0.1)
    steady, slow, *others = advise(apart, seen)
    assert (steady.shot.action, slow.shot.action) == ("crank_steady", "crank_slow")
    assert steady.gain_bits > slow.gain_bits > 0 == max(a.gain_bits for a in others)
    assert [a.shot.action for a in advise(apart, filmed)] == ["crank_steady", "crank_slow"]


def test_a_rocking_clip_says_nothing_about_teeth():
    """The gears stop, take up their play and turn back, so its tones don't join up. A few strokes would still have
    counted as much as a long clip, and could pull the odds away from the true gears."""
    t = np.linspace(0, 10, 600)
    seen = Evidence("rock", "reverse", (AngleTrack("crank", t, 20 * np.sin(t), np.full(600, 0.01)),))
    silent = SimpleNamespace(sound=lambda: pytest.fail("the sound of a rocking clip was used"))
    assert listen(silent, seen) == seen


def test_twin_file_says_what_is_assumed(tmp_path):
    import json

    path = build(infer([steady(one_mesh(45, 15))]), tmp_path, "box")
    twin = json.loads(path.read_text())
    assert [g["teeth"] for g in twin["gears"]] == [45, 15]
    assert "friction" in twin["assumed"] and (tmp_path / "twin.xml").exists()


@pytest.mark.parametrize("teeth, ring", [((50, 14), "crank"), ((14, 50), "output")])
def test_the_larger_gear_of_an_internal_pair_is_the_ring(teeth, ring):
    from replicore.mechanism import Mesh
    from replicore.simple.twin import _gears

    m = replace(one_mesh(8, 8), couplings=(Mesh("crank", "output", *teeth, "internal"),), module=0.0015)
    assert [g["shaft"] for g in _gears(m) if g["internal"]] == [ring]


def test_uneven_teeth_do_not_halve_the_count():
    """Every other tooth a bit louder puts faint lines half way between the real ones."""
    e = steady(one_mesh(60, 20))
    s = e.spectra[0]
    level = s.level_db.copy()
    halves = np.round(np.arange(10, 420, 20) / s.orders[1]).astype(int)
    level[halves] = level[np.minimum(2 * halves, len(level) - 1)].clip(18, 30) - 13
    p = infer([Evidence("uneven", "crank_steady", e.tracks, (OrderSpectrum("output", s.orders, level, s.resolution),))])
    assert p.best.mechanism.couplings[0].teeth_b == 20
    assert p.best.probability > 0.8


@pytest.mark.parametrize("kind", ["external", "internal"])
def test_a_twin_turns_all_the_way_round(kind):
    """The gears inside a ring gear touch it all round, and MuJoCo took that for a jam."""
    small, ring = 14, 50
    m = Mechanism((Shaft("crank", True), Shaft("output", True)), (Mesh("crank", "output", small, ring, kind),))
    model = mujoco.MjModel.from_xml_string(to_mjcf(m))
    data = mujoco.MjData(model)
    data.ctrl[0] = 2 * np.pi  # one turn a second
    while data.time < 1.5:
        mujoco.mj_step(model, data)
        assert data.ncon == 0
    crank, output = data.joint("crank").qpos[0], data.joint("output").qpos[0]
    assert crank > 2 * np.pi
    assert output / crank == pytest.approx(m.couplings[0].ratio, rel=0.01)


def test_a_crank_that_is_let_go_runs_on():
    """The hand has an actuator group of its own, so switching it off leaves a clutch working."""
    model = mujoco.MjModel.from_xml_string(to_mjcf(one_mesh(45, 15)))
    data = mujoco.MjData(model)
    hand = model.actuator("hand").id
    data.ctrl[hand] = 6.0
    mujoco.mj_step(model, data, 1000)
    data.ctrl[hand] = 0.0
    group = int(model.actuator_group[hand])
    model.opt.disableactuator = 1 << group
    mujoco.mj_step(model, data, 200)
    assert group != 0  # where MuJoCo puts every actuator that doesn't say
    assert data.joint("crank").qvel[0] > 3
