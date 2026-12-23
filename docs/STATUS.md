# Status

December 23, 2026

The whole pipeline works from end to end on synthetic clips: it reads a video file with sound, finds the hidden tooth counts, and builds a MuJoCo twin you can crank in the browser. Each stage is in its simplest form. **Nothing has been tried on a real machine or a real phone clip yet.**

## See it

Run these from the repo folder. The README has the one-time setup.

```powershell
.venv\Scripts\innards demo
```

This films a synthetic box hiding a 45-tooth and a 15-tooth gear, prints the answer, and opens the twin. Drag the crank to turn it, and move the X-ray slider to see the hidden gears.

```powershell
.venv\Scripts\innards demo --teeth 48,16,36,12
```

This hides two pairs of gears. Seven gear sets explain that clip equally well, so it lists all seven at 14% each. The true one is among them.

```powershell
.venv\Scripts\innards view
```

This reopens the newest run.

## How good it is

All of this is synthetic: clean clips, filmed straight on, with one or two hidden meshes, 8 to 80 teeth, and half the trains built from round ratios such as 3:1. The sound and the listening code share the same idea of how gears sound, so expect real clips to do worse.

"In the top group" means the true gear train is among the ones the program ranks first and says it can't tell apart. "Exact" means its single best guess has every tooth count right. When several trains tie, that guess is luck.

| 24 held-out clips (seeds 2000 to 2023) | Clips | In the top group | Exact |
|---|---|---|---|
| One mesh, no shared factor | 2 | 2 | 2 |
| One mesh, shared factor | 11 | 10 | 10 |
| Two meshes, no shared factor | 2 | 2 | 2 |
| Two meshes, shared factor | 9 | 7 | 4 |
| **All** | **24** | **21** | **18** |

The three misses:
- **2011, the worst one:** it gave 91% to a single 24:36 mesh when the truth was 24:36 followed by 11:11. The odds can't be trusted yet. Job 06 is about this.
- **2005:** it read 21:21 as 22:22, at 32%.
- **2008:** wrong, at 2%, so at least it knew.

To rerun it:

```powershell
.venv\Scripts\python benchmarks\score.py --clips 24 --seed 2000
```

It reuses the clips and results already in `data/bench/`. Add `--fresh` to score them again after changing any code.

Shaft angles from video are within 0.1 to 0.3° on clean clips.

## Not done

- Tilted, shaky or blurred video, and rolling shutter
- Realistic gear noise, room echo, and what a phone does to sound
- Belts, planetary sets, linkages, clutches and more than two meshes. The types exist, but nothing finds them.
- Friction and play from noisy clips. The simple versions only have tests on clean ones, and the demos use default values for both.
- A recommendation for the next clip that has been tested. The simple version only picks from a short list.

## Next

1. **The swarm.** Ten jobs in [swarm](swarm/README.md) build the real version of each stage. None has started. To launch them, open the lead session and say "start the swarm".
2. **A phone sound test,** about 10 minutes: play known steady tones to the phone and see what the camera app does to them. We need to know which phone it is.
3. **One recording of a real hand-cranked gearbox,** to learn whether a phone can hear a hidden shaft at all. If it can't, most two-stage machines stay ties. [RESEARCH.md](RESEARCH.md) explains why.

The check of RESEARCH.md's technical sources was stopped before it gave verdicts, so it still needs finishing.

The prior-art check came back clear for a narrower claim than the brief's. The wording is in RESEARCH.md.
