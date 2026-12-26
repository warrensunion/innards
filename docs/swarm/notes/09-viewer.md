# 09 Viewer: design

Written before the job by a helper that only read. Treat it as a starting point: change what turns out wrong, and say so in your results.

**Decisions from the lead**
- **`twin.json` will have `pulleys`** for belts and friction wheels, and `slide` on a shaft that slides. Both are in `docs/SPEC.md`. Draw a pulley without teeth.
- **Done on `main`:** the server sends parts of a film, so scrubbing works, seen in Edge. The page is built again when its source changes. A run's files win over the page's. The pipeline writes `view.json`.
- **Formats** are in `docs/SPEC.md`: `view.json`, the keys job 08 will add to `twin.json`, and how to let go of the crank. Read which actuator group `hand` is in, and never assume it.
- **Alternatives** swap in place, as section 1 says. Each brings its own model as text in `twin.json`. Until job 08 writes those, use hand-made ones. When an alternative has no model, list it and say it can't be shown yet.
- **Where the crank points in a real clip** isn't known yet. Leave room for a start angle on each part, and turn the twin from where it stands until there is one. The lead adds it with job 14.
- **Largest machine:** the one in section 4, with 200 hypotheses. If a phone or this laptop can't hold 60 frames a second with it, say which part costs the most.
- **60 frames a second** counts only when you measured it as section 4 says: in a real window, with nothing else running. This laptop is rarely quiet, so if you never get that, say it's not measured.
- **"None of these" can be the answer.** When `none_of_these` in `twin.json` is higher than `group`, say that first, and show the model as the best of the rest.
- **Wording:** "synthetic" must show on every synthetic clip, and nothing may say it works on real machines.

By a helper that only read. † marks numbers from small Node scripts, on synthetic twins or drawn gears. No browser was opened. Lines are `main` at `4cae7ab`.

## 1. The page

1. **Under 1 s:** headline, film and controls, before the physics loads.
2. **By 3 s:** the twin beside the film, from the model's `front` camera. Its case fades once to show the gears. The film loops, muted, with the twin in step.
3. **Below:** one play bar for both, X-ray, Sound, "Quarter turn back / on".
4. **What could be inside:** a drawing per gear set. Choosing one swaps the insides while the crank and wheel carry on.
5. **How it knows:** Measured, Worked out, Made up. Then the clip to film next.

Wording:

- **One answer:** "Most likely 45 teeth driving 15: 96%"
- **Tie:** "7 gear sets fit these clips equally well. This is one of them. Together 98%."
- **Odds inside a tie:** "They differ only by how common we guess each design is."
- **Always:** "None of these: 2%". If that beats the top group: "Probably something RepliCore doesn't know"
- **Beside odds:** "The program's own estimate, unchecked on real machines", plus "Synthetic clip" when it is
- **On the twin:** "Tooth counts are worked out. Sizes and positions are made up."

## 2. The look

Blue, like machinists' marking paint, means "never seen, worked out".

Contrast on the background, `#DDE3E1`:

- `#15212B` text, 12.6
- `#46545E` small text and lines, 6.0
- `#1B3F94` hidden gears, 7.4
- `#5577C4` every second shaft, never text, 3.3
- `#B3321B` the crank, the only thing to grab, 4.8

**Outlines:** solid means filmed, dashed means made-up position.

