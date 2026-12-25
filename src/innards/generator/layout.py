"""Where everything sits inside the case, and how big the parts outside it are.

A machine is a stack of slots, front to back. Even slots hold gears, odd ones hold what has to pass behind or in front of
them: the web of a ring gear, or a pinion lying on its side against a crown gear. Which side of the crown gear the pinion
is on decides which way it turns, so it goes where the signs in mechanism.py come true. A shaft runs through every slot between
its gears, and on to the front if it can be seen. Two things in the same slot on different axes may not touch, unless
they mesh. Directions, slot orders and centre distances are drawn at random until everything fits.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np

from ..mechanism import GROUND, Clutch, Linkage, Mechanism, Mesh, Planetary

FRONT = -1  # the slot of the case's front wall
CLEARANCE = 0.0008  # metres between things that must not touch
TRIES = 400
MARGIN = 0.002, 0.022  # metres between the gears and each side of the case. A fixed one would give the module away
CROWNS = "crown", "crown_reversed"
BICYCLE = 0.0035  # a chain with a module above this is a bicycle's


@dataclass(frozen=True)
class Solid:
    """Everything within `radius` of a line, minus everything within `hole` of it. A gear is a line of no length."""

    axes: frozenset  # the centre lines it belongs to, each named after one of its shafts
    slot: int
    start: np.ndarray
    end: np.ndarray
    radius: float
    hole: float = 0.0
    gear: bool = True  # False for a bare shaft, which may not run through anything
    leaves: bool = False  # a shaft on its way out through the side of the case


@dataclass(frozen=True)
class Layout:
    mechanism: Mechanism  # every shaft has a position
    outside: dict[str, float]  # radius of the part on each visible shaft; half its length for a slide
    case_centre: np.ndarray
    case_half: np.ndarray  # half width and half height; both the radius when it is round
    round: bool
    depth: float
    open: bool = False  # a bicycle has a frame and no case
    solids: tuple[Solid, ...] = ()
    meshing: frozenset = frozenset()  # (slot, pair of axes) for teeth that reach into each other
    fits: bool = True


def arrange(m: Mechanism, rng: np.random.Generator, tries: int = TRIES) -> Layout:
    """Place the shafts unless they are placed already. When nothing fits, the last try comes back with `fits` False."""
    if m.module is None:
        m = replace(m, module=float(rng.uniform(0.0009, 0.0022)))
    placed = all(s.position is not None for s in m.shafts)
    order_rng = np.random.default_rng(0) if placed else rng  # a placed machine always gets the same insides
    for _ in range(tries):
        at = m if placed else _place(m, order_rng)
        axes = _axes(at)
        solids, meshing = _solids(at, axes, order_rng)
        fits = not _clash(solids, meshing)
        if fits:
            break
    return _outside(at, solids, meshing, fits, axes, rng)


def _place(m: Mechanism, rng) -> Mechanism:
    at, lying = {m.input: np.zeros(2)}, {}  # lying: the direction of each shaft that isn't facing the front
    for c in _in_order(m):
        if isinstance(c, Planetary):
            known = next(at[n] for n in (c.sun, c.ring, c.carrier) if n in at)
            at |= {n: known for n in (c.sun, c.ring, c.carrier) if n != GROUND and n not in at}
            continue
        old, new = (c.a, c.b) if c.a in at else (c.b, c.a)
        if isinstance(c, Clutch):
            at[new] = at[old]
            lying |= {new: lying[old]} if old in lying else {}
        elif isinstance(c, Linkage):
            at[new] = at[old] + ([c.lengths[0], 0.0] if c.kind == "four_bar" else [0.0, c.lengths[2]])
        else:
            at[new], turned = _beside(c, m.module, at[old], lying.get(old), old == c.a, rng)
            lying |= {new: turned} if turned is not None else {}
    shafts = tuple(
        replace(s, position=tuple(float(v) for v in at[s.name]), axis=(*(float(v) for v in lying[s.name]), 0.0) if s.name in lying else s.axis)
        for s in m.shafts
    )
    return replace(m, shafts=shafts)


def _beside(c: Mesh, module: float, at: np.ndarray, lying, forwards: bool, rng) -> tuple[np.ndarray, np.ndarray | None]:
    """Where the other shaft of a mesh goes, and which way it lies if it doesn't face the front."""
    a, b = module * c.teeth_a / 2, module * c.teeth_b / 2
    old, new = (a, b) if forwards else (b, a)
    angle = rng.uniform(0, 2 * np.pi)
    if c.kind in CROWNS:
        if lying is not None:  # back to facing the front, at the far end of the lying shaft
            return at + lying * (new + rng.uniform(6, 14) * module), None
        lying = np.array([(1.0, 0.0), (-1.0, 0.0), (0.0, 1.0), (0.0, -1.0)][int(rng.integers(4))])
        return at + lying * old, lying
    if lying is not None:
        raise NotImplementedError(f"only a crown gear can follow a shaft that lies on its side, not {c}")
    way = np.array([np.cos(angle), np.sin(angle)])
    if c.kind == "worm":
        return at + way * (_worm(c, module) + b), np.array([-way[1], way[0]])
    if c.kind == "internal":
        return at + way * abs(b - a), None
    if c.kind == "chain" and module > BICYCLE:
        return at + np.array([rng.choice([-1, 1]) * 0.42, rng.uniform(-0.03, 0.03)]), None
    if c.kind in ("chain", "belt"):
        return at + way * (a + b) * rng.uniform(1.15, 2.4), None
    return at + way * (a + b), None


