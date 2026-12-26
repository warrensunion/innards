"""A clip is a file from a stranger, and the viewer is a server any web page can try to reach. These tests attack both."""

import base64
import http.client
import io
import json
import os
import shutil
import socket
import subprocess
import time
import threading
from pathlib import Path

import av
import numpy as np
import pytest

from replicore import cli, media
from replicore.cli import make_server
from replicore.clip import Clip, mix_down
from replicore.media import ClipError
from replicore.pipeline import run

INFO = {"object": "box", "parts": [{"name": "crank", "centre": [20, 20], "radius": 10}]}

WHICH = shutil.which


def film(path: Path, width=64, height=48, frames=30, codec="libx264", sound=("aac",), **options) -> Path:
    """`sound` names the kind of each sound track. Each one holds a steady level of its own: 0, then 0.1, and so on."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with av.open(str(path), "w", format="mp4", options=options) as f:
        video = f.add_stream(codec, rate=30, options={"preset": "ultrafast"} if codec == "libx264" else {})
        video.cctx.width, video.cctx.height, video.cctx.pix_fmt = width, height, "yuv420p"
        voices = [f.add_stream(kind, rate=48000) for kind in sound]
        for i in range(frames):
            picture = np.full((height, width, 3), 5 * i % 250, np.uint8)
            f.mux(video.encode(av.VideoFrame.from_ndarray(picture, format="rgb24")))
        f.mux(video.encode(None))
        for level, voice in enumerate(voices):
            size = voice.cctx.frame_size or 1024
            to_voice = av.AudioResampler(format=voice.cctx.format, layout=voice.cctx.layout, rate=48000)
            for i in range(frames * 1600 // size):
                chunk = av.AudioFrame.from_ndarray(np.full((1, size), level / 10, np.float32), format="fltp", layout="mono")
                chunk.sample_rate, chunk.pts = 48000, i * size
                for part in to_voice.resample(chunk):
                    f.mux(voice.encode(part))
            f.mux(voice.encode(None))
    return path


def clip(folder: Path, info=INFO) -> Clip:
    (folder / "clip.json").write_text(json.dumps(info), encoding="utf-8")
    return Clip.open(folder)


def watch(c: Clip) -> int:
    return sum(1 for _ in c.frames())


def test_a_normal_clip_plays(tmp_path):
    film(tmp_path / "clip.mp4")
    c = clip(tmp_path)
    assert watch(c) == 30
    assert abs(len(c.sound().samples) / 48000 - 1) < 0.1


def test_a_file_that_is_too_big_is_never_opened(tmp_path, monkeypatch):
    film(tmp_path / "clip.mp4")
    monkeypatch.setattr(media, "MAX_BYTES", 1000)
    with pytest.raises(ClipError, match="too big"):
        watch(clip(tmp_path))


def test_a_clip_that_is_too_long(tmp_path, monkeypatch):
    film(tmp_path / "clip.mp4", frames=90)
    monkeypatch.setattr(media, "MAX_SECONDS", 2)
    c = clip(tmp_path)
    with pytest.raises(ClipError, match="too long"):
        watch(c)
    with pytest.raises(ClipError, match="too long"):
        c.sound()


def patch(path: Path, box: bytes, offset: int, value: bytes) -> None:
    """Overwrite bytes in an MP4 header, counted from the name of a box."""
    raw = bytearray(path.read_bytes())
    at = raw.index(box) + offset
    raw[at : at + len(value)] = value
    path.write_bytes(raw)


def test_a_header_that_lies_about_the_length(tmp_path, monkeypatch):
    """The header promises almost no frames, so only counting while decoding can catch it."""
    film(tmp_path / "clip.mp4", frames=90)
    monkeypatch.setattr(media, "_check_header", lambda *_: None)
    monkeypatch.setattr(media, "MAX_SECONDS", 2)
    c = clip(tmp_path)
    with pytest.raises(ClipError, match="too long"):
        watch(c)
    with pytest.raises(ClipError, match="too long"):
        c.sound()


def test_an_enormous_picture(tmp_path):
    film(tmp_path / "clip.mp4", 5120, 2880, frames=1, sound=())
    with pytest.raises(ClipError, match="4K"):
        watch(clip(tmp_path))


def test_an_enormous_picture_behind_a_small_header(tmp_path):
    film(tmp_path / "clip.mp4", 5120, 2880, frames=1, sound=())
    patch(tmp_path / "clip.mp4", b"avc1\x00", 28, (64).to_bytes(2, "big") * 2)
    with pytest.raises(ClipError, match="4K"):
        watch(clip(tmp_path))


def test_too_many_frames(tmp_path, monkeypatch):
    film(tmp_path / "clip.mp4")
    monkeypatch.setattr(media, "MAX_FRAMES", 10)
    with pytest.raises(ClipError, match="frames"):
        watch(clip(tmp_path))


def test_decoding_that_takes_forever(tmp_path, monkeypatch):
    film(tmp_path / "clip.mp4")
    monkeypatch.setattr(media, "MAX_DECODE_SECONDS", 0)
    c = clip(tmp_path)
    with pytest.raises(ClipError, match="took too long"):
        watch(c)
    with pytest.raises(ClipError, match="took too long"):
        c.sound()


@pytest.mark.parametrize("keep", [0.0, 0.3, 0.9])
@pytest.mark.parametrize("header", ["first", "last"])
def test_a_file_cut_short(tmp_path, keep, header):
    path = film(tmp_path / "clip.mp4", frames=120, **({"movflags": "faststart"} if header == "first" else {}))
    path.write_bytes(path.read_bytes()[: int(path.stat().st_size * keep)])
    with pytest.raises(ClipError, match="again"):
        watch(clip(tmp_path))


@pytest.mark.parametrize(
    "text",
    [
        "ffconcat version 1.0\nfile secret.mp4\n",
        "#EXTM3U\n#EXT-X-TARGETDURATION:10\n#EXTINF:10,\nsecret.mp4\n#EXT-X-ENDLIST\n",
        "v=0\no=- 0 0 IN IP4 127.0.0.1\nc=IN IP4 127.0.0.1\nm=video 5004 RTP/AVP 96\n",
        "not a video at all",
    ],
)
def test_a_playlist_renamed_to_mp4_opens_nothing_else(tmp_path, text):
    film(tmp_path / "secret.mp4")
    (tmp_path / "clip.mp4").write_text(text)
    with pytest.raises(ClipError, match="isn't a video"):
        watch(clip(tmp_path))


def boxes(raw: bytes, at: int, end: int, path: tuple[bytes, ...]):
    """Where a nested MP4 box starts, given the names on the way to it."""
    while at < end:
        size, kind = int.from_bytes(raw[at : at + 4], "big"), raw[at + 4 : at + 8]
        if kind == path[0]:
            if len(path) == 1:
                yield at
            else:
                yield from boxes(raw, at + 8, at + size, path[1:])
        at += size


SOUND = (b"moov", b"trak", b"mdia", b"minf", b"stbl")
MANY = 100_000_000


def words(*numbers: int) -> bytes:
    return b"".join(n.to_bytes(4, "big") for n in numbers)


def box(name: bytes, *numbers: int, size: int | None = None) -> bytes:
    """A box holding a version and then some numbers. It can lie about its size."""
    body = words(0, *numbers)
    return words(len(body) + 8 if size is None else size) + name + body


def put(raw: bytes, way: tuple[bytes, ...], new: bytes, instead_of: bytes | None = None) -> bytes:
    """Add a box at the end of a nested one in the sound track, or in place of one there, and grow every parent."""
    raw, start, end = bytearray(raw), 0, len(raw)
    parents = []
    for name in way:
        parents.append(list(boxes(raw, start, end, (name,)))[-1])
        start, end = parents[-1] + 8, parents[-1] + int.from_bytes(raw[parents[-1] :][:4], "big")
    old = b""
    if instead_of:
        end = next(boxes(raw, start, end, (instead_of,)))
        old = raw[end : end + int.from_bytes(raw[end : end + 4], "big")]
    for at in parents:
        raw[at : at + 4] = words(int.from_bytes(raw[at : at + 4], "big") + len(new) - len(old))
    return bytes(raw[:end] + new + raw[end + len(old) :])


ONE_TICK = box(b"stts", 1, 1000, 1)  # sound with a sample per tick, which FFmpeg counts by chunk
TRAK = b"trak" + words(0) + b"stbl" + box(b"stsz", 1, MANY) + box(b"stts", 1, MANY, 2)
ATTACKS = {
    "fixed-size samples": lambda raw: put(raw, SOUND, box(b"stsz", 1, MANY), b"stsz"),
    "a long run of samples": lambda raw: put(raw, SOUND, box(b"stts", 1, MANY, 2), b"stts"),
    "huge chunks": lambda raw: put(put(raw, SOUND, ONE_TICK, b"stts"), SOUND, box(b"stsc", 1, 1, 2**31, 1), b"stsc"),
    "huge chunks that turn out to be video": lambda raw: put(
        put(put(raw, SOUND, ONE_TICK, b"stts"), SOUND, box(b"stsz", 1, MANY), b"stsz"),
        SOUND[:4],
        words(33) + b"hdlr" + words(0, 0) + b"vide" + bytes(13),
    ),
    "a text track that counts like sound": lambda raw: put(
        put(raw, SOUND, ONE_TICK, b"stts"), SOUND, box(b"stsz", 1, MANY), b"stsz"
    ).replace(b"soun", b"text"),
    "two kinds of handler": lambda raw: put(
        put(put(raw, SOUND, ONE_TICK, b"stts"), SOUND, box(b"stsz", 1, MANY), b"stsz"),
        SOUND[:3],
        words(33) + b"hdlr" + words(0, 0) + b"text" + bytes(13),
    ),
    "two chunk tables": lambda raw: put(
        put(put(raw, SOUND, ONE_TICK, b"stts"), SOUND, box(b"stsc", 1, 1, 2**27, 1), b"stsc"), SOUND, box(b"co64", 100, *[0] * 200)
    ),
    "two size tables": lambda raw: put(raw, SOUND, box(b"stz2", 8, 4, 0)),
    **{
        f"{name.decode()} claims more than it holds": lambda raw, name=name: put(raw, SOUND, box(name, MANY, 1), old)
        for name, old in ((b"stts", b"stts"), (b"stsc", b"stsc"), (b"stco", b"stco"), (b"stss", None), (b"stps", None), (b"ctts", None))
    },
    "sbgp claims more than it holds": lambda raw: put(raw, SOUND, words(28) + b"sbgp" + words(0) + b"rap " + words(MANY, 1, 1)),
    "a second table": lambda raw: put(raw, SOUND, box(b"stsz", 1, MANY)),
    "a table outside the sample tables": lambda raw: put(raw, SOUND[:2], box(b"stsz", 1, MANY)),
    "a table inside the notes": lambda raw: put(raw, SOUND[:1], words(36) + b"udta" + box(b"stsz", 1, MANY)),
    "a table with a 64-bit size": lambda raw: put(raw, SOUND, words(1) + b"stsz" + words(0, 28, 0, 1, MANY), b"stsz"),
    "a table that runs to the end": lambda raw: put(raw, SOUND, box(b"stsz", 1, MANY, size=0), b"stsz"),
    "a size that spells another table": lambda raw: put(raw, SOUND, b"\0stsstsz" + words(0, 1, MANY) + bytes(0x737473 - 20), b"stsz"),
    "a track after the end": lambda raw: raw + words(2**31) + TRAK,
    "a track after a thousand boxes": lambda raw: raw + (words(8) + b"free") * 1000 + words(len(TRAK) + 4) + TRAK,
    "a header inside free space": lambda raw: raw + words(8 + 108 + len(TRAK) + 4) + b"free" + words(108) + b"mvhd" + bytes(100) + words(len(TRAK) + 4) + TRAK,
    "a second header": lambda raw: raw + words(len(TRAK) + 12) + b"moov" + words(len(TRAK) + 4) + TRAK,
}


@pytest.mark.parametrize("attack", ATTACKS)
def test_a_tiny_file_that_claims_millions_of_samples(tmp_path, monkeypatch, attack):
    """FFmpeg makes room for every sample a header claims while it opens the file, so it must never get to open this."""
    path = film(tmp_path / "clip.mov")
    path.write_bytes(ATTACKS[attack](path.read_bytes()))
    c = clip(tmp_path)
    monkeypatch.setattr(media.av, "open", lambda *_, **__: pytest.fail("the file reached FFmpeg"))
    started = time.perf_counter()
    for read in (lambda: watch(c), c.sound):
        with pytest.raises(ClipError, match="phone"):
            read()
    assert time.perf_counter() - started < 5


def test_a_header_made_of_a_million_boxes_is_refused_quickly(tmp_path, monkeypatch):
    path = film(tmp_path / "clip.mov")
    path.write_bytes(put(path.read_bytes(), SOUND, (words(8) + b"abcd") * 1_000_000))
    monkeypatch.setattr(media.av, "open", lambda *_, **__: pytest.fail("the file reached FFmpeg"))
    started = time.perf_counter()
    with pytest.raises(ClipError, match="phone"):
        clip(tmp_path).sound()
    assert time.perf_counter() - started < 5


def test_a_box_that_ends_in_zeros(tmp_path):
    """QuickTime files may end a list of boxes with four zero bytes."""
    path = film(tmp_path / "clip.mov")
    raw = path.read_bytes()
    for depth in range(5, 0, -1):
        raw = put(raw, SOUND[:depth], bytes(4))
    path.write_bytes(raw)
    assert watch(clip(tmp_path)) == 30 and len(clip(tmp_path).sound().samples)


def test_three_minutes_of_uncompressed_sound(tmp_path):
    """One claimed sample per tick looks like millions, but FFmpeg reads such sound by the chunk."""
    with av.open(str(tmp_path / "clip.mov"), "w") as f:
        voice = f.add_stream("pcm_s16le", rate=48_000, layout="mono")
        for i in range(180):
            chunk = av.AudioFrame.from_ndarray(np.zeros((1, 48_000), np.int16), format="s16", layout="mono")
            chunk.sample_rate, chunk.pts = 48_000, i * 48_000
            f.mux(voice.encode(chunk))
        f.mux(voice.encode(None))
    assert len(clip(tmp_path).sound().samples) == 180 * 48_000


def test_a_video_in_pieces_could_hide_its_tables(tmp_path):
    film(tmp_path / "clip.mp4", movflags="frag_keyframe+empty_moov")
    with pytest.raises(ClipError, match="original"):
        watch(clip(tmp_path))


@pytest.mark.parametrize("tail", [b"\0" * 4, b"\0" * 100, b"written by some app", b"SEFT" * 5000])
def test_leftover_bytes_at_the_end_are_harmless(tmp_path, tail):
    path = film(tmp_path / "clip.mp4")
    path.write_bytes(path.read_bytes() + tail)
    assert watch(clip(tmp_path)) == 30


@pytest.mark.parametrize("limit, value", [("MAX_SOUND_RATE", 44_100), ("MAX_CHANNELS", 0), ("SOUND_CODECS", ("opus",))])
def test_sound_no_phone_records(tmp_path, monkeypatch, limit, value):
    film(tmp_path / "clip.mp4")
    monkeypatch.setattr(media, limit, value)
    with pytest.raises(ClipError, match="original file"):
        clip(tmp_path).sound()


def test_sound_that_turns_from_mono_to_stereo():
    stereo = [av.AudioFrame.from_ndarray(np.zeros((n, 1024), np.float32), format="fltp", layout=l) for n, l in ((1, "mono"), (2, "stereo"))]
    for i, chunk in enumerate(stereo):
        chunk.sample_rate, chunk.pts = 48000, i * 1024
    assert len(mix_down(stereo)[0]) == 2048


def test_a_format_phones_do_not_make(tmp_path):
    film(tmp_path / "clip.mp4", codec="mpeg4")
    with pytest.raises(ClipError, match="H.264 or HEVC"):
        watch(clip(tmp_path))


def test_a_clip_without_sound_says_so(tmp_path):
    film(tmp_path / "clip.mp4", sound=())
    with pytest.raises(ClipError, match="no sound"):
        clip(tmp_path).sound()


@pytest.mark.parametrize("tracks, level", [(("mp2", "aac"), 0.1), (("aac", "mp2"), 0.0), (("aac", "aac"), 0.0)])
def test_the_first_sound_track_that_can_be_read_is_used(tmp_path, tracks, level):
    """An iPhone 16 writes a second track of surround sound that only Apple can read, and doesn't promise their order."""
    film(tmp_path / "clip.mp4", sound=tracks)
    samples = clip(tmp_path).sound().samples
    assert np.median(np.abs(samples)) == pytest.approx(level, abs=0.02)


