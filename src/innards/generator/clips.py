"""Turn a mechanism and a shot into a clip folder, with the true answer beside it."""

from __future__ import annotations

import json
from dataclasses import asdict, replace
from fractions import Fraction
from pathlib import Path

import av
import numpy as np

from ..clip import Clip, ClipInfo, VisiblePart
from ..mechanism import GROUND, Linkage, Mechanism, Mesh, Planetary, Shaft
from ..shot import Camera, Recording, Shot
from . import look as looks
from .film import FOCAL, HEIGHT, WIDTH, Drum, Flat, Path as Way, Scene, Shake, View, frame_times, one_thread, shoot
from .layout import Layout, arrange
from .look import Look
from .simulate import STEP, TAIL, Run, simulate

RATE = 48_000
TICKS = 90_000  # the file's clock for pictures, per second
LEAD = 0.1  # seconds of sound made from before the clip starts, so that a late sound has something to begin with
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
    machine_seed: int | None = None,
) -> Clip:
    """Film one clip. The same seed gives the same clip. `look` overrides how the machine is dressed.

    The case, the looks and each shaft's inertia aren't in `m`, so they're drawn from `seed` too. To film one machine
    several times, give every clip the same `machine_seed` and its own `seed`.
    """
    with one_thread():
        return _make(m, Path(folder), shot, camera, recording, seed, name, look, machine_seed)


def _make(
    m: Mechanism, folder: Path, shot: Shot, camera: Camera, recording: Recording, seed: int, name: str | None, look: Look | None,
    machine_seed: int | None,
) -> Clip:
    folder.mkdir(parents=True, exist_ok=True)
    streams = [np.random.default_rng(s) for s in np.random.SeedSequence(seed).spawn(5)]
    if machine_seed is not None:
        streams[:2] = [np.random.default_rng(s) for s in np.random.SeedSequence(machine_seed).spawn(2)]
    layout = arrange(m, streams[0])
    run = simulate(layout.mechanism, shot, seed, machine_seed)
    look = look or Look.random(streams[1], camera)
    stage = Stage(layout, run, look, camera, streams[2])
    shake = Shake.of(camera, shot.seconds, streams[3])
    times = frame_times(camera, shot, streams[4])
    sound, recording = _record(run, shot.seconds, recording, seed, seed if machine_seed is None else machine_seed)
    _write(folder / "clip.mp4", shoot(stage.scene, stage.view, camera, shake, times, seed), times, shot.fps, camera.crf, sound, recording.bitrate)
    parts = stage.parts(shake)
    kg, radius = run.weight or (None, None)
    info = ClipInfo(
        object=name or folder.name, action=shot.action, parts=tuple(_clicked(p, streams[2]) for p in parts), synthetic=True,
        readout_s=looked_up(camera.readout_s, streams[2]), weight_kg=kg, weight_radius_m=radius,
    )
    clip = Clip(folder, info)
    clip.save_info()
    truth = {
        "mechanism": run.mechanism.to_json(),
        "t": times.tolist(),
        "angles": {k: np.interp(times, run.t, v).tolist() for k, v in run.angles.items()},
        "shot": asdict(replace(shot, weight_kg=kg, weight_radius_m=radius)),
        "camera": asdict(camera),
        "recording": asdict(recording),
        "seed": seed,
        "machine_seed": seed if machine_seed is None else machine_seed,
        "driven": asdict(run.driven),
        "shafts": {k: {"inertia": run.inertia[k], "viscous": run.viscous[k], "coulomb": run.coulomb[k]} for k in run.angles},
        "play": run.play,
        "released": run.released,
        "landed": run.landed,
        "parts": [asdict(p) for p in parts],
        "look": asdict(stage.look),
        "fits": layout.fits,
        "view": {"position": stage.view.position.tolist(), "axes": stage.view.axes.tolist(), "focal_px": FOCAL},
        "shake": shake.at(times).tolist(),
    }
    (folder / "truth.json").write_text(json.dumps(truth), encoding="utf-8")
    return clip


