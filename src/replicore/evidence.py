"""What the video and audio stages hand to inference."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np


@dataclass(frozen=True)
class AngleTrack:
    """How one visible part moved. angle is unwrapped radians, or for a slide its position in radii of the part."""

    part: str
    t: np.ndarray
    angle: np.ndarray
    sigma: np.ndarray  # one standard deviation of each angle, independent between frames
    drift: float = 0.0  # slow error shared by neighbouring frames, one standard deviation, radians
    end_to_end: float | None = None  # error of the total angle, from a line through the clip. None when not worked out
    symmetry: int = 1  # the part looks the same after 1/symmetry of a turn, so fast motion may be aliased
    # Other readings of an aliased track: (extra turns per second, probability). Add 2 pi x extra x t to angle.
    aliases: tuple[tuple[float, float], ...] = ((0.0, 1.0),)
    centre: tuple[float, float] | None = None  # where the part turns about in the first frame, in pixels, from the picture itself
    radius: float | None = None  # and its size, in pixels
    direction: float | None = None  # for a slide, the way its position grows: radians counterclockwise from the right

    def at(self, t: np.ndarray) -> np.ndarray:
        return np.interp(t, self.t, self.angle)

    @property
    def turns(self) -> float:
        return 0.0 if self.direction is not None else float(np.ptp(self.angle) / (2 * np.pi))


@dataclass(frozen=True)
class OrderPeak:
    """A tone that keeps a fixed number of cycles per turn of the reference shaft."""

    order: float
    sigma: float
    snr_db: float


@dataclass(frozen=True)
class OrderSpectrum:
    """Sound power against cycles per turn of a visible shaft, in dB above the local noise floor.

    The whole curve goes to inference, not only the peaks, because a tone that should be there and isn't is evidence
    too, and faint sidebands are the only outside sign of a hidden shaft's speed.
    """

    reference: str
    orders: np.ndarray
    level_db: np.ndarray
    resolution: float  # width of one spectral line in orders, about 1 / turns filmed
    peaks: tuple[OrderPeak, ...] = ()

    def level_at(self, order: float) -> float:
        """Highest level within one line width of an order. -inf outside the measured range."""
        near = np.abs(self.orders - order) <= self.resolution
        return float(self.level_db[near].max()) if near.any() else float("-inf")


@dataclass(frozen=True)
class Measured:
    """A single number with its uncertainty, such as lost motion on reversal."""

    value: float
    sigma: float


@dataclass(frozen=True)
class Evidence:
    """Everything learned from one clip. Missing pieces stay empty; nothing is guessed to fill them."""

    clip: str
    action: str
    tracks: tuple[AngleTrack, ...] = ()
    spectra: tuple[OrderSpectrum, ...] = ()
    lost_motion: Measured | None = None  # crank angle in radians between reversing and the output following
    coast_viscous: Measured | None = None  # viscous friction / inertia at the crank, 1/s
    coast_coulomb: Measured | None = None  # dry friction / inertia at the crank, rad/s^2
    weight: tuple[float, float] | None = None  # kg and metres, as stated for a hang_weight clip
    inertia: Measured | None = None  # at the crank, kg m^2, which only a hung weight can give
    audio_delay: Measured | None = None  # seconds the sound lags the picture
    warnings: tuple[str, ...] = field(default=())

    def track(self, part: str) -> AngleTrack:
        return next(t for t in self.tracks if t.part == part)

    def save(self, path: Path) -> None:
        path.write_text(json.dumps(asdict(self), default=lambda a: a.tolist()), encoding="utf-8")

    @staticmethod
    def load(path: Path) -> Evidence:
        raw = json.loads(path.read_text(encoding="utf-8"))
        arrays = lambda d, keys: {k: np.asarray(v) if k in keys else v for k, v in d.items()}
        raw["tracks"] = tuple(
            AngleTrack(**{**arrays(t, ("t", "angle", "sigma")), "aliases": tuple(map(tuple, t["aliases"])), "centre": _pair(t.get("centre"))})
            for t in raw["tracks"]
        )
        raw["spectra"] = tuple(
            OrderSpectrum(**{**arrays(s, ("orders", "level_db")), "peaks": tuple(OrderPeak(**p) for p in s["peaks"])})
            for s in raw["spectra"]
        )
        for key in ("lost_motion", "coast_viscous", "coast_coulomb", "inertia", "audio_delay"):
            raw[key] = Measured(**raw[key]) if raw.get(key) else None
        raw["weight"] = _pair(raw.get("weight"))
        raw["warnings"] = tuple(raw["warnings"])
        return Evidence(**raw)


def _pair(v: list | None) -> tuple[float, float] | None:
    return tuple(v) if v else None
