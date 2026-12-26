# Queue

Kept by the lead session. At most two jobs run at once. A job starts only with 4 GB free under the Windows commit limit.

## While you were away

Started at 4:25pm on December 24.

**Landed**
- **01, clips of every kind of machine,** filmed with a hand, play, friction and a phone's flaws. `.venv\Scripts\python benchmarks\generator.py sheet` draws 20 of them. The pipeline still uses the simple clips until job 03's tracker is in. One flaw is left: the size of the hung weight still says a lot about the hidden parts. [Results](results/01-generator.md).
- **02, the sound of every kind of machine,** through a phone's microphone. 770 of 772 lines land where they should to 0.01 cycles a turn, and two just miss (synthetic). It also shows what fools today's pipeline: a gear slightly off centre takes it from 16 right of 20 to 2, a sound 40 ms late to 5, and teeth that are strong and weak in turn to 6, while it stays 73% sure of its wrong answers (synthetic). Nobody has compared it with a real gear. [Results](results/02-sound.md).
- **13, limits on clips and the viewer.** The worst file we know of now costs about 100 MB of memory to open. Measuring a very long clip can still take several GB, until jobs 03 and 04 replace the simple stages. [Results](results/13-safety.md).
- **`innards run` says what's wrong with a clip,** where it used to crash, search for minutes or make up an angle.
- **Evidence that would mislead is refused or left out:** the same clip twice (it took one clip from 90% to 99%), clips of two different machines (they got 95% and 98% on gears that fitted neither), and the sound of a crank rocked back and forth (it could pull the odds off the true gears). All synthetic.
- **A results folder holds one run only.** A second machine's run could show the first one's twin.
- **A film that the phone stored on its side is read upright.** Before, a click on the crank would have pointed somewhere else and the clip would have been refused.
- **The answer is now the likeliest group of gear trains.** Before, one train at 30% beat four at 15% that nobody can tell apart. On 200 synthetic clips that changed 10 verdicts: 6 for the better and 4 for the worse.
- **Sound from newer iPhones is read,** tried on made-up files only. They save a second track that only Apple can read, and it can come first.
- **Two faults in the viewer:** you couldn't skip through a clip, and a twin with one gear inside another got stuck.
- **The benchmark can't score old clips as new ones.** You can delete the 187 MB of older clips in `data/bench/`.
- **What a machine can be described as:** belts that slip, cross or have any size, both ways a four-bar goes together, and tones for gears in front of a linkage. Jobs 03, 05 and 08 build on it.
- **The research check:** 41 of 45 claims from sources held, and nothing breaks the design. The wrong numbers are corrected in [RESEARCH.md](../RESEARCH.md).

