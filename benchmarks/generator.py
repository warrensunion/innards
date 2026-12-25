"""Check the generator on many random machines, time it, and draw a contact sheet to look at. All of it is synthetic.

    python benchmarks/generator.py sheet --seed 0          20 cases over all levels, to data/generator/sheet-0.png
    python benchmarks/generator.py motion --seed 1100      200 cases: does every shaft follow the equations?
    python benchmarks/generator.py play --seed 1100        lost motion and coasting against sums done by hand
    python benchmarks/generator.py simple --seed 1100      how far the simple version strays on one and two meshes
    python benchmarks/generator.py speed --seed 1100       seconds per 8-second clip
    python benchmarks/generator.py leaks --seed 1100       what the case and the weight give away about the insides
"""

from __future__ import annotations

import argparse
import ctypes
import os
import time
from concurrent.futures import ProcessPoolExecutor
from contextlib import nullcontext
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

import cv2
import numpy as np

from innards.clip import Clip
from innards.generator import make_clip, random_case
from innards.generator.layout import MARGIN, arrange
from innards.generator.simulate import simulate
from innards.heavy import heavy_job
from innards.mechanism import Clutch, Linkage, Mechanism, Mesh, Planetary
from innards.shot import Shot

DATA = Path(__file__).resolve().parents[1] / "data" / "generator"


def sheet(seed: int, count: int) -> None:
    """One frame from the file of each clip, with the parts circled where a person is said to have clicked. The clips are
    cut to 4 seconds, which is long enough for everything to be moving."""
    tiles = []
    for i in range(count):
        level = 1 + i * 5 // count
        m, shot, camera, recording = random_case(seed + i, level)
        folder = DATA / f"{seed + i:05d}-{level}"
        if not (folder / "truth.json").exists():
            make_clip(m, folder, replace(shot, seconds=4.0), camera, recording, seed + i)
        clip = Clip.open(folder)
        frame = next(f for t, f in clip.frames() if t >= 2.0).copy()
        for p in clip.info.parts:
            cv2.circle(frame, tuple(int(v) for v in p.centre), int(p.radius), (255, 0, 255), 1, cv2.LINE_AA)
        kinds = "+".join(getattr(c, "kind", type(c).__name__.lower()) for c in m.couplings)
        for y, text in ((16, f"L{level} seed {seed + i} {shot.action} {shot.crank_hz:.2f}/s"), (34, kinds), (392, f"tilt {camera.tilt_deg} shake {camera.shake_px} readout {camera.readout_s * 1000:.0f}ms light {camera.brightness} crf {camera.crf}")):
            cv2.putText(frame, text, (6, y), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (0, 0, 0), 3, cv2.LINE_AA)
            cv2.putText(frame, text, (6, y), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (255, 255, 255), 1, cv2.LINE_AA)
        tiles.append(frame)
        print(f"{seed + i} level {level}: {kinds}, {shot.action}", flush=True)
    rows = [cv2.hconcat(tiles[i : i + 4]) for i in range(0, len(tiles), 4)]
    DATA.mkdir(parents=True, exist_ok=True)
    path = DATA / f"sheet-{seed}.png"
    cv2.imwrite(str(path), cv2.vconcat(rows)[:, :, ::-1])
    print(path)


def without_play(m: Mechanism) -> Mechanism:
    return replace(m, couplings=tuple(replace(c, backlash=0.0) if isinstance(c, Mesh | Planetary) else c for c in m.couplings))


def strays(m: Mechanism, angles: dict) -> dict[str, float]:
    """How far each shaft gets from Mechanism.motion(), in degrees, or millimetres for a slide.

    motion() stops a clutch's output when its input stops, and a real one runs on. So the couplings are followed from the
    input as far as a clutch, and again from the shaft the clutch drives.
    """
    cut = next((i for i, c in enumerate(m.couplings) if isinstance(c, Clutch)), len(m.couplings))
    pieces = [(m.input, m.couplings[:cut])] + ([(m.couplings[cut].b, m.couplings[cut + 1 :])] if cut < len(m.couplings) else [])
    slides = {c.b for c in m.couplings if isinstance(c, Linkage) and c.kind == "crank_slider"}
    out = {}
    for start, couplings in pieces:
        for name, ideal in replace(m, couplings=couplings, input=start).motion(angles[start]).items():
            error = float(np.abs(angles[name] - ideal).max())
            out[name] = error * 1000 if name in slides else np.degrees(error)
    return out


