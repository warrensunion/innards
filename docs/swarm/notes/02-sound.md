# Job 02, sound: design

Written before the job by a helper that only read. Treat it as a starting point: change what turns out wrong, and say so in your results.

**Decisions from the lead**
- **Scores.** `benchmarks/score.py` keeps the simple sound until job 03 lands and the pipeline moves to job 01's generator. So `simple/generate.py` stays as it is. For your table, film 20 machines once and swap only the sound, as section 3 says.
- **AAC** stays in the file writer. Export `through_aac` for your tests and WAV files, and don't encode inside `synthesize`.
- **Done on `main`:** `synthesize` takes `machine_seed`, the generator passes it, and `Recording` has `gain_db`. The machine's friction and weight are drawn from the same `machine_seed`, and its handling from the same `seed`, so start your streams with `SeedSequence([machine_seed, <a number of your own>])` or the teeth will follow the friction.
- **Traps in ordinary clips:** use section 2's ordinary ranges. They're mostly guesses, so give scores for `Voice.plain()` beside them. Never move a range to raise a score.
- **`truth.json`** gets the voice when you land. Give the lead the line.

Nothing was run. Costs and predictions are hand calculations, not synthetic results.

**Interface:** `synthesize(m, t, angles, recording, seed, machine_seed=None, voice=None)`. `Voice` holds what `Mechanism` and `Recording` lack: traps, case, clutch clicks, automatic gain. `Voice.plain()` turns the traps off. `None` draws an ordinary voice from `machine_seed`, or `seed` without one. One random stream per layer, so changing one leaves the rest alone.

## 1. Signal path

48 kHz, 10 s, about 1.2 s in total. θ is a shaft angle, Z a tooth count, n teeth passed, n′ its rate.

| Layer | Formula | Needs | Cost |
|---|---|---|---|
| Teeth passed | n(t) below + random start + E·sin(θ−φ) per gear | every θ | 0.01 s |
| Contacts | when n crosses whole k, interpolated between steps, moved by −spacing error[k mod Z]/n′. Drop if \|n′\|<1 | n, n′ | 0.05 s |
| Pulses | half-sine at its exact time, width τ₀(\|n′\|/100)^−0.2, area Sₐ[k mod Zₐ]·S_b[k mod Z_b]·\|n′\|/100, S = 1+`unevenness`·normal | n′ | 0.1 s |
| Rattle | load = 1+α/(c+bω) at the input, from `Dynamics`; ρ = clip(1−load/0.5, 0, 1). With chance ρ, a weaker hit within one backlash. Also a hit when a gap's closing speed drops to 0, sized by that speed | ω, α | 0.02 s |
| Case | convolve with Σ g·e^(−πηft)·sin(2πft), plate modes to 10 kHz, g from the mode shape at each coupling | nothing | 0.3 s |
| Hum | Σ cos(2πhn+φₕ)/h·\|n′\|/100, h = 1 to 3 | n, n′ | 0.1 s |
| Recording | section 4 | nothing | 0.6 s |

| Coupling | n |
|---|---|
| external, internal, both crowns | Zₐθₐ/2π |
| worm | starts·θₐ/2π |
| planetary | for planet p of P: Z_s(θ_c−θ_s)/2π + pZ_s/P and Z_r(θ_c−θ_r)/2π + pZ_r/P, each times exp(κ(cos(θ_c+2πp/P)−1)), because planets pass a still phone. Ground is 0 |
| chain | both sprockets, Zₐθₐ/2π and Z_bθ_b/2π + offset; strength also varies by link, k mod L |
| clutch | R·direction·(θ_b−θₐ)/2π, only while it grows, plus a knock on re-engaging |
| belt, friction | silent |
| linkage | silent, left out. Skip explicitly: `b` can be metres |

Key tooth errors by (shaft, Z), so an idler keeps its teeth in both meshes.

## 2. Parameters

Nothing is measured on a hand-cranked machine.

