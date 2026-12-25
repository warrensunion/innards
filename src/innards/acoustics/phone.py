"""The room, the microphone and what a phone does to sound before it saves it."""

from __future__ import annotations

from fractions import Fraction
from io import BytesIO

import av
import numpy as np
from scipy import fft
from scipy.ndimage import minimum_filter1d
from scipy.signal import butter, lfilter, sosfreqz

from ..shot import Recording
from .voice import Voice

RATE = 48_000
LOUDNESS = 10 ** (-26 / 20)  # what a clip is saved at. GUESS
LINEAR = 0.8  # above this the limiter bends


def room(echo_s: float, voice: Voice, rng: np.random.Generator) -> np.ndarray:
    """Straight to the phone, then noise that dies away by 60 dB in `echo_s`. The two are equally loud at the critical
    distance: https://en.wikipedia.org/wiki/Critical_distance"""
    if echo_s <= 0:
        return np.ones(1)
    t = np.arange(1, int(1.2 * echo_s * RATE)) / RATE
    tail = rng.standard_normal(len(t)) * np.exp(-6.9 * t / echo_s)
    critical = 0.057 * np.sqrt(voice.room_m3 / echo_s)
    return np.append(1.0, tail * voice.phone_m / critical / np.sqrt(np.sum(tail**2)))


