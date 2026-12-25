"""The clip generator, checked against sums done by hand and against MuJoCo, never against its own code."""

import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from innards import stages
from innards.generator import clips
from innards.generator.simulate import simulate
from innards.mechanism import Clutch, Dynamics, Linkage, Mechanism, Mesh, Planetary, Shaft
from innards.shot import Camera, Recording, Shot
from innards.simple.generate import one_mesh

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


@pytest.mark.parametrize("phase", np.linspace(0, TURN, 7)[:-1])
def test_a_four_bar_starts_where_the_equations_start(phase):
    """Its output angle is known only up to whole turns, and picking the wrong one once threw the simulation."""
    m = train(Linkage("crank", "output", (0.06, 0.02, 0.055, 0.04), "four_bar", phase=phase))
    run = simulate(m, Shot(seconds=1.5, crank_hz=1.5), seed=0)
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
    assert run.play == pytest.approx(total)

    run = simulate(TWO, Shot(action, seconds=6, crank_hz=0.3), seed=2)
    assert lost_motion(run.angles["crank"], run.angles["output"], 9) < 1e-6


@pytest.mark.parametrize("seats, share", [(("crank", "ground", "output"), 1), (("ground", "crank", "output"), 3), (("output", "ground", "crank"), 4)])
def test_play_in_a_planetary_set_is_stated_at_the_sun(seats, share):
    """With the output held, a ring 3 times the sun's size takes up the play in a third of the angle, a carrier in a quarter."""
    m = train(Planetary(*seats, 18, 54, backlash=0.06))
    run = simulate(m, Shot("reverse", seconds=6, crank_hz=0.3), seed=2)
    assert run.play == pytest.approx(0.06 / share)
    ratio = m.speeds()["output"]
    assert lost_motion(run.angles["crank"], run.angles["output"], ratio) == pytest.approx(0.06 / share, rel=0.02)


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


def test_a_hung_weight_also_moves_what_is_beyond_a_clutch():
    """Coasting leaves the basket behind, so `dynamics` leaves it out. A weight has to get it going, so `driven` doesn't."""
    kg, radius = 0.1, 0.02
    for seed in range(4):
        m = train(Mesh("crank", "s1", 40, 20), Clutch("s1", "output", -1), dynamics=Dynamics(0.0, 2.0, 3e-4))
        run = simulate(m, Shot("hang_weight", seconds=3, weight_kg=kg, weight_radius_m=radius), seed)
        falling = (run.t > run.released + 0.1) & (run.t < min(run.landed or 9, run.released + 0.8))
        rate = 2 * np.polyfit(run.t[falling], np.abs(run.angles["crank"][falling]), 2)[0]
        d = run.driven
        assert rate == pytest.approx((kg * 9.81 * radius - d.coulomb * d.inertia) / (d.inertia + kg * radius**2), rel=0.02)
        assert d.inertia > 1.2 * run.mechanism.dynamics.inertia
    assert simulate(TWO, seed=1).driven.inertia == pytest.approx(ROLLING.inertia)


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


# The picture


def pinhole(point, camera_at, looking, up_hint, focal):
    """Textbook projection, written out here so that the generator can't mark its own work."""
    forward = np.array(looking, float) / np.linalg.norm(looking)
    right = np.cross(forward, up_hint)
    right /= np.linalg.norm(right)
    up = np.cross(right, forward)
    v = np.array(point, float) - camera_at
    return np.array([319.5 + focal * (v @ right) / (v @ forward), 199.5 - focal * (v @ up) / (v @ forward)])


def dot_scene(tilt_deg, towards, angle_at=lambda t: 0 * t + 0.6, shake=0.0, readout=0.0, exposure=0.0):
    """A dark table and one red dot, 40 mm from the shaft of a turning part. Returns frames and the camera."""
    from innards.generator import film, look

    camera = Camera(tilt_deg=tilt_deg, shake_px=shake, readout_s=readout, exposure_s=exposure)
    view = film.View.at((0.01, -0.02, 0), 0.4, np.radians(tilt_deg), towards)
    t = np.arange(4001) * 0.0005
    scale = 0.0004
    picture = look.Painter(0.05, scale).disc(0.04, 0, 0.004, (255, 0, 0)).done()
    still = film.Path(1.0, *np.zeros((3, 2)))
    ground = film.Flat(np.full((64, 64, 4), (0, 0, 0, 255), np.uint8), 0.1, still, -0.02)
    dot = film.Flat(picture, scale, film.Path(0.0005, 0 * t + 0.02, 0 * t + 0.01, angle_at(t)), 0.012)
    scene = film.Scene([ground], [dot], np.ones((400, 640)), grain=0.0)
    sway = film.Shake.of(camera, 2.0, np.random.default_rng(3))
    return lambda times: list(film.shoot(scene, view, camera, sway, np.asarray(times, float), 0)), view, sway


def centroid(frame) -> np.ndarray:
    weight = frame[:, :, 0].astype(float)
    y, x = np.indices(weight.shape)
    return np.array([(x * weight).sum(), (y * weight).sum()]) / weight.sum()


@pytest.mark.parametrize("tilt_deg", [0, 15, 30, 40])
@pytest.mark.parametrize("towards", [0.3, 2.5, 4.4])
def test_a_point_on_a_tilted_part_lands_where_the_equations_say(tilt_deg, towards):
    frames, view, _ = dot_scene(tilt_deg, towards)
    a, lean = 0.6, np.radians(tilt_deg)
    point = [0.02 + 0.04 * np.cos(a), 0.01 + 0.04 * np.sin(a), 0.012]
    camera_at = np.array([0.01, -0.02, 0]) + 0.4 * np.array(
        [np.sin(lean) * np.cos(towards), np.sin(lean) * np.sin(towards), np.cos(lean)]
    )
    expected = pinhole(point, camera_at, np.array([0.01, -0.02, 0]) - camera_at, [0, 1, 0], 200 / np.tan(0.35))
    assert np.linalg.norm(centroid(frames([0.0])[0]) - expected) < 0.5
    if tilt_deg >= 30:  # and the check can tell a tilted camera from a straight one
        straight = pinhole(point, np.array([0.01, -0.02, 0.4]), [0, 0, -1], [0, 1, 0], 200 / np.tan(0.35))
        assert np.linalg.norm(straight - expected) > 1


