# 12 Speed

Run a typical clip in half the time, with the same answers to the last digit.

**Your files:** `src/replicore/cache.py`, `src/replicore/pipeline.py`, `benchmarks/speed.py`, `tests/test_cache.py`, and the inside of whichever stage the profile blames, once its job has landed.

**Read:** the design in [notes/12-speed.md](notes/12-speed.md) first, with the lead's decisions at the top. Then `benchmarks/speed.py`. The baseline over 8 synthetic clips is 5.8 s of CPU time at p50 and 7.1 s at p95, and tracking is 4.8 s of it. The simple tracker decodes the whole video three times.

**Build**
- Run the benchmark once more on a quiet moment before you change anything, and check its times agree with that baseline. Save it under a new name and compare with that one: the twin's file changed on December 25, so the answers in `data/speed-before.json` no longer match.
- One change at a time, each with the profile that led to it and a `--compare` run after it.
- A cache for each stage, keyed by what goes in: the media's contents, the settings and the stage's own code. `code_of` in `src/replicore/version.py` gives a fingerprint of the code. A changed input must never return an old answer. Write to a temporary file and rename it, so a killed run can't leave half an answer behind.
- A size limit on the cache, with the oldest entries dropped first.

**Done when**
- CPU time per clip is half the baseline or less with the cache off, at p50 and p95.
- `--compare` finds every answer identical. If a faster method changes the last digits, don't adopt it here. List it with its accuracy.
- Tests show that changing one byte of the clip, one setting or one line of a stage misses the cache, and that a truncated cache file is recomputed.
