# 13 Safety

Done by the lead session on December 24, 2026, and reviewed by an agent that didn't write it.

**What works**
- `src/replicore/media.py` limits file size, length, frames, picture size, sound rate, channels and decoding time, and names the formats and codecs it accepts. `.venv\Scripts\python -m pytest tests/test_safety.py` runs the tests, most of them attacks with real files: 122 when this job landed, and more since.
- Before this, a text file listing other videos and renamed to `clip.mp4` was opened, and the decoder read whatever it named. It's refused now.
- A 3 KB file could make FFmpeg use over 1 GB just by claiming millions of samples. The first review found this. The first fix searched the header for table names, and a second review got past it in four ways, using up to 353 MB. It also refused honest uncompressed sound longer than 104 seconds. `src/replicore/mp4.py` now walks the header box by box and refuses anything it can't account for exactly. The second reviewer's files now cost at most 16 MB, and none of 1,547 randomly damaged headers cost more than 22 MB. A third review found two more ways, a text track counted as sound and a track with two chunk tables. Both are fixed and tested, along with 3,612 combinations of track type and codec. The most an accepted file cost in any of this is 101 MB, for one that claims just under the limit of 3 million samples.
- `clip.json` is checked field by field, and the error names the field.
- The viewer's server knows a fixed list of files, refuses requests that arrive under another site's name, and tells browsers not to let other sites frame or read it.
- Answers on five synthetic clips are identical to before, and the viewer still loads and turns a two-stage twin.

**What doesn't**
- The time limit is checked between frames, and opening a file isn't timed. A decoder that hung inside one step would not be stopped. Nothing here has made it hang.
- A cap on memory was tried and dropped. FFmpeg carries on silently when it can't get memory, so the cap hid the attack instead of catching it.
- The page has to allow `unsafe-eval`, because MuJoCo's browser package builds its functions from strings. Scripts still load only from this server.
- The simple tracker can use several GB on a 10-minute or a 4K clip, and the simple listener about 2.6 GB on 10 minutes of sound at 96 kHz. Jobs 03 and 04 replace them, and each has a memory limit now.
- Not tested: a MOV that points at another file for its data (FFmpeg refuses by default), clips trimmed on the phone, HDR, and any file from a real phone. The strict header check could refuse a phone's file for an oddity we haven't seen. Those belong to job 14.
