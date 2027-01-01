"""The train's departure at the buyable ending, as one sound beside the mode's rules (2026-12-29, the user: "Add a sound of it starting up
and driving off, make the animation more gradual like a real train"): whistle, steam let off, then the engine's strokes, single and heavy
at first and closer together as it gathers speed, and the cars' rumble. Mixed at Build from the user's own Xbox game (the train level's
sound bank), so the Studio itself carries none of the game's sounds. The game's code plays it (survival_boss.inl TrainSound) from the
moment they are aboard; the way the train moves is the same formula there (TrainSpeed / TrainWay) -- change both or none."""
import io
import struct
import wave

from . import xsound

FILE = "train_leaves.wav"
RATE = 32000
START, RAMP, PULL, TOP = 3.2, 3.0, 0.9, 11.0      # s aboard before it moves; s till it pulls its best; m/s2; m/s
LENGTH = 20.0
STROKE = 1.2                                      # metres from one stroke of the engine to the next
BANK = ("LVLS_SNG/TRAIN.DAT", "snd_900")
WHISTLE, STEAM, ENGINE, CARS = 99, 117, 98, 97    # the bank's keys (kiteki, Steam_Loop, Train_locomotive, Train_HeavyCar)


def speed(t):
    """m/s, t seconds after it begins to move."""
    if t <= 0:
        return 0.0
    v = PULL * t * t / (2 * RAMP) if t < RAMP else PULL * (t - RAMP / 2)
    return min(TOP, v)


def _samples(xhd, xbd, key):
    """(rate, floats -1..1) of the key's first sample, either format (the bank's loops are plain PCM)."""
    import numpy as np
    start, count = xsound._table_at(xhd)
    for i in range(count):
        q = struct.unpack_from("<H", xhd, start + 2 * i)[0]
        if xhd[q + 5] != key:
            continue
        p = struct.unpack_from("<H", xhd, q + 7)[0]
        at, size = struct.unpack_from("<I", xhd, p)[0], struct.unpack_from("<I", xhd, p + 34)[0]
        tag, ch, rate = struct.unpack_from("<HHI", xhd, p + 38)
        raw = xbd[at:at + size]
        if tag == 0x69:
            a = np.array(xsound.decode(raw, ch), dtype=np.float32)
        elif tag == 1:
            a = np.frombuffer(raw[:len(raw) // 2 * 2], "<i2").astype(np.float32)
        else:
            raise ValueError("sound %d of the train's bank is of an unknown kind (%d)" % (key, tag))
        if ch == 2:
            a = a.reshape(-1, 2).mean(axis=1)
        return rate, a / 32768.0
    raise ValueError("the train's bank has no sound at key %d" % key)


def _at_rate(a, rate, pitch=1.0):
    import numpy as np
    n = int(len(a) * RATE / rate / pitch)
    return np.interp(np.arange(n) * (rate * pitch / RATE), np.arange(len(a)), a).astype(np.float32)


def _strokes(a):
    """The single strokes of the engine's loop: from just before each beat to the next one."""
    import numpy as np
    hop = RATE // 200
    e = np.array([float(np.sqrt((a[i:i + 4 * hop] ** 2).mean())) for i in range(0, len(a) - 4 * hop, hop)])
    far, tops, i = 24, [], 0                      # (120 ms: the loop's beat is 163 ms)
    while i < len(e):
        k = int(np.argmax(e[i:i + far + 8])) + i
        if e[k] > 1.15 * float(e.mean()) and (not tops or k - tops[-1] >= far):
            tops.append(k)
            i = k + far
        else:
            i += far // 2
    out = []
    for k in tops:
        s = max(0, (k - 9) * hop)
        c = a[s:s + int(0.21 * RATE)].copy()
        if len(c) < int(0.21 * RATE):
            continue
        r, f = int(0.012 * RATE), int(0.09 * RATE)
        c[:r] *= np.linspace(0, 1, r)
        c[-f:] *= np.linspace(1, 0, f) ** 1.5
        out.append(c)
    return out


def mix(read):
    """The .wav's bytes, from read(archive, file) of the Xbox game; ValueError with the reason when it cannot be made."""
    import numpy as np
    xhd, xbd = (read(BANK[0], BANK[1] + x) for x in (".xhd", ".xbd"))
    if not xhd or not xbd:
        raise ValueError("the Xbox game's train level sounds (lvls_sng/train.dat, snd_900) were not found")
    out = np.zeros(int(LENGTH * RATE), np.float32)

    def put(a, t, gain):
        i = int(t * RATE)
        if i < len(out):
            n = min(len(a), len(out) - i)
            out[i:i + n] += a[:n] * gain

    def loop(a, n):
        f = int(0.05 * RATE)                      # (joined with a short cross fade)
        body, one = a[:-f].copy(), a
        body[:f] = one[:f] * np.linspace(0, 1, f) + one[-f:] * np.linspace(1, 0, f)
        return np.tile(body, n // len(body) + 1)[:n]

    n = len(out)
    t = np.arange(n) / RATE
    v = np.array([speed(x - START) for x in t[::320]])
    v = np.interp(t, t[::320], v)
    way = np.cumsum(v) / RATE
    # two pulls of the whistle before it moves, the second one long; one more from down the line
    rate, w = _samples(xhd, xbd, WHISTLE)
    w = _at_rate(w, rate)
    short = w[:int(0.75 * RATE)].copy()
    short[-int(0.25 * RATE):] *= np.linspace(1, 0, int(0.25 * RATE))
    put(short, 0.35, 0.50)
    put(w, 1.15, 0.55)
    put(w, START + 9.6, 0.26)
    # the steam let off, and the hiss that stays with the first strokes
    rate, s = _samples(xhd, xbd, STEAM)
    s = loop(_at_rate(s, rate), n)
    hiss = np.interp(t, [0, 0.2, 1.7, 2.1, 3.0, 4.2, 9.0, 13.0], [0.10, 0.16, 0.20, 0.85, 0.80, 0.42, 0.16, 0.06])
    out += s * hiss
    # the cars: nothing standing still, their rolling with the speed
    rate, c = _samples(xhd, xbd, CARS)
    c = loop(_at_rate(c, rate, 0.85), n)
    out += c * 0.75 * np.clip(v / TOP, 0, 1) ** 0.8
    # the engine: a stroke for each piece of the way, drawn out and deep while it is slow
    rate, e = _samples(xhd, xbd, ENGINE)
    single = _strokes(_at_rate(e, rate))
    if len(single) < 4:
        raise ValueError("the engine's strokes were not found in its sound")
    k, due = 0, 0.02
    slow = [[_at_rate(x, RATE, p) for x in single] for p in (0.62, 0.72, 0.84, 0.94)]
    for i in range(0, n, 32):
        if way[i] < due:
            continue
        due += STROKE * (0.55 if k < 3 else 0.8 if k < 6 else 1.0)
        q = min(3, int(v[i] / 1.6))
        put(slow[q][k * 7 % len(single)], t[i], (0.95 if k % 4 == 0 else 0.78) * (1.0 if v[i] < 6 else 0.85))
        k += 1
    # further and further off
    out *= 1.0 / (1.0 + np.clip(way - 14.0, 0, None) / 38.0)
    f = int(2.5 * RATE)
    out[-f:] *= np.linspace(1, 0, f)
    out = np.tanh(out * 1.05)
    out *= 0.86 / max(1e-6, float(np.abs(out).max()))
    b = io.BytesIO()
    with wave.open(b, "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(RATE)
        f.writeframes((out * 32767).astype("<i2").tobytes())
    return b.getvalue()
