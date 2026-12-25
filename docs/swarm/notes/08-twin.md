# 08 Twin: design

Written before the job by a helper that only read. Treat it as a starting point: change what turns out wrong, and say so in your results.

**Decisions from the lead**
- **New on `main`:** `Linkage.phase` was described backwards. It's where the input link points when its shaft reads 0. `Linkage.branch` says which of the two ways a four-bar goes together. Start the twin from both.
- **Belts and friction wheels go in `pulleys`,** not `gears`, because they have no teeth. Their sizes needn't be whole, and a belt can be `crossed`. The key is in `docs/SPEC.md`.
- **Slides:** give the shaft `slide`, as `docs/SPEC.md` says, or nobody can lay the twin over the film. Job 17 will add linkages that don't lie along +x, so keep that angle in one place.
- **Start with section 6, number 1.** Everything else rests on the `discrete` integrator holding up on 300 machines. If it doesn't, stop and say so in your results before building the rest on it.
- **The 1° target stays.** Report the worst error and the rms, and put what the true numbers score beside both. If even those miss 1°, that shows what the clip allows. It isn't a reason to move the target.
- **Formats** are in `docs/SPEC.md`: the new keys in `twin.json`, whole models for the alternatives, and how to let go of the crank. Job 09 reads them, so ask before you change one.
- **Done on `main`:** hidden gears no longer collide. `Evidence` has `weight` and `inertia`, and `AngleTrack` has `centre` and `radius`, which stay None until job 03's tracker is in. Cope without them.
- **Friction:** don't lump it at the crank, as the brief says to. Section 3 shows why.
- **The inertia split is a guess.** List it in `assumed`, and report how the output's error changes when the guess is wrong.
- **Give the lead the lines for** `Posterior.fitted`, `Solid` in the generator's layout, and pinning MuJoCo to 4.2.
- **Botyard:** write down that a twin must keep its own integrator. Don't edit botyard.

"Synthetic" numbers come from short checks on tiny models. Lines are `main` at `4cae7ab`.

## 1. Couplings

**The blow-ups come from the hand.** Under `implicitfast`, its damping fights the gear constraints. 24 trains, 1 s, 0.05 N m at the output (synthetic):

- the brief's second row: 1 blew up (the brief saw 8), worst error 12.7°
- same, but the hand a plain torque: none, 0.002°
- `discrete`, same hand: none, 0.001°

