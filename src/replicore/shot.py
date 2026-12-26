"""How a clip is filmed: what the hands do, and what the camera, microphone and room do to it.

Shot is also what the next-clip advice hands back, so a synthetic clip can be made from any piece of advice.
"""

from __future__ import annotations

from dataclasses import dataclass

from .clip import Action


@dataclass(frozen=True)
class Shot:
    action: Action = "crank_steady"
    seconds: float = 8.0
    crank_hz: float = 1.5  # turns per second while the hand drives it
    fps: int = 60
    weight_kg: float | None = None  # hang_weight only
    weight_radius_m: float | None = None


@dataclass(frozen=True)
class Camera:
    """Phones take frames at uneven times, lose some, and slow down in dim light. Nobody we found has measured how much:
    https://ar5iv.labs.arxiv.org/html/2107.00987 has gaps that spread like a bell curve and dropped frames, and
    https://support.apple.com/guide/iphone/change-video-recording-settings-iphc1827d32f/ios has 24 a second in dim light.
    """

    tilt_deg: float = 0.0  # angle away from straight in front of the case
    shake_px: float = 0.0  # rms hand shake
    readout_s: float = 0.0  # rolling shutter, first row to last
    exposure_s: float = 0.0  # motion blur
    brightness: float = 1.0
    crf: int = 23  # H.264 quality; higher is worse
    jitter_s: float = 0.0  # rms, of when each frame is taken
    dropped: float = 0.0  # share of the frames that go missing, one or a few at a time
    slows_at: float | None = None  # seconds into the clip, when it drops to 24 frames a second


@dataclass(frozen=True)
class Recording:
    """How bad the sound is. The defaults are a quiet room with the phone about 30 cm away."""

    noise_db: float = -20.0  # background noise relative to the machine
    echo_s: float = 0.25  # time for room echo to fall by 60 dB
    unevenness: float = 0.25  # tooth-to-tooth variation in knock strength
    knocks_per_s: float = 0.4  # handling bumps
    delay_s: float = 0.0  # sound lags the picture by this much
    suppression_db: float = 0.0  # most a phone's noise suppressor cuts
    gain_db: float = 0.0  # most a phone's automatic gain moves the level, up or down
    bitrate: int = 128_000  # AAC


@dataclass(frozen=True)
class Advice:
    shot: Shot
    gain_bits: float  # expected drop in uncertainty about the mechanism
    why: str  # one sentence for the person holding the phone