def _shaft(module: float) -> float:
    return max(0.0015, 1.5 * module)


def _worm(c: Mesh, module: float) -> float:
    return module * (4 + 2 * c.teeth_a)


def _in_order(m: Mechanism) -> list:
    """The couplings, each after the one that holds it."""
    known, waiting, out = {m.input}, list(m.couplings), []
    while waiting:
        c = next((c for c in waiting if known & set(_ends(c))), None)
        if c is None:
            raise ValueError(f"nothing connects {waiting[0]} to the input")
        waiting.remove(c)
        out.append(c)
        known |= set(_ends(c))
    return out


def _ends(c) -> tuple[str, ...]:
    ends = (c.sun, c.ring, c.carrier) if isinstance(c, Planetary) else (c.a, c.b)
    return tuple(n for n in ends if n != GROUND)


def _axes(m: Mechanism) -> dict[str, str]:
    """The name of the centre line each shaft turns on."""
    axes = {s.name: s.name for s in m.shafts}
    for c in m.couplings:
        if isinstance(c, Planetary | Clutch):
            ends = _ends(c)
            keep = m.input if m.input in {axes[n] for n in ends} else axes[ends[0]]
            axes = {k: keep if v in {axes[n] for n in ends} else v for k, v in axes.items()}
    return axes


def _solids(m: Mechanism, axes: dict[str, str], rng) -> tuple[tuple[Solid, ...], frozenset]:
    module, at = m.module, {s.name: np.array(s.position) for s in m.shafts}
    lying = {s.name: np.array(s.axis[:2]) for s in m.shafts if abs(s.axis[2]) < 0.5}
    solids, meshing, on = [], set(), {}  # on: the slots each shaft has something in
    groups = _share_slots(m)
    crowned = {g for c, g in zip(m.couplings, groups) if isinstance(c, Mesh) and c.kind in CROWNS}
    slots, free = {}, 0
    for g in rng.permutation(sorted(set(groups))):
        slots[int(g)], free = free, free + (4 if g in crowned else 2)  # a crown gear may be in front of its pinion or behind

    def add(names, slot, start, radius, end=None, **more):
        on_axes = frozenset(axes[n] for n in ([names] if isinstance(names, str) else names))
        solids.append(Solid(on_axes, slot, np.asarray(start), np.asarray(start if end is None else end), radius, **more))

    for c, group in zip(m.couplings, groups):
        slot = slots[group]
        for n in _ends(c):
            on.setdefault(n, [])
            if not (isinstance(c, Mesh) and c.kind in CROWNS):
                on[n].append(slot)
        if isinstance(c, Planetary):
            add(_ends(c)[0], slot, at[_ends(c)[0]], module * (c.teeth_ring / 2 + 3))
        elif isinstance(c, Clutch):
            add(c.a, slot, at[c.a], 6 * module)
        elif isinstance(c, Linkage):
            pin = 0.003
            if c.kind == "four_bar":
                add((c.a, c.b), slot, at[c.a], max(c.lengths[1], c.lengths[3]) + pin, at[c.b])
            else:
                crank, rod, offset = c.lengths
                add((c.a, c.b), slot, at[c.a], crank + abs(offset) + pin, at[c.a] + [crank + rod, 0.0])
        else:
            meshing.add((slot, frozenset((axes[c.a], axes[c.b]))))
            _add_mesh(c, m, slot, at, lying, on, add, rng)
    shaft = _shaft(module)
    slides = {c.b for c in m.couplings if isinstance(c, Linkage) and c.kind == "crank_slider"}
    for s in m.shafts:
        if s.name in slides:
            continue
        used = on.get(s.name, [0])
        if s.name in lying:
            if s.visible:
                add(s.name, max(used), at[s.name], shaft, at[s.name] + lying[s.name], gear=False, leaves=True)
            continue
        for k in range(FRONT if s.visible else min(used), max(used) + 1):
            add(s.name, k, at[s.name], shaft, gear=False)
    return tuple(solids), frozenset(meshing)


