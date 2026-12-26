# Spec

How the parts of RepliCore fit together. The types below are real code in `src/replicore/`, and where this page and the code disagree, the code is right and this page needs fixing.

## The pipeline

```
make_clip ──► clip folder ──► track ──► listen ──► measure_dynamics ──► Evidence
                                                                          │
                       twin folder ◄── build ◄── fit_dynamics ◄── weigh ◄── candidates
                            │                                       │
                         viewer                                  advise ──► next Shot
```

`measure.py` turns a clip into evidence, `inference.py` turns evidence into odds, and `pipeline.py` does a whole run and writes the files. They call every stage through `stages.py`, which says which implementation is in use. Every stage already has a small working version in `src/replicore/simple/`. A better version goes into its own folder and replaces the simple one by changing one line in `stages.py`. The simple versions stay, because they are the baseline that has to be beaten.

## Stage functions

| Function | Signature | Does |
|---|---|---|
| `make_clip` | `(Mechanism, folder, Shot, Camera, Recording, seed, name) -> Clip` | Simulates, films and records a synthetic clip, and saves the true answer. Job 01's version also takes `machine_seed`, to film one machine several times |
| `track` | `(Clip) -> Evidence` | Angle of every visible part over time |
| `listen` | `(Clip, Evidence) -> Evidence` | Adds sound power against cycles per turn of each visible shaft, and the audio delay. The simple version leaves out `reverse` clips |
| `measure_dynamics` | `(Evidence) -> Evidence` | Fills in play from `reverse` clips and friction from `coast` clips |
| `candidates` | `(list[Evidence]) -> list[Candidate]` | Mechanisms that could explain the evidence, each with a prior, and how well it fits the tracks when the search has worked that out |
| `weigh` | `(list[Candidate], list[Evidence]) -> Posterior` | Probability of each, grouped by what can't be told apart |
| `fit_dynamics` | `(Posterior, list[Evidence]) -> Posterior` | Puts friction on the mechanisms. Job 08 adds play |
| `advise` | `(Posterior, list[Evidence]) -> list[Advice]` | Which clip to film next, best first |
| `build` | `(Posterior, folder, name) -> Path` | Writes `twin.xml`, then `twin.json`. That file marks a finished run, so it comes last, and whole or not at all: write `twin.json.part` and rename it |

`make_clip` calls one more stage, the sound generator: `synthesize(Mechanism, t, angles, Recording, seed, machine_seed=None, voice=None) -> samples` at 48 kHz. Clips with the same `machine_seed` are of one machine, with the same teeth and case. `voice` holds what the machine sounds like beyond that, such as a gear off centre or a clutch's clicks. It's drawn from the `machine_seed` when it's left out, and `truth.json` lists it. `make_clip` and `synthesize` are only for synthetic clips. A real clip starts at `track`.

A stage that needs another one, such as `make_clip` calling `synthesize`, imports `replicore.stages` inside the function, because `stages.py` imports every stage.

## Units and frames

- SI everywhere: metres, radians, seconds, kilograms, newton metres, hertz. Speeds shown to people are in turns per second. Names say so when a number isn't SI (`tilt_deg`, `noise_db`, `crank_hz` for turns per second).
- A clip gives no scale, so a tracked slide's position is in radii of the part, as given in `clip.json`. In a `Mechanism` and in `truth.json` it's in metres.
- A linkage's `phase` is where its input link points when that shaft reads 0. The same four links go together two ways, and `branch` says which.
- A belt's or friction wheel's "teeth" are its size in any unit, whole or not.
- A shaft's `position` is where its axis is. For a slide it's where the slide is when its position reads 0.
- With a clutch, `Mechanism.dynamics` is what the crank feels while it coasts, because the output runs on alone. `driven` in `truth.json` is what it feels while it drives.
- The larger gear of an `internal` mesh is the ring. Play in a planetary set is stated at the sun, even when the sun is the part that's fixed.
- The case stands upright. Seen from the front, x points right, y up and z towards the camera. The crank shaft is at the origin. Gravity is along -y.
- An angle is positive counterclockwise seen from the front, and 0 in the first frame of the clip.
- Image positions are pixels with x right and y **down**, so a tracker has to flip the sign of its angles.
- Clip time is seconds from the first video frame, read from the file's own timestamps. Never use frame number / fps: phones change frame rate in the middle of a clip.
- An **order** is cycles per turn of a reference shaft. A gear with 45 teeth on the crank makes a tone at crank order 45, however unevenly the crank is turned.

