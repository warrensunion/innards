"""Make a synthetic clip: simulate a mechanism, film it, record it, and save the true answer beside it.

Only steady cranking, filmed straight on from a tripod. Recording settings apply, apart from delay and suppression.
"""

from __future__ import annotations

import json
from dataclasses import asdict, replace
from fractions import Fraction
from pathlib import Path

import av
import mujoco
import numpy as np

from ..clip import Clip, ClipInfo, VisiblePart
from ..mechanism import Mechanism, Mesh, Shaft
from ..shot import Camera, Recording, Shot
from .mjcf import outside, place, to_mjcf
from .sound import RATE, synthesize

WIDTH, HEIGHT = 640, 400


def one_mesh(teeth_a: int, teeth_b: int) -> Mechanism:
    shafts = (Shaft("crank", True), Shaft("output", True))
    return Mechanism(shafts, (Mesh("crank", "output", teeth_a, teeth_b),))


def two_mesh(a: int, b: int, c: int, d: int) -> Mechanism:
    shafts = (Shaft("crank", True), Shaft("output", True), Shaft("s1", False))
    return Mechanism(shafts, (Mesh("crank", "s1", a, b), Mesh("s1", "output", c, d)))


def simulate(m: Mechanism, seconds: float, crank_hz: float, seed: int) -> tuple[np.ndarray, dict[str, np.ndarray]]:
    """Turn the crank like a hand does: speed drifts, and rises and falls once per turn."""
    rng = np.random.default_rng(seed)
    model = mujoco.MjModel.from_xml_string(to_mjcf(m))
    data = mujoco.MjData(model)
    steps = int(seconds / model.opt.timestep) + 1
    t = np.arange(steps) * model.opt.timestep
    knots = np.linspace(0, seconds, max(3, int(seconds)))
    drift = np.interp(t, knots, rng.normal(0, 0.05, len(knots)))
    wobble, base = rng.uniform(0, 2 * np.pi), 2 * np.pi * crank_hz
    address = {s.name: model.joint(s.name).qposadr[0] for s in m.shafts}
    log = {name: np.empty(steps) for name in address}
    data.qvel[:] = [base * m.speeds()[model.joint(j).name] for j in range(model.njnt)]
    for i in range(steps):
        for name, a in address.items():
            log[name][i] = data.qpos[a]
        data.ctrl[0] = base * (1 + drift[i] + 0.08 * np.sin(data.qpos[address[m.input]] + wobble))
        mujoco.mj_step(model, data)
    return t, log


def make_clip(
    m: Mechanism,
    folder: Path,
    shot: Shot = Shot(),
    camera: Camera = Camera(),
    recording: Recording = Recording(),
    seed: int = 0,
    name: str | None = None,
) -> Clip:
    if shot.action not in ("crank_steady", "crank_slow") or camera != Camera():
        raise NotImplementedError(f"the simple generator can't film {shot} with {camera}")
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    m = place(m)
    t, angles = simulate(m, shot.seconds, shot.crank_hz, seed)
    sound = synthesize(m, t, angles, recording, seed + 1)
    times = np.arange(int(shot.seconds * shot.fps)) / shot.fps
    _write_media(folder / "clip.mp4", m, times, {k: np.interp(times, t, v) for k, v in angles.items()}, sound, shot.fps, recording.bitrate)
    clip = Clip(folder, ClipInfo(object=name or folder.name, action=shot.action, parts=visible_parts(m), synthetic=True))
    clip.save_info()
    truth = {
        "mechanism": m.to_json(),
        "t": times.tolist(),
        "angles": {k: np.interp(times, t, v).tolist() for k, v in angles.items()},
        "shot": asdict(shot),
        "camera": asdict(camera),
        "recording": asdict(replace(recording, suppression_db=0.0, gain_db=0.0, delay_s=0.0)),  # its sound has none
        "seed": seed,
    }
    (folder / "truth.json").write_text(json.dumps(truth), encoding="utf-8")
    return clip


def visible_parts(m: Mechanism) -> tuple[VisiblePart, ...]:
    """Where each outside part appears in the picture."""
    model = mujoco.MjModel.from_xml_string(to_mjcf(m))
    camera = model.camera("front")
    height = {m.input: 0.012, **{s.name: 0.006 for s in m.shafts if s.name != m.input}}
    parts = []
    for name, r in outside(m).items():
        x, y = np.array(m.shaft(name).position) - camera.pos[:2]
        scale = HEIGHT / 2 / np.tan(np.radians(camera.fovy[0]) / 2) / (camera.pos[2] - height[name])
        centre = (WIDTH / 2 - 0.5 + float(x * scale), HEIGHT / 2 - 0.5 - float(y * scale))
        parts.append(VisiblePart(name, centre, float(r * scale)))
    return tuple(parts)


def _write_media(path: Path, m: Mechanism, times, angles, sound: np.ndarray, fps: int, bitrate: int) -> None:
    model = mujoco.MjModel.from_xml_string(to_mjcf(m))
    data = mujoco.MjData(model)
    address = {name: model.joint(name).qposadr[0] for name in angles}
    with av.open(str(path), "w") as f, mujoco.Renderer(model, HEIGHT, WIDTH) as renderer:
        video = f.add_stream("libx264", rate=fps, options={"crf": "23", "preset": "veryfast"})
        video.cctx.width, video.cctx.height, video.cctx.pix_fmt = WIDTH, HEIGHT, "yuv420p"
        audio = f.add_stream("aac", rate=RATE, layout="mono", bit_rate=bitrate)
        for i in range(len(times)):
            for name, a in address.items():
                data.qpos[a] = angles[name][i]
            mujoco.mj_kinematics(model, data)
            mujoco.mj_camlight(model, data)
            renderer.update_scene(data, camera="front")
            frame = av.VideoFrame.from_ndarray(renderer.render(), format="rgb24")
            frame.pts, frame.time_base = i, Fraction(1, fps)
            f.mux(video.encode(frame))
        f.mux(video.encode(None))
        for start in range(0, len(sound), 1024):
            block = av.AudioFrame.from_ndarray(sound[None, start : start + 1024], format="fltp", layout="mono")
            block.sample_rate, block.pts, block.time_base = RATE, start, Fraction(1, RATE)
            f.mux(audio.encode(block))
        f.mux(audio.encode(None))
