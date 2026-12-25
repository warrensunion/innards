"""Clip folder in, evidence, posterior and twin out."""

from __future__ import annotations

from pathlib import Path

from . import stages
from .clip import Clip
from .evidence import Evidence
from .media import ClipError
from .posterior import Posterior

LEAST_TURNS = 0.01  # the least the output turns while the crank goes round once, in the slowest train searched for
MUST_TURN = {
    "crank_steady": ("crank", "output"),
    "crank_slow": ("crank", "output"),
    "reverse": ("crank", "output"),
    "coast": ("crank",),
}


def observe(clip: Clip) -> Evidence:
    seen = stages.track(clip)
    _check_it_turns(clip, seen)
    return stages.measure_dynamics(stages.listen(clip, seen))


def _check_it_turns(clip: Clip, seen: Evidence) -> None:
    for name in MUST_TURN.get(seen.action, ()):
        if any(t.part == name and t.turns < LEAST_TURNS for t in seen.tracks):
            raise ClipError(
                f"The {name} doesn't turn in {clip.folder}, as far as innards can see. Check that clip.json has it where it "
                "is in the first frame, that it has a coloured sticker, and that nothing hides it. If it only turns very "
                "slowly, film more turns of the crank."
            )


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
    if any(out.resolve() == c.folder.resolve() for c in clips):
        raise ClipError(f"The results need a folder of their own, and {out} holds the clip. Give --out another name.")
    if out.exists() and not out.is_dir():
        raise ClipError(f"The results need a folder, and {out} is a file. Give --out another name.")
    out.mkdir(parents=True, exist_ok=True)
    evidence = [observe(c) for c in clips]
    for e in evidence:
        e.save(out / f"evidence-{e.clip}.json")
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