| Parameter | Ordinary value | Basis |
|---|---|---|
| Spacing error | 0.1–1.2% of a tooth | Measured, [29 moulded gears](https://www.mdpi.com/2073-4360/14/4/705/html) |
| Eccentricity E | 0.002–0.014 teeth | Same gears. Up to 0.05 for loose bores: guess |
| Second contact | 0.33–0.66 tooth later | Contact ratios in a [patent](https://patents.google.com/patent/US6282502B1/en) |
| Its strength q | 0–0.5 | Guess |
| Alternation A | 0–0.1 | Guess |
| Machining tone | off | [Exists](https://static-01.extrica.com/books/9786099603629/chapters/9786099603629_14.pdf); size guessed |
| Pulse width τ₀ | 0.3 ms | Guess; [−1/5 power](https://arxiv.org/pdf/cond-mat/0209490) measured |
| Rattle threshold, hit | 0.5, 0.5 | Guess; [mechanism](https://arxiv.org/pdf/1204.2636) from a paper |
| c, b if None | 2.4 rad/s², 0.32/s | Guess, middle of `simulate.py`'s ranges |
| Hum; worm strength | −10±6 dB; 0.3 | Guess |
| Case | 0.1–0.25 m sides, 2–3 mm ABS | Guess; [mode formula](https://arxiv.org/html/2409.09929v1) |
| Loss factor η | 0.02–0.06 | Guess; [printed ABS](https://www.mdpi.com/2073-4360/17/12/1615) measured 0.011–0.031 |
| Planet window κ | 2 | Guess; [paper](https://comptes-rendus.academie-sciences.fr/mecanique/item/10.1016/j.crme.2017.10.001.pdf) uses a Hann window |
| Clutch clicks R | 18–54 a turn | [Bike hubs](https://road.cc/content/feature/more-hub-engagement-always-better-road-bike-wheels-311069); others, and half silent: guess |
| Chain links L, spread | 40–120, 10% | Guess; [impact per tooth](https://patents.google.com/patent/WO1998000656A1/en) |
| Room volume | 30–80 m³ | Guess; [critical distance](https://en.wikipedia.org/wiki/Critical_distance) |
| Background slope | −3 to −6 dB/octave | Guess |
| Bumps | 5–40 ms, 3–10× machine rms | Guess |
| Microphone | ±5 dB ripple, cuts at 60–200 Hz and 14–20 kHz | Guess, inside [Android's ±10 dB rule](https://source.android.com/docs/compatibility/14/android-14-cdd) |
| Suppressor over-subtraction | 1–1.25 | [WebRTC](https://webrtc.googlesource.com/src/+/refs/heads/main/modules/audio_processing/ns/suppression_params.cc), for calls, not camera apps |
| Gain speed | 6 dB/s | [WebRTC](https://raw.githubusercontent.com/webrtc-mirror/webrtc/main/api/audio/audio_processing.h) |

## 3. Traps

Start from `Voice.plain()` and set one.

| Trap | Setting | Expected from the simple listener |
|---|---|---|
| Two contacts | q=1, half a tooth apart | Odd lines vanish, count doubles. Starts near q=0.45, where they fall 14 dB (`weigh.py:99`) |
| Strong and weak | A=0.7, even gear | Lines at Z/2, count halves. Starts near A=0.4 |
| Eccentric | E=0.1–0.38 | Line h scales by J₀(2πhE); [the first vanishes](https://ik.imagekit.io/agmamedia/gt/issues/0187x/dale.pdf) at 0.38. Lower confidence, some neighbouring counts |
| Case at twice the tone | resonance at 2·median n′, +20 dB, η=0.05 | Little: below 400 Hz it reaches one of four signals (`listen.py:21`) |
| Machining | G cycles per turn, hum at 0 dB, pulses ±30% | Picks G teeth if such a pair fits the ratio |

- Doubling needs 2Z ≤ 80 and halving Z/2 ≥ 8 (`search.py:19`). Report how many machines qualify.
- **The first two are the same sound.** 40 alternating teeth match 20 teeth with two contacts, so lines alone can't split them.
- For the results table, film and track 20 machines once, swap only the sound, and label every number synthetic.

## 4. Recording chain

1. Room, machine only: direct sound + noise·e^(−6.9t/`echo_s`), with energy (0.3 m/critical distance)².
2. Background, then bumps, both without room.
3. Microphone curve on all. Then set the background to `noise_db` against the machine's rms over t ≥ 0, or a fixed level if it's silent.
4. Scale to −26 dBFS **here**. Later undoes the suppressor.
5. Suppressor: 20 ms frames, noise floor from the quietest of the last 1.5 s, Wiener gain never below −`suppression_db`. Don't reuse job 04's `suppressed`, or the two share a flaw again.
6. Automatic gain, off by default.
7. Limiter, linear up to 0.8.
8. AAC, in the file writer only.

| Field | Measured back, later stages off |
|---|---|
| `noise_db` | 3 s still, then 7 s turning: the still part gives the background, the rest the machine. Mean of 8 seeds, 0.5 dB |
| `echo_s` | Stop the crank dead, no noise, η=0.1. Schroeder fit, −5 to −25 dB, 1.5–7 kHz, from 30 ms later. Mean of 8 seeds, 10% |
| `suppression_db` | Belt machine, same seed with and without: rms ratio after 2 s, 1 dB |
| `unevenness` | Slow, dry: spread of mean peak per tooth, about 15% |
| `knocks_per_s` | Belt machine, −60 dB noise: count onsets, 20 seeds, within 2√count |
| `delay_s` | Ignored: output must not change |
| `bitrate` | Packet bits / duration; tolerance unknown |

**Encoder:** PyAV 19.1.0 bundles FFmpeg 9.1. Its DLL contains FFmpeg's own `aac` and Windows' `aac_mf`, not libfdk. `"aac"` should pick the first; confirm with `av.codec.Codec("aac", "w").long_name`.

## 5. First tests

1. A 45-tooth gear at steady speed makes contacts at exact times.
2. A still shaft is silent; reversing keeps the orders.
3. Belts, friction and linkages are silent; a clutch clicks only while overrunning.
4. Sun 14, fixed ring 46, 3 planets: a line at 45 per carrier turn, none at 46 or 47.
5. Lines, and sidebands with E>0, within 0.01 orders on 100 dry machines.
6. Each trap matches section 3's formula.
7. Rattle appears when coasting with backlash, never without backlash.
8. Each field in section 4 is recovered.
9. One `machine_seed` gives the same teeth and case in two clips.
10. Ten seconds with five planets, a chain and a clutch takes under 3 s.
11. `tests/test_generator.py` passes with this `synthesize`.

## 6. Gaps and shared changes

- **Current scores won't use this job.** `simple/generate.py:21` imports the simple sound directly, despite `SPEC.md:31`. Call `stages.synthesize` at line 72 and use `recording.bitrate` at line 111.
- **AAC would run twice.** `02-sound.md:16` asks for it, but `clips.py:353` already encodes. Export `through_aac` for tests and WAVs.
- **One machine changes its teeth between clips.** `clips.py:327` passes only `seed + 1`. Pass `machine_seed` too, and accept it in `simple/sound.py`.
- **`truth.json` lacks the voice** (`clips.py:78`). Add it.
- **No automatic gain field** (`shot.py:42`). Add `gain_db: float = 0.0`.
- **`mesh_orders()` is wrong for planetary lines** (`mechanism.py:171`, against `RESEARCH.md:45`). With a fixed ring, test 5 expects hZ_r + j divisible by P.
- `Clutch` has no click count (`mechanism.py:89`); `Voice` draws one.
- `cases.py:215` draws echoes up to 0.7 s. [One real living room](https://arxiv.org/pdf/2311.03517) measured 1.1 s.
- On landing: `from .acoustics import synthesize` in `stages.py`; delete `_as_gears`, its branch and its test.

**Left out:** table reflections, speech, linkage knocks, toothed belts, stereo.
