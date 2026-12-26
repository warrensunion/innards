# 04 Audio

**Frozen at `fc71c3d`.** Every number is synthetic. The final test read each held-out seed once, from a copy of that commit. An earlier freeze, `74d36c6`, was withdrawn before it had read any seed: a review found that the hidden wheel's background left out half of some harmonics, which made false wheels.

**In service** since December 26, 2026, without the hidden shaft's rhythm. On 100 whole tuning clips, from video to answer, it got 86 right where the simple stage got 82: four fixed, none broken (seeds 200 to 299). Of the answers given 95% or more, 70 of 72 were right, against 65 of 67.

## The final test

`PYTHONPATH=src python benchmarks/audio.py whole --seed 4100 --clips 60`, filmed clips with the sound shifted by up to 60 ms. `fast` is the same at 5 crank turns a second, from seed 4160.

A mesh is **right** when its true tone explains the sound better than any other tooth count would. The judge is told the true gear ratio, and the other mesh's true tone. So this measures the listening alone, not the program's answer, and says nothing about which hidden wheels make a tone.

| | new | simple | simple, told the delay |
|---|---|---|---|
| **Normal speed:** every mesh right, of 60 clips | **54** | 29 | 56 |
| Meshes right, of 87 | 81 | 49 | 83 |
| Half / double / off by one / another number | 2 / 0 / 0 / 4 | 5 / 0 / 14 / 19 | 2 / 0 / 1 / 1 |
| **Fast:** every mesh right, of 60 clips | **48** | 15 | 47 |
| Meshes right, of 91 | 78 | 28 | 77 |
| Half / double / off by one / another number | 5 / 0 / 0 / 8 | 6 / 0 / 8 / 49 | 3 / 0 / 0 / 11 |

- **54 of 60 is 90%, and 48 of 60 is 80%. Both miss the target of 95%.**
- The gain is from finding the delay. Told the delay, the simple stage does as well: 56 and 47.
- **It made 2 clips worse.** At normal speed it fixed 27 and broke 2 that the simple stage had right (4131 and 4148), though it found the delay to within 0.2 ms in both. Nobody has looked into why. At fast speed it fixed 33 and broke none.
- The delay was reported in 58 and 56 of 60 clips: median error 0.3 and 0.4 ms, worst 4.0 and 2.0. One of the 114 was over twice its stated error. The same with no shift.
- **Slow cranking** (`slow`, 40 clips): the order spectra got 55 of 60 meshes right. Counting separate clicks, the job's second method, got only 58 of 80 visible wheels, with 1 wrong count and no answer for the rest. It does best below 15 clicks a second: 28 of 30, none wrong. The spectra got 18 of 19 there, so the clicks stay out of use.
- **Warnings about the phone** (`spoiled`, 30 machines, each cranked steadily and slowly, so 60 clips a row):

| What was done to the sound | Warned about it |
|---|---|
| 1% of samples clipped; 0.1% | 60; 33 |
| Noise suppressed by up to 10 dB; 20 dB | 60; 60 |
| Loudness cut by 3 dB at every bang; 6 dB; 12 dB | 34; 60; 59 |
| Nothing; only bangs | 1 false warning; 2 false warnings |

- **A level means the same in quiet and noisy clips** (`levels`, 20 machines at three noise levels). Where no gear makes a tone, it sits at 1.8, 1.9 and 2.0 dB with noise at -25, -10 and 0 dB. It passes 12 dB, where a line starts to count, at 0.09%, 0.04% and 0.00% of those places. The simple stage: 1.3 to 1.5 dB, and 0.18% at most.
- A change made because of these results gets tested on seeds from 4400 up, not on these.

## With job 02's sound