class Stage:
    """The machine as layers for the camera, and the camera in front of it."""

    def __init__(self, layout: Layout, run: Run, look: Look, camera: Camera, rng: np.random.Generator):
        self.layout, self.run, self.m = layout, run, layout.mechanism
        self.look = look = self._suited(look)
        self.size = max(layout.outside.values())
        self.slides = {c.b for c in self.m.couplings if isinstance(c, Linkage) and c.kind == "crank_slider"}
        self.levers = {c.b for c in self.m.couplings if isinstance(c, Linkage) and c.kind == "four_bar"}
        lift = {True: 0.16, False: 0.05}
        self.heights = {k: lift[k == self.m.input] * min(self.size, 3 * r) + 0.004 for k, r in layout.outside.items()}
        self.drums = {k: self._drum_ends(k) for k in layout.outside if abs(self.m.shaft(k).axis[2]) < 0.5}
        self.floor = -max([layout.depth, *(layout.depth / 2 + 1.1 * layout.outside[k] for k in self.drums)])
        self.view = self._aim(np.radians(camera.tilt_deg), rng)
        distance = float(np.linalg.norm(self.view.position - [*layout.case_centre, 0]))
        self.fine = distance / FOCAL * 0.8  # metres per texel, a little finer than a pixel
        x, y = np.meshgrid(np.linspace(-1, 1, WIDTH), np.linspace(-0.625, 0.625, HEIGHT))
        light = 1 + 0.12 * (x * np.cos(look.lamp) - y * np.sin(look.lamp)) - 0.13 * (x * x + y * y)
        self.discs: list[Flat] = []
        still, moving = self._still(distance, rng), self._moving(rng)
        self.scene = Scene(still + self.discs, moving, light)

    def _suited(self, look: Look) -> Look:
        """A bicycle has pedals and wire spokes whatever the dice said."""
        return replace(look, crank="pedals", output="wire") if self.layout.open else look

    def _drum_ends(self, name: str) -> tuple[np.ndarray, np.ndarray, float]:
        """A part on a shaft that leaves through the side of the case: its middle, its axis and its length."""
        lay, shaft = self.layout, self.m.shaft(name)
        axis, at = np.array(shaft.axis), np.array(shaft.position)
        side = int(np.argmax(np.abs(axis[:2])))
        to_edge = lay.case_half[side] - (at - lay.case_centre)[side] * axis[side]
        length = 0.9 * lay.outside[name]
        return np.append(at + axis[:2] * (to_edge + 0.3 * length + length / 2), -lay.depth / 2), axis, length

    def _rim(self, name: str) -> np.ndarray:
        """Points round the edge of everything a part sweeps over."""
        r, ring = self.layout.outside[name], np.linspace(0, 2 * np.pi, 16, endpoint=False)
        if name in self.drums:
            middle, axis, length = self.drums[name]
            across = np.cross(axis, [0, 0, 1.0])
            return np.array([middle + e * axis * length / 2 + r * (np.cos(a) * np.array([0, 0, 1.0]) + np.sin(a) * across) for a in ring for e in (-1, 1)])
        x, y = self.m.shaft(name).position
        path = self.run.angles[name] if name in self.slides else np.zeros(1)
        return np.array([[x + end + 1.05 * r * np.cos(a), y + 1.05 * r * np.sin(a), self.heights[name]] for a in ring for end in {path.min(), path.max()}])

    def _aim(self, tilt: float, rng) -> View:
        """Stand where the whole machine fits, about as well centred as a person would."""
        lay, towards, fill = self.layout, rng.uniform(0, 2 * np.pi), rng.uniform(0.84, 0.95)
        for _, axis, _ in self.drums.values():
            towards = np.arctan2(axis[1], axis[0]) + rng.uniform(-0.25, 0.25)  # where both ends can be seen
        ring = np.linspace(0, 2 * np.pi, 24, endpoint=False)
        around = np.stack([np.cos(ring), np.sin(ring)], 1) if lay.round else np.array([(-1, -1), (-1, 1), (1, -1), (1, 1)])
        case = np.column_stack([lay.case_centre + lay.case_half * around, np.zeros(len(around))])
        points = np.concatenate([case, *(self._rim(k) for k in lay.outside)])
        target, distance = np.append(lay.case_centre, 0.0), 1.0
        for _ in range(12):
            view = View.at(target, distance, tilt, towards)
            seen = view.project(points)
            lo, hi = seen.min(axis=0), seen.max(axis=0)
            off = (lo + hi) / 2 - [(WIDTH - 1) / 2, (HEIGHT - 1) / 2]
            target = target + (view.axes[:, 0] * off[0] - view.axes[:, 1] * off[1]) * distance / FOCAL
            distance *= float(max((hi - lo) / [WIDTH, HEIGHT])) / fill
        return view

    def _still(self, distance: float, rng) -> list[Flat]:
        lay, look = self.layout, self.look
        fixed = lambda x, y: Way(1.0, np.full(2, float(x)), np.full(2, float(y)), np.zeros(2))
        centre = fixed(*lay.case_centre)
        layers = [Flat(looks.table(look.table, 1024, rng), 5 * distance / 1024, centre, self.floor)]
        if lay.open:
            at = [np.array(self.m.shaft(k).position) - lay.case_centre for k in (self.m.input, "output")]
            seat = at[0] + [0.3 * (at[1] - at[0])[0], 0.42]
            box, reach = looks.frame([at[0], at[1], seat, at[0]], 0.55, self.fine, look), 0.0
        else:
            box, reach = looks.case(look, lay.case_half, lay.round, self.fine, rng), lay.depth
        fall = np.array([np.cos(look.lamp), np.sin(look.lamp)]) * look.lamp_height * -self.floor
        soft = 0.2 * -self.floor + self.fine
        layers.append(Flat(looks.shadow(box, self.fine, soft, 0.5), self.fine, fixed(*(lay.case_centre - fall)), self.floor))
        wall, slices = looks.side(box), int(np.clip(reach / self.fine / 2, 8, 48))  # close enough together to look solid
        layers += [Flat(wall, self.fine, centre, z) for z in np.linspace(-reach, 0, slices)[:-1] if reach]
        layers.append(Flat(box, self.fine, centre, -0.03 if lay.open else 0.0))
        for name in self.slides:
            x, y = self.m.shaft(name).position
            path = self.run.angles[name]
            layers.append(Flat(looks.slot(np.ptp(path) + 0.01, 0.6 * lay.outside[name], self.fine), self.fine, fixed(x + (path.min() + path.max()) / 2, y), 0.0))
        return layers

    def _way(self, name: str, first: float = 0.0) -> Way:
        a, (x, y) = self.run.angles[name], self.m.shaft(name).position
        still = np.ones(len(a))
        return Way(STEP, x + a, y * still, 0 * still) if name in self.slides else Way(STEP, x * still, y * still, a + first)

    def _moving(self, rng) -> list:
        """Back to front. What turning can't change, such as the shadow of a plain disc, is left with the still scene."""
        lay, look, m = self.layout, self.look, self.m
        shadows, layers, hands = [], [], []
        reach = lay.outside[m.input]
        for name in sorted(lay.outside, key=lambda n: self.heights[n]):
            r, z = lay.outside[name], self.heights[name]
            if name in self.drums:
                layers += self._drum(name, rng)
                continue
            way = self._way(name, rng.uniform(0, 2 * np.pi) if name == m.input else 0.0)
            covered = reach / r if name != m.input and np.allclose(m.shaft(name).position, m.shaft(m.input).position) else 0.0
            if name == m.input:
                face = looks.crank(look, r, self.fine, rng)
            elif name in self.slides:
                face = looks.block(look, r, self.fine)
            elif name in self.levers:
                face = looks.lever(look, r, self.fine)
            else:
                face = looks.wheel(look, r, self.fine, rng, covered)
            whole = look.crank == "wheel" if name == m.input else look.output in ("solid", "holes") and name not in self.slides | self.levers
            under = [self._shadow(face, way, z), Flat(looks.side(face), self.fine, way, z - 0.03 * r)]
            if whole:
                self.discs += under
            else:
                shadows.append(under[0])
                layers.append(under[1])
            layers.append(Flat(face, self.fine, way, z))
            if look.sheen > 0.03 and whole:
                layers.append(Flat(looks.sheen(r, self.fine, look.sheen, look.lamp), self.fine, replace(way, angle=0 * way.angle), z, soft=True))
            if name == m.input:
                knob, top = self._knob(way, r, z)
                layers += knob
                hands += self._hand(way, 0.84 * r, 0.16 * r, top, self._away(name, rng), rng)
            elif self.run.shot.action == "hold_output" and name not in self.slides:
                hands += self._hand(way, 0.9 * r, 0.14 * reach, z + 0.004, self._away(name, rng), rng)
        return shadows + layers + (hands if look.hand else [])

    def _drum(self, name: str, rng) -> list:
        middle, axis, length = self.drums[name]
        r, way = self.layout.outside[name], Way(STEP, *np.zeros((2, len(self.run.t))), self.run.angles[name])
        layers = [Drum(looks.drum(self.look, r, length, self.fine, rng), middle, axis, r, length, way)]
        end = middle + axis * length / 2
        if (self.view.position - end) @ axis > 0:
            front = np.array([0.0, 0.0, 1.0])
            basis = np.stack([front, np.cross(axis, front), axis], axis=1)
            layers.append(Flat(looks.wheel(replace(self.look, output="solid"), r, self.fine, rng), self.fine, way, 0.0, origin=end, basis=basis))
        return layers

    def _knob(self, way: Way, r: float, z: float) -> tuple[list[Flat], float]:
        size, top, colour = 0.16 * r, z + 0.3 * r, looks.PLASTIC[self.look.knob_colour]
        stem, cap = looks.disc(size, self.fine, looks.tint(colour, -0.35)), looks.disc(size, self.fine, colour)
        ends = (0.84 * r, -0.84 * r) if self.look.crank == "pedals" else (0.84 * r,)
        layers = [Flat(stem, self.fine, way, h, (e, 0.0)) for e in ends for h in np.linspace(z, top, 5)[1:-1]]
        return layers + [Flat(cap, self.fine, way, top, (e, 0.0)) for e in ends], top

    def _hand(self, way: Way, out: float, grip: float, height: float, away: float, rng) -> list[Flat]:
        """A hand that goes round with what it holds, without turning, and is gone soon after it lets go."""
        x, y = way.x + out * np.cos(way.angle), way.y + out * np.sin(way.angle)
        if self.run.released is not None:
            free = np.clip(self.run.t - self.run.released, 0, None)
            held, gone = np.searchsorted(self.run.t, self.run.released), 4.0 * free**2 + 0.3 * free
            x = np.where(free > 0, x[held] + gone * np.cos(away), x)
            y = np.where(free > 0, y[held] + gone * np.sin(away), y)
        wrist = away + 0.05 * np.sin(way.angle + rng.uniform(0, 6))
        length = 1.25 * np.hypot(WIDTH, HEIGHT) * self.fine  # enough to leave the picture
        fingers, sleeve, middle = looks.hand(grip, length, self.fine, rng)
        path = Way(STEP, x, y, wrist)
        # The arm goes in four pieces, because a long slanted thing in one piece is mostly empty box.
        n = sleeve.shape[1]
        pieces = [(a, min(b + 2, n)) for a, b in zip(range(0, n, n // 4 + 1), range(n // 4 + 1, n + n // 4 + 1, n // 4 + 1))]
        at = [(middle + ((a + b) / 2 - n / 2) * 3 * self.fine, 0.0) for a, b in pieces]
        arm = [Flat(sleeve[:, a:b], 3 * self.fine, path, height + 0.004, x, soft=True) for (a, b), x in zip(pieces, at)]
        return [*arm, Flat(fingers, self.fine, path, height + 0.004)]

    def _away(self, name: str, rng) -> float:
        """Which way an arm comes in from. People keep it off the other part they are filming, more or less."""
        here = [np.array(self.m.shaft(k).position) for k in self.layout.outside if k == name]
        there = [np.array(self.m.shaft(k).position) for k in self.layout.outside if k != name]
        apart = here[0] - there[0] if there else np.zeros(2)
        if np.hypot(*apart) < 1e-6:
            return float(rng.uniform(-2.6, -0.5))  # from below
        return float(np.arctan2(apart[1], apart[0]) + rng.uniform(-0.8, 0.8))

    def _shadow(self, face: np.ndarray, way: Way, height: float) -> Flat:
        shift = height * self.look.lamp_height
        x, y = way.x - shift * np.cos(self.look.lamp), way.y - shift * np.sin(self.look.lamp)
        return Flat(looks.shadow(face, self.fine, 0.25 * height + self.fine, 0.4), self.fine, Way(STEP, x, y, way.angle), 0.0, soft=True)

    def parts(self, shake: Shake) -> list[VisiblePart]:
        """Where each part really is in the first frame."""
        first = View(self.view.position, self.view.axes @ shake.rotations(np.zeros(1))[0])
        out = []
        for name, r in self.layout.outside.items():
            x, y = self.m.shaft(name).position
            point = np.array([x + (self.run.angles[name][0] if name in self.slides else 0.0), y, self.heights[name]])
            if name in self.drums:
                middle, axis, length = self.drums[name]
                end = middle + axis * length / 2
                point = end if (first.position - end) @ axis > 0 else middle
            depth = -(point - first.position) @ first.axes[:, 2]
            kind = "slide" if name in self.slides else "rotation"
            out.append(VisiblePart(name, tuple(float(v) for v in first.project(point)), float(r * FOCAL / depth), kind))
        return out


def _clicked(p: VisiblePart, rng: np.random.Generator) -> VisiblePart:
    """The same part, as roughly as a person would point at it."""
    angle, off = rng.uniform(0, 2 * np.pi), CLICK * p.radius * np.sqrt(rng.random())
    centre = (round(float(p.centre[0] + off * np.cos(angle)), 1), round(float(p.centre[1] + off * np.sin(angle)), 1))
    return replace(p, centre=centre, radius=round(float(p.radius * rng.uniform(1 - CLICK, 1 + CLICK)), 1))


def looked_up(readout_s: float, rng: np.random.Generator) -> float | None:
    """The rolling shutter as the person filming could give it: not at all, or a typical figure for their kind of phone.
    Recent iPhones take 3 to 9 ms and the Android phones in docs/RESEARCH.md 12 to 32."""
    if rng.random() < 0.5:
        return None
    return 0.0 if readout_s == 0 else 0.006 if readout_s < 0.0105 else 0.02


def _record(run: Run, seconds: float, recording: Recording, seed: int, machine_seed: int = 0) -> tuple[np.ndarray, Recording]:
    """The sound, and the settings that really went into it.

    A delay is made here: the sound covers more time than the picture, and the clip is cut out of it. Moving a sound of
    the clip's own length would leave silence as long as the delay.
    """
    from .. import stages

    if recording.delay_s < -TAIL:
        raise ValueError(f"the sound can be at most {TAIL} s early, not {-recording.delay_s} s")
    lead = max(LEAD, recording.delay_s)
    t = np.arange(round(-lead / STEP), round((seconds + TAIL) / STEP) + 1) * STEP
    angles = {k: np.interp(t, run.t, v) for k, v in run.angles.items()}  # it stands still until the clip starts
    machine, used = (run.mechanism, t, angles), recording
    if stages.synthesize.__module__.startswith("innards.simple"):
        # It only knows pairs of gears, and ignores suppression and gain. Delete this and _as_gears once job 02 is in use.
        machine, used = _as_gears(*machine), replace(recording, suppression_db=0.0, gain_db=0.0)
    sound = stages.synthesize(*machine, replace(used, delay_s=0.0), seed + 1, machine_seed)
    start = round((lead - recording.delay_s) * RATE)
    return sound[start : start + round(seconds * RATE)], used


def _as_gears(m: Mechanism, t: np.ndarray, angles: dict) -> tuple[Mechanism, np.ndarray, dict]:
    """Only what makes a tooth tone, as pairs of gears. A planetary set sounds like its sun against its ring, seen from
    the carrier."""
    turn = {GROUND: np.zeros(len(t)), **angles}
    pairs, seen = [], {}
    for i, c in enumerate(m.couplings):
        if isinstance(c, Planetary):
            seen |= {f"sun{i}": turn[c.sun] - turn[c.carrier], f"ring{i}": turn[c.ring] - turn[c.carrier]}
            pairs.append(Mesh(f"sun{i}", f"ring{i}", c.teeth_sun, c.teeth_ring))
        elif isinstance(c, Mesh) and c.kind not in ("belt", "friction"):
            seen |= {c.a: turn[c.a], c.b: turn[c.b]}
            pairs.append(c)
    seen = seen or {m.input: angles[m.input]}
    return Mechanism(tuple(Shaft(k, False) for k in seen), tuple(pairs), input=next(iter(seen))), t, seen


def _write(path: Path, frames, times: np.ndarray, fps: int, crf: int, sound: np.ndarray, bitrate: int) -> None:
    with av.open(str(path), "w") as f:
        video = f.add_stream("libx264", rate=fps, options={"crf": str(crf), "preset": "veryfast"})
        video.cctx.width, video.cctx.height, video.cctx.pix_fmt = WIDTH, HEIGHT, "yuv420p"
        video.cctx.time_base = Fraction(1, TICKS)
        audio = f.add_stream("aac", rate=RATE, layout="mono", bit_rate=bitrate)
        for start, picture in zip(times, frames):
            frame = av.VideoFrame.from_ndarray(picture, format="rgb24")
            frame.pts, frame.time_base = round(start * TICKS), Fraction(1, TICKS)
            f.mux(video.encode(frame))
        f.mux(video.encode(None))
        for start in range(0, len(sound), 1024):
            block = av.AudioFrame.from_ndarray(sound[None, start : start + 1024], format="fltp", layout="mono")
            block.sample_rate, block.pts, block.time_base = RATE, start, Fraction(1, RATE)
            f.mux(audio.encode(block))
        f.mux(audio.encode(None))
