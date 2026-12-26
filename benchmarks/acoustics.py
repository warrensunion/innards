"""Check the synthetic gear sound against theory, and see what fools the simple pipeline.

    python benchmarks/acoustics.py orders      lines and sidebands of 100 machines, against their tooth counts
    python benchmarks/acoustics.py fields      every Recording field, measured back from the sound
    python benchmarks/acoustics.py speed       how long ten seconds of sound take
    python benchmarks/acoustics.py traps       how often the simple pipeline is right with each trap and each fault
    python benchmarks/acoustics.py table       the last trap run again, without running it
    python benchmarks/acoustics.py wav         examples to listen to, in data/acoustics/

All numbers are synthetic. Tune on seeds 2100 to 2699. The defaults are the seeds kept for reporting.
"""

from __future__ import annotations

import argparse
import json
import re
import time
import wave
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, replace
from pathlib import Path
from types import SimpleNamespace

import replicore  # noqa: F401  first, because it notes when the program started
import av
import numpy as np
from scipy.fft import rfft
from scipy.signal import butter, sosfilt, sosfiltfilt

from score import random_mechanism

from replicore import stages
from replicore.acoustics import RATE, Voice, synthesize, through_aac
from replicore.acoustics.phone import encode_aac
from replicore.acoustics.synth import alone
from replicore.clip import Clip, Sound
from replicore.generator.cases import random_case
from replicore.evidence import Evidence
from replicore.generator.simulate import driving_way, simulate
from replicore.heavy import heavy_job
from replicore.mechanism import Clutch, Mechanism, Mesh, Planetary, Shaft
from replicore.pipeline import infer
from replicore.shot import Recording, Shot
from replicore.simple import generate as simple
from replicore.version import code_of

STEP = 0.0005
DATA = Path(__file__).resolve().parents[1] / "data"
DRY = Recording(noise_db=-90, echo_s=0, unevenness=0, knocks_per_s=0)
QUIET = Recording(noise_db=-30, echo_s=0.1, unevenness=0.25, knocks_per_s=0)  # what each fault in the table is added to


def cranked(seconds: float, hz: float, wobble: float = 0.0, before: float = 0.0) -> tuple[np.ndarray, np.ndarray]:
    """Time, and the crank's angle when a hand turns it unevenly. It stands still for `before` seconds first."""
    t = np.arange(round(seconds / STEP) + 1) * STEP
    x = 2 * np.pi * hz * np.maximum(t - before, 0)
    return t, x + wobble * (np.sin(x) - 0.7 * np.sin(0.31 * x))


def wheels(a: int, b: int, kind: str = "external", **more) -> Mechanism:
    return Mechanism((Shaft("crank", True), Shaft("output", True)), (Mesh("crank", "output", a, b, kind, **more),))


BELT = wheels(30, 10, "belt")


# Lines against theory


TOP = 700  # cycles per turn
PER_TURN = 4 * TOP  # points at which a turn is sampled. Knocks reach far past TOP, and would fold back onto the lines


