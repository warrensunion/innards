"""How well the sound of a synthetic clip gives up its teeth, its delay and its hidden wheels. Every number is synthetic.

    python benchmarks/audio.py whole   --seed 0 --clips 60     filmed clips: tones, delay and time, against the simple version
    python benchmarks/audio.py fast    --seed 0 --clips 60     the same at 5 crank turns a second
    python benchmarks/audio.py hidden  --seed 0 --clips 20     hidden wheels against turns, unevenness and noise, with controls
    python benchmarks/audio.py slow    --seed 0 --clips 40     counting separate clicks
    python benchmarks/audio.py spoiled --seed 0 --clips 30     warnings, on clean and on spoiled sound
    python benchmarks/audio.py levels  --seed 0 --clips 20     how loud empty orders look in quiet and in noisy clips

`whole` and `fast` film and track real video files. The rest are "quick": they skip the camera and use the simulated
angles plus the errors `simple/track.py` was seen to make. The simple generator never delays or spoils the sound, so this
file does it. Tune on seeds below 1000. The held-out block is 4100 to 4999.
"""

from __future__ import annotations

import argparse
import io
import json
import os
import shutil
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from concurrent.futures.process import BrokenProcessPool
from dataclasses import dataclass, replace
from fractions import Fraction
from functools import partial
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")  # two workers with six threads each would take the whole laptop

import replicore  # noqa: E402, F401  before the others, because it notes when the program started
import av
import numpy as np
from score import BENCH, film, random_mechanism
from scipy.signal import istft, lfilter, stft
from scipy.special import logsumexp

from replicore.audio.hear import Heard, hear
from replicore.audio.hidden import together
from replicore.clip import Clip, ClipInfo, Sound
from replicore.evidence import AngleTrack, Evidence, OrderSpectrum
from replicore.heavy import heavy_job
from replicore.mechanism import Mechanism
from replicore.shot import Recording, Shot
from replicore.simple import listen as simple
from replicore.simple.generate import make_clip, simulate, two_mesh
from replicore.simple.mjcf import place
from replicore.simple.sound import RATE, synthesize
from replicore.simple.track import track
from replicore.simple.weigh import LineScore

try:  # job 06 breaks ties from the levels alone. Compared with here if its package is in the tree.
    from replicore.belief.weigh import Sound as Belief
    from replicore.belief.weigh import look_of
except ImportError:
    Belief = None

LONGEST_DELAY = 0.06
HELD_OUT = range(4100, 5000)
SURE = np.log(20 * 73)  # 20 to 1 after allowing for 73 tries
TRIES, WAIT = 10, 60  # seconds between them, when the laptop is out of memory
TOLD_APART = np.log(10)  # what job 06 asks for before it breaks a tie


# Clips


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


def delay_of(seed: int) -> float:
    return float(np.random.default_rng([seed, 40]).uniform(-LONGEST_DELAY, LONGEST_DELAY))


def quick(seed: int, shot: Shot | None = None, machine: Mechanism | None = None, spoil=None, draw: tuple[int, ...] = (), **recording) -> Scene:
    """draw: any whole numbers, to have other teeth, noise and tracking errors for the same seed."""
    rng = np.random.default_rng(seed)
    m = machine or random_mechanism(rng)
    noise = Recording(noise_db=float(rng.uniform(-25, 0)), echo_s=float(rng.uniform(0.1, 0.6)), delay_s=delay_of(seed))
    noise, shot = replace(noise, **recording), shot or Shot(crank_hz=usual_speed(m))
    t, angles = simulate(place(m), shot.seconds, shot.crank_hz, seed)
    samples = synthesize(m, t, angles, noise, [seed + 1, *draw] if draw else seed + 1)
    if spoil:
        samples = spoil(samples)
    frames = np.arange(int(shot.seconds * shot.fps)) / shot.fps
    more = np.random.default_rng([seed, 4, *draw])
    tracks = tuple(_filmed(name, frames, np.interp(frames, t, angles[name]), more) for name in ("crank", "output"))
    info = ClipInfo(object="quick", action=shot.action, synthetic=True)
    clip = Tape(Path("."), info, Sound(samples, RATE, noise.delay_s))
    return Scene(m, clip, Evidence(f"{seed:05d}", shot.action, tracks), noise)


