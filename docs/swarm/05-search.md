# 05 Search

List every machine that could explain the clips, without missing the true one. The simple search knows four layouts with at most two meshes and one hidden shaft.

**Your files:** `src/replicore/search/`, `tests/test_search.py`, `benchmarks/search.py`.

**Read:** the design in [notes/05-search.md](notes/05-search.md) first, with the lead's decisions at the top. Then the sections on mechanism search and what can be identified in `docs/RESEARCH.md`.

**Build** `candidates(evidence) -> list[Candidate]`:
- Templates for one to three meshes, with idlers, internal, crown (both ways round, `crown` and `crown_reversed`) and worm gears, chains, belts and friction wheels, single planetary sets, one-way clutches, crank-sliders and four-bars.
- Search over families, not raw tooth counts. Scaling every tooth count on a hidden shaft changes no ratio and no main tone, only how fast that shaft turns, so find the family first and then list the scales whole numbers allow.
- Prune in this order: direction of rotation, ratio, tones, then whether it fits in the case. Ratio alone leaves about 4,000 two-mesh trains and tens of millions with three meshes, so the third mesh needs the tones.
- Survive missing and extra tones. A real recording will lose one.
- Survive play. When the gap between two teeth closes partway through a clip, the output falls behind and the ratio comes out wrong by up to about 1.5 times that angle over the whole turn. The simple search ignores this: with 45:15 over 11 turns of the crank, 5° was fine and 10° ruled the true pair out (synthetic). It only copes with 5° because its stated error is far too wide, and job 03 will make that error honest. Over 2,000 random machines from job 01's generator, play at the output was 26° at most, and under 10° for 95% of each level.
- Refuse clips that contradict each other, as `combined_ratio` in `simple/search.py` does. Averaging two clips of different machines gave 95% and 98% to gears that fitted neither (synthetic). The test for it calls `stages.candidates`, so it checks your version once that's in service. Two weak spots of the simple check, both synthetic:
  - The limit leaves room for play, so machines with nearly the same ratio still get through. Of 128 such pairs, 11 got over 90% on gears that fit neither, against 27 without the check.
  - A long clip with play in it outweighs a short clean one, and the wider error doesn't cover that. With 26° of play in a 20-turn clip beside a clean 3-turn one, the ratio was 6.7 standard errors off.
- Priors that add up to 1 over the whole space, with what you cut off accounted for. Mild preferences only: real tools use round ratios, small pinions and shared factors.
  - Settle how likely idlers and ring gears are, and say what that rests on. Job 06 measured how much it matters (synthetic, 321 listed tuning machines): claims of 90% and up were right 95% of the time with the simple search's prior, and 99% with the benchmark's own, which has no idlers or ring gears. Real machines do have them, so leaving them out isn't the answer. Report your scores for both.
- Use where the visible shafts are. If the crank and output share an axis and both stages use the same tooth size, the pairs must have equal sums, which settles most ties. Spacing between shafts limits the rest. If you need the video stage to report positions, ask the lead for a field.
- Every alias the video stage lists.

Stay in numpy. The research measured Rust at up to twice as fast on the ratio filter, which isn't enough to justify it. If a profile shows that filter keeps you over the time limit, show it.

You don't need video. Make evidence directly from a mechanism, as `tests/test_simple.py` does.

**Done when,** on 500 held-out made-up cases
- The true mechanism is on the list at least 99% of the time for one and two meshes and planetary sets, and 95% for three meshes.
- With one mesh tone missing, you report how far that falls and how long the list gets.
- Each case takes under 10 seconds and 1 GB. That limit is for the hardest cases. The project's speed target leaves search and odds together 0.5 s of CPU time for a typical clip with one or two meshes, and 1.3 s at p95, so report both.
- A test checks the priors add up, by brute force on a small space.
- Your results say which kinds of machine the search can't represent.
