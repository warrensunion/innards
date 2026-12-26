# 13 Safety

A phone clip is a file from a stranger. It must not be able to fill the memory, run for hours, read other files or run anything.

**Your files:** `src/replicore/clip.py`, `src/replicore/cli.py`, `tests/test_safety.py`. The lead hands the first two over for this job.

**What's open today**
- `Clip.frames` and `Clip.sound` decode whatever they're given. `sound` keeps every sample in memory. Nothing limits size, length, resolution, frame count or time.
- FFmpeg picks the format by looking at the contents, so a playlist renamed to `clip.mp4` could make it open other files or addresses.
- `clip.json` goes straight into a dataclass. A wrong type, a huge number, NaN or a radius of a million is found late or never.
- The viewer's server listens on 127.0.0.1 only, but doesn't check the `Host` header, so a web page could reach it by pointing its own name at this computer.
- Names from files reach the page as text, which is right. Keep a test on it.

**Build**
- Limits in one place, each with a plain sentence that says what to do: file size, length, width and height, frame count, frame rate, channels, sample rate, and total decode time.
- Only the formats phones make: MP4 and MOV containers, named explicitly to the decoder, with local files only.
- Decoding in a process that can be stopped, if a time limit inside the loop can't stop a decoder that hangs.
- Checks on `clip.json` for every field, with errors that name the field.
- A server that refuses unknown `Host` headers and sends headers that stop other sites from framing or reading it.

**Done when**
- Every limit has a test that attacks it with a real file: too big, too long, an enormous picture, a lying header, a cut-off file, an endless stream, a renamed playlist, and a `clip.json` with every kind of wrong value.
- No attack uses more than 1 GB or runs past its time limit.
- A request for a file outside the run folder fails, however the path is written, and so does a request with a strange `Host`.
- A clip called `<img src=x onerror=alert(1)>` shows as that text.
- Normal clips give the same answers as before: `benchmarks/speed.py --compare`.
