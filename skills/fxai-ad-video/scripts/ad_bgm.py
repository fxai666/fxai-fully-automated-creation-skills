#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""东方古风纯器乐背景音乐合成：五声音阶、古筝拨弦、弦乐铺底、竹笛点缀。

用法：python ad_bgm.py --duration 41.352 --out bgm.wav
"""
import argparse
import math
import os
import sys
import wave

import numpy as np

SR = 44100
BPM = 72.0
BEAT = 60.0 / BPM
PENTA = [146.83, 164.81, 185.00, 220.00, 246.94,
         293.66, 329.63, 369.99, 440.00, 493.88,
         587.33, 659.25, 739.99, 880.00, 987.77]
ORDER = [5, 7, 8, 10, 11, 12, 10, 8, 7, 9, 10, 8, 6, 7, 5, 8]
BASS = [146.83, 110.00, 123.47, 164.81]
FLUTE = [10, 11, 12, 10, 8, 7, 8, 10]


def pluck(freq, dur, rng):
    n = int(dur * SR)
    delay = max(2, int(round(SR / freq)))
    out = np.zeros(n, dtype=np.float64)
    buf = rng.uniform(-1.0, 1.0, delay)
    damp = 0.9965 - min(0.002, freq / 400000.0)
    for i in range(n):
        cur = buf[i % delay]
        nxt = buf[(i + 1) % delay]
        v = (cur + nxt) * 0.5 * damp
        buf[i % delay] = v
        out[i] = cur
    t = np.arange(n) / SR
    env = np.exp(-t * 1.35) * np.minimum(1.0, t / 0.004)
    body = 0.24 * np.sin(2 * np.pi * freq * t) * np.exp(-t * 2.1)
    return (out * 0.72 + body) * env


def pad(freq, dur, phase=0.0):
    n = int(dur * SR)
    t = np.arange(n) / SR
    att = np.minimum(1.0, t / 0.75)
    rel = np.minimum(1.0, (dur - t) / 1.1)
    env = np.clip(att * rel, 0.0, 1.0)
    sig = (np.sin(2 * np.pi * freq * t + phase)
           + 0.28 * np.sin(2 * np.pi * freq * 2 * t + phase * 1.3)
           + 0.09 * np.sin(2 * np.pi * freq * 3 * t))
    return sig * env * 0.32


def flute(freq, dur, rng):
    n = int(dur * SR)
    t = np.arange(n) / SR
    vib = 1.0 + 0.0045 * np.sin(2 * np.pi * 4.8 * t)
    ph = 2 * np.pi * np.cumsum(freq * vib) / SR
    env = np.minimum(1.0, t / 0.18) * np.minimum(1.0, (dur - t) / 0.45)
    breath = rng.normal(0, 1, n)
    k = np.ones(24) / 24.0
    breath = np.convolve(breath, k, mode="same")
    return (np.sin(ph) + 0.18 * np.sin(2 * ph) + 0.035 * breath) * np.clip(env, 0, 1) * 0.24


def reverb(sig, delay_s, decay):
    d = int(delay_s * SR)
    out = sig.copy()
    out[d:] += sig[:-d] * decay
    return out


def synth(duration, seed=20261228):
    rng = np.random.default_rng(seed)
    n = int(round(duration * SR))
    left = np.zeros(n, dtype=np.float64)
    right = np.zeros(n, dtype=np.float64)

    def add(buf, start, sig, pan=0.0):
        i = int(round(start * SR))
        if i >= n or i + len(sig) <= 0:
            return
        a, b = max(0, i), min(n, i + len(sig))
        chunk = sig[a - i:b - i]
        buf[a:b] += chunk * math.sqrt(0.5 * (1 - pan))
        other = right if buf is left else left
        other[a:b] += chunk * math.sqrt(0.5 * (1 + pan))

    bars = int(math.ceil(duration / (BEAT * 4))) + 1
    for bar in range(bars):
        t0 = bar * BEAT * 4
        add(left, t0, pad(BASS[bar % len(BASS)], BEAT * 4.4), -0.18)
        add(right, t0, pad(BASS[bar % len(BASS)] * 1.5, BEAT * 4.4, 0.7), 0.18)
        for step in range(8):
            idx = ORDER[(bar * 8 + step) % len(ORDER)]
            amp = 0.78 + 0.22 * rng.random()
            p = pluck(PENTA[idx], 2.4, rng) * amp
            add(left, t0 + step * BEAT * 0.5, p, -0.30 + 0.12 * (step % 4))
            add(right, t0 + step * BEAT * 0.5 + 0.018, p, 0.30 - 0.12 * (step % 4))
        if bar % 2 == 1:
            f = PENTA[FLUTE[(bar // 2) % len(FLUTE)]]
            s = flute(f, BEAT * 2.2, rng)
            add(left, t0 + BEAT * 1.0, s, 0.22)
            add(right, t0 + BEAT * 1.0, s, -0.12)

    for ch in (left, right):
        wet = np.zeros_like(ch)
        for d, g in ((0.137, 0.24), (0.229, 0.17), (0.367, 0.11)):
            wet = reverb(wet, d, g)
        wet += reverb(ch, 0.091, 0.14)
        ch[:] = ch * 0.82 + wet * 0.34

    stereo = np.stack([left, right], axis=1)
    fade_in = int(min(1.4, duration * 0.1) * SR)
    fade_out = int(min(2.0, duration * 0.12) * SR)
    stereo[:fade_in] *= np.linspace(0, 1, fade_in)[:, None]
    stereo[-fade_out:] *= np.linspace(1, 0, fade_out)[:, None]
    peak = float(np.max(np.abs(stereo))) or 1.0
    stereo = stereo / peak * 0.92
    return (stereo * 32767).astype("<i2")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--duration", type=float, required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--seed", type=int, default=20261228)
    a = ap.parse_args()
    data = synth(a.duration, a.seed)
    with wave.open(a.out, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(data.tobytes())
    print("[BGM] %s（%.3fs，%d 采样）" % (a.out, a.duration, len(data)), flush=True)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
