# 11 Benchmark

One command that says how good RepliCore is, on hundreds of machines from easy to nasty. Until this exists, every improvement is an anecdote.

**Your files:** `benchmarks/score.py`, `tests/test_score.py`, `docs/BENCHMARK.md`. The lead hands `score.py` over for this job.

**Read:** the design in [notes/11-benchmark.md](notes/11-benchmark.md) first, with the lead's decisions at the top. Then `benchmarks/score.py`, job 01's results page, and the section on honest odds in `docs/RESEARCH.md`.

**Build**
- Five levels from job 01's `random_case`, plus today's distribution as level 0, so old numbers can still be compared.
- To score several clips of one machine, give `make_clip` the same `machine_seed` for all of them and each its own `seed`. Without it, the case, the looks and the inertia change from clip to clip.
- Score some machines on two and three clips too, and check the odds there separately. Every score so far used one clip each. The pipeline multiplies clips together as if they shared no errors, but clips of one machine share its teeth, its case and the room, so the odds may come out too sure.
- Never score or tune on when frames arrive. Only level 1 has perfectly even ones, and level 1 means one mesh.
- One command that films what's missing, scores everything, and prints one table per level: in the top group, exactly right, how often answers near 90% are right, log score, and clips it refused. Every table says "synthetic".
- 95% intervals beside every rate. With 24 clips, 88% means anywhere from 68 to 97%.
- Three blocks of seeds with different rules: tuning, reporting, and final. The final block needs a flag, and every use of it is appended to `docs/BENCHMARK.md` with the date and commit, so nobody can quietly run it twice.
- Results that survive being killed. Write each clip's score as it finishes, and never count a clip twice.
- A list of the most confident wrong answers, because those are the ones that matter.

**Done when**
- `python benchmarks/score.py` with no options prints the table for at least 200 clips, reusing finished work.
- Killing it at five random moments and restarting gives exactly the same table.
- A changed stage makes old scores stale instead of mixing them with new ones. Clips and saved evidence are already safe: `src/replicore/version.py` labels them by the code that made them. Do the same for scores, and add a test for every function the label has to cover.
- Your results have the table for the current pipeline, and the time it took.
