# 03 Video: design

Written before the job by a helper that only read. Treat it as a starting point: change what turns out wrong, and say so in your results.

**Decisions from the lead**
- **Speed:** aim for 3 s of CPU time for a 10-second clip. The brief now says so too, so ignore the 5 s and 8 ms that sections 1 and 6 quote from its old version.
- **Which way up:** `Clip.frames` now turns films the way a player shows them, and clicks are in that picture. If you decode frames yourself, use `media.turned` on the first frame. It also says which way the rolling shutter ran: in a film turned a quarter it runs across the picture, and in one turned upside down it runs from the bottom up.
- **Slides** are measured in radii of the part, because no clip gives a scale. Set `AngleTrack.direction` to the way the position grows. That's also what marks a track as a slide, and its `turns` is then 0.
- **Done on `main`:** `AngleTrack` has `end_to_end`, and the ratio uses it when the crank and the output both have it.
- **Play:** score the ratio against the slope of the true angles, as section 6 says. Your honest error goes into service only after job 05 allows for play, or it would rule out the true gears.
- **Parts that stand still:** give the lead the exact changes to `pipeline.py`, `simple/dynamics.py` and the two tests when you land.
- **Clips:** use job 01's generator. It's on `main`.
- **What's slow in the simple tracker** (one synthetic clip): half its time goes into finding the centre, and there every strip is cut twice (`simple/track.py:136-137`). Three decodes take a quarter. Taking the mean of three colours as a plain sum and the median with `np.sort` are 5 and 2 times faster and give the same bits. [Job 12's design](12-speed.md) has the list.

Nothing here has been run. Costs are estimates per frame for two parts at 640×400, 3.6 ms in all. **Aim for 4 ms of CPU, not the brief's 8** (section 6).

## 1. Frames to tracks

1. **Decode once** (1 ms). `media.video_frames`, then `to_ndarray(format="yuv420p")`: brightness, then half-size U and V. Use `cv2.setNumThreads(1)`.
2. **Shake** (0.7 ms). `goodFeaturesToTrack` picks 60 points outside the parts. `calcOpticalFlowPyrLK` follows them from frame 1, so errors don't add up, [starting from the last result](https://raw.githubusercontent.com/opencv/opencv/5.x/modules/video/include/opencv2/video/tracking.hpp). Then `findHomography` with RANSAC, because the picture's edge moves most. `phaseCorrelate` would follow the hand. Shrink 4K first.
3. **Crops** (0.05 ms). Copy a 1.25-radius square per part, following the shake by whole pixels. Shrink to 192 px, or until all crops fit in 400 MB. Centre and tilt can then be fitted without a second decode.
4. **First angles** (0.3 ms). `cv2.remap` to 256 angles × 12 rings of log brightness, U and V. Logs make fixed shading subtractable, so grey marks count too. Subtract the median of 64 frames and match as `simple.track._align` does. Also match unsubtracted, using only pixels that change, and keep whichever explains more: in small movements the median contains the part.
5. **Camera and tilt** (0.5 s a clip). One `least_squares` over 64 frames for lean, focal length, readout and each part's centre. A point on a part is `X = P + R·(ρcosφ, −ρsinφ, 0)`, seen at `middle + f·X_xy/X_z`. The residual is each aligned strip minus their mean. Priors: centre ±6% of the radius, lean ±17°, focal length 0.8 ± 0.15 of the long side (a guess). Start flat and from eight 25° leans. Uncorrected, 30° shifts angles 4° twice per turn. Not `fitEllipse`: [a circle's centre doesn't land on the ellipse's centre](https://arxiv.org/abs/1902.04541). That costs about 4° more, once per turn.
6. **Final angles** (0.5 ms). Remap with the fitted camera, remake background and template, then two robust Gauss-Newton steps, separately for inner and outer rings. Combine them by information: summed weight × slope².
7. **Unwrap** by speed × real time step, from file timestamps. `t` is frame time plus readout × centre row / height.

- **Blur** is centred, so it costs contrast, not angle. Fit a gain per frame.
- **Rolling shutter:** bend the map by speed × row time. A given `readout_s` is a typical figure: ±30%. None: 12 ± 10 ms.
- **Hand:** weight template pixels by 1/(noise² + their own scatter), and mask any off by 4 times that. The hand on the knob then counts for little, except while the forearm hides the crank.
- **Look-alikes:** count repeats from the template's autocorrelation.
- **Slides:** `matchTemplate` while decoding, parabola peak, position along the main axis.
- **Still:** nothing changes, but texture finer than 4 cycles a turn is there. Angle 0, `drift` = the smallest turn it would show.

Left out: lens distortion, parallax, tilted slides, mirrored video, and side shafts (`SPEC.md:55`, missing from the brief: warn).

## 2. Errors

D is the inner rings' angle minus the outer rings'.

- **`sigma`**, per frame: s / (gain × √information), with s measured from D's fast part, because [the theoretical bound is only reached at low noise](https://ar5iv.labs.arxiv.org/html/1602.01541).
- **`drift`**: c × D's slow part, camera error, and readout error × speed variation, in quadrature. D shows a fifth of a centre error and no tilt error, so camera error comes from the fit: `inv(JᵀJ)`, with residuals summed in eight blocks (quarter of the clip × ring half), pushed through to angle. Fit c on tuning clips.
- **Play** moves both ring halves alike, so it cancels in D. Never use output against crank, or smoothness (`simple/track.py:150`).
- **The ratio needs a third number.** Over n turns, a once-per-turn error of w rms shifts a fitted total by about 1.91w/n, and `sigma` by √(12/frames) of itself (my sums). So an honest `drift` makes the ratio's error 6 times too wide at 12 turns. Report `end_to_end`: the line-fit shift from camera error, plus c·√(6 × mean power of D's six slowest Fourier bins).
- **`aliases`**: with m repeats, readings differ by 1/(m × frame gap) turns a second. List all up to 20 turns a second, none below 0.1%. Score them by how sharp odd marks come out and by smoothness. From rest, the others share 2%. Soften by one tuned constant.