def test_a_sound_track_only_apple_knows_is_passed_over(tmp_path):
    raw = film(tmp_path / "clip.mp4", sound=("aac", "aac")).read_bytes()
    (tmp_path / "clip.mp4").write_bytes(raw.replace(b"mp4a", b"apac", 1).replace(b"esds", b"dapa", 1))
    with media.open_media(tmp_path / "clip.mp4") as f:
        assert f.streams.audio[0].cctx is None
    assert np.median(np.abs(clip(tmp_path).sound().samples)) == pytest.approx(0.1, abs=0.02)


def test_sound_that_cannot_be_read_says_so(tmp_path):
    film(tmp_path / "clip.mp4", sound=("mp2",))
    with pytest.raises(ClipError, match="kind of sound"):
        clip(tmp_path).sound()


PART = INFO["parts"][0]
BAD = {
    "a list": [1],
    "object": {"object": 5},
    "object long": {"object": "x" * 10_000},
    "surprise": {"surprise": 1},
    "action": {"action": "explode"},
    "use": {"use": "both"},
    "synthetic": {"synthetic": "yes"},
    "slow_motion": {"slow_motion": 0},
    "slow_motion nan": {"slow_motion": float("nan")},
    "slow_audio": {"slow_audio": 1e300},
    "slow_audio text": {"slow_audio": "8"},
    "readout_s": {"readout_s": -1},
    "weight_kg": {"weight_kg": True},
    "weight_radius_m": {"weight_radius_m": float("inf")},
    "notes": {"notes": ["a"]},
    "parts": {"parts": {"name": "crank"}},
    "parts many": {"parts": [{**PART, "name": f"p{i}"} for i in range(1000)]},
    "parts twice": {"parts": [PART, PART]},
    "name": {"parts": [{**PART, "name": "../../crank"}]},
    "centre": {"parts": [{**PART, "centre": [1]}]},
    "centre far": {"parts": [{**PART, "centre": [1e12, 0]}]},
    "radius": {"parts": [{**PART, "radius": 1_000_000}]},
    "radius negative": {"parts": [{**PART, "radius": -3}]},
    "tip": {"parts": [{**PART, "tip": 40}]},
    "tip on the centre": {"parts": [{**PART, "tip": PART["centre"]}]},
    "tip huge": {"parts": [{**PART, "tip": [10**400, 0]}]},
    "kind": {"parts": [{**PART, "kind": "wobble"}]},
    "slow_motion huge": {"slow_motion": 10**400},
    "centre huge": {"parts": [{**PART, "centre": [10**400, 0]}]},
    "object broken": {"object": "\ud800"},
    "colour": {"parts": [{**PART, "colour": "red"}]},
}


