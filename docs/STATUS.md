# Status

December 26, 2026

The whole pipeline works from end to end on synthetic clips: it reads a video file with sound, finds the hidden tooth counts, and builds a MuJoCo twin you can crank in the browser. The listening stage is the real one now, and the others are still in their simplest form. **Nothing has been tried on a real machine or a real phone clip yet.**

## See it

Run these from the repo folder. The README has the one-time setup.

```powershell
.venv\Scripts\replicore demo
```

This films a synthetic box hiding a 45-tooth and a 15-tooth gear, prints the answer, and opens the twin. Drag the crank to turn it, and move the X-ray slider to see the hidden gears.

```powershell
.venv\Scripts\replicore demo --teeth 48,16,36,12
```

This hides two pairs of gears. Seven gear sets explain that clip equally well, so it lists all seven at 14% each. The true one is among them.

```powershell
.venv\Scripts\replicore view
```

This reopens the newest run.

```powershell
.venv\Scripts\python benchmarks\generator.py sheet
```

This draws 20 of the new synthetic machines, from easy to nasty: planetary sets, chains, clutches and linkages, filmed with a hand, shake and tilt. The pipeline can't follow these yet, so it still practises on the simple clips.

## New since December 23

- **A better listening stage** ([job 04](swarm/results/04-audio.md)). It works out how late the sound is from the clip itself. On clips nobody had used, with sound up to 60 ms early or late, the true tone of every gear pair beat all other tooth counts in 54 of 60 clips at normal speed (the simple stage: 29) and 48 of 60 fast ones (15). That's the listening alone, not the program's answer. The target of 95% isn't met. All synthetic.
- **The project has a new name,** RepliCore. Twins saved before December 25 don't open, so run `replicore demo` again.
- **Clips of every kind of machine** ([job 01](swarm/results/01-generator.md)). They replace the simple ones once job 03 can follow a part behind a hand.
- **Sound for every kind of machine** ([job 02](swarm/results/02-sound.md)): gears off centre, planetary sets, chains, clutches, a ringing case, and a phone's noise suppressor and compression. The new clips have it, and the simple ones keep the simple sound. It shows where the simple listening stage broke. With one gear slightly off centre, it went from 16 right of 20 to 2 (synthetic). The new stage copes with late sound (18 of 20, up from 5) and not with a gear off centre (4). The sound hasn't been compared with a real gear yet.
- **Clear messages for clips it can't use.** It says what's wrong and what to film, where it used to crash or make up an answer. It also refuses to write results into a folder that holds a clip.
- **Clips it shouldn't combine are refused:** the same video twice, or clips that contradict each other, such as a bike filmed in two gears. Both made it far too sure.
- **Films that a phone stored on their side, upside down or mirrored** are read the way a player shows them, checked against ffmpeg on small synthetic films. No real phone file has been tried.
- **A twin with one gear inside another turns.** Before, its crank stuck after 2° at most (synthetic).
- **You can skip through the clip in the viewer.** Before, it jumped back to the start. `replicore view` also builds its page again after an update.
- **Limits on clips and on the viewer** ([job 13](swarm/results/13-safety.md)), because a clip from someone else could be made to attack the program.

## How good it is

**The tables below were made with the simple listening stage.** The new one got 86 of 100 other clips right where the simple one got 82 (synthetic, seeds 200 to 299). The tables get new numbers once jobs 03 and 05 are in.

All of this is synthetic: clean clips, filmed straight on, with one or two hidden meshes, 8 to 80 teeth, and half the trains built from round ratios such as 3:1. The sound and the listening code share the same idea of how gears sound, so expect real clips to do worse. The program is also told exactly where the crank and the output wheel are and how big they are, where a person would click on them.

"In the top group" means the true gear train is among the ones the program ranks first and says it can't tell apart. "Exact" means its single best guess has every tooth count right. When several trains tie, that guess is luck.

