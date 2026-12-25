"""Film moving parts with a phone: real perspective, hand shake, a rolling shutter, motion blur and a noisy sensor.

Every part is a flat picture or a drum, and every pixel is traced back to the point of the part it sees at the moment
its row was read. So a rolling shutter bends a turning wheel exactly as it should, with no steps, and a point on a part
lands where the pinhole equations put it. Row y of a frame is read y / (height - 1) x readout after the first row, and
blur is centred on that moment.
"""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Iterator

import cv2
import numpy as np

from ..shot import Camera, Shot

WIDTH, HEIGHT = 640, 400
FOCAL = HEIGHT / 2 / np.tan(0.35)  # 60 degrees across, a phone's main camera filming video
MIDDLE = np.array([(WIDTH - 1) / 2, (HEIGHT - 1) / 2])
OVERSCAN, SHARP = 48, 2  # the still scene is kept larger and finer than the frame, so shake can move it
COARSE = 4
SMEAR_STEP = np.log(1.12)  # blurred pictures are kept for reuse, in lengths 12% apart


@dataclass(frozen=True)
class Phone(Camera):
    """A camera that keeps uneven time. These fields belong in shot.Camera, which isn't this folder's to change.

    Phones do all three, but nobody we found has measured how much, so the amounts are guesses:
    https://ar5iv.labs.arxiv.org/html/2107.00987 for gaps that spread like a bell curve and for dropped frames, and
    https://support.apple.com/guide/iphone/change-video-recording-settings-iphc1827d32f/ios for 24 a second in dim light.
    """

    jitter_s: float = 0.0  # rms, of when each frame is taken
    dropped: float = 0.0  # share of the frames that go missing, one or a few at a time
    slows_at: float | None = None  # seconds into the clip


def frame_times(camera: Camera, shot: Shot, rng: np.random.Generator) -> np.ndarray:
    """When the first row of each frame is read. The first frame is at 0."""
    t = np.arange(int(round(shot.seconds * shot.fps))) / shot.fps
    if not isinstance(camera, Phone):
        return t
    if camera.slows_at is not None and shot.fps > 24:
        t = t[t <= max(camera.slows_at, 0)]
        t = np.concatenate([t, np.arange(t[-1] + 1 / 24, shot.seconds, 1 / 24)])
    gap = np.diff(t, append=t[-1] + 1 / shot.fps)
    t = t + (np.clip(rng.normal(0, camera.jitter_s, len(t)), -0.4 * gap, 0.4 * gap) if camera.jitter_s else 0.0)
    kept, runs = np.ones(len(t), bool), rng.geometric(0.6, len(t))
    for i in np.flatnonzero(rng.random(len(t)) < camera.dropped * 0.6):  # a run is 1 / 0.6 frames long on average
        kept[i : i + runs[i]] = False
    kept[0] = True
    return t[kept] - t[0]


@dataclass(frozen=True)
class View:
    """Where the camera is. `axes` has its right, up and backward directions as columns."""

    position: np.ndarray
    axes: np.ndarray

    @staticmethod
    def at(target, distance: float, tilt: float = 0.0, towards: float = 0.0) -> View:
        """Look at a target from `tilt` radians away from straight in front, leaning to the side `towards` points."""
        back = np.array([np.sin(tilt) * np.cos(towards), np.sin(tilt) * np.sin(towards), np.cos(tilt)])
        right = np.cross([0.0, 1.0, 0.0], back)  # a person keeps the phone level
        right /= np.linalg.norm(right)
        return View(np.asarray(target, float) + distance * back, np.stack([right, np.cross(back, right), back], axis=1))

    def project(self, points) -> np.ndarray:
        """Pixels, x right and y down, of points in metres."""
        p = (np.asarray(points, float) - self.position) @ self.axes
        return MIDDLE + FOCAL * np.stack([p[..., 0], -p[..., 1]], axis=-1) / -p[..., 2:3]


