# 13 Safety

Done by the lead session on December 24, 2026.

**What works**
- `src/innards/media.py` opens a clip with the format and codecs named, one file only, and counts size, length, frames, picture size, sound rate and decoding time against limits. `.venv\Scripts\python -m pytest tests/test_safety.py` runs 76 attacks, all with real files.
- Before this, a text file listing other videos and renamed to `clip.mp4` was opened, and the decoder read whatever it named. It's refused now.
- `clip.json` is checked field by field, and the error names the field.
- The viewer's server knows a fixed list of files, refuses requests that arrive under another site's name, and tells browsers not to let other sites frame or read it.
- Answers on three synthetic clips are identical to before, and the viewer still loads and turns a two-stage twin.

**What doesn't**
- The time limit is checked between frames. A decoder that hung inside a single frame would not be stopped. Doing that needs a separate process, which costs about a second per clip, and nothing here has made it hang.
- The page has to allow `unsafe-eval`, because MuJoCo's browser package builds its functions from strings. Scripts still load only from this server.
- The simple tracker keeps up to 71 whole frames in memory. For 4K video that is about 2 GB. Job 03 replaces it and now has a memory limit.
- Memory use under attack wasn't measured, only worked out.