class Microphone:
    """Bumpy in between and fading out at both ends. One phone keeps its curve."""

    def __init__(self, voice: Voice, rng: np.random.Generator):
        self.voice = voice
        self.bumps = rng.uniform(-voice.ripple_db, voice.ripple_db, 24)

    def response(self, f: np.ndarray) -> np.ndarray:
        at = np.linspace(np.log(50), np.log(22_000), len(self.bumps))
        ripple = np.interp(np.log(np.maximum(f, 1)), at, self.bumps)
        low = sosfreqz(butter(2, self.voice.low_hz, "highpass", fs=RATE, output="sos"), f, fs=RATE)[1]
        high = sosfreqz(butter(4, self.voice.high_hz, "lowpass", fs=RATE, output="sos"), f, fs=RATE)[1]
        return low * high * 10 ** (ripple / 20)

    def __call__(self, sound: np.ndarray, echo: np.ndarray = np.ones(1)) -> np.ndarray:
        size = fft.next_fast_len(len(sound) + len(echo) + RATE // 20, real=True)
        curve = self.response(np.linspace(0, RATE / 2, 4097))
        f = np.arange(size // 2 + 1) / size * 8192
        at = np.minimum(f.astype(int), 4095)
        curve = curve[at] + (f - at) * (curve[at + 1] - curve[at])
        return fft.irfft(fft.rfft(sound, size) * fft.rfft(echo, size) * curve, size)[: len(sound)]


def background(n: int, voice: Voice, rng: np.random.Generator) -> np.ndarray:
    size = fft.next_fast_len(n, real=True)
    f = np.maximum(np.arange(size // 2 + 1) * RATE / size, 40)
    return fft.irfft(fft.rfft(rng.standard_normal(size)) * (f / 1000) ** (-voice.background_slope / 6.02), size)[:n]


def bumps(n: int, per_second: float, rng: np.random.Generator) -> np.ndarray:
    """Hands on the phone and on the table: dull thuds, 3 to 10 times as loud as the machine for 5 to 40 ms. GUESS"""
    out = np.zeros(n)
    for _ in range(rng.poisson(per_second * n / RATE)):
        i, length = int(rng.uniform(0, n)), rng.uniform(0.005, 0.04)
        k = np.arange(int(3 * length * RATE))
        thud = rng.standard_normal(len(k)) * np.exp(-k / (length * RATE))
        pole = np.exp(-2 * np.pi * np.exp(rng.uniform(np.log(200), np.log(2000))) / RATE)
        thud = lfilter([1 - pole], [1, -pole], thud)
        thud *= rng.uniform(3, 10) / np.sqrt(np.mean(thud[: int(length * RATE)] ** 2))
        out[i : i + len(k)] += thud[: n - i]
    return out


def save(sound: np.ndarray, rec: Recording, voice: Voice, counted: slice) -> np.ndarray:
    # The level is set before the suppressor. Setting it afterwards would turn back up what the suppressor took away.
    sound = sound * LOUDNESS / (np.sqrt(np.mean(sound[counted] ** 2)) + 1e-12)
    if rec.suppression_db > 0:
        sound = suppress(sound, rec.suppression_db, voice.over_subtraction)
    if rec.gain_db > 0:
        sound = automatic_gain(sound, rec.gain_db, voice.gain_speed)
    return limit(sound).astype(np.float32)


FRAME, HOP = RATE // 50, RATE // 100  # 20 ms, every 10
MEMORY = 150  # frames in which the suppressor looks for its quietest moment
QUIETEST = 0.58  # of steady noise, how the quietest of MEMORY smoothed frames compares with the mean (measured)


def suppress(sound: np.ndarray, most_db: float, over: float) -> np.ndarray:
    """Turn down whatever has been there steadily for a second and a half. WebRTC's gain rule, with a simpler guess of the
    noise: https://webrtc.googlesource.com/src/+/refs/heads/main/modules/audio_processing/ns/wiener_filter.cc

    It can't tell a room from a machine that keeps turning, so it eats into both."""
    window = np.sqrt(0.5 - 0.5 * np.cos(2 * np.pi * np.arange(FRAME) / FRAME))
    padded = np.pad(sound, (HOP, FRAME + HOP))
    count = (len(padded) - FRAME) // HOP
    frames = np.lib.stride_tricks.sliding_window_view(padded, FRAME)[: count * HOP : HOP]
    spectra = fft.rfft(frames * window, axis=1)
    power = np.abs(spectra) ** 2 + 1e-20
    smooth = lfilter([0.1], [1, -0.9], power, axis=0, zi=0.9 * power[1:11].mean(axis=0)[None])[0]
    noise = minimum_filter1d(smooth, MEMORY, axis=0, origin=MEMORY // 2 - 1, mode="nearest") / QUIETEST
    above = np.maximum(power / noise - 1, 0)
    least, kept, gain = 10 ** (-most_db / 20), above[0], np.empty_like(power)
    for i in range(count):
        prior = 0.98 * kept + 0.02 * above[i]
        gain[i] = np.clip(prior / (over + prior), least, 1)
        kept = gain[i] ** 2 * power[i] / noise[i]
    pieces = fft.irfft(spectra * gain, FRAME, axis=1) * window
    out = np.zeros(count * HOP + FRAME)
    for half in range(2):
        out[half * HOP : half * HOP + count * HOP] += pieces[:, half * HOP : (half + 1) * HOP].ravel()
    return out[HOP : HOP + len(sound)]


def automatic_gain(sound: np.ndarray, most_db: float, speed: float) -> np.ndarray:
    """Push the level towards the usual one, slowly, and never by more than `most_db`."""
    count = -(-len(sound) // HOP)
    power = np.mean(np.pad(sound, (0, count * HOP - len(sound))).reshape(count, HOP) ** 2, axis=1)
    level = 10 * np.log10(lfilter([0.05], [1, -0.95], power, zi=[0.95 * power[:20].mean()])[0] + 1e-12)
    wanted = np.clip(20 * np.log10(LOUDNESS) - level, -most_db, most_db)
    gain, now, step = np.empty(count + 1), 0.0, speed * HOP / RATE
    for i in range(count):
        gain[i] = now
        now += np.clip(wanted[i] - now, -step, step)
    gain[count] = now
    return sound * 10 ** (np.interp(np.arange(len(sound)) / HOP, np.arange(count + 1), gain) / 20)


def limit(sound: np.ndarray) -> np.ndarray:
    over = np.abs(sound) - LINEAR
    return np.where(over > 0, np.sign(sound) * (LINEAR + (1 - LINEAR) * np.tanh(over / (1 - LINEAR))), sound)


def through_aac(sound: np.ndarray, bitrate: int = 128_000) -> np.ndarray:
    """What is left after the file writer has encoded a sound and a listener has decoded it. The length stays the same."""
    out = np.zeros(len(sound) + 4096, np.float32)
    with av.open(encode_aac(sound, bitrate)) as f:
        for frame in f.decode(audio=0):
            at, piece = round(frame.time * RATE), frame.to_ndarray()[0]
            if at < 0:
                at, piece = 0, piece[-at:]
            piece = piece[: max(0, len(out) - at)]
            out[at : at + len(piece)] = piece
    return out[: len(sound)]


def encode_aac(sound: np.ndarray, bitrate: int) -> BytesIO:
    file = BytesIO()
    with av.open(file, "w", format="mp4") as f:
        voice = f.add_stream("aac", rate=RATE, layout="mono", bit_rate=bitrate)
        for start in range(0, len(sound), 1024):
            block = av.AudioFrame.from_ndarray(np.asarray(sound[None, start : start + 1024], np.float32), format="fltp", layout="mono")
            block.sample_rate, block.pts, block.time_base = RATE, start, Fraction(1, RATE)
            f.mux(voice.encode(block))
        f.mux(voice.encode(None))
    file.seek(0)
    return file