def test_a_rolling_shutter_shows_each_row_at_its_own_time():
    spin = 25.0  # rad/s, fast enough to turn 29 degrees while the rows are read
    frames, view, _ = dot_scene(20, 1.0, angle_at=lambda t: spin * t, readout=0.02)
    for start in (0.1, 0.23, 0.31):
        seen = centroid(frames([start])[0])
        at_row = spin * (start + seen[1] / 399 * 0.02)
        where = lambda a: view.project([0.02 + 0.04 * np.cos(a), 0.01 + 0.04 * np.sin(a), 0.012])
        assert np.linalg.norm(seen - where(at_row)) < 0.5
        assert np.linalg.norm(seen - where(spin * start)) > 1  # ignoring the shutter is wrong


def test_blur_covers_the_exposure_and_nothing_more():
    """A dot smeared evenly over a length spreads by length^2 / 12 along the way it moves."""
    spin, spread = 12.0, []
    for exposure in (0.0, 0.016):
        frames, _, _ = dot_scene(0, 0, angle_at=lambda t: spin * t, exposure=exposure)
        weight = frames([0.2])[0][:, :, 0].astype(float)
        y, x = np.indices(weight.shape)
        cx, cy = centroid(np.dstack([weight]))
        spread.append(((((x - cx) ** 2 + (y - cy) ** 2) * weight).sum()) / weight.sum())
    moved = spin * 0.016 * 0.04 * 549.5 / 0.388
    assert np.sqrt(12 * (spread[1] - spread[0])) == pytest.approx(moved, rel=0.1)


@pytest.mark.parametrize("asked", [0.0, 1.0, 4.0])
def test_shake_is_as_large_as_asked(asked):
    frames, view, _ = dot_scene(10, 1.0, shake=asked)
    path = np.array([centroid(f) for f in frames(np.arange(0, 2, 1 / 20))])
    assert np.sqrt(np.mean(np.sum((path - path.mean(axis=0)) ** 2, axis=1))) == pytest.approx(asked, rel=0.15, abs=0.02)


def test_brightness_scales_the_picture():
    from innards.generator import film

    grey = np.full((8, 8, 4), (100, 100, 100, 255), np.uint8)
    ground = film.Flat(grey, 1.0, film.Path(1.0, *np.zeros((3, 2))), -0.02)
    scene = film.Scene([ground], [], np.ones((400, 640)), grain=0.0)
    camera = Camera(brightness=0.4)
    sway = film.Shake.of(camera, 1.0, np.random.default_rng(0))
    frame = next(film.shoot(scene, film.View.at((0, 0, 0), 0.4), camera, sway, np.zeros(1), 0))
    assert frame.mean() == pytest.approx(40, abs=1)


ACTIONS = ("crank_steady", "crank_slow", "reverse", "coast", "hold_output", "hang_weight")


@pytest.mark.slow
@pytest.mark.parametrize("uneven", [False, True])
def test_a_tracker_that_never_saw_this_code_reads_the_true_angles(uneven, tmp_path):
    """The simple tracker was written for the simple clips. It should agree on which way things turn, and how far."""
    from innards.clip import Clip
    from innards.generator import make_clip
    from innards.generator.look import Look
    from innards.simple.track import track

    dressed = Look.random(np.random.default_rng(0), Camera())
    dressed = replace(dressed, output="solid", mark="sticker", output_colour="white", mark_colour="blue", crank="arm", crank_mark=True, hand=False, sheen=0.0)
    camera = Camera(jitter_s=0.004, dropped=0.05) if uneven else Camera()  # 4 ms is 3 degrees of the output
    make_clip(train(Mesh("crank", "output", 40, 20)), tmp_path, Shot(seconds=4, crank_hz=1.0), camera, seed=1, look=dressed)
    truth = json.loads((tmp_path / "truth.json").read_text())
    for part in track(Clip.open(tmp_path)).tracks:
        true = np.array(truth["angles"][part.part])
        assert np.ptp(true) > 6
        off = part.angle - true
        assert np.degrees(np.std(off)) < 1, part.part


@pytest.mark.slow
@pytest.mark.parametrize("level, seed", [(3, 2), (3, 6), (3, 11), (3, 20), (4, 0), (4, 4), (4, 6), (5, 1), (5, 5)])
def test_every_kind_of_machine_makes_a_clip(level, seed, tmp_path):
    """Crowns of both kinds, a side output, belts, planetary sets, a salad spinner, a bike, a slide and a four-bar, filmed as badly as the level says."""
    from innards.clip import Clip
    from innards.generator import make_clip, random_case

    m, shot, camera, recording = random_case(seed, level)
    make_clip(m, tmp_path, replace(shot, seconds=1.0), camera, recording, seed)
    clip, truth = Clip.open(tmp_path), json.loads((tmp_path / "truth.json").read_text())
    assert sum(1 for _ in clip.frames(gray=True)) == len(truth["t"])
    assert 20 <= len(truth["t"]) <= shot.fps  # some go missing, and a phone may slow to 24 a second
    assert Mechanism.from_json(truth["mechanism"]) == m and truth["fits"]
    assert clip.sound().samples.std() > 0.01
    for p in clip.info.parts:
        assert 5 < p.radius < 260 and -40 < p.centre[0] < 680 and -40 < p.centre[1] < 440


