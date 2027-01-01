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
    # (2026-12-24: the table is as long as the header's count says -- a split whose second byte is 0, a silent one,
    # ended the list there, and a sound added after it was never seen; and a header of the other kind starts it at 15)
    start, count = _table_at(xhd)
    for i in range(count):
        p = start + 2 * i
        if p + 2 > len(xhd):
            break
        q = struct.unpack_from('<H', xhd, p)[0]
        if not (start <= q < len(xhd) - 6) or xhd[q + 2:q + 5] != b'\x40\x00\x00':
            break
        n = xhd[q]
        smp = [_sample(xhd, struct.unpack_from('<H', xhd, q + 7 + 2 * k)[0]) for k in range(n)]
        out.append({'lo': xhd[q + 5], 'hi': xhd[q + 6], 'samples': [s for s in smp if s]})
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
    start, count = _table_at(xhd)
    for i in range(count):
        p = start + 2 * i
        if p + 2 > len(xhd):
            break
        q = struct.unpack_from('<H', xhd, p)[0]
        if not (start <= q < len(xhd) - 6) or xhd[q + 2:q + 5] != b'\x40\x00\x00':
            break
        for k in range(xhd[q]):
            r = struct.unpack_from('<H', xhd, q + 7 + 2 * k)[0]
            if _sample(xhd, r):
                out.append((xhd[q + 5], r))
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


# ------------------------------------------------------------------ a NEW sound in an Xbox bank (2026-12-24)
# The user: "within the bank files add an option to add an entirely new audio file". The .xhd is rebuilt from its
# records: the header (its count byte at the u16 the header's bytes 6-7 give: 8, so the split table starts at 13), the
# table of u16 split offsets, then the split and sample records in the file's own order -- a split [count][7f][40 00
# 00][low key][high key][count x u16 sample offsets], a sample [u32 start][vol][40 00][key][24 bytes][flag][format size]
# [u32 size][format] (Xbox ADPCM 20 bytes, PCM 16, a silent one 0). The new split goes on the table's end and its
# split and sample records on the file's end; every offset is moved by the 2 bytes the table grew. Only a header the
# Studio rebuilds to the game's own bytes is added to (checked first, every time).

_SAMPLE_T = bytes.fromhex("00000000644000" "0d" "62bebc389a995940ff00000017b75138acc5273800000000" "0014" "00000000"
                          "6900" "0100" "204e0000" "f22b0000" "2400" "0400" "0200" "4000")


def _table_at(xhd):
    """(where the split table starts, how many splits) from an .xhd's header."""
    co = struct.unpack_from('<H', xhd, 6)[0] if len(xhd) >= 8 else 8
    if not 8 <= co <= 64 or co + 5 > len(xhd):
        co = 8
    return co + 5, xhd[co]


def xhd_parse(xhd):
    """An .xhd as {'head': bytes, 'table': [old split offset], 'blocks': [[kind, old offset, bytes, [old pointers]]]}
    (kind 'split' or 'sample', in file order). ValueError when it is not one the Studio can rebuild."""
    if xhd[:4] != b'AXHD':
        raise ValueError('not an Xbox sound bank header (AXHD)')
    start, n = _table_at(xhd)
    table = [struct.unpack_from('<H', xhd, start + 2 * i)[0] for i in range(n)]
    pos = start + 2 * n
    splits_at, samples_at = set(table), set()
    for p in table:                       # (every split's samples known first: in a bank sounds were added to, a sample can
        if p < len(xhd) and p + 7 + 2 * xhd[p] <= len(xhd):        # stand before its split -- 2027-01-01)
            samples_at.update(struct.unpack_from('<H', xhd, p + 7 + 2 * k)[0] for k in range(xhd[p]))
    blocks = []
    while pos < len(xhd):
        if pos in splits_at:
            c = xhd[pos]
            if pos + 7 + 2 * c > len(xhd) or xhd[pos + 2:pos + 5] != b'\x40\x00\x00':
                raise ValueError('a split record of the bank is not one the Studio knows (at %d)' % pos)
            ptrs = [struct.unpack_from('<H', xhd, pos + 7 + 2 * k)[0] for k in range(c)]
            samples_at.update(ptrs)
            blocks.append(['split', pos, bytes(xhd[pos:pos + 7]), ptrs])
            pos += 7 + 2 * c
        elif pos in samples_at:
            if pos + 38 > len(xhd) or xhd[pos + 5:pos + 7] != b'\x40\x00':
                raise ValueError('a sample record of the bank is not one the Studio knows (at %d)' % pos)
            ln = 38 + xhd[pos + 33]
            blocks.append(['sample', pos, bytes(xhd[pos:pos + ln]), []])
            pos += ln
        else:
            raise ValueError('the bank has bytes the Studio does not know at %d' % pos)
    if pos != len(xhd):
        raise ValueError('the bank header ends inside a record')
    return {'head': bytes(xhd[:start]), 'table': table, 'blocks': blocks}


