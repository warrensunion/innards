# 06 Probabilities

When this says 80%, it has to be right 80% of the time. The simple version gets the top group right on most clean clips, and nobody has checked whether its odds mean anything.

**Your files:** `src/innards/belief/`, `tests/test_belief.py`, `benchmarks/belief.py`.

**Read:** the sections on what can be identified, choosing clips and honest probabilities in `docs/RESEARCH.md`.

**Build** `weigh(candidates, evidence) -> Posterior`:
- A likelihood for the ratio, the tones, the hidden shaft's sidebands, the play, and the direction of rotation, over several clips.
- Competing explanations of the same tone: half and double the count, two contacts per tooth, alternating teeth, ringing cases. The simple version halved 60 teeth to 30 until it learned that a gear's harmonics fade smoothly, so start from its tests.
- Confident misses. The simple version's worst one was 24:36 followed by 11:11: it gave 91% to a single 24:36 mesh with an idler. A 1:1 second pair changes no ratio, so the only trace of it is a second, lower tone. Find out why that tone counted for so little, using your own seeds and not benchmark seed 2011.
- Unknown nuisances averaged over and not guessed, such as noise level and a bias that repeats in clips of the same kind.
- Groups that are right: same group only if no clip so far could separate them.
- A "none of these" answer that wins when the machine isn't on the list.
- A temper on the likelihood. The research found that raw odds claimed 97% and were right 71 to 75% of the time once the data was noisier than assumed. Halving the evidence mostly fixed that, but was underconfident when the noise model was right, so fit the temper on separate data.

**Compare,** on the same held-out clips: video only, sound only, both, and a copy of the scoring in ABB's patent (US 11525758: add up the spectrum at each candidate's tones, given the true ratio and number of stages), with NTN's rule for ties (US 10883896: neighbouring stages have similar ratios). If sound doesn't help, say so plainly.

**Done when**
- On at least 300 held-out mechanisms, with a fifth outside the search space, claims of about 90% are right 85 to 95% of the time, and claims of 70 to 90% come true within that range, with exact binomial intervals. Score the clips inside the search space separately too.
- On `benchmarks/score.py` clips nobody tuned on, the true train is in the top group at least 95% of the time, or you show what information is missing from the clips where it isn't.
- You beat the simple version on log score and Brier score. Don't headline calibration error: with 100 samples even a perfect forecaster scores about 0.09.
- At least 500 runs of simulation-based calibration pass as a test on made-up features.
- The comparison table is in your results, split by one mesh, two meshes, round ratios and noise.
- Feature noise is fitted from whole clips and not chosen by hand. Use the benchmark's clips and take the heavy-job lock.