@pytest.mark.slow
@pytest.mark.parametrize("action", ACTIONS)
def test_every_action_makes_a_clip_that_opens(action, tmp_path):
    from innards.clip import Clip
    from innards.generator import make_clip

    folder = tmp_path / "clip"
    make_clip(train(Mesh("crank", "output", 45, 15)), folder, Shot(action, seconds=2, crank_hz=1.0), seed=3)
    clip = Clip.open(folder)
    assert clip.info.action == action and clip.info.synthetic
    assert {p.name for p in clip.info.parts} == {"crank", "output"}
    times = [t for t, _ in clip.frames(gray=True)]
    truth = json.loads((folder / "truth.json").read_text())
    assert np.allclose(times, truth["t"], atol=1e-3) and len(times) == 120
    assert abs(len(clip.sound().samples) / 48_000 - 2) < 0.1
    assert all(truth["angles"][k][0] == 0 for k in ("crank", "output"))
    for clicked, true in zip(clip.info.parts, truth["parts"]):
        off = np.hypot(*np.subtract(clicked.centre, true["centre"]))
        assert off <= 0.1 * true["radius"] + 0.1


# The layout and the random machines


def masks(layout, cells=260):
    """Each solid painted on a grid, so overlaps are found by counting cells and not by the layout's own sums."""
    lo, hi = layout.case_centre - layout.case_half, layout.case_centre + layout.case_half
    x, y = np.meshgrid(np.linspace(lo[0], hi[0], cells), np.linspace(lo[1], hi[1], cells))
    for s in layout.solids:
        (x0, y0), (x1, y1) = s.start, s.end
        along = np.array([x1 - x0, y1 - y0])
        part = np.clip(((x - x0) * along[0] + (y - y0) * along[1]) / max(along @ along, 1e-12), 0, 1)
        far = np.hypot(x - x0 - part * along[0], y - y0 - part * along[1])
        yield s, (far < s.radius) & (far >= s.hole)


def overlaps(layout) -> list:
    painted, bad = list(masks(layout)), []
    for i, (a, pa) in enumerate(painted):
        for b, pb in painted[:i]:
            shared = (pa & pb).sum()
            # Teeth that mesh reach into each other by up to two modules, which is a sliver and not an overlap.
            mesh = a.gear and b.gear and (a.slot, a.axes | b.axes) in layout.meshing
            if a.slot == b.slot and not a.axes & b.axes and shared > (0.25 * min(pa.sum(), pb.sum()) + 4 if mesh else 0):
                bad.append((a, b, shared))
    return bad


def machines(level, count, start=0):
    from innards.generator import random_case

    return [random_case(seed, level) for seed in range(start, start + count)]


@pytest.mark.parametrize("level", [1, 2, 3, 4, 5])
def test_random_machines_fit_in_their_case(level):
    from innards.generator.layout import arrange

    for i, (m, *_) in enumerate(machines(level, 25)):
        layout = arrange(m, np.random.default_rng(i))
        assert layout.fits
        assert layout.mechanism == m  # a placed mechanism stays where it was put
        assert not overlaps(layout), m
        at = {s.name: np.array(s.position) for s in m.shafts}
        for c in m.couplings:
            if isinstance(c, Mesh) and c.kind in ("external", "internal", "friction"):
                apart = c.teeth_b - c.teeth_a if c.kind == "internal" else c.teeth_a + c.teeth_b
                assert np.hypot(*(at[c.a] - at[c.b])) == pytest.approx(abs(apart) * m.module / 2, rel=1e-6)
        for end, s in ((e, s) for s in layout.solids for e in (s.start, s.end) if not s.leaves):
            off = np.abs(end - layout.case_centre)
            assert np.all((np.hypot(*off) if layout.round else off) + s.radius <= layout.case_half + 1e-9)


def test_the_overlap_check_can_fail():
    from innards.generator.layout import arrange

    at = {"crank": (0.0, 0.0), "s1": (0.048, 0.0), "output": (0.024, 0.0)}  # the output runs through both gears
    m = replace(TWO, module=0.0015, shafts=tuple(replace(s, position=at[s.name]) for s in TWO.shafts))
    layout = arrange(m, np.random.default_rng(0))
    assert not layout.fits and overlaps(layout)


def test_levels_hold_what_they_promise():
    kinds = lambda m: {c.kind if isinstance(c, Mesh | Linkage) else type(c).__name__ for c in m.couplings}
    one, two, three, four, five = ([case[0] for case in machines(level, 60)] for level in (1, 2, 3, 4, 5))
    assert all(kinds(m) == {"external"} and len(m.couplings) == 1 for m in one)
    assert all(kinds(m) == {"external"} and len(m.couplings) == 2 for m in two)
    assert all(len(m.couplings) == 3 for m in three)
    assert set().union(*map(kinds, three)) >= {"external", "internal", "crown", "chain", "belt", "friction"}
    assert any(a.b == b.a and a.teeth_b == b.teeth_a for m in three for a, b in zip(m.couplings, m.couplings[1:]))
    assert set().union(*map(kinds, four)) >= {"Planetary", "Clutch", "crown", "chain"}
    assert set().union(*map(kinds, five)) >= {"crank_slider", "four_bar"}
    assert all(kinds(m) & {"crank_slider", "four_bar"} for m in five)


def test_round_ratios_are_as_common_as_odd_ones():
    simple = lambda c: max(c.teeth_a, c.teeth_b) // np.gcd(c.teeth_a, c.teeth_b) <= 5
    pairs = [c for m, *_ in machines(2, 150) for c in m.couplings]
    assert 0.38 < np.mean([simple(c) for c in pairs]) < 0.66
    assert np.mean([np.gcd(c.teeth_a, c.teeth_b) > 1 for c in pairs]) > 0.45


