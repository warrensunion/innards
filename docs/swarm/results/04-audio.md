# 04 Audio

**DRAFT. Not frozen, and no held-out seed has been read.** The method is `dcf168b`, waiting for a second look at the changes since `882b44f`. Every number is synthetic and comes from tuning seeds. The held-out numbers will replace them.

An earlier freeze, `74d36c6`, was withdrawn before it had read any seed. A review found that the hidden wheel's background left out half of some harmonics, which made false wheels.

**What works:** `PYTHONPATH=src python benchmarks/audio.py whole --seed 840 --clips 30`, filmed clips with the sound shifted by up to 60 ms

| 30 filmed clips | new | simple | simple, told the delay |
|---|---|---|---|
| Every mesh right | 27 | 12 | 26 |
| Meshes right, of 43 | 39 | 18 | 39 |
| Half / double / off by one / another number | 1 / 0 / 0 / 3 | 0 / 0 / 12 / 13 | 1 / 0 / 1 / 2 |

- **27 of 30 is 90%, under the target of 95%.** Seeds 600 to 629 gave 27 of 30 too, at `882b44f`. The table was made at `296817e`; 15 of the clips, run again at `dcf168b`, gave exactly the same tones and delays.
- Nearly all of the gain is from finding the delay: reported in 29 of 30, median error 0.4 ms, worst 2.6, never over twice the stated error. The same with no shift.
- At 5 crank turns a second, every mesh was right in 22 of 24 clips (seeds 140 to 163, before the latest changes).
- Memory: 10 minutes of sound at 96 kHz adds 688 MB, under the limit of 1 GB, plus 230 MB for the sound itself. It grows by 5 MB a second up to 2 minutes and then stops, because only the longest stretch turned one way is used, 2 minutes at most.

**The hidden shaft's rhythm isn't ready to use.** 20 machines nobody had read (870 to 889), run once at `dcf168b`, little noise. Each cell: ties broken rightly / wrongly, machines where the true pair got under a tenth of its even share (honest odds: at most 2), and the mean log score over an even split.

| | 12 turns | 24 turns | 48 turns |
|---|---|---|---|
| **Control:** perfectly even teeth | 0 / 2, 2, **-0.55** | 0 / 0, 0, -0.06 | 0 / 0, 0, -0.09 |
| **Control:** only the visible wheels uneven | 0 / 0, 0, -0.12 | 0 / 0, 0, -0.11 | 0 / 0, 0, -0.03 |
| All wheels 25% uneven | 7 / 0, 0, +0.79 | 9 / 1, 1, +0.77 | 8 / 0, 0, +0.93 |
| 10% uneven | 4 / 0, 0, +0.46 | 4 / 0, 0, +0.53 | 8 / 0, 0, +0.89 |
| 3% uneven | 0 / 0, 0, -0.06 | 0 / 0, 0, +0.10 | 1 / 0, 0, +0.11 |
| Hidden wheels 10% and 3% | 1 / 0, 0, +0.34 | 5 / 0, 0, +0.53 | 6 / 0, 0, +0.70 |
| Hidden wheels 3% and 10% | 2 / 2, 2, -0.25 | 3 / 0, 0, +0.48 | 5 / 0, 0, +0.67 |

