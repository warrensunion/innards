# Rules for every job

Up to ten sessions build this project at once, each in its own worktree. These rules stop you from breaking each other's work.

**Files**
- Create and edit only the files your job lists. The full list of who owns what is in `docs/SPEC.md`.
- Shared files belong to the lead session: everything directly in `src/replicore/`, `src/replicore/simple/`, `benchmarks/score.py`, `docs/*.md`, `pyproject.toml` and `README.md`. If you need one changed, send the lead session the exact change and carry on with something else. The lead makes it on `main`, and you merge `main` into your branch.
- Your stage keeps the signature in `docs/SPEC.md`. Export it from your package's `__init__.py`, so the lead can switch to it by changing one line in `stages.py`. Don't switch it yourself.
- `src/replicore/simple/` is the baseline you have to beat. Import from it if that helps. Don't copy it.

**Git**
- Commit to your own branch whenever a piece works, and before any long run, with a message that says what changed and why. A usage limit can cut you off at any moment, and only committed work survives. Don't push, and don't touch `main` or anyone else's branch.
- Clips, generated data and anything over 1 MB stay out of git.

**Machine**
- 6 cores, 16 GB of memory, no NVIDIA card, and several other projects running at the same time. Use at most 2 worker processes and 1.5 GB of memory between them.
- Wrap anything that keeps the machine busy for more than two minutes in `with heavy_job():` from `replicore.heavy`. Only one such job runs at a time across all projects, so you may wait. Run it in the background. Splitting a long run into short pieces doesn't get around this: add the pieces up, and if they pass two minutes, take the lock for each.
- Python is `C:\Users\warre\Projects\innards\.venv\Scripts\python`, shared by everyone, so install nothing. Set `PYTHONPATH=src` when you run a script, or you'll import the main checkout's code and not yours. pytest does this by itself.
- Spend nothing, create no accounts and upload nothing. Don't download models or datasets. Reading public pages is fine.

**Work**
- Read `CLAUDE.md`, `docs/SPEC.md` and the part of `docs/RESEARCH.md` your job names, then the simple version of your stage.
- Write each test first and watch it fail. While you work, run your own tests. At the end, run `python -m pytest -m "not slow"` once.
- Tune on seeds below 1000. Report on your own block of seeds, `NN100` to `NN999`, where NN is your job number (job 06 has 6100 to 6999), and never look at it while tuning. Seeds from 90000 up are for the final score. Never run them.
- Before you freeze anything, check it on whole clips that went through the real tracking and listening. Job 06 tuned on made-up measurements, won on those, and lost on whole clips.
- Put the word "synthetic" beside every synthetic number. Never say something works on a real machine until it has.
- Never read `truth.json` from code that infers anything.
- Match the code that's there: short modules, plain names, and comments only for reasons the code can't show.
- Check papers and docs at the source, not from memory, and link what you used.

**Keep it lean.** Five projects share the plan's usage. Read only what you need, print little, don't start subagents, and stop when "Done when" is met or you can say exactly why it can't be.

**Finish** by writing `docs/swarm/results/<your job's file name>`, at most one page, and committing it:
1. What works, with the command that shows it.
2. The numbers, next to the simple version's numbers on the same clips. Say "synthetic" when they are.
3. What doesn't work, what you didn't test, and what you tried that failed.
4. Exact changes you want in shared files, including the line for `stages.py`.

"This approach didn't help" is a good result. An unproven claim isn't.
