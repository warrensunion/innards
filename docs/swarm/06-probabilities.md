# 06 Probabilities

When this says 80%, it has to be right 80% of the time. The simple version gets the top group right on most clean clips, and nobody has checked whether its odds mean anything.

**Your files:** `src/replicore/belief/`, `tests/test_belief.py`, `benchmarks/belief.py`.

**Read:** the sections on what can be identified, choosing clips and honest probabilities in `docs/RESEARCH.md`.

**Build** `weigh(candidates, evidence) -> Posterior`:
- A likelihood for the ratio, the tones, the hidden shaft's sidebands, the play, and the direction of rotation, over several clips.
- Competing explanations of the same tone: half and double the count, two contacts per tooth, alternating teeth, ringing cases. The simple version halved 60 teeth to 30 until it learned that a gear's harmonics fade smoothly, so start from its tests.
- Confident misses. The simple version's worst one was 24:36 followed by 11:11: it gave 91% to a single 24:36 mesh with an idler. The lead reproduced it on made-up machines without video (seeds 600 to 605, synthetic, so not seed 2011). On 32:49 followed by 13:13 it gave 97% to a single 32:49 mesh, and three things cause that:
  - **The prior favours one mesh by 8 nats,** about 3,600 to 1, because it spreads two-mesh trains evenly over 73^4 tooth counts. It also gives idlers 10%, though the benchmark never makes one. The benchmark makes 1:1 pairs roughly four times as often as even odds would.
  - **The second tone is faint.** It's lower, so it's quieter: 4 to 13 dB above the floor, where the first few lines of a gear are expected at 25. It moved the score by 0.4 nats.
  - **Nothing checks for an idler's own rhythm.** An idler turns at its own speed, while a 1:1 pair turns the hidden shaft exactly as fast as the output. That would settle it if it can be heard, which is doubtful. See job 04.
  - `benchmarks/belief.py` on the branch `job/06-probabilities` makes these machines and prints the split. Start from that branch.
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

## Third round, after 02 and 03 are in service

Start from the branch `job/06-odds` and its [results](results/06-probabilities.md). Its fixes are sound. Its weights aren't, because they were fitted on made-up measurements.

- Fit on whole clips from the generator and tracker in service then, seeds below 1000, and make a fifth of them machines the search doesn't list. Keep some of those seeds aside to choose between versions.
- Compare with the simple version as it is, not only with a refitted one.
- Start with two-stage trains. On 200 whole clips (synthetic, seeds 6800 to 6999) the simple version got 90 of 92 single pairs and 81 of 108 two-stage trains. The lead went through the 27 misses, measuring how many of a tone's first 12 lines are louder than 95% of random places:
  - **In 8, the sound can't tell:** one tone's lines are all shared with the other's (5), or under a fifth of them stand out (3). Those should end in honest odds, not a right answer.
  - **In 14, it answered with a single pair although at least half of the second tone's lines stand out.** The prior favours the single pair by 4.6 to 8.2 nats there, and the sound favours the truth by only -4.1 to 5.6. That's clip 2011's mistake again.
  - All 18 of its single-pair answers turn the output the same way as the crank, so they need a ring gear or an idler. `score.py` never makes either. Don't fix this by dropping them, because real machines have them. A tone that nothing explains should cost a single pair more than it does.
- Watch pairs of equal gears, the second round's weak spot.
- Take job 04's evidence if it has landed.
- **Use the hidden wheel's rhythm to choose within a tie,** once job 04 is in and its unseen clips show those odds can be trusted. `Evidence.rhythms` gives, for each visible wheel, log odds for every tooth count of the hidden wheel it meets.
  - First add up each wheel's log odds **over all clips of the machine,** then hand the wheels of one hidden shaft to `together` in `replicore.audio.hidden`, once. Wheels too even to hear are one fact about the machine. Counted once per clip, silence alone breaks ties: with one pair that can't be ruled out and three that can, five silent clips would say 137 to 1, against 1.1 to 1 when it's counted once (worked out by hand, no clips). Test exactly that case.
  - Test one wheel that's heard beside one that's too even, too. Adding everything into one sum makes the true pair lose there (0.37 to 1, by hand). Job 04 is changing `together` to allow for it.
  - It must only move odds between trains with the same ratio and tones. The rhythm was measured after picking those tones, so it says nothing about whether they're right. Scale each group so its total stays what it was, and test that.
  - A train in the group whose wheels weren't measured gets the group's average, not 0 and not the best.
  - Then trains in one group no longer have equal odds. Say what the answer shows, and keep the score for "in the top group" the way it's counted now.
- Check whether the sound of a coasting clip or a falling weight should count as much as steady cranking. On 32 made-up machines (synthetic) a coasting clip raised the true train 4 times and lowered it 3, and the mean log score fell from -1.97 to -2.24. That's too few to decide on. The sound of a rocking clip is already left out, for a clearer reason: only its first stroke was heard.
- Report once, on seeds 60100 to 60999.