@dataclass(frozen=True)
class Shake:
    """Small turns of the phone over time: pan, tilt and roll, in radians."""

    rate: float
    turns: np.ndarray  # (samples, 3)

    @staticmethod
    def of(camera: Camera, seconds: float, rng: np.random.Generator) -> Shake:
        rate, n = 400.0, int((seconds + 0.2) * 400) + 2
        t, turns = np.arange(n) / rate, np.zeros((n, 3))
        for axis in range(3):
            hz = np.exp(rng.uniform(np.log(0.3), np.log(9.0), 14))  # slow sway up to the tremor of a hand
            size = hz**-0.7 * rng.uniform(0.5, 1.5, 14)
            turns[:, axis] = np.sin(2 * np.pi * np.outer(t, hz) + rng.uniform(0, 2 * np.pi, 14)) @ size
        turns -= turns.mean(axis=0)
        turns[:, :2] *= camera.shake_px / FOCAL / np.sqrt(np.mean(np.sum(turns[:, :2] ** 2, axis=1)))
        turns[:, 2] *= camera.shake_px / 400 / turns[:, 2].std()
        return Shake(rate, turns)

    def at(self, t: np.ndarray) -> np.ndarray:
        x = np.clip(np.asarray(t) + 0.1, 0, None) * self.rate
        i = np.minimum(x.astype(int), len(self.turns) - 2)
        part = (x - i)[..., None]
        return self.turns[i] * (1 - part) + self.turns[i + 1] * part

    def rotations(self, t: np.ndarray) -> np.ndarray:
        """Matrices taking directions in the shaken camera to directions in the steady one."""
        a, b, c = np.moveaxis(self.at(t), -1, 0)  # small enough that their order doesn't matter to a tenth of a pixel
        one = np.ones_like(a)
        skew = np.stack([np.stack([one, -c, -a], -1), np.stack([c, one, -b], -1), np.stack([a, b, one], -1)], -2)
        return skew / np.linalg.norm(skew, axis=-2, keepdims=True)


