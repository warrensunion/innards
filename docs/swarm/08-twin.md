# 08 Twin

The twin has to move like the real machine: the same play when you reverse it, and the same time to stop when you let go. The simple twin only gets the ratio right.

**Your files:** `src/replicore/twin/`, `tests/test_twin.py`, `benchmarks/twin.py`.

**Read:** the design in [notes/08-twin.md](notes/08-twin.md) first, with the lead's decisions at the top. Then the section on friction, play and MuJoCo in `docs/RESEARCH.md`.

**Build**
- `build(posterior, folder, name)` for every coupling type: planetary sets as a tendon equation, clutches, chains, crown and worm gears, and linkages that close.
- Play as a limited tendon between two shafts. Without play, use a joint constraint.
- `measure_dynamics(evidence)` for play from reversals, and dry and viscous friction from coasting. Fit by integrating the motion, not by differentiating the angle.
- `fit_dynamics(posterior, evidence)`. Friction all at the crank leaves the output floating in its play, so share it out, as the design says. A coast gives friction divided by inertia, and only a hung weight gives real units. Keep `assumed` in `twin.json` honest about which you have. A clutch lets the output run on when you let go, so a coast and a hung weight feel different machines. In job 01's `truth.json`, `mechanism.dynamics` is the coasting one and `driven` is the one with the clutch carrying.
- A check that plays a held-out clip's crank motion into the twin and reports how far the output is off.

**Start from this measurement.** Largest coupling error at the output, over 24 random one- and two-mesh trains with a stiff hand:

| Timestep | Constraint settings | Blew up | No load | 0.05 N m on the output |
|---|---|---|---|---|
| 0.5 ms | `solref 0.004 1` (the simple version) | 0 of 24 | 2.1° | 11.9° |
| 1 ms | `solref 0.002 1`, `solimp 0.9999 0.9999 0.001 0.5 2` | 8 of 24 | 0.40° | 0.80° |
| 0.5 ms | `solref 0.001 1`, same `solimp` | 7 of 24 | 0.05° | 0.15° |

Stiff and stable at once is the open problem. Tying every shaft to the crank and better inertias are untried. MuJoCo's newer `discrete` integrator looks promising: with the second row's settings and limited tendons it gave 9.00° of play where the truth was 9°, on one two-mesh train. Nobody has run it on the 24 random trains.

**Done when**
- Over 300 random mechanisms, none blow up, and coupling error stays under 0.05° with 0.05 N m on the output.
- Planetary sets match their equation, and loops close within 0.05 mm.
- On held-out synthetic clips, play comes back within 0.1° or 10%, and friction within 15%, with error bars that hold.
- Motion on clips it never saw is predicted within 1° at the output, and you say how that grows with time.
- `twin.xml` loads in plain MuJoCo with nothing from this repo, and a page in your results says how `../botyard` should import it. Don't edit botyard.
