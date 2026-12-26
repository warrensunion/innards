"""The whole thing, from an encoded clip with sound to a twin that turns. Slow: it renders video."""

import ctypes
import json
import os
import shutil
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import av
import cv2
import mujoco
import numpy as np
import pytest

from replicore import pipeline
from replicore.cli import main
from replicore.clip import Clip, Sound
from replicore.evidence import AngleTrack, Evidence, Measured
from replicore.media import ClipError, open_media, turned, upright, video_frames
from replicore.pipeline import run
from replicore.posterior import Hypothesis, Posterior
from replicore.shot import Shot
from replicore.simple.generate import make_clip, one_mesh
from replicore.simple.dynamics import measure_dynamics
from replicore.simple.search import candidates, combined_ratio


@pytest.mark.slow
def test_a_clip_becomes_a_working_twin(tmp_path):
    make_clip(one_mesh(45, 15), tmp_path / "clip", Shot(seconds=6), seed=11)
    (tmp_path / "clip" / "truth.json").rename(tmp_path / "truth.json")  # so nothing can peek at the answer

    clip = Clip.open(tmp_path / "clip")
    posterior = run([clip], tmp_path / "run")

    mesh = posterior.best.mechanism.couplings[0]
    assert (mesh.teeth_a, mesh.teeth_b) == (45, 15)
    truth = json.loads((tmp_path / "truth.json").read_text())
    evidence = json.loads((tmp_path / "run" / "evidence-clip.json").read_text())
    for t in evidence["tracks"]:
        assert np.std(np.array(t["angle"]) - truth["angles"][t["part"]]) < np.radians(1)

    model = mujoco.MjModel.from_xml_path(str(tmp_path / "run" / "twin.xml"))
    data = mujoco.MjData(model)
    data.ctrl[0] = 2 * np.pi
    mujoco.mj_step(model, data, nstep=int(2 / model.opt.timestep))
    assert data.joint("output").qpos[0] / data.joint("crank").qpos[0] == pytest.approx(-3, rel=1e-3)


def test_scoring_clips_are_refused(tmp_path):
    (tmp_path / "clip.json").write_text(json.dumps({"object": "box", "use": "score"}))
    with pytest.raises(ClipError, match="kept for scoring"):
        run([Clip.open(tmp_path)], tmp_path / "out")


@pytest.fixture
def nothing_fits(tmp_path, monkeypatch):
    """A clip whose crank and output are tracked, and a search that finds no gear train for them."""
    turning = {"name": "crank", "centre": [10, 10], "radius": 5}, {"name": "output", "centre": [30, 10], "radius": 5}
    (tmp_path / "clip").mkdir()
    (tmp_path / "clip" / "clip.json").write_text(json.dumps({"object": "box", "action": "crank_steady", "parts": turning}))
    (tmp_path / "clip" / "clip.mp4").write_bytes(b"video")
    monkeypatch.setattr(pipeline, "observe", lambda clip: Evidence(clip.folder.name, clip.info.action))
    monkeypatch.setattr(pipeline.stages, "candidates", lambda evidence: [])
    monkeypatch.setattr(pipeline.stages, "weigh", lambda candidates, evidence: Posterior((), none_of_these=1.0))
    return tmp_path


@pytest.fixture
def quick(tmp_path, monkeypatch):
    """Runs a clip whose answer is already known, so only what gets written is tested. Returns what the folder holds."""
    answers = {"drill": one_mesh(45, 15), "bike": one_mesh(20, 60)}
    monkeypatch.setattr(pipeline, "observe", lambda clip: Evidence(clip.folder.name, "crank_steady"))
    monkeypatch.setattr(pipeline.stages, "candidates", lambda evidence: [answers[evidence[0].clip]])
    monkeypatch.setattr(pipeline.stages, "weigh", lambda found, evidence: Posterior((Hypothesis(found[0], 1.0, 0),), 0.0))
    monkeypatch.setattr(pipeline.stages, "fit_dynamics", lambda posterior, evidence: posterior)
    clips = {name: folder_with(tmp_path / name, name.encode()) for name in answers}

    def go(*names, out="run"):
        run([clips[name] for name in names], tmp_path / out)
        return contents(tmp_path / out)

    return go


def contents(folder):
    return {f.name: f.read_bytes() for f in folder.iterdir()}


def test_a_second_run_leaves_nothing_of_the_first(quick):
    clean = quick("bike", out="clean")
    assert clean.keys() == {"evidence-bike.json", "posterior.json", "clip.mp4", "view.json", "twin.xml", "twin.json"}
    assert quick("drill") != clean
    assert quick("bike") == clean


