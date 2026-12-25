# 03 Video

Get the angle of every visible part from footage a person would really shoot. The simple tracker is within 0.3° on a still camera facing the machine, and hasn't been tried on anything else.

**Your files:** `src/innards/video/`, `tests/test_video.py`, `benchmarks/video.py`.

**Read:** the section on video tracking in `docs/RESEARCH.md`.

**Build** `track(clip) -> Evidence`:
- Undo camera shake, using the background.
- Undo tilt. A 30° tilt shifts angles by up to 4° twice per turn. Work the tilt out from the part itself.
- Time every measurement by its row in the picture as well as its frame, using `readout_s`.
- Find each part's true centre from a click up to 10% of the radius off.
- Follow parts with spokes or teeth that look alike. Report every speed that would look the same in `aliases`, with probabilities, and never choose silently.
- Track slides as well as rotations.
- Give honest uncertainty: `sigma` for random error and `drift` for error that lasts.
- Say in `warnings` when a part is too blurred, plain, dark or hidden to trust.
- Read real phone files: rotated video, changing frame rate, dropped frames and `slow_motion`.

Use classical methods. The research found no CPU timings for neural point trackers. A rough estimate is 0.1 to 0.9 s per frame, and they are coarser.

Job 01's generator won't exist when you start, so film with the simple one and add tilt, shake, blur and rolling shutter to its frames in your benchmark.

**Done when,** on 40 held-out clips
- Facing the machine: error under 0.2° rms, and under 0.1° for the part that repeats once per turn.
- At 30° tilt with 2 px of shake and 20 ms of rolling shutter: under 0.6° rms.
- The true angle is within one `sigma`-and-`drift` error bar 60 to 76% of the time.
- The true speed is always listed in `aliases`, and has the highest probability in 90% of clips that start from rest.
- A 10-second clip at 640×400 and 60 fps takes under 5 seconds of CPU time, about half of what the simple tracker needs. That is most of this project's speed target.
- A 4K clip and a 10-minute clip each use under 1 GB of memory. The simple tracker keeps up to 71 whole frames and 69 KB per part for every frame, which is over 2 GB for either.
- Your results compare you with the simple tracker on every condition.