def test_a_case_comes_out_the_same_twice_and_different_with_another_seed():
    from innards.generator import random_case

    assert random_case(11, 3) == random_case(11, 3)
    assert random_case(11, 3) != random_case(12, 3)
    with pytest.raises(ValueError, match="level"):
        random_case(0, 6)


def test_one_machine_can_be_filmed_again_and_told_what_to_do():
    from innards.generator import random_case

    machine, shot, camera, recording = random_case(11, 3)
    told = random_case(11, 3, action="crank_slow")
    assert told[0] == machine and told[1].action == "crank_slow"
    assert told[1].seconds >= 12 and told[1].crank_hz <= 0.6  # as slow clips are, whatever it would have picked
    assert random_case(11, 3, action=shot.action) == (machine, shot, camera, recording)
    again = [random_case(11, 3, take=take) for take in range(4)]
    assert again[0] == (machine, shot, camera, recording)
    assert all(case[0] == machine for case in again)
    assert len({repr(case[2:]) for case in again}) == 4
    with pytest.raises(ValueError, match="take"):
        random_case(11, 3, take=-1)  # it would draw from the machine's own numbers
    # The room and the phone change from one take to the next. How uneven the teeth are doesn't.
    recordings = [recording, told[3], *(case[3] for case in again)]
    assert len({r.unevenness for r in recordings}) == 1 < len({r.noise_db for r in recordings})


def test_higher_levels_are_filmed_worse():
    cameras = [[case[2] for case in machines(level, 40)] for level in (1, 2, 5)]
    for name in ("tilt_deg", "shake_px", "readout_s", "exposure_s", "crf"):
        means = [np.mean([getattr(c, name) for c in some]) for some in cameras]
        assert means[0] < means[1] < means[2] or (name != "tilt_deg" and means[0] <= means[1] < means[2])
    assert all(c.shake_px == 0 for c in cameras[0])


@pytest.mark.parametrize("exposure", [0.0, 0.016])
def test_cutting_off_empty_margins_changes_nothing(exposure, monkeypatch):
    """The same lopsided part, drawn from a tight picture and from one with its margins left on."""
    from innards.generator import film, look

    def frame():
        t = np.arange(2001) * 0.0005
        paint = look.Painter(0.06, 0.0005).bar(-0.01, 0.004, 0.05, 0.02, 0.012, (200, 40, 40)).disc(0.03, -0.03, 0.006, (40, 200, 40))
        part = film.Flat(paint.done(), 0.0005, film.Path(0.0005, 0 * t, 0 * t, 9 * t), 0.01)
        ground = film.Flat(np.full((8, 8, 4), (60, 60, 60, 255), np.uint8), 1.0, film.Path(1.0, *np.zeros((3, 2))), -0.02)
        camera = Camera(tilt_deg=25, readout_s=0.02, exposure_s=exposure)
        scene = film.Scene([ground], [part], np.ones((400, 640)), grain=0.0)
        view = film.View.at((0, 0, 0), 0.4, np.radians(25), 1.0)
        return part, next(film.shoot(scene, view, camera, film.Shake.of(camera, 1.0, np.random.default_rng(0)), np.array([0.3]), 0))

    tight, one = frame()

    def untrimmed(self):
        self._radius, self._round, self._tipped, self._travels = max(self.picture.shape[:2]), False, False, False

    monkeypatch.setattr(film.Flat, "__post_init__", untrimmed)
    loose, two = frame()
    assert tight.picture.size < 0.7 * loose.picture.size and one.max() > 150
    assert np.abs(one.astype(int) - two.astype(int)).mean() < 0.02


def test_the_benchmark_only_draws_the_seeds_it_is_given(monkeypatch):
    """Seeds from 90000 up are kept for the final score, so nothing may wander there looking for an easier machine."""
    import runpy

    from innards.generator import random_case

    benchmark = runpy.run_path(str(Path(__file__).parents[1] / "benchmarks" / "generator.py"))
    drawn = set()

    def watched(seed, level):
        assert seed < 24, f"drew seed {seed}"
        drawn.add(seed)
        return random_case(seed, level)

    monkeypatch.setitem(benchmark["machine_for"].__globals__, "random_case", watched)
    for seed in range(24):
        assert benchmark["steady_ratio"](benchmark["machine_for"](seed))
    assert drawn == set(range(24))


def ratio_at_the_contact(c: Mesh, layout) -> float:
    """Speed of b over speed of a, from where the layout puts the wheels: both surfaces move alike where they touch."""
    m, front = layout.mechanism, np.array([0.0, 0.0, 1.0])
    at = {n: np.array([*m.shaft(n).position, 0.0]) for n in (c.a, c.b)}
    axis = {n: np.array(m.shaft(n).axis) for n in (c.a, c.b)}
    radius = {c.a: m.module * c.teeth_a / 2, c.b: m.module * c.teeth_b / 2}
    if c.kind in ("crown", "crown_reversed"):
        wheel, pinion = (c.b, c.a) if abs(axis[c.a][2]) < 0.5 else (c.a, c.b)
        lying = {s.slot for s in layout.solids if s.gear and s.axes == {pinion}}
        flat = {s.slot for s in layout.solids if s.gear and s.axes == {wheel} and np.isclose(s.radius, radius[wheel] + m.module)}
        nearer = {p < w for p in lying for w in flat if abs(p - w) == 1}
        assert len(nearer) == 1, "the pinion has to lie right in front of its wheel or right behind it"
        out = (at[pinion] - at[wheel]) / np.linalg.norm(at[pinion] - at[wheel])
        arm = {wheel: radius[wheel] * out, pinion: radius[pinion] * front * (-1 if nearer.pop() else 1)}
    else:
        way = (at[c.b] - at[c.a]) / np.linalg.norm(at[c.b] - at[c.a])
        if c.kind in ("belt", "chain"):  # one straight run, touching both wheels on the same side
            arm = {n: radius[n] * np.cross(front, way) for n in (c.a, c.b)}
        elif c.kind == "internal":  # both wheels are on the same side of the point where they touch
            arm = {n: radius[n] * way * (1 if radius[c.a] > radius[c.b] else -1) for n in (c.a, c.b)}
        else:
            arm = {c.a: radius[c.a] * way, c.b: -radius[c.b] * way}
    speed = {n: np.cross(axis[n], arm[n]) for n in (c.a, c.b)}
    ratio = speed[c.a] @ speed[c.b] / (speed[c.b] @ speed[c.b])
    assert np.allclose(speed[c.a], ratio * speed[c.b]), f"{c} would grind"
    return ratio