def test_files_that_are_not_from_a_run_stay(quick, tmp_path):
    (tmp_path / "run").mkdir()
    (tmp_path / "run" / "evidence-photos.json").write_bytes(b'{"photos": 3}')
    for _ in range(2):  # the second time, the folder already holds a run
        assert quick("bike") == {**quick("bike", out="clean"), "evidence-photos.json": b'{"photos": 3}'}


def test_a_clip_that_arrives_while_the_others_are_measured_stays(quick, tmp_path, monkeypatch):
    def slowly(clip):
        (tmp_path / "run" / "clip.mp4").write_bytes(b"mine")
        return Evidence(clip.folder.name, "crank_steady")

    monkeypatch.setattr(pipeline, "observe", slowly)
    with pytest.raises(ClipError, match="folder of their own"):
        quick("bike")
    assert contents(tmp_path / "run") == {"clip.mp4": b"mine"}


def test_the_first_clip_is_the_one_the_viewer_plays(quick):
    assert quick("drill", "bike")["clip.mp4"] == b"drill"


def test_the_page_gets_what_was_seen_in_the_clip_it_plays(quick, tmp_path, monkeypatch):
    t = np.arange(4) / 30
    seen = {
        "drill": Evidence("drill", "crank_steady", (AngleTrack("crank", t, t * 6, t * 0 + 0.01),), warnings=("Dark.",)),
        "bike": Evidence("bike", "reverse", lost_motion=Measured(0.03, 0.004), warnings=("Shaky.",)),
    }
    monkeypatch.setattr(pipeline, "observe", lambda clip: seen[clip.folder.name])
    view = json.loads(quick("drill", "bike")["view.json"])
    assert view["schema"] == "replicore.view/1"
    assert view["clip"] == {"name": "drill", "action": "crank_steady", "synthetic": False, "slow_motion": 1.0}
    (crank,) = view["tracks"]
    assert crank["part"] == "crank" and crank["t"] == pytest.approx(t, abs=1e-6) and crank["angle"] == pytest.approx(t * 6, abs=1e-5)
    assert view["measured"] == [{"clip": "bike", "what": "lost_motion", "value": 0.03, "sigma": 0.004}]
    assert view["warnings"] == [{"clip": "drill", "text": "Dark."}, {"clip": "bike", "text": "Shaky."}]
    assert view["advice"]["why"].endswith(".") and view["advice"]["shot"]["seconds"] > 0


@pytest.mark.parametrize("tip, start", [((100, 80), 0), ((60, 40), 90), ((20, 80), 180), ((60, 120), -90), ((90, 50), 45), (None, None)])
def test_the_page_knows_which_way_the_crank_points(quick, tmp_path, monkeypatch, tip, start):
    """In a picture y points down, and angles go counterclockwise from the right."""
    monkeypatch.setattr(pipeline, "observe", lambda clip: Evidence("bike", "crank_steady", (AngleTrack("crank", np.arange(3.0), np.arange(3.0), np.ones(3)),)))
    clip = Clip.open(tmp_path / "bike")
    crank, output = clip.info.parts
    replace(clip, info=replace(clip.info, parts=(replace(crank, tip=tip), output))).save_info()
    monkeypatch.setattr(pipeline.stages, "candidates", lambda evidence: [one_mesh(20, 60)])
    run([Clip.open(clip.folder)], tmp_path / "run")
    (track,) = json.loads((tmp_path / "run" / "view.json").read_text())["tracks"]
    assert track["start"] == (None if start is None else pytest.approx(np.radians(start), abs=1e-5))


def test_a_page_that_cannot_be_made_leaves_the_last_run_whole(quick, tmp_path, monkeypatch):
    before = quick("drill")
    monkeypatch.setattr(pipeline.stages, "advise", lambda posterior, evidence: 1 / 0)
    with pytest.raises(ZeroDivisionError):
        quick("bike")
    assert contents(tmp_path / "run") == before


