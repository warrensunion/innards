"""Clip folder in, evidence, posterior and twin out."""

from __future__ import annotations

from pathlib import Path

from . import stages
from .clip import Clip
from .evidence import Evidence
from .media import ClipError
from .posterior import Posterior


def observe(clip: Clip) -> Evidence:
    return stages.measure_dynamics(stages.listen(clip, stages.track(clip)))


def infer(evidence: list[Evidence]) -> Posterior:
    return stages.weigh(stages.candidates(evidence), evidence)


def run(clips: list[Clip], out: Path) -> Posterior:
    """Infer one object's mechanism from its clips and write everything to `out`."""
    scoring = [c.folder.name for c in clips if c.info.use == "score"]
    if scoring:
        raise ValueError(f"these clips are kept for scoring and can't be fitted on: {scoring}")
    for c in clips:
        missing = {"crank", "output"} - {p.name for p in c.info.parts if p.kind == "rotation"}
        if missing:
            raise ClipError(f"clip.json in {c.folder} has to say where the crank and the output are. Missing: {', '.join(sorted(missing))}.")
    out.mkdir(parents=True, exist_ok=True)
    evidence = [observe(c) for c in clips]
    for e in evidence:
        e.save(out / f"evidence-{e.clip}.json")
    posterior = stages.fit_dynamics(infer(evidence), evidence)
    posterior.save(out / "posterior.json")
    stages.build(posterior, out, clips[0].info.object)
    return posterior
