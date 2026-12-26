"""What a machine and a phone sound like, beyond what `Mechanism` and `Recording` say.

Each number is marked with where its ordinary range comes from:
  MEASURED  on plastic gears or on a real phone's rules, though never on a hand-cranked machine
  PAPER     a paper, patent or program gives the effect or the size, for something else
  GUESS     nobody we found has measured it

`Voice.ordinary(seed)` draws a machine from those ranges. `Voice.plain(seed)` is the same machine without the traps that
fool a tooth counter, so a trap can be switched on alone with `dataclasses.replace`.
"""

from __future__ import annotations

import zlib
from dataclasses import dataclass, replace

import numpy as np


SOUND = 202  # sets these streams apart from the generator's, which use the bare seed and [seed, 1] to [seed, 3]


def stream(seed: int, *layer) -> np.random.Generator:
    """Random numbers for one layer, so changing or adding a layer leaves the others as they were.

    The generator draws friction and the hand's motion from the same seeds. Without a number of our own, a machine's teeth
    would be made of the same draws as its friction."""
    return np.random.default_rng(np.random.SeedSequence((abs(int(seed)), SOUND, zlib.crc32(repr(layer).encode()))))


@dataclass(frozen=True)
class Voice:
    # The traps
    second: float = 0.0  # strength of a second contact per tooth against the first. GUESS, up to 0.5
    second_at: float = 0.5  # teeth after the first. PAPER: contact ratios in https://patents.google.com/patent/US6282502B1/en
    alternation: float = 0.0  # every other tooth is this much stronger, the rest as much weaker. GUESS, up to 0.1
    eccentric: float = 0.002  # how far teeth come early and late once a turn, in teeth. MEASURED, half of F_p below
    twice_db: float = 0.0  # how much louder the case is at twice the first mesh's usual tone. Off
    machining: int = 0  # cycles per turn of the first gear, left by the machine that cut it. Off. PAPER, see machining_db
    machining_db: float = 0.0  # against that gear's knocks. GUESS; that it exists: https://static-01.extrica.com/books/9786099603629/chapters/9786099603629_14.pdf

    # The teeth
    spacing: float = 0.005  # the worst tooth's error, in teeth. MEASURED, f_p of 29 moulded gears: https://www.mdpi.com/2073-4360/14/4/705/html
    pulse_s: float = 0.0003  # how long a contact lasts at 100 teeth a second. GUESS; shorter when faster is PAPER: https://arxiv.org/pdf/cond-mat/0209490
    every_hit: float = 0.15  # how much one tooth's knocks differ from turn to turn. GUESS
    hum_db: float = -10.0  # smooth part, from the changing stiffness, against the knocks. GUESS, -16 to -4
    worm: float = 0.3  # a worm slides more than it knocks. GUESS
    rattle_below: float = 0.5  # share of the usual load under which teeth can part. GUESS; that they do is PAPER: https://arxiv.org/pdf/1204.2636
    rattle: float = 0.5  # strength of the extra hits against an ordinary one. GUESS
    clunk: float = 3.0  # taking up the play, against a tooth contact at the same speed, which only glances. GUESS

    # Other couplings
    planet_window: float = 2.0  # how much louder a planet is near the phone, as exp(window (cos - 1)). GUESS; the idea is
    # PAPER: https://comptes-rendus.academie-sciences.fr/mecanique/item/10.1016/j.crme.2017.10.001.pdf
    ratchet: int = 0  # clutch clicks per turn, 0 for a silent roller clutch. PAPER for bike hubs, GUESS for the rest
    click: float = 0.5  # a click against a tooth contact at 100 teeth a second. Its spring sets it, not the speed. GUESS
    links: int = 80  # in the chain. GUESS
    link_spread: float = 0.1  # GUESS

    # The case, a flat plastic plate that is held at its edges
    case_m: tuple[float, float, float] = (0.2, 0.15, 0.0025)  # width, height, thickness. GUESS
    loss: float = 0.03  # loss factor. GUESS; printed ABS measured 0.011 to 0.031: https://www.mdpi.com/2073-4360/17/12/1615

    # The room and the phone
    phone_m: float = 0.3  # from the machine. Recording's default
    room_m3: float = 50.0  # GUESS
    background_slope: float = 4.5  # dB an octave, falling. GUESS
    low_hz: float = 100.0  # where the microphone fades out. GUESS
    high_hz: float = 17_000.0  # GUESS
    ripple_db: float = 5.0  # GUESS, inside the 10 dB either way that Android allows: https://source.android.com/docs/compatibility/14/android-14-cdd
    over_subtraction: float = 1.1  # PAPER: https://webrtc.googlesource.com/src/+/refs/heads/main/modules/audio_processing/ns/suppression_params.cc
    gain_speed: float = 6.0  # dB a second of the automatic gain. PAPER: WebRTC, for calls and not for camera apps

    @staticmethod
    def ordinary(seed: int) -> Voice:
        draw = lambda name, low, high: float(stream(seed, "voice", name).uniform(low, high))
        clicks = draw("clicks", 0, 1) < 0.5
        return Voice(
            second=draw("second", 0, 0.5),
            second_at=draw("second_at", 0.33, 0.66),
            alternation=draw("alternation", 0, 0.1),
            eccentric=draw("eccentric", 0.002, 0.014),
            spacing=draw("spacing", 0.001, 0.012),
            hum_db=draw("hum", -16, -4),
            ratchet=round(draw("ratchet", 18, 54)) if clicks else 0,
            links=round(draw("links", 40, 120)),
            case_m=(draw("width", 0.1, 0.25), draw("height", 0.1, 0.25), draw("thickness", 0.002, 0.003)),
            loss=draw("loss", 0.02, 0.06),
            room_m3=draw("room", 30, 80),
            background_slope=draw("slope", 3, 6),
            low_hz=draw("low", 60, 200),
            high_hz=draw("high", 14_000, 20_000),
            over_subtraction=draw("over", 1.0, 1.25),
        )

    @staticmethod
    def plain(seed: int = 0) -> Voice:
        return replace(Voice.ordinary(seed), second=0.0, alternation=0.0, eccentric=0.0, twice_db=0.0, machining=0)
