"""What a machine and the table under it look like. Everything here is a guess at the range real ones cover."""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from ..shot import Camera

SMOOTH = 4  # pictures are drawn this many times larger, then shrunk

PLASTIC = {
    "white": (236, 236, 230), "cream": (226, 212, 180), "grey": (150, 152, 156), "black": (38, 39, 43), "red": (186, 46, 40),
    "blue": (44, 84, 160), "green": (62, 128, 78), "orange": (222, 120, 36), "steel": (176, 180, 186), "teal": (70, 150, 150),
}
STICKERS = {"red": (214, 40, 44), "green": (40, 170, 70), "blue": (30, 80, 210), "yellow": (240, 210, 40), "black": (20, 20, 22)}


@dataclass(frozen=True)
class Look:
    """How one machine is dressed and what it stands on."""

    crank: str  # arm, wheel or pedals
    crank_colour: str
    knob_colour: str
    output: str  # solid, spokes or holes
    output_colour: str
    repeats: int  # identical spokes or holes
    mark: str  # sticker, tape, print, faint or none: what tells one side of the output from the other
    mark_colour: str
    crank_mark: bool  # a sticker on the crank as well
    case_colour: str
    table: str  # wood, cloth, plain or check
    sheen: float  # strength of a highlight that stays put while the part turns under it
    lamp: float  # direction the light comes from, radians
    lamp_height: float  # shadow length per height
    hand: bool  # the hand that turns the crank is in the picture

    @staticmethod
    def random(rng: np.random.Generator, camera: Camera) -> Look:
        """Someone who used a tripod has probably read the filming guide, and put stickers on too."""
        pick = lambda options, p=None: options[int(rng.choice(len(options), p=p))]
        careful = camera.shake_px == 0 and camera.tilt_deg <= 5
        mark = pick(("sticker", "tape", "print", "faint", "none"), (0.6, 0.2, 0.08, 0.1, 0.02) if careful else (0.3, 0.12, 0.13, 0.3, 0.15))
        plastic, colour = tuple(PLASTIC), pick(tuple(PLASTIC))
        return Look(
            crank=pick(("arm", "wheel"), (0.75, 0.25)),
            crank_colour=pick(plastic),
            knob_colour=pick(plastic),
            output=pick(("solid", "spokes", "holes"), (0.4, 0.4, 0.2)),
            output_colour=colour,
            repeats=int(pick((3, 4, 5, 6, 8, 12))),
            mark=mark,
            mark_colour=pick([s for s in STICKERS if s != colour], None),
            crank_mark=bool(rng.random() < (0.7 if careful else 0.3)),
            case_colour=pick(plastic),
            table=pick(("wood", "cloth", "plain", "check")),
            sheen=float(rng.uniform(0, 0.35)),
            lamp=float(rng.uniform(0, 2 * np.pi)),
            lamp_height=float(rng.uniform(0.2, 1.1)),
            hand=bool(rng.random() < 0.6),
        )