def test_wheels_turn_the_way_their_teeth_push_them():
    from innards.generator import random_case
    from innards.generator.layout import arrange

    seen, pairs = {}, []
    for seed in range(300):
        for level in (3, 4):
            layout = arrange(random_case(seed, level)[0], np.random.default_rng(seed))
            for c in layout.mechanism.couplings:
                if isinstance(c, Mesh):
                    seen[c.kind] = seen.get(c.kind, 0) + 1
                    assert np.isclose(ratio_at_the_contact(c, layout), c.ratio), (seed, level, c)
                    pairs += [(c.kind, d.kind) for d in layout.mechanism.couplings if isinstance(d, Mesh) and {c.kind, d.kind} <= {"crown", "crown_reversed"} and d.a == c.b]
    assert set(seen) == {"external", "internal", "crown", "crown_reversed", "belt", "chain", "friction"}
    same, opposite = pairs.count(("crown", "crown_reversed")), pairs.count(("crown", "crown"))
    assert len(pairs) == same + opposite > 30 and 0.3 < same / len(pairs) < 0.7  # as often on one side of the shaft as on both


@pytest.mark.parametrize("kind", ["gear and clutch", "salad spinner", "no clutch"])
def test_a_coast_gives_back_the_friction_that_is_written_down(kind):
    """Fit friction to the crank's angle after it is let go, and compare it with the truth."""
    from scipy.optimize import least_squares

    machine = {
        "gear and clutch": train(Mesh("crank", "s1", 40, 20), Clutch("s1", "output", -1)),
        "salad spinner": train(Planetary("s1", "crank", "ground", 12, 48), Clutch("s1", "output", 1)),
        "no clutch": train(Mesh("crank", "s1", 40, 20), Mesh("s1", "output", 30, 20)),
    }[kind]
    for seed in range(5):
        run = simulate(machine, Shot("coast", 9.0, 1.5), seed)
        free = run.t >= run.released
        t, x = run.t[free] - run.released, np.abs(run.angles["crank"][free])
        x = x - x[0]

        def coasted(p):
            speed, b, c = np.exp(p)
            moving = np.minimum(t, np.log(1 + speed * b / c) / b)
            return (speed + c / b) * (1 - np.exp(-b * moving)) / b - c / b * moving

        fit = least_squares(lambda p: (coasted(p) - x)[::50], np.log([x[20] / t[20], 0.3, 3.0]), x_scale=0.1)
        true = run.mechanism.dynamics
        assert np.allclose(np.exp(fit.x[1:]), [true.viscous, true.coulomb], rtol=0.03), (kind, seed)
        speeds = {k: np.abs(np.diff(run.angles[k][free])) for k in run.angles}
        if kind != "no clutch":
            assert speeds["output"][2000] > speeds["s1"][2000]  # the bowl really is running on by itself


def test_the_case_does_not_give_away_the_gears():
    """With one fixed margin, the outline left a third of the gear pairs that the ratio and the shaft distance allow."""
    import runpy

    from innards.generator import random_case
    from innards.generator.layout import arrange

    pairs_left = runpy.run_path(str(Path(__file__).parents[1] / "benchmarks" / "generator.py"))["pairs_left"]
    without, having = np.array([pairs_left(seed) for seed in range(100)]).T
    assert having.mean() > 0.8 * without.mean()
    margins, depths = [], {}
    for seed in range(60):
        lay = arrange(random_case(seed, 2)[0], np.random.default_rng(seed))
        inside = [s for s in lay.solids if not s.leaves]
        low = np.min([np.minimum(s.start, s.end) - s.radius for s in inside], axis=0) - (lay.case_centre - lay.case_half)
        high = lay.case_centre + lay.case_half - np.max([np.maximum(s.start, s.end) + s.radius for s in inside], axis=0)
        margins.append([*low, *high])
        depths.setdefault(max(s.slot for s in lay.solids), []).append(lay.depth)
    assert np.min(margins) > 0.001 and np.median(np.ptp(margins, axis=1)) > 0.005
    assert np.abs(np.corrcoef(np.array(margins).T) - np.eye(4)).max() < 0.4  # each side has its own
    assert min(np.ptp(d) for d in depths.values()) > 0.005


def test_a_person_hangs_the_lightest_ordinary_weight_that_moves_it():
    """The weight is written in clip.json, so it may only say what trying a few weights would."""
    ordinary = [0.002, 0.005, 0.01, 0.02, 0.05, 0.1, 0.2, 0.5]
    picked = set()
    for seed in range(8):
        run = simulate(replace(TWO, dynamics=Dynamics()), Shot("hang_weight", 5.0), seed)
        kg, radius = run.weight
        assert kg in ordinary
        picked.add(kg)
        turned = lambda r: np.ptp(r.angles["crank"][r.t < r.released + 3.2]) / TURN
        assert turned(run) > 0.8 or run.landed
        if kg > ordinary[0]:
            lighter = simulate(run.mechanism, Shot("hang_weight", 5.0, weight_kg=ordinary[ordinary.index(kg) - 1], weight_radius_m=radius), seed)
            assert turned(lighter) < 1.05
    assert len(picked) >= 3


