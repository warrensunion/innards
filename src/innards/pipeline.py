"""Clip folder in, evidence, posterior and twin out."""

from __future__ import annotations

import filecmp
from itertools import combinations
from pathlib import Path

from . import stages
from .clip import Clip
from .evidence import Evidence
from .media import LOCKED, ClipError
from .posterior import Posterior


def observe(clip: Clip) -> Evidence:
    seen = stages.track(clip)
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


def run(clips: list[Clip], out: Path) -> Posterior:
    """Infer one object's mechanism from its clips and write everything to `out`."""
    scoring = [c.folder.name for c in clips if c.info.use == "score"]
    if scoring:
        raise ClipError(
            f"Some clips are kept for scoring, so innards won't learn from them: {', '.join(scoring)}. Leave them out. If "
            'you don\'t need them for scoring, put "use": "fit" in their clip.json.'
        )
    for c in clips:
        missing = {"crank", "output"} - {p.name for p in c.info.parts if p.kind == "rotation"}
        if missing:
            raise ClipError(f"clip.json in {c.folder} has to say where the crank and the output are. Missing: {', '.join(sorted(missing))}.")
    _all_different(clips)
    _make_room(out)
    evidence = [observe(c) for c in clips]
    for e in evidence:
        e.save(out / f"evidence-{e.clip}.json")
        for warning in e.warnings:
            print(f"Note on {e.clip}: {warning}")
    posterior = stages.fit_dynamics(infer(evidence), evidence)
    posterior.save(out / "posterior.json")
    if not posterior.hypotheses:
        for old in ("twin.json", "twin.xml"):  # from an earlier run, and not of this machine
            (out / old).unlink(missing_ok=True)
        raise ClipError(
            "None of the gear trains innards knows fits what it saw and heard. Check that clip.json has the crank and the "
            "output where they are in the first frame, and that nothing hides them for long. If that's all right, the "
            f"machine may hold something it can't work out yet. What it measured is in {out}."
        )
    stages.build(posterior, out, clips[0].info.object)
    return posterior


def _all_different(clips: list[Clip]) -> None:
    for a, b in combinations(clips, 2):
        try:
            same = filecmp.cmp(a.media, b.media, shallow=False)
        except OSError as e:
            raise ClipError(LOCKED) from e
        if same:
            raise ClipError(
                f"{a.folder} and {b.folder} hold the same video. Every clip counts as new evidence, so using it twice would "
                "make innards too sure of its answer. Leave one out."
            )
        if a.folder.name.casefold() == b.folder.name.casefold():
            raise ClipError(
                f"The folders {a.folder} and {b.folder} have the same name, so one clip's results would replace the other's. "
                "Rename one."
            )


def _make_room(out: Path) -> None:
    """Make the folder for the results, unless that could write over somebody's own clip."""
    a_run = (out / "posterior.json").exists()
    if (out / "clip.json").exists() or (out / "clip.mp4").exists() and not a_run:
        raise ClipError(f"The results need a folder of their own, and {out} holds a clip. Give --out another name.")
    try:
        out.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        raise ClipError(f"The results can't go in {out}, because that folder can't be made. Give --out another name.") from e
