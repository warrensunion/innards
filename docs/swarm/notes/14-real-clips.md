# 14 Real clips: design

Written before the job by a helper that only read. Treat it as a starting point: change what turns out wrong, and say so in your results.

**Decisions from the lead**
- **Done by the lead:** the first sound track that can be read is used. `replicore view` finds runs in `predictions/`. A run names the clip it's measuring. `clip.json` takes a `tip` for each part, and `view.json` has `start`.
- **You own** `intake.py`, its test and `docs/FILMING.md`. Give the lead the lines for `cli.py`, for the messages in `media.py`, and for reading Android's slow-motion tag in `clip.py`.
- **Gearbox first.** RepliCore knows no chains until job 05 is in service, so it gives a bike hidden gears it doesn't have. `replicore add` can take a bike's clips before that, but has to say so instead of running.
- **Moving the video** into its clip folder is fine, because the phone still has the original. Try it with a real copy that's still running, by Explorer's own copy function if you can reach it from a script.
- **No claps.** Nothing reads them. Keep the two still seconds at both ends.
- **Never guess `slow_motion`.** When the file's own tag and `clip.json` disagree, refuse and say what each one says.
- **Warren may be using the laptop.** Play no sound and leave no window open while you build. Check the sound test on the file it would play, and the clicks without showing the window.
- **The sound test's limits are guesses** until a phone has been through it. Say that in what it prints.

By a helper that only read. † means tried on tiny made-up files or numbers, so synthetic. No real phone file was tried. Lines are `main` at `b484a15`, which has both branches.

## 1. What the person does

Eight steps, down from about 18:

1. Set up the phone, once.
2. Put stickers on the crank and output.
3. Prop up the phone, lock focus.
4. Film.
5. Run `.venv\Scripts\replicore add bike`.
6. Copy the videos into the folder it opens.
7. For each, type a number and click four times.
8. Read the answer, and commit it.

```
Copy the videos into C:\...\clips\bike, then press Enter.
IMG_0412.MOV is still being copied. Waiting.
IMG_0412.MOV: 34 s, 1080p, 60 fps, sound.
1 steady  2 slow  3 rock  4 coast  5 test: 1
Did filming take about 34 s? [Y/n]
Click the crank and the output in the new window.
Saved as clips\bike\steady.
Working on steady. This takes minutes.
The crank turned 1.0 times a second. If that's wrong, the film was slowed down.
Hidden gears: ...
The program's own estimate, unchecked on real machines.
```

Then it prints the `git` and `replicore view predictions\bike` commands. `test` is saved with `use: "score"` and left out. `steady` goes first, because the viewer plays the first.

## 2. The drop folder

A loose video in `clips/<machine>/` is waiting. A subfolder is a clip.

1. **Copied?** Same size twice, 2 s apart, and `os.rename(f, f)` works. Windows refuses that while a program is writing† (Explorer untested).
2. **Readable?** Decode the first frame and last second. A half-empty file can fail only there†.
3. **New?** Compare size, then `filecmp`, with every clip. Skip `IMG_E0412` beside `IMG_0412`: an edited copy (search summary, not opened).
4. **Ask everything.** Nothing has moved, so Ctrl+C is safe.
5. **Move.** Make `steady.part`, write `clip.json`, rename the video into it, rename the folder to `steady`. Nothing is copied, so there's only one file.
6. **On start,** finish a `.part` that holds a video. Delete one that doesn't.

Names are the action's word, then `steady-2`. The phone's name goes in `notes`. Never delete a video.

## 3. Pointing

The installed OpenCV has no windows. `tkinter` can show its images†. Show the first frame from `Clip.frames`, already turned, shrunk to fit, with contrast stretched for HDR.

Click the crank's axle, its arm's end, the output's axle, its sticker. Draw both circles. Enter accepts, Esc skips.

- **Radius:** the arm's length, and the sticker's distance / 0.7. The tracker looks from 0.3 to 0.95 of it.
- **Direction:** save clicks two and four as `tip`, in pixels. `view.json` gets `start` = atan2(centre y − tip y, tip x − centre x). The twin's crank points along +x at 0, so the viewer adds `start`.

## 4. What phones write

