"""python sound.py cues.json mix.wav: every sound is synthesised here, placed on the film's own cues."""
import json, sys, wave
import numpy as np

SR = 48000
film = json.load(open(sys.argv[1]))
total = round(film["length"] * SR)
effects, bed = np.zeros((total + SR * 3, 2)), np.zeros((total + SR * 3, 2))
rng = np.random.default_rng(7)
SCALE = [0, 2, 4, 7, 9]


def hz(step, base=62):
    return 440 * 2 ** ((base + 12 * (step // 5) + SCALE[step % 5] - 69) / 12)


def wood(f, decay, bright=.3):
    """A soft mallet: a few partials that die at different rates."""
    t = np.arange(int(SR * decay * 6)) / SR
    tone = sum(a * np.sin(2 * np.pi * f * k * t) * np.exp(-t / (decay * d)) for k, a, d in [(1, 1, 1), (3.93, bright, .25), (9.2, bright * .3, .08)])
    return tone * np.minimum(1, t / .002)


def hiss(length, low, high, decay):
    n = int(SR * length); f = np.fft.rfftfreq(n, 1 / SR)
    x = np.fft.irfft(np.fft.rfft(rng.standard_normal(n)) * np.exp(-((f - (low + high) / 2) / (high - low)) ** 2), n)
    t = np.arange(n) / SR
    return x / np.abs(x).max() * np.exp(-t / decay) * np.minimum(1, t / .001)


def make(kind, n):
    if kind == "tap": return .30 * wood(hz(n + 5), .07)
    if kind == "block": return .42 * wood(hz(n), .16)
    if kind == "floor": return .17 * wood(hz(n // 2 + 2), .10, .2)
    if kind == "tick": return .11 * wood(hz(n // 3 + 5), .05, .15)
    if kind == "key": return .05 * hiss(.05, 1500, 3500, .008)
    if kind == "click": return .22 * hiss(.06, 1200, 3000, .007)
    if kind == "paper": return .16 * hiss(.3, 800, 3500, .06)
    if kind == "stamp": return .32 * wood(110, .05, .5)
    if kind == "thud":
        t = np.arange(int(SR * .5)) / SR
        return .5 * np.sin(2 * np.pi * (58 * t + 2.2 * (1 - np.exp(-t / .03)))) * np.exp(-t / .1) * np.minimum(1, t / .002)
    if kind == "chord":
        parts = [np.pad(wood(hz(s), .45, .2), (int(i * .035 * SR), 0)) for i, s in enumerate([0, 2, 3, 5, 7])]
        out = np.zeros(max(map(len, parts)))
        for p in parts: out[:len(p)] += .2 * p
        return out


for e in film["events"]:
    x, at, angle = make(e["kind"], e["note"]), round(e["t"] * SR), (e["pan"] + 1) * np.pi / 4
    x = x[:len(effects) - at]
    effects[at:at + len(x)] += x[:, None] * [np.cos(angle), np.sin(angle)]

# A quiet pad under it all, one chord every four seconds.
chords = [[38, 57, 62, 66], [43, 55, 59, 62], [35, 54, 59, 62], [45, 52, 57, 61]]
for i in range(int(film["length"] // 4)):
    t = np.arange(SR * 6) / SR; env = np.sin(np.pi * np.clip(t / 6, 0, 1)) ** 1.2; at = i * 4 * SR - SR
    for j, m in enumerate(chords[i % 4] if i < film["length"] // 4 - 1 else chords[0]):
        f = 440 * 2 ** ((m - 69) / 12)
        for side, d in enumerate((.999, 1.001)):
            x = env * (np.sin(2 * np.pi * f * d * t) + .25 * np.sin(4 * np.pi * f * d * t + j)); a = max(at, 0)
            bed[a:at + len(x), side] += .03 * x[a - at:]

# A small room, then dip the pad when something lands.
level = np.convolve(np.abs(effects).max(1), np.ones(480) / 480, "same")
wet = sum(g * np.roll(effects[:, ::-1], int(d * SR), 0) for d, g in [(.031, .12), (.047, .1), (.073, .07), (.109, .05)])
mix = (effects + wet + bed * (1 - .5 * np.clip(level / .15, 0, 1))[:, None])[:total]
mix[-SR:] *= np.linspace(1, 0, SR)[:, None] ** 1.5
mix = np.tanh(mix * 1.6)
mix *= .8 / np.abs(mix).max()
with wave.open(sys.argv[2], "wb") as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes((mix * 32767).astype("<i2").tobytes())
