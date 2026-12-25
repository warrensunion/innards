"""What a mechanism is: shafts, and the couplings that tie their motion together.

Angles are radians, positive counterclockwise seen from the front of the case (looking along -z).
Lengths are metres. A "hidden" shaft is one that no clip ever shows.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, replace
from typing import Literal

import numpy as np

GROUND = "ground"

MeshKind = Literal["external", "internal", "crown", "crown_reversed", "worm", "chain", "belt", "friction"]
LinkageKind = Literal["crank_slider", "four_bar"]

# Direction of shaft b relative to shaft a. For crown and worm meshes the shafts aren't parallel, so the sign is a
# convention: positive a (seen from the front) turns b positive about its own axis. A shaft lying between two crown wheels
# turns them the same way if they touch it from opposite sides, which is two "crown" meshes. If both are on one side they
# turn opposite ways, and the second is "crown_reversed".
_SIGN = {"external": -1, "internal": 1, "crown": 1, "crown_reversed": -1, "worm": 1, "chain": 1, "belt": 1, "friction": -1}
_SMOOTH = ("belt", "friction")  # no teeth, so no tone, any size, and they can slip


@dataclass(frozen=True)
class Shaft:
    name: str
    visible: bool
    position: tuple[float, float] | None = None  # centre in the case plane, None when unknown
    axis: tuple[float, float, float] = (0.0, 0.0, 1.0)


@dataclass(frozen=True)
class Mesh:
    """Two toothed wheels (or a chain or belt) coupling shaft a to shaft b.

    teeth_a turns of b happen for every teeth_b turns of a. For a worm, teeth_a is the number of starts. For a belt
    or friction drive the "teeth" are wheel sizes in any common unit, whole or not, and there is no mesh tone.
    """

    a: str
    b: str
    teeth_a: float
    teeth_b: float
    kind: MeshKind = "external"
    backlash: float = 0.0  # free play in radians, measured at shaft a with b held still
    crossed: bool = False  # a belt laid in a figure of eight, so b turns the other way
    slip: float = 0.0  # the share of its turning that b loses. Teeth can't slip

    def __post_init__(self) -> None:
        sizes = self.teeth_a, self.teeth_b
        if not all(0 < n < float("inf") for n in sizes) or not 0 <= self.slip < 1:
            raise ValueError(f"{self} needs sizes above 0 and a slip from 0 up to 1")
        if self.kind not in _SMOOTH and (self.slip or any(n != int(n) for n in sizes)):
            raise ValueError(f"{self} has teeth, so their numbers are whole and it can't slip")
        if self.crossed and self.kind != "belt":
            raise ValueError(f"{self} isn't a belt, so it can't be crossed")

    @property
    def ratio(self) -> float:
        """Speed of b divided by speed of a, with its sign."""
        way = -_SIGN[self.kind] if self.crossed else _SIGN[self.kind]
        return way * self.teeth_a / self.teeth_b * (1 - self.slip)


@dataclass(frozen=True)
class Planetary:
    """sun, ring and carrier are shaft names, or GROUND for the member that is fixed to the case."""

    sun: str
    ring: str
    carrier: str
    teeth_sun: int
    teeth_ring: int
    planets: int = 3
    backlash: float = 0.0  # radians at the sun with the other two members held

    @property
    def teeth_planet(self) -> int:
        return (self.teeth_ring - self.teeth_sun) // 2


@dataclass(frozen=True)
class Linkage:
    """A loop whose ratio changes through the turn.

    crank_slider: lengths = (crank, rod, offset); b is a position in metres along the slide.
    four_bar: lengths = (ground, input, coupler, output); b is the output link's angle.
    """

    a: str
    b: str
    lengths: tuple[float, ...]
    kind: LinkageKind = "crank_slider"
    phase: float = 0.0  # where the input link points when shaft a reads 0: radians, counterclockwise from +x
    branch: Literal[-1, 1] = -1  # four_bar only: which of the two ways the same four links go together

    def __post_init__(self) -> None:
        if self.branch not in (-1, 1):
            raise ValueError(f"branch is -1 or 1, not {self.branch}")


@dataclass(frozen=True)
class Clutch:
    """One-way drive, as in a salad spinner: a carries b along when it turns in `direction`, and b coasts otherwise."""

    a: str
    b: str
    direction: int = 1


Coupling = Mesh | Planetary | Linkage | Clutch


@dataclass(frozen=True)
class Dynamics:
    """The whole train lumped at the input shaft, which is all that outside evidence can fix.

    Friction is stored divided by inertia, because coasting only ever shows that ratio. Torques follow once a hung
    weight gives the inertia.
    """

    viscous: float | None = None  # 1/s
    coulomb: float | None = None  # rad/s^2
    inertia: float | None = None  # kg m^2


@dataclass(frozen=True)
class Mechanism:
    shafts: tuple[Shaft, ...]
    couplings: tuple[Coupling, ...]
    input: str = "crank"
    module: float | None = None  # gear module in metres (pitch diameter / teeth), None when unknown
    dynamics: Dynamics = Dynamics()

    def __post_init__(self) -> None:
        names = [s.name for s in self.shafts]
        if len(set(names)) != len(names):
            raise ValueError(f"shaft names repeat: {names}")
        known = set(names) | {GROUND}
        for c in self.couplings:
            for name in _members(c):
                if name not in known:
                    raise ValueError(f"{c} refers to unknown shaft {name!r}")
        if self.input not in names:
            raise ValueError(f"input shaft {self.input!r} is not in {names}")

    def shaft(self, name: str) -> Shaft:
        return next(s for s in self.shafts if s.name == name)

    @property
    def hidden(self) -> tuple[str, ...]:
        return tuple(s.name for s in self.shafts if not s.visible)

    def motion(self, input_angle: np.ndarray | float) -> dict[str, np.ndarray]:
        """Angle of every shaft for the given input angle, ignoring backlash. All angles are 0 when the input is 0
        (linkage outputs keep their true geometric value)."""
        angles, stuck = _turn(self.couplings, {self.input: np.asarray(input_angle, float)})
        if stuck:
            raise ValueError(f"the input does not determine the motion of {stuck}")
        return angles

    def speeds(self) -> dict[str, float]:
        """Turns of each shaft per turn of the input, signed. Only for mechanisms with constant ratios; clutches engaged."""
        if any(isinstance(c, Linkage) for c in self.couplings):
            raise ValueError("a linkage has no constant speed ratio; use motion()")
        return self.steady()

    def steady(self) -> dict[str, float]:
        """speeds(), without the shafts that a linkage moves, because they have no constant one."""
        locked = [Mesh(c.a, c.b, 1, 1, "belt") if isinstance(c, Clutch) else c for c in self.couplings if not isinstance(c, Linkage)]
        angles, stuck = _turn(locked, {self.input: np.asarray(1.0)})
        if stuck and len(locked) == len(self.couplings):
            raise ValueError(f"the input does not determine the motion of {stuck}")
        return {k: float(v) for k, v in angles.items()}

    def mesh_orders(self) -> list[tuple[int, float]]:
        """(coupling index, tooth contacts per input turn) for every coupling that makes a mesh tone. Teeth that a linkage
        moves have none, because they speed up and slow down through the turn.

        The tone's frequency in Hz is this order times the input speed in turns per second.
        For a planetary set this is how often teeth meet. A still phone hears lines beside it, at multiples of the number
        of planets.
        """
        speed = self.steady() | {GROUND: 0.0}
        orders = []
        for i, c in enumerate(self.couplings):
            if not all(name in speed for name in _members(c)):
                continue
            if isinstance(c, Mesh) and c.kind not in _SMOOTH:
                orders.append((i, abs(speed[c.a]) * c.teeth_a))
            elif isinstance(c, Planetary):
                orders.append((i, abs(speed[c.sun] - speed[c.carrier]) * c.teeth_sun))
        return orders

    def to_json(self) -> dict:
        out = asdict(self)
        for raw, c in zip(out["couplings"], self.couplings):
            raw["type"] = type(c).__name__.lower()
        return out

    @staticmethod
    def from_json(raw: dict | str) -> Mechanism:
        raw = dict(json.loads(raw) if isinstance(raw, str) else raw)
        kinds = {"mesh": Mesh, "planetary": Planetary, "linkage": Linkage, "clutch": Clutch}
        shafts = tuple(
            Shaft(**{**s, "position": _tuple(s.get("position")), "axis": _tuple(s.get("axis", (0, 0, 1)))})
            for s in raw.pop("shafts")
        )
        couplings = []
        for c in raw.pop("couplings"):
            c = dict(c)
            cls = kinds[c.pop("type")]
            if "lengths" in c:
                c["lengths"] = tuple(c["lengths"])
            couplings.append(cls(**c))
        dynamics = Dynamics(**raw.pop("dynamics", {}))
        return Mechanism(shafts=shafts, couplings=tuple(couplings), dynamics=dynamics, **raw)


def _tuple(v):
    return None if v is None else tuple(v)


def _members(c: Coupling) -> tuple[str, ...]:
    return (c.sun, c.ring, c.carrier) if isinstance(c, Planetary) else (c.a, c.b)


def _turn(couplings, angles: dict[str, np.ndarray]) -> tuple[dict[str, np.ndarray], list[Coupling]]:
    """Every angle that follows from the given ones, and the couplings that don't settle theirs."""
    angles = angles | {GROUND: np.zeros_like(next(iter(angles.values())))}
    waiting = list(couplings)
    while waiting:
        left = [c for c in waiting if not _propagate(c, angles)]
        if len(left) == len(waiting):
            break
        waiting = left
    del angles[GROUND]
    return angles, waiting


