"""replicore demo | run | view"""

from __future__ import annotations

import argparse
import os
import re
import shlex
import shutil
import subprocess
import sys
import webbrowser
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .clip import Clip, check_name
from .mechanism import Mechanism, Mesh
from .media import ClipError
from .pipeline import run
from .posterior import Posterior
from .shot import Shot

ROOT = Path(__file__).resolve().parents[2]
VIEWER = ROOT / "viewer"


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="replicore", description="Phone clips in, a working twin out.")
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
    sys.stdout.reconfigure(errors="backslashreplace")  # a folder's name can hold letters the terminal can't show
    _skip_the_current_folder()
    try:
        _run(args)
    except ClipError as e:
        sys.exit(str(e))


def _skip_the_current_folder() -> None:
    """Never start a program that lies in the current folder, which may be a stranger's folder of clips. Windows looks for
    npm and browsers there first, and an empty or relative entry in PATH can lead there too."""
    os.environ["NoDefaultCurrentDirectoryInExePath"] = "1"
    os.environ["PATH"] = os.pathsep.join(f for f in os.environ.get("PATH", "").split(os.pathsep) if os.path.isabs(f))


def _command(program: str, action: str, folder: Path) -> str:
    """What to paste to run this from any folder, in PowerShell on Windows and in the usual shell elsewhere."""
    words = [str(Path(program).resolve()), action, str(folder.resolve())]
    if os.name != "nt":
        return shlex.join(words)
    # PowerShell takes curly quotes for straight ones, so all of them are doubled.
    odd = [not re.fullmatch(r"[\w.:\\-]+", w, re.ASCII) for w in words]
    words = ["'" + re.sub("(['\u2018\u2019\u201a\u201b])", r"\1\1", w) + "'" if o else w for w, o in zip(words, odd)]
    return ("& " if odd[0] else "") + " ".join(words)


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
        check_name(args.out)
        report(run([Clip.open(c) for c in args.clips], args.out))
        print(f"To turn it yourself: {_command(sys.argv[0], 'view', args.out)}")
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
    print("Working out what is inside, from the film, its sound, and where the crank and the output are")
    out = ROOT / "data" / name / "run"
    posterior = run([clip], out)
    report(posterior)
    print(f"True answer: {describe(truth)}")
    if not args.no_view:
        serve(out)


def describe(m: Mechanism) -> str:
    parts = []
    for c in m.couplings:
        if isinstance(c, Mesh):
            kind = "crossed belt" if c.crossed else c.kind
            parts.append(f"{c.a} {c.teeth_a} : {c.teeth_b} {c.b}" + ("" if kind == "external" else f" ({kind})"))
        else:
            parts.append(str(c))
    return ", ".join(parts)


def report(p: Posterior) -> None:
    best = p.best
    same, together = p.group(best.group), p.group_probability(best.group)
    if p.none_of_these > together:
        print(f"Most likely, it's none of the mechanisms considered ({p.none_of_these:.0%}). The best of those:")
    print(f"Hidden gears: {describe(best.mechanism)}  ({best.probability:.0%})")
    if len(same) > 1:
        print(f"  One of {len(same)} mechanisms no one could tell apart from these clips, {together:.0%} together:")
        for h in same[1:10]:
            print(f"    {describe(h.mechanism)}  ({h.probability:.0%})")
    others = [h for h in p.hypotheses if h.group != best.group and h.probability >= 0.01][:4]
    for h in others:
        print(f"  Or: {describe(h.mechanism)}  ({h.probability:.0%})")
    print(f"  None of the mechanisms considered: {p.none_of_these:.1%}")


