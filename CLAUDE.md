# RepliCore

Turns phone clips of a machine, video and sound, into a working simulation that includes the parts the camera can't see.

- `docs/KICKOFF.md`: the goal, decisions already made, and milestones
- `docs/SPEC.md`: interfaces between lanes and who owns which folder (written during the first session)
- `docs/STATUS.md`: what works now and what's next

## This machine

- 6 cores, 16 GB of RAM, integrated Intel graphics, no CUDA. Other projects run on it at the same time.
- Heavy jobs, such as training, big renders and large sweeps, run one at a time across all projects. Wrap them so they hold the Windows named mutex `Global\projects-heavy-job` while they run. If the holder dies, the next one waiting gets an abandoned-mutex error but does hold the lock.

## Git

- Commit each finished piece with a message that says what changed and why. Don't pad or split commits to raise the count.
- Merge lane branches into `main` with a merge commit, after tests and review pass, then push.
- Raw clips and generated datasets stay out of git.

## Results

- Never fit on a clip that's used for scoring.
- Commit predictions for a real object before it's opened.
- Report failures along with successes, and say which numbers come from synthetic data.