class Painter:
    """Draw in metres on a square picture centred on (0, 0), with x right and y up."""

    def __init__(self, half: float, scale: float):
        self.scale, self.n = scale, 2 * int(np.ceil(half / scale)) + 4
        self.big = np.zeros((self.n * SMOOTH, self.n * SMOOTH, 4), np.uint8)

    def _at(self, points) -> np.ndarray:
        p = np.atleast_2d(np.asarray(points, float)) * SMOOTH / self.scale
        middle = (self.n * SMOOTH - 1) / 2
        return np.round(16 * np.stack([middle + p[:, 0], middle - p[:, 1]], axis=1)).astype(np.int32)

    def _ink(self, colour) -> tuple:
        return (0, 0, 0, 0) if colour is None else (*(int(np.clip(c, 0, 255)) for c in colour), 255)

    def disc(self, x: float, y: float, r: float, colour) -> Painter:
        cv2.circle(self.big, self._at((x, y))[0].tolist(), int(round(16 * r * SMOOTH / self.scale)), self._ink(colour), -1, cv2.LINE_8, 4)
        return self

    def shape(self, points, colour) -> Painter:
        cv2.fillPoly(self.big, [self._at(points)], self._ink(colour), cv2.LINE_8, 4)
        return self

    def bar(self, x0, y0, x1, y1, width: float, colour) -> Painter:
        along = np.array([x1 - x0, y1 - y0], float)
        side = np.array([-along[1], along[0]]) / np.linalg.norm(along) * width / 2
        a, b = np.array([x0, y0]), np.array([x1, y1])
        return self.shape([a + side, b + side, b - side, a - side], colour)

    def wedge(self, r0: float, r1: float, a0: float, a1: float, colour) -> Painter:
        a = np.linspace(a0, a1, 24)
        ring = lambda r, a: np.stack([r * np.cos(a), r * np.sin(a)], 1)
        return self.shape(np.concatenate([ring(r1, a), ring(r0, a[::-1])]), colour)

    def write(self, text: str, x: float, y: float, height: float, colour) -> Painter:
        size = height * SMOOTH / self.scale / 22
        cv2.putText(self.big, text, (self._at((x, y))[0] // 16).tolist(), cv2.FONT_HERSHEY_DUPLEX, size, self._ink(colour), max(1, int(2 * size)), cv2.LINE_8)
        return self

    def done(self) -> np.ndarray:
        return cv2.resize(self.big, (self.n, self.n), interpolation=cv2.INTER_AREA)


def tint(colour, by: float) -> tuple:
    """Lighter for by > 0, darker for by < 0."""
    c = np.array(colour, float)
    return tuple(c + (255 - c) * by if by > 0 else c * (1 + by))


def wheel(look: Look, r: float, scale: float, rng: np.random.Generator) -> np.ndarray:
    """The part on the end of an output shaft."""
    p, colour = Painter(r, scale), PLASTIC[look.output_colour]
    p.disc(0, 0, r, tint(colour, -0.25)).disc(0, 0, 0.93 * r, colour)
    step, start = 2 * np.pi / look.repeats, rng.uniform(0, 2 * np.pi)
    dark = max(colour) < 90
    for k in range(look.repeats):
        a = start + k * step
        if look.output == "spokes":  # what is left between the windows
            gap = min(0.8, 0.35 / 0.55 * 0.35 * look.repeats / 3) * step / 2
            p.wedge(0.3 * r, 0.82 * r, a + gap / 2, a + step - gap / 2, None)
        elif look.output == "holes":
            p.disc(0.58 * r * np.cos(a), 0.58 * r * np.sin(a), min(0.17, 0.4 * np.sin(step / 2)) * r, tint(colour, 0.12 if dark else -0.45))
    p.disc(0, 0, 0.16 * r, tint(colour, -0.4)).disc(0, 0, 0.06 * r, (110, 112, 118))
    spokes = look.output == "spokes"  # a mark has to sit on something
    a = start + step * int(rng.integers(look.repeats)) if spokes else rng.uniform(0, 2 * np.pi)
    _mark(p, "faint" if spokes and look.mark == "print" else look.mark, STICKERS[look.mark_colour], colour, r, a, rng)
    return p.done()


def _mark(p: Painter, mark: str, ink, colour, r: float, a: float, rng) -> None:
    out = rng.uniform(0.55, 0.72) * r
    x, y = out * np.cos(a), out * np.sin(a)
    if mark == "sticker":
        p.disc(x, y, rng.uniform(0.13, 0.2) * r, ink)
    elif mark == "tape":
        p.bar(0.35 * r * np.cos(a), 0.35 * r * np.sin(a), 0.92 * r * np.cos(a), 0.92 * r * np.sin(a), rng.uniform(0.1, 0.2) * r, ink)
    elif mark == "print":
        p.write(str(rng.choice(["TURN", "MK2", "OPEN", "No.7"])), -0.55 * r, 0.42 * r, 0.2 * r, tint(colour, -0.5 if max(colour) > 90 else 0.5))
    elif mark == "faint":  # a scuff and a moulding mark, a few levels away from the plastic around them
        p.bar(x, y, x * 0.7, y * 0.7, 0.05 * r, tint(colour, -0.15 if max(colour) > 90 else 0.12))
        p.disc(0.88 * r * np.cos(a), 0.88 * r * np.sin(a), 0.04 * r, tint(colour, -0.2 if max(colour) > 90 else 0.15))


def crank(look: Look, r: float, scale: float, rng: np.random.Generator) -> np.ndarray:
    """The crank without its knob. It points along +x at angle 0."""
    p, colour = Painter(r, scale), PLASTIC[look.crank_colour]
    if look.crank == "wheel":
        p.disc(0, 0, r, tint(colour, -0.3)).disc(0, 0, 0.92 * r, colour).disc(0, 0, 0.2 * r, tint(colour, -0.4))
    elif look.crank == "pedals":
        teeth = np.linspace(0, 2 * np.pi, 480)
        edge = r * (0.62 + 0.02 * np.sign(np.sin(40 * teeth)))
        p.shape(np.stack([edge * np.cos(teeth), edge * np.sin(teeth)], 1), (92, 94, 98))
        for k in range(5):
            p.wedge(0.25 * r, 0.52 * r, 2 * np.pi * (k + 0.14) / 5, 2 * np.pi * (k + 0.86) / 5, None)
        p.bar(-0.95 * r, 0, 0.95 * r, 0, 0.13 * r, colour).disc(0, 0, 0.13 * r, tint(colour, -0.3))
    else:
        p.shape([(-0.12 * r, -0.13 * r), (-0.12 * r, 0.13 * r), (0.95 * r, 0.09 * r), (0.95 * r, -0.09 * r)], colour)
        p.disc(0, 0, 0.17 * r, tint(colour, -0.35)).disc(0, 0, 0.06 * r, (120, 122, 128))
    if look.crank_mark:
        a = 0.0 if look.crank != "wheel" else rng.uniform(1, 5)
        size = 0.085 if look.crank == "arm" else 0.13
        p.disc(0.55 * r * np.cos(a), 0.55 * r * np.sin(a), size * r, STICKERS["green" if look.mark_colour != "green" else "red"])
    return p.done()


def lever(look: Look, r: float, scale: float) -> np.ndarray:
    """An output that rocks and doesn't go round."""
    p, colour = Painter(r, scale), PLASTIC[look.output_colour]
    p.shape([(-0.2 * r, -0.16 * r), (-0.2 * r, 0.16 * r), (0.92 * r, 0.08 * r), (0.92 * r, -0.08 * r)], colour)
    p.disc(0, 0, 0.22 * r, tint(colour, -0.3)).disc(0.84 * r, 0, 0.14 * r, STICKERS[look.mark_colour])
    return p.done()


def block(look: Look, half: float, scale: float) -> np.ndarray:
    """An output that slides."""
    p, colour = Painter(half * 1.2, scale), PLASTIC[look.output_colour]
    p.shape(half * np.array([(-1, -0.7), (-1, 0.7), (1, 0.7), (1, -0.7)]), tint(colour, -0.2))
    p.shape(half * np.array([(-0.9, -0.6), (-0.9, 0.6), (0.9, 0.6), (0.9, -0.6)]), colour)
    if look.mark != "none":
        p.disc(0.3 * half, 0, 0.3 * half, STICKERS[look.mark_colour])
    return p.done()


def disc(r: float, scale: float, colour) -> np.ndarray:
    return Painter(r, scale).disc(0, 0, r, colour).disc(-0.25 * r, 0.25 * r, 0.45 * r, tint(colour, 0.12)).done()


def hand(r: float, scale: float, rng: np.random.Generator) -> np.ndarray:
    """Finger and thumb on the knob, and an arm coming in from the lower right. r is the width of the grip."""
    skin = tuple(np.array([(224, 172, 140), (198, 140, 104), (141, 92, 64), (92, 60, 44), (238, 196, 170)][int(rng.integers(5))], float))
    p = Painter(9 * r, scale)
    p.shape([(1.2 * r, 0.6 * r), (12 * r, -5 * r), (9 * r, -12 * r), (0.2 * r, -1.6 * r)], tint(skin, -0.12))
    p.disc(1.6 * r, -1.0 * r, 1.7 * r, skin)
    for x, y, w in ((0.0, 0.55, 0.42), (0.2, -0.5, 0.48), (0.75, 0.75, 0.42)):
        p.bar(x * r - 0.5 * r, y * r + 0.2 * r, 1.8 * r, -0.6 * r + 0.4 * y * r, 2 * w * r, tint(skin, 0.04)).disc(x * r - 0.5 * r, y * r + 0.2 * r, w * r, tint(skin, 0.04))
    return p.done()


def sheen(r: float, scale: float, strength: float, lamp: float) -> np.ndarray:
    """A soft streak of reflected light, as an RGBA picture to lay over a part without turning it."""
    n = 2 * int(np.ceil(r / scale)) + 4
    x = (np.arange(n) - (n - 1) / 2) * scale / r
    u, v = np.meshgrid(x, -x)
    along = u * np.cos(lamp) + v * np.sin(lamp)
    glow = np.exp(-((along - 0.25) / 0.28) ** 2) * strength * np.clip((0.95 - np.hypot(u, v)) / 0.06, 0, 1)
    return np.repeat((255 * glow).astype(np.uint8)[..., None], 4, axis=2)


def shadow(picture: np.ndarray, scale: float, softness: float, dark: float) -> np.ndarray:
    """The outline of a picture as a soft shadow. Comes back larger by the softness on every side."""
    pad = int(np.ceil(2.5 * softness / scale)) + 1
    alpha = cv2.copyMakeBorder(picture[:, :, 3], pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=0)
    out = np.zeros((*alpha.shape, 4), np.uint8)
    out[:, :, 3] = (cv2.GaussianBlur(alpha, (0, 0), softness / scale) * dark).astype(np.uint8)
    return out


def side(picture: np.ndarray) -> np.ndarray:
    """The same outline in shade, for the thickness of a part seen at an angle."""
    out = picture.copy()
    out[:, :, :3] = (out[:, :, 3:4] * 0.22).astype(np.uint8)
    return out


def table(kind: str, n: int, rng: np.random.Generator) -> np.ndarray:
    """An opaque square picture of what the machine stands in front of."""
    noise = sum(cv2.resize(rng.standard_normal((k, k)).astype(np.float32), (n, n), interpolation=cv2.INTER_CUBIC) / i
                for i, k in enumerate((6, 14, 40, 110), 1))
    base = np.array({"wood": (166, 124, 82), "cloth": (120, 128, 140), "plain": (190, 186, 178), "check": (150, 142, 134)}[kind], np.float32)
    base = base * rng.uniform(0.6, 1.15)
    level = 5 * noise
    if kind == "wood":
        grain = cv2.resize(rng.standard_normal((n // 6, 5)).astype(np.float32), (n, n), interpolation=cv2.INTER_LINEAR)
        level = level + 11 * grain
    elif kind == "cloth":
        level = level + 9 * rng.standard_normal((n, n)).astype(np.float32)
    elif kind == "check":
        cell = n // 28
        i, j = np.indices((n, n)) // cell
        level = level + 26 * ((i + j) % 2 - 0.5)
    picture = np.clip(base + level[..., None], 0, 255).astype(np.uint8)
    return np.dstack([picture, np.full((n, n), 255, np.uint8)])


def case(look: Look, half: np.ndarray, round_: bool, scale: float, rng: np.random.Generator) -> np.ndarray:
    """The front of the machine's housing."""
    reach = float(max(half))
    p, colour = Painter(reach, scale), PLASTIC[look.case_colour]
    if round_:
        p.disc(0, 0, reach, tint(colour, -0.15)).disc(0, 0, 0.96 * reach, colour)
    else:
        a, b = half
        corner = 0.12 * min(a, b)
        for shrink, ink in ((0.0, tint(colour, -0.2)), (0.02 * min(a, b), colour)):
            x, y = a - shrink, b - shrink
            p.shape([(-x + corner, -y), (x - corner, -y), (x, -y + corner), (x, y - corner), (x - corner, y), (-x + corner, y), (-x, y - corner), (-x, -y + corner)], ink)
        for i, j in ((-1, -1), (-1, 1), (1, -1), (1, 1)):
            p.disc(i * (a - 0.75 * corner), j * (b - 0.75 * corner), 0.2 * corner, tint(colour, -0.5))
    if rng.random() < 0.5:
        p.write(str(rng.choice(["ACME", "SPIN", "HAND CRANK", "GEARBOX"])), -0.4 * half[0], -0.9 * half[1], 0.07 * reach, tint(colour, -0.35 if max(colour) > 90 else 0.35))
    picture = p.done()
    speckle = rng.normal(0, 2.0, picture.shape[:2])[..., None] * (picture[:, :, 3:4] > 0)
    picture[:, :, :3] = np.clip(picture[:, :, :3] + speckle, 0, picture[:, :, 3:4]).astype(np.uint8)
    return picture
