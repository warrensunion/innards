# 04 Audio

Turn sound into evidence about teeth, including teeth on shafts no one can see. This is where the project is won or lost: a two-stage gearbox leaves a tie that only the hidden shaft's own rhythm, or its geometry, breaks.

**Your files:** `src/replicore/audio/`, `tests/test_audio.py`, `benchmarks/audio.py`.

**Read:** the sections on gear sound, phone audio and what can be identified in `docs/RESEARCH.md`.

**Build** `listen(clip, evidence) -> Evidence`:
- Order spectra against every visible shaft, as the simple version does, with frequency bands chosen for each clip.
- The delay between sound and picture, from the clip itself, with its uncertainty. Crank speed has to vary for this to work, so say when it can't be done.
- Correction of small angle errors that repeat once per turn, using the sound's own sharpness.
- The hidden shaft: sidebands around each mesh tone, spaced at that shaft's speed. Test only the spacings that whole tooth counts allow. Work out how many turns of filming it takes.
  - **Always run a control with perfectly even teeth,** where there is nothing to find. The lead's first test, adding up the level at every multiple of the hidden shaft's speed, looked great and was wrong. The mesh tones are themselves multiples of that speed, and so are the lines they make by beating against each other in the envelope. With the tones removed, over 12 machines (synthetic), it ranked the true hidden gear first out of 73 in 7 with 25% unevenness, 3 with 10%, 3 with 3%, and 2 with none.
- A second method for slow cranking that finds and counts separate clicks per turn.
- A level at every order that later stages can trust. It has to mean the same thing in a quiet clip and in a noisy one.
- `warnings` when the phone seems to have suppressed noise, clipped, or pumped the gain.

If the evidence type needs a new field, for sidebands or click counts, ask the lead early, because job 06 reads it.

**Done when,** on 60 held-out clips from the simple generator, with delays of up to ±60 ms and noise up to the level of the machine. That generator ignores `delay_s` and `suppression_db`, so shift the sound and add the suppression in your own benchmark
- The true mesh order is the strongest explanation of its own harmonics in at least 95% of clips, with half, double and off-by-one errors counted separately.
- The delay is within 5 ms whenever you report one.
- You report how often the hidden shaft is found, against turns filmed, tooth unevenness and noise. If it only works when the gears are unrealistically uneven, say so. That changes the plan.
- You report accuracy at 5 crank turns a second separately. A simulation in the research got only 39 of 60 right there.
- The longest sound the program accepts, 10 minutes at 96 kHz, uses under 1 GB of memory. The simple version needs about 2.6 GB for it (worked out from 15 and 30 seconds of sound).
- A 10-second clip takes under 3 seconds. The project's speed target leaves sound about 0.4 s of CPU time for 8 seconds, so say how far off you are.