def test_numbers_that_are_not_numbers_stay_off_the_page(quick, monkeypatch):
    """A browser refuses a file with NaN in it, and would show nothing at all."""
    t, nan = np.arange(3.0), float("nan")
    seen = Evidence("bike", "coast", (AngleTrack("crank", t, np.array([0, nan, 2.0]), t),), lost_motion=Measured(0.1, nan), inertia=Measured(1.0, 0.1))
    monkeypatch.setattr(pipeline, "observe", lambda clip: seen)
    view = json.loads(quick("bike")["view.json"], parse_constant=lambda name: pytest.fail(name))
    assert view["tracks"] == [{"part": "crank", "t": [0, 2], "angle": [0, 2], "start": None}]
    assert [m["what"] for m in view["measured"]] == ["inertia"]


def test_a_run_that_fails_leaves_the_last_one_whole(quick, tmp_path, monkeypatch):
    before = quick("drill")

    def too_few_turns(evidence):
        raise ClipError("Film more turns.")

    monkeypatch.setattr(pipeline.stages, "candidates", too_few_turns)
    with pytest.raises(ClipError, match="more turns"):
        quick("bike")
    assert contents(tmp_path / "run") == before


@pytest.mark.parametrize("last", ["posterior.json", "evidence-bike.json", "clip.mp4", "view.json", "twin.xml", "twin.json.part"])
@pytest.mark.parametrize("written", [0, 0.5, 1])
@pytest.mark.parametrize("used_before", [True, False])
def test_a_run_stopped_while_writing_shows_no_twin_and_can_be_run_again(quick, tmp_path, monkeypatch, used_before, written, last):
    """Or the viewer would show the last machine's twin beside this one's clip, or a twin with its end missing."""
    if used_before:
        quick("drill")
    write_text, copyfile = Path.write_text, shutil.copyfile

    def write(path, text, **kwargs):
        if path.name != last:
            return write_text(path, text, **kwargs)
        write_text(path, text[: int(written * len(text))], **kwargs)
        raise KeyboardInterrupt

    def copy(source, path):
        if path.name != last:
            return copyfile(source, path)
        film = source.read_bytes()
        path.write_bytes(film[: int(written * len(film))])
        raise KeyboardInterrupt

    with monkeypatch.context() as m:
        m.setattr(Path, "write_text", write)
        m.setattr(shutil, "copyfile", copy)
        with pytest.raises(KeyboardInterrupt):
            quick("bike")
    assert not (tmp_path / "run" / "twin.json").exists()
    if last in ("posterior.json", "evidence-bike.json", "clip.mp4"):
        assert not (tmp_path / "run" / "view.json").exists()  # it would be the last machine's
    assert quick("drill") == quick("drill", out="clean")


def test_a_run_can_be_done_again_while_the_viewer_plays_its_clip(quick, tmp_path):
    quick("drill")
    with (tmp_path / "run" / "clip.mp4").open("rb"):
        assert quick("bike") == quick("bike", out="clean")


def test_a_read_only_copy_from_an_older_run_is_replaced(quick, tmp_path):
    quick("drill")
    (tmp_path / "run" / "clip.mp4").chmod(0o444)
    assert quick("bike") == quick("bike", out="clean")


def test_a_read_only_clip_can_be_run_twice(quick, tmp_path):
    (tmp_path / "bike" / "clip.mp4").chmod(0o444)
    assert quick("bike") == quick("bike")


def test_results_that_cannot_be_written_are_said_plainly(quick, monkeypatch):
    def full(source, path):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(shutil, "copyfile", full)
    with pytest.raises(ClipError, match="can't be written.*No space left"):
        quick("bike")


def test_no_answer_is_said_plainly(nothing_fits):
    out = nothing_fits / "run"
    out.mkdir()
    (out / "twin.xml").write_text("left by an earlier run")
    with pytest.raises(ClipError, match="None of the gear trains .* fits"):
        run([Clip.open(nothing_fits / "clip")], out)
    assert Posterior.load(out / "posterior.json").none_of_these == 1.0
    assert not (out / "twin.xml").exists()  # or the viewer would show the last machine as if it were this one


def test_no_answer_reaches_the_command_line_without_a_traceback(nothing_fits, monkeypatch):
    monkeypatch.setattr("sys.argv", ["replicore", "run", str(nothing_fits / "clip"), "--out", str(nothing_fits / "run")])
    with pytest.raises(SystemExit, match="None of the gear trains"):
        main()


def test_a_clip_with_no_steady_turning_says_what_to_film():
    with pytest.raises(ClipError, match="turning one way"):
        combined_ratio([Evidence("clip", "coast")])


def folder_with(folder, video: bytes):
    folder.mkdir(parents=True)
    (folder / "clip.mp4").write_bytes(video)
    (folder / "clip.json").write_text('{"object": "box", "parts": [{"name": "crank", "centre": [60, 80], "radius": 40}, {"name": "output", "centre": [180, 80], "radius": 40}]}')
    return Clip.open(folder)