`PYTHONPATH=src python benchmarks/acoustics.py traps`: the same 20 machines as in [job 02's table](02-sound.md), one thing wrong at a time, and the program's own answer. Synthetic. Machines with the true train in the top group:

| | Simple stage | This stage |
|---|---|---|
| Nothing wrong | 16 | 18 |
| **Sound 40 ms late** | **5** | **18** |
| Off centre by 0.2 teeth; by 0.38 | 2; 2 | 4; 2 |
| Every other tooth strong | 6 | 6 |
| Two equal contacts per tooth | 7 | 7 |
| Noise at 0 dB | 12 | 13 |
| Very uneven teeth | 15 | 14 |
| Poor recording, plain or ordinary machine | 12; 12 | 12; 12 |

- **Late sound is the only trap it solves.** In the 12 rows not shown it's within 2 machines of the simple stage, never lower.
- **With every other tooth strong it's wrong and at least 90% sure in 9 of 20,** up from 7. These readings halve the crank gear. That's for the odds to settle, in job 06.

## On tuning seeds

- **Time, as it is in service:** 1.1 s of processor time for a 10-second clip (median of 20, worst 1.7), and 1.9 s by the clock with other programs running. The budget is about 0.5 s, so it's still twice too slow. The frozen version took 1.9 s in the final test, 3.9 for fast clips, because it also worked out the rhythm.
- Memory: 10 minutes of sound at 96 kHz adds 688 MB, under the limit of 1 GB, plus 230 MB for the sound itself. It grows by 5 MB a second up to 2 minutes and then stops, because only the longest stretch turned one way is used, 2 minutes at most.

## The hidden shaft's rhythm isn't ready to use

From the final test: 20 machines whose tooth counts tie (`hidden`, seeds 4220 to 4239), little noise. Each cell: ties broken rightly / wrongly, machines where the true pair got under a tenth of its even share (honest odds: at most 2), and the mean log score over an even split. A tie counts as **broken** when one side leads by 10 to 1.

| | 12 turns | 24 turns | 48 turns |
|---|---|---|---|
| **Control:** perfectly even teeth | 0 / 0, 0, -0.11 | 0 / 0, 0, -0.12 | 0 / 0, 0, -0.12 |
| **Control:** only the visible wheels uneven | 0 / 1, 1, -0.26 | 0 / 0, 0, -0.11 | 0 / 0, 0, -0.03 |
| All wheels 25% uneven | 11 / 1, 1, +0.78 | 12 / 0, 0, +1.14 | 11 / 1, 1, +0.53 |
| 10% uneven | 7 / 0, 0, +0.44 | 10 / 0, 0, +0.92 | 11 / 0, 0, +1.10 |
| 3% uneven | 0 / 1, 0, -0.22 | 2 / 1, 1, -0.00 | 4 / 0, 0, +0.51 |
| Hidden wheels 10% and 3% | 3 / 0, 0, +0.48 | 7 / 0, 0, +0.64 | 8 / 0, 0, +0.75 |
| Hidden wheels 3% and 10% | 4 / 1, 1, +0.47 | 6 / 1, 1, +0.33 | 8 / 0, 0, +0.87 |

- **Why not: when it's wrong, it can be very sure.** Over every length, unevenness and noise level it broke 197 ties rightly and 10 wrongly out of 600. The worst gave 60,000 to 1 to 24:54 when the truth was 12:27, at 48 turns, where it should be safest. The next were 350 to 1 and 63 to 1.
- **The stated odds are too sure.** Of the ties broken at 10 to 100 to 1, 9 of 36 went the wrong way, where such odds allow about 2 (controls included).
- The two controls, where there is nothing to hear, broke 2 of 220 ties, one of them on the right pair by luck.
- The same 20 machines are in every cell, so the cells can't be added up as if they were separate. 0 wrong in 20 still allows up to 14%.
- **It needs uneven teeth.** At 3% uneven, 16 or more of 20 ties stay unbroken. At 24 turns and 10%, the true wheel came first of 73 in 21 of 40 meshes, against 7 from the levels alone.
- With no hidden shaft at all, it named no wheel at 20 to 1: 20 machines, each at four settings.
- **On the filmed clips,** little is settled. "Settled" means that the tones alone already leave one choice.

| | Normal speed | Fast |
|---|---|---|
| Ties broken rightly / wrongly | 6 / 0 of 11 | 10 / 0 of 21 |
| True wheel first of 73, not settled (levels alone) | 12 of 22 (12) | 16 of 42 (11) |
| True wheel first of 73, settled (levels alone) | 3 of 32 (6) | 3 of 20 (13) |

- **Beside job 06's own hidden-shaft odds,** which use only how loud the tones are, on the same machines. Adding the two together hasn't been tried.

| | Rhythm | Job 06 |
|---|---|---|
| Ties broken rightly / wrongly, of 600 | 197 / 10 | 66 / 7 |
| False alarms in the controls, of 220 | 2 | 11 |
| 25% uneven, 48 turns, little noise: ties, log score | 11 / 1, +0.53 | 13 / 0, +1.06 |

- On tuning machines (870 to 889) even teeth had looked too sure at 12 turns: 2 wrong of 20 and a log score of -0.55. The final test didn't repeat that: 0 wrong and -0.11.
- **Three faults made ties break without any sound of a hidden wheel,** all fixed at the time: silence was counted once per mesh; two visible patterns multiply into one that looks like a wheel twice as slow (once at 50,000 to 1 in a control); and two visible wheels that fit one tone shared one size. On the machines where the first was found (520 to 539), the control with only visible wheels uneven went from 2 / 6 to 0 / 0 at 48 turns, and 25% uneven teeth from 11 / 0 to 10 / 0. The 60,000 to 1 above is also a wheel exactly twice as slow, so the second fault may not be fully gone. Nobody has looked into it yet.
- **It can miss a real hidden wheel.** When two visible patterns mix into one that repeats exactly as the true wheel does, that wheel scores 0. With a 33-tooth crank and a hidden 66, it goes from 84 nats to 0. It affects 22 of 100 machines with ties (seeds 0 to 99). On 870 to 889, at 24 and 48 turns and 10 or 25% unevenness, those machines broke 0 of 20 ties and the rest 29 of 60. It loses answers but doesn't make them up.
- With no hidden shaft, 1 of 40 clips named a wheel at 20 to 1, about what 20 to 1 allows (at `6d87039`). It must never overrule the tones: where they settle the wheel, it named another at 20 to 1 in 1 of 10 meshes (at `296817e`).

**What doesn't work, or isn't known**
- One delay of 30 was 7.1 ms wrong with a stated error of 2.2 (clip 603), because its hand sped up almost only once and twice a turn, which looks like an angle error. The stated error now allows for that. The allowance, 0.02 degrees, was fitted to tuning clips.
- After an abrupt stop, the delay was 4 ms off with a stated error of 1.2 ms.
- The level of empty orders drifts by 2 dB from 6 to 150 turns.
- `fast` skips machines whose output turns more than 3 times per crank turn, 13% of them.
- The chances that a whole hidden shaft is silent (0.3), or one wheel on it (0.2), are guesses from how small gears are made.
- Not tested: real recordings, and this added to job 06's own hidden-shaft odds.
- Not done: making it faster, and finding out why a few ties break the wrong way with great confidence.
- Tried and dropped: counting separate clicks (worse than order spectra at every speed), letting each beat drift in proportion to its size, and taking out the other mesh's leak by its measured strengths.
- **Changed after the freeze, 1:** a hiss up to 0.3 s before or after the film made a silent clip look heard, so its missing tones would count against the true gears. Now only sound from during the film counts. No held-out clip is silent, so none of their numbers can change. The note that the delay can't be told is gone too: it asked for uneven cranking, and at an even speed the delay doesn't matter.
- **Changed after the freeze, 2:** the pipeline's `listen` skips the rhythm and the clicks, which `Evidence` has no place for. They're in `audio/hear.py`, so work on them doesn't mean measuring every clip again. Clip 274 took 24 s of processor time and now takes 1.5. Tones and delay are the same. Limiting the maths to one thread, which this page used to ask for, makes no difference any more (4 clips, both ways at the same moment).
- Tooth counts for seeds 1000 to 1199 were drawn once, to count cases, though tuning should stay below 1000. No clip was made, and none of them is a held-out seed.
- Most tests were written after the code. Many quick checks ran without the lock and add up to well over two minutes.

**Changes wanted in shared files**
- `evidence.py`: a class `Rhythm` with `reference: str`, `teeth: int`, `partner: np.ndarray` and `log_odds: np.ndarray`; `rhythms: tuple[Rhythm, ...] = ()` on `Evidence`; and in `load`, `raw["rhythms"] = tuple(Rhythm(**arrays(r, ("partner", "log_odds"))) for r in raw.get("rhythms", ()))`. Tried on a copy: it saves and loads, old files too, and `tests/test_types.py` passes. Then `listen` fills it.
- Whoever reads `rhythms` adds up each wheel's log odds over all clips of the machine, then calls `together` in `audio/hidden.py` once with the wheels of a shaft, and only chooses between pairs that the tones allow.
- `simple/listen.py`, `_floor`: `mode="reflect"` in place of `"nearest"`. A quiet patch at the top edge can make its neighbours look 40 dB loud.

**Held-out seeds.** Read: `whole` 4100 to 4159, `fast` 4160 to 4219, `hidden` 4220 to 4239, `slow` 4300 to 4339, `spoiled` 4340 to 4369, `levels` 4370 to 4389. 4400 to 4999 stay unread.
