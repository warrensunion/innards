# How to film a machine

This takes about 20 minutes per machine. innards has only been tried on synthetic clips so far, so the first real ones are for finding out what breaks.

## Set up the phone once

- Record in 1080p at 60 frames a second. No slow motion.
- **iPhone:** in Settings > Camera, set Record Sound to Mono, and turn off Wind Noise Reduction, Audio Zoom, Auto FPS and Enhanced Stabilization. Skip any that your phone doesn't have.
- **Android:** use the Open Camera app with the audio source set to Unprocessed. The built-in camera app may remove steady tones as if they were noise.
- Take off the case if it covers the microphone.

## Set up the machine

1. Pick a quiet room, with fans off and no music, and lots of light.
2. Put a sticker on each part that turns, near its edge and off centre. A wheel with identical spokes looks the same after a small turn, and the sticker settles it.
3. Rest the phone against something solid. Don't hold it. Point it straight at the turning parts, so that round things look round.
4. Fill the picture with the parts. The closer the phone, the better the sound.
5. Press and hold on the screen until focus and brightness lock.

**Bike:** turn it upside down on its saddle. Film from the side with the chain, with the pedals and the rear hub both in view, from about 70 cm. Pick one gear and don't shift again.

**Hand-cranked gearbox, egg beater or salad spinner:** put it on a folded towel, so that the table doesn't ring. Film from about 25 cm, with the crank and the output both in view. If one camera angle can't show both, film anyway and tell me.

## Film these clips

Start each clip with everything still for 2 seconds, then clap once in view of the camera. Clap again at the end.

| Clip | What your hand does | How long |
|---|---|---|
| 1. Steady | One turn a second, always the same way | 30 s |
| 2. Slow | One turn every 3 seconds, the same way | 40 s |
| 3. Rock | A quarter turn forward and back, slowly. Skip this for the bike, since its wheel doesn't follow backwards | 15 s |
| 4. Coast | Spin it up, let go, and don't touch it until it stops completely | Until it stops |
| 5. Test | Like clip 1, but at whatever speed feels natural | 20 s |

Clip 5 is only for checking the answer. It never gets used to work the answer out.

## Move the files

Copy the original files over a cable. Messaging apps squeeze the sound. On an iPhone, first set Settings > Photos > Transfer to Mac or PC to Keep Originals. Put the files in `clips/` in this repo, with one folder per machine. Git ignores that folder.

## Before you open it or count anything

1. Write down what you filmed: the machine, which gear the bike was in, and anything odd.
2. Run innards and commit its prediction. The date in Git is the proof that the answer came first.
3. Then count the teeth, and take a photo with the parts laid out.

If you already know a tooth count, say so. That machine can still help, but it isn't a fair test.