def toothed(c) -> bool:
    return isinstance(c, Planetary) or isinstance(c, Mesh) and c.kind not in ("belt", "friction")


def check_motion(seed: int) -> dict:
    level = 1 + seed % 5
    m, shot, *_ = random_case(seed, level)
    m = without_play(m)
    if shot.action == "hold_output":  # with no play nothing would move, and still things follow any equation
        shot = replace(shot, action="reverse")
    run = simulate(m, shot, seed)
    slides = {c.b for c in m.couplings if isinstance(c, Linkage) and c.kind == "crank_slider"}
    off = strays(m, run.angles)
    slip = 0.0
    for c in m.couplings:
        if isinstance(c, Clutch):  # the driven side may run ahead but never fall behind
            slip = float(np.degrees(max(0.0, (c.direction * (np.diff(run.angles[c.a]) - np.diff(run.angles[c.b]))).max())))
    crank = run.angles[m.input]
    fastest = np.abs(np.diff(crank)).max() / (run.t[1] * 2 * np.pi)
    limit = 3 * shot.crank_hz + (0 if shot.action != "hang_weight" else 10)
    return {
        "seed": seed, "level": level, "hidden": bool(m.hidden), "tone": any(toothed(c) for c in m.couplings), "action": shot.action, "turned": float(np.ptp(crank) / (2 * np.pi)),
        "degrees": max([v for k, v in off.items() if k not in slides], default=0.0),
        "mm": max([v for k, v in off.items() if k in slides], default=0.0), "slip": slip,
        "blown": not all(np.isfinite(a).all() for a in run.angles.values()) or fastest > limit,
    }


def motion(seeds: range, workers: int) -> None:
    rows = spread(check_motion, seeds, workers)
    print("level  cases  hiding a shaft  with a tooth tone  worst degrees  worst mm on a slide  worst clutch slip  median crank turns  blown up")
    for level in range(1, 6):
        some = [r for r in rows if r["level"] == level]
        worst = lambda k: max(r[k] for r in some)
        print(f"{level:5d}  {len(some):5d}  {sum(r['hidden'] for r in some):14d}  {sum(r['tone'] for r in some):17d}  {worst('degrees'):13.2e}  {worst('mm'):19.2e}  {worst('slip'):17.2e}  {np.median([r['turned'] for r in some]):18.1f}  {sum(r['blown'] for r in some):8d}")
    print(f"{len(rows)} cases, synthetic. Fewest crank turns: {min(r['turned'] for r in rows):.2f}")


def check_simple(seed: int) -> tuple[float, float]:
    """The same machine turned steadily by both versions."""
    from innards.simple.generate import simulate as soft

    m, shot, *_ = random_case(seed, 1 + seed % 2)
    m = without_play(m)
    ours = simulate(m, Shot("crank_steady", 4.0, shot.crank_hz), seed)
    return max(strays(m, soft(m, 4.0, shot.crank_hz, seed)[1]).values()), max(strays(m, ours.angles).values())


def simple(seeds: range, workers: int) -> None:
    old, new = np.array(spread(check_simple, seeds, workers)).T
    print(f"Straying from the equations over {len(old)} machines of one or two meshes with no play (synthetic)")
    print(f"  simple version: median {np.median(old):.2g} degrees, worst {old.max():.2g}, over 0.1 in {np.sum(old > 0.1)}")
    print(f"  this version:   median {np.median(new):.2g} degrees, worst {new.max():.2g}, over 0.1 in {np.sum(new > 0.1)}")


def steady_ratio(m: Mechanism) -> bool:
    return not any(isinstance(c, Clutch | Linkage) for c in m.couplings)


def machine_for(seed: int, clutches: bool = False) -> Mechanism:
    """A random machine whose ratio never changes, so there is a closed form to compare with. If this seed's machine at one
    level has a clutch or a linkage, take the same seed at a lower level, and never a seed outside the block."""
    return next(m for level in (1 + seed % 4, 3, 2, 1) if steady_ratio(m := random_case(seed, level)[0]) or clutches and level == 4)


