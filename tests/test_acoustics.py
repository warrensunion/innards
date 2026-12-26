"""The synthetic sound against theory. Everything here is synthetic and says nothing about a real machine."""

import time
from dataclasses import replace

import acoustics as bench
import numpy as np
import pytest
from acoustics import BELT, DRY, cranked, wheels
from scipy.special import j0

from replicore.acoustics import RATE, Voice, synthesize, through_aac
from replicore.acoustics import phone
from replicore.acoustics.contacts import Contacts
from replicore.acoustics.synth import alone
from replicore.mechanism import Clutch, Dynamics, Linkage, Mechanism, Mesh, Planetary, Shaft
from replicore.shot import Recording

SEED = 2100
BARE = replace(Voice.plain(SEED), spacing=0.0, every_hit=0.0, hum_db=-200.0)  # nothing but knocks
CRANK, OUTPUT = Shaft("crank", True), Shaft("output", True)


def contacts(m, t, angles, voice=BARE, rec=DRY, seed=SEED, machine=SEED):
    return Contacts(m, t, angles, rec, voice, seed, machine)


def hits(m, t, x, voice=BARE, **more):
    """When and how hard, of the first coupling, in order of time."""
    all_ = contacts(m, t, m.motion(x), voice, **more).sources()[0].hits
    when, size = (np.concatenate([getattr(h, k) for h in all_]) for k in ("t", "size"))
    return when[np.argsort(when)], size[np.argsort(when)]


def machine_alone(m, t, x, voice, rec=DRY, seed=SEED):
    """Before the room and the phone, whose limiter would bend sharp knocks and add lines of its own."""
    return alone(m, t, m.motion(x), rec, voice, seed, seed, int((t[-1] - t[0]) * RATE + 1e-6))[0]


def listen_at(m, voice, rec=DRY, seconds=20):
    """A function that gives the level of the machine's sound in dB at an order."""
    t, x = cranked(seconds, 1.5)
    orders, itself, _ = bench.spectra(machine_alone(m, t, x, voice, rec), t, x / (2 * np.pi))
    return lambda order: itself[np.abs(orders - order) < 0.02].max()


# Contacts


def test_teeth_meet_at_evenly_spaced_moments_when_the_speed_is_steady():
    t, x = cranked(4, 1.0)
    when, _ = hits(wheels(45, 15), t, x)
    assert len(when) in (180, 181)
    assert np.allclose(np.diff(when), 1 / 45, atol=1e-9)  # not rounded to a sample or a time step


def test_teeth_follow_the_angle_and_not_the_clock():
    t, x = cranked(4, 1.0, wobble=0.2)
    when, size = hits(wheels(45, 15), t, x)
    assert np.allclose(np.diff(np.interp(when, t, x)) / (2 * np.pi), 1 / 45, atol=1e-5)
    speed = np.interp(when, t, np.gradient(x, t)) * 45 / (2 * np.pi)
    assert np.allclose(size, speed / 100, rtol=0.01)  # and hit harder when faster


def test_a_still_machine_is_silent_and_a_reversed_one_keeps_its_teeth():
    m = wheels(45, 15)
    t, x = cranked(4, 1.0)
    assert not len(hits(m, t, 0 * x)[0])
    forth, back = (hits(m, t, way * x, rec=replace(DRY, unevenness=0.4)) for way in (1, -1))
    assert len(forth[0]) == pytest.approx(len(back[0]), abs=1)
    assert np.isclose(forth[1][:45, None], back[1][None, :45], rtol=1e-6).any(axis=1).mean() > 0.9  # the same teeth, the other way


def test_an_idler_shows_both_its_meshes_the_same_teeth_in_the_same_order():
    m = Mechanism((CRANK, Shaft("s1", False), OUTPUT), (Mesh("crank", "s1", 19, 30), Mesh("s1", "output", 30, 23)))
    t, x = cranked(40, 1.0)
    sources = contacts(m, t, m.motion(x), rec=replace(DRY, unevenness=0.4)).sources()
    # Averaged over every tooth of the wheel it meets, what is left is the idler's own pattern.
    first, second = (s.hits[0].size[: 30 * 19].reshape(19, 30).mean(axis=0) for s in sources)
    second = sources[1].hits[0].size[: 30 * 23].reshape(23, 30).mean(axis=0)
    best = lambda a: max(np.corrcoef(np.roll(a, s), second)[0, 1] for s in range(30))
    assert best(first) > 0.99 and best(first[::-1]) < 0.9


