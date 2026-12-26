# Swarm

Seventeen jobs. The first nine build the real version of each stage, and the rest attack it, score it, speed it up, get it ready for real clips and add more kinds of machine. Every stage already works in a simple form, so nobody has to wait for anyone else. To run one by hand, open a new Claude Code session in its own worktree and paste:

```
Read docs/swarm/RULES.md, then do docs/swarm/01-generator.md from start to finish.
```

| Order | Job | Builds |
|---|---|---|
| 1 | [01 Generator](01-generator.md) | Random machines, their physics, and clips of them filmed badly |
| 1 | [04 Audio](04-audio.md) | Tooth counts and hidden shafts out of real-sounding recordings |
| 1 | [06 Probabilities](06-probabilities.md) | Odds that come true as often as they say |
| 2 | [02 Sound](02-sound.md) | Believable gear noise and what a phone does to it |
| 2 | [03 Video](03-video.md) | Angles from tilted, shaky, blurred footage |
| 2 | [05 Search](05-search.md) | Every machine that could explain the clips, up to three hidden shafts |
| 3 | [08 Twin](08-twin.md) | A MuJoCo twin with play, friction and closed loops |
| 3 | [09 Viewer](09-viewer.md) | X-ray view, clip and twin side by side |
| 3 | [07 Next clip](07-next-clip.md) | Which clip to film next |
| 4 | [10 Red team](10-red-team.md) | Tries to break all of the above |

Jobs 11 to 17 are in [QUEUE.md](QUEUE.md). The order is only a priority, apart from 10, which comes after 1 to 9. Before starting a job, check that at least 4 GB is free under the Windows commit limit. Start the next one as others finish.

When a job finishes, an agent that didn't write it reviews the branch and runs its tests. Then the lead merges it with a merge commit, switches `stages.py` over if the numbers beat the simple version, and updates `docs/STATUS.md`.
