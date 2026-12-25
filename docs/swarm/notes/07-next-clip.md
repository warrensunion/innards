# 07 Next clip: design

Written before the job by a helper that only read. Treat it as a starting point: change what turns out wrong, and say so in your results.

**Decisions from the lead**
- **Start after jobs 03, 04 and 05 are in service,** and only once the odds use the hidden wheel's rhythm (`rhythms`). Until then no clip can break a tie, and that's most of what this job is for.
- **Don't expect to beat the expert order.** In section 6's toy, advice took 4.21 clips and the expert's fixed order 4.34, against 5.17 at random (synthetic, made-up noise). If the real comparison comes out the same, say so plainly. A good fixed order that everybody can remember is a useful result too.
- **Report both** clips and minutes to reach 90%. The brief asks for clips, and the score is per minute, so a long clip can win one and lose the other.
- **Stopping:** `advise` returns a `Plan(list)`, defined in your folder, with `finish` (`"identified"`, `"tie"`, `"patience"` or None) and `sentence`. The lead writes them to `view.json`, the sentence as `why`, and prints it after a run.
- **The lead adds** `rhythms` to `Evidence` when job 04 lands, and `view` (usual, closer, side) to `Shot` and `ClipInfo` when you start.
- **The bar for "identified"** comes from the odds in service when you start, not from the 0.95 in section 4. Job 06's third round may change it.
- **Done on `main`:** a rocking clip's sound no longer counts towards the teeth, and the simple advice no longer asks for slow clips to break ties.

Lines are `main` at `c296847`. Every number is synthetic or calculated. "Toy" is my model with made-up noise.

**No clip can break a tie today:** `simple/weigh.py:28` scores trains with equal tones alike. `Evidence` needs a `rhythms` field for job 04's hidden-wheel odds, and `weigh` has to use it. Several clips must not each count a silent hidden shaft: see [job 06](../06-probabilities.md).

## 1. Menu

|Clip|The person reads|Narrows|Used today|
|---|---|---|---|
|steady|Film 20 seconds of turning the crank once a second, always the same way.|ratio, tones, ties|ratio, tones|
|long|Film 60 seconds of turning the crank once a second, always the same way.|same, ties most|same|
|slow|Film 40 seconds of turning the crank slowly, once every 3 seconds, always the same way.|same, less|same|
|closer|With the phone as close as both turning parts allow, film 20 seconds of cranking once a second.|tones in noise|`Shot` can't say it|
|rock|Film 15 seconds of turning the crank a whole turn forward, then back, 2 seconds each way.|play|no|
|coast|Start filming, spin the crank about twice a second, let go, and wait until it stops.|friction|twin only|
|hold|Hold the output still and film for 10 seconds while you gently rock the crank.|play|no|
|weight|Hang something you've weighed on a string round the crank's axle, measure the axle, and film until it lands.|inertia|no|
|angle|From one side, film 20 seconds of cranking once a second.|layout|no|

The last five say nothing about teeth; after job 05, rock and coast show clutches. Clip 1 is always steady (`search.py:43`). Halve the speed if the output passes 7 turns/s.

67% of two-stage trains tie, by 2.2 bits on average. Bits removed, by section 2's formula, from 48:16, 36:12 (has 2.8) / all ties:

|Teeth|slow|steady|long|
|---|---|---|---|
|like tuning clips|2.2/1.2|2.2/1.4|2.3/1.6|
|a third as uneven|0.2/0.1|0.4/0.2|1.7/0.6|

**Long, not slow, breaks ties.** Job 04's code (`33cc42e`) agreed on two tuning machines. On one, the truth led by 2.8 nats slow, 3.6 steady, 38.7 long. In 32% of ties nothing can be heard.

## 2. Fast model

One row per train, idler sizes merged, plus "none" (with `dropped`). T is crank turns. Play, friction and inertia are equal for all rows. Draw with the real error, judge with the claimed one.

- **Ratio:** normal, σ=E/(2πT), E=`combined_ratio`'s error×radians turned. The real one is 15 times smaller (job 06).
- **Tone:** L=level now+10·log10(T/T_now), +6 dB if closer (guess). Heard 0.05+0.9/(1+e^((L₀−L)/s)) of the time if the train has it, c if it has half or double, else 0.05.
- **Hidden wheel, b teeth:** x=κ·(knocks/b)·(unevenness/noise)², from job 04's `Rhythm`. Log odds have mean G=½b(1−1/g)(x−ln(1+x)) and variance 2G, where g is the factor b shares with its shaft-mate. Zero if g=1, if b divides the visible wheel, and in 30% of draws.

κ=0.65 (from one machine) breaks 37% of ties at 12 turns; job 04 saw 4 in 10.

**Repeats** share quirks, so the nth of a kind counts n/(1+nρ)−(n−1)/(1+(n−1)ρ).