def test_frames_come_at_uneven_times_and_the_file_says_when(tmp_path):
    from innards.generator import make_clip

    clip = make_clip(train(Mesh("crank", "output", 40, 20)), tmp_path, Shot(seconds=1.5), Camera(jitter_s=0.002, dropped=0.08), seed=3)
    stamped, true = np.array([t for t, _ in clip.frames(gray=True)]), np.array(json.loads((tmp_path / "truth.json").read_text())["t"])
    assert len(stamped) == len(true) < 88
    assert np.abs(stamped - true).max() < 1e-4
    gaps = np.diff(stamped)
    assert gaps.min() > 0 and gaps.max() > 1.5 / 60 and np.std(gaps[gaps < 1.4 / 60]) > 0.001


def test_a_phone_in_the_dark_can_slow_down_to_24_frames_a_second():
    from innards.generator.film import frame_times

    t = frame_times(Camera(slows_at=2.0), Shot(seconds=5.0, fps=60), np.random.default_rng(0))
    assert np.allclose(np.diff(t[t < 1.9]), 1 / 60) and np.allclose(np.diff(t[t > 2.1]), 1 / 24) and t[-1] < 5
    assert np.allclose(np.diff(frame_times(Camera(), Shot(seconds=5.0), np.random.default_rng(0))), 1 / 60)


def test_time_gets_less_even_from_level_to_level():
    from innards.generator import random_case

    cameras = {level: [random_case(seed, level)[2] for seed in range(40)] for level in (1, 3, 5)}
    assert all(c.jitter_s == c.dropped == 0 and c.slows_at is None for c in cameras[1])
    for field in ("jitter_s", "dropped"):
        size = {k: np.mean([getattr(c, field) for c in v]) for k, v in cameras.items()}
        assert 0 < size[3] < size[5]
    assert any(c.slows_at is not None for c in cameras[5])


def test_the_readout_time_in_clip_json_is_only_what_a_person_could_know():
    from innards.generator.clips import looked_up

    rng = np.random.default_rng(0)
    given = np.array([[true, looked_up(true, rng)] for true in np.random.default_rng(1).uniform(0.003, 0.032, 400)], float)
    said = given[~np.isnan(given[:, 1])]
    assert 0.3 < len(said) / len(given) < 0.7  # often nobody knows
    assert set(said[:, 1]) == {0.006, 0.02}  # one for iPhones and one for the others
    assert np.median(np.abs(said[:, 1] / said[:, 0] - 1)) > 0.15
    assert {looked_up(0.0, rng) for _ in range(20)} == {None, 0.0}  # a camera without one, which is not the same as not knowing


@pytest.mark.parametrize("level", [3, 4, 5])
def test_most_harder_machines_have_a_shaft_nobody_sees(level):
    from innards.generator import random_case

    machines = [random_case(seed, level)[0] for seed in range(100)]
    assert np.mean([len(m.hidden) > 0 for m in machines]) >= 0.8
    toothed = lambda c: isinstance(c, Planetary) or isinstance(c, Mesh) and c.kind not in ("belt", "friction")
    assert np.mean([any(toothed(c) for c in m.couplings) for m in machines]) >= 0.8


@pytest.mark.parametrize("kind, turns", [("external", -0.5), ("friction", -0.5), ("internal", 0.5), ("belt", 0.5), ("chain", 0.5)])
def test_each_kind_of_wheel_turns_its_partner_the_right_way(kind, turns):
    """Worked out by hand: wheels that touch turn opposite ways, and a belt, a chain or a ring turns both the same way."""
    run = simulate(train(Mesh("crank", "output", 20, 40, kind)), Shot("crank_steady", 2.0, 1.0), seed=2)
    crank, output = run.angles["crank"], run.angles["output"]
    assert abs(crank[-1]) > 3 and np.isclose((output[-1] - output[0]) / (crank[-1] - crank[0]), turns)


def rotated(v, axis, angle):
    """Right-hand rule, by Rodrigues' formula."""
    v, axis = np.asarray(v, float), np.asarray(axis, float)
    return v * np.cos(angle) + np.cross(axis, v) * np.sin(angle) + axis * (axis @ v) * (1 - np.cos(angle))


@pytest.mark.parametrize("axis", [(1.0, 0.0, 0.0), (0.0, -1.0, 0.0)])
@pytest.mark.parametrize("part", ["skin", "face"])
def test_a_wheel_on_the_side_is_filmed_turning_the_way_its_axis_says(axis, part):
    from innards.generator import film

    axis, front, r = np.array(axis), np.array([0.0, 0.0, 1.0]), 0.03
    towards = np.arctan2(axis[1], axis[0])
    t = np.arange(2001) * 0.0005
    path = film.Path(0.0005, 0 * t, 0 * t, 2.5 * t)
    if part == "skin":
        skin = np.full((360, 60, 4), (30, 30, 30, 255), np.uint8)
        skin[355:, 27:33], skin[:5, 27:33] = 255, 255  # a mark halfway along, facing the front at angle 0
        layer, mark = film.Drum(skin, np.zeros(3), axis, r, 0.04, path), r * front
    else:
        face = np.full((121, 121, 4), (30, 30, 30, 255), np.uint8)
        face[57:64, 97:104] = 255  # 40 texels out along the picture's own x, which is towards the front
        basis = np.stack([front, np.cross(axis, front), axis], axis=1)
        layer, mark = film.Flat(face, 0.0005, path, 0.0, basis=basis), 0.02 * front
    ground = film.Flat(np.full((8, 8, 4), (90, 90, 90, 255), np.uint8), 1.0, film.Path(1.0, *np.zeros((3, 2))), -0.05)
    camera, view = Camera(tilt_deg=45), film.View.at((0, 0, 0), 0.25, np.radians(45), towards)
    scene = film.Scene([ground], [layer], np.ones((400, 640)), grain=0.0)
    for moment in (0.0, 0.25):
        frame = next(film.shoot(scene, view, camera, film.Shake.of(camera, 1.0, np.random.default_rng(0)), np.array([moment]), 0))
        y, x = np.nonzero(frame.min(axis=2) > 140)
        assert np.hypot(*(np.array([x.mean(), y.mean()]) - view.project(rotated(mark, axis, 2.5 * moment)))) < 2