@pytest.mark.parametrize("kind", ["belt", "friction"])
def test_belts_and_friction_wheels_are_silent(kind):
    t, x = cranked(1, 1.0)
    m = wheels(30, 10, kind)
    assert not contacts(m, t, m.motion(x), Voice.ordinary(SEED)).sources()[0].hits


def test_a_linkage_is_silent():
    t, x = cranked(1, 1.0)
    m = Mechanism((CRANK, OUTPUT), (Linkage("crank", "output", (0.02, 0.08, 0.0)),))
    (source,) = contacts(m, t, m.motion(x), Voice.ordinary(SEED)).sources()
    assert not source.hits and not source.hums


@pytest.mark.parametrize("direction", [1, -1])
def test_a_clutch_clicks_only_while_the_output_runs_ahead(direction):
    m = Mechanism((CRANK, OUTPUT), (Clutch("crank", "output", direction),))
    t = np.arange(0, 4.0005, 0.0005)
    crank = direction * 2 * np.pi * np.minimum(t, 2)  # stops after 2 seconds
    output = direction * 2 * np.pi * t  # and the wheel runs on, one turn a second faster
    clicks = contacts(m, t, {"crank": crank, "output": output}, replace(BARE, ratchet=30)).sources()[0].hits[0]
    assert len(clicks.t) in (59, 60, 61) and clicks.t.min() >= 2 - 0.001
    none = contacts(m, t, {"crank": output, "output": crank}, replace(BARE, ratchet=30)).sources()[0].hits[0]
    assert len(none.t) == 0
    assert not contacts(m, t, {"crank": crank, "output": output}, replace(BARE, ratchet=0)).sources()[0].hits


def test_a_pawl_knocks_when_the_crank_catches_up():
    m = Mechanism((CRANK, OUTPUT), (Clutch("crank", "output"),))
    t = np.arange(0, 3.0005, 0.0005)
    crank = 2 * np.pi * np.maximum(t - 1, 0) ** 2 / 2
    output = np.maximum(crank, np.where(t < 1.7, 2 * np.pi * 0.5 * t, 0))
    output = np.maximum.accumulate(output)
    knock = contacts(m, t, {"crank": crank, "output": output}, replace(BARE, ratchet=30)).sources()[0].hits[1]
    assert len(knock.t) == 1 and knock.size[0] > 0


def test_a_chain_lands_on_both_sprockets_and_its_links_come_round():
    m = wheels(30, 10, "chain")
    t, x = cranked(20, 1.0)
    voice = replace(BARE, links=70, link_spread=0.2)
    source = contacts(m, t, m.motion(x), voice).sources()[0]
    on_a, on_b = (h for h in source.hits if len(h.t) > 100)
    assert len(on_a.t) == pytest.approx(600, abs=1) and len(on_b.t) == pytest.approx(600, abs=1)
    assert np.allclose(on_a.size[:70], on_a.size[70:140]) and not np.allclose(on_a.size[:69], on_a.size[1:70])


def test_a_planetary_set_has_no_line_at_its_ring_when_the_planets_dont_divide_it():
    """46 teeth and 3 planets: lines at 45 and 48 per turn of the carrier, and none at 46 or 47."""
    m = Mechanism((CRANK, OUTPUT), (Planetary("output", "ground", "crank", 14, 46, 3),))
    heard = listen_at(m, replace(BARE, hum_db=-10))
    at = {k: heard(k) for k in (44, 45, 46, 47, 48)}
    assert min(at[45], at[48]) > max(at[44], at[46], at[47]) + 30


# Where lines land, and what the traps do to them


@pytest.mark.parametrize("seed", [2100, 2101, 2103, *(pytest.param(s, marks=pytest.mark.slow) for s in range(2104, 2112))])
def test_lines_land_where_tooth_counts_put_them(seed):
    found = bench.lines(seed)
    assert found and max(line.off for line in found if line.above_db > 10) < 0.01
    assert np.mean([line.above_db > 10 for line in found]) > 0.9


def steady(other=20, **changes):
    return listen_at(wheels(40, other), replace(BARE, **changes))


def test_two_contacts_a_tooth_cancel_every_other_line():
    """Contacts of strength 1 and q, half a tooth apart, leave 1 - q of the odd lines and 1 + q of the even ones."""
    one, both = steady(), steady(second=0.5, second_at=0.5)
    assert both(40) - one(40) == pytest.approx(20 * np.log10(0.5), abs=0.1)
    assert both(80) - one(80) == pytest.approx(20 * np.log10(1.5), abs=0.1)
    full = steady(second=1.0, second_at=0.5)
    assert full(40) < full(80) - 40


