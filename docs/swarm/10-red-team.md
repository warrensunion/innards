# 10 Red team

Break everything the other jobs built. Run this last.

**Your files:** `tests/test_attacks.py`, `benchmarks/attacks.py`. Don't fix anything. Report it.

**Attack**
1. **The proof.** Find any way the answer leaks into inference: `truth.json`, file names, seeds, click positions, frame counts, or the generator and the likelihood sharing the same assumptions. The last one matters most. Write a second, different sound generator and see how far the scores fall.
2. **The odds.** Find machines it gets wrong with high confidence. Try round ratios, ratios near 1, tiny pinions, two contacts per tooth, ringing cases, machines outside the search space, and a slipping friction wheel.
3. **The value of sound.** Swap the sound of one clip for another's. Shuffle it. Mute it. If the tooth counts survive, something is reading them from elsewhere.
4. **The camera.** Aliased wheels, a click on the wrong part, a hand covering the crank, a file cut short, a wrong slow-motion factor, and variable frame rate.
5. **The advice.** Find cases where following it takes more clips than filming at random.
6. **The twin.** Mechanisms that blow up, drift, or move when nobody turns them. Twins that hide what was assumed.
7. **The claims.** Take every number in `README.md`, `docs/STATUS.md` and `docs/swarm/results/`, and rerun the command behind it.

**Done when**
- Each real problem has a small test marked `xfail(strict=True)`, with the reason, so it turns red once someone fixes it.
- Your results rank the problems by how wrong they'd make the write-up, then list what you attacked that held up.
- Every claim you couldn't reproduce is listed with both numbers.
