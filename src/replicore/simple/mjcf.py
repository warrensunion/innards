"""Mechanism -> MuJoCo model. Meshes become joint constraints, not tooth contact, so nothing in it may collide: a gear
inside a ring gear would jam.

Frame: metres, z towards the camera, gravity along -y (the case stands upright). Joint names are shaft names.
Geom groups: 1 case, 2 parts seen from outside, 3 hidden parts (MuJoCo leaves group 3 out of renders by default).
"""

from __future__ import annotations

from dataclasses import replace

import numpy as np

from ..mechanism import Mechanism, Mesh

FACE = 0.006  # gear face width
DENSITY = 1200  # plastic, kg/m^3
MODULE = 0.0015


def place(m: Mechanism) -> Mechanism:
    """Give every shaft a position, laying the train out along +x with gears just touching."""
    module = m.module or MODULE
    at = {m.input: np.zeros(2)}
    for c in m.couplings:
        if not isinstance(c, Mesh) or c.a not in at:
            raise NotImplementedError(f"the simple layout only handles trains listed from the input: {c}")
        gap = c.teeth_b - c.teeth_a if c.kind == "internal" else c.teeth_a + c.teeth_b
        at[c.b] = at[c.a] + [module * gap / 2, 0]
    shafts = tuple(replace(s, position=tuple(float(v) for v in at[s.name])) for s in m.shafts)
    return replace(m, shafts=shafts, module=module)


def outside(m: Mechanism) -> dict[str, float]:
    """Radius in metres of the part on the outside end of each visible shaft."""
    spots = {s.name: np.array(s.position) for s in m.shafts if s.visible}
    nearest = min(np.hypot(*(a - b)) for a in spots.values() for b in spots.values() if a is not b)
    return {name: nearest * (0.52 if name == m.input else 0.36) for name in spots}


def to_mjcf(m: Mechanism) -> str:
    m = place(m) if any(s.position is None for s in m.shafts) else m
    depth = FACE * 1.5 * len(m.couplings)
    radii = outside(m)
    lo, hi = _bounds(m)
    centre, half = (lo + hi) / 2, (hi - lo) / 2
    reach = max(half[0] / 1.6, half[1]) * 1.15
    bodies, ties = [], []
    for s in m.shafts:
        geoms = []
        for i, c in enumerate(m.couplings):
            for name, teeth in ((c.a, c.teeth_a), (c.b, c.teeth_b)):
                if name == s.name:
                    z = -FACE * 1.5 * (i + 0.5)
                    geoms.append(
                        f'<geom type="cylinder" size="{m.module * teeth / 2:.6g} {FACE / 2}" pos="0 0 {z:.6g}" '
                        f'group="3" rgba=".85 .7 .35 1" density="{DENSITY}" contype="0" conaffinity="0"/>'
                    )
        if s.visible:
            geoms.append(_crank(radii[s.name]) if s.name == m.input else _wheel(radii[s.name]))
        joint = f'<joint name="{s.name}" type="hinge" axis="0 0 1" damping="1e-5" armature="1e-5"/>'
        bodies.append(
            f'<body name="{s.name}" pos="{s.position[0]:.6g} {s.position[1]:.6g} 0">{joint}{"".join(geoms)}</body>'
        )
    for c in m.couplings:
        ties.append(f'<joint joint1="{c.b}" joint2="{c.a}" polycoef="0 {c.ratio:.12g} 0 0 0" solref="0.004 1"/>')
    return f"""<mujoco model="replicore">
<compiler angle="radian"/>
<option timestep="0.0005" integrator="implicitfast" gravity="0 -9.81 0"/>
<visual><global offwidth="1280" offheight="800"/><headlight ambient=".3 .3 .3" diffuse=".25 .25 .25"/></visual>
<asset>
<texture name="room" type="2d" builtin="checker" rgb1=".45 .42 .4" rgb2=".5 .47 .45" width="256" height="256"/>
<material name="room" texture="room" texrepeat="7 5"/>
</asset>
<worldbody>
<light pos="{centre[0] - reach:.4g} {reach:.4g} {reach * 4:.4g}" dir=".25 -.25 -1" diffuse=".35 .35 .35"/>
<camera name="front" pos="{centre[0]:.6g} {centre[1]:.6g} {reach / np.tan(0.35):.6g}" fovy="{np.degrees(0.7):.6g}"/>
<geom type="plane" size="{reach * 4:.4g} {reach * 4:.4g} .01" pos="{centre[0]:.4g} 0 {-depth - 0.01:.4g}" material="room" group="1" contype="0" conaffinity="0"/>
<geom name="case" type="box" size="{half[0]:.6g} {half[1]:.6g} {depth / 2 + 0.002:.6g}" pos="{centre[0]:.6g} {centre[1]:.6g} {-depth / 2:.6g}" rgba=".75 .77 .8 1" group="1" contype="0" conaffinity="0"/>
{"".join(bodies)}
</worldbody>
<equality>{"".join(ties)}</equality>
<actuator><velocity name="hand" group="1" joint="{m.input}" kv="0.2"/></actuator>
</mujoco>"""


def _bounds(m: Mechanism) -> tuple[np.ndarray, np.ndarray]:
    lo, hi, sweep = [], [], outside(m)
    at = {s.name: np.array(s.position) for s in m.shafts}
    for c in m.couplings:
        for name, teeth in ((c.a, c.teeth_a), (c.b, c.teeth_b)):
            r = max(m.module * (teeth / 2 + 3), sweep.get(name, 0) * 1.12)
            lo.append(at[name] - r)
            hi.append(at[name] + r)
    return np.min(lo, axis=0), np.max(hi, axis=0)


def _geom(kind: str, size: str, pos: str, rgba: str) -> str:
    return (
        f'<geom type="{kind}" size="{size}" pos="{pos}" rgba="{rgba} 1" group="2" density="400" '
        'contype="0" conaffinity="0"/>'
    )


def _crank(r: float) -> str:
    arm = _geom("box", f"{r / 2:.5g} {r * 0.1:.5g} .0015", f"{r / 2:.5g} 0 .012", ".15 .16 .2")
    knob = _geom("cylinder", f"{r * 0.17:.5g} .004", f"{r * 0.95:.5g} 0 .016", ".95 .45 .1")
    return arm + knob + _geom("cylinder", f"{r * 0.14:.5g} .003", "0 0 .012", ".3 .3 .34")


def _wheel(r: float) -> str:
    disc = _geom("cylinder", f"{r:.5g} .0015", "0 0 .006", ".93 .93 .9")
    dot = _geom("cylinder", f"{r * 0.2:.5g} .0004", f"{r * 0.7:.5g} 0 .0078", ".1 .3 .85")
    bar = _geom("box", f"{r * 0.3:.5g} {r * 0.06:.5g} .0003", f"0 {-r * 0.55:.5g} .0077", ".8 .15 .2")
    return disc + dot + bar
