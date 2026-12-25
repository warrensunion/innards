"""Check the synthetic gear sound against theory, and see what fools the simple pipeline.

    python benchmarks/acoustics.py orders      lines and sidebands of 100 machines, against their tooth counts
    python benchmarks/acoustics.py fields      every Recording field, measured back from the sound
    python benchmarks/acoustics.py speed       how long ten seconds of sound take
    python benchmarks/acoustics.py traps       how often the simple pipeline is right with each trap and each fault
    python benchmarks/acoustics.py wav         examples to listen to, in data/acoustics/

All numbers are synthetic. Tune on seeds 2100 to 2699. The defaults are the seeds kept for reporting.
"""

from __future__ import annotations

import argparse
import json
import time
import wave
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, replace
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace

import innards  # noqa: F401  first, because it notes when the program started
import av
import numpy as np
from scipy.fft import rfft
from scipy.signal import butter, sosfilt, sosfiltfilt

from innards.acoustics import RATE, Voice, synthesize, through_aac
from innards.acoustics.phone import encode_aac
from innards.clip import Clip, Sound
from innards.generator.cases import random_case
from innards.generator.simulate import driving_way
from innards.heavy import heavy_job
from innards.mechanism import Clutch, Mechanism, Mesh, Planetary, Shaft
from innards.shot import Recording, Shot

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


PER_TURN = 1400  # points at which a turn is sampled, enough for 700 cycles


def spectra(sound: np.ndarray, t: np.ndarray, turns: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Cycles per turn, and in dB the power of the sound itself and of its loudness between 1 and 6 kHz."""
    clock = t[0] + np.arange(len(sound)) / RATE
    turned = np.interp(clock, t, np.abs(turns))
    even = np.arange(turned[0], turned[-1], 1 / PER_TURN)
    when, size = np.interp(even, turned, clock), 8 * len(even)
    knocks = np.abs(sosfilt(butter(3, [1000, 6000], "bandpass", fs=RATE, output="sos"), sound))
    out = []
    for signal in (sound, knocks):
        low = sosfiltfilt(butter(3, 1500, "lowpass", fs=RATE, output="sos"), signal)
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
    """How much the knocks of 45 teeth differ, each averaged over all 16 teeth it meets."""
    m = wheels(45, 16)
    t, x = cranked(32, 0.5)
    voice = replace(Voice.plain(seed), hum_db=-200, spacing=0.0)
    sound = np.abs(synthesize(m, t, m.motion(x), replace(DRY, unevenness=unevenness), seed, voice=voice))
    each = sound[: len(sound) // (45 * 16) * 45 * 16].reshape(16, 45, -1).max(axis=2).mean(axis=0)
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
