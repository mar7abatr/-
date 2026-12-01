"""Sound bed for «التعب»: subtle synthesized effects under the untouched voice-over."""
import numpy as np, wave
from scipy.signal import butter, sosfilt

SR = 48000; DUR = 42.0333; n = int(SR * DUR)
rng = np.random.default_rng(5)
L = np.zeros(n); R = np.zeros(n)

def add(sig, t, pan=0.0, gain=1.0):
    i = int(t * SR); j = min(n, i + len(sig))
    if j <= i: return
    s = sig[: j - i] * gain
    L[i:j] += s * np.sqrt(0.5 * (1 - pan)); R[i:j] += s * np.sqrt(0.5 * (1 + pan))
def env(m, a, r):
    e = np.ones(m); ai = min(m // 2, max(1, int(a * SR))); ri = min(m // 2, max(1, int(r * SR)))
    e[:ai] = np.linspace(0, 1, ai) ** 2; e[-ri:] *= np.linspace(1, 0, ri) ** 2
    return e
def bp(x, lo, hi, o=2): return sosfilt(butter(o, [lo, hi], btype="band", fs=SR, output="sos"), x)
def lp(x, f, o=2): return sosfilt(butter(o, f, btype="low", fs=SR, output="sos"), x)
def hp(x, f, o=2): return sosfilt(butter(o, f, btype="high", fs=SR, output="sos"), x)
def norm(x): return x / (np.abs(x).max() + 1e-9)
def tt(d): return np.arange(int(d * SR)) / SR

def boom(d=2.5, f0=55):
    t = tt(d); f = f0 * np.exp(-t * 1.5) + 28
    s = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-2.0 * t) + lp(rng.normal(0, 1, len(t)), 500) * np.exp(-4 * t) * 0.5
    return norm(s * env(len(t), 0.005, 0.8))
def page_flip(d=0.22):
    t = tt(d); s = bp(rng.normal(0, 1, len(t)), 1500, 7000) * np.sin(np.pi * t / d) ** 2
    return norm(s)
def chime(f=660, d=3.0):
    t = tt(d); s = sum(np.sin(2 * np.pi * f * k * t) / k ** 1.5 for k in (1, 2.01, 3.02)) * np.exp(-1.6 * t)
    return norm(s * env(len(t), 0.01, 0.5))
def swell(d, lo=120, hi=900):
    t = tt(d); s = bp(rng.normal(0, 1, len(t)), lo, hi) * (t / d) ** 2
    return norm(s * env(len(t), 0.1, 0.15))

# 0-12: warm room tone + soft lantern crackle, music-box like chime on "كان يا مكان"
room = lp(rng.normal(0, 1, int(12.3 * SR)), 300) * env(int(12.3 * SR), 1.0, 0.8)
add(norm(room), 0, 0, 0.05)
imp = np.zeros(int(12 * SR)); idx = rng.integers(0, len(imp), 260); imp[idx] = rng.uniform(-1, 1, len(idx))
add(norm(bp(imp, 1500, 6000)), 0, 0.3, 0.05)
for k, (t0, f) in enumerate([(0.15, 523), (0.9, 659), (1.7, 784), (2.6, 659)]): add(chime(f), t0, (-0.3, 0.3)[k % 2], 0.05)
add(chime(392, 4), 8.4, 0, 0.05); add(chime(587, 4), 9.1, 0.2, 0.04)          # growing up / dawn
add(swell(1.2, 100, 700), 11.1, 0, 0.06)                                      # dissolve to dark
add(boom(3.0, 45), 12.25, 0, 0.12)                                            # book out of darkness
add(boom(3.0, 50), 16.85, 0, 0.18)                                            # "التعب"
add(chime(523, 3), 18.4, -0.2, 0.05)                                          # first page
for j in range(6): add(page_flip(0.2), 19.85 + j * 0.2, -0.4 + 0.15 * j, 0.10)
thud = lp(rng.normal(0, 1, int(0.4 * SR)), 180) * np.exp(-tt(0.4) * 14)
add(norm(thud), 23.8, 0, 0.35)                                                # book shuts
# 24-34: dusty wind, low drone, faint glints
wind = bp(rng.normal(0, 1, int(18 * SR)), 180, 1200) * (0.6 + 0.4 * np.sin(2 * np.pi * 0.15 * tt(18)))
add(norm(wind) * env(int(18 * SR), 2.0, 2.0), 24.0, 0, 0.06)
dr = tt(10); drone = (np.sin(2 * np.pi * 55 * dr) + 0.5 * np.sin(2 * np.pi * 82.5 * dr)) * env(len(dr), 3, 1)
add(norm(drone), 27.3, 0, 0.05)
for g in (30.5, 31.0, 31.4): add(chime(1760, 0.6), g, 0.6, 0.02)
add(swell(0.6, 300, 3000), 32.2, 0, 0.07)
# "rain" of bullets kept symbolic: hiss of grey rain + one low hit, no gunshot sounds
rain = hp(rng.normal(0, 1, int(4.2 * SR)), 2500) * env(int(4.2 * SR), 0.25, 2.2)
add(norm(rain), 32.7, 0, 0.10)
add(boom(2.0, 60), 32.76, 0, 0.22)
# 33.8-42: heartbeat and heavy footsteps, rising, then the title hit
hb_t = 33.9
while hb_t < 40.6:
    beat = np.sin(2 * np.pi * 52 * tt(0.18)) * np.exp(-tt(0.18) * 22)
    add(norm(beat), hb_t, 0, 0.16); add(norm(beat), hb_t + 0.22, 0, 0.10)
    hb_t += max(0.55, 0.95 - 0.06 * (hb_t - 33.9))
st = 33.9
while st < 40.8:
    step = lp(rng.normal(0, 1, int(0.12 * SR)), 400) * np.exp(-tt(0.12) * 30)
    add(norm(step), st, rng.uniform(-0.2, 0.2), 0.06)
    st += max(0.26, 0.42 - 0.02 * (st - 33.9))
add(swell(1.6, 80, 600), 39.6, 0, 0.06)
add(boom(3.0, 42), 41.05, 0, 0.22)
add(chime(330, 1.0) * 0, 41.0)

out = np.stack([L, R], 1)
out = out / max(1e-9, np.abs(out).max()) * 0.5
w = wave.open("sfx.wav", "wb"); w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
w.writeframes((out * 32767).astype(np.int16).tobytes()); w.close(); print("sfx ok")
