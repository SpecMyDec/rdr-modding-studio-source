"""The Xbox game's own sound banks, for the PS2 (Media > Audio, 2026-11-30).

The Xbox does not play the Sony banks (.bd/.hd) it keeps in banks.dat: it plays its own, a pair in every archive that
needs the bank, plus a text list of their sounds in swat.dat:

  snd_<n>.xhd  'AXHD', u16 0x182, u16 8, u32; from offset 13 a table of u16 pointers, one per SPLIT (a key the sound
               definitions can ask for): [u8 count][7f 40 00 00][u8 low key][u8 high key][count x u16 pointers to
               SAMPLE records]. A sample record: [u32 start in the .xbd][u8 volume][40 00][u8 id][24 bytes]
               [00 14][u32 size][WAVEFORMATEX: 0x0069 Xbox ADPCM, channels, rate, avg bytes, 36 x channels, 4 bits,
               2, 64 samples a block]. A split with several samples: the game picks one (variants).
  snd_<n>.xbd  the samples, Xbox ADPCM (IMA: 36-byte blocks of a 16-bit predictor, a step index, 32 bytes = 64
               nibbles -> 65 samples).
  snd_<n>.td   'TD_FILE 2.02' text: each split's NAME, low key, high key ("xbox_pistol_revolver_L 15 15 0").

The Xbox numbers its keys its own way (the player's guns are stereo pairs, _L and _R: the Scorpion is Pistol_fire2,
splits 19 and 20, where the PS2's definition says key 16), so a PS2 sound is matched to an Xbox one by name and by
ear (and by the shape of the sound, offered as a suggestion).
"""
from __future__ import annotations

import io
import struct
import wave

import numpy as np

_STEP = np.array([7, 8, 9, 10, 11, 12, 13, 14, 16, 17, 19, 21, 23, 25, 28, 31, 34, 37, 41, 45, 50, 55, 60, 66, 73, 80,
                  88, 97, 107, 118, 130, 143, 157, 173, 190, 209, 230, 253, 279, 307, 337, 371, 408, 449, 494, 544,
                  598, 658, 724, 796, 876, 963, 1060, 1166, 1282, 1411, 1552, 1707, 1878, 2066, 2272, 2499, 2749,
                  3024, 3327, 3660, 4026, 4428, 4871, 5358, 5894, 6484, 7132, 7845, 8630, 9493, 10442, 11487, 12635,
                  13899, 15289, 16818, 18500, 20350, 22385, 24623, 27086, 29794, 32767])
_IDX = [-1, -1, -1, -1, 2, 4, 6, 8, -1, -1, -1, -1, 2, 4, 6, 8]


def decode(data, channels=1):
    """Xbox ADPCM -> int16 samples (channels interleaved)."""
    step_t = _STEP.tolist()
    out = []
    bs = 36 * channels
    for b in range(0, len(data) - bs + 1, bs):
        blk = data[b:b + bs]
        chans = []
        for c in range(channels):
            pred, idx = struct.unpack_from('<hB', blk, 4 * c)
            idx = min(88, idx)
            s = [pred]
            for k in range(8):
                o = 4 * channels + (k * channels + c) * 4
                for byte in blk[o:o + 4]:
                    for n in (byte & 15, byte >> 4):
                        step = step_t[idx]
                        d = step >> 3
                        if n & 1:
                            d += step >> 2
                        if n & 2:
                            d += step >> 1
                        if n & 4:
                            d += step
                        pred = pred - d if n & 8 else pred + d
                        pred = -32768 if pred < -32768 else 32767 if pred > 32767 else pred
                        idx += _IDX[n]
                        idx = 0 if idx < 0 else 88 if idx > 88 else idx
                        s.append(pred)
            chans.append(s)
        for k in range(len(chans[0])):
            for c in range(channels):
                out.append(chans[c][k])
    return np.array(out, np.int16)


