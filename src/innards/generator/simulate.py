"""Move a mechanism the way a hand, a weight or its own momentum would.

Every shaft has its own inertia and friction, and every coupling is an exact constraint solved together with the others
at each step, so nothing stretches and nothing can blow up. Play is a gap that opens and closes. MuJoCo isn't used: its
constraints are springs, and the twin that gets scored on these clips is built with it, so the two would share faults.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np

from ..mechanism import GROUND, Clutch, Dynamics, Linkage, Mechanism, Mesh, Planetary, Shaft
from ..shot import Shot

STEP = 0.0005
TAIL = 0.05  # simulated past the end, because the last frame's bottom rows are read after its first
CREEP = 1e-4  # rad/s; friction holds a shaft this still when nothing overcomes it
GRAVITY = 9.81
WEIGHTS = 0.002, 0.005, 0.01, 0.02, 0.05, 0.1, 0.2, 0.5  # kg, a set of ordinary ones
TABLE = 8192  # points per turn in a linkage's motion table


@dataclass(frozen=True)
class Run:
    mechanism: Mechanism  # with every number the simulation used
    shot: Shot
    t: np.ndarray
    angles: dict[str, np.ndarray]
    inertia: dict[str, float]  # of each shaft about itself; kg for a slide
    viscous: dict[str, float]  # N m s
    coulomb: dict[str, float]  # N m
    play: float  # all the play added up at the input, radians
    driven: Dynamics  # felt at the input while it drives. `mechanism.dynamics` leaves out what a clutch lets run on alone
    released: float | None = None  # when the hand, or the weight, was let go
    landed: float | None = None  # when the weight reached the floor
    weight: tuple[float, float] | None = None  # kg, m


def rates(m: Mechanism) -> dict[str, float]:
    """Speed of each shaft per unit of input speed. A linkage's changes through the turn, so it gets the rms."""
    way = driving_way(m)
    x = way * np.linspace(0, 40 * np.pi, 40_001)
    out = {}
    for name, angle in m.motion(x).items():
        slope = np.diff(angle) / np.diff(x)
        out[name] = float(np.sign(slope.mean() or 1) * np.sqrt(np.mean(slope**2)))
    return out


def driving_way(m: Mechanism) -> int:
    """The direction the input has to turn for every clutch to carry. 1 when there is no clutch."""
    for way in (1, -1):
        moved = m.motion(way * np.linspace(0, 1, 11))
        if all(abs(moved[c.b][-1] - moved[c.b][0]) > 0 for c in m.couplings if isinstance(c, Clutch)):
            return way
    raise ValueError("the clutches point in opposite directions, so no way of turning the input drives them all")


def total_play(m: Mechanism) -> float:
    """How far the input can turn with the output held, in radians. The gaps of a train close one after another."""
    rate, total = rates(m), 0.0
    for c in m.couplings:
        if isinstance(c, Planetary):  # play is stated at the sun, so the other members count by their share of a sun's turn
            name, share = next((n, w) for n, w in _planet_shares(c) if n != GROUND)
            total += c.backlash / abs(share * rate[name])
        elif isinstance(c, Mesh):
            total += c.backlash / abs(rate[c.a])
    return total


def _planet_shares(c: Planetary) -> tuple[tuple[str, float], ...]:
    """The set's equation is that these times the angles of the members add up to zero."""
    ring = c.teeth_ring / c.teeth_sun
    return (c.sun, 1.0), (c.ring, ring), (c.carrier, -1.0 - ring)


def fill_dynamics(m: Mechanism, rng: np.random.Generator) -> Mechanism:
    """Give a machine the friction and inertia it doesn't state. A hand-sized plastic one runs on for 1 to 5 seconds."""
    d, draw = m.dynamics, lambda low, high: float(np.exp(rng.uniform(np.log(low), np.log(high))))
    drawn = Dynamics(draw(0.1, 1.0), draw(1.0, 6.0), draw(5e-5, 2e-3))
    kept = {k: getattr(d, k) if getattr(d, k) is not None else getattr(drawn, k) for k in ("viscous", "coulomb", "inertia")}
    return replace(m, dynamics=Dynamics(**kept))