def usual_speed(m: Mechanism) -> float:
    return min(1.5, 7 / abs(m.speeds()["output"]))


def _filmed(name: str, t: np.ndarray, angle: np.ndarray, rng: np.random.Generator) -> AngleTrack:
    """The errors of simple/track.py on tuning clips 100 to 103: about 0.1 degrees, some of it repeating every turn."""
    once, twice = np.radians(0.15) * rng.standard_normal((2, 2))
    wrong = once @ [np.cos(angle), np.sin(angle)] + twice @ [np.cos(2 * angle), np.sin(2 * angle)]
    sigma = np.radians(0.09)
    seen = angle + wrong + sigma * rng.standard_normal(len(t))
    return AngleTrack(name, t, seen, np.full(len(t), sigma), drift=float(np.radians(0.5)))


def filmed(seed: int, crank_hz: float | None = None) -> Scene:
    """A whole clip, made by the simple generator and tracked by the simple tracker, with its sound shifted by a known
    delay. Only the shift and the scoring know the answer."""
    folder = film(seed) if crank_hz is None else _film_fast(seed, crank_hz)
    clip = Clip.open(folder)
    saved = folder / "tracks.json"
    if not saved.exists():
        track(clip).save(saved)
    truth = json.loads((folder / "truth.json").read_text(encoding="utf-8"))
    sound = clip.sound()
    recording = replace(Recording(**truth["recording"]), delay_s=delay_of(seed))
    tape = Tape(clip.folder, clip.info, replace(sound, start=sound.start + recording.delay_s))
    return Scene(Mechanism.from_json(truth["mechanism"]), tape, Evidence.load(saved), recording)


def _film_fast(seed: int, crank_hz: float) -> Path:
    """Only machines whose output a 60 fps camera can still follow."""
    folder = BENCH.parent / "audio" / f"{crank_hz:g}-{seed:05d}"
    if not (folder / "truth.json").exists():
        shutil.rmtree(folder, ignore_errors=True)
        rng = np.random.default_rng(seed)
        m = machine_with(rng, lambda m: abs(m.speeds()["output"]) * crank_hz <= 15)
        noise = Recording(noise_db=float(rng.uniform(-25, 0)), echo_s=float(rng.uniform(0.1, 0.6)))
        make_clip(m, folder, Shot(crank_hz=crank_hz), recording=noise, seed=seed)
    return folder


def machine_with(rng: np.random.Generator, fits) -> Mechanism:
    while True:
        m = random_mechanism(rng)
        if fits(m):
            return m


class Each(float):
    """Its own unevenness for each wheel of a two-stage train. The generator has one number for all of them, and asks for it
    once per wheel: crank, hidden, hidden, output."""

    def __new__(cls, wheels: tuple[float, float, float, float]):
        self = super().__new__(cls, max(wheels))
        self.left = list(wheels)
        return self

    def __mul__(self, noise):
        return self.left.pop(0) * noise


# Ways a phone can spoil the sound


def through_aac(x: np.ndarray) -> np.ndarray:
    x, buffer = (0.9 * x / np.abs(x).max()).astype(np.float32), io.BytesIO()
    with av.open(buffer, "w", format="mp4") as f:
        audio = f.add_stream("aac", rate=RATE, layout="mono", bit_rate=128_000)
        for start in range(0, len(x), 1024):
            block = av.AudioFrame.from_ndarray(x[None, start : start + 1024], format="fltp", layout="mono")
            block.sample_rate, block.pts, block.time_base = RATE, start, Fraction(1, RATE)
            f.mux(audio.encode(block))
        f.mux(audio.encode(None))
    buffer.seek(0)
    with av.open(buffer) as f:
        return np.concatenate([b.to_ndarray()[0] for b in f.decode(audio=0)])


def clipped(x: np.ndarray, share: float = 0.01) -> np.ndarray:
    top = np.quantile(np.abs(x), 1 - share)
    return np.clip(x, -top, top)