def test_strong_and_weak_teeth_put_lines_at_half_the_count():
    """Strengths 1 + A and 1 - A by turns: lines at half the count, A times as strong as the whole ones near them."""
    heard, finer = steady(alternation=0.7), listen_at(wheels(20, 10), BARE)  # 20 teeth have an ordinary line at 60
    assert heard(40) == pytest.approx(steady()(40), abs=0.1)
    shorter = 20 * np.log10(2 * 2)  # half as many knocks a second, each half as hard
    assert heard(60) - (finer(60) + shorter) == pytest.approx(20 * np.log10(0.7), abs=0.3)
    assert steady()(60) < heard(60) - 40


@pytest.mark.parametrize("off", [0.1, 0.2])
def test_off_centre_gears_weaken_their_own_line(off):
    """Teeth that come early and late by E move the line's strength into sidebands and leave J0(2 pi h E), for each gear."""
    before, after = steady(23), steady(23, eccentric=off)  # at 2 to 1, sidebands of one gear would land on the other's line
    for h in (1, 2):
        expected = 40 * np.log10(abs(j0(2 * np.pi * h * off)))
        assert expected < -30 or after(40 * h) - before(40 * h) == pytest.approx(expected, abs=0.7)


def test_an_off_centre_gear_can_lose_its_line():
    heard = steady(23, eccentric=0.3827)  # where J0 is zero
    assert heard(40) < steady(23)(40) - 40


def test_the_case_can_ring_at_twice_the_tone():
    before, after = steady(), steady(twice_db=20.0)
    assert after(80) - before(80) == pytest.approx(20, abs=0.5)
    assert abs(after(400) - before(400)) < 0.5  # and only there


def test_machining_marks_are_a_tone_of_their_own():
    heard = steady(machining=57)
    assert heard(57) > steady()(57) + 40 and heard(57) > heard(40) - 10


def test_the_hum_is_as_loud_as_it_says():
    m = wheels(40, 20)
    t, x = cranked(1, 2.5)
    ratio = []
    for s in range(2100, 2116):
        voice = replace(Voice.plain(s), hum_db=0.0, spacing=0.0)
        both, none = (machine_alone(m, t, x, v, seed=s) for v in (voice, replace(voice, hum_db=-200)))
        ratio.append(np.mean((both - none) ** 2) / np.mean(none**2))
    assert abs(10 * np.log10(np.mean(ratio))) < 3  # over many cases; one case can favour or drown a mesh by a lot more


# Rattle and play


def loose(backlash):
    return replace(wheels(40, 20, backlash=backlash), dynamics=Dynamics(0.3, 2.4, 1e-3))


def test_teeth_rattle_while_coasting_and_only_with_play():
    t = np.arange(0, 3.0005, 0.0005)
    x = 2 * np.pi * (3 * t - 0.4 * t**2)
    steady_ = 2 * np.pi * 2 * t
    count = lambda m, x: len(hits(m, t, x)[0])
    assert count(loose(0.02), x) > 1.3 * count(loose(0.0), x)
    assert count(loose(0.02), steady_) == count(loose(0.0), steady_)


def test_taking_up_the_play_knocks_once():
    m = loose(0.03)
    t = np.arange(0, 2.0005, 0.0005)
    x = 0.5 * np.abs(t - 1)  # turns round after 1 second
    output = np.where(t < 1, -2 * x, -2 * np.maximum(x - 0.03, 0))
    source = contacts(m, t, {"crank": x, "output": output}).sources()[0]
    knock = source.hits[-1]
    assert len(knock.t) == 1 and knock.t[0] == pytest.approx(1.06, abs=0.002)
    assert knock.size[0] == pytest.approx(BARE.clunk * 0.5 * 40 / (2 * np.pi) / 100, rel=0.01)


# The recording


@pytest.mark.parametrize("noise_db", [-25, 0])
def test_noise_is_as_loud_as_asked(noise_db):
    assert np.mean([bench.measured_noise(noise_db, s) for s in range(2100, 2104)]) == pytest.approx(noise_db, abs=0.5)


@pytest.mark.parametrize("echo_s", [0.15, 0.5])
def test_echo_dies_away_as_fast_as_asked(echo_s):
    assert np.mean([bench.measured_echo(echo_s, s) for s in range(2100, 2108)]) == pytest.approx(echo_s, rel=0.1)


