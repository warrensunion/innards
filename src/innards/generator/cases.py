"""Random machines and random ways of filming them badly, in five levels.

1 one mesh, filmed well. 2 two meshes. 3 three couplings of every kind of wheel. 4 planetary sets, clutches, and the
insides of a salad spinner, an egg beater and a bike. 5 linkages, with everything filmed badly at once.
"""

from __future__ import annotations

from dataclasses import replace

import numpy as np

from ..mechanism import GROUND, Clutch, Coupling, Linkage, Mechanism, Mesh, Planetary, Shaft
from ..shot import Camera, Recording, Shot
from .layout import arrange
from .simulate import fill_dynamics, rates

ROUND = ((1, 1), (2, 1), (3, 1), (4, 1), (5, 1), (3, 2), (5, 2), (4, 3), (5, 3))
FASTEST = 7.0  # turns per second of the output; a 60 fps camera can still follow that
BIKE_MODULE = 0.0127 / np.pi  # a bicycle chain has a link every half inch
ACTIONS = {"crank_steady": 0.45, "crank_slow": 0.15, "reverse": 0.12, "coast": 0.12, "hold_output": 0.08, "hang_weight": 0.08}


def random_case(seed: int, level: int, action: str | None = None, take: int = 0) -> tuple[Mechanism, Shot, Camera, Recording]:
    """The machine depends only on the seed and level, so another `take` films the same one again, in another way.

    Each take picks its own action unless it's given one.
    """
    if level not in (1, 2, 3, 4, 5):
        raise ValueError(f"there is no level {level}; choose 1 to 5")
    if take < 0:
        raise ValueError(f"take can't be {take}; the first one is 0")
    streams = np.random.SeedSequence([seed, level]).spawn(2 + take)
    machine, filming = np.random.default_rng(streams[0]), np.random.default_rng(streams[1 + take])
    m = _machine(machine, level)
    shot, camera, recording = _filming(filming, m, level, action)
    if take or action:  # how uneven the teeth are belongs to the machine, so it's always the first take's
        first = _filming(np.random.default_rng(streams[1]), m, level, None)[2]
        recording = replace(recording, unevenness=first.unevenness)
    return m, shot, camera, recording


def _filming(rng: np.random.Generator, m: Mechanism, level: int, action: str | None) -> tuple[Shot, Camera, Recording]:
    shot = _shot(rng, m, action)
    return shot, _camera(rng, m, level, shot.seconds), _recording(rng, level)


def _machine(rng: np.random.Generator, level: int) -> Mechanism:
    draw = (_gears, _gears, _mixed, _known, _linked)[level - 1]
    while True:
        couplings, module = draw(rng, level)
        m = _with_shafts(couplings, module)
        try:
            speed = abs(rates(m)["output"])
        except ValueError:  # a four-bar that can't go all the way round
            continue
        linked = isinstance(couplings[-1], Linkage)
        if not linked and not 0.2 <= speed <= 8:
            continue
        layout = arrange(m, rng, tries=40)
        if layout.fits:
            return fill_dynamics(layout.mechanism, rng)


def _with_shafts(couplings: tuple[Coupling, ...], module: float) -> Mechanism:
    names = dict.fromkeys(["crank", "output"])
    for c in couplings:
        names |= dict.fromkeys(n for n in ((c.sun, c.ring, c.carrier) if isinstance(c, Planetary) else (c.a, c.b)) if n != GROUND)
    return Mechanism(tuple(Shaft(n, n in ("crank", "output")) for n in names), couplings, module=module)


def _teeth(rng, low: int = 8, high: int = 80) -> tuple[int, int]:
    """Half the pairs have a round ratio, as kitchen tools do. Those are the hard ones: many pairs share the ratio."""
    if rng.random() < 0.5:
        while True:
            pair = np.array(ROUND[rng.integers(len(ROUND))]) * int(rng.integers(2, 41))
            if low <= pair.min() and pair.max() <= high:
                break
    else:
        pair = rng.integers(low, high + 1, 2)
    a, b = pair[:: int(rng.choice([-1, 1]))]
    return int(a), int(b)


def _module(rng) -> float:
    return round(float(rng.choice([0.8, 1.0, 1.25, 1.5, 2.0])) * 1e-3, 6)


def _play(rng, teeth: int) -> float:
    """Play in radians: from a well-made gear to a worn toy, as a share of the tooth spacing."""
    return float(2 * np.pi / teeth * np.exp(rng.uniform(np.log(0.01), np.log(0.18))))


def _mesh(rng, a: str, b: str, ta: int, tb: int, kind: str = "external") -> Mesh:
    slack = 0.0 if kind in ("belt", "friction") else _play(rng, ta) * (2.0 if kind == "chain" else 1.0)
    return Mesh(a, b, ta, tb, kind, backlash=slack)


def _chain_of_names(count: int) -> list[str]:
    return ["crank", *(f"s{i}" for i in range(1, count)), "output"]