def test_one_video_given_twice_is_refused(tmp_path):
    """It would count as twice the evidence. On one synthetic clip a second copy took the odds from 90% to 99%."""
    first, copy = folder_with(tmp_path / "steady", b"the same"), folder_with(tmp_path / "steady-again", b"the same")
    for clips in ([first, first], [first, copy]):
        with pytest.raises(ClipError, match="hold the same video"):
            run(clips, tmp_path / "run")
    assert not (tmp_path / "run").exists()


def test_two_clips_whose_results_would_share_a_name_are_refused(tmp_path):
    clips = [folder_with(tmp_path / "bike" / "Steady", b"one"), folder_with(tmp_path / "drill" / "steady", b"two")]
    with pytest.raises(ClipError, match="Rename one"):  # Windows sees no difference between the two names
        run(clips, tmp_path / "run")


@pytest.mark.skipif(os.name != "nt", reason="only Windows keeps others out of an open file")
@pytest.mark.parametrize("count", [1, 2])
def test_a_video_another_program_holds_gets_a_message(tmp_path, count):
    """Such as one that is still being copied from the phone."""
    clips = [folder_with(tmp_path / name, b"video") for name in ("a", "b")[:count]]
    kernel = ctypes.WinDLL("kernel32")
    kernel.CreateFileW.restype = ctypes.c_void_p
    kernel.CloseHandle.argtypes = [ctypes.c_void_p]
    held = kernel.CreateFileW(str(clips[0].media), 0x80000000, 0, None, 3, 0, None)  # for reading, sharing nothing
    try:
        with pytest.raises(ClipError, match="can't be read.*Another program"):
            run(clips, tmp_path / "run")
    finally:
        kernel.CloseHandle(held)


def test_different_clips_are_all_used(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "observe", lambda clip: Evidence(clip.folder.name, "crank_steady"))
    monkeypatch.setattr(pipeline.stages, "candidates", lambda evidence: [])
    monkeypatch.setattr(pipeline.stages, "weigh", lambda candidates, evidence: Posterior((), none_of_these=1.0))
    clips = [folder_with(tmp_path / name, video) for name, video in (("a", b"one"), ("b", b"two"), ("c", b"three"))]
    with pytest.raises(ClipError, match="None of the gear trains"):
        run(clips, tmp_path / "run")
    assert sorted(f.name for f in (tmp_path / "run").glob("evidence-*")) == ["evidence-a.json", "evidence-b.json", "evidence-c.json"]


def picture_of(crank, output, label=False, half=False, hand=None, nudge=0, light=1.0):
    """Two wheels with a blue patch each. A red label can sit still behind them, or a whole red half with the patch in
    pink, which is hard to tell from red. A hand can pass over them, and the light can fade."""
    image = np.full((160, 240, 3), 200, np.uint8)
    for x, angle in ((60, crank), (180, output)):
        cv2.circle(image, (x + nudge, 80), 40, (150, 140, 120), -1)
        if label:
            cv2.rectangle(image, (x - 30, 50), (x, 62), (230, 20, 20), -1)
        if half:
            cv2.ellipse(image, (x, 80), (40, 40), 0, 0, 180, (230, 20, 20), -1)
        tip = (int(x + nudge + 25 * np.cos(angle)), int(80 - 25 * np.sin(angle)))
        cv2.circle(image, tip, 10, (200, 60, 160) if half else (30, 60, 220), -1)
    if hand is not None:
        cv2.circle(image, (hand, 95), 30, (220, 170, 140), -1)
    return (image * light).astype(np.uint8)


def film(folder, action, crank, output, **others):
    """A small clip of the two wheels, from an angle for every frame. It has no sound."""
    rng = np.random.default_rng(0)
    folder.mkdir()
    with av.open(str(folder / "clip.mp4"), "w") as f:
        stream = f.add_stream("h264", rate=30)
        stream.codec_context.width, stream.codec_context.height, stream.codec_context.pix_fmt = 240, 160, "yuv420p"
        for i, angles in enumerate(zip(crank, output)):
            image = picture_of(*angles, **{name: values[i] for name, values in others.items()})
            noisy = np.clip(image + rng.normal(0, 3, image.shape), 0, 255).astype(np.uint8)
            f.mux(stream.encode(av.VideoFrame.from_ndarray(noisy, format="rgb24")))
        f.mux(stream.encode())
    parts = [{"name": n, "centre": [x, 80], "radius": 40} for n, x in (("crank", 60), ("output", 180))]
    (folder / "clip.json").write_text(json.dumps({"object": "box", "action": action, "parts": parts}))
    return Clip.open(folder)