Use `timestep="0.001" integrator="discrete"`, `solref="0.001 1"` and `solimp="0.9999 0.9999 0.001 0.5 2"`, [the hardest allowed](https://mujoco.readthedocs.io/en/stable/modeling.html). Tendon limits and friction take the same values, as `solreflimit`, `solimplimit`, `solreffriction` and `solimpfriction`. `discrete` [solves damping and constraints together](https://mujoco.readthedocs.io/en/stable/computation/index.html), and is marked "subject to change".

| Coupling | Elements |
|---|---|
| Pair without play, belt, friction wheel | `equality/joint`, `polycoef="0 ratio 0 0 0"` |
| Pair or chain with play | limited `tendon/fixed`: 1 on a, −1/ratio on b, `range` ±play/2 |
| Planetary | the same: sun 1, ring R/S, carrier −1−R/S, no ground. Without play, `equality/tendon` |
| Clutch | tendon direction·(b−a) with a `general` actuator: `gainprm="0" biastype="affine" biasprm="0 0 -100" forcerange="0 1e9"` |
| Linkage | rod hinged on the crank pin, `equality/connect` between sites, `solref="0.0002 1"`, joint `ref` = `motion(0)` |

- **Clutch:** not a tendon limit, which would make the crank catch up every turn the output ran ahead. This one slips 0.0005 rad/s at 0.05 N m (synthetic). A 1,000 N m cap blew up.
- **Friction:** joint `damping` and `frictionloss`. Default settings creep 0.5° in 5 s (synthetic).
- **Inertia:** an `inertial` centred on each axis, so made-up parts don't pull the crank round.
- **Reversal or hard stop:** gaps close without bouncing, but overshoot by about 1 ms of travel.
- **Hand:** first actuator, `kv` = inertia/0.03, `group="1"`. At `ctrl` 0 it brakes. To let go, set `model.opt.disableactuator = 2`.
- **Browser:** same angles to 1e-9 on four twins, at most 46 ms per simulated second (synthetic). No callbacks, so all physics goes in the XML.

## 2. Layout

**Known from video:** the output's direction from the crank, and the visible parts' sizes against that distance. **Made up:** metres, tooth size, depth, hidden shafts' places, the case.

1. The generator's `arrange(m, default_rng(0))` stacks couplings in slots and rejects overlaps. 120 of 120 random two- and three-stage trains fitted (synthetic).
2. Rotate it until the output lies the right way. Size the outside parts from the video.
3. Draw the case round the result, and planets as geoms fixed to the carrier.

If the video shows one axis but the tooth sums forbid it, draw two and say so.

**Marking:** `position_from` ("video" or "assumed") on each shaft, `size_from` on each gear.

## 3. Fitting

**Play** (`reverse`, `hold_output`): at equal crank angles, compare the output going forward and back. The difference over the ratio is the play, and errors that repeat each turn mostly cancel. Fit a delay between the parts too: 10 ms at 0.3 turns/s looks like 2° of play, but it grows with speed. Sigma is the scatter between strokes over √strokes. If strokes disagree, only warn. Put it all in the last toothed coupling.

**Friction** (`coast`): ω′ = −c − vω until it stops, so the angle has a closed form. Fit angle, start speed, c, v, and sines once and twice per turn. Start at the earliest moment after peak speed that fits as well as the last half. Multiply the covariance by the residuals' correlation time.

**Inertia** (`hang_weight`): I = m(gR − R²ω′)/(ω′ + c + vω), fitted from release to landing. With c and v to 5%, I comes to 0.4 to 3% (my calculation). The run-on after landing counts as a coast.

**Motion alone can't separate** friction torque from inertia, play from springy shafts, or where in the train the play and inertia sit. Nor c from v, unless filmed to the stop: errors correlate at −0.98, or −0.999 with 30% filmed (my calculation).

**Don't lump friction at the crank,** as the brief says, or the output floats in its play. Split inertia 45% crank, 45% output, 10% hidden (guess), with friction that slows every shaft alike. Mean output error, 20 clips of 10 machines (synthetic): true split 0.11° rms, shared 0.47°, all at the crank 0.64°, ratio only 0.83°.

**Clutch:** the output's coast gives its own c and v, not its inertia.

**Handing on:** `build` writes `Posterior.fitted` (section 7) to `twin.json`, and the rest to `assumed`.

Left out: belt slip, crank weight, inertia with a clutch.

## 4. Held-out check

In a copy, give the crank `armature="1000"` and set its speed each step to follow the smoothed track. After release, use the real model and let it run.

A fair score:
- True angles if synthetic, else the track with its error.
- One free constant, within the play, for the unknown start.
- Rms and worst per action, beside the ratio alone.
- Right-teeth machines separately. Wrong teeth drift by ratio error × turns.
- For coasts, error against time since release.

## 5. Tests, in order

1. An internal pair turns fully.
2. 24 trains stay within 0.05° under load.
3. Lost motion equals the play set, in all six planetary seats too.
4. A clutch overruns three turns, then grips at once.
5. Loops close within 0.05 mm at 4 turns a second.
6. A let-go twin coasts like the closed form.
7. Noisy tracks, one 10 ms late, give back known play, friction and inertia.
8. A fall without a coast gives no inertia.
9. Nothing overlaps, and made-up positions are marked.
10. `twin.xml` loads alone, and `assumed` lists exactly what wasn't measured.

## 6. Measure first

1. Section 1's settings on 300 machines. None of 60 without play or 30 with it blew up (synthetic).
2. Whether job 03's tracks give play to 0.1°.
3. Fit error over sigma (aim: 0.8 to 1.25).

## 7. Contradictions, bugs and shared changes

- **Bug today, `simple/mjcf.py:55`:** hidden gears collide, so internal pairs jam: at most 1° of crank in 2 s, three of three (synthetic). Add `contype="0" conaffinity="0"`.
- **`08-twin.md:30`:** even true numbers strayed over 1° in 4 of 20 clips, at most 0.65° rms (synthetic). Make the target rms.
- **`pipeline.py:18`:** the weight never reaches the fit. Give `Evidence` a `weight` (kg, m), filled from `clip.info`, and `inertia: Measured | None`, and extend `evidence.py:103`. `AngleTrack` needs `centre` and `radius`.
- **`posterior.py:28`:** no room for errors. Add `fitted`: play, viscous, coulomb, inertia, the output side's two, and a correlation. `mechanism.py:48` can't tell no play from unknown.
- **`generator/layout.py:27`:** `Solid` needs `shaft` and `coupling`.
- **`simple/dynamics.py:59`** fits from peak speed, when the hand may still push.
- **`simple/track.py:21`** drops held-output clips. `SPEC.md:24` omits them, and `SPEC.md:81` how to let go.
- **`FILMING.md:28`** has no hung weight, so real inertia stays made up.
- **`pyproject.toml:7`:** pin `mujoco==4.2.*`.
- **`cli.py:119`** serves one model. Put alternatives' XML inside `twin.json`.
- **Job 09:** `main.ts:63` crashes on a grounded gear, `:55` pins rods to the world, `:111` rotates slides, `gears.ts:6` expects two gears, `twin.ts:71` runs 2% fast at 60 fps.
- **Botyard** uses `implicitfast`, where 8 of 20 clutch twins blew up (synthetic). It must keep `discrete`.
