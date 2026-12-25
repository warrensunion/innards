# 04 Audio

**DRAFT. Not frozen, and no held-out seed has been read.** The code is at `296817e`, waiting for a second look at the fixes from a review of `882b44f`. Every number is synthetic and comes from tuning seeds. The held-out numbers will replace them.

An earlier freeze, `74d36c6`, was withdrawn before it had read any seed. A review found that the hidden wheel's background left out half of some harmonics, which made false wheels.

**What works:** `PYTHONPATH=src python benchmarks/audio.py whole --seed 840 --clips 30`, filmed clips with the sound shifted by up to 60 ms, at `296817e`

| 30 filmed clips | new | simple | simple, told the delay |
|---|---|---|---|
| Every mesh right | 27 | 12 | 26 |
| Meshes right, of 43 | 39 | 18 | 39 |
| Half / double / off by one / another number | 1 / 0 / 0 / 3 | 0 / 0 / 12 / 13 | 1 / 0 / 1 / 2 |

- **27 of 30 is 90%, under the target of 95%.** Seeds 600 to 629 gave 27 of 30 too, at `882b44f`.
- Nearly all of the gain is from finding the delay: reported in 29 of 30, median error 0.4 ms, worst 2.6, never over twice the stated error. The same with no shift.
- At 5 crank turns a second, every mesh was right in 22 of 24 clips (seeds 140 to 163).

**Ties broken by the hidden shaft's rhythm,** rightly / wrongly, of 20 machines in each cell. "Before" is the code and scoring at `6d87039`. The new rule was chosen on these machines (520 to 539), so they don't test it.

| | 12 turns, before | now | 24 turns, before | now | 48 turns, before | now |
|---|---|---|---|---|---|---|
| **Control:** only the visible wheels uneven | 2 / 2 | 1 / 0 | 2 / 3 | 0 / 0 | 2 / 6 | 0 / 0 |
| **Control:** perfectly even teeth | 0 / 0 | 0 / 0 | 0 / 2 | 0 / 0 | 1 / 0 | 1 / 0 |
| All wheels 25% uneven | 8 / 1 | 7 / 0 | 11 / 0 | 9 / 0 | 11 / 0 | 10 / 0 |
| 10% uneven | 7 / 2 | 7 / 1 | 8 / 1 | 8 / 0 | 8 / 1 | 8 / 0 |
| 3% uneven | 1 / 0 | 1 / 0 | 2 / 0 | 2 / 0 | 4 / 0 | 4 / 0 |

- **Two causes, neither in the sound.** The smallest pair in a tie can't be ruled out, because its pattern can't be told from the two meshes knocking together. Every other pair lost 1.2 for being silent, once in each mesh, and that alone passed for 10 to 1. Mostly it's one fact, that this shaft's teeth are even. And the scoring compared the best pair with the true one alone, when up to 23 pairs fit the same tones. It now has to beat all the others together.
- **More turns help only a little.** With 10 to 25% uneven teeth, about half of the ties or more stay unbroken at any length. With 3%, 16 to 19 of 20 do.
- With no hidden shaft, 1 of 40 clips named a wheel at 20 to 1, about what 20 to 1 allows.

**What doesn't work, or isn't known**
- With no shift applied, one delay of 30 was 7.1 ms wrong with a stated error of 2.2 (clip 603). Its hand speeds up almost only once and twice a turn, which looks just like an angle error. The stated error now allows for that, so no delay is reported there. The allowance, 0.02 degrees, was fitted to tuning clips that include this one, and held on the 30 above.
- Time for 10 seconds of sound was 3.4 s by the clock (median, worst 10.9), over the target of 3. Other programs were running. Processor time was 1.7 s, worst 3.9.
- In 1 of 10 meshes whose hidden wheel the tones already settle, the rhythm named another wheel at 20 to 1. It must never overrule the tones.
- After an abrupt stop, the delay was 4 ms off with a stated error of 1.2 ms.
- The level of empty orders drifts by 2 dB from 6 to 150 turns.
- `fast` skips machines whose output turns more than 3 times per crank turn, 13% of them.
- Counting separate clicks was worse than order spectra at every speed, so nothing uses it.
- One wheel can be heard beside one that's too even. The chances of that (0.2) and of a whole shaft staying silent (0.3) are guesses from how small gears are made, not measured.
- Not tested: real recordings, the more realistic sound now on `main`, and what this adds to job 06's own hidden-shaft lines since these fixes.
- Tried and dropped: letting each beat drift in proportion to its size, and taking out the other mesh's leak by its measured strengths.
- Most tests were written after the code. Many quick checks ran without the lock and add up to well over two minutes.

**Changes wanted in shared files**
- `stages.py`: `from .audio import listen` in place of `from .simple.listen import listen`.
- `evidence.py`: a class `Rhythm` with `reference: str`, `teeth: int`, `partner: np.ndarray` and `log_odds: np.ndarray`; `rhythms: tuple[Rhythm, ...] = ()` on `Evidence`; and in `load`, `raw["rhythms"] = tuple(Rhythm(**arrays(r, ("partner", "log_odds"))) for r in raw.get("rhythms", ()))`. Tried on a copy: it saves and loads, old files too, and `tests/test_types.py` passes. Then `listen` fills it.
- Whoever reads `rhythms` adds up each wheel's log odds over all clips of the machine, then calls `innards.audio.together` once with the wheels of a shaft, and only chooses between pairs that the tones allow.
- `simple/listen.py`, `_floor`: `mode="reflect"` in place of `"nearest"`. A quiet patch at the top edge can make its neighbours look 40 dB loud.
- Limit BLAS to one thread in the pipeline. The default makes listening two to three times slower.

**Held-out plan,** each seed read once after the freeze: `whole` 4100 to 4159, `fast` 4160 to 4219, `hidden` 4220 to 4239, `slow` 4300 to 4339, `spoiled` 4340 to 4369, `levels` 4370 to 4389. 4400 to 4999 stay unread.
