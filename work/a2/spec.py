"""Compare octave-band balance and noise floor of two speech files (mono 48k wav)."""
import sys, wave
import numpy as np

def load(p):
    w = wave.open(p); a = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
    return a, w.getframerate()

bands = [63, 125, 250, 500, 1000, 2000, 4000, 8000, 16000]
for p in sys.argv[1:]:
    a, sr = load(p)
    hop = 2048
    fr = np.lib.stride_tricks.sliding_window_view(a, 4096)[::hop] * np.hanning(4096)
    S = np.abs(np.fft.rfft(fr, axis=1)) ** 2
    f = np.fft.rfftfreq(4096, 1 / sr)
    e = 10 * np.log10(S.sum(1) + 1e-12)
    speech = e > np.percentile(e, 40)
    quiet = e < np.percentile(e, 8)
    tot = S[speech].mean(0)
    ref = 10 * np.log10(tot[(f > 700) & (f < 1400)].sum())
    row = []
    for b in bands:
        m = (f >= b / 1.414) & (f < b * 1.414)
        row.append(10 * np.log10(tot[m].sum() + 1e-12) - ref)
    nq = 10 * np.log10(S[quiet].mean(0).sum() + 1e-12) - 10 * np.log10(tot.sum())
    print(p.ljust(14), " ".join(f"{b}:{v:+5.1f}" for b, v in zip(bands, row)), f"| quiet-vs-speech {nq:+.1f} dB")
