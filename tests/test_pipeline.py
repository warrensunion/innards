"""The whole thing, from an encoded clip with sound to a twin that turns. Slow: it renders video."""

import json

import mujoco
import numpy as np
import pytest

from innards.clip import Clip
from innards.pipeline import run
from innards.shot import Shot
from innards.simple.generate import make_clip, one_mesh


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
