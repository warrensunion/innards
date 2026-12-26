import json
from dataclasses import replace

import numpy as np
import pytest

from replicore.evidence import AngleTrack, Evidence, Measured, OrderPeak, OrderSpectrum
from replicore.cli import describe, report
from replicore.mechanism import GROUND, Clutch, Dynamics, Linkage, Mechanism, Mesh, Planetary, Shaft
from replicore.posterior import Hypothesis, Posterior
from replicore.simple.generate import one_mesh
from replicore.stages import build

CRANK, OUT, MID = Shaft("crank", True), Shaft("output", True), Shaft("s1", False)
TWO_STAGE = Mechanism((CRANK, OUT, MID), (Mesh("crank", "s1", 48, 16), Mesh("s1", "output", 36, 12)))


def test_two_stage_train_speeds_and_tones():
    assert TWO_STAGE.speeds() == pytest.approx({"crank": 1, "s1": -3, "output": 9})
    assert dict(TWO_STAGE.mesh_orders()) == pytest.approx({0: 48, 1: 108})
    assert TWO_STAGE.hidden == ("s1",)


def test_couplings_can_be_listed_in_any_order():
    flipped = Mechanism(TWO_STAGE.shafts, TWO_STAGE.couplings[::-1])
    assert flipped.speeds() == pytest.approx(TWO_STAGE.speeds())


def test_planetary_with_fixed_ring():
    m = Mechanism((CRANK, OUT), (Planetary("output", GROUND, "crank", 12, 36),))
    assert m.speeds()["output"] == pytest.approx(4)  # 1 + ring / sun
    assert m.mesh_orders() == [(0, pytest.approx(36))]  # teeth of the fixed ring per carrier turn


def test_crank_slider_stroke_is_twice_the_crank():
    m = Mechanism((CRANK, OUT), (Linkage("crank", "output", (0.02, 0.08, 0.0)),))
    x = m.motion(np.linspace(0, 2 * np.pi, 721))["output"]
    assert np.ptp(x) == pytest.approx(0.04)
    with pytest.raises(ValueError, match="constant"):
        m.speeds()


def test_parallelogram_four_bar_copies_its_input():
    m = Mechanism((CRANK, OUT), (Linkage("crank", "output", (0.05, 0.02, 0.05, 0.02), "four_bar"),))
    theta = np.linspace(0.2, 2.8, 50)
    assert np.ptp(m.motion(theta)["output"] - theta) == pytest.approx(0, abs=1e-9)


def test_a_four_bar_goes_together_two_ways():
    """Mirror the linkage in the line between its pivots, and turn it backwards: the other one's motion, mirrored."""
    four_bar = lambda **how: Mechanism((CRANK, OUT), (Linkage("crank", "output", (0.06, 0.02, 0.055, 0.04), "four_bar", **how),))
    theta = np.linspace(-7, 7, 200)
    one, other = (four_bar(branch=b).motion(b * theta)["output"] for b in (-1, 1))
    assert np.ptp(other + one) == pytest.approx(0, abs=1e-9)
    just = lambda phase: float(four_bar(phase=phase).motion(0.0)["output"])
    assert just(-1e-6) == pytest.approx(just(1e-6), abs=1e-5)  # it used to jump by a whole turn here


def test_a_slider_whose_rod_is_too_short_is_refused():
    with pytest.raises(ValueError, match="too short"):
        Mechanism((CRANK, OUT), (Linkage("crank", "output", (0.05, 0.02, 0.0)),)).motion(np.linspace(0, 6, 9))


def test_gears_in_front_of_a_linkage_still_have_tones():
    link = Linkage("s1", "output", (0.02, 0.07, 0.0))
    m = Mechanism((CRANK, MID, OUT), (Mesh("crank", "s1", 20, 40), link))
    assert m.steady() == {"crank": 1, "s1": -0.5}
    assert m.mesh_orders() == [(0, 20)]
    after = Mechanism((CRANK, MID, OUT), (replace(link, a="crank", b="s1", kind="four_bar", lengths=(0.06, 0.02, 0.055, 0.04)), Mesh("s1", "output", 20, 40)))
    assert after.steady() == {"crank": 1} and after.mesh_orders() == []  # those teeth rock, so no tone keeps one pitch


