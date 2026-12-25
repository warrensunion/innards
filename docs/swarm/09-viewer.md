# 09 Viewer

This is what people will see first: the clip on one side, the machine's insides turning on the other, and a crank they can grab. The simple viewer shows one twin with an x-ray slider and a draggable crank.

**Your files:** everything in `viewer/`.

**Read:** the design in [notes/09-viewer.md](notes/09-viewer.md) first, with the lead's decisions at the top.

**Build**
- Clip and twin side by side, in step. The twin's crank follows the angle tracked in the clip, and scrubbing the video moves both.
- X-ray that reads clearly: the case fades, hidden gears stay solid, and each gear shows its tooth count.
- Every likely mechanism, with its probability. Choosing one swaps the insides, so a person sees that several fit. Say plainly when they can't be told apart from outside, and when the answer may be none of them.
- What was measured and what was assumed, in words a visitor understands.
- The next clip to film, when the run has advice.
- Every coupling: planetary sets, internal and crown gears, chains, clutches and linkages, with teeth that visibly mesh.
  - Internal gears don't today, from reading `meshPhase` in `gears.ts` (not checked on screen). The ring's outline has its gaps where a gear has its teeth, so neither gear of an internal pair should get the half-tooth turn. And when gear a is the ring, the contact point is on the side towards gear b, not away from it. Drawn that way, a 50 and a 14 still overlap a little, so the ring's gaps need to be wider too.
- Turning by mouse, touch and keyboard, with the resistance and play of the real machine.
- A phone-sized layout, and reduced motion respected.
- A build that also works as static files from any folder, for the portfolio.

It's built with TypeScript, three.js and the official MuJoCo package for browsers. Keep the simulation there, so what turns is the real twin. Clip angles, measurements and advice are in `view.json`. If you need more in the run folder, ask the lead, and use a hand-made file until then.

**Done when**
- One and two meshes, a planetary set, a clutch and a crank-slider each load and turn. Write their `twin.json` by hand until job 08 is done.
- Teeth never visibly overlap at any angle for 20 random gear pairs. Check this in code.
- Clip and twin stay within one frame of each other through play, pause and scrub.
- It holds 60 frames a second on this laptop's Intel graphics when nothing else is running, and starts in under 3 seconds.
- `npm run build` has no type errors, and you've driven every control in the built-in browser.
- Screenshots of the main view at desktop and phone size are in your results folder, under 300 KB each.
