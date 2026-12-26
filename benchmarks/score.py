"""Make synthetic clips with known answers, run the pipeline on each, and print how often it is right.

    python benchmarks/score.py --clips 20 --seed 1000

Clips and evidence are kept in data/bench/, in a folder named after the code that made them, so a rerun only does what
is missing and a changed generator, tracker or listener never gets old files. --fresh measures again from the media.
All numbers are synthetic. Tune on seeds below 1000 and report on seeds from 1000 up.
"""

from __future__ import annotations

import argparse
import hashlib
import inspect
import json
import math
import os
import shutil
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import replicore  # noqa: F401  first, because it notes when the program started
import numpy as np

from replicore import stages
from replicore.clip import Clip
from replicore.evidence import Evidence
from replicore.heavy import heavy_job
from replicore.mechanism import Mechanism
from replicore.inference import infer
from replicore.measure import observe
from replicore.simple.generate import one_mesh, two_mesh
from replicore.shot import Recording, Shot
from replicore.version import check_unedited, code_of

ROUND = [np.array(p) for p in ((1, 1), (2, 1), (3, 1), (4, 1), (5, 1), (3, 2), (5, 2), (4, 3), (5, 3))]
BENCH = Path(__file__).resolve().parents[1] / "data" / "bench"


def random_mechanism(rng: np.random.Generator) -> Mechanism:
    """Half one mesh, half two, with visible ratios a hand and a 60 fps camera can handle.

    Half the trains are made of round ratios such as 3:1 or 5:2, as kitchen tools are. Those are the hard ones, because
    many tooth counts share the ratio and only the sound separates them. Teeth drawn at random almost never do.
    """
    stages_ = int(rng.integers(1, 3))
    round_ratios = rng.random() < 0.5
    while True:
        if round_ratios:
            pairs = [ROUND[rng.integers(len(ROUND))] * int(rng.integers(2, 41)) for _ in range(stages_)]
            teeth = np.concatenate([p[:: int(rng.choice([-1, 1]))] for p in pairs]).tolist()
            if min(teeth) < 8 or max(teeth) > 80:
                continue
        else:
            teeth = rng.integers(8, 81, 2 * stages_).tolist()
        m = one_mesh(*teeth) if stages_ == 1 else two_mesh(*teeth)
        if 0.5 <= abs(m.speeds()["output"]) <= 8 and (stages_ == 1 or teeth[1] != teeth[2]):
            return m


def shares_factor(m: Mechanism) -> bool:
    return any(math.gcd(c.teeth_a, c.teeth_b) > 1 for c in m.couplings)


def film(seed: int, make_clip=None) -> Path:
    """The folder of this seed's clip, filmed now unless the same code already has."""
    make_clip = make_clip or stages.make_clip
    check_unedited(Path(__file__))
    recipe = repr(ROUND) + inspect.getsource(random_mechanism) + inspect.getsource(film)
    recipe = hashlib.sha256(recipe.encode()).hexdigest()[:4]
    folder = BENCH / f"{code_of(make_clip, stages.synthesize, one_mesh, two_mesh)}-{recipe}" / f"{seed:05d}"
    if not folder.exists():
        rng = np.random.default_rng(seed)
        m = random_mechanism(rng)
        crank_hz = min(1.5, 7 / abs(m.speeds()["output"]))
        noise = Recording(noise_db=float(rng.uniform(-25, 0)), echo_s=float(rng.uniform(0.1, 0.6)))
        half = folder.with_name(f"{folder.name}-{os.getpid()}.part")
        shutil.rmtree(half, ignore_errors=True)
        make_clip(m, half, shot=Shot(crank_hz=crank_hz), recording=noise, seed=seed, name=folder.name)
        _put(half, folder)
    return folder


def _put(half: Path, whole: Path) -> None:
    """Move a finished clip or file into place in one step, so whatever is there is always whole."""
    for wait in (0.1, 0.5, 2, None):
        try:
            return os.replace(half, whole)
        except OSError:  # another program has it open, or finished the same clip first
            if whole.is_dir():
                return shutil.rmtree(half, ignore_errors=True)
            if wait is None:
                raise
            time.sleep(wait)


def measured(folder: Path, fresh: bool = False) -> Evidence:
    """What the video and audio stages see in a clip, measured now unless the same code already has."""
    saved = folder / f"evidence-{code_of(observe, stages.track, stages.listen, stages.measure_dynamics)}.json"
    if fresh or not saved.exists():
        half = saved.with_suffix(f".{os.getpid()}.part")
        observe(Clip.open(folder)).save(half)
        _put(half, saved)
    return Evidence.load(saved)


def score(job: tuple[int, bool]) -> dict:
    seed, fresh = job
    folder = film(seed)
    truth = json.loads((folder / "truth.json").read_text(encoding="utf-8"))
    true = Mechanism.from_json(truth["mechanism"])
    posterior = infer([measured(folder, fresh)])
    teeth = lambda m: tuple((c.teeth_a, c.teeth_b, c.kind) for c in m.couplings)
    match = [h for h in posterior.hypotheses if teeth(h.mechanism) == teeth(true)]
    group = posterior.group(posterior.best.group) if posterior.hypotheses else ()
    together = sum(h.probability for h in group)
    if posterior.none_of_these > together:  # that's its answer, so nothing it lists counts
        group, together = (), posterior.none_of_these
    return {
        "seed": seed,
        "meshes": len(true.couplings),
        "shared": shares_factor(true),
        "true": teeth(true),
        "noise_db": truth["recording"]["noise_db"],
        "exact": bool(match and group) and match[0] is group[0],
        "group_right": bool(match and group) and match[0].group == group[0].group,
        "group_probability": together,
        "group_size": len(group),
        "answer": teeth(group[0].mechanism) if group else (),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--clips", type=int, default=20)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--fresh", action="store_true", help="run video and audio again on clips already measured")
    args = parser.parse_args()
    jobs = [(s, args.fresh) for s in range(args.seed, args.seed + args.clips)]
    with heavy_job(), ProcessPoolExecutor(args.workers) as pool:
        rows = list(pool.map(score, jobs))
    for r in rows:
        mark = "right" if r["group_right"] else "WRONG"
        print(f"{r['seed']:5d} {r['noise_db']:5.0f} dB  {mark}  {r['group_probability']:4.0%} of {r['group_size']:3d}  {r['true']} -> {r['answer']}")
    print()
    for meshes, shared in ((1, False), (1, True), (2, False), (2, True)):
        some = [r for r in rows if r["meshes"] == meshes and r["shared"] == shared]
        if some:
            print(
                f"{meshes} mesh, {'shared factor' if shared else 'no shared factor'}: true mechanism in the top group {np.mean([r['group_right'] for r in some]):.0%}, "
                f"mean confidence {np.mean([r['group_probability'] for r in some]):.0%}, "
                f"top answer exactly right {np.mean([r['exact'] for r in some]):.0%}, clips {len(some)} (synthetic)"
            )


if __name__ == "__main__":
    main()