def check_play(seed: int) -> dict:
    m = machine_for(seed)
    ratio = m.speeds()["output"]
    speed = {k: abs(v) for k, v in m.speeds().items()}
    shares = lambda c: ((c.sun, 1.0), (c.ring, c.teeth_ring / c.teeth_sun), (c.carrier, 1 + c.teeth_ring / c.teeth_sun))
    total = 0.0
    for c in m.couplings:
        name, share = (c.a, 1.0) if isinstance(c, Mesh) else next((n, w) for n, w in shares(c) if n != "ground")
        total += c.backlash / (share * speed[name])
    out = {"seed": seed, "set": total}
    for label, machine in (("found", m), ("control", without_play(m))):
        run = simulate(machine, Shot("reverse", 8.0, 0.3), seed)
        crank, output = run.angles["crank"], run.angles["output"] / ratio
        out[label] = float(np.ptp(crank - output))
    return out


def check_coast(seed: int) -> dict:
    """The angle after letting go, against the solution of  speed' = -(coulomb + viscous x speed)."""
    m = without_play(machine_for(seed, clutches=True))
    out = {"seed": seed, "clutch": not steady_ratio(m)}
    for label, machine in (("friction", m), ("none", replace(m, dynamics=replace(m.dynamics, viscous=0.0, coulomb=0.0)))):
        run = simulate(machine, Shot("coast", 9.0, 1.5), seed)
        free = run.t >= run.released
        t, x = run.t[free] - run.released, np.abs(run.angles["crank"][free])
        start = (x[1] - x[0]) / (t[1] - t[0])
        if label == "none":
            out[label] = float(np.abs(x - x[0] - start * t).max() / (start * t[-1]))  # nothing should slow it at all
            continue
        b, c = m.dynamics.viscous, m.dynamics.coulomb
        moving = np.minimum(t, np.log(1 + start * b / c) / b)
        curve = (start + c / b) * (1 - np.exp(-b * moving)) / b - c / b * moving
        out[label] = float(np.abs(x - x[0] - curve).max() / curve[-1])
        out["stops"] = float(np.log(1 + start * b / c) / b)
        out["ignoring friction"] = float(np.abs(x - x[0] - start * t).max() / curve[-1])
    return out


def play(seeds: range, workers: int) -> None:
    rows = [r for r in spread(check_play, seeds, workers)]
    some = [r for r in rows if r["set"] > 0]
    off = [abs(r["found"] / r["set"] - 1) for r in some]
    print(f"Lost motion: worst error {max(off):.2%}, median {np.median(off):.2%}, over {len(some)} machines with {np.degrees(min(r['set'] for r in some)):.2f} to {np.degrees(max(r['set'] for r in some)):.1f} degrees of play")
    print(f"  the same machines with no play: at most {np.degrees(max(r['control'] for r in rows)):.1e} degrees found")
    rows = spread(check_coast, seeds, workers)
    print(f"Coasting: worst error {max(r['friction'] for r in rows):.3%} of the angle coasted, over {len(rows)} machines, {sum(r['clutch'] for r in rows)} with a clutch, that take {min(r['stops'] for r in rows):.1f} to {max(r['stops'] for r in rows):.1f} s to stop")
    print(f"  with no friction, the speed changes by at most {max(r['none'] for r in rows):.1e}; a formula without friction misses the real ones by at least {min(r['ignoring friction'] for r in rows):.0%}")
    print("All synthetic")


def pairs_left(seed: int) -> tuple[int, int]:
    """How many pairs of gears a one-mesh machine could hold, from what can be seen: the ratio and the distance between
    the shafts, without and then with the outline of the case. The one looking knows how the margins are drawn."""
    m = random_case(seed, 1)[0]
    layout, c = arrange(m, np.random.default_rng(seed)), m.couplings[0]
    at = {n: np.array(m.shaft(n).position) for n in (c.a, c.b)}
    apart, blur = float(np.hypot(*(at[c.a] - at[c.b]))), 0.0003  # metres; about half a pixel
    without = having = 0
    for a in range(8, 81):
        for b in range(8, 81):
            if abs(a / b / (c.teeth_a / c.teeth_b) - 1) > 0.001:
                continue
            module = 2 * apart / (a + b)
            without += 1
            low = np.min([at[c.a] - module * (a / 2 + 1), at[c.b] - module * (b / 2 + 1)], axis=0)
            high = np.max([at[c.a] + module * (a / 2 + 1), at[c.b] + module * (b / 2 + 1)], axis=0)
            margins = np.concatenate([low - (layout.case_centre - layout.case_half), layout.case_centre + layout.case_half - high])
            having += bool(np.all((margins > MARGIN[0] - blur) & (margins < MARGIN[1] + blur)))
    return without, having