FRAMES = 30
STILL = np.zeros(FRAMES)
TURNING = np.linspace(0, 6 * np.pi, FRAMES)
SLOWLY = np.linspace(0, 2 * np.pi / 3, FRAMES)
ROCKING = np.radians(45) * np.sin(np.linspace(0, 4 * np.pi, FRAMES))
LABEL = {"label": [True] * FRAMES}
HALF = {"half": [True] * FRAMES}
HAND = {"hand": [16 * (i - 7) if 7 < i < 18 else None for i in range(FRAMES)]}
NUDGE = {"nudge": [4 * (i > 12) for i in range(FRAMES)]}
FADE = {"light": 0.75 + 0.25 * np.cos(np.linspace(0, np.pi, FRAMES))}  # to half, and both parts seem to turn in step


@pytest.fixture(autouse=True)
def quick_centring(request, monkeypatch):
    """Finding a wheel's centre takes most of the time, and in these small clips clip.json already has it right."""
    if not request.node.get_closest_marker("slow"):
        monkeypatch.setattr("replicore.simple.track.SAMPLES", 10)


@pytest.mark.parametrize("others", [{}, LABEL, HAND], ids=["plain", "red label behind", "hand crosses"])
@pytest.mark.parametrize("output", [TURNING, SLOWLY], ids=["turning", "slowly"])
def test_parts_that_turn_are_followed(tmp_path, output, others):
    seen = pipeline.stages.track(film(tmp_path / "clip", "crank_steady", TURNING, output, **others))
    for name, true in (("crank", TURNING), ("output", output)):
        error = seen.track(name).angle - true
        assert np.median(np.abs(error - np.median(error))) < np.radians(5)  # made-up angles are further out than this


@pytest.mark.parametrize("output", [TURNING, SLOWLY], ids=["turning", "slowly"])
def test_a_sticker_that_blends_in_still_gives_the_ratio(tmp_path, output):
    """The angle wobbles by several degrees as pink crosses red, but the two parts plainly turn in step."""
    from replicore.simple.search import WIDTH, measure_ratio

    seen = pipeline.stages.track(film(tmp_path / "clip", "crank_steady", TURNING, output, **HALF))
    ratio, sigma = measure_ratio(seen.track("crank"), seen.track("output"))
    assert abs(ratio - output[-1] / TURNING[-1]) < WIDTH * sigma  # so the search still looks at the true gears


@pytest.mark.parametrize("action", ["hold_output", "crank_steady"])
@pytest.mark.parametrize(
    "others", [{}, LABEL, HALF, HAND, NUDGE, FADE], ids=["plain", "red label behind", "pink on red", "hand crosses", "nudged", "light fades"]
)
def test_parts_that_stand_still_get_no_made_up_angle(tmp_path, others, action):
    seen = pipeline.stages.track(film(tmp_path / "clip", action, STILL, STILL, **others))
    assert seen.tracks == ()
    assert "crank" in seen.warnings[0] and "output" in seen.warnings[1]


def followed(action, agreement, **angles):
    from replicore.simple.track import _followed

    t = np.arange(200) / 30
    return _followed(action, [AngleTrack(k, t, v, np.full(200, 0.01)) for k, v in angles.items()], agreement)


def test_an_angle_is_trusted_when_it_turns_in_step_with_another():
    crank = np.linspace(0, 60, 200) + 0.3 * np.sin(np.linspace(0, 60, 200))
    noise = np.cumsum(np.random.default_rng(0).normal(0, 0.5, 200))
    slipped = -2 * crank + 2 * np.pi * (np.arange(200) > 90)  # a turn went missing on the way, so the ratio is wrong
    for action in ("crank_steady", "crank_slow", "reverse"):
        assert followed(action, [0.3, 0.3], crank=crank, output=-2 * crank) == {"crank", "output"}  # however poor the picture
        assert followed(action, [0.3, 0.3], crank=crank, output=noise) == set()
        assert followed(action, [0.98, 0.3], crank=crank, output=noise) == {"crank"}
    for steady in ("crank_steady", "crank_slow"):  # gears keep the parts in step, so one of these is wrong
        assert followed(steady, [0.67, 0.99], crank=noise, output=crank) == {"output"}
        assert followed(steady, [0.84, 0.77], crank=crank, output=slipped) == {"crank"}
    # The others may differ for a reason: play, a clutch, or an output that is held.
    assert followed("reverse", [0.98, 0.7], crank=crank, output=noise) == {"crank", "output"}
    assert followed("crank_steady", [0.98], crank=crank) == {"crank"}


