# 05 Search

List every machine that could explain the clips, without missing the true one. The simple search knows four layouts with at most two meshes and one hidden shaft.

**Your files:** `src/innards/search/`, `tests/test_search.py`, `benchmarks/search.py`.

**Read:** the sections on mechanism search and what can be identified in `docs/RESEARCH.md`.

**Build** `candidates(evidence) -> list[Candidate]`:
- Templates for one to three meshes, with idlers, internal, crown (both ways round, `crown` and `crown_reversed`) and worm gears, chains, belts and friction wheels, single planetary sets, one-way clutches, crank-sliders and four-bars.
- Search over families, not raw tooth counts. Scaling every tooth count on a hidden shaft changes nothing that can be seen or heard, so find the family first and then list the scales whole numbers allow.
- Prune in this order: direction of rotation, ratio, tones, then whether it fits in the case. Ratio alone leaves about 4,000 two-mesh trains and tens of millions with three meshes, so the third mesh needs the tones.
- Survive missing and extra tones. A real recording will lose one.
- Priors that add up to 1 over the whole space, with what you cut off accounted for. Mild preferences only: real tools use round ratios, small pinions and shared factors.
  - Settle how likely idlers and ring gears are, and say what that rests on. Job 06 measured how much it matters (synthetic, 321 listed tuning machines): claims of 90% and up were right 95% of the time with the simple search's prior, and 99% with the benchmark's own, which has no idlers or ring gears. Real machines do have them, so leaving them out isn't the answer. Report your scores for both.
- Use where the visible shafts are. If the crank and output share an axis and both stages use the same tooth size, the pairs must have equal sums, which settles most ties. Spacing between shafts limits the rest. If you need the video stage to report positions, ask the lead for a field.
- Every alias the video stage lists.

Stay in numpy. The research measured Rust at up to twice as fast on the ratio filter, which isn't enough to justify it. If a profile shows that filter keeps you over the time limit, show it.

You don't need video. Make evidence directly from a mechanism, as `tests/test_simple.py` does.

**Done when,** on 500 held-out made-up cases
- The true mechanism is on the list at least 99% of the time for one and two meshes and planetary sets, and 95% for three meshes.
- With one mesh tone missing, you report how far that falls and how long the list gets.
- Each case takes under 10 seconds and 1 GB.
- A test checks the priors add up, by brute force on a small space.
- Your results say which kinds of machine the search can't represent.
