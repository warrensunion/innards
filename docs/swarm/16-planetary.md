# 16 Planetary sets

Sun, ring and planets: the usual way to fit a big ratio on one axis, and the easiest gear set to miscount.

**Your files:** `benchmarks/planetary.py`, `tests/test_planetary.py`. Jobs 15 to 17 run one at a time, after the stages are finished, so you may also edit any stage package, for planetary sets only.

**Read:** the design in [notes/15-to-17.md](notes/15-to-17.md) first, with the lead's decisions at the top. Then the planetary paper linked in `docs/RESEARCH.md`, and the results pages of jobs 02, 04 and 05. Run `python benchmarks/limits.py`.

**What makes them hard** (our calculation, for a turned sun, a fixed ring and evenly spaced planets)
- **The strongest line usually isn't the tooth count.** Lines appear only at multiples of the number of planets, so reading the strongest one as the ring's teeth is wrong for 72% of the sets that can be built.
- Knowing that rule fixes it. With the ratio to 0.1% and the right multiple, one pair of tooth counts is left for 96% of sets, and never more than three.
- One internal gear pair has the same ratio, direction and tone for 11% of sets. It can't have the crank and output on the same axis, so the positions of the shafts settle it.

**Build**
- The rule above in the sound generator and in `weigh`, for each choice of turned, fixed and output member. The lines change with which member is fixed, because the microphone sits still on the case. With the carrier fixed, the strongest line is the true count.
- Uneven planet spacing, which brings the missing line back, and unequal load between planets.
- Building limits as priors: planets that fit without touching, and tooth counts that let the set be put together.
- The number of planets as something to infer, from the spacing of the lines.
- Two planetary sets in a row, only after one works.

**Done when,** on 100 new synthetic planetary machines
- The true set is in the top group at least 95% of the time, and claims near 90% are right 85 to 95% of the time.
- Fixed sun, fixed ring and fixed carrier are reported separately, with at least 30 of each.
- On 100 geared machines, a planetary set is the confident answer (over 50%) at most twice.
- A test shows the simple reading failing on a set whose ring isn't a multiple of its planets, and yours getting it right.
- The main benchmark's scores haven't dropped.
