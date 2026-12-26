"""Attacks on the whole program. Job 10 adds the rest.

    PYTHONPATH=src python benchmarks/attacks.py unknown --kind three --seed 320 --count 28

`unknown` asks how sure the answer is for machines the search can't list, where the only right answer is "none of these".
It's kinder than a real clip: the tracks are made up, without play or drift, and the sound is job 02's plain one in a quiet
room, heard by the real listener. Everything here is synthetic.
"""

from __future__ import annotations

import replicore  # noqa: F401  first, because it notes when the program started

import argparse
from types import SimpleNamespace

import numpy as np
from acoustics import QUIET, verdict
from score import random_mechanism

from replicore import stages
from replicore.acoustics import RATE, Voice, synthesize, through_aac
from replicore.clip import Sound
from replicore.evidence import AngleTrack, Evidence
from replicore.inference import infer
from replicore.mechanism import Mechanism, Mesh, Shaft
from replicore.shot import Shot
from replicore.simple import generate as simple

FPS, ERROR, DRIFT = 60, 2e-3, np.radians(0.5)  # of the made-up tracks
SURE = 0.9


def machine(kind: str, rng: np.random.Generator) -> Mechanism:
    """known: what benchmarks/score.py draws. small and large: a pair with one wheel of 5 to 7, or of 81 to
    120 teeth, where the search stops at 8 and 80. three: three pairs."""
    while True:
        if kind == "known":
            return random_mechanism(rng)
        if kind in ("small", "large"):
            outside, other = int(rng.integers(5, 8) if kind == "small" else rng.integers(81, 121)), int(rng.integers(8, 81))
            m = simple.one_mesh(*((outside, other) if rng.random() < 0.5 else (other, outside)))
        else:
            n = [int(x) for x in rng.integers(10, 61, 6)]
            shafts = Shaft("crank", True), Shaft("output", True), Shaft("s1", False), Shaft("s2", False)
            m = Mechanism(shafts, (Mesh("crank", "s1", *n[:2]), Mesh("s1", "s2", *n[2:4]), Mesh("s2", "output", *n[4:])))
        if 1 / 6 <= abs(m.speeds()["output"]) <= 6:
            return m


def seen_and_heard(m: Mechanism, seed: int, rng: np.random.Generator) -> Evidence:
    speeds = m.speeds()
    hz = min(1.5, 7 / abs(speeds["output"]))
    t, turned = simple.simulate(simple.place(simple.one_mesh(20, 20)), Shot().seconds, hz, seed)  # only for the hand
    angles = {name: turned["crank"] * v / speeds["crank"] for name, v in speeds.items()}
    sound = synthesize(m, t, angles, QUIET, seed + 1, seed, Voice.plain(seed))
    heard = Sound(through_aac(sound, QUIET.bitrate), RATE, 0.0)
    times = np.arange(int(t[-1] * FPS)) / FPS
    tracks = tuple(
        AngleTrack(p, times, np.interp(times, t, angles[p]) + rng.normal(0, ERROR, len(times)), np.full(len(times), ERROR), DRIFT)
        for p in ("crank", "output")
    )
    return stages.listen(SimpleNamespace(sound=lambda: heard), Evidence(f"{seed}", "crank_steady", tracks))


def run_unknown(kind: str, seed: int, count: int) -> None:
    right = wrong = none = 0
    for s in range(seed, seed + count):
        rng = np.random.default_rng([s, 77])
        m = machine(kind, rng)
        posterior = infer([seen_and_heard(m, s, rng)])
        v = verdict(m, posterior)
        right += v["right"]
        wrong += not v["right"] and v["sure"] >= SURE
        none += posterior.none_of_these >= SURE
        pairs = lambda teeth: ", ".join(f"{a}:{b}" for a, b, _ in teeth) or "nothing"
        print(f"{s}  {'right' if v['right'] else 'wrong'}  {v['sure']:4.0%} sure, none of these {posterior.none_of_these:4.0%}  {pairs(v['true'])} -> {pairs(v['answer'])}", flush=True)
    print(f"{count} machines of the kind '{kind}' (synthetic): {right} right, {wrong} wrong and at least {SURE:.0%} sure, {none} at least {SURE:.0%} 'none of these'")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    unknown = commands.add_parser("unknown")
    unknown.add_argument("--kind", choices=("known", "small", "large", "three"), required=True)
    unknown.add_argument("--seed", type=int, default=320)
    unknown.add_argument("--count", type=int, default=28)
    args = parser.parse_args()
    if args.seed + args.count > 90_000:
        parser.error("Seeds from 90000 up are kept for the final score.")
    run_unknown(args.kind, args.seed, args.count)


if __name__ == "__main__":
    main()
