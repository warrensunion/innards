"""The audio stage on simulated machines whose answer is known. All synthetic."""

import json
import os
from contextlib import nullcontext
from dataclasses import replace

import audio as bench
import numpy as np
import pytest

from replicore.audio import hidden, listen
from replicore.audio.align import Aligned, align
from replicore.audio.bands import Bands, split
from replicore.audio.hear import hear
from replicore.audio.hidden import rhythm, strengths, together
from replicore.audio.listen import _one_way, _silent, order_spectrum
from replicore.audio.orders import floor
from replicore.audio.recording import complaints
from replicore.clip import ClipInfo, Sound
from replicore.evidence import AngleTrack, Evidence, OrderSpectrum
from replicore.shot import Shot
from replicore.simple.generate import one_mesh, two_mesh
from replicore.simple.mjcf import place
from replicore.simple.sound import RATE, synthesize
from replicore.version import modules_of

TRAIN = two_mesh(40, 67, 72, 77)
QUIET = {"noise_db": -15.0, "echo_s": 0.25}


@pytest.fixture(scope="module")
def train():
    s = bench.quick(5, machine=TRAIN, **QUIET)
    return s, hear(s.clip, s.evidence)


@pytest.mark.parametrize("delay", [-0.06, 0.0, 0.045])
def test_the_delay_is_found_from_the_sound_alone(delay):
    s = bench.quick(3, machine=one_mesh(45, 15), delay_s=delay, **QUIET)
    said = listen(s.clip, s.evidence).audio_delay
    assert abs(said.value - delay) < 0.005
    assert said.sigma < 0.003


def test_a_delay_no_longer_hides_the_tones():
    s = bench.quick(3, machine=one_mesh(45, 15), delay_s=0.055, **QUIET)
    from replicore.simple.listen import listen as simple

    late, fixed = (next(p for p in f(s.clip, s.evidence).spectra if p.reference == "crank") for f in (simple, listen))
    assert fixed.level_at(45) > late.level_at(45) + 6


