# How to film a machine

About 20 minutes per machine. RepliCore has only been tried on synthetic clips so far, so the first real ones are for finding out what breaks.

## Phone

- 1080p at 60 frames a second, no slow motion, held sideways (landscape). Take off the case if it covers the microphone.
- **iPhone:** in Settings > Camera, set Record Sound to Mono, and turn off Wind Noise Reduction, Audio Zoom, Auto FPS and Enhanced Stabilization. Skip any your phone doesn't have.
- **Android:** use the Open Camera app with the audio source set to Unprocessed. The built-in app may remove steady tones as if they were noise.

## Machine

Pick one where the crank and the output turn facing the same way, so that one camera sees both face on. That rules out egg beaters for now.

- **Bike:** film it whenever you like, but don't run RepliCore on it yet. It doesn't know chains, so it would make up hidden gears. Upside down on its saddle. Choose a gear first and don't shift again. Film the chain side from about 70 cm, at the height of the hubs, with the pedals and the rear hub in view.
- **Hand-cranked gearbox:** on a folded towel, so that the table doesn't ring. Film from about 25 cm.

1. Pick a quiet, bright room, with fans and music off.
2. Put a **red, green or blue** sticker on each part that turns, off centre. On the bike, that's the chainring and a rear spoke near the hub. White, grey and black stickers don't show up, because RepliCore ignores brightness.
3. Prop the phone on something solid, pointing straight at the parts. Don't hold it.
4. Get close, with every turning part in view all the way round.
5. Lock focus and exposure. On an iPhone, press and hold until AE/AF Lock appears.

## Clips

For each one: keep everything still for 2 seconds, do the action, stop, and wait 2 seconds more. The still parts hold the sound of the room on its own.

| Clip | What your hand does | How long | `action` |
|---|---|---|---|
| steady | One turn a second, always the same way | 30 s | `crank_steady` |
| slow | One turn every 3 seconds, the same way | 40 s | `crank_slow` |
| rock | A whole turn forward and a whole turn back, slowly, over and over. Not for a bike | 15 s | `reverse` |
| coast | Spin it up, let go, and don't touch it. Not for a bike | Until it stops | `coast` |
| test | Like steady, at whatever speed feels natural | 20 s | `crank_steady` |

The test clip only checks the answer. It never gets used to work the answer out.

## Files

Copy the originals over a cable, because messaging apps squeeze the sound. On an iPhone, first set Settings > Photos > Transfer to Mac or PC to Keep Originals. Each clip gets its own folder, such as `clips/bike/steady/`, holding `clip.mov` or `clip.mp4` and a `clip.json`:

```json
{"object": "bike", "action": "crank_steady", "parts": [
  {"name": "crank", "centre": [610, 540], "radius": 180},
  {"name": "output", "centre": [1350, 520], "radius": 90}]}
```

The numbers are pixels in the first frame, and being off by a tenth of the radius is fine. Add `"use": "score"` to the test clip. If that's a chore, ask Claude to write these from the first frames.

## Before you open it or count anything

1. Write down the machine, the bike's gear, and anything odd.
2. Run RepliCore on everything except the test clip:
   ```powershell
   .venv\Scripts\replicore run clips\bike\steady clips\bike\slow --out predictions\bike
   ```
3. Commit the prediction. The date in Git proves the answer came first.
   ```powershell
   git add predictions\bike\posterior.json; git commit -m "Predict the bike before counting its teeth"
   ```
4. Then count the teeth, and photograph the parts laid out.

If you already know a tooth count, say so. That machine can still help, but it isn't a fair test.
