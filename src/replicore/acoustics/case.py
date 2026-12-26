"""How a plastic case rings when a tooth knocks on it from inside."""

from __future__ import annotations

import numpy as np
from scipy.signal import sosfilt

from .phone import RATE
from .voice import Voice

STIFFNESS, DENSITY, POISSON = 2.3e9, 1050.0, 0.35  # Pa and kg/m^3, of ABS. GUESS
TOP = 10_000.0
LONGEST = 0.35  # seconds; only a mode or two under 200 Hz rings on for longer


class Case:
    """The modes of a flat plate held at its edges: https://arxiv.org/html/2409.09929v1. Every coupling pushes on its own
    place and so rings them in its own mixture. What reaches the phone is the wall's acceleration."""

    def __init__(self, voice: Voice, rng: np.random.Generator):
        w, h, d = voice.case_m
        speed = np.sqrt(STIFFNESS * d**2 / (12 * (1 - POISSON**2) * DENSITY))
        x, y = np.meshgrid(np.arange(1, 200), np.arange(1, 200))
        f = np.pi / 2 * speed * ((x / w) ** 2 + (y / h) ** 2)
        some = f < TOP
        self.x, self.y, self.f = x[some], y[some], f[some]
        self.t = np.arange(int(LONGEST * RATE)) / RATE
        self.side = rng.choice([-1.0, 1.0], len(self.f)) * rng.uniform(0.3, 1.0, len(self.f))  # how each mode reaches the phone
        fade = np.minimum(1, (LONGEST - self.t) / 0.05)
        self.modes = np.exp(-np.pi * voice.loss * self.f[:, None] * self.t) * np.sin(2 * np.pi * self.f[:, None] * self.t) * fade

    def rings(self, rng: np.random.Generator) -> np.ndarray:
        """The sound of one knock at one place."""
        x, y = rng.uniform(0.1, 0.9, 2)
        return self._mix(np.sin(np.pi * self.x * x) * np.sin(np.pi * self.y * y))

    def loudness(self, pulse_s: float) -> float:
        """Of one ordinary knock at an ordinary place: the root of its energy."""
        softer = np.abs(np.cos(np.pi * self.f * pulse_s) / (1 - (2 * self.f * pulse_s) ** 2 + 1e-12))  # a half-sine's spectrum
        return float(np.sqrt(np.sum(self._mix(softer * 0.5) ** 2)))

    def _mix(self, shape: np.ndarray) -> np.ndarray:
        return (shape * self.side * self.f / 1000) @ self.modes / np.sqrt(len(self.f))


def louder_at(sound: np.ndarray, hz: float, db: float, loss: float = 0.05) -> np.ndarray:
    """The same sound from a case with one more resonance, which lifts what is at `hz` by `db`."""
    w = np.tan(np.pi * hz / RATE)
    gain, q = 10 ** (db / 20), 1 / loss
    a0 = 1 + w / q + w * w
    b = np.array([1 + gain * w / q + w * w, 2 * (w * w - 1), 1 - gain * w / q + w * w]) / a0
    a = np.array([a0, 2 * (w * w - 1), 1 - w / q + w * w]) / a0
    return sosfilt(np.concatenate([b, a])[None], sound)