- **Why not:** at 12 turns it's too sure. 4 of the 5 wrong breaks are there, the worst at 150 to 1, and even teeth score clearly below an even split (-0.55, give or take 0.22). From 24 turns neither control gave a false alarm, but 0 wrong in 20 still allows up to 14%. The lengths reuse the same 20 machines, so they can't be added up.
- **It needs uneven teeth and doesn't settle most ties.** At 3% uneven, 19 of 20 or more stay unbroken; at 10 to 25%, 10 of 20 or more. The true wheel came first of 73 in 12 of 40 meshes at 24 turns and 10%, against 3 from the levels alone.
- **Three faults made ties break without any sound of a hidden wheel,** all fixed: silence was counted once per mesh; two visible patterns multiply into one that looks like a wheel twice as slow (once at 50,000 to 1 in a control); and two visible wheels that fit one tone shared one size. On the machines where the first was found (520 to 539), the control with only visible wheels uneven went from 2 / 6 to 0 / 0 at 48 turns, and 25% uneven teeth from 11 / 0 to 10 / 0.
- **It can miss a real hidden wheel.** When two visible patterns mix into one that repeats exactly as the true wheel does, that wheel scores 0. With a 33-tooth crank and a hidden 66, it goes from 84 nats to 0. It affects 22 of 100 machines with ties (seeds 0 to 99). On 870 to 889, at 24 and 48 turns and 10 or 25% unevenness, those machines broke 0 of 20 ties and the rest 29 of 60. It loses answers but doesn't make them up.
- With no hidden shaft, 1 of 40 clips named a wheel at 20 to 1, about what 20 to 1 allows (at `6d87039`). It must never overrule the tones: where they settle the wheel, it named another at 20 to 1 in 1 of 10 meshes (at `296817e`).

**What doesn't work, or isn't known**
- **Time:** 1.7 s of processor time for 10 seconds of sound (median of the 30 clips, worst 3.9), when the project's budget is about 0.4 s for 8. At `dcf168b`, 15 of them took 1.5 s, worst 4.5. Finding the delay takes about half and the hidden wheel a third. By the clock it was 3.4 s, and 2.7 for the 15, against a target of 3, with other programs running.
- One delay of 30 was 7.1 ms wrong with a stated error of 2.2 (clip 603), because its hand sped up almost only once and twice a turn, which looks like an angle error. The stated error now allows for that. The allowance, 0.02 degrees, was fitted to tuning clips and held on the 30 above.
- After an abrupt stop, the delay was 4 ms off with a stated error of 1.2 ms.
- The level of empty orders drifts by 2 dB from 6 to 150 turns.
- `fast` skips machines whose output turns more than 3 times per crank turn, 13% of them.
- The chances that a whole hidden shaft is silent (0.3), or one wheel on it (0.2), are guesses from how small gears are made.
- Not tested: real recordings, the more realistic sound now on `main`, and what this adds to job 06's own hidden-shaft lines since these fixes.
- Not done: making it faster, and finding out why short clips are too sure.
- Tried and dropped: counting separate clicks (worse than order spectra at every speed), letting each beat drift in proportion to its size, and taking out the other mesh's leak by its measured strengths.
- **Changed after the freeze:** a hiss up to 0.3 s before or after the film made a silent clip look heard, so its missing tones would count against the true gears. Now only sound from during the film counts. No held-out clip is silent, so none of their numbers can change.
- Tooth counts for seeds 1000 to 1199 were drawn once, to count cases, though tuning should stay below 1000. No clip was made, and none of them is a held-out seed.
- Most tests were written after the code. Many quick checks ran without the lock and add up to well over two minutes.

**Changes wanted in shared files**
- `stages.py`: `from .audio import listen` in place of `from .simple.listen import listen`.
- `evidence.py`: a class `Rhythm` with `reference: str`, `teeth: int`, `partner: np.ndarray` and `log_odds: np.ndarray`; `rhythms: tuple[Rhythm, ...] = ()` on `Evidence`; and in `load`, `raw["rhythms"] = tuple(Rhythm(**arrays(r, ("partner", "log_odds"))) for r in raw.get("rhythms", ()))`. Tried on a copy: it saves and loads, old files too, and `tests/test_types.py` passes. Then `listen` fills it.
- Whoever reads `rhythms` adds up each wheel's log odds over all clips of the machine, then calls `replicore.audio.together` once with the wheels of a shaft, and only chooses between pairs that the tones allow.
- `simple/listen.py`, `_floor`: `mode="reflect"` in place of `"nearest"`. A quiet patch at the top edge can make its neighbours look 40 dB loud.
- Limit BLAS to one thread in the pipeline. The default makes listening two to three times slower.

**Held-out plan,** each seed read once after the freeze: `whole` 4100 to 4159, `fast` 4160 to 4219, `hidden` 4220 to 4239, `slow` 4300 to 4339, `spoiled` 4340 to 4369, `levels` 4370 to 4389. 4400 to 4999 stay unread.