| What | Today | Change |
|---|---|---|
| MOV, MP4, H.264, HEVC, 10-bit HDR, turned, uneven frames, mono, stereo, 5.1, trimmed without re-encoding | Read† | None |
| iPhone 16 on: [two sound tracks, order not promised](https://developer.apple.com/documentation/technotes/tn3177-understanding-alternate-audio-track-groups-in-movie-files) | Refused if the first is unreadable† | Use the first readable |
| No sound | Refused after tracking | Check on arrival |
| iPhone slow motion | Real time† | None |
| Same, edited: [240 became 30 fps in one report](https://developer.apple.com/forums/thread/775350). Samsung Super Slow-mo: no tag, only the middle slowed (next link) | Silently wrong | Ask, refuse |
| Pixel, Samsung slow motion: [captured at 240, stored at 30](https://github.com/deckerst/aves/issues/585) | Right if both factors are 8† | Read the tag |
| ProRes, AV1 | "Not what phones record"† | Name the setting |
| MP4 in pieces (from phones? a guess) | "Not from a phone"† | Say so |

## 5. Slow motion

1. Divide `com.android.capture.fps` by the average frame rate. Within 10% of 1, 2, 4, 8, 16 or 32, use that.
2. No tag, but 100 frames a second or more: 1.
3. Otherwise ask, as in section 1. On "no": "This film was slowed down, and I can't tell how much. Copy the original, or film at normal speed."

`slow_audio` is the same factor if the sound lasts as long as the picture, 1 if it lasts 1/factor as long, else refuse. Always write both.

## 6. Sound test

`replicore sound-test` plays the WAV with `winsound` while the person films the laptop from 30 cm, then reads `clips\sound-test`. In dB of full scale:

- **1 and 58 s:** sweep, 500 to 6,000 Hz in 0.25 s, −6
- **3–15 s:** 311, 733, 1,511, 3,109 and 6,211 Hz together, −26 each
- **17–27 s:** 37 clicks a second of 3 kHz, dying in 0.8 ms, −12
- **29–36 s:** 1,511 Hz for 1 s at −12, −24, −36, −48, 1 s apart
- **51–57 s:** silence

Correlate to find both sweeps. If they aren't 57 s apart within 0.2%, it isn't real time. Compare each pitch with itself:

- **Tones or clicks** over 6 dB weaker at the end: fading.
- **Steps** under 12 dB: automatic gain. Harmless.
- **Under 15 dB above silence:** "Too quiet to tell. Turn the laptop up."

It says "Tones and clicks came through. Film with this app", "Tones fade, clicks came through. Try another setting, or film anyway", or "Both were lost. Don't film with this app". If anything faded: "The laptop's speaker can do this too."

It told crude models of gain control and noise suppression apart†. The limits are guesses.

## 7. FILMING.md

**Needed by today's code?** Clap: no, nothing reads it. Landscape: no, it only helps fit a bike in. Stickers: yes, one per part, unless it has colour off centre.

**iPhone**
- Mono is enough: [wind reduction](https://support.apple.com/guide/iphone/change-sound-recording-options-iph31c1ca6c7/ios) and [Audio Zoom](https://www.macrumors.com/how-to/clearer-audio-zoomed-iphone-videos/) need stereo or spatial. Before iPhone 16, [turn off Record Stereo Sound](https://support.apple.com/guide/iphone/change-video-recording-settings-iphc1827d32f/ios).
- Auto FPS and Enhanced Stabilization are under Record Video (same page).
- Keep Originals is now in [Settings > Apps > Photos](https://support.apple.com/116944).

**Android**
- Unprocessed [acts like the default](https://developer.android.com/reference/android/media/MediaRecorder.AudioSource) where unsupported, so run the sound test.
- Missing: Auto FPS and Zoom-in mic off on [Samsung](https://www.samsung.com/us/support/answer/ANS10001353), Audio Zoom off on [Pixel](https://support.google.com/pixelcamera/answer/2838995?hl=en), [copying over USB](https://support.google.com/android/answer/9064445?hl=en).

**Bike:** pedal the way that drives the wheel, fingers clear. The wheel overruns when the hand slows, spoiling the ratio, so drag the rear brake (my reasoning).

**Gearbox:** put the crank's sticker halfway along the arm, clear of the fist. Rock a whole turn each way: at a quarter turn, a 2:1 slower output is dropped (`simple/track.py:21`)†.

## 8. Tests, in order

1. A file still being written waits.
2. Killed around every rename, a restart gives one clip, same bytes.
3. Repeats and `IMG_E` copies add nothing.
4. Two steady clips get two names.
5. Clicks on a shrunk, turned frame land right.
6. `start` is right in all four quarters.
7. Section 5's rules.
8. An unreadable first sound track is skipped.
9. Bad files give one sentence, no traceback.
10. The three verdicts.
11. Section 4's rows give the original's answer or a sentence.

## 9. Bugs, gaps, shared changes

- **Bikes get hidden gears they don't have.** `simple/search.py:3` knows no chains: for 50:17, 4,106 of 4,107 candidates have a hidden shaft†. `QUEUE.md:33` says bike first. Wait for job 05, or start with the gearbox.
- **`cli.py:230`:** `replicore view` never looks in `predictions/`, so after a real run it opens an old demo.
- **`media.py:114`:** takes only the first sound track.
- **`clip.py:46`:** no `slow_motion` silently means 1, which `SPEC.md:58` forbids.
- **`tip`, `start`:** `clip.py:30`, `:155`, `pipeline.py:105`, `SPEC.md:56`, `:113`.
- **`media.py:41`, `:68`:** wrong messages (section 4).
- **`pipeline.py:55`:** silent for minutes. Name each clip.
- **`SPEC.md:124`:** gives the lead this job's files.
- **Brief:** one click gives no radius, which `clip.py:35` requires.

**Left out:** reusing clicks, watching the folder, partly slowed films, tone mapping.