def _sample(xhd, p):
    if p + 58 > len(xhd) or xhd[p + 5:p + 7] != b'\x40\x00' or xhd[p + 32:p + 34] != b'\x00\x14':
        return None
    start = struct.unpack_from('<I', xhd, p)[0]
    size = struct.unpack_from('<I', xhd, p + 34)[0]
    tag, ch, rate = struct.unpack_from('<HHI', xhd, p + 38)
    if tag != 0x69 or ch not in (1, 2):
        return None
    return {'start': start, 'size': size, 'ch': ch, 'rate': rate}


def splits(xhd):
    """[{'lo', 'hi', 'samples': [{start, size, ch, rate}]}] in key order."""
    if xhd[:4] != b'AXHD':
        raise ValueError('not an Xbox sound bank header (AXHD)')
    out = []
    p = 13
    while p + 2 <= len(xhd):
        q = struct.unpack_from('<H', xhd, p)[0]
        if not (13 < q < len(xhd) - 8) or xhd[q + 1:q + 5] != b'\x7f\x40\x00\x00':
            break
        n = xhd[q]
        smp = [_sample(xhd, struct.unpack_from('<H', xhd, q + 7 + 2 * k)[0]) for k in range(n)]
        out.append({'lo': xhd[q + 5], 'hi': xhd[q + 6], 'samples': [s for s in smp if s]})
        p += 2
    return out


def td_names(td):
    """{low key: name} from a .td text."""
    lines = [x.strip() for x in td.decode('latin-1').splitlines()]
    out = {}
    for i in range(len(lines) - 2):
        n = lines[i]
        if n and not n[0].isdigit() and not n.startswith(('TD_FILE', 'NUMPROG', 'PROGRAM', 'NUMSPLIT')) \
                and lines[i + 1].isdigit() and lines[i + 2].isdigit():
            out.setdefault(int(lines[i + 1]), n)
    return out


class Bank:
    """One Xbox bank: its splits, names and decoded samples (decoded once, on first use)."""

    def __init__(self, xhd, xbd, td=None):
        self.xbd = xbd
        self.splits = splits(xhd)
        self.names = td_names(td) if td else {}
        self._pcm = {}

    def pcm(self, s):
        k = (s['start'], s['size'])
        if k not in self._pcm:
            self._pcm[k] = decode(self.xbd[s['start']:s['start'] + s['size']], s['ch'])
        return self._pcm[k]

    def entries(self):
        """The bank's sounds as a list to pick from: a stereo pair (<name>_L / _R on neighbouring keys) as one entry.
        [{'name', 'keys': [..], 'variants': n, 'rate', 'secs'}]"""
        by_key = {sp['lo']: sp for sp in self.splits}
        used, out = set(), []
        for sp in self.splits:
            k = sp['lo']
            if k in used or not sp['samples']:
                continue
            name = self.names.get(k, 'key %d' % k)
            keys = [k]
            if name.endswith('_L') and self.names.get(k + 1) == name[:-2] + '_R' and k + 1 in by_key:
                keys.append(k + 1)
                name = name[:-2] + ' (stereo)'
            used.update(keys)
            s0 = sp['samples'][0]
            out.append({'name': name, 'keys': keys, 'variants': len(sp['samples']), 'rate': s0['rate'],
                        'secs': round(len(self.pcm(s0)) / s0['ch'] / s0['rate'], 3)})
        return out

    def sound(self, keys, variant=0):
        """(int16 array [n, channels], rate) of an entry: its keys' samples side by side (a stereo pair)."""
        by_key = {sp['lo']: sp for sp in self.splits}
        chans, rate = [], None
        for k in keys:
            sp = by_key.get(k)
            if not sp or not sp['samples']:
                raise ValueError('the Xbox bank has no sound at key %d' % k)
            s = sp['samples'][min(variant, len(sp['samples']) - 1)]
            a = self.pcm(s).astype(np.float64)
            if s['ch'] == 2:
                a = a.reshape(-1, 2).mean(1)
            if rate and s['rate'] != rate:
                a = resample(a, s['rate'], rate)
            rate = rate or s['rate']
            chans.append(a)
        n = max(len(a) for a in chans)
        out = np.zeros((n, len(chans)))
        for i, a in enumerate(chans):
            out[:len(a), i] = a
        return out, rate