def _add_mesh(c: Mesh, m: Mechanism, slot: int, at: dict, lying: dict, on: dict, add, rng) -> None:
    module = m.module
    radius = {c.a: module * c.teeth_a / 2, c.b: module * c.teeth_b / 2}
    if c.kind == "internal":
        ring, pinion = (c.a, c.b) if c.teeth_a > c.teeth_b else (c.b, c.a)
        web = slot + int(rng.choice([-1, 1]))
        on[ring].append(web)
        add(ring, slot, at[ring], radius[ring] + 3 * module, hole=radius[ring] - module)
        add(ring, web, at[ring], radius[ring] + 3 * module)
        add(pinion, slot, at[pinion], radius[pinion] + module)
    elif c.kind in CROWNS:
        wheel, pinion = (c.b, c.a) if c.a in lying else (c.a, c.b)
        away = (at[pinion] - at[wheel]) @ lying[pinion] > 0  # the pinion's axis points away from the wheel
        behind = away == (c.ratio > 0)  # a wheel behind its pinion turns it the positive way about an axis pointing away
        place = slot + 2 if behind else slot
        on[wheel].append(place)
        on[pinion].append(slot + 1)
        outward = lying[pinion] if away else -lying[pinion]
        edge, across = at[wheel] + outward * radius[wheel], np.array([-outward[1], outward[0]]) * radius[pinion]
        add(wheel, place, at[wheel], radius[wheel] + module)
        add(pinion, slot + 1, edge - across, 2.5 * module, edge + across)
        add(pinion, slot + 1, edge, _shaft(module), at[pinion], gear=False)
    elif c.kind == "worm":
        way = (at[c.b] - at[c.a]) / np.linalg.norm(at[c.b] - at[c.a])
        add(c.a, slot, at[c.a], _worm(c, module))
        add(c.b, slot, at[c.b] - way * radius[c.b], 3 * module, at[c.b] + way * radius[c.b])
    else:
        for name in (c.a, c.b):
            add(name, slot, at[name], radius[name] + module)
        if c.kind in ("chain", "belt"):  # a cautious outline: nothing may stand between the runs either
            add((c.a, c.b), slot, at[c.a], min(radius.values()) + module, at[c.b])


def _share_slots(m: Mechanism) -> list[int]:
    """Which couplings lie in the same slot: those joined by an idler, one gear that meshes with two others, and the
    crown gears at the two ends of a shaft that lies on its side."""
    groups = list(range(len(m.couplings)))
    plain = lambda c: isinstance(c, Mesh) and c.kind in ("external", "internal", "friction")
    for j, c in enumerate(m.couplings):
        for i, d in enumerate(m.couplings[:j]):
            if all(isinstance(x, Mesh) and x.kind in CROWNS for x in (c, d)) and c.a == d.b:
                groups[j] = groups[i]
            toothed = plain(c) and plain(d) and (c.kind == "friction") == (d.kind == "friction")
            if toothed and d.b == c.a and d.teeth_b == c.teeth_a and not _is_ring(d, d.b) and not _is_ring(c, c.a):
                groups[j] = groups[i]
    return groups


def _is_ring(c: Mesh, name: str) -> bool:
    return c.kind == "internal" and name == (c.a if c.teeth_a > c.teeth_b else c.b)


