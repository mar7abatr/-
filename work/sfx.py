"""Restrained sound design under the original voice-over (timings shared with render.py)."""
import wave, os, sys
import numpy as np
from scipy.signal import butter, sosfilt

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import render as r

SR = 48000; DUR = r.DUR; n = int(SR * DUR)
rng = np.random.default_rng(5)
L = np.zeros(n); R = np.zeros(n)

def add(sig, t, pan=0.0, gain=1.0):
    i = int(t * SR); j = min(n, i + len(sig))
    if j <= i or i < 0: return
    s = sig[: j - i] * gain
    L[i:j] += s * np.sqrt(0.5 * (1 - pan)); R[i:j] += s * np.sqrt(0.5 * (1 + pan))

def env(m, a, rr):
    e = np.ones(m); ai = min(m // 2, max(1, int(a * SR))); ri = min(m // 2, max(1, int(rr * SR)))
    e[:ai] = np.linspace(0, 1, ai) ** 2; e[-ri:] *= np.linspace(1, 0, ri) ** 2
    return e
def bp(x, lo, hi, o=2): return sosfilt(butter(o, [lo, hi], btype="band", fs=SR, output="sos"), x)
def lp(x, f, o=2): return sosfilt(butter(o, f, btype="low", fs=SR, output="sos"), x)
def norm(x): return x / (np.abs(x).max() + 1e-9)

def whoosh(dur, lo=300, hi=3500):
    m = int(dur * SR); x = rng.normal(0, 1, m); out = np.zeros(m); bands = np.geomspace(lo, hi, 7)
    pos = np.sin(np.linspace(0, np.pi, m))
    for k in range(len(bands) - 1):
        out += bp(x, bands[k], bands[k + 1]) * np.exp(-((pos - k / (len(bands) - 2)) ** 2) / 0.05)
    return norm(out * np.sin(np.linspace(0, np.pi, m)) ** 1.5)

def ping(f, dur=0.9, decay=5.0):
    tt = np.arange(int(dur * SR)) / SR
    s = (np.sin(2 * np.pi * f * tt) + 0.3 * np.sin(2 * np.pi * f * 2.01 * tt)) * np.exp(-decay * tt) * env(len(tt), 0.004, 0.05)
    d = int(0.11 * SR); o = s.copy(); o[d:] += 0.35 * s[:-d]
    return norm(o)

def tick(f=2200, dur=0.045):
    tt = np.arange(int(dur * SR)) / SR
    return np.sin(2 * np.pi * f * tt) * np.exp(-70 * tt)

def thump(dur=1.4, f0=60):
    tt = np.arange(int(dur * SR)) / SR
    f = f0 * np.exp(-tt * 1.5) + 30
    s = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-3.0 * tt)
    s += lp(rng.normal(0, 1, len(tt)), 400) * np.exp(-6 * tt) * 0.5
    return norm(s * env(len(s), 0.006, 0.3))

def jet(dur):
    m = int(dur * SR); x = rng.normal(0, 1, m)
    body = bp(x, 300, 2200) * 0.6 + lp(x, 250) * 1.3
    hi = bp(x, 1800, 7000) * np.linspace(1, 0.2, m) ** 2
    return norm((body + hi) * np.sin(np.linspace(0, np.pi, m)) ** 2.2)

def beep(f=1000, dur=0.12):
    tt = np.arange(int(dur * SR)) / SR
    return np.sin(2 * np.pi * f * tt) * env(len(tt), 0.004, 0.04)

def crackle(dur):
    m = int(dur * SR); imp = np.zeros(m); idx = rng.integers(0, m, int(dur * 220)); imp[idx] = rng.uniform(-1, 1, len(idx))
    return norm(bp(imp, 1500, 9000) * 8 + bp(rng.normal(0, 1, m), 2000, 6000) * 0.3) * np.exp(-np.linspace(0, 5, m))

def power_down(dur=1.2):
    tt = np.arange(int(dur * SR)) / SR
    f = 120 * np.exp(-tt * 2.2) + 25
    s = np.sin(2 * np.pi * np.cumsum(f) / SR) + 0.4 * np.sin(2 * np.pi * np.cumsum(f * 2) / SR)
    return norm(s * np.exp(-1.8 * tt) * env(len(tt), 0.01, 0.2))

tt = np.arange(n) / SR
drone = (np.sin(2 * np.pi * 55 * tt) + 0.5 * np.sin(2 * np.pi * 82.4 * tt + 1)) * (0.8 + 0.2 * np.sin(2 * np.pi * 0.13 * tt))
drone += 0.5 * bp(rng.normal(0, 1, n), 200, 800)
de = env(n, 1.0, 1.0)
de *= 1 - 0.6 * np.clip((tt - r.T_OFF) / 0.3, 0, 1) * (tt < 10.3)  # room hum drops with the blackout
add(norm(drone) * de, 0, 0, 0.035)

