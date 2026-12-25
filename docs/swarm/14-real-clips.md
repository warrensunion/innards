# 14 Real clips

Get ready for the first real machine. Warren should be able to drop a file in a folder and get either an answer or a sentence saying what to film differently.

**Your files:** `src/innards/intake.py`, `tests/test_intake.py`, `docs/FILMING.md`. The lead adds the command to `cli.py`.

**Read:** the sections on phones and on what can be worked out from outside in `docs/RESEARCH.md`, and job 13's limits.

**Build**
- A drop folder, `clips/`, kept out of git. Each new file becomes a clip folder with the original untouched. Killing it halfway never loses or doubles a clip.
- What phones really write: MOV and MP4, H.264 and HEVC, HDR, rotated video, changing frame rates, mono, stereo and surround sound, slow motion in both styles, clips trimmed on the phone, and clips with no sound. Never guess `slow_motion`. Ask, and say how to find out.
- A step where a person clicks the crank and the output on the first frame.
- Errors that say what's wrong and what to do about it, without a traceback.
- `docs/FILMING.md` has a first draft from the lead. Check every setting it names against the phone maker's own help pages, and keep it to one page.
- A phone sound test: a one-minute WAV of steady tones and clicks at known pitches and levels, and a command that reads the phone's recording of it and says what the camera app did to the sound.

**Known ways to get a raw traceback** (a review found these on 24 December). Each needs a failing test and a message that says what to do:
- A clip marked `"use": "score"`: `ValueError` in `pipeline.py`.
- A coasting clip where nothing moves: `LinAlgError` in `simple/dynamics.py`.
- `--out` set to the clip's own folder: `PermissionError` in `cli.py`.
- `demo --teeth 0,15` and `--teeth a,b`.
- A steady clip where nothing moves doesn't crash, but hadn't finished after 55 seconds. Refuse it early, because there is no ratio to work out.

**Done when**
- One synthetic clip re-encoded into every format above gives the same answer as the original, or a clear reason why not.
- Someone who has never seen this repo can follow `FILMING.md` without a question. Have a fresh agent read it and list what's unclear.
- Nothing in the code, page or messages claims that it works on real machines.
