# 10 Red team: design

Written before the job by a helper that only read. Treat it as a starting point: change what turns out wrong, and say so in your results.

**Decisions from the lead**
- **Fixed already:** a clip without sound was taken as proof against the true gears. `simple/listen.py` leaves silent sound out now, and so does job 04's listener. Test sound that stops halfway, which neither handles.
- **The yardstick for sound is the picture alone,** as section 3 says, and not the rule in the brief.
- **Level 0's clicks** get moved by a few pixels before job 03's tracker goes into service. That's on the lead's list in the queue. Check that it was done.
- **Copies:** if a re-saved clip gets in twice, suggest comparing the measured angles and not the bytes.
- **Of the four machines it gets wrong today** (section 5), the first three lie outside what the simple search knows, and one try of each says little. A reviewer's own tries gave lower odds. So I ran 28 of each kind: `benchmarks/attacks.py unknown`, with the numbers in STATUS.md. That script is yours now. Job 05 adds three pairs, and measures what more teeth would cost. Slip waits for job 15. The fourth machine, a pair of equal wheels behind another pair, is one the search knows, so it belongs to jobs 04 and 06.
- **Freeze the second sound generator** before you score anything with it, and don't tune the listener on it afterwards.

† means I measured it today, on made-up tracks with `acoustics` sound and the simple stages. No clip was filmed. The probes took about 55 s of CPU and ran from standard input, so no scripts are left. Everything else is read or estimated. Lines are `main` at `526f153`. Start once 03, 04, 05, 07, 08 and 11 are in service, and measure † again then.

## 1. Order, seeds, cost

**Base set:** 120 steady clips, filmed and tracked once: level 0 on seeds 10100–10159, levels 1 and 2 on 10100–10129 each. Most attacks reuse their tracks, and the true angles in `truth.json`.

In this order, with estimated CPU minutes (200 in all, 25 of them for the base set):

1. Leaks: base set, 6
2. Value of sound: base set, 6
3. Second sound: base set, 40
4. Odds: 10200–10219 and 10300–10399, 20
5. Claims: each claim's own seeds, 60 at most
6. Camera: 10400–10439, 8
7. Twin: base set, 5
8. Advice: 10500–10559, 30

A leak would void everything after it, so leaks go first. Build on seeds 300–499. Keep 10600–10999 unread, to check fixes. `attacks.py` refuses seeds from 90000.

**Luck:** compare the same machines both ways, with McNemar's exact test. 6 lost and none gained is the least that counts (p = 0.03). 10 to 2 counts (0.04), 12 to 4 doesn't (0.08).

**Tests:** each problem gets the smallest made-up evidence that shows it, as a strict xfail beside a control that passes.

## 2. Leaks

| Route | Today | Test |
|---|---|---|
| `truth.json` | Only `score.py:111` reads it | Swap in another machine's. Code may cope with a missing file, so poison beats removal |
| Folder and object names | `cli.py:84` puts the teeth in both. The folder's reaches `Evidence.clip` (`simple/track.py:39`) | Name them after wrong teeth |
| `synthetic`, `notes` | Inference reads neither | Flip one, write wrong teeth in the other |
| Clicks | **Open.** `simple/generate.py:99` writes exact pixels. At 3:1, all 19 pairs put them at different distances, 0.3 px apart or more (synthetic)† | Below |
| Frame times | Perfectly even means level 1, so one pair | Even out level 2's times. The odds of one pair mustn't rise |
| Generator code inside inference | None | `version.modules_of` on each inference stage lists no `generator`, `acoustics`, `simple.generate` or `simple.sound` |
| Seeds | Level 0 draws teeth and hand from one seed (`score.py:74`, `simple/generate.py:38`). No trace in 1,000 seeds (synthetic)† | Dropped |
| Case outline, hung weight, old saved files | Job 01 and `test_score.py` cover them | None |

**Exact test,** 10 clips: change the first three rows at once and run again. All but the clip's name must match to the last digit.

**Clicks,** 60 level 0 clips: move each by 3% of the radius and scale radii by up to 5%. Problem: 6 or more lost and none gained. No stage reads the distance yet, but job 03 will fill in `AngleTrack.centre`. So also swap `centre` and `radius` in saved evidence for another clip's. If only level 0 gets worse, the headline score is reading the drawing.

## 3. The value of sound

The brief's rule is wrong. 37:23 is still right without sound, at 50%, because few pairs have that ratio (synthetic)†. **The yardstick is video alone:** the same evidence with `spectra=()`.

For all 120, try its own sound, digital zeros, 2 ms blocks shuffled, and the next clip's sound. Longer blocks keep the tones, so they can't fail.

Problems:
- Zeros differ from video alone at all.
- Shuffled or swapped sound beats video alone (p < 0.05).
- Swapped sound gives a wrong answer 90% or more in 12 of 120. A true 5% rarely gets there.

**Breaks today:** `simple/weigh.py:125` takes silence for a tone at −120 dB. A silent 45:15 clip gives 100% to "none of these". Beside a good clip, it cuts the truth from 100% to 0.2% (synthetic)†. Job 04's listener skips silent sound, so this should close.

## 4. The second sound generator

It keeps one thing: tones at teeth × speed, which is physics. It imports only the AAC writer from `acoustics/`, where `contacts.py`, `phone.py` and `voice.py` are.