def suppressed(x: np.ndarray, most_db: float = 10.0) -> np.ndarray:
    """A textbook noise suppressor: whatever is about as loud as the quietest moment of the last second is turned down."""
    n = RATE // 50
    _, _, z = stft(x, RATE, nperseg=n, noverlap=n // 2)
    power = np.abs(z) ** 2
    slow = np.pad(lfilter([0.3], [1, -0.7], power, axis=1), ((0, 0), (99, 0)), mode="edge")
    noise = 1.6 * np.lib.stride_tricks.sliding_window_view(slow, 100, axis=1).min(axis=2)
    gain = np.maximum(1 - 1.5 * noise / np.maximum(power, 1e-20), 10 ** (-most_db / 20))
    return istft(z * gain, RATE, nperseg=n, noverlap=n // 2)[1][: len(x)]


def banged(x: np.ndarray, cut_db: float = 0.0) -> np.ndarray:
    """Three loud bangs. After each, the phone turns the gain down by cut_db and lets it creep back."""
    rng = np.random.default_rng(len(x))
    lost, y = np.zeros(len(x)), x.astype(float).copy()
    for start in rng.uniform(0.5, len(x) / RATE - 1.5, 3):
        i = int(start * RATE)
        y[i : i + 2400] += 8 * np.std(x) * rng.standard_normal(2400) * np.exp(-np.arange(2400) / 400)
        lost[i:] += cut_db * np.exp(-np.arange(len(x) - i) / RATE / 0.8)
    return y * 10 ** (-lost / 20)


# Scoring


def tones(s: Scene, spectra: tuple[OrderSpectrum, ...]) -> list[dict]:
    """For each mesh: whether its real order explains the lines best, or half of it, double, one tooth more or less, or any
    other number of teeth a visible wheel could have. The judge is the simple weigher's, so neither listener is marked by
    its own rules. The other mesh is given when any other number is tried, or the louder mesh would win for both."""
    m, ratio = s.mechanism, abs(s.mechanism.speeds()["output"])
    real = [order for _, order in m.mesh_orders()]
    if not spectra:
        return [{"order": order, "answer": "nothing"} for order in real]
    judge = LineScore(list(spectra), ratio)
    value = lambda *orders: judge([{"crank": order, "output": order / ratio} for order in orders])
    near = lambda a: any(abs(a - b) < 1e-6 * b for b in real)  # the other mesh really does sound there
    rows = []
    for c, order in zip(m.couplings, real):
        one = [1.0] * (c.a == "crank") + [ratio] * (c.b == "output")
        others = {"half": [order / 2], "double": [2 * order], "off by one": [order + d * x for x in one for d in (-1, 1)]}
        ahead = {k: max((value(o) for o in v if not near(o)), default=-np.inf) - value(order) for k, v in others.items()}
        rest = [o for o in real if o != order]
        named = [o for v in others.values() for o in v]
        any_ = [n * x for n in range(8, 101) for x in (1.0, ratio) if not near(n * x) and not any(abs(n * x - o) < 1e-6 * o for o in named)]
        ahead["another number"] = max(value(o, *rest) for o in any_) - value(order, *rest)
        best = max(ahead, key=ahead.get)
        rows.append({"order": order, "answer": best if ahead[best] >= 0 else "right"})
    return rows


def far_wheels(m: Mechanism) -> list[tuple[str, int, int]]:
    """Visible shaft, teeth on its wheel, and teeth on the hidden wheel it meets, for each mesh of a two-stage train."""
    a, b = m.couplings
    return [("crank", a.teeth_a, a.teeth_b), ("output", b.teeth_b, b.teeth_a)]


def by_level(s: Scene, spectra: tuple[OrderSpectrum, ...], partners: np.ndarray) -> list[np.ndarray]:
    """The plain way to look for a hidden wheel, from the simple version's levels: average level at the multiples of its
    speed, away from tones, their beats and the visible shafts."""
    ratio = abs(s.mechanism.speeds()["output"])
    p = min(spectra, key=lambda p: p.resolution)
    unit = 1.0 if p.reference == "crank" else ratio
    real = [o / unit for _, o in s.mechanism.mesh_orders()]
    beats = np.array([abs(i * a + j * b) for a in real for b in real for i in range(7) for j in range(-6, 7)])
    out = []
    for order in real:
        scores = np.zeros(len(partners))
        for i, teeth in enumerate(partners):
            at = np.arange(1, int(p.orders[-1] / (order / teeth)) + 1) * order / teeth
            off = [np.abs(at - np.round(at / v) * v) > 1.5 * p.resolution for v in (1 / unit, ratio / unit)]
            clear = np.abs(at[:, None] - beats).min(axis=1) > 3 * p.resolution
            at = at[off[0] & off[1] & clear]
            if len(at):
                level = p.level_db[np.round(at / p.orders[1]).astype(int)]
                scores[i] = (level.mean() - np.median(p.level_db)) * np.sqrt(len(at))
        out.append(scores)
    return out


def ranks(scores: np.ndarray, partners: np.ndarray, true: int) -> int:
    return 1 + int((scores > scores[partners == true][0]).sum())


def tie(m: Mechanism) -> list[tuple[int, int]]:
    """Hidden wheels that give the same tones and the same ratio: these two, scaled."""
    b, c = m.couplings[0].teeth_b, m.couplings[1].teeth_a
    g = np.gcd(b, c)
    return [(k * b // g, k * c // g) for k in range(1, 81) if min(k * b // g, k * c // g) >= 8 and max(k * b // g, k * c // g) <= 80]


# Experiments


def whole(seed: int, crank_hz: float | None = None) -> dict:
    s = filmed(seed, crank_hz)
    out = {"seed": seed, "noise": s.recording.noise_db, "delay": s.recording.delay_s, "meshes": len(s.mechanism.couplings)}
    plain = simple.listen(s.clip, s.evidence)
    start, busy = time.perf_counter(), time.process_time()
    h = listened(s)
    out["took"], out["busy"] = time.perf_counter() - start, time.process_time() - busy
    out["seconds"] = len(s.clip.tape.samples) / RATE
    out |= {"simple": tones(s, plain.spectra), "new": tones(s, h.evidence.spectra)}
    out["said"] = (h.evidence.audio_delay.value, h.evidence.audio_delay.sigma) if h.evidence.audio_delay else None
    still = replace(s.clip, tape=replace(s.clip.tape, start=s.clip.tape.start - s.recording.delay_s))
    e = listened(replace(s, clip=still)).evidence
    out["said_still"] = (e.audio_delay.value, e.audio_delay.sigma) if e.audio_delay else None
    out |= {"simple_still": tones(s, simple.listen(still, s.evidence).spectra)}
    out["warnings"] = [w for w in h.evidence.warnings if "delay" not in w]
    if out["meshes"] == 2:
        out["wheels"] = _wheels(s, h, plain.spectra)
    return out


def _wheels(s: Scene, h, plain: tuple[OrderSpectrum, ...] | None = None) -> dict:
    rows, pairs, wheels = [], tie(s.mechanism), []
    levels = by_level(s, plain, np.arange(8, 81)) if plain else [None, None]
    for i, ((name, teeth, true), level) in enumerate(zip(far_wheels(s.mechanism), levels)):
        r = next((r for r in h.rhythms if (r.reference, r.teeth) == (name, teeth)), None)
        row = {"heard": r is not None}
        if level is not None:
            row["simple_rank"] = ranks(level, np.arange(8, 81), true)
        if r is not None:
            odds = together(r.log_odds)
            row |= {"rank": ranks(odds, r.partner, true), "odds": float(odds[r.partner == true][0]), "wrong_odds": odds[r.partner != true].tolist()}
            wheels.append(np.array([r.log_odds[r.partner == k[i]][0] for k in pairs]))
        rows.append(row)
    total = dict(zip(pairs, together(*wheels).tolist() if wheels else [0.0] * len(pairs)))
    b, c = s.mechanism.couplings[0].teeth_b, s.mechanism.couplings[1].teeth_a
    out = {"meshes": rows, "tied": len(total)}
    if Belief and len(total) > 1 and h.evidence.spectra:
        a, d = s.mechanism.couplings[0].teeth_a, s.mechanism.couplings[1].teeth_b
        looks = [look_of(two_mesh(a, *k, d)) for k in total]
        _, lines = Belief([h.evidence.spectra], abs(s.mechanism.speeds()["output"])).listed(looks, np.zeros(len(looks)), (0.7, 0.5))
        lines = dict(zip(total, lines.tolist()))
        out |= {"belief_lead": _lead(lines, (b, c)), "belief_gain": _gain(lines, (b, c))}
    return out | {"lead": _lead(total, (b, c)), "gain": _gain(total, (b, c)), "pairs": [[int(x) for x in k] + [v] for k, v in total.items()], "true": [int(b), int(c)]}


def _lead(score: dict, true: tuple[int, int]) -> float:
    """Log odds of the best pair against all others together, below 0 if it's the wrong one, and 0 if it's less likely than
    not. Against the true pair alone, one of 20 others would often lead by luck."""
    best = max(score, key=score.get)
    lead = score[best] - logsumexp([v for k, v in score.items() if k != best]) if len(score) > 1 else np.inf
    return float(max(lead, 0.0) * (1 if best == true else -1))


def _gain(score: dict, true: tuple[int, int]) -> float:
    """Log of the true pair's chance over an even split. Its average is above 0 when the odds help, and below when they mislead.
    `_lead` alone would hide a true pair that is ruled out while two wrong ones share the lead."""
    return float(score[true] - logsumexp(list(score.values())) + np.log(len(score)))


def hidden(job: tuple[int, float, float | tuple, float]) -> dict:
    """job: seed, crank turns filmed, unevenness of the teeth, noise in dB. A negative seed is a machine with one mesh.
    Unevenness is one number, or one for each wheel: crank, the two hidden ones, output."""
    seed, turns, unevenness, noise = job
    rng = np.random.default_rng(abs(seed))
    # Only machines whose tones leave a choice. In the others the tones settle the hidden wheels, and their rhythm can't be
    # told from the two meshes knocking together.
    m = machine_with(rng, lambda m: len(m.couplings) == 1 if seed < 0 else len(m.couplings) == 2 and len(tie(m)) > 1)
    speed = usual_speed(m)
    uneven = Each(unevenness) if isinstance(unevenness, tuple) else unevenness
    # Each setting has its own noise. With one for all of them, a single unlucky draw broke the same tie wrongly 8 times.
    draw = int(turns), int(-noise), *(round(1000 * u) for u in np.atleast_1d(unevenness))
    s = quick(abs(seed), Shot(seconds=turns / speed, crank_hz=speed), m, draw=draw, unevenness=uneven, noise_db=noise)
    h = listened(s)
    out = {"seed": seed, "turns": turns, "unevenness": unevenness, "noise": noise}
    if seed < 0:
        return out | {"odds": [together(r.log_odds).tolist() for r in h.rhythms[:1]]}
    return out | _wheels(s, h, simple.listen(s.clip, s.evidence).spectra)


def slow(seed: int) -> dict:
    s = quick(seed, Shot("crank_slow", seconds=20, crank_hz=0.33))
    h = listened(s)
    ratio = abs(s.mechanism.speeds()["output"])
    real = {("crank", round(o, 3)) for _, o in s.mechanism.mesh_orders()} | {("output", round(o / ratio, 3)) for _, o in s.mechanism.mesh_orders()}
    said = {(t.reference, float(t.teeth)) for c in h.clicks for t in c.trains}
    own = [("crank", float(s.mechanism.couplings[0].teeth_a)), ("output", float(s.mechanism.couplings[-1].teeth_b))]
    rate = sum(o for _, o in s.mechanism.mesh_orders()) * 0.33
    return {"seed": seed, "meshes": len(s.mechanism.couplings), "rate": rate, "found": sum(o in said for o in own),
            "false": sum(x not in real for x in said), "tones": tones(s, h.evidence.spectra)}  # fmt: skip


SPOILERS = {
    "clean": lambda x: x,
    "clean with bangs": banged,
    "clipped, 1% of samples": clipped,
    "clipped, 0.1%": partial(clipped, share=0.001),
    "suppressed by up to 10 dB": suppressed,
    "suppressed by up to 20 dB": partial(suppressed, most_db=20.0),
    "gain cut 3 dB by bangs": partial(banged, cut_db=3.0),
    "gain cut 6 dB by bangs": partial(banged, cut_db=6.0),
    "gain cut 12 dB by bangs": partial(banged, cut_db=12.0),
}


def spoiled(job: tuple[int, str, str]) -> dict:
    from replicore.audio.recording import complaints

    seed, action, kind = job
    shot = Shot("crank_slow", seconds=15, crank_hz=0.33) if action == "crank_slow" else None
    s = quick(seed, shot, spoil=lambda x: through_aac(SPOILERS[kind](x)))
    said = " ".join(complaints(s.clip.tape))
    return {"kind": kind, "action": action, "said": [w for w in ("clipped", "suppressed", "its gain") if w in said]}


def levels(job: tuple[int, float]) -> dict:
    seed, noise = job
    s = quick(seed, noise_db=noise)
    ratio = abs(s.mechanism.speeds()["output"])
    real = [o for _, o in s.mechanism.mesh_orders()]
    out = {"noise": noise}
    for name, spectra in {"simple": simple.listen(s.clip, s.evidence).spectra, "new": listened(s).evidence.spectra}.items():
        p = min(spectra, key=lambda p: p.resolution)
        unit = 1.0 if p.reference == "crank" else ratio
        empty = p.orders > 5
        for base, lines in [(1 / unit, 3), (ratio / unit, 3), *((o / unit, 4) for o in real)]:
            empty &= np.abs(p.orders - np.round(p.orders / base) * base) > lines * p.resolution
        x = p.level_db[empty]
        out[name] = [float(np.median(x)), float((x > 8).mean()), float((x > 12).mean())] if len(x) > 300 else None
    return out


# Running and printing


NOTHING = [{"order": 0.0, "answer": "nothing"}]
MISSED = {  # what a job that crashed counts as
    "whole": lambda seed: {"seed": seed, "delay": 0.0, "meshes": 1, "simple": NOTHING, "new": NOTHING, "simple_still": NOTHING,
                           "said": None, "said_still": None, "warnings": []},
    "hidden": lambda job: {"seed": job[0], "turns": job[1], "unevenness": job[2], "noise": job[3], "odds": [], "tied": 2, "lead": 0.0, "gain": 0.0,
                           "meshes": [{"heard": False}] * 2},
    "slow": lambda seed: {"seed": seed, "rate": 0.0, "found": 0, "false": 0, "tones": NOTHING},
    "spoiled": lambda job: {"kind": job[2], "action": job[1], "said": []},
    "levels": lambda job: {"noise": job[1], "simple": None, "new": None},
}  # fmt: skip


def out_of_memory(e: Exception) -> bool:
    return isinstance(e, MemoryError) or "allocate memory" in str(e) or "nsufficient memory" in str(e)  # MuJoCo, OpenCV


def patient(work, wait: float, job):
    """Other projects can fill this laptop's memory for a while. That says nothing about the sound, so wait and try again."""
    for left in reversed(range(TRIES)):
        try:
            return work(job)
        except Exception as e:
            if not out_of_memory(e):
                raise
            print(f"OUT OF MEMORY on {job}, {left} tries left", flush=True)
            if not left:
                raise
            time.sleep(wait)


def run(work, jobs: list, workers: int, save: str | None, missed) -> list[dict]:
    """Rows in the order of the jobs. Each is saved as soon as it's done, because a held-out seed can only be read once."""
    rows, left, alone = [{} for _ in jobs], dict(enumerate(jobs)), False
    path = BENCH.parent / "audio" / f"{save}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    # "x", because writing over the rows of a held-out run would lose the only look at those seeds.
    with open(path if save else os.devnull, "x" if save else "w", encoding="utf-8") as file, heavy_job():
        while left:
            with ProcessPoolExecutor(1 if alone else workers) as pool:
                waiting = {pool.submit(patient, work, WAIT, job): i for i, job in (list(left.items())[:1] if alone else left.items())}
                for done in as_completed(waiting):
                    i = waiting[done]
                    try:
                        rows[i] = done.result()
                    except Exception as e:
                        if isinstance(e, BrokenProcessPool) and not alone:
                            continue  # one job killed its worker and took the others down. Each gets another go by itself
                        rows[i] = missed(jobs[i]) | {"crashed": repr(e)}
                        print(f"CRASHED {jobs[i]}: {e!r}", flush=True)
                    print(json.dumps({"job": left.pop(i), "row": rows[i]}, default=str), file=file, flush=True)
            alone = True
    return rows


def listened(s: Scene) -> Heard:
    """What the audio stage hears. If it crashes it has heard nothing, which every score counts as a miss."""
    try:
        return hear(s.clip, s.evidence)
    except Exception as e:
        if out_of_memory(e):
            raise
        print(f"CRASHED listening to {s.evidence.clip}: {e!r}", flush=True)
        return Heard(s.evidence)


def show_whole(rows: list[dict]) -> None:
    kinds = ("right", "half", "double", "off by one", "another number", "nothing")
    for name, label in (("new", "new"), ("simple", "simple"), ("simple_still", "simple, told the delay")):
        all_ = [t["answer"] for r in rows for t in r[name]]
        every = sum(all(t["answer"] == "right" for t in r[name]) for r in rows)
        print(f"{label:22s} meshes: " + ", ".join(f"{k} {all_.count(k)}" for k in kinds) + f" of {len(all_)}; every mesh right in {every} of {len(rows)} clips")
    for name, true in (("said", lambda r: r["delay"]), ("said_still", lambda r: 0.0)):
        error = 1000 * np.array([r[name][0] - true(r) for r in rows if r[name]])
        spread = 1000 * np.array([r[name][1] for r in rows if r[name]])
        if len(error):
            print(f"delay{' with no shift' if name == 'said_still' else '':14s} reported in {len(error)} of {len(rows)}: median error {np.median(np.abs(error)):.1f} ms, "
                  f"worst {np.abs(error).max():.1f}, over 5 ms {np.sum(np.abs(error) > 5)}, over 2 sigma {np.sum(np.abs(error) > 2 * spread)}")  # fmt: skip
    took, busy = (np.array([10 * r[k] / r["seconds"] for r in rows if k in r]) for k in ("took", "busy"))
    print(f"seconds for each 10 s of sound: median {np.median(took):.1f}, worst {took.max():.1f}, and of processor time {np.median(busy):.1f} and {busy.max():.1f}, "
          f"because other programs share the laptop; warnings about the phone in {sum(bool(r['warnings']) for r in rows)} clips")  # fmt: skip
    two = [r["wheels"] for r in rows if "wheels" in r]
    show_wheels("hidden wheels, tones leave a choice", [w for w in two if w["tied"] > 1])
    show_wheels("hidden wheels, tones settle it", [w for w in two if w["tied"] == 1])


def show_wheels(label: str, rows: list[dict], control: bool = False) -> None:
    """control: there is nothing to hear, so a tie that breaks is a false alarm, also when the right pair wins."""
    if not rows:
        return
    meshes = [m for r in rows for m in r["meshes"]]
    first = sum(m.get("rank") == 1 for m in meshes)
    plain = sum(m.get("simple_rank") == 1 for m in meshes)
    sure = sum(m.get("rank") == 1 and m["odds"] > SURE for m in meshes)
    wrong = sum(m["heard"] and max(m["wrong_odds"]) > max(SURE, m["odds"]) for m in meshes)
    print(f"{label}: first of 73 in {first} of {len(meshes)} (levels alone {plain}), 20 to 1 and right {sure}, 20 to 1 and wrong {wrong}", end="")
    tied = [r for r in rows if r["tied"] > 1]
    for who, lead, gain in (("", "lead", "gain"), ("job 06 from levels, ", "belief_lead", "belief_gain")):
        some = [r for r in tied if lead in r]
        if not some:
            continue
        right, misled = sum(r[lead] > TOLD_APART for r in some), sum(r[lead] < -TOLD_APART for r in some)
        broke = f"FALSE ALARMS {right + misled} ({right} right by luck, {misled} wrong)" if control else f"broken rightly {right}, wrongly {misled}"
        gains = np.array([r[gain] for r in some])
        error = gains.std(ddof=1) / np.sqrt(len(gains)) if len(gains) > 1 else np.inf
        # Honest odds put the true pair under a tenth of its even share in at most a tenth of the machines.
        print(f"; {who}ties {broke} of {len(some)}, true pair under a tenth of its even share {np.sum(gains < np.log(0.1))}, "
              f"log score over an even split {gains.mean():+.2f}, give or take {error:.2f}", end="")  # fmt: skip
    print()


ALIKE = {"25% uneven": 0.25, "10% uneven": 0.1, "3% uneven": 0.03, "perfectly even teeth": 0.0}
VISIBLE_ONLY = (0.25, 0.0, 0.0, 0.25)
DIFFER = {"hidden wheels 10% and 3%": (0.1, 0.1, 0.03, 0.1), "hidden wheels 3% and 10%": (0.1, 0.03, 0.1, 0.1), "only visible wheels uneven, 25%": VISIBLE_ONLY}
SWEEP = [(t, u, n) for t in (6, 12, 24, 48) for u in ALIKE.values() for n in (-20.0, 0.0)] + [(t, u, -20.0) for t in (12, 24, 48) for u in DIFFER.values()]
ONE_MESH = [(t, u, -20.0) for t in (12, 48) for u in (0.25, 0.0)]


def show_hidden(rows: list[dict]) -> None:
    names = {u: name for name, u in (ALIKE | DIFFER).items()}
    for t, u, n in SWEEP:
        some = [r for r in rows if r["seed"] >= 0 and (r["turns"], r["unevenness"], r["noise"]) == (t, u, n)]
        control = u in (0.0, VISIBLE_ONLY)
        show_wheels(f"{'CONTROL ' * control}{t:2d} turns, {names[u]}, noise {n:3.0f} dB", some, control)
    for t, u, _ in ONE_MESH:
        odds = [o for r in rows if r["seed"] < 0 and (r["turns"], r["unevenness"]) == (t, u) for o in r["odds"]]
        print(f"CONTROL no hidden shaft, {t} turns, {u:.0%} uneven: some wheel at 20 to 1 in {sum(max(o) > SURE for o in odds)} of {len(odds)}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", choices=["whole", "fast", "hidden", "slow", "spoiled", "levels"])
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--clips", type=int, default=20)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--save", help="also keep every row, as it finishes, in data/audio/<name>.jsonl")
    args = parser.parse_args()
    seeds = range(args.seed, args.seed + args.clips)
    if args.save and (BENCH.parent / "audio" / f"{args.save}.jsonl").exists():
        parser.error(f"{args.save}.jsonl exists already, and its rows would be lost. Choose another name")
    if not args.save and seeds[-1] >= HELD_OUT.start and seeds[0] < HELD_OUT.stop:
        print("WARNING: these seeds are held out, to be read once, and without --save nothing is kept")
    print(f"{args.what}, seeds {seeds[0]} to {seeds[-1]}, synthetic")
    if args.what in ("whole", "fast"):
        show_whole(run(partial(whole, crank_hz=5.0 if args.what == "fast" else None), list(seeds), args.workers, args.save, MISSED["whole"]))
    elif args.what == "hidden":
        show_hidden(run(hidden, [(k * seed, *x) for k, cells in ((1, SWEEP), (-1, ONE_MESH)) for x in cells for seed in seeds], args.workers, args.save, MISSED["hidden"]))
    elif args.what == "slow":
        rows = run(slow, list(seeds), args.workers, args.save, MISSED["slow"])
        for low, high in ((0, 15), (15, 25), (25, 40), (40, 1e9)):
            some = [r for r in rows if low <= r["rate"] < high]
            if some:
                answers = [t["answer"] for r in some for t in r["tones"]]
                print(f"{low} to {high:g} clicks a second, {len(some)} clips: visible wheels counted right {sum(r['found'] for r in some)} of {2 * len(some)}, "
                      f"wrong counts {sum(r['false'] for r in some)}; from order spectra {answers.count('right')} of {len(answers)} meshes right")  # fmt: skip
    elif args.what == "spoiled":
        rows = run(spoiled, [(s, a, k) for k in SPOILERS for a in ("crank_steady", "crank_slow") for s in seeds], args.workers, args.save, MISSED["spoiled"])
        for k in SPOILERS:
            for a in ("crank_steady", "crank_slow"):
                some = [r["said"] for r in rows if (r["kind"], r["action"]) == (k, a)]
                print(f"{k:28s} {a:13s}" + "".join(f"{w} {sum(w in s for s in some)}, " for w in ("clipped", "suppressed", "its gain")) + f"of {len(some)}")
    else:
        rows = run(levels, [(s, n) for n in (-25.0, -10.0, 0.0) for s in seeds], args.workers, args.save, MISSED["levels"])
        for name in ("simple", "new"):
            for n in (-25.0, -10.0, 0.0):
                x = np.array([r[name] for r in rows if r["noise"] == n and r[name]])
                print(f"{name:7s} noise {n:4.0f} dB: empty orders at {x[:, 0].mean():4.1f} dB, over 8 dB {x[:, 1].mean():.2%}, over 12 dB {x[:, 2].mean():.2%}")


if __name__ == "__main__":
    main()
