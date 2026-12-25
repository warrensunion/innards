# 15 Belts

Make the whole pipeline honest about belts, open and crossed. Jobs 01, 02, 05 and 08 gave belts basic support. Nobody has checked a belt machine from clip to twin.

**Your files:** `benchmarks/belts.py`, `tests/test_belts.py`. Jobs 15 to 17 run one at a time, after the stages are finished, so you may also edit any stage package, for belts only.

**Read:** the design in [notes/15-to-17.md](notes/15-to-17.md) first, with the lead's decisions at the top. Then "What can and can't be worked out from outside" in `docs/RESEARCH.md`, and the results pages of jobs 01, 04, 05 and 06. Run `python benchmarks/limits.py`.

**What makes belts hard**
- A belt makes no tooth tone, and its ratio isn't made of whole numbers. That alone proves nothing: with the ratio known to 0.1%, 87% of random belts also fit some pair of gears (our calculation).
- Silence is weak evidence, since a phone can miss a quiet gear too.
- **Slip is strong evidence.** Gear teeth can't slip, so the output stays locked to the crank forever. A belt's output falls behind, a little more every turn. One clip can't show that, because steady slip looks like a slightly different ratio. Two clips with different loads can. Find a sourced figure for how much round and flat belts slip at hand loads. Don't guess one.
- A belt's seam may thump once per trip round the pulleys. That gives the pulleys' sizes compared with the spacing between the shafts, and never in metres, because a clip has no scale.
- A toothed belt behaves like a chain: it has a tone and doesn't slip.

**Build**
- Slip in the generator that grows with load, and a seam that can be loud, faint or missing.
- Belts, gears and mixed trains compared fairly in `weigh`. Slip has to be told apart from tracking drift and from a one-way clutch.
- Pulley sizes reported as a ratio with an error bar, and compared with the shaft spacing only when the seam was heard. Never as tooth counts.

**Ask the lead for** belt length, slip that grows with load, and an action for a clip with a finger dragging on the output. `Mesh` already has crossed belts, any size, and a fixed slip.

**Done when,** on 100 new synthetic belt machines, half of them mixed with gears
- The true layout is in the top group at least 95% of the time, and claims near 90% are right 85 to 95% of the time.
- On 100 geared machines, a belt is the confident answer (over 50%) at most twice.
- Your results show how both change with slip, from none upwards. With no slip and no seam, the right answer is often "can't tell", and that counts as right.
- The main benchmark's scores haven't dropped.
