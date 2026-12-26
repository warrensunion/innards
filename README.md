# RepliCore

Film a machine with a phone and get back a working simulation of it, including the gears and linkages the camera can't see.

Video shows how the visible parts move. Sound carries a tone at each gear's tooth count times its shaft speed. Together they narrow down what's inside, and the result is a simulated twin you can crank yourself.

**Status:** the first version works on synthetic clips of simple gearboxes. Nothing has been tried on a real machine yet. [docs/STATUS.md](docs/STATUS.md) has the numbers and what's next.

## Try it

You need Python 3.12 or later, and Node.js 22.12 or later, or 20.19 or later within version 20. On Windows:

```powershell
python -m venv .venv
```
```powershell
.venv\Scripts\python -m pip install -e ".[dev]"
```
```powershell
.venv\Scripts\replicore demo
```

The demo films a synthetic box with a crank, an output wheel and two hidden gears, works out the tooth counts from the film, its sound, and where the crank and the output wheel are in the picture, and opens the twin in your browser. Drag the crank to turn it.

For your own clips, [docs/FILMING.md](docs/FILMING.md) says how to film a machine and run RepliCore on it. It hasn't been tried on a real one yet. The first command works out what's inside, and the second shows the twin:

```powershell
.venv\Scripts\replicore run clips\gearbox\steady clips\gearbox\slow --out predictions\gearbox
```
```powershell
.venv\Scripts\replicore view predictions\gearbox
```

`replicore demo --teeth 48,16,36,12` hides a second pair of gears. Several gear sets then explain the clip equally well, and it says so.

## Read more

- [docs/KICKOFF.md](docs/KICKOFF.md): the goal and the plan
- [docs/RESEARCH.md](docs/RESEARCH.md): what others have done, and what we rely on
- [docs/SPEC.md](docs/SPEC.md): how the parts fit together
- [docs/swarm](docs/swarm/README.md): the jobs being built in parallel
