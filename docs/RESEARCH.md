# Research

Eight agents each took one question on December 22, 2026, and one more checked the prior art against its sources. Then the technical claims were checked too. Of 45 taken from sources, 41 held, 3 held in part and 1 was out of date, though nothing here used it. Of 34 we calculated ourselves, most came out the same the second time. This page is corrected where they didn't. Nothing in either check breaks the design. This page keeps what changes a decision. "Our calculation" means one of the agents simulated or computed it, so it is synthetic. "Not opened" means we only saw a summary.

## Has someone already done this?

**No, as far as about 100 searches can tell, but the claim has to be narrower than the brief's.** Nobody appears to infer a hidden gear train from video and sound together, or to count teeth from phone audio. Every ingredient exists on its own. Paywalled journals and non-English patents were thinly covered, so repeat the search before the write-up.

| Closest work | Uses | Finds | Doesn't do |
|---|---|---|---|
| [ABB patent, US 11525758](https://patents.google.com/patent/US11525758B2/en) and [EP 3451102](https://patents.google.com/patent/EP3451102A1/en) | Vibration, shaft angle, known ratio and number of stages | Tooth counts of every hidden gear. The European claims include probabilities | Video, sound, unknown layout, choosing what to measure next |
| [NTN patent, US 10883896](https://patents.google.com/patent/US10883896B2/en) | Vibration, one shaft speed, known ratio. Mentions a sound sensor as an option | Tooth counts of a planetary and two parallel stages | Video, probabilities, next measurement |
| [Tooth counts from vibration, PHM 2025](https://papers.phmsociety.org/index.php/phmconf/article/download/4414/phmc_25_4414) | Accelerometer, both shaft speeds | Bevel and planetary tooth counts on three helicopters | Probabilities, unknown layout |
| [EMMA, CVPR 2026](https://arxiv.org/html/2605.24047) | Video and sound | Parameters of a system whose equations are given | Structure, teeth |
| KU Leuven (not opened) | One phone clip: speed from video, bearing faults from sound | Faults | Teeth, structure |
| [Keynergy, 2021](https://www.usenix.org/conference/usenixsecurity21/presentation/ramesh) | Video and clicks of a key going into a lock | A short list of possible key cuts | Gears, motion, next observation |
| [Barragan et al., 2014](https://lis.csail.mit.edu/pubs/barragan-icra14.pdf) and [Baum et al., 2017](https://argmin.lis.tu-berlin.de/papers/17-baum-Humanoids.pdf) | A robot pushing on a mechanism | Odds over mechanism types or which joint locks which, and the best next action | Gears, sound, video |
| [JODA, 2026](https://arxiv.org/html/2605.09954v1) and [Heiden et al., 2022](https://arxiv.org/abs/2203.10488) | Video | Friction and joint types of visible parts | Hidden parts, sound |

What we can say if the results hold up:

> To our knowledge, the first system that infers the hidden gear train of a hand-operated machine, with whole-number tooth counts, from one phone's video and sound, with no gear ratio or number of stages supplied; that lists the gear trains the clips cannot tell apart; and that picks the next clip to separate them.

Add "linkages" or "calibrated" only once real objects support the word. Don't claim to be first at counting teeth from mesh tones, putting odds on tooth counts, using a phone as the sensor, or choosing the next observation by information. All four exist.

If this ever becomes a product, have someone qualified read the ABB and NTN patents. We haven't judged whether it would infringe them.

## What can and can't be worked out from outside

This shapes the whole design.

- **One mesh:** the tone gives the crank gear's teeth, and the ratio gives the other gear. Fully determined, unless only a harmonic is heard.
- **A hidden shaft has a free scale.** Multiply every tooth count on it by the same number and every tone, ratio and direction stays the same. For 48:16 then 36:12, both tones heard perfectly still leave seven answers with 8 to 80 teeth. We checked this three separate times.
- With the ratio known to 0.01% and tones to 0.3%, about half of random two-stage trains have one clear answer. If the hidden shaft's own speed can be heard as sidebands, that rises to about 95% (our calculation).
- With the ratio known only to 0.1%, it falls to 5% and 74%. So **the video's ratio matters more than the tone's exact pitch**, and long clips that turn one way are worth a lot: about 80 output turns gets to 0.01%.
- Geometry is a second way to break the tie. If the crank and output share an axis and both stages use the same tooth size, 96% are unique with the ratio known to 0.01%, and about 80% with it known to 0.1% (our calculation). NTN's rule that neighbouring stages have similar ratios cuts the seven to two, though it was written for wind turbines.
- Idler gears can't be counted, only suspected from the direction of rotation. Belts have no tone. Linkages give proportions and never size. Mirrored layouts look the same.
- **Nobody has shown that a phone can hear a hidden shaft's sidebands on small plastic gears.** This is the biggest unknown in the project.

## What gears sound like

- Hand-cranked gears make 10 to 450 tooth contacts a second. Each one is a click that rings the case at roughly 0.5 to 5 kHz. In simulation, the strongest raw tone divided by shaft speed never gave the tooth count (0 of 12), and the click envelope measured against crank angle gave it 30 times out of 30.
- The count comes out wrong in known ways: doubled by two contacts per tooth or a case that rings at twice the tone, halved by alternating teeth, and off by one or two when the angle or the sound's timing is a little off, or when a gear runs well out of true (49 of 60 simulated clips). A 40 ms delay between sound and picture broke 65 to 80% of runs, and searching for the delay fixed all of them. At 5 crank turns a second, only 39 of 60 counts were right (our calculation).
- [Eccentric gears put sidebands around the tone](https://ik.imagekit.io/agmamedia/gt/issues/0187x/dale.pdf) at both shafts' speeds, and in theory can make the tone itself vanish.
- [Planetary sets can have no line at the true tooth count](https://comptes-rendus.academie-sciences.fr/mecanique/item/10.1016/j.crme.2017.10.001.pdf). With evenly spaced planets, lines appear only at multiples of the number of planets. That would explain why the PHM paper first read 230 teeth for a 228-tooth ring with five planets, though the paper itself blames the sensor's position.
- So the strongest line isn't the ring's tooth count for 72% of the planetary sets that can be built. Allowing for that rule, 96% are down to one answer with the ratio known to 0.1% (our calculation, `benchmarks/limits.py`, for a turned sun and a fixed ring).
- We found no recordings or measurements of hand-cranked plastic gears. The tests we opened ran at 500 rpm or more.

## What phones do

- **Slow motion can silently scale every frequency.** An iPhone keeps real time and flags the clip for slow playback. [Pixel and Samsung slow motion](https://github.com/deckerst/aves/issues/585) is stored stretched, about eight times at 240 fps. [Google's Media3 code](https://raw.githubusercontent.com/androidx/media/main/libraries/transformer/src/main/java/androidx/media3/transformer/SegmentSpeedProvider.java) speeds Samsung's sound back up by the same factor, so the sound is probably stretched too. We haven't checked that on a file. So `clip.json` stores both factors.
- Compression isn't the threat. AAC at 64 kb/s kept tones within half a decibel up to 12 kHz and 0.8 dB at 15 kHz, and weak tones within 2 dB (our test, with ffmpeg's encoder and not a phone's). Noise suppression and automatic gain are, and we found no measurements of either in the stock camera apps.
- iPhone: set Record Sound to Mono, and turn off Wind Noise Reduction, Audio Zoom, Auto FPS and Enhanced Stabilization. Android: Open Camera with the Unprocessed audio source.
- [iPhones can drop to 24 fps in dim light](https://support.apple.com/guide/iphone/change-video-recording-settings-iphc1827d32f/ios) when Auto FPS is on, so use each frame's own timestamp.
- Rolling shutter takes 3 to 9 ms on recent iPhones and 12 to 32 ms on the Android phones we found.
- Don't assume sound and picture line up. We found no measurement for a single phone, but [two GoPros matched by their sound](https://arxiv.org/html/2511.14948) ended up more than a frame apart. Clap in view at the start and end of each clip.

## Tracking parts on this laptop

- Unwrapping a part into a strip and matching it against a reference reached [0.03 to 0.04° on 128-pixel images](http://www.aoki.ecei.tohoku.ac.jp/~ito/2007-08-ICIAR.pdf) in a lab. Systematic errors are what matter: tilt, rolling shutter, blur and a centre that's slightly off.
- Seen at 30° without correction, a turning part shows an error of up to 4° twice per turn.
- SAM 2.1 Tiny takes [about 2 s per frame on a laptop CPU](https://huggingface.co/Pablopigue/sam2-lite). For the neural point trackers we found only GPU timings.
- A part with 12 identical teeth is ambiguous above 1.25 turns a second at 30 fps. One sticker that breaks the symmetry fixes it, and so does starting from rest.

## Searching the space of machines

- With the ratio known to 0.1%, a few one-mesh trains, thousands of two-mesh trains and about 50 million three-mesh trains fit (medians, our calculation). Hearing every tone brings those down to about 1, 3 and 6, though some three-mesh cases keep hundreds.
- List every candidate and score it, in numpy. On 11 million candidates numpy took 0.5 to 1.4 s and Rust 0.25 to 1.2 s on this busy laptop, so Rust can wait.
- Don't assume textbook gears. A Navy manual's egg beater runs [32 teeth into 8](https://www.tpub.com/machines/6.htm), below the 17-tooth guideline and sharing a factor.
- Real salad spinners can need more than gears. [One patent](https://patents.google.com/patent/US9839325B2/en) has a ring gear, two idlers, a one-way clutch and a friction drive, so the basket can slip and overrun.

## Friction, play and MuJoCo

- Coasting gives friction divided by inertia and nothing more. A hung weight gives real units. Film until it stops: using only the first 30% is about 80 times less precise.
- Reversing slowly gives total play. It can't be split between meshes from the two outside shafts. In simulation the meshes close one after another, so separate clicks might reveal the split. We found no paper that does this.
- MuJoCo's default constraints are too soft for small gears. Stiffer ones fix that on one train, and then blew up on 7 or 8 of our 24 random trains. Job 08 has the table.
- A limited tendon models play, and a tendon equation models planetary sets exactly.
- The [official browser package](https://github.com/google-deepmind/mujoco/blob/main/wasm/README.md) works in our viewer on this laptop. Its readme calls Windows support experimental.

## Choosing the next clip, and honest odds

- Picking the clip expected to narrow things down most took 2.3 clips to reach 90% belief, against 3.1 for a sensible fixed order and 4.4 for random (toy model with made-up noise, our calculation).
- **Trusting the odds is the bigger risk.** With noisier data than the model assumed, 97% claims were right 71 to 75% of the time. Halving the weight of the evidence made that about 95% claimed and 91 to 94% right, but it got to 90% belief in only about 70% of runs, down from over 90%.
- Plain information gain [can get stuck when the current belief is confidently wrong](https://arxiv.org/pdf/1409.7552). Compare it with the reverse measure.
- Checking that 80% means 80% takes about 100 cases to land within 8 points. Three real objects can't show calibration, so the write-up has to say its calibration is synthetic.

## Still open

- Whether a phone hears hidden-shaft sidebands. A short recording of a real hand-cranked gearbox would tell us more than any more reading.
- What the stock camera app does to steady tones. A 10-minute test with the actual phone settles it.
- Papers we couldn't open: the KU Leuven phone paper, Sawalhi and Randall 2014 on tooth counts from vibration, and the two graphics papers in the brief. One of those, the 2016 one, mentions "internal motion structure" in its abstract, so the brief's "visible parts only" isn't confirmed.
