"""When and how hard teeth, rollers and pawls hit, worked out from the angle of every shaft.

Everything is placed by angle. Wherever teeth meet one after another there is a count of teeth passed, and a contact
happens each time that count reaches a whole number, at its exact moment between two time steps. Strengths are against an
even tooth at 100 teeth a second, and grow with speed.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import cached_property

import numpy as np
from scipy.ndimage import gaussian_filter1d

from ..mechanism import GROUND, Clutch, Mechanism, Mesh, Planetary
from ..shot import Recording
from .voice import Voice, stream

SLOWEST = 1.0  # teeth a second; anything slower is taken to make no sound
TURN = 2 * np.pi


@dataclass(frozen=True)
class Hits:
    t: np.ndarray
    size: np.ndarray  # force x time, 1 for an even tooth at 100 teeth a second
    speed: np.ndarray  # teeth a second, which decides how short the hit is


@dataclass(frozen=True)
class Hum:
    """A smooth tone that follows a count at each time step."""

    count: np.ndarray
    level: np.ndarray  # rms, against 100 even teeth a second
    harmonics: np.ndarray
    phases: np.ndarray


@dataclass
class Source:
    """All the sound one coupling makes. It reaches the case at one place."""

    hits: list[Hits] = field(default_factory=list)
    hums: list[Hum] = field(default_factory=list)


@dataclass(frozen=True)
class Wheel:
    strength: np.ndarray  # of each tooth
    error: np.ndarray  # how early each tooth comes, in teeth
    runs_out: float  # in teeth
    towards: float  # the angle at which it does


class Contacts:
    def __init__(self, m: Mechanism, t: np.ndarray, angles: dict[str, np.ndarray], rec: Recording, voice: Voice, seed: int, machine: int):
        self.m, self.t, self.rec, self.voice, self.seed, self.machine = m, np.asarray(t, float), rec, voice, seed, machine
        self.step = float(t[-1] - t[0]) / (len(t) - 1)
        # Every shaft reads 0 when the clip starts, but nobody starts at the same tooth each time.
        turned = m.motion(TURN * stream(seed, "start").uniform(0, 1000))
        rest = m.motion(0.0)
        self.angles = {k: np.asarray(angles[k], float) + float(turned[k] - rest[k]) for k in turned}
        self.angles[GROUND] = np.zeros(len(t))
        self.wheels: dict[tuple, Wheel] = {}
        self.shapes: dict[tuple, tuple] = {}
        self.first_rate: np.ndarray | None = None  # teeth a second at the first place where teeth meet

    def sources(self) -> list[Source]:
        """One for each coupling, empty for the silent ones: belts, friction wheels and linkages."""
        out, first = [], True
        for i, c in enumerate(self.m.couplings):
            source = Source()
            if isinstance(c, Planetary):
                self._planetary(source, i, c)
            elif isinstance(c, Clutch):
                self._clutch(source, i, c)
            elif isinstance(c, Mesh) and c.kind == "chain":
                self._chain(source, i, c, first)
            elif isinstance(c, Mesh) and c.kind not in ("belt", "friction"):
                self._gears(source, i, c, first)
            first &= not source.hits
            out.append(source)
        return out

    def usual_tone(self) -> float:
        """Teeth a second at the first mesh, most of the time that it turns."""
        turning = self.first_rate[self.first_rate > SLOWEST] if self.first_rate is not None else []
        return float(np.median(turning)) if len(turning) else 100.0

    # What each coupling does

    def _gears(self, source: Source, i: int, c: Mesh, first: bool) -> None:
        a, b = self._wheel(c.a, c.teeth_a), self._wheel(c.b, c.teeth_b)
        way = self._way(c)
        n = c.teeth_a * self.angles[c.a] / TURN + self._start(i) + self._off_centre(a, c.a, way) + self._off_centre(b, c.b, way + np.pi)
        play = c.backlash * c.teeth_a / TURN
        size = self.voice.worm if c.kind == "worm" else 1.0
        cut = self._machining(source, i, c) if first and self.voice.machining else None
        self._teeth(source, (i,), n, (a, b), size, play, cut, order=int(np.sign(c.ratio)))
        self._closing(source, c.teeth_a * (self.angles[c.a] - self.angles[c.b] / c.ratio) / TURN, play)

    def _chain(self, source: Source, i: int, c: Mesh, first: bool) -> None:
        """A roller lands on each sprocket for every tooth, and the same links come round again."""
        links = max(self.voice.links, round(c.teeth_a + c.teeth_b) // 2 + 10)
        rng = stream(self.machine, "links", i)
        chain = Wheel(np.maximum(1 + self.voice.link_spread * rng.standard_normal(links), 0), np.zeros(links), 0.0, 0.0)
        play = c.backlash * c.teeth_a / TURN
        for end, (shaft, teeth) in enumerate(((c.a, c.teeth_a), (c.b, c.teeth_b))):
            wheel = self._wheel(shaft, teeth)
            n = teeth * self.angles[shaft] / TURN + self._start(i, end) + self._off_centre(wheel, shaft)
            cut = self._machining(source, i, c) if first and self.voice.machining and end == 0 else None
            self._teeth(source, (i, end), n, (wheel, chain), 1.0, play, cut)
        self._closing(source, c.teeth_a * (self.angles[c.a] - self.angles[c.b] / c.ratio) / TURN, play)

    def _planetary(self, source: Source, i: int, c: Planetary) -> None:
        """Each planet meets the sun and the ring, and passes the phone once per turn of the carrier."""
        sun, ring, carrier = (self.angles[k] for k in (c.sun, c.ring, c.carrier))
        phone = stream(self.seed, "phone", i).uniform(0, TURN)
        play = c.backlash * c.teeth_sun / TURN
        start = {name: self._start(i, name) for name in (c.sun, c.ring)}
        for p in range(c.planets):
            seat = TURN * p / c.planets
            planet = self._wheel(f"planet {i} {p}", c.teeth_planet)
            near = np.exp(self.voice.planet_window * (np.cos(carrier + seat - phone) - 1))
            for name, other, teeth, order in ((c.sun, sun, c.teeth_sun, 1), (c.ring, ring, c.teeth_ring, -1)):
                wheel = self._wheel(name, teeth)
                n = teeth * (carrier + seat - other) / TURN + start[name] + self._off_centre(wheel, name, carrier + seat)
                self._teeth(source, (i, p, name), n, (wheel, planet), near, play / 2, order=order)
        share = c.teeth_ring / c.teeth_sun
        self._closing(source, c.teeth_sun * (sun + share * ring - (1 + share) * carrier) / TURN, play)

    def _clutch(self, source: Source, i: int, c: Clutch) -> None:
        """Pawls click while b runs ahead of a, and knock when a catches up."""
        teeth = self.voice.ratchet
        if not teeth:
            return
        ahead = teeth * c.direction * (self.angles[c.b] - self.angles[c.a]) / TURN + self._start(i)
        speed = np.gradient(ahead, self.step)
        t, k, v = self._crossings(ahead, speed)
        keep = v > SLOWEST
        size = self.voice.click * self._each_time((i, "click"), int(keep.sum()))
        source.hits.append(Hits(t[keep], size, np.full(len(size), 100.0)))
        free = speed > SLOWEST
        caught = np.flatnonzero(free[:-1] & ~free[1:])
        # A pawl is never right at a tooth when a catches up. It falls back by what is left over, and speeds up as it does.
        left = ahead[caught] % 1
        before = np.maximum(caught - round(0.02 / self.step), 0)
        slowing = np.maximum(speed[before] - speed[caught], 0) / 0.02
        v = np.sqrt(2 * slowing * left)
        source.hits.append(Hits(self.t[caught], self.voice.clunk * v / 100, np.maximum(v, SLOWEST)))

    # What teeth do

    def _teeth(self, source: Source, name: tuple, n: np.ndarray, wheels: tuple[Wheel, Wheel], loud, play: float, cut=None, order: int = 1) -> None:
        """Knocks, rattle and hum of teeth that meet one after another. `loud` is a number, or one for each time step.
        `order` is -1 when the second wheel's teeth come round the other way."""
        v, speed = self.voice, np.gradient(n, self.step)
        if self.first_rate is None:
            self.first_rate = np.abs(speed)
        loud = np.broadcast_to(np.asarray(loud, float), n.shape)
        shift = stream(self.machine, "which teeth meet", name).integers(0, 10_000)
        one, two = wheels
        even = [len(w.strength) % 2 == 0 for w in wheels]
        parts = [(0.0, 1.0)] + ([(v.second_at, v.second)] if v.second > 0 else [])
        for part, (late, strength) in enumerate(parts):
            t, k, rate = self._crossings(n - late, speed)
            keep = np.abs(rate) >= SLOWEST
            t, k, rate = t[keep], k[keep], rate[keep]
            on = k % len(one.strength), (order * k + shift) % len(two.strength)
            size = strength * one.strength[on[0]] * two.strength[on[1]] * np.abs(rate) / 100
            if v.alternation and any(even):
                size *= 1 + v.alternation * (1 - 2 * ((on[0] if even[0] else on[1]) % 2))
            size *= np.interp(t, self.t, loud) * self._each_time((name, part), len(t))
            if cut is not None:
                size *= 1 + 0.3 * np.cos(TURN * np.interp(t, self.t, cut))
            t = t - (one.error[on[0]] - two.error[on[1]]) / rate
            source.hits.append(Hits(t, size, np.abs(rate)))
            source.hits.append(self._rattle((name, part), t, size, np.abs(rate), play))
        source.hums.append(Hum(n, 10 ** (v.hum_db / 20) * loud * np.abs(speed) / 100, *self._shape(name[0], name[-1])))

    def _shape(self, *name) -> tuple[np.ndarray, np.ndarray]:
        """Of one kind of mesh's hum: its harmonics and their phases. Tooth shape decides them, so every planet has the same."""
        if name not in self.shapes:
            rng = stream(self.machine, "hum", *name)
            harmonics = rng.uniform(0.3, 1.0, 3) / (1, 2, 3)  # GUESS
            self.shapes[name] = harmonics / np.sqrt(np.sum(harmonics**2) / 2), rng.uniform(0, TURN, 3)
        return self.shapes[name]

    def _rattle(self, name: tuple, t: np.ndarray, size: np.ndarray, rate: np.ndarray, play: float) -> Hits:
        """While hardly anything holds the teeth together, some of them bounce across the play and hit again."""
        rng = stream(self.seed, "rattle", name)
        chance = np.interp(t, self.t, self._loose) if play > 0 else np.zeros(len(t))
        some = rng.random(len(t)) < chance
        late = rng.uniform(0, 1, len(t)) * play / np.maximum(rate, SLOWEST)
        return Hits((t + late)[some], self.voice.rattle * size[some], rate[some])

    @cached_property
    def _loose(self) -> np.ndarray:
        """How likely teeth are to part. The load on them is what friction takes and what speeding up takes, felt at the
        input and against friction alone: 1 at a steady speed, 0 while coasting."""
        d = self.m.dynamics
        coulomb, viscous = d.coulomb if d.coulomb is not None else 2.4, d.viscous if d.viscous is not None else 0.32  # GUESS
        speed = gaussian_filter1d(np.gradient(self.angles[self.m.input], self.step), 0.01 / self.step, mode="nearest")
        pull = np.gradient(speed, self.step) * np.sign(speed)
        load = 1 + pull / (coulomb + viscous * np.abs(speed) + 1e-9)
        return np.clip(1 - load / self.voice.rattle_below, 0, 1)

    def _closing(self, source: Source, gap: np.ndarray, play: float) -> None:
        """The knock when play is taken up: teeth cross the gap at some speed and stop."""
        if play <= 0:
            return
        speed = np.abs(np.diff(gap, append=gap[-1])) / self.step
        moving = speed > SLOWEST / 2
        ends = np.flatnonzero(moving[:-1] & ~moving[1:])
        hard = np.max([speed[np.maximum(ends - j, 0)] for j in range(3)], axis=0) if len(ends) else np.empty(0)
        source.hits.append(Hits(self.t[ends], self.voice.clunk * hard / 100, np.maximum(hard, SLOWEST)))

    def _machining(self, source: Source, i: int, c: Mesh) -> np.ndarray:
        """A tone that belongs to the machine that cut the gear and not to the gear's own teeth."""
        v = self.voice
        count = v.machining * self.angles[c.a] / TURN + stream(self.machine, "cut", i).uniform()
        rate = np.abs(np.gradient(c.teeth_a * self.angles[c.a] / TURN, self.step))
        source.hums.append(Hum(count, 10 ** (v.machining_db / 20) * rate / 100, np.array([np.sqrt(2)]), np.zeros(1)))
        return count

    # What each tooth is

    def _wheel(self, shaft: str, teeth: int) -> Wheel:
        """The same shaft and tooth count is the same gear, so an idler keeps its teeth in both its meshes."""
        teeth = round(teeth)  # a count may come as 30.0, because belts have sizes that aren't whole
        if (shaft, teeth) not in self.wheels:
            rng = stream(self.machine, "teeth", shaft, teeth)
            strength = np.maximum(1 + self.rec.unevenness * rng.standard_normal(teeth), 0)
            error = rng.standard_normal(teeth)
            error *= self.voice.spacing / np.abs(error).max()
            self.wheels[shaft, teeth] = Wheel(strength, error, self.voice.eccentric, rng.uniform(0, TURN))
        return self.wheels[shaft, teeth]

    def _way(self, c: Mesh) -> float:
        """The direction from shaft a to shaft b, because a gear that is off centre is early on one side and late on the other."""
        a, b = self.m.shaft(c.a).position, self.m.shaft(c.b).position
        return 0.0 if a is None or b is None else float(np.arctan2(b[1] - a[1], b[0] - a[0]))

    def _off_centre(self, wheel: Wheel, shaft: str, seen_from: np.ndarray | float = 0.0) -> np.ndarray:
        return wheel.runs_out * np.sin(self.angles[shaft] - seen_from - wheel.towards)

    def _start(self, *name) -> float:
        return float(stream(self.machine, "start", name).uniform())

    def _each_time(self, name: tuple, count: int) -> np.ndarray:
        return np.maximum(1 + self.voice.every_hit * stream(self.seed, "every hit", name).standard_normal(count), 0)

    def _crossings(self, n: np.ndarray, speed: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """When a count reaches each whole number, which number that is, and how fast it was going, with its sign."""
        whole = np.floor(n)
        moved = np.diff(whole).astype(int)
        steps = np.flatnonzero(moved)
        times = np.abs(moved[steps])
        i = np.repeat(steps, times)
        nth = np.arange(len(i)) - np.repeat(np.cumsum(times) - times, times)
        k = np.where(moved[i] > 0, whole[i] + 1 + nth, whole[i] - nth)
        part = (k - n[i]) / (n[i + 1] - n[i])
        return self.t[i] + part * self.step, k.astype(int), speed[i] + part * (speed[i + 1] - speed[i])
