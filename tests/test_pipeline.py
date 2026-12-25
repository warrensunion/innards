"""The whole thing, from an encoded clip with sound to a twin that turns. Slow: it renders video."""

import json

import av
import cv2
import mujoco
import numpy as np
import pytest

from innards import pipeline
from innards.cli import main
from innards.clip import Clip
from innards.evidence import AngleTrack, Evidence
from innards.media import ClipError
from innards.pipeline import run
from innards.posterior import Posterior
from innards.shot import Shot
from innards.simple.generate import make_clip, one_mesh
from innards.simple.dynamics import measure_dynamics
from innards.simple.search import candidates, combined_ratio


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
    monkeypatch.setattr(pipeline, "observe", lambda clip: Evidence(clip.folder.name, clip.info.action))
    monkeypatch.setattr(pipeline.stages, "candidates", lambda evidence: [])
    monkeypatch.setattr(pipeline.stages, "weigh", lambda candidates, evidence: Posterior((), none_of_these=1.0))
    return tmp_path


def test_no_answer_is_said_plainly(nothing_fits):
    out = nothing_fits / "run"
    out.mkdir()
    (out / "twin.xml").write_text("left by an earlier run")
    with pytest.raises(ClipError, match="None of the gear trains .* fits"):
        run([Clip.open(nothing_fits / "clip")], out)
    assert Posterior.load(out / "posterior.json").none_of_these == 1.0
    assert not (out / "twin.xml").exists()  # or the viewer would show the last machine as if it were this one


def test_no_answer_reaches_the_command_line_without_a_traceback(nothing_fits, monkeypatch):
    monkeypatch.setattr("sys.argv", ["innards", "run", str(nothing_fits / "clip"), "--out", str(nothing_fits / "run")])
    with pytest.raises(SystemExit, match="None of the gear trains"):
        main()


def test_a_clip_with_no_steady_turning_says_what_to_film():
    with pytest.raises(ClipError, match="turning one way"):
        combined_ratio([Evidence("clip", "coast")])


def picture_of(angles, size=(160, 240)):
    """Two wheels with a coloured patch each, at the angles given for the crank and the output."""
    image = np.full((*size, 3), 200, np.uint8)
    for (x, y), angle in zip(((60, 80), (180, 80)), angles):
        cv2.circle(image, (x, y), 40, (150, 140, 120), -1)
        tip = (int(x + 25 * np.cos(angle)), int(y - 25 * np.sin(angle)))
        cv2.circle(image, tip, 10, (220, 30, 30), -1)
    return image


def film(folder, action, crank, output):
    """A small clip of two wheels, from an angle for every frame. No sound: nothing here should get that far."""
    rng = np.random.default_rng(0)
    folder.mkdir()
    with av.open(str(folder / "clip.mp4"), "w") as f:
        stream = f.add_stream("h264", rate=30)
        stream.codec_context.width, stream.codec_context.height, stream.codec_context.pix_fmt = 240, 160, "yuv420p"
        for angles in zip(crank, output):
            noisy = np.clip(picture_of(angles) + rng.normal(0, 3, (160, 240, 3)), 0, 255).astype(np.uint8)
            f.mux(stream.encode(av.VideoFrame.from_ndarray(noisy, format="rgb24")))
        f.mux(stream.encode())
    parts = [{"name": n, "centre": [x, 80], "radius": 40} for n, x in (("crank", 60), ("output", 180))]
    (folder / "clip.json").write_text(json.dumps({"object": "box", "action": action, "parts": parts}))
    return Clip.open(folder)


STILL = np.zeros(60)
TURNING = np.linspace(0, 6 * np.pi, 60)


@pytest.mark.parametrize("action", ["crank_steady", "crank_slow", "reverse", "coast"])
def test_a_clip_where_nothing_moves_is_refused(tmp_path, action):
    with pytest.raises(ClipError, match="crank doesn't turn"):
        run([film(tmp_path / "clip", action, STILL, STILL)], tmp_path / "run")


def test_an_output_that_stands_still_is_refused_when_the_ratio_comes_from_it(tmp_path):
    with pytest.raises(ClipError, match="output doesn't turn"):
        run([film(tmp_path / "clip", "crank_steady", TURNING, STILL)], tmp_path / "run")


def test_a_held_output_is_seen_standing_still(tmp_path):
    seen = pipeline.stages.track(film(tmp_path / "clip", "hold_output", TURNING, STILL))
    assert seen.track("crank").turns == pytest.approx(3, abs=0.02)
    assert seen.track("output").turns == 0


def test_a_clip_that_only_speeds_up_has_no_coast_to_measure():
    t = np.linspace(0, 4, 240)
    crank = AngleTrack("crank", t, t**2, np.full(240, 1e-3))
    with pytest.raises(ClipError, match="let go"):
        measure_dynamics(Evidence("clip", "coast", (crank,)))


def test_too_few_turns_to_narrow_the_gears_down_says_to_film_more():
    t = np.linspace(0, 4, 240)
    tracks = [AngleTrack(n, t, 0.1 * r * t, np.full(240, 1e-3), drift=0.01) for n, r in (("crank", 1), ("output", 1.5))]
    with pytest.raises(ClipError, match="more turns"):
        candidates([Evidence("clip", "crank_steady", tuple(tracks))])


def test_results_cannot_go_in_the_clips_own_folder(tmp_path):
    clip = film(tmp_path / "clip", "crank_steady", STILL, STILL)
    before = {p.name: p.read_bytes() for p in clip.folder.iterdir()}
    with pytest.raises(ClipError, match="folder of their own"):
        run([clip], tmp_path / "other" / ".." / "clip")
    assert {p.name: p.read_bytes() for p in clip.folder.iterdir()} == before


def test_results_cannot_go_where_a_file_is(tmp_path):
    clip = film(tmp_path / "clip", "crank_steady", STILL, STILL)
    (tmp_path / "run").write_text("notes")
    with pytest.raises(ClipError, match="is a file"):
        run([clip], tmp_path / "run")


@pytest.mark.parametrize("teeth", ["0,15", "a,b", "-20,15", "45", "45,15,20", "45,,15", "7,15", "45,81", "4.5,15"])
def test_a_demo_with_impossible_teeth_says_what_works(teeth, capsys, monkeypatch):
    monkeypatch.setattr(pipeline.stages, "make_clip", lambda *_, **__: pytest.fail("it went ahead and filmed"))
    with pytest.raises(SystemExit):
        main(["demo", f"--teeth={teeth}"])
    said = capsys.readouterr().err
    assert "two or four whole numbers from 8 to 80" in said and "Traceback" not in said
