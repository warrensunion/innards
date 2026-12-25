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
from dataclasses import replace
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace

import innards  # noqa: F401  first, because it notes when the program started
import numpy as np
from scipy.signal import butter, sosfiltfilt

from innards.acoustics import RATE, Voice, synthesize, through_aac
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


def spectrum(sound: np.ndarray, t: np.ndarray, turns: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Power in dB against cycles per turn, for the sound as it is and not its loudness."""
    clock = t[0] + np.arange(len(sound)) / RATE
    turned = np.interp(clock, t, np.abs(turns))
    per_turn = 2 * 700
    low = sosfiltfilt(butter(6, 3000, "lowpass", fs=RATE, output="sos"), sound.astype(float))
    even = np.arange(turned[0], turned[-1], 1 / per_turn)
    x = np.interp(np.interp(even, turned, clock), clock, low) * np.hanning(len(even))
    size = 8 * len(even)
    return np.arange(size // 2 + 1) * per_turn / size, 20 * np.log10(np.abs(np.fft.rfft(x, size)) + 1e-12)


def theory(m: Mechanism) -> list[tuple[str, float]]:
    """Where lines have to be, from tooth counts and speeds alone: the tones, and next to them the off-centre gears."""
    s = {k: abs(v) for k, v in m.speeds().items()}
    signed = m.speeds() | {"ground": 0.0}
    out = []
    for c in m.couplings:
        if isinstance(c, Mesh) and c.kind not in ("belt", "friction"):
            tone = c.teeth_a * s[c.a]
            out += [("tone", h * tone) for h in (1, 2)]
            out += [("sideband", tone + side * s[k]) for k in (c.a, c.b) for side in (-1, 1)]
        elif isinstance(c, Planetary):
            # Evenly spaced planets cancel every line that isn't a multiple of their number:
            # https://comptes-rendus.academie-sciences.fr/mecanique/item/10.1016/j.crme.2017.10.001.pdf
            for j in range(-c.planets + 1, c.planets):
                if (c.teeth_ring + j) % c.planets == 0:
                    out.append(("planets", abs(c.teeth_ring * (signed[c.carrier] - signed[c.ring]) + j * signed[c.carrier])))
    return [(kind, order) for kind, order in out if 2 < order < 600]


def lines(seed: int, turns: float = 60, wobble: float = 0.08) -> list[tuple[str, float, float, float]]:
    """(kind, order expected, order found, dB above its surroundings) for one random machine."""
    m = random_case(seed, seed % 4 + 1)[0]
    expected = theory(m)
    if not expected:
        return []
    hz = min(2.0, 400 / max(o for _, o in expected))
    t, x = cranked(turns / hz, hz, wobble)
    x = x * driving_way(m)
    voice = replace(Voice.plain(seed), eccentric=0.1, spacing=0.0)
    orders, level = spectrum(synthesize(m, t, m.motion(x), DRY, seed, voice=voice), t, x / (2 * np.pi))
    width, out = 1 / turns, []
    for kind, order in expected:
        if min((abs(order - o) for _, o in expected if o != order), default=1) < 4 * width:
            continue  # two lines this close run together
        near = np.flatnonzero(np.abs(orders - order) < 1.5 * width)
        i = near[np.argmax(level[near])]
        around = level[np.abs(orders - order) < 0.45 * max(1, min(abs(v) for v in m.speeds().values()))]
        a, b, c = level[i - 1 : i + 2]
        found = orders[i] + 0.5 * (a - c) / (a - 2 * b + c) * (orders[1] - orders[0])
        out.append((kind, order, float(found), float(b - np.median(around))))
    return out


def run_orders(seed: int, count: int) -> None:
    rows = [(s, *line) for s in range(seed, seed + count) for line in lines(s)]
    silent = count - len({r[0] for r in rows})
    for kind in ("tone", "sideband", "planets"):
        off = np.array([abs(r[2] - r[3]) for r in rows if r[1] == kind])
        up = np.array([r[4] for r in rows if r[1] == kind])
        print(f"{kind:9s} {len(off):4d} lines, off by at most {off.max():.4f} orders (median {np.median(off):.5f}), least {up.min():.0f} dB above the rest")
    bad = [r for r in rows if abs(r[2] - r[3]) > 0.01 or r[4] < 10]
    print(f"{count} machines, {silent} without teeth to hear, {len(bad)} lines missing or over 0.01 orders off (synthetic)")
    for r in bad[:20]:
        print("  ", r)