| 24 held-out synthetic clips (seeds 2000 to 2023) | Clips | In the top group | Exact |
|---|---|---|---|
| One mesh, no shared factor | 2 | 2 | 2 |
| One mesh, shared factor | 11 | 10 | 10 |
| Two meshes, no shared factor | 2 | 2 | 2 |
| Two meshes, shared factor | 9 | 7 | 4 |
| **All** | **24** | **21** | **18** |

The same version on 200 more synthetic clips (seeds 6800 to 6999), a much firmer number:

| 200 synthetic clips | Clips | In the top group |
|---|---|---|
| One mesh | 92 | 90 |
| Two meshes | 108 | 81 |
| **All** | **200** | **171** |

On machines of the kinds it knows, it's right about its surest answers and too sure of the next ones. Claims of 95% and up were right 131 times in 134, and claims of 85 to 95% only 15 times in 24. The script that counted them is on job 06's branch, not here yet.

**On machines it doesn't know, it's often sure and wrong.** It only looks for one or two pairs of gears with 8 to 80 teeth. For the machines below, the right answer is "none of these". The test is kinder than a real clip: made-up tracks without play, and plain sound in a quiet room (`benchmarks/attacks.py unknown`, seeds 320 to 347).

| 28 machines of each kind (synthetic) | Wrong and at least 90% sure | At least 90% "none of these" |
|---|---|---|
| One pair, with a wheel of 5 to 7 teeth | 14 | 0 |
| One pair, with a wheel of 81 to 120 teeth | 10 | 4 |
| Three pairs | 9 | 7 |

As a check on the test, it got 14 of 14 right on machines it knows (seeds 320 to 333). With a small wheel, the usual mistake is to double both counts, such as 14:34 for 7:17. [Job 05](swarm/05-search.md) adds three pairs. Whether it also adds more teeth depends on what that costs.

[Job 06](swarm/results/06-probabilities.md) tried to fix the odds. Its version won on made-up measurements and lost on whole clips, 77 right against 85 on the same 100, so it isn't in use. It gets another round once jobs 02 and 03 have made the clips realistic.

The three misses of the first 24:
- **2011, the worst one:** it gave 91% to a single 24:36 mesh when the truth was 24:36 followed by 11:11. The odds can't be trusted yet.
- **2005:** it read 21:21 as 22:22, at 32%.
- **2008:** wrong, at 33% (2% before December 25, when the answer became the likeliest group instead of the group of the likeliest train).

To rerun it:

```powershell
.venv\Scripts\python benchmarks\score.py --clips 24 --seed 2000
```

It films and measures each clip again if the code that made it has changed, so the first run after a change is slow.

Shaft angles from video are within 0.1 to 0.3° on clean synthetic clips.

## Not done

- Tilted, shaky or blurred video, and rolling shutter
- Reading gears off centre, uneven teeth and loud rooms. The new sound can make them. A gear off centre still spoils nearly every answer: 2 to 4 right of 20 (synthetic). So does a gear with every other tooth strong: 6 of 20.
- Belts, planetary sets, linkages, clutches and more than two meshes. The types exist, but nothing finds them.
- Friction and play from noisy clips. The simple versions only have tests on clean ones, and the demos use default values for both.
- A recommendation for the next clip that has been tested. The simple version only picks from a short list.

## Next

1. **The swarm.** Seventeen jobs in [swarm](swarm/README.md): nine build the real version of each stage, and the rest attack it, score it, speed it up and widen it. [QUEUE.md](swarm/QUEUE.md) shows what's running, what's next, and the targets.
2. **A phone sound test,** about 10 minutes: play known steady tones to the phone and see what the camera app does to them. We need to know which phone it is.
3. **One recording of a real hand-cranked gearbox,** to learn whether a phone can hear a hidden shaft at all. If it can't, most two-stage machines stay ties. [RESEARCH.md](RESEARCH.md) explains why.

The technical claims have been checked too, and nothing found breaks the design.

The prior-art check came back clear for a narrower claim than the brief's. The wording is in RESEARCH.md.
