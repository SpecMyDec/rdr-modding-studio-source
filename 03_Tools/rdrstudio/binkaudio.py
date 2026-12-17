"""The sound of a Bink movie (the Xbox game's .bik). Every movie's sound comes from the PS2 disc (pssaudio.py) but the
station's, which the PS2 game does not have: the Xbox's own is read instead.

Container: "BIK" + version, u32 size, u32 frames ... u32 audio tracks at +0x28, then per track 4 bytes, (u16 rate, u16 flags),
u32 id; then frames + 1 offsets (bit 0: key frame). A frame: per track u32 size and the sound, then the picture. Sound: a
transform codec in blocks of 2048 (44.1 kHz and up), DCT or real FFT, the bands of the ear's critical frequencies each with
a step size, the coefficients in runs of 8 x 2..64 with a bit width, blocks overlapping by a sixteenth. Checked against
ffmpeg's decoder."""
import struct

CRITICAL = (100, 200, 300, 400, 510, 630, 770, 920, 1080, 1270, 1480, 1720, 2000, 2320, 2700, 3150, 3700, 4400, 5300, 6400,
            7700, 9500, 12000, 15500, 24500)
RUN = (2, 3, 4, 5, 6, 8, 9, 10, 11, 12, 13, 14, 15, 16, 32, 64)


class BinkError(Exception):
    pass


class _Bits:
    """Little-endian bits, the lowest first."""

    def __init__(self, data):
        self.v, self.n, self.i = int.from_bytes(data, "little"), len(data) * 8, 0

    def get(self, n):
        x = (self.v >> self.i) & ((1 << n) - 1)
        self.i += n
        return x


def packets(data):
    """(rate, channels, dct, [the first track's sound per frame])"""
    if data[:3] != b"BIK":
        raise BinkError("not a Bink movie")
    frames, tracks = struct.unpack_from("<I", data, 8)[0], struct.unpack_from("<I", data, 0x28)[0]
    at = 0x2C
    if data[3:4] == b"k":
        at += 4
    if not tracks:
        raise BinkError("the movie has no sound")
    rate, flags = struct.unpack_from("<HH", data, at + 4 * tracks)
    at += 12 * tracks
    ends = [x & ~1 for x in struct.unpack_from("<%dI" % (frames + 1), data, at)]
    out = []
    for a, _b in zip(ends, ends[1:] + [len(data)]):
        if a + 4 <= len(data) and len(out) < frames:
            size = struct.unpack_from("<I", data, a)[0]
            out.append(data[a + 4:a + 4 + size])
    return rate, 2 if flags & 0x2000 else 1, bool(flags & 0x1000), out


def decode(data):
    """(rate, samples int16 [n, channels])"""
    import numpy as np
    rate, chans, dct, pk = packets(data)
    old = data[3:4] == b"b"
    bits = 9 if rate < 22050 else 10 if rate < 44100 else 11
    lanes, eff = chans, rate
    if not dct:                                           # both channels in one block, side by side
        eff, lanes = rate * chans, 1
        if not old:
            bits += chans - 1
    size = 1 << bits
    over = size // 16
    half = (eff + 1) // 2
    nb = next((i for i in range(1, 25) if half <= CRITICAL[i - 1]), 25)
    bands = [2] + [(CRITICAL[i - 1] * size // half) & ~1 for i in range(1, nb)] + [size]
    steps = [np.exp(i * 0.15289164787221953823) for i in range(96)]
    k = np.arange(size)

    def wave(c):
        if dct:                                           # DCT-III by an FFT of twice the length
            x = c
            z = np.zeros(2 * size, complex)
            z[:size] = x * np.exp(1j * np.pi * k / (2 * size))
            return (np.fft.ifft(z) * 2 * size).real[:size] / np.sqrt(size) * 2
        s = np.zeros(size // 2 + 1, complex)
        s[0], s[-1] = c[0], c[1]
        s[1:-1] = c[2::2] + 1j * c[3::2]
        return np.fft.irfft(np.conj(s), size) * size / np.sqrt(size) * 2
    prev, out = [None] * lanes, [[] for _ in range(lanes)]
    for p in pk:
        if len(p) < 8:
            continue
        b = _Bits(p)
        b.i = 32                                          # how many bytes it makes
        while b.n - b.i > 32 + 60:
            if dct:
                b.get(2)
            for ch in range(lanes):
                c = np.zeros(size)
                for j in (0, 1):
                    if old:
                        c[j] = struct.unpack("<f", struct.pack("<I", b.get(32)))[0]
                    else:
                        e = b.get(5)
                        m = b.get(23)
                        c[j] = m * 2.0 ** (e - 23) * (-1 if b.get(1) else 1)
                q = [steps[min(b.get(8), 95)] for _ in range(nb)]
                band, step, i = 0, q[0], 2
                while i < size:
                    j = i + 16 if old else i + (RUN[b.get(4)] * 8 if b.get(1) else 8)
                    j = min(j, size)
                    width = b.get(4)
                    if not width:
                        i = j
                        while bands[band] < i:
                            step = q[band]
                            band += 1
                        continue
                    while i < j:
                        if bands[band] == i:
                            step = q[band]
                            band += 1
                        v = b.get(width)
                        if v:
                            c[i] = -step * v if b.get(1) else step * v
                        i += 1
                w = wave(c)
                if prev[ch] is not None:
                    n = over * lanes
                    f = (ch + lanes * np.arange(over)) / n
                    w[:over] = prev[ch] * (1 - f) + w[:over] * f
                prev[ch] = w[size - over:].copy()
                out[ch].append(w[:size - over])
            b.i = (b.i + 31) // 32 * 32
    res = [np.concatenate(o) if o else np.zeros(0) for o in out]
    pcm = np.stack(res, 1) if dct else res[0][:len(res[0]) // chans * chans].reshape(-1, chans)
    return rate, np.clip(np.round(pcm), -32768, 32767).astype(np.int16)
