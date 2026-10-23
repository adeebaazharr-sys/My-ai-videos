"""Synthesise the sound effects and background music bed (no samples needed)."""
import sys, wave
import numpy as np

SR = 48000
rng = np.random.default_rng(7)


def save(path, x):
    x = np.clip(x, -1, 1)
    st = np.stack([x, x], 1) if x.ndim == 1 else x
    with wave.open(path, "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((st * 32767).astype("<i2").tobytes())


def t(d):
    return np.arange(int(SR * d)) / SR


def lowpass(x, cutoff):
    # one-pole lowpass, cutoff may be an array (time-varying)
    cutoff = np.broadcast_to(cutoff, x.shape)
    a = np.exp(-2 * np.pi * cutoff / SR)
    y = np.empty_like(x); acc = 0.0
    for i in range(len(x)):
        acc = (1 - a[i]) * x[i] + a[i] * acc
        y[i] = acc
    return y


def whoosh(d=0.45):
    tt = t(d); n = rng.standard_normal(len(tt))
    sweep = 300 + 5000 * np.sin(np.pi * tt / d) ** 2
    x = lowpass(n, sweep) - lowpass(n, sweep * 0.25)
    env = np.sin(np.pi * np.clip(tt / d, 0, 1)) ** 1.5
    x = x * env
    pan = np.clip(tt / d, 0, 1)  # left -> right
    return np.stack([x * (1 - pan * 0.7), x * (0.3 + pan * 0.7)], 1) / np.abs(x).max() * 0.6


def pop():
    tt = t(0.12)
    f = 900 * np.exp(-tt * 30) + 250
    x = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-tt * 40)
    return x * 0.6


def ding(f0=1318.5):
    tt = t(1.2)
    x = sum(a * np.sin(2 * np.pi * f0 * r * tt) * np.exp(-tt * k)
            for a, r, k in [(1, 1, 4), (.5, 2.76, 7), (.25, 5.4, 11), (.12, 8.9, 15)])
    x *= np.minimum(1, tt / 0.003)
    return x / np.abs(x).max() * 0.45


def riser(d=0.8):
    tt = t(d); n = rng.standard_normal(len(tt))
    x = lowpass(n, 200 + 6000 * (tt / d) ** 2) * (tt / d) ** 2
    x += 0.3 * np.sin(2 * np.pi * np.cumsum(200 + 600 * (tt / d) ** 2) / SR) * (tt / d) ** 2
    return x / np.abs(x).max() * 0.5


def music(d):
    """Warm lo-fi bed: Rhodes-ish chords, soft kick, shaker. 88 bpm."""
    bpm = 88; beat = 60 / bpm; n = int(SR * d)
    out = np.zeros(n)
    chords = [[57, 60, 64, 67], [53, 57, 60, 64], [48, 52, 55, 59], [55, 59, 62, 65]]  # Am7 Fmaj7 Cmaj7 G7
    hz = lambda m: 440 * 2 ** ((m - 69) / 12)
    bar = beat * 4; tb = t(bar)
    for bi in range(int(d / bar) + 1):
        s = int(bi * bar * SR)
        if s >= n: break
        c = chords[bi % 4]; seg = np.zeros(len(tb))
        for m in c:
            f = hz(m)
            seg += (np.sin(2 * np.pi * f * tb) + 0.3 * np.sin(4 * np.pi * f * tb)) * np.exp(-tb * 1.2)
        seg += 0.8 * np.sin(2 * np.pi * hz(c[0] - 12) * tb) * np.exp(-tb * 0.8)
        e = min(n, s + len(tb)); out[s:e] += seg[:e - s] * 0.12
        for k in range(4):  # kick on 1 & 3, shaker on off-beats
            ks = s + int(k * beat * SR)
            if ks >= n: break
            if k % 2 == 0:
                kt = t(0.25); kick = np.sin(2 * np.pi * np.cumsum(120 * np.exp(-kt * 25) + 45) / SR) * np.exp(-kt * 14)
                e = min(n, ks + len(kt)); out[ks:e] += kick[:e - ks] * 0.35
            hs = ks + int(beat / 2 * SR); ht = t(0.06)
            sh = rng.standard_normal(len(ht)) * np.exp(-ht * 70); sh -= lowpass(sh, 4000)
            e = min(n, hs + len(ht))
            if hs < n: out[hs:e] += sh[:e - hs] * 0.06
    fade = int(SR * 1.5)
    out[:fade] *= np.linspace(0, 1, fade); out[-fade:] *= np.linspace(1, 0, fade)
    return out / np.abs(out).max() * 0.8


if __name__ == "__main__":
    o = sys.argv[1]; dur = float(sys.argv[2])
    save(f"{o}/whoosh.wav", whoosh()); save(f"{o}/pop.wav", pop())
    save(f"{o}/ding.wav", ding()); save(f"{o}/riser.wav", riser())
    save(f"{o}/music.wav", music(dur))
