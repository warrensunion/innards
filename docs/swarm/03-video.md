# 03 Video

Get the angle of every visible part from footage a person would really shoot. The simple tracker is within 0.3° on a still camera facing the machine, and hasn't been tried on anything else.

**Your files:** `src/replicore/video/`, `tests/test_video.py`, `benchmarks/video.py`.

**Read:** the design in [notes/03-video.md](notes/03-video.md) first, with the lead's decisions at the top. Then the section on video tracking in `docs/RESEARCH.md`.

**Build** `track(clip) -> Evidence`:
- Undo camera shake, using the background.
- Undo tilt. A 30° tilt shifts angles by up to 4° twice per turn. Work the tilt out from the part itself.
- Time every measurement by its row in the picture as well as its frame, using `readout_s`.
- Find each part's true centre from a click up to 10% of the radius off.
- Follow parts with spokes or teeth that look alike. Report every speed that would look the same in `aliases`, with probabilities, and never choose silently.
- Track slides as well as rotations.
- Give honest uncertainty: `sigma` for random error and `drift` for error that lasts.
  - The simple tracker always says 0.5° of drift, which is a guess. It makes the gear ratio's stated error 18 times too wide on the 25 tuning clips and 12 times too wide on 44 others (synthetic, a still camera facing the machine). Measured by comparing each clip's ratio with its true one.
  - Don't just shrink the number. Those clips are the easiest kind there is, and a real phone will do worse. Work `drift` out from each clip.
  - What it buys: on 12 tuning clips, a ratio error 10 times tighter left the odds almost the same and cut the candidate list by about 3 to 10 times wherever it was long. So it barely helps accuracy, and the speed it can save is small too: on clip 100, search and odds together take about 1.1 of 6 CPU seconds. It can't separate machines with the same ratio, such as a single pair and the same pair followed by a 1:1 pair.
- Say in `warnings` when a part is too blurred, plain, dark or hidden to trust.
- Read real phone files: rotated video, changing frame rate, dropped frames and `slow_motion`.

Use classical methods. The research found no CPU timings for neural point trackers. A rough estimate is 0.1 to 0.9 s per frame, and they are coarser.

Film with job 01's generator, `replicore.generator`. It does tilt, shake, blur, rolling shutter, hands and uneven frame times.

**A part that stands still.** In `hold_output` and `hang_weight` clips a part may not move at all. The simple tracker takes away everything that stays put, and used to read what was left, which is noise, as turning: on a frozen picture it said the output had turned 0.5 to 1.4 times, give or take 0.04° in the noisy ones (synthetic). How well the picture agrees with itself didn't settle it: a sticker much like what's behind it scored 0.4 with the right angle, and one lost behind an arm scored 0.67. Turning in step with the crank did, on 80 small synthetic clips, once the crank had gone round: before that, a light that fades over two still parts makes both seem to turn together. It still misses a turn lost in the first or last 5% of a clip, or half a turn anywhere, and refuses a 1:64 output when the phone shakes by 0.7 pixels. It now leaves out any part it can't follow and says so in `warnings`, and `pipeline.py` counts on that: it refuses a steady clip without a crank or an output, and skips the play or friction in the others. Leaving a part out also throws away small movements. The simple tracker is 5 to 34° off for anything that turns less than a fifth of the way round. Yours should follow those, because play shows up as exactly that, and give a part that stands still an angle of 0 with an honest error.

**Done when,** on 40 held-out clips
- Facing the machine: error under 0.2° rms, and under 0.1° for the part that repeats once per turn.
- At 30° tilt with 2 px of shake and 20 ms of rolling shutter: under 0.6° rms.
- The true angle is within one `sigma`-and-`drift` error bar 60 to 76% of the time.
- The gear ratio's error, divided by its stated error, has an rms of 0.8 to 1.25, facing the machine and tilted, counted separately. Today it's about 0.06.
- The true speed is always listed in `aliases`, and has the highest probability in 90% of clips that start from rest.
- A 10-second clip at 640×400 and 60 fps takes under 3 seconds of CPU time. The simple tracker needs 4.8 for 8 seconds (synthetic), so that is half, and most of this project's speed target. The target is only met if video takes about 1.9 s for 8 seconds, which is the design's 4 ms a frame, so aim for that.
- A 4K clip and a 10-minute clip each use under 1 GB of memory. The simple tracker keeps up to 71 whole frames and 69 KB per part for every frame, which is over 2 GB for either.
- Your results compare you with the simple tracker on every condition.
