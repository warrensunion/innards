"""The whole thing, from an encoded clip with sound to a twin that turns. Slow: it renders video."""

import json

import mujoco
import numpy as np
import pytest

from innards import pipeline
from innards.cli import main
from innards.clip import Clip
from innards.evidence import Evidence
from innards.media import ClipError
from innards.pipeline import run
from innards.posterior import Posterior
from innards.shot import Shot
from innards.simple.generate import make_clip, one_mesh
from innards.simple.search import combined_ratio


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
    with pytest.raises(ValueError, match="kept for scoring"):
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
