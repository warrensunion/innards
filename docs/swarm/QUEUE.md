# Queue

Kept by the lead session. At most two jobs run at once. A job starts only with 4 GB free under the Windows commit limit. The CPU may be busy: Warren said so on December 25. Most jobs run as helpers inside the lead session, each in its own worktree.

**This project stops when the week's plan reaches 85% used.** Warren said so on December 26. That counts all projects together, and it covers running jobs as well as new ones: they commit what they have on their own branches and stop. **It got there at 3:31am on December 26, so everything is stopped.** The week resets on December 30 at 7am Pacific. Start again from [Where to pick up](#where-to-pick-up).

## While you were away

From 4:25pm on December 24 to 3:35am on December 26.

**See it:** `.venv\Scripts\replicore demo` films a synthetic box, names its hidden gears and opens the twin. `.venv\Scripts\python benchmarks\generator.py sheet` draws 20 of the new machines. What's new is in [STATUS.md](../STATUS.md).

**Landed**
- **A better listening stage** ([04](results/04-audio.md)). It finds how late the sound is, so late sound no longer spoils the tones. Its odds on hidden wheels stay out: they're sometimes very sure and wrong.
- **A new name.** The project is RepliCore, and the command is `replicore`. Twins saved before December 25 don't open, so run `replicore demo` again.
- **Synthetic clips and sound for every kind of machine** ([01](results/01-generator.md), [02](results/02-sound.md)). They go into use with job 03's tracker.
- **Limits on clips and the viewer** ([13](results/13-safety.md)), and a clear message for a clip it can't use.
- **Fixes from the [first scorecard](#scorecard).** Two security holes are closed: `replicore view` could run a program planted in a folder of clips, and a clip's text could send commands to your terminal.
- **A clip without sound** no longer takes the right answer from 100% to under 1% (synthetic).
- **Our heavy jobs keep their place in line.** Before, another project's jobs always went first, and ours once waited 85 minutes.

**Scores before and after (synthetic):** with the new listening stage the true gear train is on top in 86 of 100 practice clips, up from 82. The last full count, before it, was 171 of 200. The target is 190.

**What failed**
- **Job 06's new odds** won on made-up measurements and lost on whole clips, 77 of 100 against 85 (synthetic). They stay out until a third round ([06](results/06-probabilities.md)).
- **Machines it can't list:** it's often sure and wrong about them ([numbers](../STATUS.md#how-good-it-is)). Jobs 05 and 06 work on that.
- **Job 05's new search isn't in use yet.** On machines nobody had tested, it lists the true teeth for all 259 with one or two pairs, but only 20 of 33 with three pairs (synthetic). On filmed clips it's still behind today's search, 54 of 60 against 57.
- **Two slips in how the work was run:** job 06 ran a long test without the shared lock, and for 40 minutes two agents built job 05. No results were harmed.

## Waiting on Warren

- **May the lead archive job 05's session?** The project folder can't be renamed to RepliCore while that session is open inside it. Job 05 is finished, so nothing gets interrupted. Its commits stay, and its data is copied to `data/job-05-kept`.
- **Do these sound like gears?** Nobody has listened to the made-up sounds yet. There are 14 short files in `data/acoustics/wav/`. Start with `ordinary-machine-quiet-room.wav`, and say what sounds wrong.
- **Which phone do you have?** Its camera app may filter out the tones this depends on.
- **Film one machine when you can.** [FILMING.md](../FILMING.md) says how, and takes about 20 minutes. Start with something that has hidden gears. A bike can be filmed too, but RepliCore doesn't know chains until job 05 is done, and would make up hidden gears for it. Not an egg beater: no single camera angle shows both ends.
- **Disk space, if you want it:** the 69 folders in `data/bench/` whose names are just five digits, such as `00000`, are old clips that nothing uses any more, 187 MB in all. You can delete those. Keep the two with longer names.

## For the lead

- **Finish the new name, first of all.** Warren wants it everywhere, folders included. In this order:
  1. Job 04's final test is over, so nothing of the lead's runs in the folder any more.
  2. Archive job 05's session, once Warren says yes. It's finished, and its data was copied to `data/job-05-kept` at 3:31am. Archiving also deletes its worktree, but not its branch.
  3. The lead moves its session to `C:\Users\warre\Projects`, and checks that no program runs from the project folder.
  4. Rename the folder to `C:\Users\warre\Projects\RepliCore`. Then run `git worktree repair` with every worktree's new path, and reinstall into `.venv` (`pip install --no-deps -e .`, and `pip` and `pytest` again, because their launchers hold the old path).
  5. Change the path in RULES.md. Copy the lead's memory folder in `.claude/projects` to the new path's folder.
  6. Convert the branches: merge `1dca705` into the branch, run `data\work\rename.py <its worktree>`, commit, then merge `main`. Job 04 is merged. 05 merges cleanly, and 06 has one conflict in its results page.
  7. Remove worktrees whose work is on `main`, after looking inside. Rename the package folders in the saved snapshots that are left.
  8. The lead moves into the new folder.
- **After job 05 merges:** make `simple/weigh.py` use its odds of a ratio, or job 03's honest errors would rule out the true gears.
- **After job 03 merges:** let `measure.py` accept an output that slides.
- **After job 03 merges:** switch `stages.py` to job 01's generator, not before. The simple tracker loses parts when a hand passes in front of them.
- **Job 04's hidden-wheel odds stay out of `Evidence`.** On unseen machines they broke 197 ties rightly and 10 wrongly out of 600, once at 60,000 to 1 (synthetic). Before anyone uses them: find out why, starting with that machine (seed 4235, now spent), and test on seeds from 4400 up. How `weigh` would use them is in [job 06's third round](06-probabilities.md): silence counts once per machine, not once per wheel or per clip.
- **Job 04 made 2 of 60 clips worse** (4131 and 4148, synthetic), though it found the delay in both. Find out why on tuning clips.
- **Before job 03's tracker goes into service:** move the clicks of the simple clips by a few pixels, as job 01 does, and score again. They're exact today, so the distance between the wheels gives the teeth away (synthetic). Nothing reads that distance yet, but job 03 will.
- **Wheels of 5 to 7 teeth go in with job 05, and 81 to 120 stay off.** The large ones cost 3 of 56 ordinary machines the top spot and take 1.8 times as long (synthetic). `Space(most=120)` switches them on. Decide again once clips of real gearboxes show how common they are.
- **Job 06, third round:** "none of these" has to win on machines the search can't list. `benchmarks/attacks.py unknown` measures that.
- **After jobs 04 and 05 merge:** add a linter and a check that runs on every push. Not before, because it touches their files.
- **Job 02's traps** (`benchmarks/acoustics.py traps`): job 04 solved late sound, 5 of 20 to 18 (synthetic). A gear off centre (2 to 4 of 20), every other tooth strong (6, and 9 wrong at 90% or more) and two contacts per tooth (7) are still open. They're for job 06's third round, and then job 11's harder levels.
- **Job 06, third round:** after 02 and 03 are in service. Its brief says how. Until then only the shaft-rhythm fix may change `simple/weigh.py`. Keep its "none of these" number: refitting that took whole clips from 85 to 71 of 100 (synthetic).
- **`simple/track.py`, line 105:** job 06 suggests `drift=np.radians(0.03)`. **Don't do it on its own.** The ratio's stated error is 18 times too wide (synthetic), but that is all that keeps play between the gears from ruling out the true answer. Job 05 has to allow for play first, and then job 03's honest error can go in.

## Start gate

- [x] The research checker has finished, and its result is in [RESEARCH.md](../RESEARCH.md)
- [x] No other session is working in this folder
- [x] `main` is clean and pushed

## Running

Nothing.

## Where to pick up

1. **Job 05 (search)** is finished on `claude/job-05-search-8022a9`, commit `78632b3`: reviewed, frozen at `4e5542e`, and tested once on seeds 5100 to 5224. 5225 to 5999 are unread. Convert the branch to the new name, run all tests, and merge the package **without switching it on**. Its page has the lines for `stages.py`, `simple/weigh.py`, `posterior.py` and `pipeline.py`. With those lines three tests in `test_simple.py` fail, and nobody but job 05 has looked into why. Switch it on when it's at least as good as the simple search on whole clips: 54 of 60 against 57 so far (synthetic).
2. **The odds take a hidden shaft's rhythm for teeth**, on `fix/shaft-rhythm-weigh`. The change is written and has tests. With the simple search it changes no answer on 100 clips (synthetic). Whether it helps job 05's search is half measured. Its page, `docs/swarm/results/shaft-rhythm.md` on that branch, says what's left. Then somebody who didn't write it reviews it. If it doesn't help either search, drop it.
3. Then the table below, from job 03.

## Next, in order

| # | Job | Why it matters | Files | Done when | State |
|---|---|---|---|---|---|
| 1 | ~~[01 Generator](01-generator.md)~~ | Every score rests on these clips | `src/replicore/generator/`, its test and benchmark | In the job file | **Done**, [results](results/01-generator.md) |
| 2 | [06 Probabilities](06-probabilities.md) | Trust. Clip 2011 got 91% odds on a wrong answer | `src/replicore/belief/`, its test and benchmark | In the job file | Two rounds done, **not merged**, [results](results/06-probabilities.md). Third round after 02 and 03 |
| 3 | ~~[04 Audio](04-audio.md)~~ | Late sound spoiled the tones | `src/replicore/audio/`, its test and benchmark | In the job file | **Merged**, [results](results/04-audio.md) |
| 4 | ~~[02 Sound](02-sound.md)~~ | Kind synthetic sound would make every score meaningless | `src/replicore/acoustics/`, its test and benchmark | In the job file | **Done**, [results](results/02-sound.md) |
| 5 | [03 Video](03-video.md) | Real clips are tilted and shaky. Also most of the running time | `src/replicore/video/`, its test and benchmark | In the job file | Ready, with a [design](notes/03-video.md) |
| 6 | [05 Search](05-search.md) | Finds only four layouts today | `src/replicore/search/`, its test and benchmark | In the job file | Finished, **not merged yet**. Its play allowance goes in before 03's tracker |
| 7 | [08 Twin](08-twin.md) | The twin gets the ratio right and little else | `src/replicore/twin/`, its test and benchmark | In the job file | Ready, with a [design](notes/08-twin.md) |
| 8 | [09 Viewer](09-viewer.md) | What people see first | `viewer/` | In the job file, at 60 fps | Ready, with a [design](notes/09-viewer.md) |
| 9 | [07 Next clip](07-next-clip.md) | The part nobody else has done | `src/replicore/nextclip/`, its test and benchmark | In the job file | Ready, with a [design](notes/07-next-clip.md). After 03, 04 and 05 |
| 10 | [10 Red team](10-red-team.md), then fix what it finds | Finds what would embarrass the write-up | `tests/test_attacks.py`, `benchmarks/attacks.py` | Every real problem has a failing test, then a passing one | Ready, with a [design](notes/10-red-team.md). After 1 to 9 and 11 |
| 11 | [11 Benchmark](11-benchmark.md) (milestone 2) | One command that says how good this is | `benchmarks/score.py`, its test, `docs/BENCHMARK.md` | Hundreds of machines over five levels, one command, and a block of seeds nobody has tuned on | Ready, with a [design](notes/11-benchmark.md). After 03 and 05 |
| 12 | [12 Speed](12-speed.md) | Half of today's time per clip | `src/replicore/pipeline.py`, `src/replicore/cache.py`, `benchmarks/speed.py` | CPU time per clip halved, and `--compare` finds the answers identical | Ready, with a [design](notes/12-speed.md). After 03, 04 and 05, which replace the slow parts |
| 13 | ~~[13 Safety](13-safety.md)~~ | A phone clip is an untrusted file | `src/replicore/media.py`, `mp4.py`, `clip.py`, `cli.py`, `tests/test_safety.py` | Limits, each with a test that attacks it | **Done**, [results](results/13-safety.md) |
| 14 | [14 Real clips](14-real-clips.md) | Nothing has met a real machine yet | `src/replicore/intake.py`, its test, `docs/FILMING.md` | A drop folder, phone formats, changing frame rates, clear errors, and a one-page filming guide for a bike and a hand-cranked gearbox | Ready, with a [design](notes/14-real-clips.md) |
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

**Seeds already used:** 0 to 11 and 100 to 113 for tuning. 1000 to 1019 and 2000 to 2023 for reporting, so they're no longer unseen. Each job reports on its own block, `NN100` to `NN999`: job 06 has read all of 6100 to 6999 and reports its third round on 60100 to 60999, job 01 has used 1100 to 1499, and job 05 has read 5100 to 5224. **90000 to 99999 is kept for the final score. Nobody may run it before then.**

## Scorecard

Scored on December 25, 2026 by an agent that wrote none of the code. The target is 9. Every number behind it is synthetic. The next score comes after jobs 03, 04 and 05 land.

| Category | Before | Now | What holds it back most | Command that proves it |
|---|---|---|---|---|
| Speed | none | 3 | No target is met, and the tracker reads each film three times. Jobs 03, 09 and 12 | `benchmarks/speed.py` |
| Correctness | none | 4 | 171 of 200 where 190 are needed, and claims of 85 to 95% were right 15 times in 24. No real clip yet. Jobs 03 to 06 and 11 | `benchmarks/score.py --clips 200 --seed 6800` |
| Security | none | 6 | The two holes above, closed since this score, and no memory limit on long clips. Jobs 03 and 04 | `python -m pytest tests/test_safety.py` |
| Reliability | none | 5 | A run saves nothing until every clip is measured, so stopping it loses them all. Job 12 | Stop `replicore run` during its second clip and start it again |
| Code quality | none | 6 | No linter, no check on every push, and no tests for the viewer. The lead and job 09 | `git ls-files viewer .github` |
| Usability | none | 6 | The README never said how to run your own clips or see the result, fixed since this score | Follow the README on a new computer |
