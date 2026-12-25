"""How well the sound of a synthetic clip gives up its teeth. Every number this prints is synthetic.

    python benchmarks/audio.py tones --seed 0 --clips 40            the tone, against its half, double and neighbours

"Quick" machines skip the camera: their angles are the simulated ones plus the errors `simple/track.py` was seen to make.
"""

from __future__ import annotations

import argparse
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, replace
from functools import partial
from pathlib import Path

import innards  # noqa: F401  first, because it notes when the program started
import numpy as np
from score import random_mechanism

from innards import audio
from innards.clip import Clip, ClipInfo, Sound
from innards.evidence import AngleTrack, Evidence
from innards.heavy import heavy_job
from innards.mechanism import Mechanism
from innards.shot import Recording, Shot
from innards.simple import listen as simple
from innards.simple.generate import simulate
from innards.simple.mjcf import place
from innards.simple.sound import synthesize
from innards.simple.weigh import LineScore


@dataclass(frozen=True)
class Tape(Clip):
    """A clip whose sound is already in memory, so it can be delayed or spoiled first."""

    tape: Sound | None = None

    def sound(self) -> Sound:
        return self.tape


@dataclass(frozen=True)
class Scene:
    mechanism: Mechanism
    clip: Tape
    evidence: Evidence
    recording: Recording


def quick(seed: int, shot: Shot | None = None, machine: Mechanism | None = None, **recording) -> Scene:
    rng = np.random.default_rng(seed)
    m = machine or random_mechanism(rng)
    crank_hz = min(1.5, 7 / abs(m.speeds()["output"]))
    noise = Recording(noise_db=float(rng.uniform(-25, 0)), echo_s=float(rng.uniform(0.1, 0.6)))
    more = np.random.default_rng([seed, 4])
    noise = replace(noise, delay_s=float(more.uniform(-0.06, 0.06)))
    noise, shot = replace(noise, **recording), shot or Shot(crank_hz=crank_hz)
    t, angles = simulate(place(m), shot.seconds, shot.crank_hz, seed)
    sound = Sound(synthesize(m, t, angles, noise, seed + 1), 48_000, noise.delay_s)
    frames = np.arange(int(shot.seconds * shot.fps)) / shot.fps
    tracks = tuple(_filmed(name, frames, np.interp(frames, t, angles[name]), more) for name in ("crank", "output"))
    info = ClipInfo(object="quick", action=shot.action, synthetic=True)
    return Scene(m, Tape(Path("."), info, sound), Evidence(f"{seed:05d}", shot.action, tracks), noise)


def _filmed(name: str, t: np.ndarray, angle: np.ndarray, rng: np.random.Generator) -> AngleTrack:
    """The errors of simple/track.py on tuning clips 100 to 103: about 0.1 degrees, some of it repeating every turn."""
    once, twice = np.radians(0.15) * rng.standard_normal((2, 2))
    wrong = once @ [np.cos(angle), np.sin(angle)] + twice @ [np.cos(2 * angle), np.sin(2 * angle)]
    sigma = np.radians(0.09)
    seen = angle + wrong + sigma * rng.standard_normal(len(t))
    return AngleTrack(name, t, seen, np.full(len(t), sigma), drift=float(np.radians(0.5)))


def tones(seed: int, listen, make=quick) -> list[dict]:
    """For each mesh: which of its real order, half, double and one tooth more or less explains the lines best."""
    s = make(seed)
    start = time.perf_counter()
    evidence = listen(s.clip, s.evidence)
    took = time.perf_counter() - start
    m = s.mechanism
    ratio = abs(m.speeds()["output"])
    judge = LineScore(list(evidence.spectra), ratio)
    value = lambda order: judge([{"crank": order, "output": order / ratio}])
    real = [order for _, order in m.mesh_orders()]
    rows = []
    for c, order in zip(m.couplings, real):
        one = [1.0] * (c.a == "crank") + [ratio] * (c.b == "output")
        others = {"half": [order / 2], "double": [2 * order], "off by one": [order + d * x for x in one for d in (-1, 1)]}
        near = lambda a: any(abs(a - b) < 1e-6 * b for b in real)  # the other mesh really does sound there
        scores = {k: max((value(o) for o in v if not near(o)), default=-np.inf) for k, v in others.items()}
        best = max(scores, key=scores.get)
        true = value(order)
        rows.append({"seed": seed, "order": order, "noise": s.recording.noise_db, "took": took, "meshes": len(real),
                     "answer": "right" if true > scores[best] else best, "margin": true - scores[best]})  # fmt: skip
    return rows


def simple_listen(clip, evidence):
    return simple.listen(clip, evidence)


def each(work, seeds, workers: int = 1):
    if workers == 1:
        return [work(s) for s in seeds]
    with ProcessPoolExecutor(workers) as pool:
        return list(pool.map(work, seeds))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", choices=["tones"])
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--clips", type=int, default=20)
    parser.add_argument("--workers", type=int, default=1)
    args = parser.parse_args()
    seeds = range(args.seed, args.seed + args.clips)
    for name, listen in {"simple": simple_listen, "new": audio.listen}.items():
        rows = sum(each(partial(tones, listen=listen), seeds, args.workers), [])
        count = lambda kind: sum(r["answer"] == kind for r in rows)
        print(f"{name}: {count('right')}/{len(rows)} right, half {count('half')}, double {count('double')}, "
              f"off by one {count('off by one')}, {np.mean([r['took'] for r in rows]):.2f} s a clip (synthetic)")  # fmt: skip


if __name__ == "__main__":
    main()