**Type:** headline and tooth counts in [Bahnschrift](https://learn.microsoft.com/en-us/typography/font-list/bahnschrift), or [DIN Alternate](https://developer.apple.com/fonts/system-fonts/) on Apple. Body in `system-ui`.

**Material:** matt `MeshLambertMaterial`, thin edge lines, sky light, one lamp. One pale tooth per gear.

**Tooth counts:** HTML balloons with leader lines. **X-ray:** fade the case, then the wheel and crank arm, which hide gears today.

**What people remember:** the outside turns on, unchanged, while the insides become another machine.

Avoided: dark dashboard, glow, glass, confidence gauges.

## 3. In step

**Record a take.** Simulate the clip once, storing every joint's position and speed at each tracked time. Play, pause, scrub and loop only look up a row.

- Hand speed = (tracked angle 20 ms ahead − crank angle) / 20 ms. It stayed within 0.3°†.
- Run up for 0.6 s on a cubic ending at angle 0 with the clip's first speed. Slip was 0.03 of a tooth, against 0.68 from a jump†.
- 10 s takes about 0.6 s, at 30 µs a step†. Work in 8 ms slices.
- Row time is [`mediaTime`](https://developer.mozilla.org/en-US/docs/Web/API/HTMLVideoElement/requestVideoFrameCallback) minus the first frame's, over `slow_motion`. It can come one refresh late. Use `currentTime` after `seeked`.
- Sound comes from the same `<video>`. The twin is silent: made-up clicks would look like evidence.

**Dragging** pauses the film and carries on from that row.

- Set `opt.disableactuator = 1`. Today's `ctrl = 0` stops the crank in 13 ms†.
- Each step, `qfrc_applied` = I·(ω²·lag − 2ω·(crank speed − pointer speed)). ω = 2π·6, and I sums `dof_M0` × ratio². It didn't overshoot†.
- Cap the acceleration at 400 rad/s², or 1,500 / the fastest ratio if lower, but at least 5 times dry friction (guesses).
- Never wrap the lag. Draw it, so resistance shows.
- Fixed steps, catching up 50 ms at most. Let go, and it coasts.
- The crank is a focusable slider, 15° per arrow key. The buttons are for [touch screen readers](https://www.w3.org/WAI/ARIA/apg/patterns/slider/).

**Hidden tab:** pause, let go, restart the clock on return.

**Blow-up:** MuJoCo silently resets to zero and carries on†. If `data.time` goes back, or a shaft passes 5 times its ratio's speed, restore the last good row and say the twin broke, not the machine. The second time, show only the film.

**Memory:** 12 more models grew the heap from 18 to 187 MB and emptied older arrays†. Keep one, `.delete()` the rest, fetch `data.qpos` every frame.

## 4. Frame time

Of 16.7 ms: simulation 1†, then guesses: page 1, draw calls 1.5, video 3, GPU 6, spare 4.2.

**Use** one mesh per shaft, `InstancedMesh` for links and planets, pixel ratio up to 1.5. **Avoid** shadows, post-processing, video textures and [`MeshPhysicalMaterial`](https://threejs.org/docs/pages/MeshPhysicalMaterial.html).

**Measure** the built page in Chrome, in front, plugged in, nothing else running, 1920×1200 at 60 Hz. `?measure` spends 20 s each on following, scripted dragging, and swapping under X-ray. Log every frame gap and report the worst of three runs. Pass: 99% under 25 ms, none over 50. Record [GPU time](https://developer.mozilla.org/en-US/docs/Web/API/EXT_disjoint_timer_query) and the chip's name. Then show that a 20 ms stall fails.

**Largest machine:** undefined. I suggest an 80:80 pair, a 60:60 chain and a 34/96 planetary set with 5 planets, and 200 hypotheses.

## 5. Forgotten states

- **Loading:** "Building the twin"
- **No twin:** "No finished run here", and the command
- **Broken file:** check types, numbers, 400 teeth at most. Name the bad field
- **No sound, or film won't play:** say so. The twin still turns
- **One hypothesis:** no drawings row
- **200:** 12 to choose, then "188 more, 3% together"
- **Phone:** stacked. Swiping scrolls, except on the crank
- **Reduced motion:** starts paused and open, no fades
- **No WebGL:** film, drawings, words

## 6. Tests, in order

[`node --test` runs `.ts`](https://nodejs.org/docs/latest-v24.x/api/test.html), but [not parameter properties](https://nodejs.org/docs/latest-v24.x/api/typescript.html) (`twin.ts:44`).

1. 20 random pairs, plus 8:8, 8:16 and 72:80, never overlap, even at full play.
2. Planets mesh with sun and ring.
3. A take stays within 0.5° of its track.
4. Play, pause, scrub, loop and slow motion pick the right row.
5. Lag past half a turn never reverses the crank.
6. A released crank coasts.
7. A blow-up is undone.
8. 50 swaps don't grow the heap.
9. Each broken file gives one clear sentence.
10. Section 1's wording.
11. The five hand-made machines turn.
12. By hand, in the browser: keys, phone, scrubbing, section 5.

## 7. Bugs, gaps, shared changes

**Viewer**
- **Internal gears** (`gears.ts:12`): 14 of 14 pairs overlapped, and 13 still did with the brief's half-tooth fix†. None did with teeth 0.58/0.22 (root/tip, the code's units) and ring gaps 0.8/0.5, from 0.7 module inside the pitch line to 1.2 outside. Thin further by `backlash`.
- `main.ts:156` wraps the lag, so fast drags reverse. `:123` puts the drag plane behind the knob.
- `main.ts:180` never shows `none_of_these`. `:193` prints "undefined" for clutches. `:111` rotates slides.

**Shared**
- **Scrubbing should fail** (untested): `cli.py:132` ignores byte ranges, which [Chrome needs](https://www.tutorialspoint.com/article/HTML5-Video-Tag-in-Chrome-Why-is-currentTime-ignored-when-video-downloaded-from-my-webserver).
- **Old page:** `cli.py:195` builds only when `dist` is missing, so the new page wouldn't show.
- `cli.py:141` lets page files replace the run's. Swap the order.
- **New `view.json`:** `synthetic`, `slow_motion`, tracks, measured numbers, warnings, advice. Nothing calls `advise` today.
- **Alternatives** (`twin.py:69`) need `model`, `shafts`, `gears`, and their files in `cli.py:119` and `pipeline.py:72`. `mjcf.py:28` moves the output, so scale the insides to fit.
- `twin.py:28` drops `axis`, `:50` skips planets, and `SPEC.md:92` doesn't say the best comes first.
- **Real clips:** angle 0 is the first frame (`SPEC.md:43`), so the twin's crank will point elsewhere. `clip.json` needs a start angle.

**Brief**
- Hand-made machines need `twin.xml` too. A limited tendon can't re-engage a clutch after overrunning (my reasoning). Ask job 08.
- "Any folder" means any web address, not a double-clicked file.

**Left out:** dark theme, side-by-side twins, twin sound.
