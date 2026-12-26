# 01 Generator

Every number here is synthetic. The generator was tuned on seeds below 1000 and frozen at `04a1deb` after a review; until a second review, whose fixes are listed below. They leave the motion of every seed as it was, bit for bit (60 cases compared), so the runs still hold. The runs below were made once, on seeds from 1300, at `be56b7f`. An earlier version ran on seeds 1100 to 1299. The review then changed the simulator, so those numbers are void and aren't shown. Commands need `PYTHONPATH=src` and the project's `.venv`.

**What works**
- `random_case(seed, level)` draws machines at five levels, and `make_clip` films all six actions with a hand, play, friction and every `Camera` field. `python benchmarks/generator.py sheet` draws 20 of them.
- Couplings are solved exactly at each step, not as springs. The simulator is our own, not MuJoCo, so a twin isn't scored against its own physics engine.
- A shaft nobody can see is in all level 3 machines, 88% of level 4 and 92% of level 5 (300 tuning seeds each, before crown pairs that reverse were added). `motion` prints the count.
- Tests: all 268 fast ones in the repo passed on `04a1deb`. Of the 16 slow ones, 14 passed. The other two still expected every frame, though clips now drop some on purpose. With that corrected they pass, along with two new ones.

| Check, after `benchmarks/generator.py` | Target | This version | Simple version |
|---|---|---|---|
| `motion --seed 1300`: worst distance from `motion()`, no play, 200 cases | 0.1° | worst 0.026°, at level 5. Under 1e-10° at levels 1 to 4 | can't make most of them |
| `simple --seed 1300`: the same for 200 machines with one or two meshes, turned steadily | 0.1° | worst 3e-12° | median 0.31°, worst 23°, over 0.1° in 144 of 200 |
| `play --seed 1300`: lost motion on reversal against the play set | 2% | worst 0.00%, 199 machines with 0.05 to 14.1° of play | not checked |
| `play --seed 1300`: coasting against the formula | 1% | worst 0.16%, 200 machines, 33 with a clutch | can't coast |
| A point on a part tilted up to 40° (tests, `-k tilted`) | 0.5 px | under 0.5 px | no tilt |
| `speed --seed 1300`: 8 seconds at 640×400 and 60 fps, one process | 25 s | median 6.6 s, worst 8.5 s, 10 clips, two from each level | not timed |

Controls: with no play set, the lost motion found is at most 6e-14°. With no friction, the speed changes by at most 0.007% while coasting, and a formula that leaves friction out misses the real coasts by at least 137%.

**One count came out low by chance.** On these 200 cases a shaft is hidden in 40 of 40 machines at level 3, 30 of 40 at level 4 and 38 of 40 at level 5. Level 4's 75% is under the 80% the first review asked for. The second review drew 12,958 level 4 machines and found 84.9%. At that rate, 30 or fewer of 40 happens 7% of the time. In the 58% of level 4 machines that have a clutch, the hidden shaft only turns with the output while the crank drives, so finding it is easier than it sounds.

**What the second review found, now fixed.** Each has a test that failed first.
- With a clutch, a hung weight has to move the basket too, but `truth.json` only gave the inertia the crank feels while it coasts. The fall gave 2.0 to 2.9 times that. `driven` now gives what is felt while driving, and a fall matches it within 2%.
- A delayed sound was filled up with digital silence exactly as long as the delay. It's now cut out of a longer recording.
- A new clip seed also changed the case, the looks and each shaft's inertia. To film one machine several times, give `make_clip` the same `machine_seed` each time.
- Six faults that no fast test noticed now have tests: a late sound in the file, a doubled weight, an exact rolling shutter, a wrong planetary tone, swapped friction and halved play.

**What the first review found, now fixed.** Each has a test that failed first.
- Crown gears turned the output backwards from what the layout would do. `crown` and `crown_reversed` are now laid out on the right sides and drawn equally often.
- With a clutch, the crank coasted to a stop up to six times faster than `truth.json` said. `dynamics` now covers what the crank feels, and the output's own numbers are listed per shaft.
- The case gave the gears away (`leaks --seed 0`, 200 one-mesh machines). Ratio and shaft distance leave 19.7 possible pairs. Adding the outline used to cut that to 5.8, and now leaves 18.2.
- The hung weight gave the inertia away. It's now the lightest of eight ordinary weights that moves the crank. **This only helped a little:** the correlation of logs went from 0.95 to 0.89. Knowing the weight still narrows the inertia from a factor of 2.9 to 1.6. A real clip would do the same.
- Frames now come at uneven times, go missing, and can slow to 24 a second in the dark, more at higher levels and never at level 1. So perfectly even frames mean level 1, which means one mesh: **never use frame times as a clue**. `clip.json` gives a typical rolling shutter for the kind of phone, or none.
- Nine faults were put into a copy of the code on purpose, such as reversed belts, an early sound and exact clicks. The new tests noticed all nine, and passed with nothing broken.

**What doesn't**
- **Don't switch `stages.py` over until job 03's tracker is in.** On the version before the review, the simple tracker lost parts that the hand and arm passed over: `replicore demo --teeth 45,15` found no mechanism, and `--teeth 48,16,36,12` gave a wrong answer. The angles in the clips are right: on clean clips with no hand, that tracker agrees with `truth.json` within 1°, also with uneven frames.
- `motion` swaps "output held" for "reverse", because with no play nothing would move. Clutch machines are checked on each side of the clutch, because `motion()` stops the output when the input stops and a real one runs on.
- The play check only covers constant ratios without a clutch, and the coasting check leaves out linkages.
- Belts and friction wheels never slip (job 15). The crank's own weight doesn't pull on it. The hung weight, its string and the bike's chain aren't drawn. There's no lens distortion, focus or automatic exposure.
- Looks, play, friction, hand movement, and how uneven the frames are all come from ranges I guessed. I found no measurement of phone frame times to use.
- Not tested: worm gears, and anything against a real clip. Job 08 has no results yet to compare with.

**Changes wanted in shared files**
- `src/replicore/stages.py`, after job 03: `from .generator import make_clip` in place of `from .simple.generate import make_clip`.
- `src/replicore/shot.py`, `Camera`: add `jitter_s: float = 0.0`, `dropped: float = 0.0` and `slows_at: float | None = None`. They live in `generator/film.py` as `Phone(Camera)` until then.
- `src/replicore/clip.py`, `ClipInfo`: `readout_s: float | None = None`, with None meaning nobody knows. Today "unknown" has to be written as 0, which also means no rolling shutter.
- Job 02's `synthesize` has to take every coupling type and apply `suppression_db`. The delay stays in `generator/clips.py`, which asks for a longer sound with `delay_s` at 0 and cuts the clip out of it. Until job 02 is in, it passes the simple one toothed pairs only and records suppression as 0. Delete `_as_gears` and that branch of `_record` when job 02 lands.
- `docs/SPEC.md`: say which gear of an internal mesh is the ring (`simple/twin.py` takes gear b, this takes the larger), that a slide's `Shaft.position` is where its position is 0, that planetary play is stated at the sun even when the sun is fixed, that a side output's visible part is the end of its drum, and that with a clutch `dynamics` is what the crank feels while coasting, with `driven` in `truth.json` for while it drives.
