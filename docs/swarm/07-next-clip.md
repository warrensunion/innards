# 07 Next clip

After each clip, tell the person which one to film next. The search for earlier work found nothing that does this for hidden gears, so give it real effort.

**Your files:** `src/replicore/nextclip/`, `tests/test_nextclip.py`, `benchmarks/nextclip.py`.

**Read:** the design in [notes/07-next-clip.md](notes/07-next-clip.md) first, with the lead's decisions at the top. Then the section on choosing clips in `docs/RESEARCH.md`.

**Build** `advise(posterior, evidence) -> list[Advice]`:
- A menu of clips a person can film: steady, slow, long, reversing, coasting, output held still, a hung weight, the phone closer, and another angle.
- A fast model of what each clip would show for each mechanism: tones heard or missed, clicks per turn, ratio, play, and how it coasts. No video and no MuJoCo. Fit its noise from real pipeline runs. When you film one machine several times with job 01's `make_clip`, give every clip the same `machine_seed` and its own `seed`.
- Score each clip by how much it should narrow down the mechanism, per minute of filming. Look two clips ahead, because some only pay off together.
- Try two scores: expected drop in uncertainty, and expected cross entropy between the old belief and the new one. Two robotics papers found the first gets stuck when the current belief is confidently wrong, and the second doesn't.
- Zero gain for clips that can't break a tie. If nothing on the menu can separate the top answers, say so and stop.
- Three ways to finish: identified, can't be told apart from outside, or out of patience after 8 clips.
- One sentence per clip that someone who has never read this repo can follow, with what to do, how fast and for how long.

**Compare** with random clips without repeats, a fixed order an expert would choose, and the simple rules.

**Done when**
- On at least 300 held-out mechanisms with paired seeds, you report clips needed to reach 90% for every method, and the 95% interval of the difference from the fixed order. Claim a win only if that interval excludes zero.
- Answers at the stopping point are right as often as they claim.
- It still behaves when the current belief is confidently wrong. Test that on purpose.
- Advice takes under 5 seconds. Scoring 1,000 mechanisms took 16 to 24 seconds in the research's toy, so shorten the list first.
- You ran at least 20 mechanisms through real synthetic clips, end to end, and say whether the fast model's promise held up.
