"""A clip is a file from a stranger, and the viewer is a server any web page can try to reach. These tests attack both."""

import http.client
import json
import threading
from pathlib import Path

import av
import numpy as np
import pytest

from innards import media
from innards.cli import make_server
from innards.clip import Clip
from innards.media import ClipError

INFO = {"object": "box", "parts": [{"name": "crank", "centre": [20, 20], "radius": 10}]}


def film(path: Path, width=64, height=48, frames=30, codec="libx264", sound=True, **options) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with av.open(str(path), "w", format="mp4", options=options) as f:
        video = f.add_stream(codec, rate=30, options={"preset": "ultrafast"} if codec == "libx264" else {})
        video.cctx.width, video.cctx.height, video.cctx.pix_fmt = width, height, "yuv420p"
        voice = f.add_stream("aac", rate=48000) if sound else None
        for i in range(frames):
            picture = np.full((height, width, 3), 5 * i % 250, np.uint8)
            f.mux(video.encode(av.VideoFrame.from_ndarray(picture, format="rgb24")))
        f.mux(video.encode(None))
        if voice:
            for i in range(frames * 1600 // 1024):
                chunk = av.AudioFrame.from_ndarray(np.zeros((1, 1024), np.float32), format="fltp", layout="mono")
                chunk.sample_rate, chunk.pts = 48000, i * 1024
                f.mux(voice.encode(chunk))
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
    film(tmp_path / "clip.mp4", 5120, 2880, frames=1, sound=False)
    with pytest.raises(ClipError, match="4K"):
        watch(clip(tmp_path))


def test_an_enormous_picture_behind_a_small_header(tmp_path):
    film(tmp_path / "clip.mp4", 5120, 2880, frames=1, sound=False)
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


def test_a_format_phones_do_not_make(tmp_path):
    film(tmp_path / "clip.mp4", codec="mpeg4")
    with pytest.raises(ClipError, match="H.264 or HEVC"):
        watch(clip(tmp_path))


def test_a_clip_without_sound_says_so(tmp_path):
    film(tmp_path / "clip.mp4", sound=False)
    with pytest.raises(ClipError, match="no sound"):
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
    "kind": {"parts": [{**PART, "kind": "wobble"}]},
    "colour": {"parts": [{**PART, "colour": "red"}]},
}


@pytest.mark.parametrize("case", BAD)
def test_a_wrong_value_in_clip_json_names_the_field(tmp_path, case):
    bad = BAD[case]
    with pytest.raises(ClipError, match=case.split()[0] if isinstance(bad, dict) else "clip.json"):
        clip(tmp_path, {**INFO, **bad} if isinstance(bad, dict) else bad)


@pytest.mark.parametrize("text", ["", "{", "[" * 50_000, '{"object": "x", "notes": "' + "y" * 200_000 + '"}'])
def test_clip_json_that_is_not_readable(tmp_path, text):
    (tmp_path / "clip.json").write_text(text)
    with pytest.raises(ClipError, match="clip.json"):
        Clip.open(tmp_path)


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
    for name in ("twin.json", "twin.xml", "clip.mp4", "posterior.json", "private.txt"):
        (run / name).write_text(name)
    (tmp_path / "data" / "truth.json").write_text("secret")
    server = make_server(run, port=0, page=page)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def ask(path, host=None, method="GET"):
        c = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
        c.putrequest(method, path, skip_host=True)
        c.putheader("Host", host or f"127.0.0.1:{server.server_port}")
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
    assert ask("/run/twin.json")[:2] == (200, "twin.json")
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


def test_the_server_only_reads(get):
    for method in ("POST", "PUT", "DELETE"):
        assert get[0]("/run/twin.json", method=method)[0] == 501
