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
from .pipeline import run
from .posterior import Posterior
from .shot import Shot

ROOT = Path(__file__).resolve().parents[2]
VIEWER = ROOT / "viewer"


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="innards", description="Phone clips in, a working twin out.")
    commands = parser.add_subparsers(dest="command", required=True)
    demo = commands.add_parser("demo", help="make a synthetic clip, work out what is inside, and show the twin")
    demo.add_argument("--teeth", default="45,15", help="crank,output or crank,hidden,hidden,output")
    demo.add_argument("--seed", type=int, default=0)
    demo.add_argument("--no-view", action="store_true", help="stop after printing the answer")
    real = commands.add_parser("run", help="work out what is inside from one object's clip folders")
    real.add_argument("clips", nargs="+", type=Path)
    real.add_argument("--out", type=Path, required=True)
    view = commands.add_parser("view", help="open a finished run in the viewer")
    view.add_argument("out", type=Path, nargs="?", help="the newest run if left out")
    view.add_argument("--port", type=int, default=8765)
    view.add_argument("--no-open", action="store_true", help="only serve; don't open a browser")
    args = parser.parse_args(argv)
    if args.command == "demo":
        _demo(args)
    elif args.command == "run":
        report(run([Clip.open(c) for c in args.clips], args.out))
        shutil.copy2(Clip.open(args.clips[0]).media, args.out / "clip.mp4")
    else:
        serve(args.out or _newest_run(), args.port, not args.no_open)


def _demo(args) -> None:
    from .simple.generate import one_mesh, two_mesh
    from .stages import make_clip

    teeth = [int(n) for n in args.teeth.split(",")]
    if len(teeth) not in (2, 4):
        sys.exit("--teeth needs two or four numbers, such as 45,15 or 48,16,36,12")
    truth = one_mesh(*teeth) if len(teeth) == 2 else two_mesh(*teeth)
    name = f"demo-{'-'.join(map(str, teeth))}-{args.seed}"
    # Keep the fastest visible shaft near 5 turns a second, so a 60 fps camera can follow it.
    crank_hz = min(1.5, 7 / abs(truth.speeds()["output"]))
    print("Filming a synthetic clip with sound")
    clip = make_clip(truth, ROOT / "data" / name / "clip", shot=Shot(crank_hz=crank_hz), seed=args.seed, name=name)
    print("Working out what is inside, from clip.mp4 alone")
    out = ROOT / "data" / name / "run"
    posterior = run([clip], out)
    shutil.copy2(clip.media, out / "clip.mp4")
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


class _Handler(SimpleHTTPRequestHandler):
    extensions_map = {**SimpleHTTPRequestHandler.extensions_map, ".js": "text/javascript", ".wasm": "application/wasm"}

    def __init__(self, *args, run_folder: Path, **kwargs):
        self.run_folder = run_folder
        super().__init__(*args, directory=str(VIEWER / "dist"), **kwargs)

    def translate_path(self, path: str) -> str:
        clean = path.split("?")[0]
        if clean.startswith("/run/"):
            name = clean.removeprefix("/run/")
            # Only the files a run writes, by plain name, so a request can't reach outside the folder.
            return str(self.run_folder / name) if "/" not in name and "\\" not in name and ".." not in name else ""
        return super().translate_path(path)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")  # the next run is served from the same address
        super().end_headers()

    def copyfile(self, source, outputfile):
        try:
            super().copyfile(source, outputfile)
        except ConnectionError:
            pass  # browsers drop a video request as soon as they have what they need

    def log_message(self, *_):
        pass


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
    with ThreadingHTTPServer(("127.0.0.1", port), partial(_Handler, run_folder=out.resolve())) as server:
        print(f"The twin is at {url} (Ctrl+C to stop)")
        if show:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