def simulate(m: Mechanism, shot: Shot = Shot(), seed: int = 0, machine_seed: int | None = None) -> Run:
    """`seed` decides how the machine is handled. `machine_seed`, or `seed` without one, decides what it doesn't state."""
    rng = np.random.default_rng(seed if machine_seed is None else machine_seed)
    m = fill_dynamics(m, rng)
    names = [s.name for s in m.shafts]
    crank, rate = names.index(m.input), rates(m)
    d, play = m.dynamics, total_play(m)
    inertia, viscous, coulomb = _spread(m, names, rate, rng)
    if machine_seed is not None:
        rng = np.random.default_rng([seed, 1])  # 1, in case the two seeds are the same
    rows = [_Row(c, names, rng) for c in m.couplings]
    n = int(round((shot.seconds + TAIL) / STEP)) + 1
    t = np.arange(n) * STEP
    r = np.abs([rate[k] for k in names])
    whole = float(inertia @ r**2)  # what a hand has to move, with every clutch carrying
    driven = Dynamics(float(viscous @ r**2) / whole, float(coulomb @ r) / whole, whole)
    act = _action(m, driven, shot, play, rng)

    q = np.array([_start(m, name) for name in names])
    v = np.zeros(len(names))
    creep = CREEP * np.minimum(1.0, np.abs([rate[k] for k in names]) if any(isinstance(c, Linkage) for c in m.couplings) else 1.0)
    log = np.empty((n, len(names)))
    for r in rows:
        r.settle(q)
    J = np.stack([r.slope(q) for r in rows])
    moving = [k for k, r in enumerate(rows) if isinstance(r.coupling, Linkage)]
    gap0 = np.array([r.offset for r in rows])
    half = np.array([r.half for r in rows])
    state = np.array([r.state for r in rows])
    fixed = np.array([r.fixed for r in rows])
    one_way = np.array([isinstance(r.coupling, Clutch) for r in rows])
    slack = np.abs(J).max(axis=1) * 1e-9
    held = names.index("output") if shot.action == "hold_output" and "output" in names else None
    if held is not None:
        slides = any(isinstance(c, Linkage) and c.b == "output" for c in m.couplings)
        yields = act.give * (abs(rate["output"]) if slides else 1.0)
        grip, rest = act.strength / abs(rate["output"]) / yields, q[held]  # N m per radian of the output, or N per metre
    for i in range(n):
        log[i] = q
        now = t[i]
        push, stiff = act.torque(now, q[crank], v[crank])  # torque = push - stiff x new speed
        weight = act.mass(now, q[crank])
        mass = inertia + STEP * (viscous + coulomb / np.maximum(np.abs(v), creep))
        force = inertia * v
        mass[crank] += STEP * stiff + weight
        force[crank] += STEP * push + weight * v[crank]
        if held is not None:
            mass[held] += STEP * grip * (0.02 + STEP)
            force[held] -= STEP * grip * (q[held] - rest)
        for k in moving:
            J[k] = rows[k].slope(q)
        gap = J @ q + gap0
        for k in moving:
            gap[k] = rows[k].error(q)
        gap[one_way] = 0.0
        for _ in range(12):
            on = np.flatnonzero(state)
            if len(on):
                Ja = J[on]
                target = (np.where(fixed[on], 0.0, state[on] * half[on]) - gap[on]) / STEP
                JM = Ja / mass
                pull = np.linalg.solve(JM @ Ja.T, target - JM @ force)
                new = (force + Ja.T @ pull) / mass
            else:
                pull, new = np.empty(0), force / mass
            wrong = np.zeros(len(rows), bool)
            wrong[on] = ~fixed[on] & (pull * state[on] > 0)  # a contact can push but not pull
            after = gap + STEP * (J @ new)
            hit = (state == 0) & (np.abs(after) > half + slack) & (~one_way | (after > 0))
            if not wrong.any() and not hit.any():
                break
            state[wrong] = 0
            state[hit] = np.sign(after[hit]).astype(int)
        v = new
        q = q + STEP * v
    named = lambda values: {k: float(x) for k, x in zip(names, values)}
    return Run(
        m, shot, t, {k: log[:, j] for j, k in enumerate(names)}, named(inertia), named(viscous), named(coulomb), play,
        driven, act.released, act.landed, act.weight,
    )


def _start(m: Mechanism, name: str) -> float:
    return float(m.motion(0.0)[name])


def _spread(m: Mechanism, names: list[str], rate: dict, rng) -> tuple[np.ndarray, ...]:
    """Share the lumped inertia and friction out over the shafts, so that they add up to the same thing at the input.

    The lump is what the crank feels while it coasts. A clutch lets its output run on alone then, so what is beyond one
    comes on top: a basket or a wheel, which loses its speed more slowly than the crank does.
    """
    d, r = m.dynamics, np.abs([rate[k] for k in names])
    alone = _overrunning(m)
    beyond = np.array([k in alone for k in names])
    slides = {c.b for c in m.couplings if isinstance(c, Linkage)}
    outside = np.array([4.0 if m.shaft(k).visible else 1.0 for k in names])
    light = np.array([0.3 if k in slides else 1.0 for k in names])

    def share(weights: np.ndarray) -> np.ndarray:
        parts = rng.gamma(outside) * weights + 0.02
        return np.where(beyond, parts / max(parts[beyond].sum(), 1e-9), parts / parts[~beyond].sum())

    more, slower = float(np.exp(rng.uniform(np.log(0.5), np.log(5)))), rng.uniform(0.05, 0.6, 2)
    inertia = d.inertia * share(light) * np.where(beyond, more, 1.0) / r**2
    viscous = d.viscous * d.inertia * share(np.ones(len(names))) * np.where(beyond, more * slower[0], 1.0) / r**2
    coulomb = d.coulomb * d.inertia * share(np.ones(len(names))) * np.where(beyond, more * slower[1], 1.0) / r
    return inertia, viscous, coulomb


