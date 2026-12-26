# 11 Benchmark: design

Written before the job by a helper that only read. Treat it as a starting point: change what turns out wrong, and say so in your results.

**Decisions from the lead**
- **Done by the lead:** `random_case` takes `action` and `take`. `observe` is in `measure.py` and `infer` in `inference.py`, so a change to what a run writes, or to how the odds are kept, doesn't make evidence old. The answer is now the likeliest group, in `Posterior.best`, in the report and in `score.py`.
- **The target needs its own run.** It's about 200 clips like today's, and the default run has only 40 of those. Add a way to ask for 200 machines at level 0 alone, and say on the page which run the target was checked with.
- **The 95% target is met at 190 of 200 or more,** as Warren wrote it. Print the interval beside it, and that a true 95% only gets there 58% of the time.
- **"None of these":** in the top group, always a miss, as section 3 says. For the odds, it's a claim like any other, and right when the true machine isn't in the space that was searched. Print how many of the claims near 90% were of this kind.
- **Reporting seeds wear out.** Print how many different versions have been scored on the block, counted from the saved answers. Jobs that are still changing things use `--tune`.
- **The 171 of 200 in the queue** came from `belief.py`. `score.py` now goes by the same rule, and agrees on all 200 clips.
- **Groups come from the stage being scored.** Regroup them by ratio and tones as section 3 says, and print a warning when a stage put trains together that differ in those.
- **Start after jobs 03 and 05 are in service.** Before that, levels 1 to 5 would mostly be refusals.

Nothing was run. Lines are `main` at `b484a15`.

## 1. One run: 220 clips

- **Level 0, today's mix:** 40 machines, one clip each, always from `simple.generate.make_clip` (it can't repeat a machine).
- **Levels 1 and 2:** 20 machines each, three clips each, from `generator.make_clip`. Answer on the first, first two, and all three.
- **Levels 3 to 5:** the same, one clip each.
- **Seeds:** machine i has seed start+i at every level. Start is 11100, or 0 with `--tune`, or `--seed`.
- **Actions:** steady, slow, steady. `random_case` picks its own, and `simple/search.py:42` refuses 40% of those.
- **One machine's clips share** `machine_seed`, `unevenness`, `echo_s`, `readout_s`, `suppression_db` and `bitrate`. Redraw the rest.
- **For `make_clip`:** `machine_seed=1000*seed+100*level`, and `seed` adds `10*clip`. Level 0 keeps today's.
- **Steps:** list what's missing, take the lock if that's over 2 minutes, hand out one clip at a time, print from disk once every answer exists.

**Minutes with two processes** (double it for one): 22 for 200 level 0 clips, by job 06's file times. Estimates: 40 for the default, 20 after a new tracker, 3 after a new `weigh`.

**Smaller:** `--machines 10` takes the first half of each level's seeds. Choose the size before looking.

## 2. Files in `data/bench/`

- **`<film>/L2-11104-1/`** (level 0: `11104/`): the clip and `truth.json`. Its label covers the recipe, `make_clip`, `random_case` and `synthesize`, or for level 0 the simple `make_clip`, `one_mesh` and `two_mesh`.
- **In it, `evidence-<label>.json`** as today, or `refused-<label>.json` with `kind` and `message`. Covers `observe`, `track`, `listen`, `measure_dynamics`.
- **`answers/<label>/L2-11104-x3.json`:** `level`, `seed`, `clips`, `outcome`, `message`, `posterior`, `listed`, `seconds`. Covers both labels above, `infer`, `candidates`, `weigh`.
- **`answers/<label>/about.json`:** the labels, stage names, commit and package versions.

- **Save answers, not marks.** Work out marks when printing, so a changed formula makes nothing stale.
- **Killed:** `_put` everything. Unreadable JSON counts as missing. Look up planned names, so nothing counts twice.
- **Two runs at once** repeat work at worst: half-made files carry the process id.
- **Edits mid-run:** a worker whose labels differ from the parent's stops.
- **Never save** `LOCKED`, `OSError` or `MemoryError`. Retry next run.
- Drop `--fresh`: it changes evidence under answers.

## 3. Numbers

Regroup hypotheses by (their group, ratio, tones), or one giant group would always win. The top group has the largest total, c.

- **In the top group:** the truth is in it (any idler size), and c ≥ `none_of_these`. Beside it, stand-ins: its ratio and tones without its counts.
- **Exactly right:** the group's first train has every kind and count. Beside it, the same ignoring idler sizes.
- **Log score:** mean of −ln max(P, 1e-6), P the true train's odds summed over idler sizes.
- **Near 90%:** right ÷ claims, for 85% ≤ c < 95%.

Compare trains from crank to output. Belts and friction wheels match within 1% of the ratio (guess). Linkages wait for job 17.

