# 05 Search: design

Written before the job by a helper that only read. Treat it as a starting point: change what turns out wrong, and say so in your results.

**Decisions from the lead**
- **New on `main`:** `Candidate.log_tracks`. Set it when you've worked out how well a candidate fits the tracks, with play averaged over, and `weigh` uses it in place of its own comparison of ratios. It's the log density of the measured ratio, so it stays comparable with "none of these".
- **Belts:** one entry per layout, with sizes that give the fitted ratio, not one per pair of whole numbers. `Mesh` takes any size for a belt, `crossed`, and `slip`. Slip stays 0 until job 15.
- **Gears in front of a linkage** now have tones, so `mesh_orders` no longer raises. `speeds` still does, so use `steady`. Linkages still wait for job 17.
- **Order:** do section 6's first two measurements before writing the search. Play and clutches decide how the ratio is judged, and everything else rests on that.
- **Odds of a ratio:** export your chance of a ratio as a function of the evidence. When you land, the lead makes `simple/weigh.py` use it. Give the exact lines. Until then its own narrow error stays, and so does the simple tracker's drift.
- **What got left out:** `Found(list)` with `left_out` and `warnings` is fine. Define it in your own folder and give the lead the lines for `posterior.py` and `pipeline.py`. Count only what the evidence still allows: a linkage can't turn an output steadily, so its share must not set off the warning on every clip.
- **Kinds the twin can't build yet:** add a `layouts` argument. In service it lists only meshes until job 08 can build the rest. Test and score all of them.
- **Idlers:** one entry may stand for every size, because the size changes no ratio and no main tone. Give it the most likely size and the whole family's odds. Report two numbers, never just the second: every tooth count right, and right apart from the idler's size.
- **Stand-ins:** the "on the list" target counts a machine only when its own tooth counts are listed. Report what stand-ins would add beside it.
- **Clutches and belts** have no target in the brief. Report their scores without one.
- **Shares:** they're guesses, and the benchmark's machines were drawn from other shares. Never tune them to a score. Report both, as the brief says.
- **A muddle in the brief, now fixed:** scaling the tooth counts on a hidden shaft leaves every ratio and main tone alone, but the shaft's own rhythm can still give it away.

Counts are my arithmetic, times are guesses, lines are `main` at `a415547`.

## 1. Algorithm

r is output turns per crank turn.

**Pair table** `W[sign][a, b]`, 73×73: the prior of one toothed pair, summed over kinds. An idler is a kind of pair (sign +).

**Family:** the outer gears, a on the crank and d on the output, plus u=b/c for each hidden shaft. 3,459 reduced fractions fit 8–80 teeth.

Build in this order (families, then those left at ±0.1% of r):

1. One pair: 5,329→3.
2. Two pairs (a,u,d), by binary search for u=a/(r·d): 18 million→10,000, or 100,000 at ±1%.
3. Planetary, six seats, alone or with one pair: 710,000→40,000.
4. Clutch after 1 or 3: doubles them.
5. Three pairs (a,u₁,u₂,f): 30 million left.
6. Belt or friction wheel, with up to two pairs: 510,000, because r is free.

List a belt with the closest whole sizes up to 999 and the prior chance of a ratio in a window √(2π)·σ wide.

**Tone score** S per clip: half the sum over an order's first 12 lines, at least −3. A line louder than 95% of comparable places adds ln(0.6/0.05), any other ln(0.4/0.95); 0.6 is a guess. Compare a, d and f with other whole orders. A lost tone costs 3 at most, an extra one nothing. Keep S out of `log_prior`, or sound counts twice.

