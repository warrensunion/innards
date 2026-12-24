"""A clip on disk: one media file, plus a small JSON file saying what was filmed.

    <clip folder>/
        clip.mp4 (or .mov)   the phone's file, untouched
        clip.json            ClipInfo
        truth.json           synthetic clips only; read it only to score, never to infer

Times are seconds from the first video frame, using the file's own timestamps, never frame_index / fps.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import Iterator, Literal, get_args

import av
import numpy as np

from .media import ClipError, open_media, sound_frames, video_frames

MAX_INFO_BYTES = 64_000

Action = Literal["crank_steady", "crank_slow", "reverse", "coast", "hold_output", "hang_weight"]


@dataclass(frozen=True)
class VisiblePart:
    """A moving part someone can point at in the first frame. Coordinates are pixels, x right, y down."""

    name: str  # the shaft it is fixed to, such as "crank" or "output"
    centre: tuple[float, float]
    radius: float
    kind: Literal["rotation", "slide"] = "rotation"


@dataclass(frozen=True)
class ClipInfo:
    object: str
    action: Action = "crank_steady"
    parts: tuple[VisiblePart, ...] = ()
    synthetic: bool = False
    use: Literal["fit", "score"] = "fit"  # a "score" clip must never reach inference
    slow_motion: float = 1.0  # file seconds per real second for the picture: 8 for 240 fps stored as 30, 1 for real time
    slow_audio: float = 1.0  # the same for the sound; phones differ on whether they stretch it too
    readout_s: float = 0.0  # rolling shutter: seconds between reading the first and last row of a frame
    weight_kg: float | None = None  # hang_weight clips: the mass, and the radius it hangs at
    weight_radius_m: float | None = None
    notes: str = ""


@dataclass(frozen=True)
class Sound:
    samples: np.ndarray  # mono float32 in [-1, 1]
    rate: float  # samples per real second, so stretched sound comes back at its true pitch
    start: float  # clip time of the first sample, in seconds

    @property
    def t(self) -> np.ndarray:
        return self.start + np.arange(len(self.samples)) / self.rate


@dataclass(frozen=True)
class Clip:
    folder: Path
    info: ClipInfo = field(default_factory=lambda: ClipInfo(object="unknown"))

    @staticmethod
    def open(folder: str | Path) -> Clip:
        folder = Path(folder)
        return Clip(folder, read_info(folder / "clip.json"))

    def save_info(self) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        (self.folder / "clip.json").write_text(json.dumps(asdict(self.info), indent=2), encoding="utf-8")

    @property
    def media(self) -> Path:
        for name in ("clip.mp4", "clip.mov"):
            if (self.folder / name).is_file():
                return self.folder / name
        raise ClipError(f"There is no clip.mp4 or clip.mov in {self.folder}.")

    def frames(self, gray: bool = False) -> Iterator[tuple[float, np.ndarray]]:
        """(time, image) for each frame, one at a time so long clips don't fill memory. RGB unless gray."""
        with open_media(self.media) as f:
            first = None
            for frame in video_frames(f):
                first = frame.time if first is None else first
                yield (frame.time - first) / self.info.slow_motion, frame.to_ndarray(format="gray" if gray else "rgb24")

    def sound(self) -> Sound:
        with open_media(self.media) as f:
            video = f.streams.video[0] if f.streams.video else None
            video_start = float((video.start_time or 0) * video.time_base) if video else 0.0
            first, rate, chunks, to_mono = None, 0, [], None
            for frame in sound_frames(f):
                if to_mono is None:
                    first, rate = frame.time or 0.0, frame.sample_rate
                    to_mono = av.AudioResampler(format="flt", layout="mono", rate=rate)
                chunks += [r.to_ndarray()[0] for r in to_mono.resample(frame)]
            if to_mono is None:
                raise ClipError("This clip has no sound. Film it again with the microphone on.")
            chunks += [r.to_ndarray()[0] for r in to_mono.resample(None)]
        slow = self.info.slow_audio
        return Sound(np.concatenate(chunks).astype(np.float32, copy=False), rate * slow, (first - video_start) / slow)


def read_info(path: Path) -> ClipInfo:
    """Read clip.json, checking every field, so a wrong value is reported by name and not found out later."""
    try:
        if path.stat().st_size > MAX_INFO_BYTES:
            raise ClipError(f"clip.json is too big (at most {MAX_INFO_BYTES // 1000} KB).")
        raw = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ClipError(f"There is no clip.json in {path.parent}.") from None
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as e:
        raise ClipError("clip.json can't be read. It has to be plain JSON.") from e
    raw = _fields("clip.json", raw, ClipInfo)
    checks = {
        "object": lambda v: _text(v, 200),
        "action": lambda v: v in get_args(Action),
        "parts": lambda v: isinstance(v, list) and len(v) <= 20,
        "synthetic": lambda v: isinstance(v, bool),
        "use": lambda v: v in ("fit", "score"),
        "slow_motion": lambda v: _number(v, 0.1, 100),
        "slow_audio": lambda v: _number(v, 0.1, 100),
        "readout_s": lambda v: _number(v, 0, 0.1),
        "weight_kg": lambda v: v is None or _number(v, 0, 100),
        "weight_radius_m": lambda v: v is None or _number(v, 0, 5),
        "notes": lambda v: _text(v, 10_000),
    }
    _check("clip.json", raw, checks)
    parts = tuple(_part(p) for p in raw.get("parts", ()))
    if len({p.name for p in parts}) < len(parts):
        raise ClipError("clip.json: two parts have the same name.")
    return ClipInfo(**{**raw, "parts": parts})


def _part(raw) -> VisiblePart:
    raw = _fields("clip.json, parts", raw, VisiblePart)
    checks = {
        "name": lambda v: _text(v, 40) and re.fullmatch(r"[A-Za-z][\w-]*", v),
        "centre": lambda v: isinstance(v, list) and len(v) == 2 and all(_number(x, -10_000, 10_000) for x in v),
        "radius": lambda v: _number(v, 1, 10_000),
        "kind": lambda v: v in ("rotation", "slide"),
    }
    _check("clip.json, parts", raw, checks)
    return VisiblePart(**{**raw, "centre": tuple(raw["centre"])})


def _fields(where: str, raw, kind: type) -> dict:
    if not isinstance(raw, dict):
        raise ClipError(f"{where}: expected named fields in curly brackets.")
    known = {f.name: f for f in fields(kind)}
    unknown = [k for k in raw if k not in known]
    if unknown:
        raise ClipError(f"{where}: there is no field called {unknown[0][:40]!r}. The fields are {', '.join(known)}.")
    needed = {"object"} if kind is ClipInfo else {"name", "centre", "radius"}
    if needed - raw.keys():
        raise ClipError(f"{where}: {sorted(needed - raw.keys())[0]} is missing.")
    return raw


def _check(where: str, raw: dict, checks: dict) -> None:
    for name, value in raw.items():
        if not checks[name](value):
            raise ClipError(f"{where}: {name} can't be {str(value)[:60]}.")


def _text(value, longest: int) -> bool:
    return isinstance(value, str) and len(value) <= longest


def _number(value, low: float, high: float) -> bool:
    return type(value) in (int, float) and math.isfinite(value) and low <= value <= high