def _overrunning(m: Mechanism) -> set[str]:
    """Shafts that only a clutch joins to the input."""
    joined, grown = {m.input, GROUND}, True
    while grown:
        ends = [{c.sun, c.ring, c.carrier} if isinstance(c, Planetary) else {c.a, c.b} for c in m.couplings if not isinstance(c, Clutch)]
        more = set().union(*(e for e in ends if e & (joined - {GROUND})))
        grown, joined = not more <= joined, joined | more
    return {s.name for s in m.shafts} - joined


class _Row:
    """One coupling as a constraint: gap(q) stays within +/- half, and `slope` is how the gap changes with each shaft."""

    def __init__(self, c, names: list[str], rng):
        self.coupling, self.names = c, names
        self.half = getattr(c, "backlash", 0.0) / 2
        self.fixed = self.half == 0 and not isinstance(c, Clutch)  # always in contact, both ways
        self.offset = float(rng.uniform(-self.half, self.half))  # where in its play the machine was left
        self.state = 1 if self.fixed else 0
        self.row = np.zeros(len(names))
        if isinstance(c, Planetary):
            for name, share in _planet_shares(c):
                if name != GROUND:
                    self.row[names.index(name)] += share
        elif isinstance(c, Mesh):
            self.row[names.index(c.a)], self.row[names.index(c.b)] = 1.0, -1 / c.ratio
        elif isinstance(c, Clutch):
            self.row[names.index(c.a)], self.row[names.index(c.b)] = c.direction, -c.direction
        else:
            self.a, self.b = names.index(c.a), names.index(c.b)
            pair = Mechanism((Shaft(c.a, False), Shaft(c.b, False)), (replace(c, phase=0.0),), input=c.a)
            theta = np.linspace(0, 2 * np.pi, TABLE + 1)
            self.values = pair.motion(theta)[c.b].tolist()
            self.per_turn = self.values[-1] - self.values[0]
            self.slopes = np.gradient(self.values, theta).tolist()

    def _look_up(self, table: list[float], q) -> tuple[float, int]:
        turns = (q[self.a] + self.coupling.phase) / (2 * np.pi)
        whole = int(np.floor(turns))
        at = (turns - whole) * TABLE
        i = min(int(at), TABLE - 1)
        return table[i] + (table[i + 1] - table[i]) * (at - i), whole

    def settle(self, q) -> None:
        """An angle worked out from lengths is only known up to whole turns. Start from the one the mechanism states."""
        if isinstance(self.coupling, Linkage) and self.coupling.kind == "four_bar":
            turns = round(self.error(q) / (2 * np.pi))
            self.values = [v - 2 * np.pi * turns for v in self.values]

    def slope(self, q) -> np.ndarray:
        if isinstance(self.coupling, Linkage):
            self.row[self.a], self.row[self.b] = self._look_up(self.slopes, q)[0], -1.0
        return self.row

    def error(self, q) -> float:
        value, whole = self._look_up(self.values, q)
        return value + whole * self.per_turn - q[self.b]