@dataclass
class Rays:
    """One frame: when each row is read, and which way each pixel looks. Kept for one pixel in 4 x 4, because between
    those both are straight lines to a hundredth of a pixel."""

    t: np.ndarray
    out: np.ndarray  # (rows, columns, 3) directions in the world, the middle of the frame having length 1
    axes: np.ndarray  # the camera's directions at the middle row

    @staticmethod
    def of(view: View, shake: Shake | None, camera: Camera, start: float) -> Rays:
        x, y = (COARSE * np.arange(-1, n // COARSE + 1) + (COARSE - 1) / 2 for n in (WIDTH, HEIGHT))  # where cv2.resize expects them
        t = start + y / (HEIGHT - 1) * camera.readout_s
        axes = view.axes[None] if shake is None else view.axes @ shake.rotations(t)
        row = axes[:, :, 1] * (-(y - MIDDLE[1]) / FOCAL)[:, None] - axes[:, :, 2]
        out = row[:, None, :] + axes[:, None, :, 0] * ((x - MIDDLE[0]) / FOCAL)[None, :, None]
        return Rays(t, out.astype(np.float32), axes[len(axes) // 2])

    def part(self, box) -> tuple[np.ndarray, np.ndarray]:
        x0, y0, x1, y1 = (v // COARSE for v in box)
        return self.t[y0 : y1 + 2], self.out[y0 : y1 + 2, x0 : x1 + 2]


@dataclass
class Path:
    """Something's position and angle at a regular rate, starting at t = 0."""

    step: float
    x: np.ndarray
    y: np.ndarray
    angle: np.ndarray

    def at(self, t: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        s = np.clip(np.asarray(t) / self.step, 0, len(self.angle) - 1.001)
        i = s.astype(int)
        part = s - i
        return tuple(v[i] * (1 - part) + v[i + 1] * part for v in (self.x, self.y, self.angle))


@dataclass
class Flat:
    """A flat picture that moves in its own plane. `picture` is RGBA with colours already multiplied by alpha."""

    picture: np.ndarray
    scale: float  # metres per texel
    path: Path
    height: float  # along the normal, from the origin
    offset: tuple[float, float] = (0.0, 0.0)  # where the picture's middle is on the part, whose own middle is (0, 0)
    origin: np.ndarray = field(default_factory=lambda: np.zeros(3))
    basis: np.ndarray = field(default_factory=lambda: np.eye(3))  # columns: u, v and the normal
    soft: bool = False  # a shadow or a highlight, which blur wouldn't change
    _smears: dict = field(default_factory=dict, repr=False)

    def __post_init__(self) -> None:
        """Cut off empty margins. A crank's arm fills a fifth of the square it sweeps, and empty pixels cost as much."""
        seen = self.picture[:, :, 3] > 0
        across, down = np.flatnonzero(seen.any(axis=0)), np.flatnonzero(seen.any(axis=1))
        rows, columns = seen.shape
        if len(across):
            x0, x1 = max(across[0] - 1, 0), min(across[-1] + 2, columns)
            y0, y1 = max(down[0] - 1, 0), min(down[-1] + 2, rows)
            self.picture = np.ascontiguousarray(self.picture[y0:y1, x0:x1])
            shift = np.array([x0 + x1 - columns, rows - y0 - y1]) / 2 * self.scale
            self.offset = (self.offset[0] + shift[0], self.offset[1] + shift[1])
        rows, columns = self.picture.shape[:2]
        y, x = np.ogrid[:rows, :columns]
        self._radius = max(rows, columns) / 2 + 1
        outside = (x - (columns - 1) / 2) ** 2 + (y - (rows - 1) / 2) ** 2 > self._radius**2
        self._round = not (self.picture[:, :, 3] * outside).any()  # a disc looks the same size whichever way it's turned
        self._tipped = not np.array_equal(self.basis, np.eye(3))
        self._travels = np.ptp(self.path.x) + np.ptp(self.path.y) > 1e-9

    def middle(self, t: np.ndarray, turning: bool = True) -> np.ndarray:
        """The picture's middle at some moments, or what it turns about if not turning."""
        x, y, a = self.path.at(t)
        u, v = self.offset if turning else (0.0, 0.0)
        return self._out(x + u * np.cos(a) - v * np.sin(a), y + u * np.sin(a) + v * np.cos(a))

    def _out(self, x: np.ndarray, y: np.ndarray) -> np.ndarray:
        return self.origin + x[..., None] * self.basis[:, 0] + y[..., None] * self.basis[:, 1] + self.height * self.basis[:, 2]

    def bounds(self, t: np.ndarray) -> tuple[np.ndarray, float]:
        """Points, and a distance from them, that hold the whole picture at these moments."""
        rows, columns = self.picture.shape[:2]
        if self._round:
            return self.middle(t), self._radius * self.scale
        x, y, a = (v[:, None] for v in self.path.at(t))
        u = self.offset[0] + np.array([-1, -1, 1, 1]) * columns * self.scale / 2
        v = self.offset[1] + np.array([-1, 1, 1, -1]) * rows * self.scale / 2
        return self._out(x + u * np.cos(a) - v * np.sin(a), y + u * np.sin(a) + v * np.cos(a)).reshape(-1, 3), 0.0

    def draw(self, canvas: np.ndarray, view: View, box, rays: Rays, exposure: float) -> None:
        x0, y0, x1, y1 = box
        t, out = rays.part(box)
        middle = t[len(t) // 2]
        picture = self.picture if self.soft or exposure <= 0 else self._smeared(middle, exposure)
        px, py, angle = self.path.at(t)
        u0, v0, n0 = (view.position - self.origin) @ self.basis
        if self._tipped:
            out = out @ self.basis.astype(np.float32)
        far = np.float32(self.height - n0) / out[:, :, 2]  # how many times its length the ray goes before it hits the plane
        u = far * out[:, :, 0] + (u0 - px).astype(np.float32)[:, None]
        v = far * out[:, :, 1] + (v0 - py).astype(np.float32)[:, None]
        c, s = (np.cos(angle) / self.scale).astype(np.float32)[:, None], (np.sin(angle) / self.scale).astype(np.float32)[:, None]
        rows, columns = picture.shape[:2]
        at_x = c * u + s * v + np.float32((columns - 1) / 2 - self.offset[0] / self.scale)
        at_y = s * u - c * v + np.float32((rows - 1) / 2 + self.offset[1] / self.scale)
        patch = cv2.remap(picture, _dense(at_x), _dense(at_y), cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
        if exposure > 0 and self._travels:
            moved = self.middle(middle + np.array([-0.5, 0.5]) * exposure, turning=False)
            patch = _streak(patch, *np.diff(View(view.position, rays.axes).project(moved), axis=0)[0])
        _blend(canvas[y0:y1, x0:x1], patch)

    def _smeared(self, t: float, exposure: float) -> np.ndarray:
        """The picture as it looks when the part turns this fast while the shutter is open."""
        a0, a1 = self.path.at(t + np.array([-0.5, 0.5]) * exposure)[2]
        reach = np.hypot(*self.offset) / self.scale + max(self.picture.shape[:2]) / 2
        texels = abs(a1 - a0) * reach
        if texels < 1:
            return self.picture
        level = int(round(np.log(texels) / SMEAR_STEP))
        if level not in self._smears:
            self._smears[level] = self._smear(np.exp(level * SMEAR_STEP) / reach, reach)
        return self._smears[level]

    def _smear(self, turn: float, reach: float) -> np.ndarray:
        rows, columns = self.picture.shape[:2]
        away = np.array(self.offset) / self.scale
        corner = np.hypot(*away) + (0 if self._round else np.hypot(rows, columns) / 2)
        pad = int(np.ceil(corner * np.sin(min(turn, np.pi) / 2))) + 1
        size = columns + 2 * pad, rows + 2 * pad
        middle, wide = np.array([columns - 1, rows - 1]) / 2, np.array([size[0] - 1, size[1] - 1]) / 2
        total, flip = np.zeros((size[1], size[0], 4), np.float32), np.diag([1.0, -1.0])
        steps = int(np.clip(np.ceil(turn * reach / 1.2), 2, 90))
        for part in (np.arange(steps) + 0.5) / steps - 0.5:
            c, s = np.cos(part * turn), np.sin(part * turn)
            back = np.array([[c, s], [-s, c]])
            matrix = flip @ back @ flip
            matrix = np.column_stack([matrix, middle + flip @ (back @ away - away) - matrix @ wide])
            total += cv2.warpAffine(self.picture, matrix, size, flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP)
        return (total / steps + 0.5).astype(np.uint8)


@dataclass
class Drum:
    """A cylinder lying in the case plane, seen from its side. The picture is its skin: around x along."""

    picture: np.ndarray
    centre: np.ndarray
    axis: np.ndarray
    radius: float
    length: float
    path: Path

    def bounds(self, t: np.ndarray) -> tuple[np.ndarray, float]:
        return np.broadcast_to(self.centre, (len(t), 3)), float(np.hypot(self.radius, self.length / 2))

    def draw(self, canvas: np.ndarray, view: View, box, rays: Rays, exposure: float) -> None:
        x0, y0, x1, y1 = box
        t, out = rays.part(box)
        front = np.array([0.0, 0.0, 1.0])
        basis = np.stack([front, np.cross(self.axis, front), self.axis], axis=1)
        o1, o2, o3 = (view.position - self.centre) @ basis
        d1, d2, d3 = (_dense(d) for d in np.moveaxis(out @ basis, 2, 0))
        a, b = d1 * d1 + d2 * d2, o1 * d1 + o2 * d2
        inside = b * b - a * (o1 * o1 + o2 * o2 - self.radius**2)
        s = (-b - np.sqrt(np.maximum(inside, 0))) / a
        around = np.arctan2(o2 + s * d2, o1 + s * d1)
        lengthwise = (o3 + s * d3) / self.length + 0.5
        rows, columns = self.picture.shape[:2]
        angle = _dense(np.repeat(self.path.at(t)[2][:, None], out.shape[1], axis=1))
        a0, a1 = self.path.at(t[len(t) // 2] + np.array([-0.5, 0.5]) * exposure)[2]
        smear = int(abs(a1 - a0) / (2 * np.pi) * rows) | 1
        skin = np.concatenate([self.picture] * 3)
        skin = cv2.blur(skin, (1, min(smear, rows)))[rows : 2 * rows] if smear > 1 else self.picture
        turn = (around - angle) / (2 * np.pi) % 1.0
        skin = cv2.remap(skin, (lengthwise * columns - 0.5).astype(np.float32), (turn * rows - 0.5).astype(np.float32),
                         cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        seen = (inside > 0) & (lengthwise > 0) & (lengthwise < 1)
        shade = 0.45 + 0.55 * np.cos(around)
        skin = (skin * np.stack([shade, shade, shade, np.ones_like(shade)], -1) * seen[..., None]).astype(np.uint8)
        _blend(canvas[y0:y1, x0:x1], skin)


def _dense(values: np.ndarray) -> np.ndarray:
    """From one pixel in 4 x 4, with one spare on every side, to all of them."""
    rows, columns = values.shape
    full = cv2.resize(values.astype(np.float32), (columns * COARSE, rows * COARSE), interpolation=cv2.INTER_LINEAR)
    return full[COARSE:-COARSE, COARSE:-COARSE]


def _blend(region: np.ndarray, patch: np.ndarray) -> None:
    clear = 255 - patch[:, :, 3]
    under = cv2.multiply(region, cv2.merge([clear, clear, clear]), scale=1 / 255)
    region[:] = cv2.add(under, cv2.cvtColor(patch, cv2.COLOR_RGBA2RGB))


@dataclass
class Scene:
    still: list[Flat]  # layers that never move, back to front
    moving: list[Flat | Drum]  # layers that do
    light: np.ndarray  # brightness across the frame, 1 in the middle
    grain: float = 2.5  # sensor noise at normal brightness, in levels out of 255


@contextmanager
def one_thread() -> Iterator[None]:
    """OpenCV shares even small pictures out over every core, which takes longer than it saves and slows everyone else."""
    before = cv2.getNumThreads()
    cv2.setNumThreads(1)
    try:
        yield
    finally:
        cv2.setNumThreads(before)


def shoot(scene: Scene, view: View, camera: Camera, shake: Shake, times: np.ndarray, seed: int) -> Iterator[np.ndarray]:
    """Yield each frame as RGB."""
    rng = np.random.default_rng(seed)
    steady = camera.shake_px == 0
    wide = _still(scene, view)
    room = cv2.resize(wide, (WIDTH + 2 * OVERSCAN, HEIGHT + 2 * OVERSCAN), interpolation=cv2.INTER_AREA)
    room = room[OVERSCAN:-OVERSCAN, OVERSCAN:-OVERSCAN]
    wide = cv2.GaussianBlur(wide, (0, 0), 0.7)
    level = np.arange(256) * camera.brightness
    level = np.where(level > 200, 200 + 55 * np.tanh((level - 200) / 55), level) if camera.brightness > 1 else level
    tone = np.clip(level + 0.5, 0, 255).astype(np.uint8)
    light = np.repeat(scene.light.astype(np.float32)[..., None], 3, axis=2)
    noise = scene.grain * max(1.0, camera.brightness**-0.5)  # a dark room means a noisier picture
    grain = rng.normal(0, noise, 3 * HEIGHT * WIDTH + 300_000).astype(np.float32)
    rays = Rays.of(view, None if steady else shake, camera, 0.0)
    boxes = [_boxes(layer, view, None if steady else shake, camera, times) for layer in scene.moving]
    half = np.array([-0.5, 0.5]) * camera.exposure_s
    for i, start in enumerate(times):
        if steady:
            canvas, rays.t = room.copy(), rays.t - rays.t[1] + start + 1.5 / (HEIGHT - 1) * camera.readout_s
        else:
            rays = Rays.of(view, shake, camera, float(start))
            canvas = _swayed(wide, view, rays)
        for layer, box in zip(scene.moving, boxes):
            if box[i, 2] > box[i, 0] and box[i, 3] > box[i, 1]:
                layer.draw(canvas, view, box[i], rays, camera.exposure_s)
        if not steady:
            pan, tilt, _ = np.diff(shake.at(rays.t[len(rays.t) // 2] + half), axis=0)[0] * FOCAL
            canvas = _streak(canvas, pan, -tilt)
        lit = cv2.multiply(cv2.LUT(canvas, tone), light, dtype=cv2.CV_32F)
        first = int(rng.integers(0, 300_000))
        yield cv2.add(lit, grain[first : first + lit.size].reshape(lit.shape), dtype=cv2.CV_8U)


def _boxes(layer: Flat | Drum, view: View, shake: Shake | None, camera: Camera, times: np.ndarray) -> np.ndarray:
    """The part of each frame that a layer can touch while the frame is read, in whole blocks of 4 x 4 pixels."""
    moments = times[:, None] + np.array([-camera.exposure_s / 2, camera.readout_s / 2, camera.readout_s + camera.exposure_s / 2])
    at, reach = layer.bounds(moments.ravel())
    at = at.reshape(len(times), -1, 3) - view.position
    seen = []
    for t in (times, times + camera.readout_s):
        axes = view.axes[None] if shake is None else view.axes @ shake.rotations(t)
        p = at @ axes
        depth = np.maximum(-p[:, :, 2], 0.05 * view.position[2])  # nothing sensible lies nearer than this
        seen.append(MIDDLE + FOCAL * np.stack([p[:, :, 0], -p[:, :, 1]], -1) / depth[..., None])
    seen, r = np.concatenate(seen, axis=1), (reach * 1.05 * FOCAL / (depth.min(axis=1) - reach).clip(0.05 * view.position[2]) + 3)[:, None]
    low = np.floor((seen.min(axis=1) - r) / COARSE) * COARSE
    high = np.ceil((seen.max(axis=1) + r) / COARSE) * COARSE
    return np.concatenate([low.clip(0, [WIDTH, HEIGHT]), high.clip(0, [WIDTH, HEIGHT])], axis=1).astype(int)


def _streak(picture: np.ndarray, dx: float, dy: float) -> np.ndarray:
    """Blur along a straight line this many pixels long. For movement that is the same all over the picture."""
    length = np.hypot(dx, dy)
    if length < 0.4:
        return picture
    dx, dy = np.array([dx, dy]) * min(1.0, 30 / length)
    half = int(np.ceil(max(abs(dx), abs(dy)) / 2)) + 1
    kernel, steps = np.zeros((2 * half + 1, 2 * half + 1), np.float32), 2 * half + 5
    for part in (np.arange(steps) + 0.5) / steps - 0.5:
        x, y = half + part * dx, half + part * dy
        i, j = int(y), int(x)
        kernel[i : i + 2, j : j + 2] += np.outer([1 - y + i, y - i], [1 - x + j, x - j]) / steps
    return cv2.filter2D(picture, -1, kernel, borderType=cv2.BORDER_REPLICATE)


def _still(scene: Scene, view: View) -> np.ndarray:
    """The scene without its moving parts, wider and finer than a frame."""
    size = (WIDTH + 2 * OVERSCAN) * SHARP, (HEIGHT + 2 * OVERSCAN) * SHARP
    canvas = np.zeros((size[1], size[0], 3), np.uint8)
    corner = (OVERSCAN + 0.5) * SHARP - 0.5
    ray = np.array([  # from a pixel of the wide picture to a direction from the camera
        [1 / SHARP / FOCAL, 0, (-corner / SHARP - MIDDLE[0]) / FOCAL],
        [0, -1 / SHARP / FOCAL, (corner / SHARP + MIDDLE[1]) / FOCAL],
        [0, 0, -1],
    ])
    for layer in scene.still:
        far = (view.position - layer.origin) @ layer.basis
        n0 = far[2] - layer.height
        x, y, angle = (float(v) for v in layer.path.at(0.0))
        c, s = np.cos(angle), np.sin(angle)
        rows, columns = layer.picture.shape[:2]
        plane = np.array([[-n0, 0, far[0] - x], [0, -n0, far[1] - y], [0, 0, 1]])  # ray to the point it hits, times its depth
        across, up = (columns - 1) / 2 - layer.offset[0] / layer.scale, (rows - 1) / 2 + layer.offset[1] / layer.scale
        texel = np.array([[c / layer.scale, s / layer.scale, across], [s / layer.scale, -c / layer.scale, up], [0, 0, 1]])
        whole = texel @ plane @ layer.basis.T @ view.axes @ ray
        _blend(canvas, cv2.warpPerspective(layer.picture, whole, size, flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP))
    return canvas


def _swayed(wide: np.ndarray, view: View, rays: Rays) -> np.ndarray:
    """The still scene from a phone that has turned a little, row by row."""
    ray = rays.out @ view.axes.astype(np.float32)
    under = np.float32(-FOCAL * SHARP) / ray[:, :, 2]
    at_x = ray[:, :, 0] * under + np.float32((MIDDLE[0] + OVERSCAN + 0.5) * SHARP - 0.5)
    at_y = np.float32((MIDDLE[1] + OVERSCAN + 0.5) * SHARP - 0.5) - ray[:, :, 1] * under
    return cv2.remap(wide, _dense(at_x), _dense(at_y), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
