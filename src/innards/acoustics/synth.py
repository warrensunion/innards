"""From shaft angles to the samples a phone would save."""

from __future__ import annotations

import numpy as np
from scipy import fft
from scipy.signal import resample_poly

from ..mechanism import Mechanism
from ..shot import Recording
from . import phone
from .case import Case, louder_at
from .contacts import Contacts, Hits, Hum
from .phone import RATE
from .voice import Voice, stream

HUM_RATE = RATE // 8  # hums stop well below 3 kHz, so they are made at this rate and brought up


def synthesize(
    m: Mechanism, t: np.ndarray, angles: dict[str, np.ndarray], recording: Recording, seed: int,
    machine_seed: int | None = None, voice: Voice | None = None,
) -> np.ndarray:
    """Mono float32 at 48 kHz from t[0] to t[-1], for angles at any regular rate. Loudness is set over t >= 0.

    `machine_seed`, or `seed` without one, decides the teeth, the case and, unless `voice` is given, everything else about
    how the machine and the phone sound. `delay_s` and `bitrate` are left to whoever writes the file.
    """
    machine = seed if machine_seed is None else machine_seed
    voice = voice or Voice.ordinary(machine)
    n = int((t[-1] - t[0]) * RATE + 1e-6)
    counted = slice(min(max(0, round(-t[0] * RATE)), n - 1), None)
    dry, usual = _machine(m, t, angles, recording, voice, seed, machine, n)
    heard = phone.Microphone(voice, stream(machine, "microphone"))
    machine_sound = heard(dry, phone.room(recording.echo_s, voice, stream(seed, "room")))
    level = float(np.sqrt(np.mean(machine_sound[counted] ** 2)))
    if level < 1e-6 * usual:  # nothing in it makes a sound, so there is only the room, as loud as if something did
        machine_sound, level = np.zeros(n), usual
    noise = heard(phone.background(n, voice, stream(seed, "background")))
    noise *= level * 10 ** (recording.noise_db / 20) / np.sqrt(np.mean(noise[counted] ** 2))
    bumps = heard(phone.bumps(n, recording.knocks_per_s, stream(seed, "bumps"))) * level
    return phone.save(machine_sound + noise + bumps, recording, voice, counted)


def _machine(m, t, angles, rec, voice, seed, machine, n) -> tuple[np.ndarray, float]:
    """The machine alone, close by, and how loud 100 even teeth a second would be."""
    case = Case(voice, stream(machine, "case"))
    size = fft.next_fast_len(n + len(case.t), real=True)
    total = np.zeros(size // 2 + 1, complex)
    hum = np.zeros(-(-n // (RATE // HUM_RATE)) + 1)
    contacts = Contacts(m, t, angles, rec, voice, seed, machine)
    for i, source in enumerate(contacts.sources()):
        if source.hits:
            ring = case.rings(stream(machine, "place", i))
            total += fft.rfft(pulses(source.hits, voice, n, t[0]), size) * fft.rfft(ring, size)
        for h in source.hums:
            _add_hum(hum, h, contacts.t)
    sound = fft.irfft(total, size)[:n]
    usual = np.sqrt(100 / RATE) * case.loudness(voice.pulse_s)
    if hum.any():
        sound += usual / HUM_RMS * resample_poly(hum, RATE // HUM_RATE, 1)[:n]
    if voice.twice_db:
        sound = louder_at(sound, 2 * contacts.usual_tone(), voice.twice_db)
    return sound, usual


HUM_RMS = float(np.sqrt((1 + 1 / 4 + 1 / 9) / 2))


def pulses(hits: list[Hits], voice: Voice, n: int, start: float) -> np.ndarray:
    """Half-sine pushes at their exact times, shorter when faster, each adding up to its size."""
    t = (np.concatenate([h.t for h in hits]) - start) * RATE
    size = np.concatenate([h.size for h in hits])
    width = RATE * voice.pulse_s * (np.concatenate([h.speed for h in hits]) / 100) ** -0.2
    first = np.floor(t).astype(int)
    longest = int(np.ceil(width.max())) + 1 if len(t) else 1
    at = first[:, None] + np.arange(longest)
    done = lambda u: 0.5 - 0.5 * np.cos(np.pi * np.clip(u, 0, 1))  # share of the push that is over
    edges = (first[:, None] + np.arange(longest + 1) - t[:, None]) / width[:, None]
    push = np.diff(done(edges), axis=1) * size[:, None]
    keep = (at >= 0) & (at < n)
    return np.bincount(at[keep], push[keep], minlength=n)


def _add_hum(out: np.ndarray, h: Hum, t: np.ndarray) -> None:
    clock = t[0] + np.arange(len(out)) / HUM_RATE
    turn = np.exp(2j * np.pi * np.interp(clock, t, h.count))
    level, power = np.interp(clock, t, h.level), 1.0
    for strength, phase in zip(h.harmonics, h.phases):
        power = power * turn
        out += strength * level * (power * np.exp(1j * phase)).real
