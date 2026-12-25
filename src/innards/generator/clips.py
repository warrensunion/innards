"""Turn a mechanism and a shot into a clip folder, with the true answer beside it."""

from __future__ import annotations

import json
from dataclasses import asdict, replace
from fractions import Fraction
from pathlib import Path

import av
import numpy as np

from ..clip import Clip, ClipInfo, VisiblePart
from ..mechanism import Linkage, Mechanism
from ..shot import Camera, Recording, Shot
from . import look as looks
from .film import FOCAL, HEIGHT, WIDTH, Drum, Flat, Path as Way, Scene, Shake, View, shoot
from .layout import Layout, arrange
from .look import Look
from .simulate import STEP, Run, simulate

RATE = 48_000
CLICK = 0.1  # a person's click is off by up to this much of the radius


def make_clip(
    m: Mechanism,
    folder: Path,
    shot: Shot = Shot(),
    camera: Camera = Camera(),
    recording: Recording = Recording(),
    seed: int = 0,
    name: str | None = None,
    look: Look | None = None,
) -> Clip:
    """Film one clip. The same seed gives the same clip. `look` overrides how the machine is dressed."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    streams = [np.random.default_rng(s) for s in np.random.SeedSequence(seed).spawn(4)]
    layout = arrange(m, streams[0])
    run = simulate(layout.mechanism, shot, seed)
    look = look or Look.random(streams[1], camera)
    stage = Stage(layout, run, look, camera, streams[2])
    shake = Shake.of(camera, shot.seconds, streams[3])
    times = np.arange(int(round(shot.seconds * shot.fps))) / shot.fps
    sound, recording = _record(run, shot.seconds, recording, seed)
    _write(folder / "clip.mp4", shoot(stage.scene, stage.view, camera, shake, times, seed), shot.fps, camera.crf, sound, recording.bitrate)
    parts = stage.parts(shake)
    kg, radius = run.weight or (None, None)
    info = ClipInfo(
        object=name or folder.name, action=shot.action, parts=tuple(_clicked(p, streams[2]) for p in parts), synthetic=True,
        readout_s=camera.readout_s, weight_kg=kg, weight_radius_m=radius,
    )
    clip = Clip(folder, info)
    clip.save_info()
    truth = {
        "mechanism": run.mechanism.to_json(),
        "t": times.tolist(),
        "angles": {k: np.interp(times, run.t, v).tolist() for k, v in run.angles.items()},
        "shot": asdict(shot),
        "camera": asdict(camera),
        "recording": asdict(recording),
        "seed": seed,
        "shafts": {k: {"inertia": run.inertia[k], "viscous": run.viscous[k], "coulomb": run.coulomb[k]} for k in run.angles},
        "play": run.play,
        "released": run.released,
        "landed": run.landed,
        "parts": [asdict(p) for p in parts],
        "look": asdict(look),
        "view": {"position": stage.view.position.tolist(), "axes": stage.view.axes.tolist(), "focal_px": FOCAL},
        "shake": shake.at(times).tolist(),
    }
    (folder / "truth.json").write_text(json.dumps(truth), encoding="utf-8")
    return clip


class Stage:
    """The machine as layers for the camera, and the camera in front of it."""

    def __init__(self, layout: Layout, run: Run, look: Look, camera: Camera, rng: np.random.Generator):
        self.layout, self.run, self.look = layout, run, look
        m = layout.mechanism
        self.size = max(layout.outside.values())
        self.heights = {k: (0.16 if k == m.input else 0.05) * self.size + 0.004 for k in layout.outside}
        self.view = self._aim(np.radians(camera.tilt_deg), rng)
        distance = float(np.linalg.norm(self.view.position - [*layout.case_centre, 0]))
        self.fine = distance / FOCAL * 0.8  # metres per texel, a little finer than a pixel
        x, y = np.meshgrid(np.linspace(-1, 1, WIDTH), np.linspace(-0.625, 0.625, HEIGHT))
        light = 1 + 0.12 * (x * np.cos(look.lamp) - y * np.sin(look.lamp)) - 0.13 * (x * x + y * y)
        self.scene = Scene(self._still(distance, rng), self._moving(rng), light)

    def _corners(self) -> np.ndarray:
        """Points that have to be in the picture."""
        lay = self.layout
        ring = np.linspace(0, 2 * np.pi, 16, endpoint=False)
        points = [np.append(lay.case_centre + lay.case_half * [i, j], 0) for i in (-1, 1) for j in (-1, 1)] if not lay.round else []
        points += [np.array([*(lay.case_centre + lay.case_half * [np.cos(a), np.sin(a)]), 0]) for a in ring] if lay.round else []
        for name, r in lay.outside.items():
            at = np.array(lay.mechanism.shaft(name).position)
            points += [np.array([*(at + 1.05 * r * np.array([np.cos(a), np.sin(a)])), self.heights[name]]) for a in ring]
        return np.array(points)

    def _aim(self, tilt: float, rng) -> View:
        """Stand where the whole machine fits, about as well centred as a person would."""
        towards, fill = rng.uniform(0, 2 * np.pi), rng.uniform(0.84, 0.95)
        points, target, distance = self._corners(), np.array([*self.layout.case_centre, 0.0]), 1.0
        for _ in range(12):
            view = View.at(target, distance, tilt, towards)
            seen = view.project(points)
            lo, hi = seen.min(axis=0), seen.max(axis=0)
            off = (lo + hi) / 2 - [(WIDTH - 1) / 2, (HEIGHT - 1) / 2]
            target = target + (view.axes[:, 0] * off[0] - view.axes[:, 1] * off[1]) * distance / FOCAL
            distance *= float(max((hi - lo) / [WIDTH, HEIGHT])) / fill
        return view

    def _still(self, distance: float, rng) -> list:
        lay, still = self.layout, Way(1.0, *np.zeros((3, 2)))
        centre = Way(1.0, *(np.full(2, v) for v in lay.case_centre), np.zeros(2))
        ground = looks.table(self.look.table, 1024, rng)
        box = looks.case(self.look, lay.case_half, lay.round, self.fine, rng)
        layers = [Flat(ground, 5 * distance / 1024, centre, -lay.depth)]
        fall = np.array([np.cos(self.look.lamp), np.sin(self.look.lamp)]) * self.look.lamp_height * lay.depth
        dark = looks.shadow(box, self.fine, 0.2 * lay.depth + self.fine, 0.5)
        layers.append(Flat(dark, self.fine, Way(1.0, centre.x - fall[0], centre.y - fall[1], still.angle), -lay.depth))
        wall = looks.side(box)
        layers += [Flat(wall, self.fine, centre, z) for z in np.linspace(-lay.depth, 0, 11)[:-1]]
        layers.append(Flat(box, self.fine, centre, 0.0))
        return layers

    def _way(self, name: str) -> Way:
        a, (x, y) = self.run.angles[name], self.layout.mechanism.shaft(name).position
        return Way(STEP, np.full(len(a), x), np.full(len(a), y), a)

    def _moving(self, rng) -> list:
        lay, look, m = self.layout, self.look, self.layout.mechanism
        shadows, layers = [], []
        for name in sorted(lay.outside, key=lambda n: self.heights[n]):
            r, z, way = lay.outside[name], self.heights[name], self._way(name)
            face = looks.crank(look, r, self.fine, rng) if name == m.input else looks.wheel(look, r, self.fine, rng)
            shadows.append(self._shadow(face, way, z))
            layers.append(Flat(looks.side(face), self.fine, way, z - 0.04 * self.size))
            layers.append(Flat(face, self.fine, way, z))
            whole = look.crank == "wheel" if name == m.input else look.output != "spokes"
            if look.sheen > 0.03 and whole:
                unturned = Way(STEP, way.x, way.y, np.zeros(len(way.x)))
                layers.append(Flat(looks.sheen(r, self.fine, look.sheen, look.lamp), self.fine, unturned, z, soft=True))
            if name == m.input:
                layers += self._knob(way, r, z, rng)
        return shadows + layers

    def _knob(self, way: Way, r: float, z: float, rng) -> list:
        size, reach = 0.16 * r, 0.84 * r
        top, colour = z + 0.3 * r, looks.PLASTIC[self.look.knob_colour]
        stem = looks.disc(size, self.fine, looks.tint(colour, -0.35))
        layers = [Flat(stem, self.fine, way, h, reach) for h in np.linspace(z, top, 5)[1:-1]]
        return [*layers, Flat(looks.disc(size, self.fine, colour), self.fine, way, top, reach)]

    def _shadow(self, face: np.ndarray, way: Way, height: float) -> Flat:
        shift = height * self.look.lamp_height
        x, y = way.x - shift * np.cos(self.look.lamp), way.y - shift * np.sin(self.look.lamp)
        return Flat(looks.shadow(face, self.fine, 0.25 * height + self.fine, 0.4), self.fine, Way(STEP, x, y, way.angle), 0.0, soft=True)

    def parts(self, shake: Shake) -> list[VisiblePart]:
        """Where each part really is in the first frame."""
        m, first = self.layout.mechanism, View(self.view.position, self.view.axes @ shake.rotations(np.zeros(1))[0])
        out = []
        for name, r in self.layout.outside.items():
            point = np.array([*m.shaft(name).position, self.heights[name]])
            depth = -(point - first.position) @ first.axes[:, 2]
            out.append(VisiblePart(name, tuple(float(v) for v in first.project(point)), float(r * FOCAL / depth)))
        return out


def _clicked(p: VisiblePart, rng: np.random.Generator) -> VisiblePart:
    """The same part, as roughly as a person would point at it."""
    angle, off = rng.uniform(0, 2 * np.pi), CLICK * p.radius * np.sqrt(rng.random())
    centre = (round(float(p.centre[0] + off * np.cos(angle)), 1), round(float(p.centre[1] + off * np.sin(angle)), 1))
    return replace(p, centre=centre, radius=round(float(p.radius * rng.uniform(1 - CLICK, 1 + CLICK)), 1))


def _record(run: Run, seconds: float, recording: Recording, seed: int) -> tuple[np.ndarray, Recording]:
    from .. import stages

    keep = run.t <= seconds + STEP / 2
    angles = {k: v[keep] for k, v in run.angles.items()}
    return stages.synthesize(run.mechanism, run.t[keep], angles, recording, seed + 1), recording


def _write(path: Path, frames, fps: int, crf: int, sound: np.ndarray, bitrate: int) -> None:
    with av.open(str(path), "w") as f:
        video = f.add_stream("libx264", rate=fps, options={"crf": str(crf), "preset": "veryfast"})
        video.cctx.width, video.cctx.height, video.cctx.pix_fmt = WIDTH, HEIGHT, "yuv420p"
        audio = f.add_stream("aac", rate=RATE, layout="mono", bit_rate=bitrate)
        for i, picture in enumerate(frames):
            frame = av.VideoFrame.from_ndarray(picture, format="rgb24")
            frame.pts, frame.time_base = i, Fraction(1, fps)
            f.mux(video.encode(frame))
        f.mux(video.encode(None))
        for start in range(0, len(sound), 1024):
            block = av.AudioFrame.from_ndarray(sound[None, start : start + 1024], format="fltp", layout="mono")
            block.sample_rate, block.pts, block.time_base = RATE, start, Fraction(1, RATE)
            f.mux(audio.encode(block))
        f.mux(audio.encode(None))
