"""From clips to what was measured, and from that to the odds.

Kept apart from pipeline.py, because evidence is saved under a label made from the code behind it. In one file, a change to
what a run writes would mean measuring every clip again.
"""

from __future__ import annotations

from dataclasses import replace

from . import stages
from .clip import Clip
from .evidence import Evidence
from .media import ClipError
from .posterior import Posterior


def check_parts(clip: Clip) -> None:
    missing = {"crank", "output"} - {p.name for p in clip.info.parts if p.kind == "rotation"}
    if missing:
        raise ClipError(f"clip.json in {clip.folder} has to say where the crank and the output are. Missing: {', '.join(sorted(missing))}.")


def observe(clip: Clip) -> Evidence:
    check_parts(clip)
    seen = stages.track(clip)
    if clip.info.weight_kg and clip.info.weight_radius_m:
        seen = replace(seen, weight=(clip.info.weight_kg, clip.info.weight_radius_m))
    if seen.action in ("crank_steady", "crank_slow"):  # the ratio comes from these
        lost = sorted({"crank", "output"} - {t.part for t in seen.tracks})
        if lost:
            raise ClipError(
                f"innards can't see the {' and the '.join(lost)} turn in {clip.folder}. The crank has to go round at least once "
                "and the output a third of the way, and they have to keep turning for most of the clip. Check that clip.json has "
                "each part where it is in the first frame, that there's a coloured sticker on it, and that nothing hides it. If "
                "it turns very slowly, film more turns of the crank."
            )
    return stages.measure_dynamics(stages.listen(clip, seen))


def infer(evidence: list[Evidence]) -> Posterior:
    return stages.weigh(stages.candidates(evidence), evidence)