- **Refusal** (`ClipError` or no hypotheses): a miss, log score 13.8, the worst there is.
- **Crash** (anything else): the same, listed separately.
- **"None of these" on top:** a miss even when true, or a search could gain by listing less.
- **Truth not listed:** a miss, 13.8. Print how often it said "none".
- **Unlisted idler size:** wrong only for "exactly right".

So refusing can't raise the first three numbers. It can raise the near-90% rate, so print its claim count.

**Intervals:** [`binomtest(k, n).proportion_ci()`](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats._result_classes.BinomTestResult.proportion_ci.html), exact by default, which [never covers less than it says](https://en.wikipedia.org/wiki/Binomial_proportion_confidence_interval). 20 of 20 gives 83 to 100%. Never pool one machine's one-, two- and three-clip answers. Log score: 2,000 bootstrap draws over machines, fixed seed.

**Confident mistakes:** the ten misses with the highest c.

## 4. "When it says 90%"

Pool levels, not clip counts.

- Interval all below 85%: "too sure". All above 95%: "too careful".
- Otherwise, under 140 claims: "not settled, k of n", and how many more it needs.
- From 140: "met" if the rate is 85 to 95%, else "missed".

At 140, a true 90% passes 97% of the time, a true 80% 8%. On `main` 12% of clips land in the band (synthetic), so 140 takes about 1,170 clips, 2.2 hours.

Job 06's answers already read "too sure": 15 of 24, at most 81% (synthetic).

## 5. Final seeds

- `film` refuses seeds from 90000 without `final=True`. That covers `speed.py`, not `generator.py`.
- The first `--final` only adds a row to `docs/BENCHMARK.md` (date, commit, label, seeds) and stops. The next runs only on a clean `main` with that row committed.
- Each use takes the next 1,000 seeds, so a second one shows and is still unseen. The same label resumes or reprints. Saved answers without a row stop it.

## 6. Two versions

`--against <label>` pairs answers on identical clips, and refuses if the film labels differ. With b right only before and c only now, p = `binomtest(b, b+c).pvalue`, [McNemar's exact test](https://en.wikipedia.org/wiki/McNemar%27s_test). It's real if p < 0.05 on one number fixed now: top group, one clip each, all levels. 6 to 0 is the least that passes. Job 06's 12 to 4 gives 0.08, "can't tell" (synthetic).

## 7. First tests

1. A family of 73 at 60% beats a single train at 5%.
2. One giant group doesn't make the truth right.
3. Planetary sets, clutches and linkages don't crash.
4. Refusing raises none of the first three numbers.
5. A `ClipError` is saved and the run goes on. `LOCKED` isn't.
6. Each label asks for exactly its functions.
7. Killed at five points, the table is identical.
8. A finished run never takes the lock.
9. One machine's clips share teeth and room.
10. Every verdict of section 4.
11. Seed 90000 is refused, and `--final` needs its row.
12. `--against` refuses different clips.

## 8. Bugs, gaps, shared changes

**Bugs**
- **`posterior.py:36`, `score.py:115`, `:123`:** "top group" is the group of the likeliest single train, not the likeliest group. Users see the same (`cli.py:108`, `simple/twin.py:18`). At least 7 of job 06's 200 clips (synthetic) could change. Make `best` the first train of the largest group.
- **`QUEUE.md:84`:** `belief.py` made the 171 of 200, by largest total and with `KEEP` at 100,000 (`simple/weigh.py:14` has 200). `score.py` may disagree.
- **`score.py:62`, `:113`** crash on anything without `teeth_a`.
- **`score.py:138`, `:139`:** waits for the lock with nothing to do, and one refused clip loses the table.
- **`RULES.md:18`:** without `PYTHONPATH=src`, a worktree scores `main`'s code. Stop unless `replicore` is this checkout's.

**For the lead**
- `cases.py:23`: `random_case(seed, level, action=None, take=0)`, with `spawn(2+take)` and filming stream `1+take`. Draw the action before overriding it, to keep old seeds.
- `pipeline.py:50`: move the missing-part check into `observe`, or slides that `run` refuses get scored.
- Move `observe` and `infer` to their own file, or viewer changes in `pipeline.py` make all evidence stale.
- `QUEUE.md:84`: is 190 of 200 enough? A true 95% gets there 58% of the time.
- `SPEC.md:143`, `STATUS.md:79`: new command.

**Gaps**
- `version.py` misses data files, so keep fitted numbers in `.py`.
- Until job 03, levels 1 to 5 are mostly refusals (guess).
- Other jobs import `film`, `measured`, `BENCH`, `ROUND`, `random_mechanism`.

**Left out:** cleaning up, sharing clips across worktrees.