def test_a_belt_can_be_crossed_slip_and_have_any_size():
    ratio = lambda **how: Mechanism((CRANK, OUT), (Mesh("crank", "output", 31.5, 21.0, "belt", **how),)).speeds()["output"]
    assert (ratio(), ratio(crossed=True), ratio(slip=0.02)) == pytest.approx((1.5, -1.5, 1.47))


def test_a_crossed_belt_is_called_one():
    belt = lambda **how: describe(Mechanism((CRANK, OUT), (Mesh("crank", "output", 30, 20, "belt", **how),)))
    assert (belt(), belt(crossed=True)) == ("crank 30 : 20 output (belt)", "crank 30 : 20 output (crossed belt)")


@pytest.mark.parametrize("wrong", [
    dict(teeth_a=31.5), dict(teeth_a=0), dict(slip=0.01), dict(crossed=True), dict(kind="friction", crossed=True),
    dict(kind="belt", slip=1.0), dict(kind="belt", teeth_b=-3), dict(kind="belt", teeth_a=float("nan")),
    dict(kind="belt", teeth_b=float("inf")), dict(kind="belt", slip=float("nan")),
])
def test_a_mesh_that_can_not_exist_is_refused(wrong):
    with pytest.raises(ValueError):
        Mesh(**{"a": "crank", "b": "output", "teeth_a": 30, "teeth_b": 20} | wrong)


def test_clutch_carries_one_way_only():
    m = Mechanism((CRANK, OUT), (Clutch("crank", "output"),))
    there_and_back = np.array([0, 1, 2, 1, 0, 1.0])
    assert m.motion(there_and_back)["output"].tolist() == [0, 1, 2, 2, 2, 3]
    assert m.speeds()["output"] == 1


def test_undetermined_motion_is_an_error():
    m = Mechanism((CRANK, OUT, MID), (Planetary("output", "s1", "crank", 12, 36),))
    for ask in (lambda: m.motion(1.0), m.steady, m.mesh_orders):
        with pytest.raises(ValueError, match="does not determine"):
            ask()


def test_a_four_bar_has_only_two_ways_to_go_together():
    with pytest.raises(ValueError, match="branch"):
        Linkage("crank", "output", (0.06, 0.02, 0.055, 0.04), "four_bar", branch=0)


def test_a_slide_never_counts_as_turning(tmp_path):
    t = np.arange(90) / 30
    slide = AngleTrack("output", t, 40 * np.sin(t), t * 0 + 0.01, direction=0.5)
    assert slide.turns == 0 < replace(slide, direction=None).turns
    Evidence("a", "crank_steady", (slide,)).save(tmp_path / "e.json")
    assert Evidence.load(tmp_path / "e.json").track("output").direction == 0.5


def test_mechanism_round_trip():
    m = Mechanism(
        (Shaft("crank", True, (0.0, 0.01)), OUT, MID),
        (Mesh("crank", "s1", 48, 16, "crown", 0.02), Planetary("output", GROUND, "s1", 12, 36)),
        module=0.001,
        dynamics=Dynamics(viscous=0.4, coulomb=2.0),
    )
    assert Mechanism.from_json(m.to_json()) == m


