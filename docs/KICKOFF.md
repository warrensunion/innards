# RepliCore: kickoff

You're the lead session for this repo. Read this to the end, then start. I'm on winter break and will be prompting most days, so plan for a couple of weeks of hard building, not a weekend demo.

## What I want

Film a machine with a phone and get back a working simulation of it, including the parts the camera never saw.

Point it at a salad spinner, a wind-up toy or a hand-crank egg beater. From a few clips of it moving, plus the sound it makes, it works out what's inside: which gears, how many teeth, which linkages, how much friction and slop. Then I can turn the crank in the simulation and it behaves like the real one, with an x-ray view of the insides it worked out.

This is for my portfolio and, if the numbers hold up, a short paper-style write-up. I'd rather have it work on three real objects with honest numbers than look good on one staged clip.

## Why this project

Existing video-to-simulation work recovers the parts a camera can see. These came up in a first search:

- [Mechanism modeling from multi-view images, SIGGRAPH Asia 2016](https://graphics.cs.uh.edu/wp-content/uploads/papers/2016/2016-SIGGRAPH-Asia-MechanismModeling.pdf): handles closed loops, visible parts only.
- [Functional mechanical assemblies from scans, UCL 2018](https://geometry.cs.ucl.ac.uk/projects/2018/mechanical-assemblies/paper_docs/paper.pdf): checks gear and piston constraints against scans. The server was down on December 22, so search by title if it still is.
- [Inferring articulated rigid body dynamics from RGBD video](https://arxiv.org/abs/2203.10488): joint types and dynamics, tuned until the simulation matches.
- [BoxTwin](https://arxiv.org/abs/2607.17132) and [URDF-Anything+](https://arxiv.org/abs/2603.14010): recent articulated-object twins, vision only.
- [Gear tooth counts from vibration, PHM Society](https://papers.phmsociety.org/index.php/phmconf/article/download/4414/phmc_25_4414): works from accelerometers and a known shaft speed.

None of them infers a hidden mechanism from video and sound together. That search was a handful of queries and it read summaries, not papers, so your first job is to check it properly. If someone has already done this, tell me and propose the closest version that's still new.

## The central idea

Each kind of evidence answers a question the others can't:

- **Video** shows how the visible parts move, which gives the ratio between them. A 3:1 ratio could be 10 and 30 teeth or 20 and 60, so video alone can't count teeth.
- **Sound** has a tone at (teeth × shaft speed) wherever two gears mesh. Combined with a shaft speed seen on video, that gives a whole-number tooth count.
- **Reversing the crank** shows backlash. **Letting it coast** shows friction relative to inertia. **Hanging a known weight on it** sets the absolute scale, which neither video nor normal running gives you.

For a gear on a hidden shaft, the tooth count and the shaft speed are both unknown, so several mechanisms can explain the same clips. The system has to carry those alternatives with probabilities, and say so when two of them can't be told apart from outside. Then it should tell me which clip to film next to separate them best, such as "hold the bowl still and turn the crank slowly". I think that loop is the most original part, so give it real effort.

## Already decided

- It runs on my laptop: 6-core Intel Core Ultra 5, 16 GB of RAM, integrated graphics, Windows 11. There's no NVIDIA card, so anything that needs CUDA is out. If cloud GPU time would really change the result, make the case and the cost and ask me.
- The sensor is an ordinary phone. Don't assume LiDAR or a depth camera.
- The simulation runs in MuJoCo. Model gears and closed loops as constraints first. Go to tooth-level contact only if it improves predictions.
- Synthetic data comes first: a generator that builds random mechanisms, simulates them, and renders phone-like video and sound with the true answer attached.
- Python for vision and audio, Rust for the mechanism search if Python is too slow, TypeScript and three.js for the viewer.
- The finished twin exports as MJCF plus a small JSON file with the inferred gears, probabilities and units. My other project, `../botyard`, should be able to import it.

Everything else is your call.

## Where I expect it to get hard

- **Fast parts alias.** A gear spinning at 40 turns a second looks still or backwards at 30 fps. Use slow motion, and check what the phone does to the audio in that mode.
- **Phones process sound.** Noise suppression and compression can erase the tones you need. Find out which recording settings avoid it.
- **Clean synthetic sound will flatter you.** Add room echo, handling noise, phone compression and real background noise, or the synthetic scores will mean nothing on a real recording.
- **Shiny, plain, round parts are hard to track.** Stickers on the parts are fine for the first real object. Try to remove the need for them later.
- **The number of possible mechanisms explodes** with each hidden gear. The search needs strong pruning from physics: whole-number teeth, parts that fit inside the case, loops that close.

## How to run this

Use workflows and parallel sessions for this project. You have my OK for both.

1. **Research.** Run a workflow of up to 10 agents, each on a different question: prior art, mechanism search, part tracking that runs on a CPU, gear acoustics, phone audio limits, identifiability, friction and backlash estimation, experiment selection. Have a second pass check the claims you'll rely on against the actual sources. Write it up in `docs/RESEARCH.md`.
2. **Spec.** Write `docs/SPEC.md` with the interfaces: file formats, units, coordinate frames, folder ownership, and how each part is tested. Commit the interfaces as real code with a small working version of every stage, so jobs can start in parallel. Every job branches from there.
3. **Thin slice.** The lead session builds milestone 1 itself. The small working versions wired together are the thin slice, and they stay as the baseline every job has to beat.
4. **Swarm.** The work is split into ten numbered jobs in [docs/swarm](swarm/README.md), each with the files it owns, what to build and a measurable "Done when". Run one session per job, each in its own worktree, titled "RepliCore 01: Generator" and so on. No two jobs own the same file. If a job needs an interface changed, it asks the lead session, which changes it on `main`.
5. **Pacing.** Other projects share this laptop. Before starting each job, check that at least 4 GB is free under the Windows commit limit and that the CPU isn't pinned, then start the next as others finish. The heavy-job lock in `CLAUDE.md` still applies.
6. **Review and merge.** When a job finishes, have an agent that didn't write the code review it and run its tests. Then the lead merges it and switches `stages.py` over if the numbers beat the simple version.
7. **Status.** Keep `docs/STATUS.md` current: what works and the command that shows it, what's in progress, what's next, and open questions. I'll often open a fresh session and say "read docs/STATUS.md and continue".

The jobs:

| Part of the work | Jobs |
|---|---|
| Synthetic clips | 01 Generator, 02 Sound |
| Evidence from clips | 03 Video, 04 Audio |
| Inference | 05 Search, 06 Probabilities, 07 Next clip |
| Twin and viewer | 08 Twin, 09 Viewer |
| Proof | 10 Red team, which runs last |

## Milestones

1. **Thin slice.** A synthetic box with one crank, one output and two hidden gears. Video and sound go in, the right tooth counts come out, and the twin turns in the viewer.
2. **Benchmark.** Hundreds of synthetic mechanisms from easy to nasty, with one command that prints the scores.
3. **First real object with visible parts.** A bike drivetrain works well, because I can count the teeth to check it.
4. **First real object with hidden parts.** A salad spinner or egg beater.
5. **Next-clip advice**, shown to need fewer clips than filming at random.
6. **Two more real objects**, at least one with a closed linkage.
7. **Demo and write-up.** A short video of film, x-ray twin and opened-up real object, plus a write-up with all the numbers.

## What counts as proof

- For real objects, commit the prediction before I open the thing up, so the git history shows it wasn't adjusted afterwards.
- Fit on some clips and score on clips it never saw.
- Report how often the mechanism and the tooth counts are exactly right, how far the predicted motion is off, and whether things it calls 80% likely happen about 80% of the time.
- Compare against video only and sound only. If sound doesn't help, I want to know that.
- Report the failures along with the wins.

## What you'll need from me

I'll film things and take them apart. When you need clips, give me an exact shot list: the object, phone settings, angle, what to do with my hands, and how long.

You have my OK to commit, to merge into main, and to push to this repo's `origin` once it has one. Make technical decisions yourself and keep a short log in `docs/DECISIONS.md`. Stop for me only when something costs money, needs filming, or changes the direction of the project.

Start with the research workflow.
