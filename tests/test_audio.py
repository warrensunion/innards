"""The audio stage on simulated machines whose answer is known. All synthetic."""

from dataclasses import replace

import audio as bench
import numpy as np
import pytest

from innards.audio import hear, listen
from innards.audio.align import align
from innards.audio.bands import split
from innards.audio.hidden import rhythm
from innards.audio.orders import floor
from innards.audio.recording import complaints
from innards.clip import ClipInfo, Sound
from innards.evidence import AngleTrack, Evidence
from innards.shot import Shot
from innards.simple.generate import one_mesh, two_mesh
from innards.simple.mjcf import place
from innards.simple.sound import RATE, synthesize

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
    from innards.simple.listen import listen as simple

    late, fixed = (next(p for p in f(s.clip, s.evidence).spectra if p.reference == "crank") for f in (simple, listen))
    assert fixed.level_at(45) > late.level_at(45) + 6


def _steady_hand(constant: bool, silent: bool = False):
    """A machine turned at exactly one speed, or with the drift and rhythm of a hand."""
    m, seconds = place(one_mesh(45, 15)), 8.0
    t = np.arange(int(seconds * 500)) / 500
    crank = 2 * np.pi * (1.5 * t + (0 if constant else 0.02 * np.sin(2 * np.pi * 1.5 * t) + 0.05 * np.sin(2 * np.pi * 0.3 * t)))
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


def test_noise_alone_gives_no_delay_and_no_wheels():
    h = hear(*_steady_hand(constant=False, silent=True))
    assert h.evidence.audio_delay is None
    assert all(r.log_odds.max() < bench.SURE for r in h.rhythms)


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
    odds = rhythm(knock, [(crank, 40), (output, None)], [rate])[0]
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
