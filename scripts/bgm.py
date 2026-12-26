#!/usr/bin/env python3
"""영상 배경음악 assets/bgm.m4a를 새로 만든다. (numpy와 ffmpeg 필요, 평소에는 실행할 일이 없다)

코드로 직접 합성한 곡이라 음원 저작권이 걸리지 않는다. 116BPM, 약 66초."""
import subprocess
from pathlib import Path

import numpy as np

SR, BPM, BARS = 48000, 116, 32
BEAT = 60 / BPM
rng = np.random.default_rng(7)
left, right = (np.zeros(int(SR * (BARS * 4 * BEAT + 2)), np.float32) for _ in range(2))


def hz(note):
    return 440 * 2 ** ((note - 69) / 12)


def add(sound, at, gain, pan=0.0):
    i = int(at * SR)
    left[i:i + len(sound)] += sound * gain * (1 - max(pan, 0))
    right[i:i + len(sound)] += sound * gain * (1 + min(pan, 0))


def t(seconds):
    return np.arange(int(SR * seconds)) / SR


def highpass(x):
    return np.diff(x, prepend=0)


def saw(note, seconds, partials):
    x = t(seconds)
    return sum(np.sin(2 * np.pi * hz(note) * k * x) / k for k in range(1, partials + 1))


x = t(.32)
KICK = np.sin(2 * np.pi * (48 * x + 9 * (1 - np.exp(-x * 32)))) * np.exp(-x * 11)
x = t(.18)
CLAP = highpass(rng.normal(size=len(x))) * np.exp(-x * 26)
x = t(.05)
HAT = highpass(highpass(rng.normal(size=len(x)))) * np.exp(-x * 95)

CHORDS = [(57, 60, 64, 67), (53, 57, 60, 64), (48, 55, 60, 64), (55, 59, 62, 69)]  # Am7 F C G
for bar in range(BARS):
    start, chord = bar * 4 * BEAT, CHORDS[bar % 4]
    full = bar >= 2
    x = t(4 * BEAT)
    pad = sum(saw(n, 4 * BEAT, 4) for n in chord) * np.minimum(1, x * 5) * np.minimum(1, (4 * BEAT - x) * 8)
    pump = 1 - .55 * np.exp(-(x % BEAT) * 9)
    add(pad * pump, start, .028)
    for step in range(8):
        at = start + step * BEAT / 2
        x = t(BEAT / 2 * .9)
        add(np.tanh(1.6 * saw(chord[0] - 24, BEAT / 2 * .9, 5)) * np.exp(-x * 5), at, .17 if step % 2 else .08)
        add(HAT, at + (BEAT / 4 if step % 4 == 3 else 0), .05 if step % 2 else .03, .3)
    for step, pick in enumerate((0, 2, 3, 1, 2, 0, 3, 2)):
        x = t(.4)
        pluck = np.sin(2 * np.pi * hz(chord[pick] + 12) * x + 1.4 * np.sin(4 * np.pi * hz(chord[pick] + 12) * x) * np.exp(-x * 14)) * np.exp(-x * 9)
        add(pluck, start + step * BEAT / 2, .085, -.4 if step % 2 else .4)
        add(pluck, start + (step + 1.5) * BEAT / 2, .028, .5 if step % 2 else -.5)
    for beat in range(4):
        add(KICK, start + beat * BEAT, .5)
        if full and beat % 2:
            add(CLAP, start + beat * BEAT, .16)

mix = np.tanh(np.stack([left, right], 1) * 1.25)
out = Path(__file__).resolve().parent.parent / "assets" / "bgm.m4a"
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", "-",
                "-af", "loudnorm=I=-15:TP=-1.5", "-ar", str(SR), "-c:a", "aac", "-b:a", "128k", str(out)],
               input=mix.astype("<f4").tobytes(), check=True)
print(out)
