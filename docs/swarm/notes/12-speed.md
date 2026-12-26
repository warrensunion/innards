# 12 Speed: design

Written before the job by a helper that only read. Change what turns out wrong, and say so in your results.

**Decisions from the lead**
- **Done on `main`:** `--compare` fails when the two runs share no clips, when some clips weren't compared, or when an answer changed, and it prints p95 beside p50. `code_of` now covers a stage's parent packages and the versions of the installed packages, so your key gets both from it. Python's version, the CPU's name and files that aren't Python are still yours to add.
- **Hook for the cache:** yes. `observe` and `infer` may take an optional `call` that wraps each stage. Send the lead the exact lines for `measure.py` and `inference.py`.
- **One thread for decoding:** only if nobody waits longer for it. Your numbers save CPU but make each 1080p frame take 8.9 ms instead of 7.4 (synthetic). Measure both in turns, idle and busy, and leave decoding alone if a clip then takes longer to come back.
- **`simple/` stays as it is,** even if job 03 never lands. In that case put a faster copy of the tracker in its own folder, and time it against the simple one.
- **The target stays:** half of 5.8 and 7.1 s. The wording in section 6 says what it covers. If it's missed, the results say so and which stage is over.
- **Budgets for the other jobs,** for 8 seconds at 640×400: video 1.9 s, sound 0.4 s, search and odds 0.5 s at p50 and 1.3 s at p95. They're in those jobs' briefs as goals. A stage that is slower but better still lands.

† means measured on December 25, mostly once, with the laptop at 100% load. The rest is reasoned. Tracking numbers come from one clip, seed 100: 8 s at 640×400 and 60 fps (synthetic). Lines are `main` at `d097411`.

## 1. Order of work

| # | Do | Win | Holds for |
|---|---|---|---|
| 0 | Fix the benchmark (section 5) | None, but it proves the rest | Any stages |
| 1 | Stop repeating work in the tracker (section 2) | 4.86 to 2.22 s of CPU, same bits (synthetic)† | Simple tracker |
| 2 | Cache (section 4) | A rerun in about 0.2 s instead of 5.8 (synthetic) | Any stages |
| 3 | Decode and convert on one thread | 12.5 to 9.4 ms a frame at 1080p, same pixels (synthetic)† | Any stages |
| 4 | What the new profile blames, probably the odds | They take 2.1 of 7.3 s on the slowest clip (synthetic, saved baseline) | Whatever is in service |

The target is measured with the cache off.

**Leave `simple/` alone,** because it's the yardstick. Give section 2's list to job 03 before it starts.

## 2. Simple stages only

| Step in `simple/track.py` | Seconds (synthetic)† | Repeated |
|---|---|---|
| Finding the centre, line 77 | 2.32 | Every strip is cut twice (136, 137): 4,440 cuts for 2,220 strips |
| Three decodes, lines 75, 76, 81 | 1.16 | Two of three |
| Strips and spectra, line 84 | 0.99 | Nothing |
| Background and aligning, lines 79, 85 | 0.39 | Nothing |

So the video is decoded three times, but that's 24% of tracking. Finding the centre is 48% (synthetic).

My prototype matched the times, angles and sigmas saved for this clip on December 22, bit for bit†. It made five changes:

- One decode, keeping a crop of each part.
- Each strip cut once per try.
- The mean of three colours as a plain sum: 0.69 to 0.13 ms a strip†. They're whole numbers, so order can't matter.
- The median by `np.sort`: 13 to 6 ms†.
- Conversion on one thread.

**One shared decode** took 0.40 s, against 1.16 for three (synthetic)†. Part of that is the one-thread conversion. For 10 seconds of 1080p at 60 fps, I'd expect about 5.6 s instead of 22 (synthetic, from 40 frames).

**Memory:** the crops took 254 MB (synthetic)†. Ten seconds of whole 1080p frames would take 1.9 GB, and of 4K 7.5 GB. Only 3 GB was free†. So stop at 300 MB. Beyond that, decode twice: count packets to pick the samples (0.004 s, and right on this synthetic clip†), and start over if the decoded count disagrees.

**After job 03 there's nothing left to share.** Its design decodes once, with crops under 400 MB. `listen` reads only the sound, in 0.026 s (synthetic)†. Just test that a run calls `media.video_frames` once per clip.

## 3. Same digits, or nearly

| Same bits† | Not tried |
|---|---|
| Decoder on 1, 2 or automatic threads | HEVC, 10-bit, a damaged file |
| Conversion on one thread, with one shared `VideoReformatter` | 10-bit |
| `cv2.remap` on 1 or 6 threads, or on a crop with the map moved by whole pixels | A part at the picture's edge |
| numpy's FFT with axes swapped, or several frames per call | Another CPU |
| `np.sort` for the median | |

**Only nearly, so list them and don't adopt them:**
- `scipy.fft`: 3 to 4 times faster, off by 1 part in 10 million†.
- Subtracting the background after the FFT, `matmul` for `einsum`, or float32 in line 120: other rounding, or sums in another order.
- OpenCV's colour conversion, fewer samples, smaller pictures.

