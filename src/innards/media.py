"""Open a phone's video without trusting it.

A clip is a file from a stranger. It can claim any length, hold pictures that fill the memory, or be a playlist that
sends the decoder off to read other files. So the format and the codecs are named and not guessed, only this one file
can be read, and what comes out is counted while it comes out, because a header can say anything.

Opening alone can be an attack, so mp4.py reads the header before FFmpeg does.
"""

from __future__ import annotations

import time
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

import av
import cv2
import numpy as np

from .mp4 import CutShort, Strange, check_header

MAX_BYTES = 2_000_000_000
MAX_SECONDS = 600  # as stored in the file, so stretched slow motion counts at its stretched length
MAX_FRAMES = 40_000
MAX_PIXELS = 4096 * 2304  # 4K, either way up
MAX_SOUND_RATE = 96_000
MAX_CHANNELS = 16
MAX_DECODE_SECONDS = 900

VIDEO_CODECS = ("h264", "hevc")
SOUND_CODECS = ("aac", "alac", "opus", "pcm_s16le", "pcm_s16be", "pcm_s24le")
_OPTIONS = {
    "protocol_whitelist": "file",
    "format_whitelist": "mov,mp4,m4a,3gp,3g2,mj2",
    "codec_whitelist": ",".join(VIDEO_CODECS + SOUND_CODECS),
    "enable_drefs": "0",  # a MOV can point at other files for its data
    "max_pixels": str(MAX_PIXELS),
}

NOT_FROM_A_PHONE = "This isn't a video from a phone. Use the phone's original MP4 or MOV file."
DAMAGED = "This file is cut short or damaged. Copy it from the phone again."
UNREADABLE = "Part of this clip can't be read. Copy it from the phone again. If it's larger than 4K, film it in 4K or less."
LOCKED = "This clip's file can't be read. Another program may still be using it, or copying it. Wait for that or close it, and try again."
TOO_SLOW = "Reading this clip took too long, so I stopped. Film a shorter clip, or in 1080p."


class ClipError(ValueError):
    """Something is wrong with a clip. The message says what, and what to do about it."""


@contextmanager
def open_media(path: Path) -> Iterator[av.container.InputContainer]:
    _check_file(path)
    try:
        container = av.open(path, format="mov", options=_OPTIONS)
    except (av.FFmpegError, OSError) as e:
        raise ClipError(DAMAGED) from e
    with container:
        yield container


def video_frames(f: av.container.InputContainer) -> Iterator[av.VideoFrame]:
    if not f.streams.video:
        raise ClipError("This file has no picture. Choose a video.")
    stream = f.streams.video[0]
    if stream.cctx is None or stream.cctx.name not in VIDEO_CODECS:
        raise ClipError("This video isn't H.264 or HEVC, which is what phones record. Use the phone's original file.")
    _check_size(stream.cctx.width, stream.cctx.height)
    _check_header(f)
    stream.cctx.options = {"max_pixels": _OPTIONS["max_pixels"]}  # the picture can also grow part way through
    stream.cctx.thread_type = "AUTO"
    first = None
    for count, frame in enumerate(_decode(f, stream), 1):
        if frame.time is None:
            raise ClipError(DAMAGED)
        _check_size(frame.width, frame.height)
        first = frame.time if first is None else first
        _check_length(frame.time - first)
        if count > MAX_FRAMES:
            raise ClipError(f"This video has more than {MAX_FRAMES:,} frames. Film a shorter clip.")
        yield frame


def turned(frame: av.VideoFrame) -> tuple[bool, bool, bool]:
    """How a player shows this frame: swap rows with columns, then flip left to right, then flip top to bottom.

    Phones store an upright film lying on its side, and note in the file how to turn it. The camera reads the stored rows
    one after another. So when the first is True, what a player shows was read column by column, and backwards if the
    second is True too. Otherwise it was read row by row, and backwards if the third is True.
    """
    note = frame.side_data.get("DISPLAYMATRIX")
    if note is None:
        return False, False, False
    a, b, _, c, d = np.frombuffer(bytes(note), np.int32)[:5].tolist()  # stored (x, y) is shown at (ax + cy, bx + dy)
    swap = abs(b) + abs(c) > abs(a) + abs(d)
    return swap, (c if swap else a) < 0, (b if swap else d) < 0


def upright(frame: av.VideoFrame, format: str, way: tuple[bool, bool, bool]) -> np.ndarray:
    """The picture the way a player shows it. `way` is what `turned` says about the film's first frame."""
    image = frame.to_ndarray(format=format)
    swap, across, down = way
    if swap:
        image = cv2.transpose(image)
    if across or down:
        image = cv2.flip(image, -1 if across and down else 1 if across else 0)
    return image


def sound_frames(f: av.container.InputContainer) -> Iterator[av.AudioFrame]:
    if not f.streams.audio:
        raise ClipError("This clip has no sound. Film it again with the microphone on.")
    readable = [s for s in f.streams.audio if s.cctx is not None and s.cctx.name in SOUND_CODECS]
    if not readable:
        raise ClipError("I can't read this clip's kind of sound. Use the phone's original file.")
    stream = readable[0]
    if not 0 < stream.cctx.rate <= MAX_SOUND_RATE or not 0 < stream.cctx.channels <= MAX_CHANNELS:
        raise ClipError("This clip's sound isn't something a phone records. Use the phone's original file.")
    _check_header(f)
    samples = 0
    for frame in _decode(f, stream):
        samples += frame.samples
        _check_length(samples / stream.cctx.rate)
        yield frame


def _check_file(path: Path) -> None:
    try:
        size = path.stat().st_size
        if size > MAX_BYTES:
            raise ClipError(f"This file is too big ({size / 1e9:.1f} GB, at most {MAX_BYTES / 1e9:.0f} GB). Film a shorter clip, or in 1080p.")
        check_header(path)
    except OSError as e:
        raise ClipError(LOCKED) from e
    except CutShort as e:
        raise ClipError(DAMAGED) from e
    except Strange as e:
        raise ClipError(NOT_FROM_A_PHONE) from e


def _check_header(f: av.container.InputContainer) -> None:
    """A quick no for honest files. The same limit is checked again while decoding, for the others."""
    _check_length((f.duration or 0) / av.time_base)


def _check_length(seconds: float) -> None:
    if seconds > MAX_SECONDS:
        raise ClipError(f"This clip is too long (at most {MAX_SECONDS / 60:.0f} minutes). Film a shorter one, or trim it.")


def _check_size(width: int, height: int) -> None:
    if width * height > MAX_PIXELS:
        raise ClipError(f"This video is {width}x{height}, which is too large. Film in 4K or less.")


def _decode(f: av.container.InputContainer, stream) -> Iterator:
    """Every frame, with a limit on the time spent decoding. What the caller does between frames doesn't count."""
    frames, spent = f.decode(stream), 0.0
    while True:
        started = time.perf_counter()
        try:
            frame = next(frames, None)
        except av.FFmpegError as e:
            raise ClipError(UNREADABLE) from e
        spent += time.perf_counter() - started
        if frame is None:
            return
        if spent > MAX_DECODE_SECONDS:
            raise ClipError(TOO_SLOW)
        yield frame
