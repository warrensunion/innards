"""A clip on disk: one media file, plus a small JSON file saying what was filmed.

    <clip folder>/
        clip.mp4 (or .mov)   the phone's file, untouched
        clip.json            ClipInfo
        truth.json           synthetic clips only; read it only to score, never to infer

Times are seconds from the first video frame, using the file's own timestamps, never frame_index / fps.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Iterator, Literal

import av
import numpy as np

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
        raw = json.loads((folder / "clip.json").read_text(encoding="utf-8"))
        raw["parts"] = tuple(VisiblePart(**{**p, "centre": tuple(p["centre"])}) for p in raw.get("parts", ()))
        return Clip(folder, ClipInfo(**raw))

    def save_info(self) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        (self.folder / "clip.json").write_text(json.dumps(asdict(self.info), indent=2), encoding="utf-8")

    @property
    def media(self) -> Path:
        for name in ("clip.mp4", "clip.mov"):
            if (self.folder / name).exists():
                return self.folder / name
        raise FileNotFoundError(f"no clip.mp4 or clip.mov in {self.folder}")

    def frames(self, gray: bool = False) -> Iterator[tuple[float, np.ndarray]]:
        """(time, image) for each frame, one at a time so long clips don't fill memory. RGB unless gray."""
        with av.open(str(self.media)) as f:
            stream = f.streams.video[0]
            stream.cctx.thread_type = "AUTO"
            first = None
            for frame in f.decode(stream):
                first = frame.time if first is None else first
                yield (frame.time - first) / self.info.slow_motion, frame.to_ndarray(format="gray" if gray else "rgb24")

    def sound(self) -> Sound:
        with av.open(str(self.media)) as f:
            video = f.streams.video[0]
            video_start = float((video.start_time or 0) * video.time_base)
            stream = f.streams.audio[0]
            rate, first, chunks = stream.cctx.rate, None, []
            to_mono = av.AudioResampler(format="flt", layout="mono", rate=rate)
            for frame in f.decode(stream):
                first = frame.time if first is None else first
                chunks += [r.to_ndarray()[0] for r in to_mono.resample(frame)]
            chunks += [r.to_ndarray()[0] for r in to_mono.resample(None)]
        slow = self.info.slow_audio
        return Sound(np.concatenate(chunks).astype(np.float32), rate * slow, ((first or 0.0) - video_start) / slow)
