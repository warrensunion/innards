"""Check an MP4 or MOV file's header before FFmpeg sees it.

The header says how many samples each track has, and FFmpeg makes room for all of them while it opens the file. 3 KB can
claim a hundred million. So this reads the header first, box by box as FFmpeg does, and stops at anything a phone
wouldn't write. It doesn't try to understand odd files: anything it can't account for exactly is refused.
"""

from __future__ import annotations

import re
from pathlib import Path

import numpy as np

MAX_HEADER_BYTES = 32_000_000
MAX_SAMPLES = 3_000_000  # over all tracks; FFmpeg uses about 36 bytes for each, and 10 minutes of 60 fps needs 170,000
MAX_BOXES = 20_000

_SKIPPED = (b"mdat", b"free", b"skip", b"wide")
_FIRST = (b"ftyp", b"moov", *_SKIPPED)
# The way to a track's tables. Every other box is a leaf here, even if FFmpeg looks inside it.
_INSIDE = {
    b"moov": (b"trak",),
    b"trak": (b"mdia", b"edts"),
    b"edts": (b"elst",),
    b"mdia": (b"minf",),
    b"minf": (b"stbl",),
    b"stbl": (b"stts", b"ctts", b"stsc", b"stsz", b"stz2", b"stco", b"co64", b"stss", b"stps", b"sbgp"),
}
_ENTRY = {b"stts": 8, b"ctts": 8, b"stsc": 12, b"stco": 4, b"co64": 8, b"stss": 4, b"stps": 4, b"elst": 12, b"sbgp": 8}
_TABLES = (*_INSIDE[b"stbl"], *_INSIDE[b"edts"])
# A table in a leaf is one this check would miss. A header in pieces (moof) or packed (cmov) can hide more of them.
_HIDDEN = re.compile(rb"(?=" + b"|".join((*_TABLES, b"moof", b"cmov")) + rb")")
# The same table in two forms. FFmpeg would keep one of them, and this check might count the other.
_RIVALS = ({b"stco", b"co64"}, {b"stsz", b"stz2"})
_SMALLEST_BLOCK = 160  # FFmpeg groups uncompressed sound into blocks of at least this many samples


class CutShort(ValueError):
    pass


class Strange(ValueError):
    pass


def check_header(path: Path) -> None:
    """Raises CutShort for a damaged file, and Strange for one no phone would write."""
    size, at, read, seen = path.stat().st_size, 0, 0, set()
    header = _Header()
    with path.open("rb") as f:
        while at < size:
            f.seek(at)
            head = f.read(16)
            length, name, start = int.from_bytes(head[:4], "big"), head[4:8], 8
            if not seen and name not in _FIRST:
                raise Strange
            if name == b"mdat":  # only the pictures and sound can be long enough to need these two
                length = {0: size - at, 1: int.from_bytes(head[8:], "big")}.get(length, length)
            if length < start or at + length > size:
                if not {b"moov", b"mdat"} <= seen:
                    raise CutShort
                if read + size - at > MAX_HEADER_BYTES:
                    raise Strange
                f.seek(at)
                header.leaf(f.read())  # some apps leave a few bytes of their own at the end
                return
            header.count_box()
            if name not in _SKIPPED:
                read += length
                if read > MAX_HEADER_BYTES or (name == b"moov" and name in seen):
                    raise Strange
                f.seek(at + start)
                header.box(name, f.read(length - start), (b"moov",))
            elif head[12:16] in (b"mvhd", b"cmov"):
                raise Strange  # FFmpeg looks for a lost header in free space
            seen.add(name)
            at += length
    if not {b"moov", b"mdat"} <= seen:
        raise CutShort


