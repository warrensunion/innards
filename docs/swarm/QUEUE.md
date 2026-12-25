# Queue

Kept by the lead session. At most two jobs run at once. A job starts only with 4 GB free under the Windows commit limit and the CPU not pinned.

## While you were away

Started at 4:25pm on December 24.

- **The research check is finished.** 41 of 45 claims from sources held, and nothing breaks the design. The numbers that didn't hold are corrected in [RESEARCH.md](../RESEARCH.md).
- **13 landed: clips and the viewer have limits.** Three reviews found seven ways to make a small file use a lot of memory, and all are fixed. The worst file we know of now costs about 100 MB. See it: `.venv\Scripts\python -m pytest tests/test_safety.py`.
- **01 landed: clips of every kind of machine.** Five levels of random machines, filmed with a hand, play, friction and a phone's flaws. Two reviews found crown gears turning the wrong way, wrong friction and inertia for clutches, and three ways the clips gave the answer away. All are fixed but one: the size of the hung weight still says a lot about the hidden parts (synthetic correlation 0.89, was 0.95), though a real clip would show much of that too. Motion, lost motion and coasting meet their targets on unused seeds (synthetic). The pipeline still uses the simple clips until job 03's tracker is in. See it: `.venv\Scripts\python benchmarks/generator.py sheet` draws 20 of them. [Results](results/01-generator.md).
- **06 is reviewed and in its second round. Its gain is much smaller than it first looked** (all synthetic). Its numbers are right, but it had tuned how likely "none of these" is, and the simple version hadn't. With both tuned, its log score on 300 unseen machines is 0.92 against 1.15 (lower is better), not against 1.99, and the simple version puts the right answer on top more often, 277 times against 268. The review also found that a second clip can wrongly rule out "none of these". If the second round doesn't clearly beat the tuned simple version, we keep the simple one. See it: `git show job/06-odds:docs/swarm/results/06-probabilities.md`.
- **A rule was broken:** job 06 ran part of its test without the heavy-job lock while another project held it, in pieces just under two minutes. It slowed that project's job, but no numbers changed. The shared rules now say that splitting a long run doesn't get around the lock.
- **`innards run` now says what's wrong with a clip.** It used to crash, search for minutes, or make up an angle for a part that stood still. It also no longer writes over a clip: `--out` refuses a folder that holds one. It took three reviews, because the first versions refused some good clips and let some bad ones through. All 69 benchmark clips still pass the new check for parts that stand still (synthetic).
- **One clip given twice no longer makes the odds too sure.** Each copy counted as new evidence, and took one synthetic clip from 90% to 99%. `innards run` refuses that now. Whether the odds stay honest over several different clips of one machine hasn't been checked. Job 11 has to.
- **The benchmark can't score old clips as new ones any more.** Every clip and measurement is stored under a fingerprint of the code that made it. The 187 MB of older clips in `data/bench/` aren't used now, and you can delete them.
- **How jobs run:** the app only lets me start sessions on a turn you begin, so they run as helpers inside the lead session, each in its own worktree.
- **Why clip 2011 fooled the odds** (synthetic): the prior favours a single pair of gears by about 3,600 to 1 over a train whose second pair is 1:1, and that pair's tone is too faint to argue back. Job 06 starts from this. See it: `benchmarks/belief.py` on the branch `job/06-probabilities`.
- **What failed:** a first test for hearing the hidden shaft's own rhythm looked good until I ran it on perfectly even gears, where it found the same thing. It only helped with teeth as uneven as our generator assumes, and nobody has measured that on a real machine. Job 04 has to include that control.

## Waiting on Warren

- **May I start jobs while the CPU is busy?** With five projects running, the "CPU not pinned" rule can hold a job up for an hour or more. My suggestion: go by memory alone, 4 GB free, still at most two jobs. Everything would run slower. Until you say so, I'm keeping to the rule.
- **Which phone do you have?** Its camera app may filter out the tones this depends on.
- **Film one machine when you can.** [FILMING.md](../FILMING.md) says how, and takes about 20 minutes. A bike first, then something with hidden gears. Not an egg beater: no single camera angle shows both ends.

## For the lead

- **After job 03 merges:** switch `stages.py` to job 01's generator, not before. The simple tracker loses parts when a hand passes in front of them.
- **After job 02 merges:** delete `_as_gears` and the branch of `_record` that uses it in `generator/clips.py`.
- **Job 06, after its second round:** switch `stages.py` to `belief` only if it clearly beats the simple version with a tuned "none" prior. Otherwise change that one number in `simple/weigh.py`, after checking it on whole clips.
- **`simple/track.py`, line 105:** job 06 suggests `drift=np.radians(0.03)`. The ratio's stated error is 18 times too wide (synthetic). Job 03 replaces this file, and its brief already asks for an honest error.

## Start gate

- [x] The research checker has finished, and its result is in [RESEARCH.md](../RESEARCH.md)
- [x] No other session is working in this folder
- [x] `main` is clean and pushed

## Running

| Job | Where | Files it owns |
|---|---|---|
| 04 Audio, started 2:45am | branch `job/04-audio` | `src/innards/audio/`, `tests/test_audio.py`, `benchmarks/audio.py` |
| 06 Probabilities, second round | branch `job/06-odds` | `src/innards/belief/`, `tests/test_belief.py`, `benchmarks/belief.py` |