def test_the_scene_turns_a_side_wheel_by_the_true_angle():
    from innards.generator import film, random_case
    from innards.generator.clips import Stage
    from innards.generator.layout import arrange
    from innards.generator.look import Look

    m = next(m for m in (random_case(seed, 3)[0] for seed in range(200)) if abs(m.shaft("output").axis[2]) < 0.5)
    rng = np.random.default_rng(0)
    layout = arrange(m, rng)
    run = simulate(layout.mechanism, Shot(seconds=1.0), 0)
    layers = Stage(layout, run, Look.random(rng, Camera()), Camera(tilt_deg=40), rng).scene.moving
    drum = next(x for x in layers if isinstance(x, film.Drum))
    face = next(x for x in layers if isinstance(x, film.Flat) and abs(x.basis[2, 2]) < 0.5)
    assert np.allclose(drum.axis, m.shaft("output").axis) and np.allclose(face.basis[:, 2], drum.axis)
    assert np.isclose(np.linalg.det(face.basis), 1)
    for layer in (drum, face):
        assert np.allclose(layer.path.angle, run.angles["output"]) and np.ptp(layer.path.angle) > 0.1


@pytest.mark.parametrize("delay", [0.05, -0.03])
def test_a_positive_delay_makes_the_sound_late(delay):
    from innards.generator.clips import _record

    run = simulate(TWO, Shot(seconds=1.5), 0)
    plain, late = (_record(run, 1.5, Recording(delay_s=d), 0)[0].astype(float) for d in (0.0, delay))
    n = 1 << 18
    match = np.fft.irfft(np.fft.rfft(late, n) * np.conj(np.fft.rfft(plain, n)), n)
    lag = int(np.argmax(match))
    assert abs((lag - n if lag > n / 2 else lag) / 48_000 - delay) < 0.001


def test_clicks_are_off_by_as_much_as_a_persons(tmp_path):
    from innards.generator import make_clip

    off = []
    for seed in range(6):
        clip = make_clip(TWO, tmp_path / str(seed), Shot(seconds=0.1), seed=seed)
        true = {p["name"]: p for p in json.loads((clip.folder / "truth.json").read_text())["parts"]}
        for p in clip.info.parts:
            t = true[p.name]
            off.append([np.hypot(*np.subtract(p.centre, t["centre"])) / t["radius"], abs(p.radius / t["radius"] - 1)])
    off = np.array(off)
    assert off.max() < 0.11 and (np.sqrt(np.mean(off**2, axis=0)) > 0.03).all()


@pytest.mark.parametrize("delay", [0.05, -0.05])
def test_a_delay_leaves_no_silence_to_measure(delay):
    """The sound was once moved along and filled up with zeros, so their length was the answer."""
    from innards.generator.clips import _record

    run = simulate(TWO, Shot(seconds=1.5), 0)
    plain, moved = (_record(run, 1.5, Recording(delay_s=d), 0)[0] for d in (0.0, delay))
    assert len(moved) == len(plain) == 1.5 * 48_000
    loud = lambda sound: np.array([np.std(x) for x in (*np.split(sound[:2400], 4), *np.split(sound[-2400:], 4))])
    assert (loud(moved) > 0.3 * loud(plain)).all()  # it starts quiet, because nothing turns yet, but never silent
    assert np.count_nonzero(moved == 0) < 10


def test_the_file_plays_its_sound_when_it_happened(tmp_path):
    from innards.clip import Clip
    from innards.generator.clips import _write

    times, sound = np.arange(60) / 30, np.zeros(96_000, np.float32)
    sound[60_000:60_050] = 0.9  # a knock 1.25 seconds in
    pictures = (np.full((400, 640, 3), 90, np.uint8) for _ in times)
    _write(tmp_path / "clip.mp4", pictures, times, 30, 23, sound, 96_000)
    heard = Clip(tmp_path).sound()
    assert heard.t[np.abs(heard.samples).argmax()] == pytest.approx(1.25, abs=0.003)


def test_clip_json_and_truth_say_what_was_filmed(tmp_path):
    from innards.generator import make_clip

    m = replace(TWO, dynamics=Dynamics(0.3, 2.0, 3e-4))
    shot = Shot("hang_weight", seconds=1.0, weight_kg=0.05, weight_radius_m=0.02)
    clip = make_clip(m, tmp_path, shot, Camera(readout_s=0.0137), seed=5)
    assert (clip.info.weight_kg, clip.info.weight_radius_m) == (0.05, 0.02)
    assert clip.info.readout_s in (None, 0.02)  # what a person could look up, and not the real 0.0137
    truth = json.loads((tmp_path / "truth.json").read_text())
    speed = {"crank": 1, "s1": 3, "output": 9}
    total = {k: sum(v[k] * speed[n] ** p for n, v in truth["shafts"].items()) for k, p in (("inertia", 2), ("viscous", 2), ("coulomb", 1))}
    assert total["inertia"] == pytest.approx(3e-4)
    assert (total["viscous"] / 3e-4, total["coulomb"] / 3e-4) == (pytest.approx(0.3), pytest.approx(2.0))
    assert truth["driven"] == pytest.approx({"viscous": 0.3, "coulomb": 2.0, "inertia": 3e-4})