- **The first scorecard,** by an agent that wrote none of the code, is [below](#scorecard). It found a real security hole, now closed: `innards view` could run a program called `npm` that someone had put in a folder of clips. Text in `clip.json` could also send commands to your terminal. Both have tests that failed first.
- **A clip without sound no longer counts against the true gears.** Beside a good clip, it took the right answer from 100% to under 1% (synthetic).
- **The speed check can't pass by accident any more.** It said nothing was wrong when it had compared nothing. Job 12 (speed) has its [design](notes/12-speed.md).

**Scores before and after:** no change, because the pipeline still uses the simple version of every stage. It now has a firmer baseline: the true gear train was on top in 171 of 200 whole clips (synthetic), or 169 before the likeliest group became the answer. It got 90 of 92 single pairs right, and 81 of 108 two-stage trains, so those are the gap to 95%. In 14 of the 27 it missed, the second pair could be heard clearly and it still answered with a single pair.

**What failed**
- **06, the new odds, didn't make it.** They won on made-up measurements and lost on whole clips: 77 of 100 right against 85 for the simple version (synthetic). They had been tuned on made-up measurements only. The simple version stays, and 06 gets a third round, tuned on whole clips, once 02 and 03 have made those clips realistic. [Results](results/06-probabilities.md).
- **Job 06 broke a rule.** It ran a long test without the heavy-job lock and slowed another project's job. No numbers changed, and the rules now say that splitting a run doesn't get around the lock.

**When a job may start:** with 4 GB of memory free, and at most two at once. Warren said on December 25 that the CPU may be busy.

**Most jobs run as helpers inside the lead session,** each in its own worktree, because the app only lets me start sessions on a turn Warren begins. Job 05 is a session of its own. For 40 minutes a helper built the same search beside it, because I thought the session hadn't started. The helper has stopped, its measurements went to the session, and its branch `job/05-search` won't be merged.

## Waiting on Warren

- **Do these sound like gears?** Nobody has listened to the made-up sounds yet. There are 14 short files in `data/acoustics/wav/`. Start with `ordinary-machine-quiet-room.wav`, and say what sounds wrong.
- **Which phone do you have?** Its camera app may filter out the tones this depends on.
- **Film one machine when you can.** [FILMING.md](../FILMING.md) says how, and takes about 20 minutes. Start with something that has hidden gears. A bike can be filmed too, but innards doesn't know chains until job 05 is done, and would make up hidden gears for it. Not an egg beater: no single camera angle shows both ends.

## For the lead

- **After job 05 merges:** make `simple/weigh.py` use its odds of a ratio, or job 03's honest errors would rule out the true gears.
- **After job 03 merges:** let `measure.py` accept an output that slides.
- **After job 03 merges:** switch `stages.py` to job 01's generator, not before. The simple tracker loses parts when a hand passes in front of them.
- **After job 04 merges:** add `rhythms` to `Evidence`, for its odds on the hidden wheel. `weigh` has to use them, or no clip can ever break a tie. Do that only if its unseen clips show those odds can be trusted. How to do it is in [job 06's third round](06-probabilities.md): silence counts once per machine, not once per wheel or per clip.
- **Before job 03's tracker goes into service:** move the clicks of the simple clips by a few pixels, as job 01 does, and score again. They're exact today, so the distance between the wheels gives the teeth away (synthetic). Nothing reads that distance yet, but job 03 will.
- **When job 05 reports:** decide whether to look for wheels of 5 to 7 and 81 to 120 teeth. Today it's often sure and wrong about both ([numbers](../STATUS.md)). The small ones should cost little.
- **Job 06, third round:** "none of these" has to win on machines the search can't list. `benchmarks/attacks.py unknown` measures that.
- **After jobs 04 and 05 merge:** add a linter and a check that runs on every push. Not before, because it touches their files.
- **Job 02's traps** (`benchmarks/acoustics.py traps`) belong in job 04's review, job 06's third round and job 11's harder levels. The ordinary sound is too close to the simple one to show a difference.
- **Job 06, third round:** after 02 and 03 are in service. Its brief says how. Keep `simple/weigh.py` as it is until then, including its "none of these" number: refitting that took whole clips from 85 to 71 of 100 (synthetic).
- **`simple/track.py`, line 105:** job 06 suggests `drift=np.radians(0.03)`. **Don't do it on its own.** The ratio's stated error is 18 times too wide (synthetic), but that is all that keeps play between the gears from ruling out the true answer. Job 05 has to allow for play first, and then job 03's honest error can go in.

## Start gate

- [x] The research checker has finished, and its result is in [RESEARCH.md](../RESEARCH.md)
- [x] No other session is working in this folder
- [x] `main` is clean and pushed

## Running

| Job | Where | Files it owns |
|---|---|---|
| 04 Audio, started 2:45am | branch `job/04-audio` | `src/innards/audio/`, `tests/test_audio.py`, `benchmarks/audio.py` |
| 05 Search, started 5:50pm | session "Innards 05: Search", branch `claude/job-05-search-8022a9` | `src/innards/search/`, `tests/test_search.py`, `benchmarks/search.py` |

**04:** two reviews each found faults that would have spoiled a freeze. The fixes are in, and it's finishing its last check. Next: the same reviewer reads the change since `882b44f`, it freezes, and it reads its held-out seeds once. None has been read yet.

## Next, in order

| # | Job | Why it matters | Files | Done when | State |
|---|---|---|---|---|---|
| 1 | ~~[01 Generator](01-generator.md)~~ | Every score rests on these clips | `src/innards/generator/`, its test and benchmark | In the job file | **Done**, [results](results/01-generator.md) |
| 2 | [06 Probabilities](06-probabilities.md) | Trust. Clip 2011 got 91% odds on a wrong answer | `src/innards/belief/`, its test and benchmark | In the job file | Two rounds done, **not merged**, [results](results/06-probabilities.md). Third round after 02 and 03 |
| 3 | [04 Audio](04-audio.md) | Only the hidden shaft's own rhythm breaks most ties | `src/innards/audio/`, its test and benchmark | In the job file | **Running** |
| 4 | ~~[02 Sound](02-sound.md)~~ | Kind synthetic sound would make every score meaningless | `src/innards/acoustics/`, its test and benchmark | In the job file | **Done**, [results](results/02-sound.md) |
| 5 | [03 Video](03-video.md) | Real clips are tilted and shaky. Also most of the running time | `src/innards/video/`, its test and benchmark | In the job file | Ready, with a [design](notes/03-video.md) |
| 6 | [05 Search](05-search.md) | Finds only four layouts today | `src/innards/search/`, its test and benchmark | In the job file | Ready, with a [design](notes/05-search.md). Its play allowance goes in before 03's tracker |
| 7 | [08 Twin](08-twin.md) | The twin gets the ratio right and little else | `src/innards/twin/`, its test and benchmark | In the job file | Ready, with a [design](notes/08-twin.md) |
| 8 | [09 Viewer](09-viewer.md) | What people see first | `viewer/` | In the job file, at 60 fps | Ready, with a [design](notes/09-viewer.md) |
| 9 | [07 Next clip](07-next-clip.md) | The part nobody else has done | `src/innards/nextclip/`, its test and benchmark | In the job file | Ready, with a [design](notes/07-next-clip.md). After 03, 04 and 05 |
| 10 | [10 Red team](10-red-team.md), then fix what it finds | Finds what would embarrass the write-up | `tests/test_attacks.py`, `benchmarks/attacks.py` | Every real problem has a failing test, then a passing one | Ready, with a [design](notes/10-red-team.md). After 1 to 9 and 11 |
| 11 | [11 Benchmark](11-benchmark.md) (milestone 2) | One command that says how good this is | `benchmarks/score.py`, its test, `docs/BENCHMARK.md` | Hundreds of machines over five levels, one command, and a block of seeds nobody has tuned on | Ready, with a [design](notes/11-benchmark.md). After 03 and 05 |
| 12 | [12 Speed](12-speed.md) | Half of today's time per clip | `src/innards/pipeline.py`, `src/innards/cache.py`, `benchmarks/speed.py` | CPU time per clip halved, and `--compare` finds the answers identical | Ready, with a [design](notes/12-speed.md). After 03, 04 and 05, which replace the slow parts |
| 13 | ~~[13 Safety](13-safety.md)~~ | A phone clip is an untrusted file | `src/innards/media.py`, `mp4.py`, `clip.py`, `cli.py`, `tests/test_safety.py` | Limits, each with a test that attacks it | **Done**, [results](results/13-safety.md) |
| 14 | [14 Real clips](14-real-clips.md) | Nothing has met a real machine yet | `src/innards/intake.py`, its test, `docs/FILMING.md` | A drop folder, phone formats, changing frame rates, clear errors, and a one-page filming guide for a bike and a hand-cranked gearbox | Ready, with a [design](notes/14-real-clips.md) |
| 15 | [15 Belts](15-belts.md) | No tone to count, and easy to mistake for gears | `benchmarks/belts.py`, its test, and the stages, for belts only | In the job file | Ready, with a [design](notes/15-to-17.md), after 11 |
| 16 | [16 Planetary sets](16-planetary.md) | The strongest tone gives the wrong count for 72% of them (our calculation) | `benchmarks/planetary.py`, its test, and the stages, for these only | In the job file | Ready, with a [design](notes/15-to-17.md), after 15 |
| 17 | [17 Linkages](17-linkages.md) | The kickoff wants a real one | `benchmarks/linkages.py`, its test, and the stages, for these only | In the job file | Ready, with a [design](notes/15-to-17.md), after 16 |

## Targets

All measured on synthetic clips until there is a real one.

| Target | Now (synthetic) | How it's measured |
|---|---|---|
| True gear train in the top group on 200 new clips, at least 95% | 171 of 200 on `main`: 90 of 92 single pairs, 81 of 108 two-stage trains. 8 of the 29 misses don't hold enough sound to tell, so 95% needs nearly all the others | `benchmarks/score.py` on seeds nobody has used |
| When it says 90%, right 85 to 95% of the time | On `main`, claims of 85 to 95% were right 15 times in 24, and claims above that 131 times in 134. Same 200 clips | `benchmarks/belief.py check`, which is only on job 06's branch until its third round |
| A typical clip in half today's time | Baseline over 8 clips: 5.8 s of CPU time at p50 and 7.1 s at p95 (8.5 and 10.8 s of waiting). Tracking is over 80% of it. So the goal is 2.9 and 3.6 s of CPU time | `benchmarks/speed.py` |
| Viewer at 60 fps | Not measured | Job 09 |

**Seeds already used:** 0 to 11 and 100 to 113 for tuning. 1000 to 1019 and 2000 to 2023 for reporting, so they're no longer unseen. Each job reports on its own block, `NN100` to `NN999`: job 06 has read all of 6100 to 6999 and reports its third round on 60100 to 60999, and job 01 has used 1100 to 1499. **90000 to 99999 is kept for the final score. Nobody may run it before then.**

## Scorecard

Scored on December 25, 2026 by an agent that wrote none of the code. The target is 9. Every number behind it is synthetic. The next score comes after jobs 03, 04 and 05 land.

| Category | Before | Now | What holds it back most | Command that proves it |
|---|---|---|---|---|
| Speed | none | 3 | No target is met, and the tracker reads each film three times. Jobs 03, 09 and 12 | `benchmarks/speed.py` |
| Correctness | none | 4 | 171 of 200 where 190 are needed, and claims of 85 to 95% were right 15 times in 24. No real clip yet. Jobs 03 to 06 and 11 | `benchmarks/score.py --clips 200 --seed 6800` |
| Security | none | 6 | The two holes above, closed since this score, and no memory limit on long clips. Jobs 03 and 04 | `python -m pytest tests/test_safety.py` |
| Reliability | none | 5 | A run saves nothing until every clip is measured, so stopping it loses them all. Job 12 | Stop `innards run` during its second clip and start it again |
| Code quality | none | 6 | No linter, no check on every push, and no tests for the viewer. The lead and job 09 | `git ls-files viewer .github` |
| Usability | none | 6 | The README never said how to run your own clips or see the result, fixed since this score | Follow the README on a new computer |
