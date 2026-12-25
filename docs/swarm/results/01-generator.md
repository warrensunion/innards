# 01 Generator

Every number here is synthetic. **Not final:** the code frozen at `2aba109` is under review. Commands need `PYTHONPATH=src` and the project's `.venv`.

**Seeds used.** Tuning was on seeds below 1000. `motion`, `play` and `simple` had already run once on seeds 1100 to 1299, on `2aba109`, when the request to wait for the review arrived. If the review changes the simulator, those numbers are void and the runs should be repeated on 1300 to 1499. Seeds 1300 to 1999 are unused.

**What works**
- `random_case(seed, level)` draws machines at five levels, and `make_clip` films all six actions with a hand, play, friction and every `Camera` field. `python benchmarks/generator.py sheet` draws 20 of them. I looked at the sheet for tuning seeds 0 to 19 and found nothing drawn wrongly. It happened to hold no clutch, bike, four-bar, belt or chain. I checked those in single frames instead, with the final filming code.
- 800 of 800 machines on tuning seeds fitted in their case with no overlaps. 68% of their meshes share a factor.
- Couplings are solved exactly at each step, not as springs. The simulator is our own, not MuJoCo, so a twin isn't scored against its own physics engine.
- All 87 tests in `tests/test_generator.py` have passed, but in parts and not all on the same commit. One run of everything is still to do.

| Check, after `benchmarks/generator.py` | Tuning seeds | Seeds 1100 to 1299 | Simple version |
|---|---|---|---|
| `motion`: worst distance from `motion()` with no play, target 0.1° | 0.0007° over 30 cases, none blew up | 0.006° over 200 cases, none blew up | can't make most of them |
| `simple`: the same for one or two meshes turned steadily | 0.0000° over 6 | 0.0000° over 200 | on the same 200: median 0.3°, worst 13°, over 0.1° in 140 |
| `play`: lost motion against the play set, target 2% | 0.00% over 8 | 0.00% over 200, with 0.06 to 19° of play | not checked |
| `play`: coasting against the formula, target 1% | 0.15% over 8 | 0.17% over 200 | can't coast |
| A point on a part tilted up to 40°, target 0.5 px (tests, `-k tilted`) | under 0.5 px | | no tilt |

Controls on seeds 1100 to 1299: with no play, 6e-14° of lost motion was found. With no friction, a coast changed by 0.007%, and a formula that ignores friction misses the real coasts by at least 142%.

**Clip time**, 8 seconds at 640×400 and 60 fps in one process, target 25 s. Tuning seeds, outside the heavy-job lock:

| Seed, level | Wall time | CPU time | Rest of the machine in use |
|---|---|---|---|
| 42, level 1 | 23.9 s | 9.2 s | 92% |
| 43, level 2 | 17.5 s | 9.0 s | 91% |
| 44, level 3 | 18.7 s | 9.0 s | 92% |
| 48, level 1 | 43.1 s | 10.4 s | 96% |
| 49, level 2 | 22.6 s | 8.9 s | 93% |

So four of five met the target on a full machine. It has never been timed on a quiet one, and levels 4 and 5 haven't been timed since the filming got faster. Final: `speed --seed 1300`, not run.

**What doesn't**
- **Don't switch `stages.py` over until job 03's tracker is in.** With this generator in `innards demo`, the simple tracker loses parts that the hand and arm pass over. `--teeth 45,15` found no mechanism and crashed, and `--teeth 48,16,36,12` gave a wrong answer. The angles in the clips are right: on a clean clip with no hand, the same tracker agrees with `truth.json` within 1°.
- `motion` swaps "output held" for "reverse", because with no play nothing would move. Clutch machines are checked on each side of the clutch, because `motion()` stops the output when the input stops and a real one runs on.
- The play and coasting checks only cover machines with a constant ratio.
- Belts and friction wheels never slip (job 15). The crank's own weight doesn't pull on it. The hung weight, its string and the bike's chain aren't drawn. There's no lens distortion, focus, automatic exposure or changing frame rate.
- Some outputs on the side of a case are seen almost edge-on (seed 11), and some cranks are the same colour as what's behind them (seed 14). That's on purpose, but nobody has checked how often a person could still read them.
- The labels on the sheet are printed slightly doubled.
- Looks, play, friction and hand movement come from ranges I guessed, not from real machines.
- Not tested: worm gears, and anything against a real clip. Job 08 has no results yet to compare with.

**Changes wanted in shared files**
- `src/innards/stages.py`, after job 03: `from .generator import make_clip` in place of `from .simple.generate import make_clip`.
- `src/innards/pipeline.py`: `run` should stop with a clear message when `posterior.hypotheses` is empty. Now `stages.build` raises `IndexError`.
- Job 02's `synthesize` has to take every coupling type and apply `delay_s` and `suppression_db`. Until then `generator/clips.py` passes the simple one toothed pairs only, applies the delay itself and records suppression as 0. Delete `_as_gears` and that branch of `_record` when job 02 lands.
- `docs/SPEC.md`: say which gear of an internal mesh is the ring (`simple/twin.py` takes gear b, this takes the larger), that a slide's `Shaft.position` is where its position is 0, that planetary play is stated at the sun even when the sun is fixed, and that a side output's visible part is the end of its drum.
