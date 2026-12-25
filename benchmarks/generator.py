"""Check the generator on many random machines, time it, and draw a contact sheet to look at. All of it is synthetic.

    python benchmarks/generator.py sheet --seed 0          20 cases over all levels, to data/generator/sheet.png
    python benchmarks/generator.py motion --seed 1100      200 cases: does every shaft follow the equations?
    python benchmarks/generator.py play --seed 1100        lost motion and coasting against sums done by hand
    python benchmarks/generator.py speed --seed 1100       seconds per 8-second clip
"""

from __future__ import annotations

import argparse
import time
from pathlib import Path
from tempfile import TemporaryDirectory

import cv2
import numpy as np

from innards.clip import Clip
from innards.generator import make_clip, random_case

DATA = Path(__file__).resolve().parents[1] / "data" / "generator"


def sheet(seed: int, count: int) -> None:
    """One frame of each clip, a third of the way in, with the parts circled where a person is said to have clicked."""
    tiles = []
    for i in range(count):
        level = 1 + i * 5 // count
        m, shot, camera, recording = random_case(seed + i, level)
        folder = DATA / f"{seed + i:05d}-{level}"
        if not (folder / "truth.json").exists():
            make_clip(m, folder, shot, camera, recording, seed + i)
        clip = Clip.open(folder)
        third = shot.seconds / 3
        frame = next(f for t, f in clip.frames() if t >= third).copy()
        for p in clip.info.parts:
            cv2.circle(frame, tuple(int(v) for v in p.centre), int(p.radius), (255, 0, 255), 1, cv2.LINE_AA)
        kinds = "+".join(getattr(c, "kind", type(c).__name__.lower()) for c in m.couplings)
        for y, text in ((16, f"L{level} seed {seed + i} {shot.action} {shot.crank_hz:.2f}/s"), (34, kinds), (392, f"tilt {camera.tilt_deg} shake {camera.shake_px} readout {camera.readout_s * 1000:.0f}ms light {camera.brightness} crf {camera.crf}")):
            cv2.putText(frame, text, (6, y), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (0, 0, 0), 3, cv2.LINE_AA)
            cv2.putText(frame, text, (6, y), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (255, 255, 255), 1, cv2.LINE_AA)
        tiles.append(frame)
        print(f"{seed + i} level {level}: {kinds}, {shot.action}", flush=True)
    rows = [cv2.hconcat(tiles[i : i + 4]) for i in range(0, len(tiles), 4)]
    DATA.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(DATA / "sheet.png"), cv2.vconcat(rows)[:, :, ::-1])
    print(DATA / "sheet.png")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", choices=("sheet",))
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--count", type=int, default=20)
    args = parser.parse_args()
    sheet(args.seed, args.count)


if __name__ == "__main__":
    main()