@pytest.mark.parametrize("case", BAD)
def test_a_wrong_value_in_clip_json_names_the_field(tmp_path, case):
    bad = BAD[case]
    with pytest.raises(ClipError, match=case.split()[0] if isinstance(bad, dict) else "clip.json"):
        clip(tmp_path, {**INFO, **bad} if isinstance(bad, dict) else bad)


@pytest.mark.parametrize("text", ["", "{", "[" * 50_000, '{"object": "x", "slow_motion": ' + "1" * 5000 + "}", '{"object": "x", "notes": "' + "y" * 200_000 + '"}'])
def test_clip_json_that_is_not_readable(tmp_path, text):
    (tmp_path / "clip.json").write_text(text)
    with pytest.raises(ClipError, match="clip.json"):
        Clip.open(tmp_path)


def test_clip_json_saved_by_notepad(tmp_path):
    (tmp_path / "clip.json").write_text(json.dumps(INFO), encoding="utf-8-sig")
    assert Clip.open(tmp_path).info.object == "box"


@pytest.mark.parametrize("parts", [[], [PART], [{**PART, "name": "gear"}, PART]])
def test_a_clip_that_does_not_mark_both_ends(tmp_path, parts):
    with pytest.raises(ClipError, match="output"):
        run([clip(tmp_path, {**INFO, "parts": parts})], tmp_path / "out")