**Planetary tones:** [equally spaced planets cancel lines that aren't multiples of their number](https://comptes-rendus.academie-sciences.fr/mecanique/item/10.1016/j.crme.2017.10.001.pdf). Take the best S of the true order and the nearest such multiples of carrier speed. Without a fixed ring that's a guess.

**Three pairs:** score every (a,f,u₁), then look up u₂ only within 14 nats of the best train, 5 million rows at most.

**Cost:** 2–4 s and 300 MB, scaled from `RESEARCH.md:68`.

**No silent drops:** sort by prior, ratio and S together, and list until 0.1% is left, or 20,000 entries. Add up what's cut as `left_out`. For three pairs, convolve the pair table's log-ratio histogram, subtract what's listed, and weight by S at the cut. Warn above 1%. Above 50%, raise today's "film more turns" error.

Left out: idlers in three-pair trains, clutches after two pairs, two silent stages, two planetary sets, pairs over 80 teeth, and the case (19.7 pairs become 18.2, synthetic). Linkages wait for job 17: `mechanism.py:165` raises and `pipeline.py:44` refuses slides.

## 2. Families and priors

- **Key:** signed ratio and sorted tones as exact fractions, plus "can run on". Internal, idler, chain and crown pairs merge, as do an external pair and a fixed-carrier planetary. `weigh` groups what only this evidence can't separate.
- **Scales stay separate entries,** because sidebands can tell them apart.
- **Mass is fixed before pruning.** Layout shares add to 1, as do teeth within each. A family's mass is its members' sum, however many are listed.
- **Best families come in full.** Any other sends one stand-in with its whole mass. Idlers are one entry for 73 sizes.
- **Shares (guesses; I found no survey):** one pair 40%, two 25, three 8, planetary 7, belt or friction 10, linkage 10. A fifth of one-pair and planetary machines get a clutch.
- **Kinds (guesses):** external 70%, chain 8, internal 7, idler 7, crown 6 (either sign), worm 2 (1–4 starts).
- **Teeth (guess):** 70% even, 30% on ratios of numbers up to 5, 1:1 included.

## 3. Play and disagreeing clips

Per clip, X is the crank's turn. E is both parts' `end_to_end` in quadrature, the crank's times |r|. D is the same from `drift` and `sigma`, and replaces a missing E.

1. **Two-edge fit.** Play puts output−r·crank on two levels. Try r within 1.5×45°/X of the plain slope, in steps of D/2X. Bin that difference in widths of 2D. Keep the r whose two fullest bins, at most 45° apart, hold most frames. Refit those with two offsets.
2. **σ=√(4E²+(1.3D)²)/X.** A step at fraction f shifts a slope by 6f(1−f) of its size over X: 1.5 at worst, 1.1 rms. Fitting it costs up to 4× the variance. Play under 2D goes unseen, hence 1.3.
3. **Chance of r:** 0.95·N(r̂,σ)+0.05·N(r̂,1.1P/X). P is |r|×`lost_motion`, else 10°, which covers 95% of generated machines (synthetic). 26° sits 3.5σ out, so it stays listed. The 5% is a guess.
4. **Never average clips.** Every clip judges each train's exact ratio, and logs add. Keep ratios within 14 nats of the best.
5. **Contradiction:** each clip's best log chance, summed, minus the best joint one. Warn above 4, refuse above 12 (guesses). Near-equal machines may still pass.

**Clutches bias the slope.** The output runs on at each dip in cranking (`simulate.py:275`), so r reads 5–10% high (a guess). For clutch layouts, use the low edge of the local speed ratio over eighth-turns. Only `coast` or `reverse` clips prove a clutch; otherwise list both.

## 4. Thin evidence

**No sound:** S=0. Three pairs go to `left_out`.

**Output missing, or still (|r̂|<5σ):** no ratio from that clip. If none has one, raise `ClipError`. If it's still, suggest turning the crank the other way (a clutch).

**Aliases:** refit each listed reading, add its log probability, search every window. Another crank reading spoils the order axis, so S=0.

## 5. Tests, in order

1. Priors add to 1, and one- and two-pair lists match brute force, on 8–12 teeth.
2. 48:16, 36:12 gives seven scales with the family's full mass.
3. Stand-ins and full families get equal odds.
4. 45:15 survives 10° and 26° of play with an honest 0.05° error.
5. Play flipping every turn leaves r within 3σ.
6. 26° in 20 turns beside a clean 3 keeps the truth.
7. 45:16 and 44:16 clips are refused.
8. Three pairs survive a muted tone and five false ones.
9. Without sound, `left_out` warns.
10. All six planetary seats, and a belt beside a gear, are found.
11. A running-on clutch keeps the true ratio.
12. A 1% alias is listed, and a still output gives the message.

## 6. Measure first

1. Error/σ of r̂ on job 01's motions plus honest noise. Aim for 0.8–1.25 rms. Sets 5%, 10° and 1.3.
2. How far clutches bias the slope.
3. How many true lines are loud on whole clips. Sets 0.6 and −3.
4. Three-pair rows with a tone missing, and `weigh`'s time on 20,000 entries.

## 7. Contradictions and shared changes

- **`simple/weigh.py:19, 29`** has its own narrow ratio error, so honest tracks would kill true trains. It must use section 3's chance.
- **`end_to_end`** is on `fix/one-voice`, not `main`.
- **`simple/mjcf.py:24`** crashes on planetary sets and clutches. Add a `layouts` argument, and list only meshes until job 08.
- **`posterior.py:13`** can't carry `left_out`. Add `class Found(list)` with `left_out` and `warnings`, for `pipeline.py:32` to print and add to `dropped`.
- **`05-search.md:11`** says scale can't be heard; `RESEARCH.md:34` says sidebands show it.
- **`05-search.md:28`** doesn't say if a stand-in counts (report both), and sets no target for clutches or belts. `score.py:113` would mark an idler's size wrong.
- **Positions:** `AngleTrack` needs `centre`. On a shared axis, condition the prior on equal sums. The generator never makes such trains (`layout.py:114`).
- **`test_simple.py:73`** expects a refusal this shouldn't need.