RUN_FILES = ("twin.json", "twin.xml", "posterior.json", "view.json", "clip.mp4")
HEADERS = {
    "Accept-Ranges": "bytes",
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
    left: int | None = None  # bytes still to send, when only a part of the file was asked for

    def __init__(self, *args, run_folder: Path, page: Path, **kwargs):
        self.files = {f"/{f.relative_to(page).as_posix()}": f for f in page.rglob("*") if f.is_file()}
        self.files["/"] = page / "index.html"
        self.files |= {f"/run/{name}": run_folder / name for name in RUN_FILES}  # last, so nothing can stand in for them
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
        # Browsers fetch a film in parts, and Chrome can't skip to another moment without them. Anything but one plain
        # part gets the whole file, which is always a right answer.
        part = re.fullmatch(r"bytes=([0-9]{0,18})-([0-9]{0,18})", self.headers.get("Range", ""))
        if self.command != "GET" or not part or part[0] == "bytes=-" or (part[1] and part[2] and int(part[1]) > int(part[2])):
            return super().send_head()
        return self._send_part(part[1], part[2])

    def _send_part(self, first: str, last: str):
        try:
            f = open(self.translate_path(self.path), "rb")
        except OSError:
            return self.send_error(404)
        changed = self.date_time_string(os.fstat(f.fileno()).st_mtime)
        if self.headers.get("If-Range", changed) != changed:  # it holds part of another file
            f.close()
            return super().send_head()
        size = f.seek(0, 2)
        start = int(first) if first else max(0, size - int(last))
        stop = min(size, int(last) + 1) if first and last else size
        if start >= size:
            f.close()
            self.send_response(416)
            self.send_header("Content-Range", f"bytes */{size}")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return None
        self.send_response(206)
        self.send_header("Content-Type", self.guess_type(f.name))
        self.send_header("Content-Range", f"bytes {start}-{stop - 1}/{size}")
        self.send_header("Content-Length", str(stop - start))
        self.send_header("Last-Modified", changed)
        self.end_headers()
        f.seek(start)
        self.left = stop - start
        return f

    def translate_path(self, path: str) -> str:
        return str(self.files[path.split("?")[0]])

    def end_headers(self):
        for name, value in HEADERS.items():
            self.send_header(name, value)
        super().end_headers()

    def copyfile(self, source, outputfile):
        try:
            if self.left is None:
                return super().copyfile(source, outputfile)
            while self.left and (piece := source.read(min(self.left, 1 << 16))):
                outputfile.write(piece)
                self.left -= len(piece)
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
    """FILMING.md puts runs of real machines in predictions/, and everything else is in data/."""
    found = (f for folder in ("data", "predictions") for f in (ROOT / folder).glob("**/twin.json"))
    runs = sorted(found, key=lambda p: p.stat().st_mtime)
    return runs[-1].parent if runs else sys.exit("No runs yet. Try `replicore demo`.")


def build_page() -> None:
    """Build the viewer when there is none yet, or when its source has changed since."""
    built, installed, lock = VIEWER / "dist" / "index.html", VIEWER / "node_modules" / ".package-lock.json", VIEWER / "package-lock.json"
    sources = [f for f in (*VIEWER.glob("*"), *VIEWER.glob("src/**/*"), *VIEWER.glob("public/**/*")) if f.is_file()]
    if built.exists() and built.stat().st_mtime >= max(f.stat().st_mtime for f in sources):
        return
    npm = shutil.which("npm")
    if npm:
        print("Building the viewer (only the first time and after an update)")
        try:
            if not installed.exists() or installed.stat().st_mtime < lock.stat().st_mtime:
                subprocess.run([npm, "install", "--no-audit", "--no-fund"], cwd=VIEWER, check=True)
            subprocess.run([npm, "run", "build"], cwd=VIEWER, check=True)
            return
        except subprocess.CalledProcessError:
            problem = "The viewer couldn't be built. The reason is above."
        except OSError as e:
            problem = f"The viewer couldn't be built, because npm won't start: {e}"
    else:
        problem = "Building the viewer needs Node.js. Install it, and try again."
    if not built.exists():
        sys.exit(problem)
    print(f"{problem} Showing an older version of the page for now.")


def serve(out: Path, port: int = 8765, show: bool = True) -> None:
    check_name(out)
    if not (out / "twin.json").exists():
        sys.exit(f"{out} has no twin.json. Run `replicore run` first.")
    build_page()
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