def _clash(solids: tuple[Solid, ...], meshing: frozenset) -> bool:
    for i, a in enumerate(solids):
        for b in solids[:i]:
            if a.slot != b.slot or a.axes & b.axes:
                continue
            if a.gear and b.gear and (a.slot, a.axes | b.axes) in meshing:
                continue
            gap = _apart(a, b)
            if a.hole and gap + b.radius + CLEARANCE < a.hole or b.hole and gap + a.radius + CLEARANCE < b.hole:
                continue  # one sits inside the other's ring
            if gap < a.radius + b.radius + CLEARANCE:
                return True
    return False


def _apart(a: Solid, b: Solid) -> float:
    """Shortest distance between two lines in the plane, sampled finely enough for gears."""
    if not np.any(a.start - a.end) and not np.any(b.start - b.end):
        return float(np.hypot(*(a.start - b.start)))
    part = np.linspace(0, 1, 25)[:, None]
    p, along = a.start + part * (a.end - a.start), b.end - b.start
    s = np.clip((p - b.start) @ along / max(along @ along, 1e-15), 0, 1)[:, None]
    return float(np.linalg.norm(p - b.start - s * along, axis=1).min())


def _outside(m: Mechanism, solids, meshing, fits: bool, axes: dict, rng) -> Layout:
    inside = [s for s in solids if not s.leaves]
    lo = np.min([np.minimum(s.start, s.end) - s.radius for s in inside], axis=0) - rng.uniform(*MARGIN, 2)
    hi = np.max([np.maximum(s.start, s.end) + s.radius for s in inside], axis=0) + rng.uniform(*MARGIN, 2)
    centre, half = (lo + hi) / 2, (hi - lo) / 2
    seen = [s for s in m.shafts if s.visible]
    crank = m.shaft(m.input)
    others = [s for s in seen if s.name != m.input]
    outside, round_ = {}, False
    bicycle = m.module > BICYCLE and any(isinstance(c, Mesh) and c.kind == "chain" for c in m.couplings)
    size = float(np.hypot(*half))
    for s in others:
        apart = float(np.hypot(*np.subtract(s.position, crank.position)))
        link = next((c for c in m.couplings if isinstance(c, Linkage) and c.b == s.name), None)
        if link is not None and link.kind == "crank_slider":
            outside[s.name] = float(np.clip(0.5 * link.lengths[0], 0.008, 0.02))
            outside[m.input] = float(np.clip(0.3 * size, 0.018, 0.06))
        elif axes[s.name] == axes[m.input]:  # one behind the other, like a salad spinner's bowl behind its handle
            round_ = True
            corner = np.maximum(abs(lo - crank.position), abs(hi - crank.position))
            centre, half = np.array(crank.position), np.full(2, max(corner.max(), 0.75 * np.hypot(*corner), 0.03))
            outside[s.name] = float(half[0] * rng.uniform(0.8, 0.95))
            outside[m.input] = float(outside[s.name] * rng.uniform(0.45, 0.62))
        elif abs(s.axis[2]) < 0.5:  # pointing out of the side of the case
            outside[s.name] = float(np.clip(0.28 * size * rng.uniform(0.8, 1.2), 0.012, 0.05))
            outside[m.input] = float(np.clip(0.45 * size * rng.uniform(0.8, 1.1), 0.02, 0.09))
        elif bicycle:
            outside[s.name], outside[m.input] = 0.335, 0.17
        else:
            sweeps_over = apart < 0.035 or rng.random() < 0.12  # a crank long enough to pass in front of the output
            outside[s.name] = apart * rng.uniform(0.32, 0.42) if not sweeps_over else apart * rng.uniform(0.5, 0.7)
            outside[m.input] = apart * rng.uniform(0.42, 0.55) if not sweeps_over else max(apart * rng.uniform(0.75, 1.1), 0.02)
    outside.setdefault(m.input, 0.4 * size)
    if round_:  # a circle has to go round the corners as well
        half = np.full(2, max(half[0], max(np.linalg.norm(e - centre) + s.radius for s in inside for e in (s.start, s.end)) + 0.002))
    slots = max(s.slot for s in solids) + 2
    lying = max((float(np.hypot(*(s.end - s.start))) / 2 for s in inside if s.slot % 2 and s.gear), default=0.0)
    depth = 0.004 + 0.0045 * slots + 2 * lying + rng.uniform(0, 0.02)
    return Layout(m, outside, centre, half, round_, depth, bicycle, solids, meshing, fits)