def resample(a, src, dst):
    """Linear resampling (a light low-pass first when going down, so it does not alias)."""
    a = np.asarray(a, np.float64)
    if src == dst or len(a) < 2:
        return a
    if dst < src:
        k = max(1, int(round(src / dst)))
        if k > 1:
            a = np.convolve(a, np.ones(k) / k, mode='same')
    n = max(1, int(round(len(a) * dst / src)))
    x = np.linspace(0, len(a) - 1, n)
    return np.interp(x, np.arange(len(a)), a)


def wav_bytes(frames, rate):
    """frames: [n] or [n, channels] floats/ints -> a 16-bit WAV."""
    a = np.asarray(frames)
    if a.ndim == 1:
        a = a[:, None]
    a = np.clip(np.round(a), -32768, 32767).astype('<i2')
    buf = io.BytesIO()
    w = wave.open(buf, 'wb')
    w.setnchannels(a.shape[1])
    w.setsampwidth(2)
    w.setframerate(int(rate))
    w.writeframes(a.tobytes())
    w.close()
    return buf.getvalue()


def envelope(a, rate, hz=200):
    a = np.abs(np.asarray(a, np.float64))
    if a.ndim > 1:
        a = a.mean(1)
    step = max(1, int(rate / hz))
    n = len(a) // step
    if n < 2:
        return np.zeros(2)
    e = a[:n * step].reshape(n, step).mean(1)
    return e / (e.max() or 1)


def likeness(e1, e2):
    n = max(len(e1), len(e2))
    a, b = np.pad(e1, (0, n - len(e1))), np.pad(e2, (0, n - len(e2)))
    d = np.linalg.norm(a) * np.linalg.norm(b)
    return float(np.dot(a, b) / d) * min(len(e1), len(e2)) / n if d else 0.0


# ------------------------------------------------------------------ into a PS2 bank

GROW_MAX = 65536          # per sound: how much longer a bank may get for one sound before its rate comes down


class PutError(ValueError):
    pass


def prepare_mono(frames, xrate):
    """An Xbox sound as the PS2 gets it: mono (a stereo pair mixed), at most full scale, its silent tail (under
    -50 dB, after 20 ms) left off."""
    frames = np.asarray(frames, np.float64)
    mono = frames.mean(1) if frames.ndim > 1 else frames
    peak = float(np.abs(mono).max()) if len(mono) else 0.0
    if peak > 32767:
        mono = mono * (32767.0 / peak)
    loud = np.nonzero(np.abs(mono) > 32767 * 10 ** (-50 / 20))[0]
    if len(loud):
        mono = mono[:min(len(mono), loud[-1] + 1 + int(xrate * 0.02))]
    return mono


def best_rate(ps2_rate, xrate):
    """The rate an Xbox sound would like on the PS2: the PS2 sound's own, at least 32 kHz, at most the Xbox's own."""
    return int(min(xrate, 48000, max(ps2_rate or 22050, 32000)))