def _gears(rng, level: int) -> tuple[tuple[Coupling, ...], float]:
    names = _chain_of_names(level)
    while True:
        pairs = [_teeth(rng) for _ in range(level)]
        if level == 1 or pairs[0][1] != pairs[1][0]:  # equal ones would make it an idler
            return tuple(_mesh(rng, a, b, *p) for a, b, p in zip(names, names[1:], pairs)), _module(rng)


def _mixed(rng, level: int) -> tuple[tuple[Coupling, ...], float]:
    names = _chain_of_names(3)
    crowns = rng.random()
    kinds = [str(k) for k in rng.choice(["external", "internal", "chain", "belt", "friction"], 3, p=[0.42, 0.2, 0.14, 0.12, 0.12])]
    if crowns < 0.12:  # the output comes out of the side
        kinds[2] = "crown"
    elif crowns < 0.26:  # down a shaft lying on its side and back up to the front
        i = int(rng.integers(0, 2))
        kinds[i], kinds[i + 1] = "crown", str(rng.choice(["crown", "crown_reversed"]))  # wheels on both sides of it, or on one
    pairs = [_pair_for(rng, k) for k in kinds]
    if crowns >= 0.26 and rng.random() < 0.45:
        i = int(rng.integers(0, 2))
        kinds[i : i + 2] = ["external", "external"]
        pairs[i], pairs[i + 1] = _teeth(rng), _teeth(rng)
        pairs[i + 1] = pairs[i][1], pairs[i + 1][1]  # an idler: one gear, two meshes
    return tuple(_mesh(rng, a, b, *p, k) for a, b, p, k in zip(names, names[1:], pairs, kinds)), _module(rng)


def _pair_for(rng, kind: str) -> tuple[int, int]:
    while True:
        a, b = _teeth(rng, 10 if kind == "chain" else 8, 60 if kind == "chain" else 80)
        if kind != "internal" or max(a, b) - min(a, b) >= 12:  # a ring has to be clearly larger than what turns in it
            return a, b


def _planet_teeth(rng) -> tuple[int, int, int]:
    """Sun, ring and planets that can be put together without the planets touching."""
    while True:
        sun, ring, n = int(rng.integers(8, 41)), int(rng.integers(24, 97)), int(rng.choice([3, 3, 3, 4, 5]))
        room = (sun + ring) / 2 * np.sin(np.pi / n) > (ring - sun) / 2 + 2
        if ring - sun >= 16 and (ring - sun) % 2 == 0 and (sun + ring) % n == 0 and room:
            return sun, ring, n


def _planetary(rng, a: str, b: str) -> Planetary:
    sun, ring, n = _planet_teeth(rng)
    # turned, fixed and driven member. A hand turns the slow one, so most of these speed up.
    seats = [("ring", "carrier", "sun"), ("carrier", "ring", "sun"), ("sun", "ring", "carrier"), ("carrier", "sun", "ring"), ("ring", "sun", "carrier"), ("sun", "carrier", "ring")]
    turned, fixed, driven = seats[int(rng.choice(6, p=[0.2, 0.25, 0.25, 0.12, 0.1, 0.08]))]
    return Planetary(**{turned: a, fixed: GROUND, driven: b}, teeth_sun=sun, teeth_ring=ring, planets=n, backlash=_play(rng, sun))


def _known(rng, level: int) -> tuple[tuple[Coupling, ...], float]:
    kind = rng.choice(["planetary", "geared planetary", "clutch", "salad spinner", "egg beater", "bike"], p=[0.08, 0.27, 0.2, 0.22, 0.07, 0.16])  # the first and the egg beater hide no shaft
    way = int(rng.choice([-1, 1]))
    if kind == "planetary":
        return (_planetary(rng, "crank", "output"),), _module(rng)
    if kind == "geared planetary":
        first = bool(rng.random() < 0.5)
        gear = _mesh(rng, "crank" if first else "s1", "s1" if first else "output", *_teeth(rng))
        planets = _planetary(rng, "s1" if first else "crank", "output" if first else "s1")
        return ((gear, planets) if first else (planets, gear)), _module(rng)
    if kind == "clutch":
        return (_mesh(rng, "crank", "s1", *_teeth(rng)), Clutch("s1", "output", way)), _module(rng)
    if kind == "salad spinner":  # the handle turns a ring, idlers carry it to a small gear on the same axis as the bowl
        sun, ring, n = _planet_teeth(rng)
        return (Planetary("s1", "crank", GROUND, sun, ring, n, _play(rng, sun)), Clutch("s1", "output", way)), _module(rng)
    if kind == "egg beater":  # a big wheel facing you, and a small pinion on the beater's own shaft
        big, small = (32, 8) if rng.random() < 0.3 else (int(rng.integers(40, 81)), int(rng.integers(8, 15)))
        return (_mesh(rng, "crank", "output", big, small, "crown"),), _module(rng)
    ring, cog = int(rng.choice([30, 34, 38, 42, 44, 46, 48, 50])), int(rng.integers(11, 35))
    return (_mesh(rng, "crank", "s1", ring, cog, "chain"), Clutch("s1", "output", way)), BIKE_MODULE


