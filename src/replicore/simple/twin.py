"""Write the twin: twin.xml for MuJoCo, and twin.json with what was inferred and how sure we are."""

from __future__ import annotations

import json
import os
from pathlib import Path

from ..mechanism import Mechanism, Mesh
from ..posterior import Posterior
from .mjcf import FACE, place, to_mjcf

SCHEMA = "replicore.twin/1"


def build(posterior: Posterior, folder: Path, name: str) -> Path:
    """Build the likeliest mechanism of the likeliest group. Returns the path of twin.json."""
    best = posterior.best
    m = place(best.mechanism)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "twin.xml").write_text(to_mjcf(m), encoding="utf-8")
    twin = {
        "schema": SCHEMA,
        "name": name,
        "model": "twin.xml",
        "units": {"length": "m", "angle": "rad", "time": "s", "mass": "kg", "torque": "N m"},
        "input": m.input,
        "shafts": [{"name": s.name, "joint": s.name, "visible": s.visible, "position": s.position} for s in m.shafts],
        "gears": _gears(m),
        "couplings": m.to_json()["couplings"],
        "probability": {
            "mechanism": best.probability,
            "group": posterior.group_probability(best.group),
            "group_size": len(posterior.group(best.group)),
            "none_of_these": posterior.none_of_these,
        },
        "alternatives": _alternatives(posterior),
        # Numbers in twin.xml that no evidence supports yet. Whoever imports the twin needs to know which they are.
        "assumed": ["scale", "layout", "mass", "friction", "backlash"],
    }
    path, part = folder / "twin.json", folder / "twin.json.part"
    part.write_text(json.dumps(twin, indent=1), encoding="utf-8")
    os.replace(part, path)  # so it's there whole or not at all
    return path


def _gears(m: Mechanism) -> list[dict]:
    gears = []
    for i, c in enumerate(m.couplings):
        if not isinstance(c, Mesh):
            continue
        for shaft, teeth in ((c.a, c.teeth_a), (c.b, c.teeth_b)):
            gears.append(
                {
                    "shaft": shaft,
                    "teeth": teeth,
                    "internal": c.kind == "internal" and teeth == max(c.teeth_a, c.teeth_b),
                    "pitch_radius": m.module * teeth / 2,
                    "face": FACE,
                    "z": -FACE * 1.5 * (i + 0.5),
                    "coupling": i,
                }
            )
    return gears


def _alternatives(posterior: Posterior, most: int = 12) -> list[dict]:
    """The one that was built comes first."""
    best = posterior.best
    return [
        {"probability": h.probability, "group": h.group, "couplings": h.mechanism.to_json()["couplings"]}
        for h in [best, *(h for h in posterior.hypotheses if h is not best)][:most]
    ]