class _Header:
    def __init__(self) -> None:
        self.boxes = self.samples = 0

    def count_box(self) -> None:
        self.boxes += 1
        if self.boxes > MAX_BOXES:
            raise Strange

    def box(self, name: bytes, body: bytes, known: tuple[bytes, ...]) -> dict[bytes, bytes]:
        """Check one box and all it holds. Returns the tables found in it."""
        if name in _TABLES:
            if name not in known:
                raise Strange
            _check_claim(name, body)
            return {name: body}
        if name not in _INSIDE or name not in known:
            self.leaf(name + body)
            return {}
        tables: dict[bytes, bytes] = {}
        at, seen = 0, set()
        while at < len(body):
            if len(body) - at < 8 and not any(body[at:]):
                break  # QuickTime may end a list of boxes with four zero bytes
            length, child = int.from_bytes(body[at : at + 4], "big"), body[at + 4 : at + 8]
            if length < 8 or at + length > len(body):
                raise CutShort
            self.count_box()
            if child in seen and child not in (b"trak", b"sbgp") and (child in _INSIDE or child in _TABLES):
                raise Strange
            seen.add(child)
            tables |= self.box(child, body[at + 8 : at + length], _INSIDE[name])
            at += length
        if any(rivals <= seen for rivals in _RIVALS):
            raise Strange
        if name == b"trak":
            self.samples += _samples(tables, is_sound=_is_sound(body))
            if self.samples > MAX_SAMPLES:
                raise Strange
            return {}
        return tables

    @staticmethod
    def leaf(content: bytes) -> None:
        if _HIDDEN.search(content):
            raise Strange


def _check_claim(name: bytes, body: bytes) -> None:
    """A table has to be as long as it claims, because FFmpeg believes the claim."""
    if len(body) < 8:
        raise CutShort
    if name in (b"stsz", b"stz2"):
        size, count = _number(body, 4), _number(body, 8)
        bits = 0 if name == b"stsz" and size else 32 if name == b"stsz" else size & 0xFF
        if len(body) < 12 or count * bits > 8 * (len(body) - 12):
            raise CutShort
        return
    start = (16 if body[0] == 1 else 12) if name == b"sbgp" else 8
    entry = 20 if name == b"elst" and body[0] == 1 else _ENTRY[name]
    if start + _number(body, start - 4) * entry > len(body):
        raise CutShort


def _is_sound(track: bytes) -> bool:
    """Whether FFmpeg is certain to take a track for sound. It believes the last handler it meets, wherever that is."""
    kinds = {track[m.end() + 8 : m.end() + 12] for m in re.finditer(b"hdlr", track)}
    return b"soun" in kinds and kinds <= {b"soun", b"alis", b"url "}  # the last two say where the data is


def _samples(tables: dict[bytes, bytes], is_sound: bool) -> float:
    """How many entries FFmpeg will make for a track."""
    runs = _entries(tables, b"stts", ">u4", 2)
    chunks = _number(tables.get(b"stco", tables.get(b"co64", bytes(8))), 4)
    if is_sound and b"ctts" not in tables and len(runs) == 1 and runs[0, 1] == 1:
        first, per_chunk, _ = _entries(tables, b"stsc", ">u4", 3).T.astype(float)
        many = np.diff(first, append=chunks + 1.0)
        if len(first) and (first[0] != 1 or many.min() < 0):
            raise Strange
        count = float((many * np.ceil(per_chunk / _SMALLEST_BLOCK)).sum())
    else:
        delays = _entries(tables, b"ctts", ">u4", 2)
        sizes = _number(tables.get(b"stsz", tables.get(b"stz2", bytes(12))), 8)
        count = max(float(sizes), float(runs[:, 0].sum(dtype=float)), float(delays[:, 0].sum(dtype=float)))
    return count * max(1, _number(tables.get(b"elst", bytes(8)), 4))  # each edit can use every sample again


def _entries(tables: dict[bytes, bytes], name: bytes, kind: str, columns: int) -> np.ndarray:
    body = tables.get(name, bytes(8))
    return np.frombuffer(body, kind, _number(body, 4) * columns, 8).reshape(-1, columns)


def _number(body: bytes, at: int) -> int:
    return int.from_bytes(body[at : at + 4], "big")
