"""Open a phone's video without trusting it.

A clip is a file from a stranger. It can claim any length, hold pictures that fill the memory, or be a playlist that
sends the decoder off to read other files. So the format and the codecs are named and not guessed, only this one file
can be read, and what comes out is counted while it comes out, because a header can say anything.

Opening alone can be an attack: 3 KB can claim a hundred million samples, and FFmpeg makes room for all of them. So the
header's tables are read here first, and FFmpeg never sees a file that claims more than a phone could record.
"""

from __future__ import annotations

import re
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

import av
import numpy as np

MAX_BYTES = 2_000_000_000
MAX_SECONDS = 600  # as stored in the file, so stretched slow motion counts at its stretched length
MAX_FRAMES = 40_000
MAX_PIXELS = 4096 * 2304  # 4K, either way up
MAX_SOUND_RATE = 96_000
MAX_CHANNELS = 16
MAX_DECODE_SECONDS = 900
MAX_HEADER_BYTES = 32_000_000
MAX_SAMPLES = 10_000_000  # claimed by all tables together; FFmpeg uses about 36 bytes for each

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


def sound_frames(f: av.container.InputContainer) -> Iterator[av.AudioFrame]:
    if not f.streams.audio:
        raise ClipError("This clip has no sound. Film it again with the microphone on.")
    stream = f.streams.audio[0]
    if stream.cctx is None or stream.cctx.name not in SOUND_CODECS:
        raise ClipError("I can't read this clip's kind of sound. Use the phone's original file.")
    if not 0 < stream.cctx.rate <= MAX_SOUND_RATE or not 0 < stream.cctx.channels <= MAX_CHANNELS:
        raise ClipError("This clip's sound isn't something a phone records. Use the phone's original file.")
    _check_header(f)
    samples = 0
    for frame in _decode(f, stream):
        samples += frame.samples
        _check_length(samples / stream.cctx.rate)
        yield frame


def _check_file(path: Path) -> None:
    size = path.stat().st_size
    if size > MAX_BYTES:
        raise ClipError(f"This file is too big ({size / 1e9:.1f} GB, at most {MAX_BYTES / 1e9:.0f} GB). Film a shorter clip, or in 1080p.")
    kinds, header, at = [], b"", 0
    with path.open("rb") as f:
        while at < size and len(kinds) < 1000:
            f.seek(at)
            head = f.read(16)
            length, kind = int.from_bytes(head[:4], "big"), head[4:8]
            if not kinds and kind not in (b"ftyp", b"moov", b"mdat", b"wide", b"free", b"skip"):
                raise ClipError(NOT_FROM_A_PHONE)
            length = {0: size - at, 1: int.from_bytes(head[8:], "big")}.get(length, length)
            if length < 8 or at + length > size:
                if b"moov" in kinds and b"mdat" in kinds:
                    break  # some apps leave a few bytes of their own at the end
                raise ClipError(DAMAGED)
            kinds.append(kind)
            if kind not in (b"mdat", b"free", b"skip", b"wide"):  # FFmpeg looks inside everything else
                if len(header) + length > MAX_HEADER_BYTES:
                    raise ClipError(NOT_FROM_A_PHONE)
                f.seek(at)
                header += f.read(length)
            at += length
    if b"moov" not in kinds or b"mdat" not in kinds:
        raise ClipError(DAMAGED)
    _check_tables(header)


# Tables in an MP4 header, and the bytes each entry takes. Their names are searched for and not reached box by box,
# because FFmpeg finds them wherever they are nested.
_TABLES = {b"stts": 8, b"ctts": 8, b"stsc": 12, b"stco": 4, b"co64": 8, b"stss": 4, b"elst": 12}


def _check_tables(header: bytes) -> None:
    number = lambda at: int.from_bytes(header[at : at + 4], "big")
    samples, edits = 0, 1
    for found in re.finditer(rb"stsz|stz2|moof|cmov|" + b"|".join(_TABLES), header):
        name, start = found[0], found.end() + 4  # past the version
        end = found.start() - 4 + number(found.start() - 4)
        if name in (b"moof", b"cmov"):  # a file in pieces, or a packed header, could hide more tables
            raise ClipError(NOT_FROM_A_PHONE)
        if name in (b"stsz", b"stz2"):
            samples += number(start + 4)
            continue
        entries = number(start)
        if start + 4 + entries * _TABLES[name] > min(end, len(header)):
            raise ClipError(DAMAGED)
        if name == b"elst":
            edits = max(edits, entries)
        elif name in (b"stts", b"ctts"):  # runs of samples: how many, and how long each lasts
            samples += int(np.frombuffer(header, ">u4", 2 * entries, start + 4)[::2].sum(dtype=np.uint64))
    if samples * edits > MAX_SAMPLES:
        raise ClipError(NOT_FROM_A_PHONE)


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
