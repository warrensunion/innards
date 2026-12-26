"""A clip on disk: one media file, plus a small JSON file saying what was filmed.

    <clip folder>/
        clip.mp4 (or .mov)   the phone's file, untouched
        clip.json            ClipInfo
        truth.json           synthetic clips only; read it only to score, never to infer

Times are seconds from the first video frame, using the file's own timestamps, never frame_index / fps.
"""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import Iterable, Iterator, Literal, get_args

import av
import numpy as np

from .media import ClipError, open_media, sound_frames, turned, upright, video_frames

MAX_INFO_BYTES = 64_000

Action = Literal["crank_steady", "crank_slow", "reverse", "coast", "hold_output", "hang_weight"]


@dataclass(frozen=True)
class VisiblePart:
    """A moving part someone can point at in the first frame, the way up a player shows it. Pixels, x right, y down."""

    name: str  # the shaft it is fixed to, such as "crank" or "output"
    centre: tuple[float, float]
    radius: float
    kind: Literal["rotation", "slide"] = "rotation"
    tip: tuple[float, float] | None = None  # a spot on it away from the centre, such as the end of the crank's arm


@dataclass(frozen=True)
class ClipInfo:
    object: str
    action: Action = "crank_steady"
    parts: tuple[VisiblePart, ...] = ()
    synthetic: bool = False
    use: Literal["fit", "score"] = "fit"  # a "score" clip must never reach inference
    slow_motion: float = 1.0  # file seconds per real second for the picture: 8 for 240 fps stored as 30, 1 for real time
    slow_audio: float = 1.0  # the same for the sound; phones differ on whether they stretch it too
    readout_s: float | None = None  # rolling shutter: seconds from reading a frame's first row to its last, if known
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
        check_name(folder)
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
        """(time, image) for each frame, the way up a player shows it. One at a time, so long clips don't fill memory.
        RGB unless gray."""
        with open_media(self.media) as f:
            first = None
            for frame in video_frames(f):
                if first is None:
                    first, way = frame.time, turned(frame)  # for the whole film, because some note it only once
                yield (frame.time - first) / self.info.slow_motion, upright(frame, "gray" if gray else "rgb24", way)

    def sound(self) -> Sound:
        with open_media(self.media) as f:
            video = f.streams.video[0] if f.streams.video else None
            video_start = float((video.start_time or 0) * video.time_base) if video else 0.0
            samples, rate, first = mix_down(sound_frames(f))
        slow = self.info.slow_audio
        return Sound(samples, rate * slow, (first - video_start) / slow)


def mix_down(frames: Iterable[av.AudioFrame]) -> tuple[np.ndarray, int, float]:
    """One channel of samples, their rate, and the time of the first. A phone can switch from mono to stereo mid-clip."""
    chunks, rate, first, kind, to_mono = [], 0, 0.0, None, None
    for frame in frames:
        if kind is None:
            rate, first = frame.sample_rate, frame.time or 0.0
        if kind != (frame.format.name, frame.layout.name, frame.sample_rate):
            chunks += to_mono.resample(None) if to_mono else []
            kind = frame.format.name, frame.layout.name, frame.sample_rate
            to_mono = av.AudioResampler(format="flt", layout="mono", rate=rate)
        chunks += to_mono.resample(frame)
    if to_mono is None:
        raise ClipError("This clip has no sound. Film it again with the microphone on.")
    chunks += to_mono.resample(None)
    return np.concatenate([c.to_ndarray()[0] for c in chunks]).astype(np.float32, copy=False), rate, first


def read_info(path: Path) -> ClipInfo:
    """Read clip.json, checking every field, so a wrong value is reported by name and not found out later."""
    try:
        if path.stat().st_size > MAX_INFO_BYTES:
            raise ClipError(f"clip.json is too big (at most {MAX_INFO_BYTES // 1000} KB).")
        raw = json.loads(path.read_text(encoding="utf-8-sig"))  # Notepad adds a mark at the start
    except FileNotFoundError:
        raise ClipError(f"There is no clip.json in {path.parent}.") from None
    except ClipError:
        raise
    except (ValueError, RecursionError, OSError) as e:
        raise ClipError("clip.json can't be read. It has to be plain JSON.") from e
    raw = _fields("clip.json", raw, ClipInfo)
    checks = {
        "object": lambda v: _text(v, 200),
        "action": lambda v: v in get_args(Action),
        "parts": lambda v: isinstance(v, list) and len(v) <= 8,
        "synthetic": lambda v: isinstance(v, bool),
        "use": lambda v: v in ("fit", "score"),
        "slow_motion": lambda v: _number(v, 0.1, 100),
        "slow_audio": lambda v: _number(v, 0.1, 100),
        "readout_s": lambda v: v is None or _number(v, 0, 0.1),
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
        "tip": lambda v: v is None or (checks["centre"](v) and v != raw["centre"]),
    }
    _check("clip.json, parts", raw, checks)
    return VisiblePart(**{**raw, "centre": tuple(raw["centre"]), "tip": tuple(raw["tip"]) if raw.get("tip") else None})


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
            raise ClipError(f"{where}: {name} can't be {value!r:.60}.")


def _text(value, longest: int) -> bool:
    if not isinstance(value, str) or len(value) > longest:
        return False
    # No halves of characters, and nothing a terminal would obey: some codes wipe the screen or fill the clipboard.
    return not any(unicodedata.category(c) in ("Cc", "Cs") and c not in "\t\r\n" for c in value)


def check_name(folder: Path) -> None:
    """Refuse a folder when printing its path would send the terminal a command."""
    for path in (str(folder), str(folder.resolve())):  # a link's name may differ from the folder it leads to
        if any(unicodedata.category(c) == "Cc" for c in path):
            raise ClipError(f"Rename this folder, because its name holds codes that a terminal would obey: {ascii(path)}")


def _number(value, low: float, high: float) -> bool:
    return type(value) in (int, float) and low <= value <= high  # never true for NaN
