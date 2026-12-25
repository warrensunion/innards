# 13 Safety

Done by the lead session on December 24, 2026, and reviewed by an agent that didn't write it.

**What works**
- `src/innards/media.py` limits file size, length, frames, picture size, sound rate, channels and decoding time, and names the formats and codecs it accepts. `.venv\Scripts\python -m pytest tests/test_safety.py` runs 99 tests, most of them attacks with real files.
- Before this, a text file listing other videos and renamed to `clip.mp4` was opened, and the decoder read whatever it named. It's refused now.
- A 3 KB file could make FFmpeg use over 1 GB just by claiming millions of samples. The review found this. The header's tables are now read before FFmpeg sees the file, and the worst file that still gets through costs 177 MB.
- `clip.json` is checked field by field, and the error names the field.
- The viewer's server knows a fixed list of files, refuses requests that arrive under another site's name, and tells browsers not to let other sites frame or read it.
- Answers on five synthetic clips are identical to before, and the viewer still loads and turns a two-stage twin.

**What doesn't**
- The time limit is checked between frames, and opening a file isn't timed. A decoder that hung inside one step would not be stopped. Nothing here has made it hang.
- A cap on memory was tried and dropped. FFmpeg carries on silently when it can't get memory, so the cap hid the attack instead of catching it.
- The page has to allow `unsafe-eval`, because MuJoCo's browser package builds its functions from strings. Scripts still load only from this server.
- The simple tracker can use several GB on a 10-minute or a 4K clip. Job 03 replaces it and now has a memory limit.
- Not tested: a MOV that points at another file for its data (FFmpeg refuses by default), clips trimmed on the phone, HDR, rotated video, and any file from a real phone. Those belong to job 14.
