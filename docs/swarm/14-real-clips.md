# 14 Real clips

Get ready for the first real machine. Warren should be able to drop a file in a folder and get either an answer or a sentence saying what to film differently.

**Your files:** `src/replicore/intake.py`, `tests/test_intake.py`, `docs/FILMING.md`. The lead adds the command to `cli.py`.

**Read:** the design in [notes/14-real-clips.md](notes/14-real-clips.md) first, with the lead's decisions at the top. Then the sections on phones and on what can be worked out from outside in `docs/RESEARCH.md`, and job 13's limits.

**Build**
- A drop folder, `clips/`, kept out of git. Each new file becomes a clip folder with the original untouched. Killing it halfway never loses or doubles a clip.
- What phones really write: MOV and MP4, H.264 and HEVC, HDR, rotated video, changing frame rates, mono, stereo and surround sound, slow motion in both styles, clips trimmed on the phone, and clips with no sound. Never guess `slow_motion`. Ask, and say how to find out.
- A step where a person clicks the crank and the output on the first frame: the middle of each, and a spot away from it, which gives the size and which way it points.
- Errors that say what's wrong and what to do about it, without a traceback.
- `docs/FILMING.md` has a first draft from the lead. Check every setting it names against the phone maker's own help pages, and keep it to one page.
- A phone sound test: a one-minute WAV of steady tones and clicks at known pitches and levels, and a command that reads the phone's recording of it and says what the camera app did to the sound.

**Already handled by the lead** (tests in `tests/test_pipeline.py`): clips kept for scoring, clips where nothing turns, a coast that never slows down, too few turns to narrow the gears down, sound at 8 kHz, a read-only clip, `--out` set to a folder that holds a clip or can't be made, and impossible `--teeth`, `--seed` or `--port`.

`replicore run` also refuses the same video twice, because every clip counts as new evidence, and two clips from folders with the same name, because their results would replace each other. So the drop folder has to give every clip its own name, and leave out a video it already has. A copy that was compressed again still gets through.

**Done when**
- One synthetic clip re-encoded into every format above gives the same answer as the original, or a clear reason why not.
- Someone who has never seen this repo can follow `FILMING.md` without a question. Have a fresh agent read it and list what's unclear.
- Nothing in the code, page or messages claims that it works on real machines.