def _propagate(c: Coupling, angles: dict[str, np.ndarray]) -> bool:
    """Fill in the shafts this coupling determines. False if it can't be used yet."""
    if isinstance(c, Planetary):
        s, r = c.teeth_sun, c.teeth_ring
        weights = {c.sun: s, c.ring: r, c.carrier: -(s + r)}  # sum of weight x angle is zero
        unknown = [n for n in weights if n not in angles]
        if len(unknown) > 1:
            return False
        if unknown:
            u = unknown[0]
            angles[u] = -sum(w * angles[n] for n, w in weights.items() if n != u) / weights[u]
        return True
    if c.a not in angles and c.b not in angles:
        return False
    if isinstance(c, Mesh):
        if c.b not in angles:
            angles[c.b] = angles[c.a] * c.ratio
        elif c.a not in angles:
            angles[c.a] = angles[c.b] / c.ratio
        return True
    if c.a not in angles:
        return False  # neither a clutch nor a linkage can be run backwards
    if c.b not in angles and isinstance(c, Clutch):
        a = np.atleast_1d(angles[c.a])
        driven = c.direction * np.maximum(np.diff(a, prepend=a[0]) * c.direction, 0)
        angles[c.b] = (a[0] + np.cumsum(driven)).reshape(np.shape(angles[c.a]))  # no coasting: b stops when a does
    elif c.b not in angles:
        angles[c.b] = _linkage(c, angles[c.a] + c.phase)
    return True


def _linkage(c: Linkage, theta: np.ndarray) -> np.ndarray:
    if c.kind == "crank_slider":
        r, rod, offset = c.lengths
        along = rod**2 - (r * np.sin(theta) - offset) ** 2
        if np.any(along < 0):
            raise ValueError(f"the crank-slider {c.lengths} can't go all the way round, because its rod is too short")
        return r * np.cos(theta) + np.sqrt(along)
    ground, inp, coupler, out = c.lengths
    x, y = inp * np.cos(theta) - ground, inp * np.sin(theta)  # from the output pivot to the input pin
    d = np.hypot(x, y)
    cos_gap = (out**2 + d**2 - coupler**2) / (2 * out * d)
    if np.any(np.abs(cos_gap) > 1):
        raise ValueError(f"the four-bar {c.lengths} can't close at every input angle")
    # Counted from 0 to a whole turn, this angle never jumps as long as the input link is shorter than the ground link.
    pin = np.atleast_1d(np.arctan2(y, x)) % (2 * np.pi)
    return np.unwrap(pin + c.branch * np.atleast_1d(np.arccos(cos_gap))).reshape(np.shape(theta))

