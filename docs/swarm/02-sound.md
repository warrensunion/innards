# 02 Sound

Clean synthetic sound flatters us. If the fake recordings are too kind, every score in this project means nothing on a real machine. Make gear noise that is hard for the right reasons.

**Your files:** `src/replicore/acoustics/`, `tests/test_acoustics.py`, `benchmarks/acoustics.py`.

**Read:** the design in [notes/02-sound.md](notes/02-sound.md) first, with the lead's decisions at the top. Then the sections on gear sound and phone audio in `docs/RESEARCH.md`.

**Build** `synthesize(mechanism, t, angles, recording, seed, machine_seed=None)`, in layers:
- Tooth contacts placed by shaft angle, with short force pulses that grow with speed.
- A ringing case with many damped modes, and a smooth hum from the changing stiffness of the mesh.
- Rattle while the load is light enough for the teeth to separate.
- Sound for every coupling: planetary sets, chains, clutch clicks, and silence from belts.
  - Job 01's generator can already make every coupling in `src/replicore/mechanism.py`, with play, uneven cranking and clutches that let the output run on. It calls you with the angle of every shaft, so use those and don't work the motion out again. Until you land, it can only pass on pairs of toothed gears.
- The traps that fool tooth counting, each one adjustable: two contacts per tooth, alternating strong and weak teeth, eccentric gears, a case that rings at twice the mesh tone, and extra tones from rough machining.
- The recording chain, obeying every `Recording` field: room, background noise, bumps, a noise suppressor, automatic gain, and a phone microphone's response. The file writer does the AAC encoding. Leave `delay_s` to job 01's generator: it asks you for a longer sound and cuts the clip out of it, because a delay filled with silence gave the answer away. You'll be called with `delay_s` at 0 and times that start before 0. The simple version also ignores `suppression_db`, and that one is yours.

No published recordings of hand-cranked plastic gears turned up, so mark every parameter as measured, taken from a paper, or guessed. Write a short list of recordings that would replace the guesses.

**Done when**
- Mesh lines and sidebands land within 0.01 orders of theory for 100 random mechanisms.
- Each `Recording` field can be measured back from the output: noise within 0.5 dB, echo time within 10%, and suppression within 1 dB.
- Ten seconds of sound takes under 3 seconds to make.
- Your results have a table showing how often the simple pipeline gets the top group right with each trap and each degradation on its own, on 20 held-out mechanisms each. That table tells everyone what is hard.
- A few examples are written as WAV files to `data/`, with the command that makes them, so a person can listen.