def _steady_hand(constant: bool, silent: bool = False, back: bool = False):
    """A machine turned at exactly one speed, or with the drift and rhythm of a hand, and perhaps back again halfway."""
    m, seconds = place(one_mesh(45, 15)), 8.0
    t = np.arange(int(seconds * 500)) / 500
    crank = 2 * np.pi * (1.5 * t + (0 if constant else 0.02 * np.sin(2 * np.pi * 1.5 * t) + 0.05 * np.sin(2 * np.pi * 0.3 * t)))
    if back:
        crank = np.minimum(crank, 2 * crank[len(crank) // 2] - crank)
    angles = {"crank": crank, "output": -3 * crank}
    samples = synthesize(m, t, angles, bench.Recording(noise_db=-15.0, delay_s=0.03), 1)
    if silent:
        samples = np.random.default_rng(0).normal(0, 0.1, len(samples)).astype(np.float32)
    frames = np.arange(int(seconds * 60)) / 60
    rng = np.random.default_rng(2)
    tracks = tuple(
        AngleTrack(k, frames, np.interp(frames, t, a) + 0.0015 * rng.standard_normal(len(frames)), np.full(len(frames), 0.0015))
        for k, a in angles.items()
    )
    clip = bench.Tape(None, ClipInfo(object="test"), Sound(samples, RATE, 0.03))
    return clip, Evidence("test", "crank_steady", tracks)


def test_no_delay_is_reported_when_the_speed_never_changes():
    h = hear(*_steady_hand(constant=True))
    e = h.evidence
    assert e.audio_delay is None
    assert not replace(h.aligned, delay=0.0).sure  # not only because the guess ran to the end of the search
    assert any("delay" in w for w in e.warnings)
    assert next(p for p in e.spectra if p.reference == "crank").level_at(45) > 20  # and it isn't needed
    assert listen(*_steady_hand(constant=False)).audio_delay is not None


@pytest.mark.parametrize("missed", [0.0, 3.8])
def test_a_crank_turned_forward_and_back_is_still_heard(missed):
    """It ends where it began, and the sound may have only one of the two halves."""
    clip, e = _steady_hand(constant=False, back=True)
    clip = replace(clip, tape=replace(clip.tape, samples=clip.tape.samples[int(missed * RATE) :], start=clip.tape.start + missed))
    e = listen(clip, e)
    assert next(p for p in e.spectra if p.reference == "crank").level_at(45) > 20
    assert abs(e.audio_delay.value - 0.03) < 0.005


def test_no_delay_is_told_when_it_could_as_well_be_an_angle_error():
    """A hand that speeds up once a turn makes a delay look like an angle error that repeats once a turn. Here it does little
    else, and the output repeats with the crank. The delay came out 7 ms wrong, with a stated error of 2."""
    s = bench.filmed(603, None)
    still = replace(s.clip, tape=replace(s.clip.tape, start=s.clip.tape.start - s.recording.delay_s))
    delay = hear(still, s.evidence).evidence.audio_delay
    assert delay is None or abs(delay.value) < 0.005


def test_noise_alone_is_never_close_to_giving_a_delay():
    clip, e = _steady_hand(constant=False, silent=True)
    for seed in range(4):
        noise = np.random.default_rng(seed).normal(0, 0.1, len(clip.tape.samples)).astype(np.float32)
        a = align(split(Sound(noise, RATE, 0.03)), list(e.tracks))
        assert not a.sure and a.power < 250


def test_noise_alone_gives_no_delay_and_no_wheels():
    h = hear(*_steady_hand(constant=False, silent=True))
    assert h.evidence.audio_delay is None
    assert all(r.log_odds.max() < bench.SURE for r in h.rhythms)


def test_the_pipeline_gets_the_same_evidence_without_the_rhythm(train):
    s, whole = train
    alone = listen(s.clip, s.evidence)
    assert whole.rhythms and alone.audio_delay == whole.evidence.audio_delay and alone.warnings == whole.evidence.warnings
    for a, b in zip(alone.spectra, whole.evidence.spectra, strict=True):
        assert a.reference == b.reference and a.peaks == b.peaks and np.array_equal(a.level_db, b.level_db)


def test_work_on_the_rhythm_does_not_mean_measuring_every_clip_again():
    """Saved evidence is labelled with the code behind it. The rhythm also took 17 of 20 seconds, only to be thrown away."""
    unused = {f"replicore.audio.{name}" for name in ("hear", "hidden", "clicks", "tones")}
    assert not unused & modules_of(listen).keys() and unused <= modules_of(hear).keys()


def test_sound_counts_while_any_part_is_on_film():
    """A tracker may lose one part early. The sound after that still belongs to the other."""
    clip, e = _steady_hand(constant=False)
    whole, late = e.track("output"), clip.sound()
    crank = e.track("crank")
    early = replace(crank, t=crank.t[:200], angle=crank.angle[:200], sigma=crank.sigma[:200])
    samples = np.where(late.t > early.t[-1] + 0.5, late.samples, 0)
    assert not _silent(replace(late, samples=samples), [early, whole])


@pytest.mark.parametrize("hiss", ["before", "after"])
def test_a_hiss_outside_the_film_is_not_the_sound_of_the_turning(hiss):
    """A little sound from outside the film is kept, in case of a delay. The rest of this clip is silent, and tones that are
    missing from it say nothing about the gears."""
    clip, e = _steady_hand(constant=False)
    t = e.tracks[0].t
    start, end = t[0] - 0.3, t[-1] + 0.3
    samples = np.zeros(int((end - start) * RATE), np.float32)
    when = start + np.arange(len(samples)) / RATE
    outside = when < t[0] if hiss == "before" else when > t[-1]
    samples[outside] = np.random.default_rng(0).normal(0, 0.1, outside.sum())
    heard = listen(replace(clip, tape=Sound(samples, RATE, start)), e)
    assert heard.spectra == () and heard.audio_delay is None and "silent" in heard.warnings[-1]


@pytest.mark.parametrize("which, wave", [(0, np.cos), (1, np.sin), (2, lambda x: np.cos(2 * x)), (3, lambda x: np.sin(2 * x))])
def test_an_angle_error_that_repeats_every_turn_is_put_right(which, wave):
    s = bench.quick(8, machine=one_mesh(60, 25), **QUIET)
    crank = s.evidence.track("crank")
    wrong = np.radians(1.2)
    bent = replace(crank, angle=crank.angle + wrong * wave(crank.angle))
    told = align(split(s.clip.sound()), [bent, s.evidence.track("output")])
    straight = align(split(s.clip.sound()), list(s.evidence.tracks))
    assert told.wobble["crank"] - straight.wobble["crank"] == pytest.approx(-wrong * np.eye(4)[which], abs=np.radians(0.15))


def test_a_hidden_wheel_is_heard_in_uneven_teeth():
    """64 and 72 teeth on the hidden shaft make the same tones as 8 and 9, 16 and 18, and so on. Only this tells them apart."""
    s = bench.quick(5, machine=two_mesh(40, 64, 72, 77), **QUIET)
    h = hear(s.clip, s.evidence)
    for name, teeth, true in bench.far_wheels(s.mechanism):
        r = next(r for r in h.rhythms if (r.reference, r.teeth) == (name, teeth))
        assert r.partner[r.log_odds.argmax()] == true
        assert r.log_odds.max() > bench.SURE
    assert bench._wheels(s, h)["lead"] > bench.SURE


@pytest.mark.parametrize("machine, unevenness", [(TRAIN, 0.0), (one_mesh(45, 15), 0.25), (one_mesh(45, 15), 0.0)])
def test_nothing_is_heard_where_there_is_nothing(machine, unevenness):
    """Perfect teeth, and a machine with no hidden shaft. Both once looked like an answer."""
    s = bench.quick(5, machine=machine, unevenness=unevenness, **QUIET)
    h = hear(s.clip, s.evidence)
    assert h.rhythms
    assert all(r.log_odds.max() < bench.SURE for r in h.rhythms)


def test_a_long_clip_of_perfect_teeth_still_says_nothing():
    """Where the two meshes knock together repeats with the hidden shaft too. Over many turns even a trace of that adds up."""
    s = bench.quick(203, Shot(seconds=32, crank_hz=1.5), TRAIN, unevenness=0.0, **QUIET)
    h = hear(s.clip, s.evidence)
    assert {r.teeth for r in h.rhythms} >= {40, 77}
    assert all(r.log_odds.max() < bench.SURE for r in h.rhythms)


def test_uneven_visible_wheels_are_not_blamed_on_a_hidden_one():
    """Here 27 knocks of the second mesh are two turns of the crank, so the crank's own teeth once looked like 27 hidden ones."""
    s = bench.filmed(106, None)
    h = hear(s.clip, s.evidence)
    assert {("crank", 33), ("output", 9)} <= {(r.reference, r.teeth) for r in h.rhythms}
    assert bench._wheels(s, h)["lead"] > -bench.TOLD_APART


@pytest.mark.parametrize("phase", [0.0, np.pi / 2])
@pytest.mark.parametrize("harmonics", [range(5, 10), range(10, 17), range(17, 30)])
@pytest.mark.parametrize("source", ["other tone", "other shaft"])
def test_no_harmonic_of_a_known_rhythm_passes_for_a_hidden_wheel(source, harmonics, phase):
    """Made-up knocks with perfect hidden teeth. The other tone or the other shaft comes round every 33 knocks, so each
    harmonic of it that the background leaves out, in either phase, shows up as 33 teeth."""
    n, rng = np.arange(480), np.random.default_rng(1)
    crank, rate, output = n / 40, 0.6181, n * 0.0343
    if source == "other tone":
        rate = 20 / 33
        known = rate * n
    else:
        output = known = n * 7 / 33
    leak = sum(0.04 * np.cos(2 * np.pi * k * known + phase) for k in harmonics)
    knock = 1 + 0.1 * rng.standard_normal(40)[n % 40] + 0.1 * rng.standard_normal(len(n)) + leak
    odds = rhythm(knock, [(crank, 40), (output, None)], [(rate, [])])[0]
    assert max(odds[33 - 8], odds[66 - 8]) < 2
    assert odds.max() < bench.SURE, f"{8 + odds.argmax()} teeth at {odds.max():.1f}"


def test_slow_clicks_are_counted():
    s = bench.quick(9, Shot("crank_slow", seconds=15, crank_hz=0.33), one_mesh(24, 18), **QUIET)
    clicks = {c.reference: c for c in hear(s.clip, s.evidence).clicks}
    assert clicks["crank"].per_turn == pytest.approx(24, abs=2)
    assert [t.teeth for t in clicks["crank"].trains] == [24]
    assert [t.teeth for t in clicks["output"].trains] == [18]


def test_an_empty_order_looks_the_same_in_a_quiet_and_a_noisy_clip():
    rows = [bench.levels((35, noise))["new"] for noise in (-25.0, 0.0)]
    assert abs(rows[0][0] - rows[1][0]) < 1.0
    assert max(r[1] for r in rows) < 0.02


def test_what_is_too_fast_to_be_teeth_does_not_fold_into_the_spectrum():
    """At a turn a second the spectrum has 1050 samples a second, so a 900 Hz flutter would look like 150 teeth."""
    t = np.arange(8 * 6000) / 6000
    rows = 1 + 0.1 * np.random.default_rng(0).standard_normal((2, len(t))) + 0.1 * np.cos(2 * np.pi * 900 * t)
    crank = AngleTrack("crank", t[::100], 2 * np.pi * t[::100], np.full(len(t[::100]), 0.001))
    p = order_spectrum(Bands(t, rows, ()), crank, Aligned(0.0, 0.001, {"crank": np.zeros(4)}, 0.0, 0.0))
    assert p.level_at(150) < 12


def test_what_is_too_fast_to_be_teeth_does_not_fold_into_the_knocks():
    """45 teeth a second are looked at 1080 times a second, so a flutter at 1126 Hz would pass for one at 46."""
    t = np.arange(8 * 6000) / 6000
    row = 1 + 0.3 * np.cos(2 * np.pi * 45 * t) + 0.3 * np.cos(2 * np.pi * 1126 * t)
    row += 0.01 * np.random.default_rng(0).standard_normal(len(t))
    knock, _ = strengths(Bands(t, np.array([row, row]), ()), t, t, 45, 1.0)
    assert knock.std() < 0.05


def test_only_one_stroke_of_a_rocking_crank_is_used():
    """It creeps forward a little every time, so the lowest and the highest angle are many strokes apart."""
    t = np.arange(20 * 60) / 60
    angle = np.interp(t, np.arange(0, 21, 2.5), 2 * np.pi * np.array([0, 3.0, 0.2, 3.2, 0.4, 3.4, 0.6, 3.6, 0.8]))
    angle += np.random.default_rng(0).normal(0, 0.01, len(t))
    (kept,), _ = _one_way([AngleTrack("crank", t, angle, np.full(len(t), 0.01))], Sound(np.zeros(20 * 100, np.float32), 100, 0.0))
    assert kept.turns > 2.5
    assert np.ptp(kept.t) < 3


def test_a_clip_that_rocks_the_crank_is_left_out():
    clip, e = _steady_hand(constant=False, back=True)
    e = replace(e, action="reverse")
    assert listen(clip, e) is e


def test_a_very_long_clip_uses_only_what_it_needs():
    """Ten minutes would need several gigabytes, and two minutes already say everything."""
    t = np.arange(600 * 60) / 60
    tracks = [AngleTrack(name, t, k * 2 * np.pi * 1.5 * t, np.full(len(t), 0.001)) for name, k in (("crank", 1), ("output", -2))]
    kept, sound = _one_way(tracks, Sound(np.zeros(600 * 100, np.float32), 100, 0.0))
    assert 100 < kept[0].t[-1] - kept[0].t[0] < 130
    assert 100 < len(sound.samples) / sound.rate < 130
    assert kept[1].turns == pytest.approx(2 * kept[0].turns)


def _breaks_on_seven(seed):
    if seed == 7:
        raise ValueError("no")
    if seed == 9:
        os._exit(1)
    return {"seed": seed}


def _short_of_memory(job):
    marker, times = job
    tries = marker.read_text() + "x" if marker.exists() else "x"
    marker.write_text(tries)
    if len(tries) <= times:
        raise MemoryError if len(tries) > 1 else ValueError("Error: engine error: Could not allocate memory")
    return {"tries": len(tries)}


def test_a_tie_is_broken_only_against_all_other_pairs_together():
    """With 20 other pairs, the luckiest often beats the true one by a little."""
    many = {(k, k): 0.0 for k in range(20)}
    assert abs(bench._lead(many | {(5, 5): 3.0}, (0, 0))) < bench.TOLD_APART
    assert abs(bench._lead(many | {(5, 5): 3.0}, (5, 5))) < bench.TOLD_APART
    assert bench._lead(many | {(5, 5): 6.0}, (5, 5)) == pytest.approx(6 - np.log(19))
    assert bench._lead(many | {(5, 5): 6.0}, (0, 0)) == pytest.approx(np.log(19) - 6)
    assert bench._lead(many, (5, 5)) == 0


def test_silence_alone_never_breaks_a_tie():
    """The smallest pair in a tie can't be heard and can't be ruled out, and both meshes rule out every other. That's mostly
    one fact, that the teeth on this shaft are even."""
    silent = np.array([0.0, -20.0, -20.0, -20.0])
    pairs = together(silent, silent)
    assert abs(pairs[0] - np.logaddexp.reduce(pairs[1:])) < 0.5
    five = together(5 * silent, 5 * silent)  # five clips, added up wheel by wheel
    assert abs(five[0] - np.logaddexp.reduce(five[1:])) < 0.5


def test_one_wheel_can_be_heard_beside_one_that_is_too_even():
    """The true pair is heard in one mesh and ruled out by the other, whose wheel is too even. It has to win clearly."""
    heard, silent = np.array([0.0, 12.0, -20.0, -20.0]), np.array([0.0, -20.0, -20.0, -20.0])
    for pairs in (together(heard, silent), together(silent, heard)):
        assert pairs[1] - np.logaddexp.reduce(np.delete(pairs, 1)) > bench.SURE


def _heard(machine, crank, output):
    """What `_wheels` gets, with the log odds of each mesh for each pair in the tie, and 0 for every other count."""
    rhythms = []
    for i, ((name, teeth, _), odds) in enumerate(zip(bench.far_wheels(machine), (crank, output))):
        all_ = np.zeros(len(hidden.PARTNERS))
        for pair, x in zip(bench.tie(machine), odds):
            all_[hidden.PARTNERS == pair[i]] = x
        rhythms.append(hidden.Rhythm(name, teeth, hidden.PARTNERS, all_, 0.1, 0.1))
    scene = bench.Scene(machine, None, None, None)
    return bench._wheels(scene, bench.Heard(Evidence("made up", "crank_steady"), tuple(rhythms)))


def test_the_benchmark_says_when_any_other_number_explains_the_sound_better():
    """The machine knocks 40 times a crank turn, but the lines are at 57, which is neither half, double nor one tooth off."""
    orders, rng = np.arange(0, 250, 0.03), np.random.default_rng(0)
    scene = bench.Scene(one_mesh(40, 20), None, None, None)
    for line, answer in ((57, "another number"), (40, "right")):
        spectra = []
        for name, turns in (("crank", 1), ("output", 2)):
            level = 10 * np.log10(rng.exponential(1, len(orders)) + 1e-3)
            for k in (1, 2, 3, 4):
                level[np.abs(orders - k * line / turns) < 0.05] = 30 - 3 * k
            spectra.append(OrderSpectrum(name, orders, level, 0.1, ()))
        assert [t["answer"] for t in bench.tones(scene, tuple(spectra))] == [answer]


def test_saved_rows_are_never_written_over(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(bench, "BENCH", tmp_path / "bench")
    monkeypatch.setattr(bench, "heavy_job", nullcontext)
    bench.run(None, [], 1, "x", None)
    with pytest.raises(FileExistsError):
        bench.run(None, [], 1, "x", None)
    monkeypatch.setattr("sys.argv", ["audio.py", "slow", "--seed", "10", "--save", "x"])
    with pytest.raises(SystemExit):
        bench.main()
    monkeypatch.setattr(bench, "run", lambda *a: [])
    monkeypatch.setattr("sys.argv", ["audio.py", "slow", "--seed", "4990"])
    bench.main()
    assert "WARNING: these seeds are held out" in capsys.readouterr().out


def test_the_benchmark_combines_the_wheels_the_same_way():
    m = two_mesh(40, 36, 15, 77)
    assert bench.tie(m) == [(24, 10), (36, 15), (48, 20), (60, 25), (72, 30)]
    silent, true = np.array([0.0, -20, -20, -20, -20]), np.array([0.0, 12, -20, -20, -20])
    assert _heard(m, silent, silent)["lead"] == pytest.approx(0, abs=0.5)
    assert _heard(m, true, silent)["lead"] > bench.SURE
    assert _heard(m, true, silent)["gain"] == pytest.approx(np.log(5), abs=0.01)  # as good as certain, over 1 in 5
    two_wrong = np.array([0.0, -1, 20, 20, -20])
    wrong = _heard(m, two_wrong, two_wrong)
    assert wrong["lead"] == 0  # no pair beats all the others together
    assert wrong["gain"] < -20  # but the true one is as good as ruled out


def _joint(other):
    """1 where a knock of the other mesh falls on this one, down to 0 within a fifth of a knock."""
    return np.exp(-(((other - np.round(other)) / 0.1) ** 2))


@pytest.mark.parametrize("on", [True, False])
def test_two_known_patterns_that_multiply_do_not_pass_for_a_hidden_wheel(on, monkeypatch):
    """33 uneven teeth and meshes that knock together every 22 knocks: the product repeats every 66."""
    if not on:
        monkeypatch.setattr(hidden, "_mixtures", lambda *a: [])
    r, n = np.random.default_rng(3), np.arange(400)
    knock = (1 + 0.3 * r.standard_normal(33)[n % 33]) * (1 + 0.3 * np.cos(2 * np.pi * n * 9 / 22)) + 0.1 * r.standard_normal(400)
    odds, *_ = rhythm(knock, [(n / 33, 33)], [(9 / 22, [])])
    assert (odds[hidden.PARTNERS == 66][0] < 2) == on


@pytest.mark.parametrize("on", [True, False])
def test_part_of_a_slow_mixture_does_not_pass_for_a_hidden_wheel(on, monkeypatch):
    """Tuning machine 802 from its crank. 44 uneven teeth and meshes that knock together every 33 knocks: the product repeats
    every 132, more than any wheel here has, but half of it repeats every 66 as well."""
    if not on:
        monkeypatch.setattr(hidden, "_mixtures", lambda *a: [])
    r, n = np.random.default_rng(3), np.arange(1000)
    knock = (1 + 0.3 * r.standard_normal(44)[n % 44]) * (1 - 0.6 * _joint(n * 26 / 33)) + 0.1 * r.standard_normal(1000)
    odds, *_ = rhythm(knock, [(n / 44, 44)], [(26 / 33, [])])
    assert (odds[hidden.PARTNERS == 66][0] < 2) == on


def test_the_visible_wheels_own_teeth_do_not_pass_for_a_hidden_wheel_with_as_many():
    """Nothing can tell the two apart, so it has to score 0 or less. Here the tone also fits 72 teeth on the other visible shaft,
    which isn't in this mesh. With one size for both, the 54 were taken for less uneven than they are (tuning machine 837)."""
    n, odds = np.arange(1500), []
    for seed, uneven in enumerate(np.geomspace(0.02, 0.4, 8)):
        r = np.random.default_rng(seed)
        knock = 1 + uneven * r.standard_normal(54)[n % 54] + 0.2 * r.standard_normal(1500)
        odds.append(rhythm(knock, [(n / 54, 54), (n / 72, 72)], [])[0][hidden.PARTNERS == 54][0])
    assert max(odds) < 1


def test_a_real_hidden_wheel_is_still_heard_where_a_mixture_could_pass_for_it():
    r, n = np.random.default_rng(3), np.arange(1000)
    knock = 1 + 0.3 * r.standard_normal(44)[n % 44] - 0.6 * _joint(n * 26 / 33) + 0.1 * r.standard_normal(66)[n % 66]
    odds, *_ = rhythm(knock + 0.15 * r.standard_normal(1000), [(n / 44, 44)], [(26 / 33, [])])
    assert odds[hidden.PARTNERS == 66][0] > bench.SURE


@pytest.mark.parametrize("on", [True, False])
def test_the_other_visible_wheel_heard_through_joint_knocks_is_no_hidden_wheel(on, monkeypatch):
    """Tuning machine 802 from its output. The crank's 44 teeth knock 33 times for every 26 knocks here, and are heard when both
    fall together. That repeats every 104 knocks, and half of it every 52."""
    if not on:
        monkeypatch.setattr(hidden, "_mixtures", lambda *a: [])
    r, n = np.random.default_rng(3), np.arange(1000)
    crank = n * 33 / 26  # knocks of the other mesh
    heard = _joint(crank) * (0.5 + 0.3 * r.standard_normal(44)[np.round(crank).astype(int) % 44])
    knock = 1 + 0.2 * r.standard_normal(39)[n % 39] + heard + 0.1 * r.standard_normal(1000)
    odds, *_ = rhythm(knock, [(n / 39, 39), (crank / 44, None)], [(33 / 26, [44])])
    assert (odds[hidden.PARTNERS == 52][0] < 2) == on


@pytest.mark.slow  # starts worker processes
def test_the_benchmark_waits_when_other_programs_fill_the_memory(tmp_path, monkeypatch):
    monkeypatch.setattr(bench, "BENCH", tmp_path / "bench")
    monkeypatch.setattr(bench, "heavy_job", nullcontext)
    monkeypatch.setattr(bench, "WAIT", 0.01)
    ok, never = bench.run(_short_of_memory, [(tmp_path / "a", 2), (tmp_path / "b", 99)], 1, None, lambda job: {"tries": 0})
    assert ok == {"tries": 3}
    assert never["tries"] == 0 and "MemoryError" in never["crashed"]
    monkeypatch.setattr(bench, "hear", lambda *a: np.zeros(1 << 45))
    with pytest.raises(MemoryError):
        bench.listened(bench.quick(4))


@pytest.mark.slow
def test_a_crash_in_the_benchmark_costs_one_row_and_counts_as_a_miss(tmp_path, monkeypatch):
    monkeypatch.setattr(bench, "BENCH", tmp_path / "bench")
    monkeypatch.setattr(bench, "heavy_job", nullcontext)
    rows = bench.run(_breaks_on_seven, [9, 6, 7, 8], 1, "x", bench.MISSED["whole"])
    assert ["crashed" in r for r in rows] == [True, False, True, False]
    assert [r["seed"] for r in rows] == [9, 6, 7, 8] and rows[2]["new"][0]["answer"] == "nothing"
    saved = [json.loads(line) for line in (tmp_path / "audio" / "x.jsonl").read_text().splitlines()]
    assert sorted(r["job"] for r in saved) == [6, 7, 8, 9]
    monkeypatch.setattr(bench, "hear", lambda *a: 1 / 0)
    s = bench.quick(4)
    assert {t["answer"] for t in bench.tones(s, bench.listened(s).evidence.spectra)} == {"nothing"}


def test_the_floor_holds_at_both_ends():
    """One quiet patch at the edge used to fill the filter there, and its neighbours looked 40 dB loud."""
    rng = np.random.default_rng(0)
    orders = np.arange(4000) / 16
    power = rng.exponential(1, len(orders))
    power[-20:] *= 1e-3
    assert floor(power, orders)[-1] > 0.1


@pytest.mark.parametrize("kind, word", [("clipped, 1% of samples", "clipped"), ("suppressed by up to 10 dB", "suppressed"), ("gain cut 12 dB by bangs", "its gain")])
def test_a_spoiled_recording_is_noticed(kind, word):
    s = bench.quick(4)
    said = lambda name: complaints(Sound(bench.through_aac(bench.SPOILERS[name](s.clip.tape.samples)), RATE, 0.0))
    assert not said("clean") and not said("clean with bangs")
    assert any(word in w for w in said(kind))


def test_a_clip_with_no_turning_says_so():
    s = bench.quick(4)
    still = tuple(replace(t, angle=t.angle * 0) for t in s.evidence.tracks)
    e = listen(s.clip, replace(s.evidence, tracks=still))
    assert not e.spectra and "turned twice" in e.warnings[-1]


@pytest.mark.parametrize("spoil", [lambda x: x * 0, lambda x: x[:2000], lambda x: x * 0 + 0.1])
def test_missing_sound_is_said_plainly(spoil):
    s = bench.quick(4)
    e = listen(replace(s.clip, tape=Sound(spoil(s.clip.tape.samples), RATE, 0.0)), s.evidence)
    assert not e.spectra and "silent" in e.warnings[-1]


def test_evidence_can_still_be_saved(train, tmp_path):
    _, h = train
    h.evidence.save(tmp_path / "e.json")
    assert Evidence.load(tmp_path / "e.json").audio_delay == h.evidence.audio_delay