class _action:
    """What turns the crank. `torque` gives (push, stiff), where the torque is push - stiff x speed."""

    def __init__(self, m: Mechanism, d: Dynamics, shot: Shot, play: float, rng):
        self.kind = shot.action
        self.speed = 2 * np.pi * shot.crank_hz
        self.way = driving_way(m) if any(isinstance(c, Clutch) for c in m.couplings) else int(rng.choice([-1, 1]))
        self.released = self.landed = self.weight = None
        self.give = float(np.radians(rng.uniform(0.3, 1.2)))  # how far a hand holding the output yields
        load = d.coulomb + d.viscous * self.speed
        self.stiff = d.inertia / 0.03
        self.strength = d.inertia * 1.5 * (load + self.speed / 0.1)  # enough to get going in about a tenth of a second
        rest = min(0.5, 0.06 * shot.seconds) * rng.uniform(0.6, 1.4)
        ramp = min(0.8, 0.12 * shot.seconds) * rng.uniform(0.7, 1.3)
        self.rest, self.ramp = rest, ramp
        if self.kind in ("crank_steady", "crank_slow", "coast"):
            slow = self.kind == "crank_slow"
            knots = np.linspace(0, shot.seconds + 1, max(4, int(shot.seconds * 1.2)))
            self.drift = np.interp(np.arange(0, shot.seconds + 1, 0.01), knots, rng.normal(0, 0.09 if slow else 0.05, len(knots)))
            self.dips = [(1, rng.uniform(0.12, 0.28) if slow else rng.uniform(0.07, 0.2), rng.uniform(0, 2 * np.pi)),
                         (2, rng.uniform(0.0, 0.06), rng.uniform(0, 2 * np.pi))]
        if self.kind == "coast":
            self.released = rest + ramp + min(0.8, 0.1 * shot.seconds)
        elif self.kind in ("reverse", "hold_output"):
            self._plan_strokes(shot, play, rng)
            if self.kind == "hold_output":
                self.strength = d.inertia * (2 * d.coulomb + 4)  # firm, not enough to push the other hand away
        elif self.kind == "hang_weight":
            self._hang(shot, d, rng)
        elif self.kind not in ("crank_steady", "crank_slow"):
            raise ValueError(f"I don't know how to film the action {self.kind!r}")

    def _plan_strokes(self, shot: Shot, play: float, rng) -> None:
        reach = min(np.radians(100), self.speed * shot.seconds / 5)
        reach = max(reach, 2.5 * play) if self.kind == "reverse" else play + np.radians(12)
        at, now, x, way = [0.0, self.rest], self.rest, [0.0, 0.0], self.way
        side = reach / 2
        while now < shot.seconds + 1:
            goal = way * side * rng.uniform(0.85, 1.15)
            now += max(abs(goal - x[-1]) / self.speed * 1.3, 0.15)
            at.append(now)
            x.append(goal)
            now += rng.uniform(0.05, 0.3)  # a hand pauses before it goes back
            at.append(now)
            x.append(goal)
            way = -way
        self.at, self.x = np.array(at), np.array(x)

    def _hang(self, shot: Shot, d: Dynamics, rng) -> None:
        self.drop = float(rng.uniform(0.5, 0.9))
        radius = shot.weight_radius_m or float(rng.uniform(0.012, 0.03))
        falls = 4 * np.pi / 3**2  # rad/s^2: a first turn in 3 seconds
        moves = lambda kg: kg * (GRAVITY * radius - falls * radius**2) > d.inertia * (d.coulomb + falls)
        kg = shot.weight_kg or next((kg for kg in WEIGHTS if moves(kg)), WEIGHTS[-1])  # tried from light to heavy
        self.weight, self.released = (float(kg), float(radius)), max(0.2, self.rest)

    def _wanted(self, now: float, angle: float) -> float:
        if self.kind in ("reverse", "hold_output"):
            i = min(max(int(np.searchsorted(self.at, now)), 1), len(self.at) - 1)
            t0, t1, x0, x1 = self.at[i - 1], self.at[i], self.x[i - 1], self.x[i]
            s = (now - t0) / (t1 - t0)
            goal = x0 + (x1 - x0) * s * s * (3 - 2 * s)
            return (x1 - x0) * 6 * s * (1 - s) / (t1 - t0) + 8 * (goal - angle)
        s = min(max((now - self.rest) / self.ramp, 0.0), 1.0)
        uneven = self.drift[int(now * 100)] + sum(a * np.cos(k * angle - p) for k, a, p in self.dips)
        return self.way * self.speed * s * s * (3 - 2 * s) * (1 + uneven)

    def torque(self, now: float, angle: float, speed: float) -> tuple[float, float]:
        if self.kind == "hang_weight":
            if now < self.released:
                return 0.0, 1e3 * self.stiff  # a hand holds the crank until it's time
            if self.landed is None and abs(angle) * self.weight[1] >= self.drop:
                self.landed = now
            return (0.0 if self.landed else self.way * self.weight[0] * GRAVITY * self.weight[1]), 0.0
        if self.released is not None and now >= self.released:
            return 0.0, 0.0
        wanted = self._wanted(now, angle)
        push = self.stiff * (wanted - speed)
        if abs(push) > self.strength:
            return float(np.sign(push) * self.strength), 0.0
        return self.stiff * wanted, self.stiff

    def mass(self, now: float, angle: float) -> float:
        """Inertia the weight adds at the crank while it hangs there."""
        return self.weight[0] * self.weight[1] ** 2 if self.weight and self.landed is None else 0.0