**To prove one,** compare bytes and dtype on made-up arrays that include 0 and 255, then a SHA-256 of every decoded frame, then `--compare` on 20 clips. Job 03 plans to use `least_squares`, so also compare runs with and without `OPENBLAS_NUM_THREADS=1`.

**No hardware decoding.** It may repair damaged frames differently, it hands a stranger's file to the graphics driver, and it only hides work from the CPU count.

## 4. Any stages: the cache

Cache `track`, `listen` and `infer` (search and odds together, because the list between them can hold 200,000 trains). The rest is instant or writes files. Only `replicore run` turns the cache on.

**Key:** SHA-256 of a JSON list, so fields can't run together.

| Part | In |
|---|---|
| SHA-256 of the media, the folder's name (it's in `Evidence.clip`), every field of the `ClipInfo` in memory | `track`, `listen` |
| Digest of the evidence going in, in order | `listen`, `infer` |
| `code_of` the stage and the cache's reader. For `infer`: `candidates` and `weigh` | All |
| Parent `__init__.py` files, and files in the stage's folder that aren't Python | All |
| Versions of Python, numpy, scipy, av and OpenCV, and the CPU's name | All |

**Hashing** runs at 1.6 GB/s†: 0.13 s for 200 MB, and under 1% of decoding. Size and date aren't safe instead, because a copy can keep both.

**Hold the file** from hashing until the stage ends, with `CreateFileW` sharing only reading. PyAV can still read it, and opening it to write or delete fails with error 32†. If it can't be held, skip the cache.

**Format:** one file per entry: a JSON header, raw array bytes, and a SHA-256 of it all. Nothing in it can run code. Never use pickle or `allow_pickle`. An `.npz` is a zip, which can blow up when opened. `Evidence.save` turns float32 into float64 (`evidence.py:94`, `:99`), so a hit could differ from a fresh answer.

**Reading:** check size (200 MB at most), checksum, key, dtypes against a short list, and shapes against the bytes. Anything wrong is a miss.

**A checksum catches damage, not forgery.** So the folder is always `data/cache`, never an option, and never looked for beside a clip.

**Windows:**
- **Killed, or two programs at once:** write `<key>.<pid>.part`, then `os.replace`. If the target is open, drop yours: it holds the same answer.
- **Full disk, or any `OSError`:** delete the part, say so once, carry on uncached.
- **Truncated:** recompute and replace.
- **Size:** 1 GB. Drop the oldest, skipping open files. Delete parts over a day old.

**Never cache** errors, the checks in `pipeline.run`, `build`, frames or sound. `CodeChanged` should switch the cache off, not stop the run.

**Ways to get an old answer, and the test for each:**

| Trap | Test |
|---|---|
| Clip edited, same size and date | Flip a byte, restore the date: miss |
| Clip swapped during a stage | The stage tries to write to it: refused |
| `clip.json` or folder name changed | Each field in turn: miss |
| Earlier stage changed | Move one angle by the smallest step: `listen` misses |
| Helper, parent `__init__.py` or data file changed | One line in each: miss |
| Package upgraded | Fake a version: miss |
| Stage is a closure, or imports `stages` | Refused |
| Constant patched in memory, as sweeps do | Benchmarks never get a cache |
| Error remembered | The second call runs again |
| Field or dtype lost in saving | Off, miss and hit write identical files |
| Truncated, one byte flipped, wrong key | Recomputed |

## 5. Any stages: measuring on a busy laptop

- **Windows counts CPU time in steps of 15.6 ms.** Use `QueryProcessCycleTime`, which covers all threads.
- **Runs at different times don't compare.** The same FFT cost 0.32 ms in one run and 0.56 to 0.65 minutes later†.
- **So take turns.** Keep two processes and run each clip old, new, new, old. Report the median ratio and its spread. A step counts when new wins on 17 of 20 clips.
- **Time a fixed small job** around each clip. If it moves over 10%, repeat the clip.
- **Two cores are fast and four slow.** The slow ones needed about 11% more†. Pin both processes to the slow ones, then confirm unpinned.
- **Use 20 clips,** plus a 1080p set. A p95 over 8 is nearly the worst one.
- **Count work and peak memory too:** decodes, conversions, strips. Load can't change those counts.

## 6. Is halving realistic?

**Not on today's budgets.** The goal is 2.9 s at p50 and 3.6 at p95. Job 03 may use 3 s for 10 seconds of film, so 2.4 here. The other stages take 1.0 and 2.3 s today. That makes 3.4 and 4.7 (synthetic). Jobs 04 and 05 may use far more: 3 s and 10 s.

It works only if video keeps to its design's 4 ms a frame (1.9 s), sound to 0.4 s, and search with odds to 0.5 s at p50 and 1.3 at p95.

**At 1080p it can't be met.** Decoding 8 seconds once takes about 3.1 s (synthetic), before any tracking.

Keep the target, and say what it covers:

> On 20 clips of 8 s at 640×400 (synthetic), cache off, the stages in service use at most half the CPU of the simple ones, timed in turns in one session, at p50 and p95. Every answer matches the stage as its job landed it. The same ratio is reported at 1080p, with decoding on its own line.

If it's missed, say which stage is over, and by how much.