@pytest.mark.parametrize("most_db", [6, 14])
def test_the_suppressor_cuts_a_steady_room_by_what_it_may(most_db):
    assert bench.measured_suppression(most_db, SEED) == pytest.approx(most_db, abs=1)


def test_the_suppressor_eats_into_a_machine_that_keeps_turning():
    m = wheels(45, 15)
    t, x = cranked(6, 1.5)
    loud = lambda db: np.std(synthesize(m, t, m.motion(x), Recording(noise_db=-40, knocks_per_s=0, suppression_db=db), SEED)[3 * RATE :])
    assert loud(14) < 0.8 * loud(0)


def test_automatic_gain_moves_the_level_by_what_it_may():
    assert bench.measured_gain(8, SEED) == pytest.approx(8, abs=0.3)


def test_knocks_differ_by_the_unevenness_asked():
    assert np.mean([bench.measured_unevenness(0.3, s) for s in range(2100, 2103)]) == pytest.approx(0.3, rel=0.15)


def test_bumps_come_as_often_as_asked():
    assert sum(bench.counted_knocks(0.8, s) for s in range(2100, 2105)) == pytest.approx(80, abs=18)


def test_the_file_writer_makes_the_delay_and_not_the_sound():
    m = wheels(45, 15)
    t, x = cranked(1, 1.5)
    sound = lambda d: synthesize(m, t, m.motion(x), Recording(delay_s=d), SEED)
    assert np.array_equal(sound(0.0), sound(0.05))


def test_a_loud_clip_bends_and_never_wraps():
    x = np.linspace(-3, 3, 1001)
    y = phone.limit(x)
    assert np.abs(y).max() <= 1 and (np.diff(y) >= 0).all() and np.allclose(y[np.abs(x) < 0.79], x[np.abs(x) < 0.79])


@pytest.mark.parametrize("bitrate", [64_000, 128_000])
def test_encoding_keeps_the_time_and_the_sound(bitrate):
    m = wheels(45, 15)
    t, x = cranked(2, 1.5)
    sound = synthesize(m, t, m.motion(x), Recording(), SEED)
    back = through_aac(sound, bitrate)
    assert len(back) == len(sound) and np.corrcoef(sound, back)[0, 1] > 0.97
    assert bench.measured_bitrate(bitrate, SEED) == pytest.approx(bitrate, rel=0.03)


# One machine, many clips


def take(seed, machine, m=wheels(20, 20), rec=replace(DRY, unevenness=0.3), seconds=2.0):
    """One clip of a machine, all the way through `synthesize`."""
    t, x = cranked(seconds, 1.0)
    return synthesize(m, t, m.motion(x), rec, seed, machine).astype(float)