def _linked(rng, level: int) -> tuple[tuple[Coupling, ...], float]:
    names = ["crank", "s1", "s2"][: int(rng.choice([1, 2, 3], p=[0.08, 0.62, 0.3]))]  # gears between the crank and the link
    a, phase = names[-1], float(rng.uniform(0, 2 * np.pi))
    crank = float(rng.uniform(0.012, 0.03))
    if rng.random() < 0.5:
        lengths = crank, crank * float(rng.uniform(2.2, 6)), crank * float(rng.choice([0, rng.uniform(-0.6, 0.6)]))
        link = Linkage(a, "output", lengths, "crank_slider", phase)
    else:
        while True:  # the shortest link turns all the way round when shortest + longest is less than the other two (Grashof)
            ground, rod, out = crank * rng.uniform(1.6, 4.5, 3)
            longest = max(ground, rod, out)
            if crank + longest < 0.93 * (ground + rod + out - longest):
                break
        link = Linkage(a, "output", (float(ground), crank, float(rod), float(out)), "four_bar", phase)
    front = tuple(_mesh(rng, n, k, *_teeth(rng)) for n, k in zip(names, names[1:]))
    return (*front, link), _module(rng)


def _shot(rng, m: Mechanism, action: str | None = None) -> Shot:
    ratio = abs(rates(m)["output"]) if not isinstance(m.couplings[-1], Linkage) else 1.0
    drawn = str(rng.choice(list(ACTIONS), p=list(ACTIONS.values())))  # always, so that the rest comes out the same
    action = action or drawn
    speed, seconds = {
        "crank_steady": (rng.uniform(0.8, 1.8), rng.uniform(8, 14)),
        "crank_slow": (rng.uniform(0.25, 0.6), rng.uniform(12, 18)),
        "reverse": (rng.uniform(0.15, 0.45), rng.uniform(8, 12)),
        "coast": (rng.uniform(1.2, 2.5), rng.uniform(8, 10)),
        "hold_output": (rng.uniform(0.1, 0.3), rng.uniform(6, 8)),
        "hang_weight": (rng.uniform(0.8, 1.4), rng.uniform(8, 10)),
    }[action]
    fps = 60 if rng.random() < 0.85 else 30
    limit = FASTEST * fps / 60 / max(ratio, 1e-6)
    return Shot(action, round(float(seconds), 1), round(float(min(speed, limit)), 3), fps)


def _camera(rng, m: Mechanism, level: int, seconds: float) -> Camera:
    worst = {
        #  tilt      shake       readout          exposure          brightness   crf
        1: ((0, 3), (0, 0), (0.003, 0.009), (0.001, 0.004), (0.95, 1.05), (18, 23)),
        2: ((0, 12), (0.2, 1.0), (0.003, 0.012), (0.002, 0.008), (0.85, 1.1), (20, 26)),
        3: ((3, 20), (0.4, 2.0), (0.003, 0.02), (0.002, 0.010), (0.75, 1.2), (20, 28)),
        4: ((5, 28), (0.6, 3.0), (0.005, 0.025), (0.003, 0.012), (0.6, 1.3), (22, 31)),
        5: ((18, 38), (2.0, 6.0), (0.012, 0.032), (0.008, 0.0165), (0.3, 1.6), (28, 36)),
    }[level]
    tilt, shake, readout, exposure, brightness, crf = (float(rng.uniform(*r)) for r in worst)
    if any(abs(s.axis[2]) < 0.5 for s in m.shafts if s.visible):
        tilt = float(rng.uniform(32, 46))  # the only way to see the ends of two shafts at right angles
    late, lost = {1: (0, 0), 2: (0.0005, 0.005), 3: (0.001, 0.01), 4: (0.002, 0.02), 5: (0.004, 0.05)}[level]
    jitter, dropped = float(rng.uniform(0.2, 1) * late), float(rng.uniform(0.2, 1) * lost)
    slows = round(float(rng.uniform(-0.4, 1) * seconds), 2) if brightness < 0.75 and rng.random() < 0.5 else None
    return Camera(round(tilt, 1), round(shake, 2), round(readout, 4), round(exposure, 4), round(brightness, 2), int(crf), round(jitter, 5), round(dropped, 4), slows)


def _recording(rng, level: int) -> Recording:
    bad = (level - 1) / 4
    return Recording(
        noise_db=round(float(rng.uniform(-28, -14) + 16 * bad), 1),
        echo_s=round(float(rng.uniform(0.08, 0.3) + 0.4 * bad * rng.random()), 2),
        unevenness=round(float(rng.uniform(0.0, 0.4)), 2),  # nobody has measured this on a real machine, so none is possible
        knocks_per_s=round(float(rng.uniform(0, 0.3) + bad * rng.random()), 2),
        delay_s=round(float(rng.uniform(-0.02, 0.06) * (0.3 + bad)), 4),
        suppression_db=round(float(rng.uniform(0, 14) * bad), 1) if rng.random() < 0.6 else 0.0,
        bitrate=int(rng.choice([64_000, 96_000, 128_000, 192_000])),
    )
