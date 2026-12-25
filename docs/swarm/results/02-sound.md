# 02 Sound

Every number here is synthetic, and none of it says anything about a real machine: we have no recording of one. Checked on working seeds 2100 to 2199. Reported on seeds 2700 to 2999, run once, after the sound was frozen at `FROZEN`. Commands need `PYTHONPATH=src`.

**What works.** `innards.acoustics.synthesize` makes a sound for every coupling the generator draws, from the shaft angles it is given.

| Done when | Target | Measured (synthetic) | `python benchmarks/acoustics.py` |
|---|---|---|---|

**What fools the simple pipeline**

**What doesn't work, or wasn't tested**
- Nobody has compared this with a real gear. A person should listen to the WAV files first: `wav` writes 14 of them to `data/acoustics/wav/`.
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