def test_a_planetary_set_sounds_at_the_tooth_count_of_its_meshes():
    from innards.generator.clips import _as_gears

    crank = np.linspace(0, TURN, 50)
    m = train(Planetary("crank", "ground", "output", 18, 54))
    pairs, _, turned = _as_gears(m, crank, m.motion(crank))
    (c,) = pairs.couplings
    # With the ring held, sun x ring / (sun + ring) teeth meet per turn of the sun.
    for teeth, name in ((c.teeth_a, c.a), (c.teeth_b, c.b)):
        assert abs(np.ptp(turned[name])) / TURN * teeth == pytest.approx(18 * 54 / (18 + 54))


def test_one_machine_can_be_filmed_several_times(tmp_path):
    from innards.generator import make_clip, random_case

    m = random_case(702, 4)[0]
    truths = []
    for seed, machine in ((700, 9), (701, 9), (9, None), (700, None)):
        make_clip(m, tmp_path / f"{seed}-{machine}", Shot(seconds=0.3), seed=seed, machine_seed=machine)
        truths.append(json.loads((tmp_path / f"{seed}-{machine}" / "truth.json").read_text()))
    first, second, alone, other = truths
    for same in ("shafts", "look", "mechanism", "driven"):
        assert first[same] == second[same] == alone[same]
    assert first["shafts"] != other["shafts"]
    assert first["angles"] != second["angles"]  # but nobody cranks the same way twice


def _knocks(seed: int, machine_seed: int | None) -> np.ndarray:
    """How loud each of 20 teeth is, from two turns of a dry recording."""
    from innards.simple.sound import RATE, synthesize

    t = np.arange(0, 2.0005, 1 / 2000)
    turn = 2 * np.pi * t + 0.1
    dry = Recording(noise_db=-80, echo_s=0, unevenness=0.4, knocks_per_s=0)
    sound = synthesize(one_mesh(20, 20), t, {"crank": turn, "output": -turn}, dry, seed, machine_seed)
    return np.square(sound[: 2 * RATE]).reshape(2, 20, -1).sum(axis=(0, 2))


def test_one_machine_sounds_the_same_in_every_clip():
    """Its teeth are as uneven in the second clip as in the first, or several clips would look like several machines."""
    first = _knocks(1, 7)
    assert np.corrcoef(first, _knocks(2, 7))[0, 1] > 0.9
    assert abs(np.corrcoef(first, _knocks(1, 8))[0, 1]) < 0.7


def test_one_machine_has_the_same_case_in_every_clip():
    from innards.simple.sound import synthesize

    t = np.arange(0, 2.0005, 1 / 2000)
    turn = 2 * np.pi * t + 0.1
    even = Recording(noise_db=-80, echo_s=0, unevenness=0, knocks_per_s=0)  # even teeth, so only the case is left

    def tone(seed, machine_seed):
        sound = synthesize(one_mesh(20, 20), t, {"crank": turn, "output": -turn}, even, seed, machine_seed)
        return np.log(np.abs(np.fft.rfft(sound)[600:14_000]).reshape(-1, 200).mean(1))  # 300 Hz to 7 kHz

    first = tone(1, 7)
    assert np.corrcoef(first, tone(2, 7))[0, 1] > 0.98
    assert np.corrcoef(first, tone(1, 8))[0, 1] < 0.95


def test_the_sound_is_told_which_machine_it_is(monkeypatch, tmp_path):
    asked = []
    monkeypatch.setattr(stages, "synthesize", lambda m, t, angles, rec, seed, machine_seed=None: asked.append((seed, machine_seed)) or np.zeros(96_000, np.float32))
    for seed, machine in ((1, 7), (2, 7), (3, None)):
        clips.make_clip(one_mesh(20, 30), tmp_path / f"{seed}", Shot(seconds=0.3), seed=seed, machine_seed=machine)
    assert asked == [(2, 7), (3, 7), (4, 3)]  # truth.json lists seed 3 as the machine, so filming it again must match


def test_the_truth_lists_only_what_the_sound_really_had():
    run = simulate(one_mesh(20, 30), Shot(seconds=0.3), 1)
    _, used = clips._record(run, 0.3, Recording(suppression_db=12, gain_db=6), 1)
    assert (used.suppression_db, used.gain_db) == (0, 0)  # the simple sound does neither


def test_the_simple_generator_lists_only_what_its_sound_really_had(tmp_path):
    from innards.simple.generate import make_clip

    make_clip(one_mesh(20, 30), tmp_path, Shot(seconds=0.3), recording=Recording(suppression_db=12, gain_db=6, delay_s=0.1))
    used = json.loads((tmp_path / "truth.json").read_text())["recording"]
    assert (used["suppression_db"], used["gain_db"], used["delay_s"]) == (0, 0, 0)


@pytest.mark.parametrize("machine", [None, 7, 3])
def test_no_two_things_in_a_clip_share_their_random_numbers(tmp_path, monkeypatch, machine):
    """The hand's wobble once came from the same draws as the strength of the teeth."""
    seeds, real = [], np.random.default_rng

    def noted(seed=None):
        seeds.append((seed.entropy, seed.spawn_key) if isinstance(seed, np.random.SeedSequence) else str(seed))
        return real(seed)

    monkeypatch.setattr(np.random, "default_rng", noted)
    clips.make_clip(one_mesh(20, 30), tmp_path, Shot(seconds=0.3), seed=3, machine_seed=machine)
    assert len(seeds) > 5 and len(set(seeds)) == len(seeds), sorted(map(str, seeds))
