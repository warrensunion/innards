"""Time every stage on the simple generator's clips, and fingerprint the answers.

    python benchmarks/speed.py --save data/speed-before.json
    python benchmarks/speed.py --compare data/speed-before.json

A speed-up only counts if the answers stay the same to the last digit, so --compare fails when a fingerprint changed.
CPU seconds are printed beside wall seconds because other projects share this laptop: wall time means little when the
load line says the machine was busy. The clips are synthetic, from the tuning seeds.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from replicore import stages
from replicore.clip import Clip
from replicore.heavy import heavy_job
from replicore.simple.generate import make_clip
from score import film

STAGES = ("track", "listen", "measure_dynamics", "candidates", "weigh", "fit_dynamics", "build")


def fingerprint(folder: Path) -> str:
    digest = hashlib.sha256()
    for f in sorted(folder.iterdir()):
        digest.update(f.name.encode() + f.read_bytes())
    return digest.hexdigest()[:16]


def run_once(clip: Clip) -> dict:
    """The same calls as pipeline.run for one clip, timed one by one."""
    took = {}

    def timed(name: str, *args):
        wall, cpu = time.perf_counter(), time.process_time()
        result = getattr(stages, name)(*args)
        took[name] = (time.perf_counter() - wall, time.process_time() - cpu)
        return result

    with TemporaryDirectory() as out:
        evidence = [timed("measure_dynamics", timed("listen", clip, timed("track", clip)))]
        posterior = timed("weigh", timed("candidates", evidence), evidence)
        posterior = timed("fit_dynamics", posterior, evidence)
        evidence[0].save(Path(out) / "evidence.json")
        posterior.save(Path(out) / "posterior.json")
        timed("build", posterior, Path(out), clip.info.object)
        return {"took": took, "answer": fingerprint(Path(out))}


def against(rows: dict, before: dict) -> tuple[str, str]:
    """How this run's CPU time compares with a saved one, and what's wrong, if anything."""
    shared = [s for s in rows if s in before]
    if not shared:
        return "", "The two runs have no clips in common, so nothing was compared"
    cpu = lambda side: np.percentile([sum(side[s]["took"][p][1] for p in STAGES) for s in shared], [50, 95])
    half, slow = cpu(rows) / cpu(before)
    wrong = []
    if changed := [s for s in shared if before[s]["answer"] != rows[s]["answer"]]:
        wrong.append(f"The answers changed on clips {changed}")
    if missing := sorted(rows.keys() ^ before.keys(), key=int):
        wrong.append(f"Only one of the two runs has clips {missing}, so they weren't compared")
    return f"CPU time over {len(shared)} clips: p50 {half:.2f} times, p95 {slow:.2f} times", ". ".join(wrong)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--clips", type=int, default=8)
    parser.add_argument("--seed", type=int, default=100)
    parser.add_argument("--save", type=Path)
    parser.add_argument("--compare", type=Path)
    args = parser.parse_args()
    before = json.loads(args.compare.read_text(encoding="utf-8")) if args.compare else {}  # --save may write to the same file
    seeds = range(args.seed, args.seed + args.clips)
    # Always the simple generator, whichever one is in service, so before and after are timed on the same clips.
    clips = {s: Clip.open(film(s, make_clip)) for s in seeds}
    with heavy_job():
        run_once(clips[args.seed])  # the first run also pays for imports and cold files
        started, busy = time.perf_counter(), time.process_time()
        rows = {str(s): run_once(c) for s, c in clips.items()}
        print(f"This process got {(time.process_time() - busy) / (time.perf_counter() - started):.2f} cores on average")

    print(f"\n{'seconds per clip':18s}{'wall p50':>10s}{'wall p95':>10s}{'cpu p50':>10s}{'cpu p95':>10s}")
    for name in (*STAGES, "whole pipeline"):
        parts = STAGES if name == "whole pipeline" else (name,)
        times = np.array([np.sum([r["took"][p] for p in parts], axis=0) for r in rows.values()])
        wall, cpu = np.percentile(times, [50, 95], axis=0).T
        print(f"{name:18s}{wall[0]:10.2f}{wall[1]:10.2f}{cpu[0]:10.2f}{cpu[1]:10.2f}")
    print(f"{len(rows)} clips, synthetic")

    if args.save:
        args.save.parent.mkdir(parents=True, exist_ok=True)
        args.save.write_text(json.dumps(rows, indent=1), encoding="utf-8")
    if args.compare:
        said, wrong = against(rows, before)
        print(f"Against {args.compare.name}: {said or 'nothing'}")
        sys.exit(wrong or 0)


if __name__ == "__main__":
    main()