| Shared now | Second generator |
|---|---|
| Sound is knocks (`simple/sound.py:33`, `contacts.py:168`), heard as envelopes (`simple/listen.py:62`) | Teeth rub: noise as loud as the sliding is fast, silent at mid-tooth, with unequal halves |
| The simple case rings at 400–7,000 Hz (`simple/sound.py:60`), exactly the listener's `BANDS` (`simple/listen.py:21`) | Modes at 150–900 Hz, like a wooden box |
| Speed alone sets a pair's loudness (`contacts.py:172`), and first lines sit near 25 dB (`simple/weigh.py:125`) | Each pair 0 to 12 dB quieter, swelling with the load once a turn |
| Each tooth's strength is its own random number (`contacts.py:235`), as job 04's hidden-wheel rhythm assumes | Waves once and twice a turn, plus one scarred tooth |
| Teeth sit exactly at the filmed angle (`contacts.py:64`, `simple/listen.py:36`) | The crank arm bends 0.3–1.2° once a turn |
| Harmonics fade smoothly (`simple/weigh.py:117`), and a second contact is at most half as strong (`voice.py:79`) | Tooth pairs overlap by 1.1–1.9, which removes some harmonics |
| Nothing else follows the crank (`phone.py:56-73`, `simple/weigh.py:78`) | A squeak once a turn, and a bearing at 3.2–4.8 a turn, never whole |

Every size is a guess. Freeze it before scoring.

**Run:** same angles, tracks and noise. Compare `Voice.ordinary`, the second generator, and the second generator with one shared assumption put back at a time (seven runs).

**Is it fair?** Given the true teeth, half of each tone's first 12 lines must beat 95% of random places, as in job 06's check. Compare only machines that pass with both sounds, and count the rest.

**Problem:** 10 points fewer right with p < 0.05, or claims of 90% and up whose 95% interval ends below 90%. For the seven, ask p < 0.007: 9 to 0.

**A rough draft, 5 machines:** 5 right at 98% sure with `acoustics`, 3 at 47% with rubbing, 0 on video alone (synthetic)†. Two lost of five proves nothing. It took 2 s of CPU per machine and sound†.

## 5. The odds

Machines picked for being hard fool even a perfect forecaster. So a confident miss (90% or more) counts only if the evidence spoke against it: the true train scores at least as well when added to the list, or it can't be listed and "none" stays under 10%.

**Run** ten of each, with made-up tracks and real listening: pinions of 5–7 teeth, pinions of 8–10, wheels of 81–120, ratios within 2% of 1, a 1:1 second pair, three pairs, an idler among three pairs, a clutch after two pairs, two planetary sets, and a friction wheel slipping 1–5%.

Three such misses in ten is a problem. At an honest 5%, that happens 1 time in 90. Film the ten worst.

**Wrong today** (synthetic)†:
- 28:7 gives 56:14, at 98%.
- 40:20, 30:18, 25:20 gives 50:12, at 99.9%.
- A friction wheel with 2% slip gives 49:20, at 94%.
- 36:24, 11:11 gives 36:24 and its family, at 96%.

**Why the first two:** the search stops at two pairs and 8–80 teeth (`simple/search.py:19`), exactly what `score.py:53` draws. So no score so far could show it.

**Copies:** `pipeline.py:112` compares bytes. Re-save ten clips. Any copy accepted as new evidence is a problem.

Ringing, double contacts and uneven teeth are in job 02's `traps`. Rerun that on 10200–10219.

## 6. The claims

List every number with its file, command, commit and expected value. A test checks that each quoted text is still in its document.

1. Recount from saved rows, in seconds.
2. Unpack the commit the results name into scratch, and run its first five seeds. The same code and seeds give the same digits, so five exact matches say more than a new sample.
3. Run in full only what takes under 5 minutes, such as `limits.py` and `generator.py motion`.
4. Rerun timings only on an idle laptop. Final-seed numbers get step 1 only.

List any differing digit with both numbers.

**Broken now:** `STATUS.md:68` gives no command for 131 of 134 and 15 of 24 (synthetic). `QUEUE.md:96` names `belief.py`, which isn't on `main`.

## 7. Camera

Eight level 2 clips each: 12 spokes with no mark at 3–7 turns a second, clicks 10–30% off, `slow_audio` wrong by 2 or 8, sound that stops halfway, and a disc over the crank for a third of the clip.

Problem: two of eight wrong at 90%, or the true speed missing from `aliases`.

**Likely:** `simple/search.py:61` ignores `aliases`. `clip.py:48` sets `slow_audio` to 1 without asking. Off by 2, the answer was wrong but only 17% sure (synthetic)†.

**Dropped:** crank and output clicked the wrong way round (the mirrored train is then right), damaged files (`test_safety.py:134`), uneven frames (job 03's test 9).

## 8. Twin

Job 08 tests 300 random machines. Test what the search lists instead: the best and 11 alternatives from 25 base answers. Run each for 10 s twice: reversing every second at 3 turns a second, and let go from rest.

Problem: a reset, an error over 0.05° beyond the play, or a shaft that moves 0.1° by itself. 0 of 300 still allows 1.2%.

**Likely:** gravity pulls on the off-centre crank arm (`simple/mjcf.py:69`, `:106`).

**Dropped:** hidden assumptions, which are job 08's test 10.

## 9. Advice

Job 07 compares 300 machines with random filming. Split its saved rows into one pair, ties, three pairs, clutches, belts, and a wrong first answer.

Problem: in a group of 30 or more, advice takes more clips, and the paired 95% interval excludes zero. Repeat that group on 60 new machines, because one of six could be luck.
