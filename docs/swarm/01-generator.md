# 01 Generator

Everything else is measured on synthetic clips, so they have to be as varied and as badly filmed as real ones. The simple generator makes one or two spur meshes, cranked steadily, filmed straight on from a tripod.

**Your files:** `src/replicore/generator/`, `tests/test_generator.py`, `benchmarks/generator.py`.

**Read:** the sections on video and phones in `docs/RESEARCH.md`.

**Build**
- `random_case(seed, level) -> (Mechanism, Shot, Camera, Recording)`, with five levels:
  1. one mesh, filmed well
  2. two meshes, round ratios as often as odd ones, mild shake and tilt
  3. three meshes, idlers, internal and crown gears, chains, belts and friction wheels
  4. planetary sets, one-way clutches, and layouts copied from a salad spinner, an egg beater and a bike
  5. crank-sliders and four-bars, and everything filmed badly at once
- Gears have to fit: no overlaps, inside the case, visible shafts where a real machine would have them. Don't favour coprime teeth. Real kitchen tools use pairs like 32:8 and 50:10.
- `make_clip` with the signature in the spec, for every `Action`: steady, slow, reversing, coasting, output held, and a hung weight. Include play, friction and inertia, and record them in `truth.json`.
- A hand model: speed that drifts, dips once per turn, and starts from rest.
- A camera that obeys every `Camera` field: tilt with real perspective, shake, rolling shutter, motion blur, exposure and compression. Vary how parts look. Some have a sticker, some have identical spokes, and some are nearly plain.
- `clip.json` part positions with the error a person's click would have, up to 10% of the radius.
- Call the sound generator as `stages.synthesize`, so job 02's version drops in.

**Done when**
- Without play, every simulated shaft follows `Mechanism.motion()` within 0.1° at every level, over 200 random cases, with no blown-up simulations. The simple version's coupling is soft and drifts by up to 2° under load. Job 08 has measurements on this, so compare notes.
- Lost motion on reversal matches the play you set within 2%, and coasting matches the closed-form curve within 1%.
- A known point on a tilted part lands within 0.5 px of where the maths says.
- An 8-second clip at 640×400 and 60 fps takes under 25 seconds in one process.
- One command makes a contact sheet of 20 cases across all levels, and you've looked at it.