## Next, in order

| # | Job | Why it matters | Files | Done when | State |
|---|---|---|---|---|---|
| 1 | ~~[01 Generator](01-generator.md)~~ | Every score rests on these clips | `src/innards/generator/`, its test and benchmark | In the job file | **Done**, [results](results/01-generator.md) |
| 2 | [06 Probabilities](06-probabilities.md) | Trust. Clip 2011 got 91% odds on a wrong answer | `src/innards/belief/`, its test and benchmark | In the job file | **Second round running** |
| 3 | [04 Audio](04-audio.md) | Only the hidden shaft's own rhythm breaks most ties | `src/innards/audio/`, its test and benchmark | In the job file | **Running** |
| 4 | [02 Sound](02-sound.md) | Kind synthetic sound would make every score meaningless | `src/innards/acoustics/`, its test and benchmark | In the job file | Ready |
| 5 | [03 Video](03-video.md) | Real clips are tilted and shaky. Also most of the running time | `src/innards/video/`, its test and benchmark | In the job file | Ready |
| 6 | [05 Search](05-search.md) | Finds only four layouts today | `src/innards/search/`, its test and benchmark | In the job file | Ready |
| 7 | [08 Twin](08-twin.md) | The twin gets the ratio right and little else | `src/innards/twin/`, its test and benchmark | In the job file | Ready |
| 8 | [09 Viewer](09-viewer.md) | What people see first | `viewer/` | In the job file, at 60 fps | Ready |
| 9 | [07 Next clip](07-next-clip.md) | The part nobody else has done | `src/innards/nextclip/`, its test and benchmark | In the job file | After 2 and 3 |
| 10 | [10 Red team](10-red-team.md), then fix what it finds | Finds what would embarrass the write-up | `tests/test_attacks.py`, `benchmarks/attacks.py` | Every real problem has a failing test, then a passing one | After 1 to 9 |
| 11 | [11 Benchmark](11-benchmark.md) (milestone 2) | One command that says how good this is | `benchmarks/score.py`, its test, `docs/BENCHMARK.md` | Hundreds of machines over five levels, one command, and a block of seeds nobody has tuned on | Ready |
| 12 | [12 Speed](12-speed.md) | Half of today's time per clip | `src/innards/pipeline.py`, `src/innards/cache.py`, `benchmarks/speed.py` | CPU time per clip halved, and `--compare` finds the answers identical | Brief ready, baseline measured. After 03, which may replace the slow part |
| 13 | ~~[13 Safety](13-safety.md)~~ | A phone clip is an untrusted file | `src/innards/media.py`, `mp4.py`, `clip.py`, `cli.py`, `tests/test_safety.py` | Limits, each with a test that attacks it | **Done**, [results](results/13-safety.md) |
| 14 | [14 Real clips](14-real-clips.md) | Nothing has met a real machine yet | `src/innards/intake.py`, its test, `docs/FILMING.md` | A drop folder, phone formats, changing frame rates, clear errors, and a one-page filming guide for a bike and a hand-cranked gearbox | Brief ready, after 13 |
| 15 | [15 Belts](15-belts.md) | No tone to count, and easy to mistake for gears | `benchmarks/belts.py`, its test, and the stages, for belts only | In the job file | Brief ready, after 11 |
| 16 | [16 Planetary sets](16-planetary.md) | The strongest tone gives the wrong count for 72% of them (our calculation) | `benchmarks/planetary.py`, its test, and the stages, for these only | In the job file | Brief ready, after 15 |
| 17 | [17 Linkages](17-linkages.md) | The kickoff wants a real one | `benchmarks/linkages.py`, its test, and the stages, for these only | In the job file | Brief ready, after 16 |

## Targets

All measured on synthetic clips until there is a real one.

| Target | Now (synthetic) | How it's measured |
|---|---|---|
| True gear train in the top group on 200 new clips, at least 95% | 86 of 100 on `main`. 92 of 100 with job 06, not merged | `benchmarks/score.py` on seeds nobody has used |
| When it says 90%, right 85 to 95% of the time | With job 06, not merged: claims of 85 to 95% were right 10 times in 16, too few to be sure of the rate | `benchmarks/belief.py check` |
| A typical clip in half today's time | Baseline over 8 clips: 5.8 s of CPU time at p50 and 7.1 s at p95 (8.5 and 10.8 s of waiting). Tracking is over 80% of it. So the goal is 2.9 and 3.6 s of CPU time | `benchmarks/speed.py` |
| Viewer at 60 fps | Not measured | Job 09 |

**Seeds already used:** 0 to 11 and 100 to 113 for tuning. 1000 to 1019 and 2000 to 2023 for reporting, so they're no longer unseen. Each job reports on its own block, `NN100` to `NN999`: job 06 has read 6100 to 6249, 6500 to 6649 and 6900 to 6999, and job 01 has used 1100 to 1499. **90000 to 99999 is kept for the final score. Nobody may run it before then.**

## Scorecard

Not scored yet. The first score comes after jobs 01, 04 and 06 land, from an agent that wrote none of the code. The target is 9.

| Category | Before | Now | What holds it back most | Command that proves it |
|---|---|---|---|---|
| Speed | | | | |
| Correctness | | | | |
| Security | | | | |
| Reliability | | | | |
| Code quality | | | | |
| Usability | | | | |