def hung(seed: int) -> tuple[float, float, float, float]:
    """The weight and radius written in clip.json, and the inertia and friction torque they were picked for."""
    m = random_case(seed, 1 + seed % 5)[0]
    run = simulate(m, Shot("hang_weight", 0.1), seed)
    d = run.mechanism.dynamics
    return *run.weight, d.inertia, d.inertia * d.coulomb


def leaks(seeds: range, workers: int) -> None:
    without, having = np.array(spread(pairs_left, seeds, workers)).T
    print(f"Pairs of gears that fit what can be seen, over {len(seeds)} one-mesh machines (synthetic):")
    print(f"  from the ratio and the distance between the shafts: {without.mean():.1f} on average (the control)")
    print(f"  with the outline of the case as well: {having.mean():.1f}")
    kg, radius, inertia, friction = np.log(np.array(spread(hung, seeds, workers)).T)
    like = lambda a, b: np.corrcoef(a, b)[0, 1]
    print(f"Correlation of logs over {len(kg)} hung weights: {like(kg, inertia):.2f} with inertia, {like(kg, friction):.2f} with friction torque")
    print(f"  of the torque it pulls with: {like(kg + radius, inertia):.2f} with inertia, {like(kg + radius, friction):.2f} with friction torque")
    rest = np.std(inertia - np.polyval(np.polyfit(kg + radius, inertia, 1), kg + radius))
    print(f"  knowing the weight leaves the inertia uncertain by a factor of {np.exp(rest):.2f}, and not knowing it, {np.exp(np.std(inertia)):.2f}")
    print(f"  {len(set(np.round(kg, 6)))} different weights, {1000 * np.exp(kg.min()):.0f} to {1000 * np.exp(kg.max()):.0f} g")


def spread(job, seeds: range, workers: int) -> list:
    if workers == 1:
        return [job(s) for s in seeds]
    with ProcessPoolExecutor(workers) as pool:
        return list(pool.map(job, seeds, chunksize=5))


def processor_times() -> tuple[int, int]:
    """Idle and total time of all cores so far, from Windows."""
    idle, kernel, user = (ctypes.c_uint64() for _ in range(3))
    ctypes.windll.kernel32.GetSystemTimes(*map(ctypes.byref, (idle, kernel, user)))
    return idle.value, kernel.value + user.value  # Windows counts idle time as kernel time


def speed(seeds: range) -> None:
    """Wall time depends on what else is running, so the load from everything else and our own CPU time stand beside it."""
    cores, rows = os.cpu_count(), []
    for i, seed in enumerate(seeds):
        level = 1 + i % 5
        m, shot, camera, recording = random_case(seed, level)
        with TemporaryDirectory() as folder:
            wall, cpu, machine = time.perf_counter(), time.process_time(), processor_times()
            make_clip(m, Path(folder), replace(shot, seconds=8.0, fps=60), camera, recording, seed)
            wall, cpu = time.perf_counter() - wall, time.process_time() - cpu
            idle, total = (b - a for a, b in zip(machine, processor_times()))
        others = max(0.0, 1 - idle / total - cpu / (wall * cores))
        rows.append((wall, cpu, others))
        print(f"seed {seed} level {level}: {wall:5.1f} s, {cpu:5.1f} s of CPU time, everything else used {others:4.0%} of the machine", flush=True)
    wall, cpu, others = np.array(rows).T
    print(f"8 seconds at 640x400 and 60 fps: median {np.median(wall):.1f} s, worst {wall.max():.1f} s, under 25 s in {np.sum(wall < 25)} of {len(wall)}. CPU time: median {np.median(cpu):.1f} s, worst {cpu.max():.1f} s. Other load: median {np.median(others):.0%}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", choices=("sheet", "motion", "play", "simple", "speed", "leaks"))
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--count", type=int, help="how many cases (20 for sheet, 10 for speed, 200 for the others)")
    parser.add_argument("--workers", type=int, default=2)
    args = parser.parse_args()
    count = args.count or {"sheet": 20, "speed": 10}.get(args.what, 200)
    seeds = range(args.seed, args.seed + count)
    light = args.what == "leaks" or count <= 15 and args.what != "speed"
    with nullcontext() if light else heavy_job():
        if args.what == "sheet":
            sheet(args.seed, count)
        elif args.what == "speed":
            speed(seeds)
        else:
            {"motion": motion, "play": play, "simple": simple, "leaks": leaks}[args.what](seeds, args.workers)


if __name__ == "__main__":
    main()