def adpcm_bytes(n_in, xrate, rate):
    """SPU-ADPCM bytes of n_in Xbox samples played at rate (28 samples a 16-byte block, and a block to end on)."""
    n = max(1, int(round(n_in * rate / xrate)))
    return 16 * (-(-n // 28) + 1)


# The PS2 keeps a level's sound banks one after another in its 2 MB of sound memory: snd_00, 01, 02, the weapons'
# snd_03 (ending at 0x13A5E4 with the game's own), then the level's own banks (every snd_<n>.csv in its .dat). Measured
# from savestates (2026-11-30): Ranch's banks end at 0x1FCBB4 with nothing left over, Barfight 16 KB short of it,
# Sheriff's Office at night 51 KB, the Sheriff's Office (sher70) 135 KB -- and with snd_03 378 KB longer, sher70 did not
# load. So a bank of snd_00..03 must not end up longer than the game's own; the others only by their level's room.
SPU_SHARED_BANKS = ("snd_00.bd", "snd_01.bd", "snd_02.bd", "snd_03.bd")


def budget_rates(items, budget, floor=6000):
    """Rates for several Xbox sounds sharing `budget` bytes: items [(n_in, xrate, wanted rate)] -> [rate]. Every sound
    gets the same share c of the rate it wants (c at most 1), the largest c that fits; none below floor Hz."""
    def total(c):
        return sum(adpcm_bytes(n, xr, max(floor, int(w * c))) for n, xr, w in items)
    if total(1.0) <= budget:
        return [int(w) for n, xr, w in items]
    lo, hi = 0.0, 1.0
    for _ in range(30):
        mid = (lo + hi) / 2
        if total(mid) <= budget:
            lo = mid
        else:
            hi = mid
    return [max(floor, int(w * lo)) for n, xr, w in items]


def put_sound(data, hd, idx, frames, xrate, grow=True, grow_max=GROW_MAX, rate=None, shrink=False):
    """An Xbox sound in place of the PS2 bank's sound #idx -> (new .bd, new .hd, report).

    Made mono (a stereo pair mixed), its silent tail (under -50 dB) left off, resampled to the PS2 sound's own rate
    (at least 32 kHz, at most the Xbox's own and 48 kHz), SPU-ADPCM encoded and ended with the sound's own terminator
    block. In its slot when it fits (silence up to the terminator); else the bank GROWS -- every later sound moves down,
    the .hd's Vagi offsets and its Head record of the body's size follow (2026-11-30: the Xbox Scorpion, 32 kHz, the
    bank 11 KB longer, plays on the PS2) -- by at most grow_max; past that (or with grow off: past the slot) the rate
    comes down until it fits. The .hd's Vagi record of the sound gets the new rate."""
    from . import vag
    snds = vag.sounds_with_rates(data, hd)
    if not 0 <= idx < len(snds) or snds[idx].get("source") != "hd":
        raise PutError("sound %d is not in the bank's header" % idx)
    snd = snds[idx]
    off, slot = snd["offset"], snd["blocks"] * vag.BLOCK
    term = data[off + slot - vag.BLOCK:off + slot]
    keep_term = len(term) == vag.BLOCK and term[1] & vag.FLAG_END and not any(term[2:])
    room = slot - (vag.BLOCK if keep_term else 0)
    frames = np.asarray(frames, np.float64)
    mono = prepare_mono(frames, xrate)
    # rate given: that one (the batch: the bank's budget shared out, or the PS2's own)
    target = int(min(xrate, 48000, rate or best_rate(snd["rate"], xrate)))

    def encode_at(r):
        a = resample(mono, xrate, r)
        return vag.encode([int(v) for v in np.clip(np.round(a), -32768, 32767)])
    limit = room + (grow_max if grow else 0)
    rate, enc = target, encode_at(target)
    while len(enc) > limit and rate > 4000:
        rate = int(rate * 0.92)
        enc = encode_at(rate)
    if len(enc) > limit:
        raise PutError("the Xbox sound is too long for this sound")
    enc = bytearray(enc)
    if keep_term:
        enc[len(enc) - vag.BLOCK + 1] &= ~vag.FLAG_END & 0xFF     # the sound's own terminator ends it
    region = bytes(enc) + (bytes(term) if keep_term else b"")
    # in its slot: silence up to the terminator -- unless shrink (the batch sharing out the bank's bytes: what one
    # sound does not need goes to the others, the later sounds move up)
    if len(region) <= slot and not shrink:
        pad = bytearray()
        while len(enc) + len(pad) + (vag.BLOCK if keep_term else 0) < slot:
            blk = bytearray(vag.BLOCK)
            blk[1] = 0 if keep_term else vag.FLAG_END
            pad += blk
        region = bytes(enc) + bytes(pad) + (bytes(term) if keep_term else b"")
    delta = len(region) - slot
    out = bytes(data[:off]) + region + bytes(data[off + slot:])
    new_hd = bytearray(hd)
    vi = new_hd.find(b"IECSigaV")
    count = struct.unpack_from("<I", new_hd, vi + 12)[0]
    for k in range(count + 1):
        rec = vi + struct.unpack_from("<I", new_hd, vi + 16 + 4 * k)[0]
        if k == idx:
            struct.pack_into("<H", new_hd, rec + 4, rate)
        elif delta and struct.unpack_from("<I", new_hd, rec)[0] > off:
            struct.pack_into("<I", new_hd, rec, struct.unpack_from("<I", new_hd, rec)[0] + delta)
    if delta:                                       # the header's record of the body's size
        hi = new_hd.find(b"IECSdaeH")
        if hi >= 0 and struct.unpack_from("<I", new_hd, hi + 16)[0] == len(data):
            struct.pack_into("<I", new_hd, hi + 16, len(out))
    rep = {"index": idx, "slot_bytes": slot, "encoded_bytes": len(region), "rate": rate, "was_rate": snd["rate"],
           "xbox_rate": int(xrate), "secs": round(len(mono) / xrate, 3),
           "stereo_mixed": frames.ndim > 1 and frames.shape[1] > 1, "grows": max(0, delta),
           "bank_bytes": len(out)}
    return out, bytes(new_hd), rep


# ------------------------------------------------------------------ the PS2 and Xbox tables of a bank

def csv_rows(text):
    """A snd_<n>.csv's sound rows: [{name, prog, key, platform, comment}] in file order. The game's csv holds BOTH
    tables -- the PS2's rows (Platform PS2) and the Xbox's (XBOX), the Xbox's with the Xbox bank's own key numbers
    (snd_03: Scorpion_pistol key 16 on the PS2, Pistol_fire2_L / _R keys 19 / 20 on the Xbox)."""
    import csv as _csv
    out = []
    for r in _csv.reader(io.StringIO(text)):
        if len(r) < 17 or not r[0].strip() or not r[4].strip().isdigit():
            continue
        try:
            prog = int(r[3] or 0)
        except ValueError:
            prog = 0
        out.append({"name": r[0].strip(), "prog": prog, "key": int(r[4]), "platform": r[16].strip().upper(),
                    "comment": r[-1].strip()})
    return out


def _base(n):
    n = n.lower()
    return n[:-2] if n.endswith(("_l", "_r")) else n


def pair_plan(csv_text, hd, xbank):
    """Each PS2 sound of a bank with the Xbox sound the game's own table gives it -> [{index (PS2 wave), name,
    ps2_key, xbox_keys, xbox_name, also: [other PS2 names on the wave]}], in the csv's order.

    The PS2 row's name, else its name with _L / _R (a stereo pair on the Xbox), else -- the player's guns were renamed
    on the Xbox (Scorpion_pistol -> Pistol_fire2_L / _R) -- its comment ("Best pistol"), when that names one Xbox sound.
    The PS2 key's sample set (the .hd's Prog / Sset) gives the wave; a wave several PS2 sounds share goes to the first
    (the csv lists the player's guns first: Widowmaker_pistol before Pacificador_pistol, both key 15)."""
    from . import vag
    rows = csv_rows(csv_text)
    ps2 = [r for r in rows if r["platform"] == "PS2"]
    xb = [r for r in rows if r["platform"].startswith("XBO")]
    by_name, by_base, by_comment = {}, {}, {}
    for r in xb:
        by_name.setdefault(r["name"].lower(), []).append(r)
        by_base.setdefault(_base(r["name"]), []).append(r)
        if r["comment"]:
            by_comment.setdefault(r["comment"].lower(), []).append(r)
    ks, sw = vag.key_sets(hd), vag.set_waves(hd)
    have = {sp["lo"] for sp in xbank.splits if sp["samples"]}
    plan, claimed = [], {}
    for r in ps2:
        st = ks.get((r["prog"], r["key"]))
        if st is None or st >= len(sw) or not sw[st]:
            continue
        wave = sw[st][0]
        cand = by_name.get(r["name"].lower()) or by_base.get(r["name"].lower())
        if not cand and r["comment"]:
            c = by_comment.get(r["comment"].lower()) or []
            if len({_base(x["name"]) for x in c}) == 1:
                cand = c
        if not cand:
            continue
        keys = []
        for x in cand:
            if x["key"] not in keys and x["key"] in have:
                keys.append(x["key"])
        if not keys:
            continue
        keys = keys[:2]
        if wave in claimed:
            if r["name"] not in claimed[wave]["also"] and r["name"] != claimed[wave]["name"]:
                claimed[wave]["also"].append(r["name"])
            continue
        e = {"index": wave, "name": r["name"], "comment": r["comment"], "ps2_key": r["key"], "xbox_keys": keys,
             "xbox_name": _base(cand[0]["name"]) if len(keys) == 2 else cand[0]["name"], "also": []}
        claimed[wave] = e
        plan.append(e)
    return plan


# ------------------------------------------------------------------ into an Xbox bank (the PS2's sounds on the Xbox)

def encode_xbox(samples):
    """int16 mono samples -> Xbox ADPCM (IMA, 36-byte blocks: the first sample as the predictor, a step index, then 64
    nibbles -- 65 samples a block; the last block padded with its last sample). The exact inverse of decode()."""
    step_t = _STEP.tolist()
    s = [int(v) for v in np.clip(np.round(np.asarray(samples, np.float64)), -32768, 32767)]
    if not s:
        s = [0]
    n_blocks = -(-len(s) // 65)
    s += [s[-1]] * (n_blocks * 65 - len(s))
    out = bytearray()
    idx = 0
    for b in range(n_blocks):
        blk = s[b * 65:(b + 1) * 65]
        pred = blk[0]
        out += struct.pack('<hBB', pred, idx, 0)
        nibs = []
        for v in blk[1:]:
            step = step_t[idx]
            diff = v - pred
            n = 0
            if diff < 0:
                n = 8
                diff = -diff
            t = step
            if diff >= t:
                n |= 4
                diff -= t
            t >>= 1
            if diff >= t:
                n |= 2
                diff -= t
            t >>= 1
            if diff >= t:
                n |= 1
            d = step >> 3                                   # as decode() reads it back, so the two stay in step
            if n & 1:
                d += step >> 2
            if n & 2:
                d += step >> 1
            if n & 4:
                d += step
            pred = pred - d if n & 8 else pred + d
            pred = -32768 if pred < -32768 else 32767 if pred > 32767 else pred
            idx += _IDX[n]
            idx = 0 if idx < 0 else 88 if idx > 88 else idx
            nibs.append(n)
        for k in range(0, 64, 2):
            out.append(nibs[k] | (nibs[k + 1] << 4))
    return bytes(out)


def _records(xhd):
    """[(split low key, record offset)] for every sample record of an .xhd."""
    out = []
    p = 13
    while p + 2 <= len(xhd):
        q = struct.unpack_from('<H', xhd, p)[0]
        if not (13 < q < len(xhd) - 8) or xhd[q + 1:q + 5] != b'\x7f\x40\x00\x00':
            break
        for k in range(xhd[q]):
            r = struct.unpack_from('<H', xhd, q + 7 + 2 * k)[0]
            if _sample(xhd, r):
                out.append((xhd[q + 5], r))
        p += 2
    return out


def replace_splits(xhd, xbd, new):
    """An Xbox bank with some splits' sounds replaced -> (new .xhd, new .xbd). new: {split low key: (int16 mono
    samples, rate)}; every sample record of such a split (each variant) plays the new sound. The .xbd stays as it is
    and the new sounds go on its end (4-byte aligned): a sample can be shared with other splits (snd_03: the
    Scorpion's with 37, 38 and 91) and some records are not Xbox ADPCM ones, so nothing is moved or taken out. A
    replaced record gets the new start, size, 1 channel, the rate and its byte rate."""
    recs = _records(xhd)
    enc = {k: (encode_xbox(a), int(r)) for k, (a, r) in new.items()}
    body = bytearray(xbd)
    new_at = {}
    for key in sorted(enc):
        body += bytes(-len(body) % 4)
        new_at[key] = len(body)
        body += enc[key][0]
    out = bytearray(xhd)
    for key, r in recs:                     # a record two splits share: the new sound plays for both
        if key in enc:
            data, rate = enc[key]
            struct.pack_into('<I', out, r, new_at[key])
            struct.pack_into('<I', out, r + 34, len(data))
            struct.pack_into('<HIIHHHH', out, r + 40, 1, rate, rate * 36 // 64, 36, 4, 2, 64)
    return bytes(out), bytes(body)