def spectra(sound: np.ndarray, t: np.ndarray, turns: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Cycles per turn, and in dB the power of the sound itself and of its loudness between 1 and 6 kHz."""
    clock = t[0] + np.arange(len(sound)) / RATE
    turned = np.interp(clock, t, np.abs(turns))
    even = np.arange(turned[0], turned[-1], 1 / PER_TURN)
    when, size = np.interp(even, turned, clock), 4 * len(even)
    top = TOP * np.ptp(turned) / np.ptp(clock)
    knocks = np.abs(sosfilt(butter(3, [1000, 6000], "bandpass", fs=RATE, output="sos"), sound))
    out = []
    for signal in (sound, knocks):
        low = sosfiltfilt(butter(6, top, "lowpass", fs=RATE, output="sos"), signal)
        x = np.interp(when, clock, low)
        out.append(20 * np.log10(np.abs(rfft((x - x.mean()) * np.hanning(len(x)), size)) + 1e-12))
    return np.arange(size // 2 + 1) * PER_TURN / size, *out


def theory(m: Mechanism) -> list[tuple[int, str, float]]:
    """Where lines have to be, from tooth counts and speeds alone: (which coupling, what kind of line, order)."""
    signed = m.speeds() | {"ground": 0.0}
    s = {k: abs(v) for k, v in signed.items()}
    out = []
    for i, c in enumerate(m.couplings):
        if isinstance(c, Mesh) and c.kind not in ("belt", "friction"):
            tone = c.teeth_a * s[c.a]
            out += [(i, "tone", h * tone) for h in (1, 2)]
            out += [(i, "sideband", tone + side * s[k]) for k in (c.a, c.b) for side in (-1, 1)]
        elif isinstance(c, Planetary):
            # Evenly spaced planets cancel every line that isn't a multiple of their number:
            # https://comptes-rendus.academie-sciences.fr/mecanique/item/10.1016/j.crme.2017.10.001.pdf
            for j in range(-c.planets + 1, c.planets):
                if (c.teeth_ring + j) % c.planets == 0:
                    out.append((i, "planets", abs(c.teeth_ring * (signed[c.carrier] - signed[c.ring]) + j * signed[c.carrier])))
    return [line for line in dict.fromkeys(out) if 2 < line[2] < 600]


def crowd(m: Mechanism) -> np.ndarray:
    """Every order at which there may be a line worth seeing, to tell which lines stand alone."""
    s = {k: abs(v) for k, v in m.speeds().items()}
    near, out = np.arange(-3, 4), [0.0]
    for c in m.couplings:
        if isinstance(c, Mesh) and c.kind not in ("belt", "friction"):
            i, j, h = np.meshgrid(near, near, np.arange(1, 5))
            out += (h * c.teeth_a * s[c.a] + i * s[c.a] + j * s[c.b])[np.abs(i) + np.abs(j) <= 3].tolist()
    return np.unique(np.round(out, 6))


@dataclass(frozen=True)
class Line:
    seed: int
    kind: str
    order: float
    found: float
    above_db: float  # its surroundings
    alone: bool  # heard with the other couplings silent, because they drown it

    @property
    def off(self) -> float:
        return abs(self.found - self.order)


def lines(seed: int, turns: float = 60, wobble: float = 0.08) -> list[Line]:
    """Every line of one random machine that has room to itself."""
    m = random_case(seed, seed % 4 + 1)[0]
    expected, others = theory(m), crowd(m)
    apart = lambda order: np.abs(others - order)[np.abs(others - order) > 1e-4].min(initial=1.0)
    expected = [line for line in expected if apart(line[2]) > 4 / turns]
    if not expected:
        return []
    hz = min(2.0, 400 / max(order for _, _, order in expected))
    t, x = cranked(turns / hz, hz, wobble)
    angles = m.motion(x * driving_way(m))
    voice = replace(Voice.plain(seed), eccentric=0.1, spacing=0.0)
    hear = lambda m: spectra(synthesize(m, t, angles, DRY, seed, voice=voice), t, x / (2 * np.pi))
    together, single, out = hear(m), {}, []
    for i, kind, order in expected:
        found, above = _line(together, order, hz, turns)
        if drowned := above < 10 and len(m.couplings) > 1:
            if i not in single:
                single[i] = hear(replace(m, shafts=tuple(s for s in m.shafts if s.name in _members(m.couplings[i])), couplings=m.couplings[i : i + 1], input=_members(m.couplings[i])[0]))
            found, above = _line(single[i], order, hz, turns)
        out.append(Line(seed, kind, order, found, above, drowned))
    return out


def _members(c) -> list[str]:
    return [k for k in ((c.sun, c.ring, c.carrier) if isinstance(c, Planetary) else (c.a, c.b)) if k != "ground"]


def _line(heard: tuple, order: float, hz: float, turns: float) -> tuple[float, float]:
    orders, itself, knocks = heard
    level = itself if order * hz > 150 else knocks  # the phone and the case let little of a lower tone through
    near = np.flatnonzero(np.abs(orders - order) < 1.5 / turns)
    i = near[np.argmax(level[near])]
    a, b, c = level[i - 1 : i + 2]
    around = np.median(level[np.abs(orders - order) < 20 / turns])
    return float(orders[i] + 0.5 * (a - c) / (a - 2 * b + c) * orders[1]), float(b - around)


def run_orders(seed: int, count: int) -> None:
    rows = [line for s in range(seed, seed + count) for line in lines(s)]
    for alone in (False, True):
        for kind in ("tone", "sideband", "planets"):
            some = [r for r in rows if r.kind == kind and r.alone == alone]
            if some:
                off = np.array([r.off for r in some])
                where = "with the other couplings silent" if alone else "in the whole machine's sound"
                print(f"{kind:9s} {len(off):4d} {where}: off by {np.median(off):.5f} orders, at most {off.max():.4f}. At least {min(r.above_db for r in some):.0f} dB above the rest")
    bad = [r for r in rows if r.off > 0.01 or r.above_db < 10]
    heard = len({r.seed for r in rows})
    print(f"{count} machines, {heard} with lines that stand alone. {len(rows)} lines, {len(bad)} missing or over 0.01 orders off (synthetic)")
    for r in bad[:20]:
        print("  ", r)


# Every Recording field, measured back


def measured_noise(noise_db: float, seed: int) -> float:
    """3 seconds of a machine that stands still, then 7 while it turns."""
    m = wheels(45, 15)
    t, x = cranked(10, 1.5, 0.08, before=3)
    sound = synthesize(m, t, m.motion(x), Recording(noise_db=noise_db, knocks_per_s=0), seed).astype(float)
    still = np.mean(sound[RATE // 10 : 3 * RATE - RATE // 10] ** 2)
    return float(10 * np.log10(still / (np.mean(sound**2) - still)))


def measured_echo(echo_s: float, seed: int) -> float:
    """Stop the crank dead and time how the sound dies away: Schroeder's backward sum, from -5 to -25 dB."""
    m = wheels(45, 15)
    t, x = cranked(2 + 1.5 * echo_s, 1.5, 0.08)
    voice = replace(Voice.ordinary(seed), loss=0.1)
    sound = synthesize(m, t, m.motion(np.minimum(x, x[round(2 / STEP)])), replace(DRY, echo_s=echo_s, unevenness=0.25), seed, voice=voice)
    band = sosfiltfilt(butter(3, [1500, 7000], "bandpass", fs=RATE, output="sos"), sound.astype(float))
    left = np.cumsum(band[round(2.03 * RATE) :][::-1] ** 2)[::-1]
    db = 10 * np.log10(left / left[0] + 1e-15)
    fit = np.flatnonzero((db < -5) & (db > -25))
    return float(-60 / np.polyfit(fit / RATE, db[fit], 1)[0])


def measured_suppression(most_db: float, seed: int) -> float:
    """A belt makes no sound, so this is a steady room, with and without the suppressor."""
    t, x = cranked(8, 1.5)
    rec = Recording(knocks_per_s=0)
    without, with_it = (synthesize(BELT, t, BELT.motion(x), replace(rec, suppression_db=s), seed)[2 * RATE :] for s in (0, most_db))
    return float(-20 * np.log10(np.std(with_it) / np.std(without)))


def measured_gain(most_db: float, seed: int) -> float:
    """Still for 8 seconds, then turning. The furthest the level is moved, up or down."""
    m = wheels(45, 15)
    t, x = cranked(16, 1.5, 0.08, before=8)
    without, with_it = (
        synthesize(m, t, m.motion(x), Recording(noise_db=-45, knocks_per_s=0, gain_db=g), seed).astype(float)[: 15 * RATE].reshape(150, -1)
        for g in (0, most_db)
    )
    return float(np.abs(10 * np.log10(np.mean(with_it**2, axis=1) / np.mean(without**2, axis=1))).max())


def measured_unevenness(unevenness: float, seed: int) -> float:
    """How much the knocks of 48 teeth differ, each averaged over all 17 teeth it meets. Taken before the phone, whose
    limiter flattens the hardest knocks of a machine this slow."""
    m, slot = wheels(48, 17), 2000  # samples from one tooth to the next at half a turn a second, a whole number
    t, x = cranked(34, 0.5)
    voice = replace(Voice.plain(seed), hum_db=-200, spacing=0.0)
    sound = np.abs(alone(m, t, m.motion(x), replace(DRY, unevenness=unevenness), voice, seed, seed, 34 * RATE)[0])
    knock = int(sound.reshape(-1, slot).mean(axis=0).argmax())
    sound = np.roll(sound, RATE // 200 - knock)  # cut 5 ms before each knock, or one tooth's ring counts for the next
    each = sound.reshape(17, 48, slot).max(axis=2).mean(axis=0)
    return float(each.std(ddof=1) / each.mean())


def counted_knocks(per_second: float, seed: int, seconds: float = 20) -> int:
    t, x = cranked(seconds, 1.0)
    sound = synthesize(BELT, t, BELT.motion(x), Recording(noise_db=-60, knocks_per_s=per_second), seed).astype(float)
    energy = np.mean(sound[: len(sound) // 480 * 480].reshape(-1, 480) ** 2, axis=1)
    rises = np.flatnonzero((energy[1:] > 10 * energy[:-1]) & (energy[1:] > 100 * np.median(energy)))
    return int(np.sum(np.diff(rises, prepend=-10) > 3))  # a thud that starts late in a 10 ms block rises twice


def measured_bitrate(bitrate: int, seed: int) -> float:
    m = wheels(45, 15)
    t, x = cranked(8, 1.5, 0.08)
    file = encode_aac(synthesize(m, t, m.motion(x), Recording(), seed), bitrate)
    with av.open(file) as f:
        return 8 * sum(p.size for p in f.demux(audio=0)) / 8


def run_fields(seed: int, count: int) -> None:
    seeds = range(seed, seed + count)
    for name, measure, values, unit in (
        ("noise_db", measured_noise, (-25, -10, 0), "dB"),
        ("echo_s", measured_echo, (0.15, 0.3, 0.6), "s"),
        ("suppression_db", measured_suppression, (6, 12, 18), "dB"),
        ("gain_db", measured_gain, (6, 12), "dB"),
        ("unevenness", measured_unevenness, (0.1, 0.25, 0.4), ""),
        ("bitrate", measured_bitrate, (64_000, 128_000, 192_000), "bits a second"),
    ):
        for value in values:
            got = np.array([measure(value, s) for s in seeds])
            print(f"{name:15s} set {value:<8g} measured {got.mean():.4g} {unit} (from {got.min():.4g} to {got.max():.4g}, {count} seeds, synthetic)", flush=True)
    found = sum(counted_knocks(0.4, s) for s in range(seed, seed + 20))
    print(f"{'knocks_per_s':15s} set 0.4      counted {found} in 20 x 20 s, expected 160 give or take {2 * 160**0.5:.0f} (synthetic)")


# What fools the simple pipeline


def machine(seed: int) -> tuple[Mechanism, float]:
    """The same kind of machine and speed as benchmarks/score.py uses."""
    m = random_mechanism(np.random.default_rng(seed))
    return m, min(1.5, 7 / abs(m.speeds()["output"]))


def watched(seed: int) -> tuple[Mechanism, np.ndarray, dict, Evidence]:
    """One machine filmed and tracked once, with the simple generator. Only its sound changes after that."""
    m, hz = machine(seed)
    folder = DATA / "acoustics" / f"watched-{code_of(simple.make_clip, stages.track, random_mechanism)}" / f"{seed:05d}"
    if not (folder / "tracked.json").exists():
        simple.make_clip(m, folder, shot=Shot(crank_hz=hz), recording=QUIET, seed=seed, name=folder.name)
        stages.track(Clip.open(folder)).save(folder / "tracked.json")
    placed = simple.place(m)
    t, angles = simple.simulate(placed, Shot().seconds, hz, seed)
    return placed, t, angles, Evidence.load(folder / "tracked.json")


def faults(seed: int, m: Mechanism) -> dict[str, tuple[Voice, Recording]]:
    """One thing wrong at a time, on top of a machine without traps in a quiet room."""
    plain, ordinary = Voice.plain(seed), Voice.ordinary(seed)
    first = m.couplings[0].teeth_a
    cut = int(np.random.default_rng([seed, 2]).choice([g for g in range(8, 81) if g != first]))
    poor = Recording(noise_db=-5, echo_s=0.5, unevenness=0.25, knocks_per_s=0.8, suppression_db=10, bitrate=64_000)
    return {
        "nothing": (plain, QUIET),
        "trap: two equal contacts per tooth": (replace(plain, second=1.0, second_at=0.5), QUIET),
        "trap: second contact at half strength": (replace(plain, second=0.5, second_at=0.5), QUIET),
        "trap: every other tooth strong (0.7)": (replace(plain, alternation=0.7), QUIET),
        "trap: off centre by 0.2 teeth": (replace(plain, eccentric=0.2), QUIET),
        "trap: off centre by 0.38 teeth": (replace(plain, eccentric=0.38), QUIET),
        "trap: case 20 dB louder at twice the tone": (replace(plain, twice_db=20.0), QUIET),
        "trap: machining marks": (replace(plain, machining=cut), QUIET),
        "teeth: perfectly even": (plain, replace(QUIET, unevenness=0.0)),
        "teeth: very uneven (0.4)": (plain, replace(QUIET, unevenness=0.4)),
        "noise: -10 dB": (plain, replace(QUIET, noise_db=-10)),
        "noise: 0 dB": (plain, replace(QUIET, noise_db=0)),
        "echo: 0.7 s": (plain, replace(QUIET, echo_s=0.7)),
        "bumps: 2 a second": (plain, replace(QUIET, knocks_per_s=2)),
        "suppressor: 14 dB": (plain, replace(QUIET, suppression_db=14)),
        "automatic gain: 12 dB": (plain, replace(QUIET, gain_db=12)),
        "sound 40 ms late": (plain, replace(QUIET, delay_s=0.04)),
        "AAC at 64 kb/s": (plain, replace(QUIET, bitrate=64_000)),
        "ordinary machine, quiet room": (ordinary, QUIET),
        "plain machine, poor recording": (plain, poor),
        "ordinary machine, poor recording": (ordinary, poor),
    }


SIMPLE = "the simple generator's sound, quiet room"


def judge(seed: int) -> list[dict]:
    """Every row of the table for one machine."""
    m, t, angles, tracked = watched(seed)
    rows = []
    for name, (voice, rec) in {SIMPLE: (None, QUIET), **faults(seed, m)}.items():
        if voice is None:
            sound = simple.synthesize(m, t, angles, rec, seed + 1, seed)
        else:
            step = t[1] - t[0]
            before = np.arange(-round(0.1 / step), 0) * step  # as job 01's generator does, so a late sound starts with real sound
            sound = synthesize(m, np.append(before, t), {k: np.append(np.full(len(before), v[0]), v) for k, v in angles.items()}, rec, seed + 1, seed, voice)
            start = round((0.1 - rec.delay_s) * RATE)
            sound = sound[start : start + round(Shot().seconds * RATE)]
        heard = Sound(through_aac(sound, rec.bitrate), RATE, 0.0)
        posterior = infer([stages.listen(SimpleNamespace(sound=lambda: heard), tracked)])
        rows.append({"seed": seed, "row": name, **verdict(m, posterior)})
    return rows


def verdict(m: Mechanism, posterior) -> dict:
    teeth = lambda m: tuple((c.teeth_a, c.teeth_b, c.kind) for c in m.couplings)
    match = [h for h in posterior.hypotheses if teeth(h.mechanism) == teeth(m)]
    if not posterior.hypotheses:
        return {"right": False, "sure": 0.0, "true": teeth(m), "answer": (), "scale": None}
    best = posterior.best.mechanism
    scale = [b.teeth_a / a.teeth_a for a, b in zip(m.couplings, best.couplings)] if len(m.couplings) == len(best.couplings) else None
    return {
        "right": bool(match) and match[0].group == posterior.best.group,
        "sure": posterior.group_probability(posterior.best.group),
        "true": teeth(m), "answer": teeth(best), "scale": scale,
    }


def run_traps(seed: int, count: int, workers: int) -> None:
    with heavy_job(), ProcessPoolExecutor(workers) as pool:
        started = time.perf_counter()
        rows = []
        for done in pool.map(judge, range(seed, seed + count)):
            rows += done
            print(f"{len(rows)} rows after {time.perf_counter() - started:.0f} s", flush=True)
    _saved(seed, count).write_text(json.dumps(rows, indent=1), encoding="utf-8")
    print_traps(rows)


def _saved(seed: int, count: int) -> Path:
    return DATA / "acoustics" / f"traps-{seed}-{count}.json"


def print_traps(rows: list[dict]) -> None:
    """`right` is the true train in the top group. `crank` only asks for the crank gear's teeth in the best answer."""
    names = list(dict.fromkeys(r["row"] for r in rows))
    one = [r["seed"] for r in rows if r["row"] == "nothing" and len(r["true"]) == 1]
    base = {r["seed"]: r["right"] for r in rows if r["row"] == "nothing"}
    print(f"\n{'fault':42s} right  1 mesh 2 mesh  lost gained  sure  crank doubled halved   ({len(base)} machines, synthetic)")
    for name in names:
        some = [r for r in rows if r["row"] == name]
        lost = sum(base[r["seed"]] and not r["right"] for r in some)
        gained = sum(r["right"] and not base[r["seed"]] for r in some)
        near = lambda k: sum(bool(r["scale"]) and any(abs(s - k) < 0.01 for s in r["scale"]) for r in some)
        few, many = ([r["right"] for r in some if (r["seed"] in one) == single] for single in (True, False))
        crank = sum(bool(r["answer"]) and r["answer"][0][0] == r["true"][0][0] for r in some)
        print(
            f"{name:42s} {sum(few + many):2d}/{len(some)} {sum(few):3d}/{len(few):<3d}{sum(many):3d}/{len(many):<3d} {lost:4d} {gained:4d}"
            f"   {np.mean([r['sure'] for r in some]):4.0%} {crank:5d} {near(2):6d} {near(0.5):6d}"
        )
    trains = [machine(s)[0] for s in base]
    doubles = sum(all(2 * n <= 80 for c in m.couplings for n in (c.teeth_a, c.teeth_b)) for m in trains)
    halves = sum(all(n % 2 == 0 and n >= 16 for c in m.couplings for n in (c.teeth_a, c.teeth_b)) for m in trains)
    print(f"The search allows 8 to 80 teeth, so {doubles} of these machines can be read as doubled and {halves} as halved.")


# Speed and listening


def run_speed(count: int) -> None:
    m = Mechanism(
        (Shaft("crank", True), Shaft("s1", False), Shaft("s2", False), Shaft("output", True)),
        (Mesh("crank", "s1", 48, 16, "chain", 0.01), Planetary("s2", "s1", "ground", 12, 48, 5, 0.01), Clutch("s2", "output")),
    )
    t, x = cranked(10, 1.0, 0.08)
    angles = m.motion(-x)
    angles["output"] = angles["output"] + 2 * np.pi * t * (m.speeds()["output"] > 0)
    rec, took = Recording(suppression_db=10, gain_db=10, knocks_per_s=1, echo_s=0.6), []
    for seed in range(count):
        started = time.perf_counter()
        synthesize(m, t, angles, rec, 2900 + seed)
        took.append(time.perf_counter() - started)
    print(f"10 s of sound from a chain, five planets and a clutch, with every phone effect: median {np.median(took):.2f} s, worst {max(took):.2f} s of {count}")


def run_wav(seed: int) -> None:
    folder = DATA / "acoustics" / "wav"
    folder.mkdir(parents=True, exist_ok=True)
    m = Mechanism((Shaft("crank", True), Shaft("s1", False), Shaft("output", True)), (Mesh("crank", "s1", 48, 16, backlash=0.01), Mesh("s1", "output", 36, 12, backlash=0.02)))
    some = ("nothing", "contacts per tooth", "tooth strong", "0.38", "twice", "marks", "0.7 s", "suppressor", "ordinary")
    examples = {name: (m, *v) for name, v in faults(seed, m).items() if any(k in name for k in some)}
    planets = Mechanism((Shaft("crank", True), Shaft("output", True)), (Planetary("output", "ground", "crank", 14, 46, 3, 0.02),))
    chain = Mechanism((Shaft("crank", True), Shaft("s1", False), Shaft("output", True)), (Mesh("crank", "s1", 44, 16, "chain", 0.02), Clutch("s1", "output")))
    ordinary = Voice.ordinary(seed)
    for name, machine_, action in (("planets", planets, "crank_steady"), ("bike running on", chain, "coast"), ("coasting to a stop", m, "coast"), ("back and forth", m, "reverse")):
        examples[name] = machine_, replace(ordinary, ratchet=30), Recording(), action
    for name, (machine_, voice, rec, *action) in examples.items():
        run = simulate(machine_, Shot(*(action or ["crank_steady"]), crank_hz=0.4 if action == ["reverse"] else 1.0), seed)
        sound = through_aac(synthesize(run.mechanism, run.t, run.angles, rec, seed, voice=voice), rec.bitrate)
        file = folder / f"{re.sub('[^a-z0-9]+', '-', name.lower()).strip('-')}.wav"
        with wave.open(str(file), "wb") as f:
            f.setnchannels(1), f.setsampwidth(2), f.setframerate(RATE)
            f.writeframes((np.clip(sound, -1, 1) * 32767).astype("<i2").tobytes())
        print(file)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", choices=("orders", "fields", "speed", "traps", "table", "wav"))
    parser.add_argument("--seed", type=int)
    parser.add_argument("--count", type=int)
    parser.add_argument("--workers", type=int, default=2)
    args = parser.parse_args()
    first = {"orders": 2800, "fields": 2700, "speed": 2900, "traps": 2900, "table": 2900, "wav": 2950}[args.what] if args.seed is None else args.seed
    count = args.count or {"orders": 100, "fields": 8, "speed": 10, "traps": 20, "table": 20, "wav": 1}[args.what]
    if args.what in ("orders", "fields"):
        with heavy_job():
            (run_orders if args.what == "orders" else run_fields)(first, count)
    elif args.what == "traps":
        run_traps(first, count, args.workers)
    elif args.what == "table":
        print_traps(json.loads(_saved(first, count).read_text(encoding="utf-8")))
    elif args.what == "speed":
        run_speed(count)
    else:
        run_wav(first)


if __name__ == "__main__":
    main()
