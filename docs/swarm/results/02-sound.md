# 02 Sound

Every number here is synthetic, and none of it says anything about a real machine: we have no recording of one. Built on seeds 2100 to 2199. The numbers below come from seeds 2700 to 2999, after the sound was frozen at `7c89a91`. Commands need `PYTHONPATH=src`.

**What works.** `innards.acoustics.synthesize` makes a sound for every coupling the generator draws, from the shaft angles it is given.

| Done when | Measured (synthetic) | `python benchmarks/acoustics.py` |
|---|---|---|
| Lines and sidebands within 0.01 orders, 100 random machines | ORDERS | `orders` |
| Noise within 0.5 dB | set -25, -10, 0: got -25.01, -10.02, -0.03 | `fields` |
| Echo time within 10% | set 0.15, 0.3, 0.6 s: got 0.156, 0.302, 0.606. Single clips are off by up to 13% | `fields` |
| Suppression within 1 dB | set 6, 12, 18: got 5.98, 11.99, 17.98 | `fields` |
| The other fields | gain 6 and 12 dB: exact. Bumps: 156 where 160 are expected, give or take 25. Bitrate within 1%. Unevenness 0.1, 0.25, 0.4: got 0.105, 0.248, 0.386 | `fields` |
| Ten seconds in under 3 s | median 0.47 s, worst 0.53 s, with a chain, five planets and a clutch | `speed` |
| Examples to listen to | 14 files in `data/acoustics/wav/` | `wav` |

`delay_s` is left alone, and a test checks that. Unevenness was measured three times: the first two ways mixed neighbouring teeth, so the numbers are from the third, on seeds nobody had looked at (`fields --seed 2720`). All 527 fast tests in the repo pass.

**What fools the simple pipeline** (`traps`, seeds 2900 to 2919). 20 machines, 6 with one mesh and 14 with two, filmed and tracked once. Each row changes one thing about a machine without traps in a quiet room. "Lost" counts machines that were right without the fault. With 20 machines, a difference of 1 or 2 means nothing.

| Synthetic | True train in top group | Lost | Mean confidence |
|---|---|---|---|
| The simple generator's sound | 16/20 | 0 | 85% |
| **This sound, nothing wrong** | **16/20** | | 87% |
| Off centre by 0.2 teeth; by 0.38 | 2/20; 2/20 | 14; 14 | 35%; 31% |
| Sound 40 ms late | 5/20 | 11 | 40% |
| Every other tooth strong (0.7) | 6/20 | 10, of which 8 halve the crank gear | 81% |
| Two equal contacts per tooth | 7/20 | 10, of which 4 double it | 66% |
| Second contact at half strength | 16/20 | 1 | 82% |
| Noise at 0 dB; at -10 dB | 12/20; 16/20 | 4; 0 | 73%; 83% |
| 2 bumps a second | 14/20 | 2 | 74% |
| Perfectly even teeth; very uneven (0.4) | 17/20; 15/20 | 1; 1 | 86%; 82% |
| Echo of 0.7 s | 16/20 | 1 | 87% |
| 14 dB suppressor; 12 dB automatic gain; AAC at 64 kb/s | 17/20; 16/20; 16/20 | 0; 0; 0 | 88%; 87%; 87% |
| Case 20 dB louder at twice the tone; machining marks | 16/20; 16/20 | 0; 0 | 86%; 88% |
| Ordinary machine, quiet room | 16/20 | 0 | 82% |
| Poor recording: plain machine; ordinary machine | 12/20; 12/20 | 4; 4 | 72%; 68% |

- **The new sound isn't harder by itself.** The simple pipeline does as well on it as on the simple sound. It takes a trap at full strength, a late sound or loud noise to fool it. The ordinary ranges are too mild to, and they are mostly guesses, so good scores on ordinary clips prove little.
- Strong and weak teeth are the worst kind of wrong: 10 machines lost while the pipeline stays 81% sure. A gear off centre costs more, but the confidence drops with it.
- The poor recording is noise at -5 dB, 0.5 s of echo, 0.8 bumps a second, 10 dB of suppression and 64 kb/s.

**What doesn't work, or wasn't tested**
- Nobody has compared this with a real gear, and nobody has listened to the WAV files yet. I only looked at their spectrograms.
- The table has only steady cranking on the simple generator's machines: no play, planets, chains or clutches.
- Most ranges are guesses, marked GUESS in `acoustics/voice.py`: how strong a second contact is, how loud the hum is, the case, the rattle, and the phone's curve and suppressor. Only spacing and off-centre errors were measured on moulded gears, and those weren't hand-cranked. So the table says which faults matter, not how common they are.
- The suppressor uses WebRTC's gain rule with a simpler guess of the noise. No camera app's suppressor has been measured.
- Left out: linkage knocks, toothed belts, speech, reflections off the table, stereo, phones that change their gain on a bump, and different loads at different meshes.

**What was wrong in the design**
- Teeth of one gear have to come round in the same order in both its meshes. The formulas ran an idler's teeth backwards in one of them.
- Planets have to hum in step. With a random phase for each, they made the very line at 46 teeth that evenly spaced planets cancel.
- "The first line vanishes at 0.38 teeth off centre" fails at round ratios: at 2 to 1, sidebands of one gear land on the other's line and fill it in.
- The 0.1 to 1.2% spacing error is the worst tooth of a gear, not the spread, so that's how it's used.
- A clutch pawl needed a knock that isn't in the motion, because the simulator joins the shafts without a jolt. It now falls back to the last tooth it passed.
- Taking up play is set to 3 times a tooth contact at the same speed, where the design had them equal: teeth crossing a gap meet head on, and teeth in mesh only glance. The 3 is my guess.

**Recordings that would replace the guesses**, each with the phone 30 cm away and its camera app's defaults
1. One pair of plastic gears with known teeth, cranked slowly enough to hear single knocks, then at normal speed: knock length, second contact, spread between teeth, hum.
2. The same pair coasting, and turned back and forth: rattle and clunk.
3. One tap on the closed case, from inside or on a shaft: its modes and how fast they die.
4. A steady fan or tone for 10 seconds, then the same with the gears running: suppressor and gain.
5. A clap in the room: echo. Ten seconds of nothing: background.
6. A clutch running on, such as a salad spinner's or a bike's: clicks per turn and how loud they are.

**Changes wanted in shared files**
- `src/innards/stages.py`: `from .acoustics import synthesize` in place of `from .simple.sound import synthesize`. `benchmarks/score.py` won't notice, because `simple/generate.py` imports the simple sound itself.
- `src/innards/generator/clips.py`: in `_record`, delete the `if stages.synthesize.__module__...` block, then `_as_gears`. In `truth`, after `"recording"`, add `"voice": asdict(Voice.ordinary(seed if machine_seed is None else machine_seed)),` with `from ..acoustics import Voice`.
- `tests/test_generator.py`: delete `test_a_planetary_set_sounds_at_the_tooth_count_of_its_meshes` and `test_the_truth_lists_only_what_the_sound_really_had`, which are about that block. With this sound switched in, the file's other sound tests pass.
- `src/innards/mechanism.py`, `mesh_orders`, add to the docstring: "For a planetary set this is how often teeth meet. A still phone hears lines beside it, at multiples of the number of planets."