def test_how_far_off_step_is_too_far():
    crank = np.linspace(0, 60, 200)
    wobble = np.radians(58) * np.sqrt(2) * np.sin(3 * crank)  # an arm in the way did this much, and the ratio was right
    missed = 2 * np.pi * (np.arange(200) > 100)
    poor = [0.3, 0.3]
    assert followed("crank_steady", poor, crank=crank, output=2 * crank + wobble) == {"crank", "output"}
    assert followed("crank_steady", poor, crank=crank, output=2 * crank + missed) == set()
    assert followed("crank_steady", poor, crank=crank + missed, output=crank / 12) == set()  # only 7 degrees of the output
    # Over a short clip that's few degrees whatever happens, so there it's the straight line that counts.
    short = np.linspace(0, 2.2 * np.pi, 200)
    assert followed("crank_steady", poor, crank=short, output=0.3 * short + 0.1 * np.sin(5 * short)) == set()
    assert followed("crank_steady", poor, crank=short, output=0.3 * short + 0.03 * np.sin(5 * short)) == {"crank", "output"}


def test_turning_in_step_counts_once_the_crank_has_gone_round():
    turn = np.linspace(0, 2 * np.pi, 200)
    for action in ("crank_steady", "reverse"):
        assert followed(action, [0.3, 0.3], crank=0.9 * turn, output=1.8 * turn) == set()  # a fading light can do this
        assert followed(action, [0.3, 0.3], crank=1.1 * turn, output=0.25 * turn) == {"crank", "output"}
    assert followed("crank_steady", [0.99, 0.9], crank=0.9 * turn, output=1.8 * turn) == {"output"}  # too short for a ratio
    assert followed("reverse", [0.98, 0.98], crank=0.9 * turn, output=1.8 * turn) == {"crank", "output"}


def test_an_angle_that_hardly_changes_is_not_trusted():
    turn = np.linspace(0, 2 * np.pi, 200)
    assert followed("reverse", [0.98, 0.98], crank=turn, output=0.15 * turn) == {"crank"}
    assert followed("coast", [0.98, 0.98], crank=0 * turn, output=0 * turn) == set()


@pytest.mark.parametrize("action, crank, output, lost", [("crank_steady", STILL, STILL, "crank and the output"), ("crank_slow", TURNING, STILL, "output")])
def test_a_clip_that_cannot_give_the_ratio_is_refused(tmp_path, action, crank, output, lost):
    with pytest.raises(ClipError, match=f"can't see the {lost} turn"):
        run([film(tmp_path / "clip", action, crank, output)], tmp_path / "run")


@pytest.mark.parametrize("action, crank", [("reverse", ROCKING), ("reverse", STILL), ("coast", STILL)])
def test_a_side_measurement_that_fails_is_skipped_with_a_warning(tmp_path, action, crank):
    seen = pipeline.observe(film(tmp_path / "clip", action, crank, crank / 12))  # so the other clips still get an answer
    assert seen.lost_motion is None and seen.coast_viscous is None
    assert any("output" in w for w in seen.warnings)


def test_a_crank_that_only_speeds_up_has_no_friction_to_measure():
    t = np.linspace(0, 4, 240)
    seen = measure_dynamics(Evidence("clip", "coast", (AngleTrack("crank", t, t**2, np.full(240, 1e-3)),)))
    assert seen.coast_viscous is None and "never slows down" in seen.warnings[0]


def test_warnings_are_shown(nothing_fits, monkeypatch, capsys):
    monkeypatch.setattr(pipeline, "observe", lambda clip: Evidence("clip", "crank_steady", warnings=("Too dark.",)))
    with pytest.raises(ClipError):
        run([Clip.open(nothing_fits / "clip")], nothing_fits / "run")
    assert capsys.readouterr().out == "Measuring clip, 1 of 1. This can take a few minutes.\nNote on clip: Too dark.\n"