**Fit** L₀, s, c, κ, ρ by maximum likelihood on 12 machines filmed whole (seeds 200–211; steady twice, slow, long, closer; an hour) and 60 with sound only (212–271).

**Too hopeful?** On seeds 272–299, bits gained÷promised must reach 0.7, or shrink promises by it. Even teeth must earn nothing.

## 3. Score

b is the belief, b′ the one after an imagined clip, at `weigh`'s 0.5.

- **Drop:** mean Σb′·log2(b′/b).
- **Cross:** mean Σb·log2(b/b′), b′ at least 1e-6. It [ranks clips as cross entropy does](https://ar5iv.labs.arxiv.org/html/1409.7552), which isn't zero for useless clips.

Divide by minutes filmed plus 1 (guess).

- **Groups:** sum over trains. Inseparable ones gain nothing.
- **None:** hears listed tones 5% of the time, an unexplained one 50% (guess). With the truth unlisted, cross never settles (same paper); section 4 stops it.
- **Confidently wrong:** plan with √b, renormalised (untried).

**Two ahead:** keep 200 rows. Draw 96 outcomes per clip; for 12, try each second clip with 48. Take the better of clip and pair, each per minute. The toy took 0.07 s on 30 rows; expect 1 s (guess).

In the toy, the scores tied and two ahead didn't help. Choose on tuning seeds.

## 4. Stopping

- **Identified:** a train (or "none") passes the bar after two or more clips, and led before the last. The bar is the lowest claim right 90% of the time in tuning. Until then 0.95: such claims were right 131 of 134 times, 85–95% ones 15 of 24.
- **Tie:** the family passes, no train does, and no pair of clips has a 5% chance (guess) to change that.
- **Out of patience:** 8 clips (brief).

After a 97% wrong start, 44% of toy answers were right with either score. Needing the same answer twice gave 55%, for one more clip.

## 5. Finishing sentences

- **Identified:** The hidden gears are {gears}. Answers this sure were right {p}% of the time on made-up clips.
- **Tie:** These {n} sets of gears look and sound the same from outside, and more clips are unlikely to help.
- **Patience:** After 8 clips I'm still not sure. My best guess is {gears}, at {p}%.

## 6. Comparison

Synthetic sound, real `listen` and `infer`, made-up tracking, like job 04's `quick`. The fast model would flatter us.

- **Run:** steady, infer, advise, film, repeat. Report clips to the bar (9 if never), minutes and share right.
- **Pairing:** a clip's kth filming has seed (machine, clip, k) in every method.
- **Expert order:** steady, long, closer, slow, long, closer, long, slow.
- **Size:** 600 toy machines took 4.34 clips in expert order, 4.21 with cross, 5.17 at random. The paired spread was 1.2, so half a clip needs 46 machines. 300 give ±0.14. **Expect to beat random, maybe not the expert.**
- **Cost:** 3.5 hours with two workers. Take the lock per 10 machines.
- **Seeds:** 7200–7499. Confidently wrong: 7500–7599, clip 1 from another train with that ratio.

## 7. Twenty whole runs

Seeds 7100–7113 at level 2, 7114–7119 at level 1, filmed as advised, promises saved first: 80 minutes, one worker (long clips take 750 MB).

It holds if gained÷promised is at least 0.7 with 1 in its interval, ratio error÷σ is 0.7–1.3 rms, and tones are heard as often as predicted. Twenty (±0.5 clips) can't show a win.

## 8. Tests, in order

1. Identical rows, rock, and ties without `rhythms` gain exactly 0.
2. Long beats slow on 48:16, 36:12.
3. Both scores match a sum by hand.
4. A pair that only pays together wins.
5. An empty posterior doesn't crash.
6. Each finish fires, after two to eight clips.
7. A wrong first clip gets overturned.
8. Same seed, same advice, under 5 s.

## 9. Bugs and shared changes

- **Bug, `simple/advise.py:25`:** keeps asking for slow clips to break ties, which `weigh` can't use.
- **Bug, `simple/listen.py:34`:** hears only a rocking crank's first stroke, yet `weigh.py:20` counts it fully. In 1 of 5 made-up machines the truth fell from 37% to 10%. Skip sound for `reverse`.
- **`shot.py:14`, `clip.py:41`, `evidence.py:74`:** add `view` (usual, closer, side).
- **`shot.py:56`:** a list can't say "stop". Add `class Plan(list)` with `finish` and `sentence`, for `pipeline.py:105`.
- **`cli.py:108`** never prints advice.
- **`simple/generate.py:57`:** pass on a `machine_seed`, or every clip has new teeth.
- **`QUEUE.md:70`:** also needs job 03.
- **`07-next-clip.md:12`** scores per minute, `:21` counts clips.

Left out: geometry, click counts.