## Clip folder

```
clip.mp4 or clip.mov   the phone's file, untouched
clip.json              ClipInfo: object, action, visible parts, slow motion, fit or score
truth.json             synthetic only: mechanism, true angles, how it was filmed
```

- `parts` gives each visible part's rough centre and radius in the first frame, the way up a player shows it. `Clip.frames` turns a film that the phone stored on its side. A person clicks these for real clips. Expect them to be off by up to 10% of the radius. For a part on a shaft that leaves through the side of the case, it's the end that faces the camera, or the middle when no end does.
- `tip` in a part is a spot on it away from its centre, such as the end of the crank's arm. It's optional, and only the viewer uses it.
- `readout_s` is the rolling shutter, or None when nobody knows it. 0 means there is none. It runs down the rows as stored, so in a film that was turned it can run across the picture, or upwards. `media.turned` says which way.
- `slow_motion` and `slow_audio` are how much the picture and the sound were stretched when stored. Phones differ, and a wrong value scales every frequency, so a loader must never guess them silently.
- `media.py` opens every media file, with limits on size, length and what it may contain. Never open one with `av` directly. A problem with a clip is a `ClipError` whose message says what to do.
- `use: "score"` marks a clip kept for scoring. `pipeline.run` refuses to fit on it.

Shaft names are fixed: `crank` is the driven input, `output` is the visible output, and hidden shafts are `s1`, `s2` and so on. "Hidden" means never visible in any clip.

## Evidence

`Evidence` holds everything learned from one clip. A stage leaves a field empty when it couldn't measure it, and adds a plain sentence to `warnings`. It never fills in a guess.

- `AngleTrack.sigma` is random error, independent between frames. `drift` is error that neighbouring frames share. They are separate because averaging removes the first and not the second. `end_to_end` is the error of the whole turn from start to finish, for the gear ratio. It's None when a tracker doesn't work it out, and the ratio then uses the other two, which overstates its error.
- `AngleTrack.direction` marks a slide: the way its position grows, counterclockwise from the right. It's None for a part that turns. A slide's `turns` is 0, so nothing mistakes it for a shaft.
- `AngleTrack.centre` and `radius` are where the part really is, worked out from the picture. The clicks in `clip.json` can be 10% off, so a tracker that didn't work it out leaves them None.
- `weight` is what somebody hung on the machine, copied from `clip.json`. `inertia` needs one.
- `AngleTrack.aliases` lists other speeds that would look the same on film, with their probabilities. The video stage doesn't choose between them. Inference does.
- `OrderSpectrum` is the whole curve, in dB above the local noise floor. Peaks alone would lose two kinds of evidence: tones that should be there and aren't, and faint sidebands.
- Loudness is never evidence about friction. Phones adjust gain as they record.

## Posterior

- `probability` over all listed hypotheses, plus `dropped`, plus `none_of_these`, is 1.
- A `group` holds mechanisms that no clip seen so far could tell apart. Multiply every tooth count on a hidden shaft by the same factor and every tone, ratio and direction stays the same, so most two-stage answers are a group and not a single train.
- The answer is the group with the highest total, and its likeliest mechanism stands for it. When `none_of_these` is higher still, that is the answer.
- Scores are always reported two ways: true mechanism in the top group, and tooth counts exactly right. An honest tie isn't a failure, and a confident wrong group is.

## Twin

`twin.xml` is a MuJoCo model. Joints are named after shafts and the crank's velocity actuator is `hand`. Gears are joint constraints, with no tooth contact. Geom group 1 is the case, 2 is parts seen from outside, 3 is hidden parts.

`twin.json` (`replicore.twin/1`):

| Key | Holds |
|---|---|
| `model`, `units`, `input`, `name` | the XML file, units by quantity, input shaft, the object |
| `shafts` | `name`, `joint`, `visible`, `position` |
| `gears` | `shaft`, `teeth`, `internal`, `pitch_radius`, `face`, `z`, `coupling` (index into `couplings`) |
| `couplings` | the mechanism's couplings, as `Mechanism.to_json` writes them |
| `probability` | `mechanism`, `group`, `group_size`, `none_of_these` |
| `alternatives` | up to 12 mechanisms with probabilities: the one in the model, then the others from the most likely down |
| `assumed` | which numbers in the model nothing has measured, such as scale or friction |

Job 08 adds these keys. Until then they're missing, and whoever reads a twin has to cope with that.

