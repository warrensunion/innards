# 11 Benchmark

One command that says how good innards is, on hundreds of machines from easy to nasty. Until this exists, every improvement is an anecdote.

**Your files:** `benchmarks/score.py`, `tests/test_score.py`, `docs/BENCHMARK.md`. The lead hands `score.py` over for this job.

**Read:** `benchmarks/score.py`, job 01's results page, and the section on honest odds in `docs/RESEARCH.md`.

**Build**
- Five levels from job 01's `random_case`, plus today's distribution as level 0, so old numbers can still be compared.
- One command that films what's missing, scores everything, and prints one table per level: in the top group, exactly right, how often answers near 90% are right, log score, and clips it refused. Every table says "synthetic".
- 95% intervals beside every rate. With 24 clips, 88% means anywhere from 68 to 97%.
- Three blocks of seeds with different rules: tuning, reporting, and final. The final block needs a flag, and every use of it is appended to `docs/BENCHMARK.md` with the date and commit, so nobody can quietly run it twice.
- Results that survive being killed. Write each clip's score as it finishes, and never count a clip twice.
- A list of the most confident wrong answers, because those are the ones that matter.

**Done when**
- `python benchmarks/score.py` with no options prints the table for at least 200 clips, reusing finished work.
- Killing it at five random moments and restarting gives exactly the same table.
- A changed stage makes old scores stale instead of mixing them with new ones. The same goes for clips and saved evidence. Today `film()` reuses any clip folder that exists and `score()` reuses any `evidence.json`, so a new generator or tracker would be scored on the old one's output. And 11 of the 69 saved clips, seeds 0 to 11, crash it: their `truth.json` still has a `friction` field that `Mechanism` no longer takes. Write a failing test for each.
- Your results have the table for the current pipeline, and the time it took.