## 3. When it can't follow

- **Drop a frame** with under 10% of the usual information, `sigma` over 3°, or ring halves over 5 sigma and 2° apart. Otherwise keep it: gaps smear `listen`'s tones.
- **Lost count:** if a gap leaves a quarter of a repeat in doubt, keep the longer side.
- **Give the part up** when under 30% of frames survive, the halves differ by over 10° rms, or it's static and plain. Between 2 and 10°, a steady clip's part must turn in step with the crank.
- **Warn** with part and cause: hidden, blurred, dark, plain, look-alike, count lost, or background too plain.

## 4. Tests, in order

1. A 5° rocking output is followed within 0.5°.
2. A still part gets 0, despite nudge, fade or hand.
3. A forearm over the crank loses no turns.
4. 30° of tilt: under 0.6° rms.
5. A 1:64 output survives 0.7 px of shake.
6. 20 ms of shutter, given or None: under 0.2° more.
7. A grey mark on grey is followed.
8. Twelve spokes list the true speed, and first from rest.
9. Uneven or missing frames lose no turns.
10. Play leaves `sigma` and `drift` unchanged.
11. A slide is followed. Today it vanishes without a warning.
12. A rotated file gives the same angles.
13. Blurred, plain, dark and hidden parts warn.
14. One decode, bounded crops.

## 5. Measure first

1. CPU for steps 1 and 2. Over 2 ms, halve the points.
2. Whether one small sticker at 30° pins down lean, focal length and centre. If not, those miss 0.6°.
3. Whether D and camera error predict the true error.
4. Decoder memory at 4K (`media.py:70`).

## 6. Contradictions, gaps and shared changes

- **Speed.** `03-video.md:35` calls 5 s per 10-second clip half. The simple tracker's 4.8 s (synthetic) is for 8 seconds, so half is 3 s, and `12-speed.md:16` needs 2.4 s.
- **Ratio.** `03-video.md:32` and `:33` can't both hold through `simple/search.py:65`, which never averages `sigma` down. Give `AngleTrack` `end_to_end: float | None = None`. Where both have it, line 65 becomes `error = np.hypot(output.end_to_end, slope * crank.end_to_end)`.
- **Play.** Score line 33 against the true angles' slope, or play counts as tracker error. `QUEUE.md` already wants job 05's allowance for play first.
- **Still parts** now return tracks. `pipeline.py:20` should count only `t.turns >= 0.2`, and `simple/dynamics.py:18` skip parts that move less than their error, because line 50 divides by the ratio. `test_pipeline.py:336` and `:402` need new assertions.
- **Rotation.** `clip.py:92` ignores `frame.rotation`, and `clip.py:31` doesn't say which way up clicks are. I suggest as displayed.
- **Slides.** `evidence.py:14` wants metres, but nothing gives a scale. I suggest part radii. `pipeline.py:44` refuses sliding outputs.
- **Aliases.** `evidence.py:22` is exact only for even frames. No stage reads them yet.
- **Generator.** `03-video.md:25` is out of date: use job 01's. Interpolate its first-row truth to `track.t`.