def test_too_few_turns_to_narrow_the_gears_down_says_to_film_more():
    t = np.linspace(0, 4, 240)
    tracks = [AngleTrack(n, t, 0.1 * r * t, np.full(240, 1e-3), drift=0.01) for n, r in (("crank", 1), ("output", 1.5))]
    with pytest.raises(ClipError, match="more turns"):
        candidates([Evidence("clip", "crank_steady", tuple(tracks))])


@pytest.mark.parametrize("holds", [("clip.json", "clip.mov"), ("clip.mp4",), ("clip.json",)])
def test_results_never_go_where_a_clip_is(nothing_fits, holds):
    out = nothing_fits / "another"
    out.mkdir()
    for name in holds:
        (out / name).write_text("mine")
    with pytest.raises(ClipError, match="folder of their own"):
        run([Clip.open(nothing_fits / "clip")], nothing_fits / "clip" / ".." / "another")
    assert {p.name: p.read_text() for p in out.iterdir()} == dict.fromkeys(holds, "mine")


@pytest.mark.parametrize("out", ["notes.txt", "notes.txt/run", "what?"])
def test_a_folder_that_cannot_be_made_is_said_plainly(nothing_fits, out):
    (nothing_fits / "notes.txt").write_text("mine")
    with pytest.raises(ClipError, match="can't be made"):
        run([Clip.open(nothing_fits / "clip")], nothing_fits / out)


@pytest.mark.parametrize(
    "option", ["--teeth=" + t for t in ("0,15", "a,b", "-20,15", "45", "45,15,20", "45,,15", "7,15", "45,81", "4.5,15")]
    + ["--seed=-1", "--seed=1.5", "--seed=x"],
)
def test_an_impossible_demo_says_what_works(option, capsys, monkeypatch):
    monkeypatch.setattr(pipeline.stages, "make_clip", lambda *_, **__: pytest.fail("it went ahead and filmed"))
    with pytest.raises(SystemExit):
        main(["demo", "--no-view", option])
    assert ("numbers from 8 to 80" if "teeth" in option else "whole number from 0") in capsys.readouterr().err


def test_an_impossible_port_is_refused(tmp_path, capsys):
    with pytest.raises(SystemExit):
        main(["view", str(tmp_path), "--port", "99999"])
    assert "from 1 to 65535" in capsys.readouterr().err


def test_sound_recorded_coarsely_still_gives_the_tooth_count():
    t = np.arange(8 * 8000) / 8000  # 8 kHz, as some voice formats have it
    noise = np.random.default_rng(0).normal(0, 0.1, len(t))
    samples = noise * (1 + np.sin(2 * np.pi * 45 * 1.25 * t))
    turning = AngleTrack("crank", t[::100], 2 * np.pi * 1.25 * t[::100], np.full(len(t[::100]), 1e-3))
    clip = SimpleNamespace(sound=lambda: Sound(samples.astype(np.float32), 8000.0, 0.0))
    heard = pipeline.stages.listen(clip, Evidence("clip", "crank_steady", (turning,)))
    assert max(heard.spectra[0].peaks, key=lambda p: p.snr_db).order == pytest.approx(45, abs=0.1)