def tooth_loudness(sound):
    """Of 20 teeth, over five turns, in the order they come by."""
    size = np.abs(sound[: 5 * RATE]).reshape(5, 20, -1)
    knock = int(size.mean(axis=(0, 1)).argmax())
    cut = np.roll(np.abs(sound[: 5 * RATE]), RATE // 200 - knock)  # 5 ms before each knock, or one tooth counts for the next
    return cut.reshape(5, 20, -1).mean(axis=(0, 2))


def same_teeth(a, b):
    """How alike two takes' teeth are at the best match, and how many teeth later the second take starts."""
    match = [np.corrcoef(a, np.roll(b, s))[0, 1] for s in range(20)]
    return max(match), int(np.argmax(match))


def test_every_clip_of_a_machine_has_its_teeth_and_starts_on_another_one():
    """Without `machine_seed`, or with a fixed start, several clips would look like several machines, or like one clip."""
    teeth = lambda seed, machine: tooth_loudness(take(seed, machine, seconds=5.0))
    first, *others = (teeth(seed, 7) for seed in range(2100, 2106))
    alike, later = zip(*(same_teeth(first, other) for other in others))
    assert min(alike) > 0.85
    assert len(set(later)) >= 3
    assert max(same_teeth(first, teeth(2100, machine))[0] for machine in (8, 9, 10)) < 0.8


def test_every_clip_of_a_machine_has_its_case():
    even = replace(DRY, unevenness=0)
    tone = lambda seed, machine: np.log(np.abs(np.fft.rfft(take(seed, machine, rec=even))[600:14_000]).reshape(-1, 200).mean(1))
    first = tone(2100, 7)
    assert np.corrcoef(first, tone(2101, 7))[0, 1] > 0.98
    assert np.corrcoef(first, tone(2100, 8))[0, 1] < 0.95


@pytest.mark.parametrize("rec", [Recording(knocks_per_s=0), Recording(noise_db=-90, knocks_per_s=5)], ids=["background", "bumps"])
def test_no_two_clips_share_their_noise(rec):
    """A silent machine leaves only the room. A listener that knew the noise could take it away."""
    first, again, other, stranger = (take(s, k, BELT, rec) for s, k in ((2100, 7), (2100, 7), (2101, 7), (2101, 8)))
    assert np.array_equal(first, again)
    assert abs(np.corrcoef(first, other)[0, 1]) < 0.1 and abs(np.corrcoef(first, stranger)[0, 1]) < 0.1


ALL_KINDS = Mechanism(
    (CRANK, Shaft("s1", False), Shaft("s2", False), Shaft("s3", False), OUTPUT),
    (Mesh("crank", "s1", 40, 16, "chain", 0.02), Mesh("s1", "s2", 20, 30, backlash=0.02), Planetary("s3", "ground", "s2", 14, 46, 3, 0.02), Clutch("s3", "output")),
)


@pytest.mark.parametrize("machine", [None, 7, 2100])
def test_nothing_is_drawn_twice(monkeypatch, machine):
    """Two layers made of the same draws would give each other away."""
    seeds, real = [], np.random.default_rng

    def noted(seed=None):
        seeds.append((seed.entropy, seed.spawn_key) if isinstance(seed, np.random.SeedSequence) else str(seed))
        return real(seed)

    monkeypatch.setattr(np.random, "default_rng", noted)
    take(2100, machine, ALL_KINDS, Recording(suppression_db=6, gain_db=6), seconds=0.5)
    assert len(seeds) > 40 and len(set(seeds)) == len(seeds)


@pytest.mark.parametrize("kind", ["external", "chain"])
def test_a_tooth_count_may_come_as_a_decimal(kind):
    whole, decimal = (take(2100, 7, wheels(a, b, kind), seconds=0.5) for a, b in ((30, 10), (30.0, 10.0)))
    assert np.array_equal(whole, decimal)


def test_one_layer_can_change_without_the_others():
    """Noise, echo and bumps are drawn separately, so taking one away leaves the machine as it was."""
    m = wheels(45, 15)
    t, x = cranked(1, 1.5)
    sizes = [hits(m, t, x, voice)[1] for voice in (replace(BARE, every_hit=0.1), replace(BARE, every_hit=0.1, second=0.3))]
    assert np.isclose(sizes[0][:, None], sizes[1][None], rtol=1e-9).any(axis=1).all()


def test_the_teeth_arent_made_of_the_generators_random_numbers():
    """The generator draws a machine's friction and a hand's motion from the bare seed and from [seed, 1] to [seed, 3]."""
    t, x = cranked(0.1, 1.0)
    c = contacts(wheels(20, 20), t, {"crank": x, "output": -x}, rec=replace(DRY, unevenness=0.3), machine=7)
    c.sources()
    mine = (c.wheels["crank", 20].strength - 1) / 0.3
    theirs = [np.random.default_rng(s).standard_normal(20) for s in (7, [7, 1], [7, 2], [7, 3])]
    assert not any(np.isclose(mine[:, None], other[None], atol=1e-9).any() for other in theirs)


# As a stage


def test_it_makes_a_sound_for_everything_the_generator_draws():
    from replicore.generator.cases import random_case
    from replicore.generator.simulate import simulate

    for seed in range(2100, 2110):
        m, shot, _, rec = random_case(seed, seed % 5 + 1)
        run = simulate(m, replace(shot, seconds=1.5), seed)
        sound = synthesize(run.mechanism, run.t, run.angles, rec, seed)
        assert sound.dtype == np.float32 and len(sound) == pytest.approx(run.t[-1] * RATE, abs=1)
        assert np.isfinite(sound).all() and 0.005 < sound.std() < 0.2


def test_ten_seconds_take_less_than_three():
    m = Mechanism((CRANK, Shaft("s1", False), OUTPUT), (Mesh("crank", "s1", 48, 16, "chain", 0.01), Planetary("output", "s1", "ground", 12, 48, 5, 0.01)))
    t, x = cranked(10, 1.0, 0.08)
    started = time.perf_counter()
    synthesize(m, t, m.motion(x), Recording(suppression_db=10, gain_db=10), SEED)
    assert time.perf_counter() - started < 3
