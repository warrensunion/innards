"""innards demo | run | view"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import webbrowser
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .clip import Clip
from .mechanism import Mechanism, Mesh
from .media import ClipError
from .pipeline import run
from .posterior import Posterior
from .shot import Shot

ROOT = Path(__file__).resolve().parents[2]
VIEWER = ROOT / "viewer"


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="innards", description="Phone clips in, a working twin out.")
    commands = parser.add_subparsers(dest="command", required=True)
    demo = commands.add_parser("demo", help="make a synthetic clip, work out what is inside, and show the twin")
    demo.add_argument("--teeth", type=_teeth, default="45,15", help="crank,output or crank,hidden,hidden,output")
    demo.add_argument("--seed", type=_whole(0, 2**32 - 1), default=0)
    demo.add_argument("--no-view", action="store_true", help="stop after printing the answer")
    real = commands.add_parser("run", help="work out what is inside from one object's clip folders")
    real.add_argument("clips", nargs="+", type=Path)
    real.add_argument("--out", type=Path, required=True)
    view = commands.add_parser("view", help="open a finished run in the viewer")
    view.add_argument("out", type=Path, nargs="?", help="the newest run if left out")
    view.add_argument("--port", type=_whole(1, 65535), default=8765)
    view.add_argument("--no-open", action="store_true", help="only serve; don't open a browser")
    args = parser.parse_args(argv)
    try:
        _run(args)
    except ClipError as e:
        sys.exit(str(e))


def _whole(low: int, high: int):
    def read(text: str) -> int:
        if not text.isdecimal() or not low <= int(text) <= high:
            raise argparse.ArgumentTypeError(f"it needs a whole number from {low} to {high}")
        return int(text)

    return read


def _teeth(text: str) -> list[int]:
    from .simple.search import TEETH

    low, high = int(TEETH[0]), int(TEETH[-1])
    teeth = [int(n) if n.strip().isdecimal() else 0 for n in text.split(",")]
    if len(teeth) not in (2, 4) or not all(low <= n <= high for n in teeth):
        raise argparse.ArgumentTypeError(
            f"it needs two or four whole numbers from {low} to {high}, such as 45,15 or 48,16,36,12"
        )
    return teeth


def _run(args) -> None:
    if args.command == "demo":
        _demo(args)
    elif args.command == "run":
        report(run([Clip.open(c) for c in args.clips], args.out))
        copy = args.out / "clip.mp4"
        if copy.exists():
            copy.chmod(0o666)  # an older version left a read-only copy of a read-only clip
        shutil.copyfile(Clip.open(args.clips[0]).media, copy)
    else:
        serve(args.out or _newest_run(), args.port, not args.no_open)


def _demo(args) -> None:
    from .simple.generate import one_mesh, two_mesh
    from .stages import make_clip

    truth = one_mesh(*args.teeth) if len(args.teeth) == 2 else two_mesh(*args.teeth)
    name = f"demo-{'-'.join(map(str, args.teeth))}-{args.seed}"
    # Keep the fastest visible shaft near 5 turns a second, so a 60 fps camera can follow it.
    crank_hz = min(1.5, 7 / abs(truth.speeds()["output"]))
    print("Filming a synthetic clip with sound")
    clip = make_clip(truth, ROOT / "data" / name / "clip", shot=Shot(crank_hz=crank_hz), seed=args.seed, name=name)
    print("Working out what is inside, from clip.mp4 alone")
    out = ROOT / "data" / name / "run"
    posterior = run([clip], out)
    shutil.copyfile(clip.media, out / "clip.mp4")
    report(posterior)
    print(f"True answer: {describe(truth)}")
    if not args.no_view:
        serve(out)


def describe(m: Mechanism) -> str:
    parts = []
    for c in m.couplings:
        if isinstance(c, Mesh):
            parts.append(f"{c.a} {c.teeth_a} : {c.teeth_b} {c.b}" + ("" if c.kind == "external" else f" ({c.kind})"))
        else:
            parts.append(str(c))
    return ", ".join(parts)


def report(p: Posterior) -> None:
    print(f"Hidden gears: {describe(p.best.mechanism)}  ({p.best.probability:.0%})")
    same = p.group(p.best.group)
    if len(same) > 1:
        together = p.group_probability(p.best.group)
        print(f"  One of {len(same)} mechanisms no one could tell apart from these clips, {together:.0%} together:")
        for h in same[1:10]:
            print(f"    {describe(h.mechanism)}  ({h.probability:.0%})")
    others = [h for h in p.hypotheses if h.group != p.best.group and h.probability >= 0.01][:4]
    for h in others:
        print(f"  Or: {describe(h.mechanism)}  ({h.probability:.0%})")
    print(f"  None of the mechanisms considered: {p.none_of_these:.1%}")


RUN_FILES = ("twin.json", "twin.xml", "posterior.json", "clip.mp4")
HEADERS = {
    "Cache-Control": "no-store",  # the next run is served from the same address
    # MuJoCo's browser package builds its functions from strings, so the page can't do without unsafe-eval.
    "Content-Security-Policy": "default-src 'none'; script-src 'self' 'unsafe-eval'; style-src 'self'; "
    "img-src 'self' data: blob:; media-src 'self'; connect-src 'self'; "
    "base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
}


class _Handler(SimpleHTTPRequestHandler):
    """Serves the built page, and the few files a run writes. A path is looked up in a list and never built from what
    was asked for, so no way of writing it can reach another file."""

    extensions_map = {**SimpleHTTPRequestHandler.extensions_map, ".js": "text/javascript", ".wasm": "application/wasm"}
    timeout = 30

    def __init__(self, *args, run_folder: Path, page: Path, **kwargs):
        self.files = {f"/run/{name}": run_folder / name for name in RUN_FILES}
        self.files |= {f"/{f.relative_to(page).as_posix()}": f for f in page.rglob("*") if f.is_file()}
        self.files["/"] = page / "index.html"
        super().__init__(*args, **kwargs)

    def send_head(self):
        # A web page can point its own domain name at 127.0.0.1 and read the answers. Its name gives it away.
        port = self.server.server_port
        host = self.headers.get("Host", "")
        if port == 80 and ":" not in host:
            host += ":80"  # browsers leave out the usual port
        if host not in (f"127.0.0.1:{port}", f"localhost:{port}"):
            return self.send_error(403)
        if self.path.split("?")[0] not in self.files:
            return self.send_error(404)
        return super().send_head()

    def translate_path(self, path: str) -> str:
        return str(self.files[path.split("?")[0]])

    def end_headers(self):
        for name, value in HEADERS.items():
            self.send_header(name, value)
        super().end_headers()

    def copyfile(self, source, outputfile):
        try:
            super().copyfile(source, outputfile)
        except ConnectionError:
            pass  # browsers drop a video request as soon as they have what they need

    def log_message(self, *_):
        pass


class _Server(ThreadingHTTPServer):
    allow_reuse_address = False  # on Windows, reuse lets two viewers share a port and answer in turns


def make_server(run_folder: Path, port: int = 8765, page: Path = VIEWER / "dist") -> ThreadingHTTPServer:
    """Listens on this computer only."""
    try:
        return _Server(("127.0.0.1", port), partial(_Handler, run_folder=run_folder.resolve(), page=page))
    except OSError as e:
        raise ClipError(f"Port {port} is in use, maybe by another viewer. Close that one, or add --port {port + 1}.") from e


def _newest_run() -> Path:
    runs = sorted((ROOT / "data").glob("**/twin.json"), key=lambda p: p.stat().st_mtime)
    return runs[-1].parent if runs else sys.exit("No runs yet. Try `innards demo`.")


def serve(out: Path, port: int = 8765, show: bool = True) -> None:
    if not (out / "twin.json").exists():
        sys.exit(f"{out} has no twin.json. Run `innards run` first.")
    if not (VIEWER / "dist" / "index.html").exists():
        npm = shutil.which("npm") or sys.exit("The viewer needs Node.js once, to build it.")
        print("Building the viewer (first time only)")
        if not (VIEWER / "node_modules").exists():
            subprocess.run([npm, "install", "--no-audit", "--no-fund"], cwd=VIEWER, check=True)
        subprocess.run([npm, "run", "build"], cwd=VIEWER, check=True)
    url = f"http://127.0.0.1:{port}/"
    with make_server(out, port) as server:
        print(f"The twin is at {url} (Ctrl+C to stop)")
        if show:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