@pytest.mark.parametrize("mirrored", [False, True])
@pytest.mark.parametrize("turned", [0, 90, -90, 180])
def test_a_clip_is_read_the_way_up_it_was_filmed(tmp_path, turned, mirrored):
    """Phones store an upright film lying on its side, with a note that says how to turn it, and sometimes to mirror it."""
    picture = np.zeros((96, 160, 3), np.uint8)
    picture[8:40, 8:56] = 220, 40, 40  # one corner red, so every way of turning it looks different
    picture[60:90, 100:150] = 40, 60, 220
    with av.open(str(tmp_path / "clip.mp4"), "w") as f:
        video = f.add_stream("libx264", rate=30, width=160, height=96, pix_fmt="yuv420p", options={"crf": "12"})
        video.set_display_rotation(turned, hflip=mirrored)
        for _ in range(3):
            f.mux(video.encode(av.VideoFrame.from_ndarray(picture, format="rgb24")))
        f.mux(video.encode(None))
    (tmp_path / "clip.json").write_text('{"object": "box"}')
    shown = np.rot90(picture, turned // 90)  # counterclockwise
    shown = shown[:, ::-1].copy() if mirrored else shown.copy()
    for gray in (False, True):
        read = [image for _, image in Clip.open(tmp_path).frames(gray)]
        expected = cv2.cvtColor(shown, cv2.COLOR_RGB2GRAY) if gray else shown
        assert len(read) == 3 and read[0].shape == expected.shape
        assert np.abs(read[0].astype(int) - expected).mean() < 4
        cv2.circle(read[0], (20, 20), 5, 0)  # it refuses a picture that was only turned on paper


@pytest.mark.parametrize("mirrored", [False, True])
@pytest.mark.parametrize("degrees", [0, 90, -90, 180])
def test_turned_says_which_way_the_shutter_ran(tmp_path, degrees, mirrored):
    stored = np.repeat(np.linspace(20, 235, 96).astype(np.uint8)[:, None], 160, 1)  # brighter in rows read later
    with av.open(str(tmp_path / "clip.mp4"), "w") as f:
        video = f.add_stream("libx264", rate=30, width=160, height=96, pix_fmt="yuv420p", options={"crf": "12"})
        video.set_display_rotation(degrees, hflip=mirrored)
        f.mux(video.encode(av.VideoFrame.from_ndarray(stored, format="gray").reformat(format="yuv420p")))
        f.mux(video.encode(None))
    with open_media(tmp_path / "clip.mp4") as f:
        frame = next(video_frames(f))
    shown = upright(frame, "gray", turned(frame)).astype(float)
    by_column, right_to_left, bottom_to_top = turned(frame)
    later = np.diff(shown.mean(0) if by_column else shown.mean(1)).mean()
    assert abs(later) > 1
    assert (later < 0) == (right_to_left if by_column else bottom_to_top)


def test_every_frame_is_turned_like_the_first(tmp_path):
    """The note can also sit inside the pictures, and then only some of them carry it."""
    from av.bitstream import BitStreamFilterContext

    with av.open(str(tmp_path / "plain.mp4"), "w") as f:
        video = f.add_stream("libx264", rate=30, width=160, height=96, pix_fmt="yuv420p")
        for _ in range(5):
            f.mux(video.encode(av.VideoFrame.from_ndarray(np.zeros((96, 160, 3), np.uint8), format="rgb24")))
        f.mux(video.encode(None))
    with av.open(str(tmp_path / "plain.mp4")) as plain, av.open(str(tmp_path / "clip.mp4"), "w") as f:
        video = f.add_stream_from_template(plain.streams.video[0])
        add_note = BitStreamFilterContext("h264_metadata=display_orientation=insert:rotate=90", plain.streams.video[0], video)
        for packet in plain.demux(video=0):
            for noted in add_note.filter(packet if packet.size else None):
                noted.stream = video
                f.mux(noted)
    (tmp_path / "clip.json").write_text('{"object": "box"}')
    assert [image.shape for _, image in Clip.open(tmp_path).frames(gray=True)] == [(160, 96)] * 5


def test_a_clip_without_a_crank_and_an_output_is_not_measured(tmp_path):
    """The benchmark measures clips without a whole run, and has to refuse what a run refuses."""
    clip = folder_with(tmp_path / "half", b"video")
    info = json.loads((clip.folder / "clip.json").read_text())
    (clip.folder / "clip.json").write_text(json.dumps({**info, "parts": info["parts"][:1]}))
    with pytest.raises(ClipError, match="where the crank and the output are. Missing: output"):
        pipeline.observe(Clip.open(clip.folder))


def test_every_clip_json_is_checked_before_the_first_clip_is_measured(tmp_path, monkeypatch):
    whole, half = folder_with(tmp_path / "whole", b"one"), folder_with(tmp_path / "half", b"two")
    half = replace(half, info=replace(half.info, parts=half.info.parts[1:]))
    monkeypatch.setattr(pipeline, "observe", lambda clip: pytest.fail("that takes minutes"))
    with pytest.raises(ClipError, match="Missing: crank"):
        run([whole, half], tmp_path / "run")


def test_the_weight_somebody_hung_on_it_reaches_the_evidence(tmp_path, monkeypatch):
    clip = folder_with(tmp_path / "hung", b"video")
    info = json.loads((clip.folder / "clip.json").read_text())
    (clip.folder / "clip.json").write_text(json.dumps({**info, "action": "hang_weight", "weight_kg": 0.2, "weight_radius_m": 0.02}))
    monkeypatch.setattr(pipeline.stages, "track", lambda clip: Evidence(clip.folder.name, clip.info.action))
    monkeypatch.setattr(pipeline.stages, "listen", lambda clip, seen: seen)
    monkeypatch.setattr(pipeline.stages, "measure_dynamics", lambda seen: seen)
    assert pipeline.observe(Clip.open(clip.folder)).weight == (0.2, 0.02)