# A: map reveal, jets over the map, zoom, marker, frame, counter
add(whoosh(1.0, 200, 2500), 0.0, 0, 0.06)
add(jet(2.4), 0.1, 0.4, 0.035)
add(whoosh(1.4, 250, 4000), 0.9, 0, 0.085)
add(ping(880, 0.9), r.T_MARK, 0.1, 0.05)
add(whoosh(0.4, 800, 5000), r.T_LINE, -0.2, 0.035)
add(ping(660, 0.8), r.T_PHOTO, -0.3, 0.045)
for k in range(20):
    add(tick(2300 + 25 * k), r.T_CNT0 + (r.T_CNT1 - r.T_CNT0) * (1 - (1 - (k + 1) / 20) ** (1 / 3)), 0.3, 0.02)
add(thump(1.6, 55), r.T_CNT1, 0, 0.07)
add(whoosh(0.7, 200, 3000), 3.85, 0, 0.1)
# B: monitor beeps, hunger, jets, cut, blackout
tb = 4.3
while tb < r.T_FLAT:
    if r.ecg_val(tb) or True:
        add(beep(1000, 0.1), tb, 0.35, 0.018)
    tb += 0.78 if tb < r.T_DEV else 0.78 + 0.47 * (tb - r.T_DEV) / (r.T_FLAT - r.T_DEV)
flat = beep(1000, 1.4) * np.linspace(1, 0, int(1.4 * SR))
add(flat, r.T_FLAT + 0.1, 0.35, 0.012)
add(ping(700, 0.8), r.T_HUNGER, -0.3, 0.04)
add(whoosh(0.5, 400, 4000), r.T_DEV, 0, 0.04)
j = jet(2.6); m = len(j)
pan = np.linspace(0.8, -0.8, m)
i0 = int((r.T_JET - 0.3) * SR); i1 = min(n, i0 + m)
L[i0:i1] += j[: i1 - i0] * 0.11 * np.sqrt(0.5 * (1 - pan[: i1 - i0])); R[i0:i1] += j[: i1 - i0] * 0.11 * np.sqrt(0.5 * (1 + pan[: i1 - i0]))
add(crackle(0.6), r.T_CUT, 0.3, 0.05)
add(thump(0.6, 90), r.T_CUT, 0.3, 0.035)
add(power_down(1.3), r.T_OFF, 0, 0.08)
# C: whip, shelves, odometer, stamp
add(whoosh(0.5, 300, 6000), 10.0, 0, 0.09)
for k in range(15):
    add(tick(1500 + 40 * k, 0.03), 10.45 + 0.07 * k, 0.2 * ((k % 5) - 2) / 2, 0.012)
for k in range(12):
    add(tick(2600, 0.025), 11.85 + k * 0.045, 0, 0.012)
add(ping(880, 0.9), r.T_HUND + 0.12, 0, 0.045)
for k, g in enumerate(r._GONE):
    add(tick(900 - 20 * k, 0.05), g, 0, 0.012)
add(thump(1.2, 70), r.T_ALL + 0.22, 0, 0.07)
# D: cards
add(whoosh(0.6, 200, 3500), 16.0, 0, 0.08)
for t0, f in ((r.T_DIAB, 880), (r.T_DIET, 990), (r.T_MEALS, 1100)):
    add(ping(f, 0.8), t0, 0.2, 0.04)
add(ping(1320, 0.5, 8), r.T_SUGAR, 0.3, 0.025)
for k in range(6):
    add(tick(1800, 0.035), r.T_MEAL_ICONS + 0.25 * k, 0.2, 0.015)
for k in range(10):
    add(tick(3200, 0.02), 20.6 + 0.24 * k, 0, 0.006)
# E: strike-through, pull-out, emphasis
add(whoosh(0.45, 1000, 6000), 23.15, 0, 0.035)
add(whoosh(1.2, 150, 2500), 23.75, 0, 0.08)
add(thump(1.8, 50), 24.78, 0, 0.06)
add(ping(523, 1.4, 2.5), r.T_MEALS and 25.62, 0, 0.035)

mix = np.clip(np.stack([L, R], 1), -1, 1)
print("sfx peak", np.abs(mix).max())
w = wave.open(os.path.join(r.WORK, "sfx.wav"), "wb"); w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
w.writeframes((mix * 32767).astype(np.int16).tobytes()); w.close()
