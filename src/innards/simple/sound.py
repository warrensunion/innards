"""Sound of a gear train, made from the angle of every shaft.

Each tooth contact is a small knock whose strength depends on which two teeth meet, so uneven gears produce sidebands
at their own shaft speeds. The knocks ring the case, and a smoother hum follows the mesh phase.
"""

from __future__ import annotations

import numpy as np
from scipy.signal import butter, fftconvolve, sosfilt

from ..mechanism import Mechanism
from ..shot import Recording

RATE = 48_000


def synthesize(
    m: Mechanism, t: np.ndarray, angles: dict[str, np.ndarray], rec: Recording, seed: int, machine_seed: int | None = None
) -> np.ndarray:
    """t and angles are the simulated motion (any regular rate). Returns mono float32 at 48 kHz from t[0] to t[-1].

    `machine_seed`, or `seed` without one, decides how uneven its teeth are and how its case rings."""
    rng = np.random.default_rng(seed)
    machine = rng if machine_seed is None else np.random.default_rng([machine_seed, 2])  # 2, because the motion is drawn from the same seeds
    n = int((t[-1] - t[0]) * RATE)
    clock = t[0] + np.arange(n) / RATE
    impulses, hum = np.zeros(n), np.zeros(n)
    for c in m.couplings:
        phase_a = np.interp(clock, t, angles[c.a]) / (2 * np.pi)  # turns of shaft a
        phase_b = np.interp(clock, t, angles[c.b]) / (2 * np.pi)
        teeth = phase_a * c.teeth_a
        count = np.floor(teeth).astype(int)
        hits = np.flatnonzero(np.diff(count)) + 1
        speed = np.abs(np.gradient(teeth, 1 / RATE))
        strength_a = 1 + rec.unevenness * machine.standard_normal(c.teeth_a)
        strength_b = 1 + rec.unevenness * machine.standard_normal(c.teeth_b)
        on_b = np.floor(phase_b * c.teeth_b + 0.5).astype(int)
        size = strength_a[count[hits] % c.teeth_a] * strength_b[on_b[hits] % c.teeth_b]
        impulses[hits] += size * speed[hits] / 100 * (1 + 0.15 * rng.standard_normal(len(hits)))
        for k, level in ((1, 1.0), (2, 0.5), (3, 0.3)):
            hum += 0.02 * level * np.cos(2 * np.pi * k * teeth + rng.uniform(0, 2 * np.pi)) * speed / 100
    dry = fftconvolve(impulses, _case(machine))[:n] + hum
    dry /= np.sqrt(np.mean(dry**2)) + 1e-12
    if rec.echo_s > 0:
        dry = fftconvolve(dry, _room(rec.echo_s, rng))[:n]
        dry /= np.sqrt(np.mean(dry**2)) + 1e-12
    background = _pink(n, rng) * 10 ** (rec.noise_db / 20)
    for start in rng.uniform(0, n / RATE, rng.poisson(rec.knocks_per_s * n / RATE)):
        i = int(start * RATE)
        bump = fftconvolve(rng.standard_normal(2400) * np.exp(-np.arange(2400) / 300), _case(rng))[: n - i]
        background[i : i + len(bump)] += 3 * bump / (np.abs(bump).max() + 1e-12)
    mix = sosfilt(butter(2, [90, 16_000], "bandpass", fs=RATE, output="sos"), dry + background)
    return np.tanh(0.8 * mix / (4 * np.std(mix))).astype(np.float32)


def _case(rng: np.random.Generator) -> np.ndarray:
    """Impulse response of a small plastic case: a few damped modes between 400 Hz and 7 kHz."""
    t = np.arange(int(0.04 * RATE)) / RATE
    freqs = np.exp(rng.uniform(np.log(400), np.log(7000), 7))
    decay = rng.uniform(0.002, 0.008, 7)
    gain = rng.uniform(0.3, 1.0, 7)
    return sum(g * np.exp(-t / d) * np.sin(2 * np.pi * f * t) for f, d, g in zip(freqs, decay, gain))


def _room(rt60: float, rng: np.random.Generator) -> np.ndarray:
    t = np.arange(int(rt60 * RATE)) / RATE
    tail = rng.standard_normal(len(t)) * 10 ** (-3 * t / rt60)
    tail *= 0.5 / np.sqrt(np.sum(tail**2))
    tail[0] += 1.0
    return tail


def _pink(n: int, rng: np.random.Generator) -> np.ndarray:
    spectrum = np.fft.rfft(rng.standard_normal(n))
    f = np.fft.rfftfreq(n, 1 / RATE)
    x = np.fft.irfft(spectrum / np.sqrt(np.maximum(f, 20)), n)
    return x / np.std(x)
