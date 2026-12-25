"""Clip folder in, evidence, posterior and twin out."""

from __future__ import annotations

import filecmp
import json
import shutil
from dataclasses import asdict, replace
from itertools import combinations
from pathlib import Path

import numpy as np

from . import stages
from .clip import Clip
from .evidence import Evidence
from .media import LOCKED, ClipError
from .posterior import Posterior


def observe(clip: Clip) -> Evidence:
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
    evidence = []
    for number, c in enumerate(clips, 1):
        print(f"Measuring {c.folder.name}, {number} of {len(clips)}. This can take a few minutes.", flush=True)
        evidence.append(observe(c))
    for e in evidence:
        for warning in e.warnings:
            print(f"Note on {e.clip}: {warning}")
    posterior = stages.fit_dynamics(infer(evidence), evidence)
    try:
        _write(out, clips, evidence, posterior)
    except OSError as e:
        raise ClipError(f"The results can't be written in {out}. Put this right, or give --out another name: {e}") from e
    if not posterior.hypotheses:
        raise ClipError(
            "None of the gear trains innards knows fits what it saw and heard. Check that clip.json has the crank and the "
            "output where they are in the first frame, and that nothing hides them for long. If that's all right, the "
            f"machine may hold something it can't work out yet. What it measured is in {out}."
        )
    return posterior


def _write(out: Path, clips: list[Clip], evidence: list[Evidence], posterior: Posterior) -> None:
    """Replace an earlier run's files with this one's. The old twin goes first and the new one comes last, so a run that is
    stopped halfway never leaves a twin beside another machine's clip."""
    _make_room(out)  # again, because somebody may have put a clip there in the minutes since
    view = json.dumps(_for_the_page(clips[0], evidence, posterior), allow_nan=False)  # before anything old goes
    odds, video = out / "posterior.json", out / "clip.mp4"
    for old in ("twin.json", "twin.xml", "view.json"):
        (out / old).unlink(missing_ok=True)
    if odds.exists():
        for old in out.glob("evidence-*.json"):
            with old.open(encoding="utf-8", errors="replace") as f:
                ours = f.read(9) in ("", '{"clip": ')  # empty when a run was stopped just as it made the file
            if ours:
                old.unlink()
    posterior.save(odds)  # before the rest, because it marks the folder as a run's and not somebody's clip
    for e in evidence:
        e.save(out / f"evidence-{e.clip}.json")
    if video.exists():
        video.chmod(0o666)  # an older version left a read-only copy of a read-only clip
    shutil.copyfile(clips[0].media, video)
    (out / "view.json").write_text(view, encoding="utf-8")
    if posterior.hypotheses:
        stages.build(posterior, out, clips[0].info.object)


def _for_the_page(clip: Clip, evidence: list[Evidence], posterior: Posterior) -> dict:
    """What the viewer shows beside the twin. The tracks are of the clip it plays, so the two can turn in step."""
    advice = stages.advise(posterior, evidence)
    start = {p.name: float(np.arctan2(p.centre[1] - p.tip[1], p.tip[0] - p.centre[0])) for p in clip.info.parts if p.tip}
    real = {t.part: np.isfinite(t.t) & np.isfinite(t.angle) for t in evidence[0].tracks}
    return {
        "schema": "innards.view/1",
        "clip": {"name": evidence[0].clip, "action": clip.info.action, "synthetic": clip.info.synthetic, "slow_motion": clip.info.slow_motion},
        "tracks": [
            {
                "part": t.part,
                "t": t.t[real[t.part]].round(6).tolist(),
                "angle": t.angle[real[t.part]].round(5).tolist(),
                "start": start.get(t.part),
            }
            for t in evidence[0].tracks
        ],
        "measured": [
            {"clip": e.clip, "what": what, **asdict(number)}
            for e in evidence
            for what in ("lost_motion", "coast_viscous", "coast_coulomb", "inertia")
            if (number := getattr(e, what)) and np.isfinite([number.value, number.sigma]).all()
        ],
        "warnings": [{"clip": e.clip, "text": text} for e in evidence for text in e.warnings],
        "advice": {"why": advice[0].why, "shot": asdict(advice[0].shot)} if advice else None,
    }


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