| Key | Holds |
|---|---|
| `position_from` on each shaft, `size_from` on each gear | `"video"` or `"assumed"` |
| `role` and `offset` on each gear | `"sun"`, `"planet"` or `"ring"` in a planetary set, and where a planet sits from its carrier's axis, in metres |
| `xml`, `shafts` and `gears` on each of the 12 `alternatives` | a whole model as text, laid out with the outside parts where the best one has them |
| `pulleys` | `shaft`, `radius`, `width`, `z`, `coupling`: the wheels of belts and friction drives, which aren't in `gears` |
| `slide` on each shaft that slides | `direction`, in radians counterclockwise from +x, and `scale`, metres in the model for each radius of the part on film |
| `fitted` | `play`, `viscous`, `coulomb`, `inertia`, each as `value` and `sigma`, when a clip gave them |

To let go of the crank, switch off the actuator group that `hand` is in: `opt.disableactuator = 1 << actuator_group[hand]`. Setting its speed to 0 is a brake. `hand` has a group of its own, because a clutch is an actuator too and must stay on. Look its number up.

`view.json` (`replicore.view/1`) is for the viewer's page:

| Key | Holds |
|---|---|
| `clip` | `name`, `action`, `synthetic` and `slow_motion` of `clip.mp4` |
| `tracks` | `part`, `t`, `angle` and `start` for each part followed in that clip. `t` is real seconds, so the player's time divided by `slow_motion`. `start` is where the part points in the first frame, counterclockwise from the right, or null when nobody marked it |
| `measured` | `clip`, `what`, `value` and `sigma`: play, friction and inertia, from every clip |
| `warnings` | `clip` and `text` |
| `advice` | the next clip to film: `why`, a sentence, and `shot`. Null when there's nothing left to learn. A rule of thumb until job 07 is done. That job adds `finish`: null, or `"identified"`, `"tie"` or `"patience"` when there is nothing more to film, and then `shot` is null and `why` says what was found |

Whoever loads a twin, including `../roborig`, must be able to see `assumed`. Adding a key keeps the version. Changing or removing one makes it `replicore.twin/2`.

## Who owns what

| Job | Owns |
|---|---|
| Lead | `src/replicore/*.py`, `src/replicore/simple/`, `benchmarks/score.py`, `tests/test_types.py`, `tests/test_simple.py`, `tests/test_pipeline.py`, `tests/test_heavy.py`, `tests/test_safety.py`, `docs/`, `pyproject.toml`, `README.md` |
| 01 Generator | `src/replicore/generator/`, `tests/test_generator.py`, `benchmarks/generator.py` |
| 02 Sound | `src/replicore/acoustics/`, `tests/test_acoustics.py`, `benchmarks/acoustics.py` |
| 03 Video | `src/replicore/video/`, `tests/test_video.py`, `benchmarks/video.py` |
| 04 Audio | `src/replicore/audio/`, `tests/test_audio.py`, `benchmarks/audio.py` |
| 05 Search | `src/replicore/search/`, `tests/test_search.py`, `benchmarks/search.py` |
| 06 Probabilities | `src/replicore/belief/`, `tests/test_belief.py`, `benchmarks/belief.py` |
| 07 Next clip | `src/replicore/nextclip/`, `tests/test_nextclip.py`, `benchmarks/nextclip.py` |
| 08 Twin | `src/replicore/twin/`, `tests/test_twin.py`, `benchmarks/twin.py` |
| 09 Viewer | `viewer/` |
| 10 Red team | `tests/test_attacks.py`, `benchmarks/attacks.py` |
| 11 to 17 | The files in their row of [QUEUE.md](swarm/QUEUE.md). While one of them runs, it owns those files instead of the lead |

Each job also writes `docs/swarm/results/<its file name>`. The jobs themselves are in [docs/swarm](swarm/README.md).

If a job needs an interface changed, it asks the lead session. The lead changes it on `main`, and the job merges `main`.

## Testing

- `python -m pytest -m "not slow"` takes seconds. Tests that render video or run the whole pipeline are marked `slow`.
- `python benchmarks/score.py --clips 20 --seed 1000` makes random clips with known answers and prints the scores. Clips are kept in `data/bench/`, so a second run is quick.
- Synthetic seeds below 1000 are for building and tuning. Seeds from 1000 up are only for reporting. A number tuned on a seed isn't a result.
- Only scoring code opens `truth.json`. Nothing under `src/replicore/` may read it, apart from the generator that writes it.
- Every score says whether it is synthetic or real.