def test_evidence_and_posterior_round_trip(tmp_path):
    t = np.arange(5) / 30
    e = Evidence(
        "a", "reverse", (AngleTrack("crank", t, t * 6, t * 0 + 0.01, centre=(320.5, 200.0), radius=61.0),),
        (OrderSpectrum("crank", np.arange(4.0), np.array([0, 1, 20, 1.0]), 0.1, (OrderPeak(2, 0.01, 20),)),),
        lost_motion=Measured(0.03, 0.004), inertia=Measured(2e-4, 1e-5), weight=(0.2, 0.02), warnings=("dark",),
    )
    e.save(tmp_path / "e.json")
    back = Evidence.load(tmp_path / "e.json")
    assert back.track("crank").angle == pytest.approx(t * 6)
    assert back.spectra[0].level_at(2.05) == 20
    assert (back.track("crank").centre, back.track("crank").radius) == ((320.5, 200.0), 61.0)
    assert (back.weight, back.inertia) == (e.weight, e.inertia)
    assert back.lost_motion == e.lost_motion and back.coast_viscous is None and back.warnings == ("dark",)

    raw = json.loads((tmp_path / "e.json").read_text())
    for new in ("weight", "inertia"):
        del raw[new]
    for new in ("centre", "radius", "end_to_end"):
        del raw["tracks"][0][new]
    (tmp_path / "old.json").write_text(json.dumps(raw))
    old = Evidence.load(tmp_path / "old.json")  # saved before there were such fields
    assert (old.weight, old.inertia, old.track("crank").centre) == (None, None, None)

    p = Posterior((Hypothesis(TWO_STAGE, 0.9, 0),), 0.1)
    p.save(tmp_path / "p.json")
    assert Posterior.load(tmp_path / "p.json") == p


def test_two_crown_wheels_on_one_side_of_a_lying_shaft_reverse_the_output():
    """Work the direction out from how the teeth move where they touch, not from the table of signs."""
    r_crank, r_pinion, r_output = 24.0, 8.0, 12.0  # the shaft lies along x, and both wheels rest on top of it
    crank = 1.0
    touching = np.cross([0, 0, crank], [r_crank, 0, 0])  # the wheels face each other, so this tooth is at +x
    shaft = touching[1] / np.cross([1, 0, 0], [0, 0, r_pinion])[1]
    touching = np.cross([shaft, 0, 0], [0, 0, r_pinion])
    output = touching[1] / np.cross([0, 0, 1], [-r_output, 0, 0])[1]

    train = lambda kind: Mechanism((CRANK, OUT, MID), (Mesh("crank", "s1", 48, 16, "crown"), Mesh("s1", "output", 16, 24, kind)))
    assert train("crown_reversed").speeds()["output"] == pytest.approx(output)
    assert train("crown").speeds()["output"] == pytest.approx(-output)


def test_an_unknown_rolling_shutter_is_not_the_same_as_none(tmp_path):
    from replicore.clip import read_info

    for written, means in (("", None), (', "readout_s": null', None), (', "readout_s": 0', 0), (', "readout_s": 0.02', 0.02)):
        (tmp_path / "clip.json").write_text('{"object": "box"' + written + "}")
        assert read_info(tmp_path / "clip.json").readout_s == means


# One train at 30% on its own, against four at 15% that can't be told apart: 60% together.
ALONE = Hypothesis(one_mesh(45, 15), 0.30, 0)
TOGETHER = [Hypothesis(one_mesh(20 + k, 60 + 3 * k), 0.15, 1) for k in range(4)]


def test_the_answer_comes_from_the_likeliest_group():
    p = Posterior((ALONE, *TOGETHER), 0.1)
    assert p.best is TOGETHER[0]
    assert p.group_probability(p.best.group) == pytest.approx(0.6)


def test_the_twin_lists_its_own_mechanism_first(tmp_path):
    """The page names the first one as the answer, beside a model of the best one."""
    build(Posterior((ALONE, *TOGETHER), 0.1), tmp_path, "box")
    twin = json.loads((tmp_path / "twin.json").read_text())
    assert twin["probability"]["group"] == pytest.approx(0.6)
    listed = [(a["couplings"][0]["teeth_a"], a["group"]) for a in twin["alternatives"]]
    assert listed == [(20, 1), (45, 0), (21, 1), (22, 1), (23, 1)]


def test_the_report_says_when_none_of_them_is_the_likeliest_answer(capsys):
    report(Posterior((ALONE,), 0.7))
    assert capsys.readouterr().out.startswith("Most likely, it's none of the mechanisms considered (70%).")
    report(Posterior((ALONE, *TOGETHER), 0.1))
    assert capsys.readouterr().out.startswith("Hidden gears: crank 20 : 60 output")
    report(Posterior(tuple(TOGETHER), 0.4))  # likelier than any one of them, but not than all four
    assert capsys.readouterr().out.startswith("Hidden gears: crank 20 : 60 output")