def xhd_build(h):
    """xhd_parse's dict -> .xhd bytes (offsets worked out anew; a new block's 'old offset' is any unused key)."""
    start = len(h['head'])
    pos = start + 2 * len(h['table'])
    new_at = {}
    for b in h['blocks']:
        new_at[b[1]] = pos
        pos += len(b[2]) + (2 * len(b[3]) if b[0] == 'split' else 0)
    out = bytearray(h['head'])
    _co = start - 5
    out[_co] = len(h['table'])
    for q in h['table']:
        out += struct.pack('<H', new_at[q])
    for b in h['blocks']:
        out += b[2]
        if b[0] == 'split':
            for q in b[3]:
                out += struct.pack('<H', new_at[q])
    if len(out) > 0xFFFF:
        raise ValueError('the bank header would be over 64 KB')
    return bytes(out)


def keys_of(xhd):
    """Every key a split of the bank covers."""
    out = set()
    for sp in splits(xhd):
        out.update(range(sp['lo'], max(sp['lo'], sp['hi']) + 1))
    return out


def add_split(xhd, xbd, samples, rate, key):
    """A new sound in an Xbox bank -> (new .xhd, new .xbd): Xbox ADPCM, mono, on the .xbd's end (4-byte aligned), a
    split at `key` (low = high) with one sample record."""
    key, rate = int(key), int(rate)
    if not 0 <= key < 128:
        raise ValueError('a key is 0 to 127')
    if not 1000 <= rate <= 48000:
        raise ValueError('an Xbox sound plays at 1000 to 48000 Hz')
    h = xhd_parse(xhd)
    if xhd_build(h) != bytes(xhd):
        raise ValueError("the bank's header does not rebuild to its own bytes, so nothing is added to it")
    if len(h['table']) >= 255:
        raise ValueError('the bank has 255 sounds already')
    if key in keys_of(xhd):
        raise ValueError('the bank has a sound at key %d already' % key)
    data = encode_xbox(samples)
    body = bytearray(xbd)
    body += bytes(-len(body) % 4)
    at = len(body)
    body += data
    rec = bytearray(_SAMPLE_T)
    struct.pack_into('<I', rec, 0, at)
    rec[7] = key
    struct.pack_into('<I', rec, 34, len(data))
    struct.pack_into('<HHIIHHHH', rec, 38, 0x69, 1, rate, rate * 36 // 64, 36, 4, 2, 64)
    sid, smp = -1, -2                         # keys no old offset has (old offsets are >= 13)
    h['table'].append(sid)
    h['blocks'].append(['split', sid, bytes([1, 0x7f, 0x40, 0, 0, key, key]), [smp]])
    h['blocks'].append(['sample', smp, bytes(rec), []])
    return xhd_build(h), bytes(body)


def blank_bank():
    """An Xbox bank of no sounds of its own -> (.xhd, .xbd): one short silence at key 0 (as the PS2's blank bank)."""
    head = b'AXHD' + bytes.fromhex('82010800') + b'\x00' + bytes.fromhex('64400000')
    h = {'head': head, 'table': [], 'blocks': []}
    xhd = xhd_build(h)
    return add_split(xhd, b'', np.zeros(65), 22050, 0)


def remove_split(xhd, xbd, key):
    """A sound added with add_split taken out of an Xbox bank -> (new .xhd, new .xbd, info): the split at exactly
    `key` (low = high = key), its sample records when no other split uses them, and their bytes cut out of the .xbd
    when no other sample plays them (the sounds after it start that much sooner). Every other key keeps its sound.
    (2026-12-24, the user: "Add the option to delete sounds")"""
    key = int(key)
    h = xhd_parse(xhd)
    if xhd_build(h) != bytes(xhd):
        raise ValueError("the bank's header does not rebuild to its own bytes, so nothing is taken out of it")
    hit = [b for b in h['blocks'] if b[0] == 'split' and b[2][5] == key and b[2][6] == key and b[1] in h['table']]
    if not hit:
        raise ValueError('the bank has no sound of its own at key %d' % key)
    sp = hit[-1]
    h['table'].remove(sp[1])
    h['blocks'].remove(sp)
    info = dict(samples=0, bytes=0)
    body = bytes(xbd)
    for ptr in sp[3]:
        if any(b[0] == 'split' and ptr in b[3] for b in h['blocks']):
            continue                                    # another split plays this sample too
        smp = next((b for b in h['blocks'] if b[0] == 'sample' and b[1] == ptr), None)
        if smp is None:
            continue
        h['blocks'].remove(smp)
        info['samples'] += 1
        rec = smp[2]
        start, size = struct.unpack_from('<I', rec, 0)[0], struct.unpack_from('<I', rec, 34)[0]
        others = [b for b in h['blocks'] if b[0] == 'sample']
        starts = [struct.unpack_from('<I', b[2], 0)[0] for b in others]
        shared = any(s0 <= start < s0 + struct.unpack_from('<I', b[2], 34)[0] or start <= s0 < start + size
                     for s0, b in zip(starts, others))
        if shared or not size or start >= len(body):
            continue                                    # its bytes are another sample's too: they stay
        end = min([x for x in starts if x > start] or [len(body)])
        if end < len(body) and (end - start) % 4:
            continue
        body = body[:start] + body[end:]
        ln = end - start
        info['bytes'] += ln
        for b in others:
            s0 = struct.unpack_from('<I', b[2], 0)[0]
            if s0 > start:
                r = bytearray(b[2])
                struct.pack_into('<I', r, 0, s0 - ln)
                b[2] = bytes(r)
    if not h['table']:
        raise ValueError('the bank would have no sound left')
    return xhd_build(h), body, info