def test_strange_names_survive_as_plain_text(tmp_path):
    name = "<img src=x onerror=alert(1)>"
    assert clip(tmp_path, {**INFO, "object": name}).info.object == name
    page = "".join(f.read_text(encoding="utf-8") for f in (Path(__file__).parents[1] / "viewer/src").glob("*.ts"))
    for way_in in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval("):
        assert way_in not in page


@pytest.fixture
def get(tmp_path):
    """Ask the real server for a path, written exactly as given."""
    run, page = tmp_path / "data" / "run", tmp_path / "dist"
    (page / "assets").mkdir(parents=True)
    run.mkdir(parents=True)
    (page / "index.html").write_text("the page")
    (page / "assets" / "a.js").write_text("1")
    for name in ("twin.json", "twin.xml", "clip.mp4", "posterior.json", "view.json", "private.txt"):
        (run / name).write_text(name)
    (tmp_path / "data" / "truth.json").write_text("secret")
    server = make_server(run, port=0, page=page)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def ask(path, host=None, method="GET", **headers):
        c = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
        c.putrequest(method, path, skip_host=True)
        c.putheader("Host", host or f"127.0.0.1:{server.server_port}")
        for name, value in headers.items():
            c.putheader(name.replace("_", "-"), value)
        c.endheaders()
        reply = c.getresponse()
        return reply.status, reply.read().decode(errors="replace"), dict(reply.getheaders())

    yield ask, server
    server.shutdown()
    server.server_close()


def test_the_server_gives_the_page_and_the_run(get):
    ask, server = get
    assert ask("/")[:2] == (200, "the page")
    assert ask("/assets/a.js")[0] == 200
    for name in ("twin.json", "twin.xml", "posterior.json", "view.json"):
        assert ask(f"/run/{name}")[:2] == (200, name)
    assert ask("/run/clip.mp4", host=f"localhost:{server.server_port}")[0] == 200
    assert server.server_address[0] == "127.0.0.1"


@pytest.mark.parametrize(
    "path",
    [
        "/run/../truth.json",
        "/run/..%2ftruth.json",
        "/run/%2e%2e/truth.json",
        "/run/..\\truth.json",
        "/run/..%5ctruth.json",
        "/../data/truth.json",
        "/..%5cdata%5ctruth.json",
        "//127.0.0.1/data/truth.json",
        "/run/private.txt",
        "/run/twin.json::$DATA",
        "/run/twin.json.",
        "/run/C:twin.json",
        "/run/C:/Windows/win.ini",
        "/C:/Windows/win.ini",
        "/run/",
        "/run",
        "/assets/",
        "/run/twin.json%00.txt",
    ],
)
def test_nothing_else_can_be_read(get, path):
    status, body, _ = get[0](path)
    assert status in (400, 403, 404), body
    assert "secret" not in body and "private" not in body


@pytest.mark.parametrize("host", ["evil.example", "evil.example:8765", "127.0.0.1.evil.example", "", "127.0.0.1:1"])
def test_a_page_that_points_its_own_name_here_is_refused(get, host):
    ask, server = get
    status, body, _ = ask("/run/twin.json", host=host or " ")
    assert status == 403 and "twin.json" not in body


def test_other_sites_cannot_frame_or_read_it(get):
    for path in ("/", "/run/twin.json", "/missing"):
        head = {k.lower(): v for k, v in get[0](path)[2].items()}
        assert "frame-ancestors 'none'" in head["content-security-policy"]
        assert "default-src 'none'" in head["content-security-policy"]
        assert "script-src 'self'" in head["content-security-policy"]
        assert "unsafe-inline" not in head["content-security-policy"]
        assert head["x-content-type-options"] == "nosniff"
        assert head["cross-origin-resource-policy"] == "same-origin"
        assert "access-control-allow-origin" not in head


@pytest.mark.parametrize(
    "asked, part, where",
    [
        ("bytes=0-", "clip.mp4", "bytes 0-7/8"),
        ("bytes=5-", "mp4", "bytes 5-7/8"),
        ("bytes=0-3", "clip", "bytes 0-3/8"),
        ("bytes=4-4", ".", "bytes 4-4/8"),
        ("bytes=5-999", "mp4", "bytes 5-7/8"),
        ("bytes=-3", "mp4", "bytes 5-7/8"),
        ("bytes=-999", "clip.mp4", "bytes 0-7/8"),
    ],
)
def test_a_browser_can_ask_for_part_of_the_clip(get, asked, part, where):
    """Chrome can't skip to another moment of a film without this."""
    status, body, head = get[0]("/run/clip.mp4", Range=asked)
    assert (status, body, head["Content-Range"], head["Content-Length"]) == (206, part, where, str(len(part)))
    assert head["Content-Type"] == "video/mp4" and head["X-Content-Type-Options"] == "nosniff"


def test_the_server_says_it_can_send_parts(get):
    assert get[0]("/run/clip.mp4")[2]["Accept-Ranges"] == "bytes"


@pytest.mark.parametrize("asked", ["bytes=8-", "bytes=999999999999-", "bytes=-0"])
def test_a_part_past_the_end_is_refused(get, asked):
    status, _, head = get[0]("/run/clip.mp4", Range=asked)
    assert status == 416 and head["Content-Range"] == "bytes */8"


@pytest.mark.parametrize("asked", ["", "bytes=", "bytes=-", "bytes=3-1", "bytes=a-b", "bytes=0-1,3-4", "lines=0-1", "bytes=" + "9" * 9000 + "-"])
def test_a_part_that_makes_no_sense_gets_the_whole_file(get, asked):
    assert get[0]("/run/clip.mp4", Range=asked)[:2] == (200, "clip.mp4")


def test_a_part_ends_where_it_should(get):
    """Read the connection itself, because http.client hides what comes after the promised length."""
    ask, server = get
    with socket.create_connection(("127.0.0.1", server.server_port), timeout=5) as s:
        s.sendall(f"GET /run/clip.mp4 HTTP/1.0\r\nHost: 127.0.0.1:{server.server_port}\r\nRange: bytes=0-3\r\n\r\n".encode())
        reply = b"".join(iter(lambda: s.recv(4096), b""))
    assert reply.endswith(b"\r\n\r\nclip")


def test_only_a_plain_get_of_the_same_file_gets_a_part(get):
    ask, _ = get
    assert ask("/run/clip.mp4", method="HEAD", Range="bytes=0-3")[0] == 200
    changed = ask("/run/clip.mp4", Range="bytes=0-3")[2]["Last-Modified"]
    assert ask("/run/clip.mp4", Range="bytes=0-3", If_Range=changed)[:2] == (206, "clip")
    assert ask("/run/clip.mp4", Range="bytes=0-3", If_Range="Thu, 01 Jan 2015 00:00:00 GMT")[:2] == (200, "clip.mp4")


def test_a_part_of_a_file_that_is_gone_is_not_found(get, tmp_path):
    (tmp_path / "data" / "run" / "clip.mp4").unlink()
    assert get[0]("/run/clip.mp4", Range="bytes=0-3")[0] == 404


def test_asking_for_a_part_opens_no_other_file(get):
    assert get[0]("/run/private.txt", Range="bytes=0-3")[0] == 404
    assert get[0]("/run/clip.mp4", host="evil.example", Range="bytes=0-3")[0] == 403


def test_the_page_cannot_stand_in_for_a_run(get, tmp_path):
    """Files made by hand to try the page out must never show up as somebody's result."""
    (tmp_path / "dist" / "run").mkdir()
    (tmp_path / "dist" / "run" / "twin.json").write_text("made by hand")
    assert get[0]("/run/twin.json")[:2] == (200, "twin.json")


def test_two_viewers_cannot_share_a_port(get, tmp_path):
    with pytest.raises(ClipError, match="--port"):
        make_server(tmp_path, port=get[1].server_port, page=tmp_path)


def test_the_server_only_reads(get):
    for method in ("POST", "PUT", "DELETE"):
        assert get[0]("/run/twin.json", method=method)[0] == 501


def test_the_newest_run_can_be_of_a_real_machine(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    with pytest.raises(SystemExit, match="No runs yet"):
        cli._newest_run()
    for age, name in enumerate(("predictions/bike", "data/demo-45-15-0", "predictions/drill")):
        (tmp_path / name).mkdir(parents=True)
        (tmp_path / name / "twin.json").write_text("{}")
        os.utime(tmp_path / name / "twin.json", (1000 - age, 1000 - age))
    assert cli._newest_run() == tmp_path / "predictions" / "bike"
    (tmp_path / "data/demo-45-15-0/twin.json").touch()
    assert cli._newest_run() == tmp_path / "data" / "demo-45-15-0"


def test_a_name_the_terminal_cannot_show_does_not_stop_a_run(tmp_path, monkeypatch):
    """Windows gives a program whose output goes to a file or another program an old, small set of letters."""
    out = io.TextIOWrapper(io.BytesIO(), encoding="cp1252")
    monkeypatch.setattr(cli.sys, "stdout", out)
    monkeypatch.setattr(cli, "run", lambda clips, out: print(f"Measuring {clips[0].folder.name}"))
    monkeypatch.setattr(cli, "report", lambda posterior: None)
    clip(film(tmp_path / "\u81ea\u884c\u8f66" / "clip.mp4", frames=1).parent)
    cli.main(["run", str(tmp_path / "\u81ea\u884c\u8f66"), "--out", str(tmp_path / "\u8f66")])
    out.flush()
    measuring, see_it = out.buffer.getvalue().splitlines()
    assert measuring == b"Measuring \\u81ea\\u884c\\u8f66"
    assert see_it.startswith(b"To turn it yourself: ") and see_it.endswith(b"\\u8f66'")


@pytest.fixture
def viewer(tmp_path, monkeypatch):
    """A viewer folder that was built a minute ago, and the commands `replicore view` runs there."""
    made = time.time() - 60
    for name in ("src/main.ts", "index.html", "package.json", "package-lock.json", "vite.config.ts", "tsconfig.json"):
        (tmp_path / name).parent.mkdir(exist_ok=True)
        (tmp_path / name).write_text("")
        os.utime(tmp_path / name, (made - 60, made - 60))
    for name in ("dist/index.html", "node_modules/.package-lock.json"):
        (tmp_path / name).parent.mkdir()
        (tmp_path / name).write_text("")
        os.utime(tmp_path / name, (made, made))
    asked = []
    monkeypatch.setattr(cli, "VIEWER", tmp_path)
    monkeypatch.setattr(cli.shutil, "which", lambda name: name)
    monkeypatch.setattr(cli.subprocess, "run", lambda command, **_: asked.append(command[1]))
    return tmp_path, asked


def test_a_page_that_is_up_to_date_is_not_built_again(viewer):
    cli.build_page()
    assert viewer[1] == []


@pytest.mark.parametrize("changed, commands", [("src/main.ts", ["run"]), ("public/icon.svg", ["run"]), ("index.html", ["run"]), ("package-lock.json", ["install", "run"])])
def test_an_old_page_is_built_again(viewer, changed, commands):
    """After an update, the old page would show the new results wrongly or not at all."""
    (viewer[0] / changed).parent.mkdir(exist_ok=True)
    (viewer[0] / changed).touch()
    cli.build_page()
    assert viewer[1] == commands


def test_a_missing_page_is_built(viewer):
    (viewer[0] / "dist" / "index.html").unlink()
    cli.build_page()
    assert viewer[1] == ["run"]


def test_packages_that_are_missing_are_installed(viewer):
    (viewer[0] / "node_modules" / ".package-lock.json").unlink()
    os.utime(viewer[0] / "src" / "main.ts")
    cli.build_page()
    assert viewer[1] == ["install", "run"]


@pytest.mark.parametrize("problem", ["no Node.js", "a build that fails"])
def test_an_old_page_is_better_than_none(viewer, monkeypatch, capsys, problem):
    def fails(command, **_):
        raise subprocess.CalledProcessError(1, command)

    if problem == "no Node.js":
        monkeypatch.setattr(cli.shutil, "which", lambda name: None)
    else:
        monkeypatch.setattr(cli.subprocess, "run", fails)
    os.utime(viewer[0] / "src" / "main.ts")
    cli.build_page()
    assert "older version" in capsys.readouterr().out
    (viewer[0] / "dist" / "index.html").unlink()
    with pytest.raises(SystemExit, match="viewer"):
        cli.build_page()


@pytest.mark.parametrize("before", [[], [""], ["."], ["tools", ""]])
def test_a_program_planted_in_the_current_folder_is_not_run(tmp_path, monkeypatch, before):
    """Windows looks for a program in the current folder first, and an empty entry in PATH means that folder too. It may
    be a folder of clips from a stranger."""
    stranger, real = tmp_path / "stranger", tmp_path / "nodejs"
    for folder in (stranger, stranger / "tools", real):
        folder.mkdir()
        (folder / ("npm.exe" if os.name == "nt" else "npm")).write_text("")
        (folder / ("npm.exe" if os.name == "nt" else "npm")).chmod(0o755)
    monkeypatch.setenv("NoDefaultCurrentDirectoryInExePath", "1")
    monkeypatch.delenv("NoDefaultCurrentDirectoryInExePath")
    monkeypatch.setenv("PATH", os.pathsep.join([*before, str(real)]))
    monkeypatch.chdir(stranger)
    found = []
    monkeypatch.setattr(cli, "serve", lambda *_: found.append(WHICH("npm")))
    cli.main(["view", str(tmp_path)])
    assert Path(found[0]).resolve().parent == real.resolve()


def test_npm_that_will_not_start_is_explained(viewer, monkeypatch):
    def fails(command, **_):
        raise FileNotFoundError(2, "The system cannot find the file specified")

    monkeypatch.setattr(cli.subprocess, "run", fails)
    (viewer[0] / "dist" / "index.html").unlink()
    with pytest.raises(SystemExit, match="viewer couldn't be built"):
        cli.build_page()


@pytest.mark.skipif(os.name != "nt", reason="needs PowerShell")
@pytest.mark.parametrize("name", ["plain", "it's \u2018odd\u2019 $HOME `n $(exit 3) & more"])
def test_the_command_after_a_run_can_be_pasted_into_powershell(tmp_path, monkeypatch, capsys, name):
    program = tmp_path / name / "replicore.ps1"
    clip(film(program.parent / "clip.mp4", frames=1).parent)
    program.write_text('[IO.File]::WriteAllLines("$PSScriptRoot\\got.txt", [string[]]$args)')
    monkeypatch.setattr(cli.sys, "argv", [str(program)])
    monkeypatch.setattr(cli, "run", lambda clips, out: None)
    monkeypatch.setattr(cli, "report", lambda posterior: None)
    monkeypatch.chdir(program.parent)
    cli.main(["run", ".", "--out", name])
    command = capsys.readouterr().out.strip().partition(": ")[2]
    pasted = base64.b64encode(command.encode("utf-16-le")).decode()
    subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-EncodedCommand", pasted], cwd=tmp_path, check=True, timeout=60)
    assert (program.parent / "got.txt").read_text(encoding="utf-8").splitlines() == ["view", str(program.parent / name)]


@pytest.mark.parametrize("command", [["run", "steady", "--out", "out"], ["run", ".", "--out", "../out"], ["view", "."], ["view", "run"]])
def test_a_folder_name_with_codes_that_control_a_terminal_is_refused(tmp_path, monkeypatch, capsys, command):
    """Windows allows a few of them in a name, and other systems allow all of them. The name may be higher up."""
    folder = tmp_path / "bike\x9b2J"
    for place in (folder, folder / "steady"):
        (film(place / "clip.mp4", frames=1).parent / "clip.json").write_text(json.dumps(INFO))
    monkeypatch.setattr(cli, "run", lambda clips, out: None)
    monkeypatch.setattr(cli, "report", lambda posterior: None)
    monkeypatch.chdir(folder)
    with pytest.raises(SystemExit, match=r"Rename.*bike\\x9b2J") as error:
        cli.main(command)
    assert (str(error.value) + capsys.readouterr().out).isprintable()


@pytest.mark.parametrize("command", [["run", "clean", "--out", "bike\x9b2J"], ["run", "bike\x9b2J/../clean", "--out", "out"]])
def test_every_path_that_may_be_printed_is_checked(tmp_path, monkeypatch, capsys, command):
    """The results folder too, and a path as it was given: a link with such a name can lead to a folder without one."""
    (film(tmp_path / "clean" / "clip.mp4", frames=1).parent / "clip.json").write_text(json.dumps(INFO))
    (tmp_path / "bike\x9b2J").mkdir()
    monkeypatch.setattr(cli, "run", lambda clips, out: None)
    monkeypatch.setattr(cli, "report", lambda posterior: None)
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit, match="Rename") as error:
        cli.main(command)
    assert (str(error.value) + capsys.readouterr().out).isprintable()


@pytest.mark.parametrize("field, value", [("action", "\x1b]52;c;aGk=\x07"), ("object", "box\x1b[2J"), ("notes", "\x9b2J")])
def test_codes_that_control_a_terminal_are_refused_and_not_repeated(tmp_path, field, value):
    """A terminal obeys these when they're printed. They can wipe the screen or fill the clipboard."""
    with pytest.raises(ClipError, match=field) as error:
        clip(tmp_path, {**INFO, field: value})
    assert str(error.value).isprintable()


def test_notes_may_have_several_lines_and_any_letters(tmp_path):
    film(tmp_path / "clip.mp4", frames=1)
    assert clip(tmp_path, {**INFO, "notes": "one\r\n\ttwo", "object": "caf\u00e9 \u81ea\u884c\u8f66"}).info.notes == "one\r\n\ttwo"
