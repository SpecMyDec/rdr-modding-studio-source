"""PS2 SPU-ADPCM, the codec the `.bd` sound banks are stored in.

155 `.bd`/`.hd` pairs ship in BANKS.DAT and they hold the game's sound
effects. Unlike the streamed `.stm` music, this is not a studio codec: it is
Sony's standard SPU format, which is why `AGESND.IRX` imports `libsd` and
calls `sceSdHdGetVAGInfoParam` -- the SPU2 decodes it in hardware and the
driver only has to hand it addresses.

Verified before writing a line of this: over the whole of `snd_00.bd`, every
16-byte block's first byte satisfies `shift <= 12` and `filter <= 4`
(**1.0000** of blocks, against a 0.254 random baseline), and byte 1 takes only
the valid flag values {0, 1, 2, 3, 6, 7}. Data that is not SPU-ADPCM does not
do that -- the `.stm` bodies score 0.441 on the same test.

Layout, per 16-byte block:

    byte 0   low nibble  = shift   (right-shift applied to each sample)
             high nibble = filter  (index into the two-tap predictor below)
    byte 1   flags: bit 0 END, bit 1 LOOP, bit 2 LOOP START
    2..15    28 samples, 4 bits each, LOW nibble first

Each sample is sign-extended from 4 bits, scaled up and shifted down, then run
through a two-tap IIR predictor:

    out = s + (prev1 * f0 + prev2 * f1) / 64
"""
import struct
from typing import Any

# The canonical SPU/XA predictor. Deliberately spelled out rather than
# imported from anywhere: these five pairs ARE the format.
F0 = (0.0, 60.0, 115.0, 98.0, 122.0)
F1 = (0.0, 0.0, -52.0, -55.0, -60.0)

BLOCK = 16
SAMPLES_PER_BLOCK = 28

FLAG_END = 0x01
FLAG_LOOP = 0x02
FLAG_LOOP_START = 0x04


class VagError(Exception):
    pass


def looks_like_adpcm(data, blocks=4000):
    """Fraction of blocks whose header is a legal shift/filter pair.

    Real SPU-ADPCM scores 1.0; unrelated bytes score about 0.25. Used to
    refuse a file rather than emit noise from it.
    """
    n = ok = 0
    end = min(len(data) - BLOCK, BLOCK * blocks)
    for i in range(0, max(0, end), BLOCK):
        b0 = data[i]
        n += 1
        if (b0 & 0x0F) <= 12 and ((b0 >> 4) & 0x0F) <= 4:
            ok += 1
    return (ok / n) if n else 0.0


def decode(data, offset=0, limit=None, stop_at_end=True):
    """Decode SPU-ADPCM to a list of int16.

    `stop_at_end` honours the END flag, which is how a bank marks the end of
    one sound; pass False to run through a whole `.bd` regardless.
    """
    out = []
    prev1 = prev2 = 0.0
    i = offset
    end = len(data) if limit is None else min(len(data), offset + limit)
    while i + BLOCK <= end:
        b0 = data[i]
        flags = data[i + 1]
        shift = b0 & 0x0F
        filt = (b0 >> 4) & 0x0F
        # The hardware clamps rather than faulting, and real banks do contain
        # the occasional out-of-range header; mirroring that keeps a decode
        # from dying on one odd block.
        if shift > 12:
            shift = 9
        if filt > 4:
            filt = 0
        f0, f1 = F0[filt], F1[filt]

        for j in range(SAMPLES_PER_BLOCK):
            byte = data[i + 2 + (j >> 1)]
            nib = (byte & 0x0F) if (j & 1) == 0 else (byte >> 4)
            s = nib << 12
            if s & 0x8000:                 # sign-extend the 4-bit sample
                s -= 0x10000
            sample = (s >> shift) + prev1 * f0 / 64.0 + prev2 * f1 / 64.0
            prev2 = prev1
            prev1 = sample
            v = int(round(sample))
            out.append(-32768 if v < -32768 else (32767 if v > 32767 else v))

        i += BLOCK
        if stop_at_end and (flags & FLAG_END):
            break
    return out


def split_sounds(data):
    """Cut a `.bd` into its individual sounds on the END flag.

    Returns [(start_offset, block_count)]. The bank is a run of ADPCM blocks
    with no index of its own -- the `.hd` holds the program/region table --
    but the END flag alone recovers the boundaries, which is enough to audit
    a bank without parsing the header file.
    """
    out = []
    start = 0
    i = 0
    while i + BLOCK <= len(data):
        if data[i + 1] & FLAG_END:
            out.append((start, (i - start) // BLOCK + 1))
            start = i + BLOCK
        i += BLOCK
    if start < len(data) - BLOCK:
        out.append((start, (len(data) - start) // BLOCK))
    return out


def encode(samples, loop=False):
    """int16 -> SPU-ADPCM. The inverse of `decode`, and the basis of import.

    For each 16-byte block the encoder tries all five predictors and every
    legal shift, and keeps whichever pair reproduces the block most closely.
    Brute force is the right call here: there are only 5 x 13 = 65 candidates
    per block, and a cheaper heuristic would trade audible quality for time
    nobody is waiting on.

    Crucially it runs the DECODER's own recursion while searching, so the
    predictor state it plans against is the state the hardware will actually
    be in. Encoding against the clean input instead is the classic way to
    produce a file that measures fine and drifts when played.
    """
    out = bytearray()
    prev1 = prev2 = 0.0
    n = len(samples)
    for start in range(0, n, SAMPLES_PER_BLOCK):
        chunk = list(samples[start:start + SAMPLES_PER_BLOCK])
        while len(chunk) < SAMPLES_PER_BLOCK:
            chunk.append(0)

        best = None
        for filt in range(5):
            f0, f1 = F0[filt], F1[filt]
            # The residual this predictor leaves, given the real state.
            p1, p2 = prev1, prev2
            resid = []
            for s in chunk:
                resid.append(s - (p1 * f0 / 64.0 + p2 * f1 / 64.0))
                p2, p1 = p1, float(s)
            peak = max((abs(r) for r in resid), default=0.0)
            # Pick the FINEST step that still spans the residual.
            #
            # Decoding is `(nibble << 12) >> shift`, so the step is
            # 2**(12 - shift): a LARGER shift means a SMALLER step and finer
            # resolution. The search therefore starts at the finest setting
            # and backs off until a signed nibble (-8..7) can reach the peak.
            # Walking the other way -- starting coarse and incrementing while
            # the fit is bad -- moves away from the answer, because each step
            # shrinks the range it is failing to cover. That bug cost ~13 dB
            # and produced sample errors larger than full scale.
            shift = 12
            while shift > 0 and peak / float(1 << (12 - shift)) > 7.0:
                shift -= 1

            p1, p2 = prev1, prev2
            nibbles = []
            err = 0.0
            for s in chunk:
                pred = p1 * f0 / 64.0 + p2 * f1 / 64.0
                d = s - pred
                q = int(round(d / (1 << (12 - shift))))
                q = -8 if q < -8 else (7 if q > 7 else q)
                rec = pred + (q << (12 - shift))
                rec = -32768.0 if rec < -32768 else (32767.0 if rec > 32767 else rec)
                err += (s - rec) ** 2
                nibbles.append(q & 0x0F)
                p2, p1 = p1, rec
            if best is None or err < best[0]:
                best = (err, filt, shift, nibbles, p1, p2)

        assert best is not None      # the filt/shift sweep is never empty
        _, filt, shift, nibbles, p1, p2 = best
        blk = bytearray(BLOCK)
        blk[0] = (filt << 4) | shift
        blk[1] = FLAG_LOOP if loop else 0
        for j in range(0, SAMPLES_PER_BLOCK, 2):
            blk[2 + (j >> 1)] = nibbles[j] | (nibbles[j + 1] << 4)
        out += blk
        prev1, prev2 = p1, p2

    if out:
        # Mark the end the way the hardware expects, or a voice runs on into
        # whatever sample happens to sit after it in SPU RAM.
        out[len(out) - BLOCK + 1] |= FLAG_END
    return bytes(out)


def from_wav(data):
    """Pull mono int16 out of a RIFF/WAVE file. Returns (samples, rate)."""
    if data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        raise VagError("not a RIFF/WAVE file")
    pos, fmt, rate, chans, bits = 12, None, None, 1, 16
    pcm = None
    while pos + 8 <= len(data):
        cid = data[pos:pos + 4]
        sz = struct.unpack_from("<I", data, pos + 4)[0]
        body = data[pos + 8:pos + 8 + sz]
        if cid == b"fmt ":
            fmt, chans, rate = struct.unpack_from("<HHI", body, 0)[:3]
            bits = struct.unpack_from("<H", body, 14)[0] if len(body) >= 16 else 16
        elif cid == b"data":
            pcm = body
        pos += 8 + sz + (sz & 1)
    if pcm is None or rate is None:
        raise VagError("no fmt/data chunk")
    if fmt != 1 or bits != 16:
        raise VagError("need uncompressed 16-bit PCM (got format %s, %s-bit)"
                       % (fmt, bits))
    vals = list(struct.unpack("<%dh" % (len(pcm) // 2), pcm[:len(pcm) // 2 * 2]))
    if chans > 1:
        vals = vals[::chans]          # take the first channel; SPU voices are mono
    return vals, rate


def parse_hd(data):
    """The `.hd` companion: where each sound starts and what rate it plays at.

    Sony's standard sound-bank header. Every chunk begins `IECS` -- "SCEI"
    byte-reversed -- followed by a reversed four-character id:

        sreV  Vers    daeH  Head    igaV  Vagi
        lpmS  Smpl    tesS  Sset

    `Vagi` is the one that matters here. After a 16-byte chunk header comes a
    u32 count, then `count + 1` u32 pointers (relative to the chunk start),
    each addressing an 8-byte record:

        u32  offset of this sound inside the .bd
        u16  sample rate, in Hz
        u8   (0 on every record measured)
        u8   (255 on every record measured)

    The rate is the point. `split_sounds()` can find the boundaries from the
    ADPCM END flag alone, but nothing in the body says how fast to play them,
    and they are NOT all the same: snd_00 alone carries 22050, 20500, 18000
    and 14000. Playing everything at one rate is a guess; this is the answer.

    Returns [] rather than raising if the file is not a recognisable `.hd`,
    so a caller can fall back to the END-flag split.
    """
    if len(data) < 0x60 or data[0:4] != b"IECS":
        return []
    # Find the Vagi chunk rather than assuming it sits at 0x50.
    pos = None
    i = 0
    while i + 8 <= len(data):
        if data[i:i + 4] == b"IECS" and data[i + 4:i + 8] == b"igaV":
            pos = i
            break
        i += 4
    if pos is None:
        return []
    try:
        count = struct.unpack_from("<I", data, pos + 12)[0]
        if not 0 <= count < 4096:              # the LAST index: 0 is a bank of one sound (2026-12-24)
            return []
        out = []
        for k in range(count + 1):
            ptr = struct.unpack_from("<I", data, pos + 16 + k * 4)[0]
            rec = pos + ptr
            if rec + 8 > len(data):
                break
            off = struct.unpack_from("<I", data, rec)[0]
            rate = struct.unpack_from("<H", data, rec + 4)[0]
            out.append(dict(index=k, offset=off, rate=rate))
        return out
    except struct.error:
        return []


def _hd_chunk(data, tag):
    i = 0
    while i + 8 <= len(data):
        if data[i:i + 4] == b"IECS" and data[i + 4:i + 8] == tag:
            return i
        i += 4
    return None


def _hd_table(data, tag):
    p = _hd_chunk(data, tag)
    if p is None:
        return []
    n = struct.unpack_from("<I", data, p + 12)[0]
    if not 0 <= n < 4096:
        return []
    return [p + struct.unpack_from("<I", data, p + 16 + 4 * k)[0] for k in range(n + 1)]


def set_waves(hd):
    """The waves (indexes into the Vagi list, as sounds_with_rates numbers them) of each sample set of an `.hd`.

    A game's sound definition (snd_<n>.csv, its fifth column) names a SAMPLE SET, not a wave: `Sset` records are
    u8 x3, u8 sample count, then that many u16 sample indexes; a `Smpl` record starts with the u16 index of its wave
    in `Vagi`. So set -> samples -> waves (snd_50: set 91, Menu_HandScroll, is wave 81). -> [[wave, ...], ...]."""
    sets, smpl = _hd_table(hd, b"tesS"), _hd_table(hd, b"lpmS")
    out = []
    for o in sets:
        try:
            n = hd[o + 3]
            waves = []
            for j in range(n):
                s = struct.unpack_from("<H", hd, o + 4 + 2 * j)[0]
                if s < len(smpl):
                    waves.append(struct.unpack_from("<H", hd, smpl[s])[0])
            out.append(waves)
        except (IndexError, struct.error):
            out.append([])
    return out


def key_sets(hd):
    """{(program, key): sample set} from an `.hd`'s `Prog` chunk.

    A game sound definition (snd_<n>.csv) plays a program (its 4th column) at a KEY (its 5th), as a MIDI note:
    `Prog` lists programs (u32 count, count+1 u32 offsets from the chunk); a program starts with a u32 offset (from
    itself) to its splits, a u8 split count and a u8 split size, and each split is a u16 sample set, u8 lowest key,
    u8, u8 highest key. (In snd_50 the keys happen to equal the set numbers; in snd_08 key 14 is set 3.)"""
    out = {}
    progs = _hd_table(hd, b"gorP")
    for pi, po in enumerate(progs):
        try:
            split_off = struct.unpack_from("<I", hd, po)[0]
            n, size = hd[po + 4], hd[po + 5]
            if not size:
                continue
            for k in range(n):
                q = po + split_off + k * size
                sset = struct.unpack_from("<H", hd, q)[0]
                lo, hi = hd[q + 2], hd[q + 4]
                for key in range(lo, max(lo, hi) + 1):
                    out.setdefault((pi, key), sset)
        except (IndexError, struct.error):
            continue
    return out


def sounds_with_rates(bd, hd):
    """Merge the body and its header into one list of playable sounds.

    Prefers the `.hd` (authoritative offsets and rates). Falls back to the
    END-flag split with no rate when the header is missing or unreadable, and
    says which happened so a caller need not guess.
    """
    info = parse_hd(hd) if hd else []
    if info:
        out: list[dict[str, Any]] = []
        for k, rec in enumerate(info):
            start = rec["offset"]
            end = info[k + 1]["offset"] if k + 1 < len(info) else len(bd)
            if start >= len(bd) or end <= start:
                continue
            out.append(dict(index=len(out), offset=start,
                            blocks=(end - start) // BLOCK, rate=rec["rate"],
                            source="hd"))
        if out:
            return out
    return [dict(index=i, offset=o, blocks=b, rate=None, source="end-flag")
            for i, (o, b) in enumerate(split_sounds(bd))]


def to_wav(samples, rate=22050, channels=1):
    """A minimal RIFF/WAVE wrapper -- no dependency on the `wave` module."""
    n = len(samples)
    pcm = struct.pack("<%dh" % n, *samples)
    hdr = b"RIFF" + struct.pack("<I", 36 + len(pcm)) + b"WAVEfmt "
    hdr += struct.pack("<IHHIIHH", 16, 1, channels, rate,
                       rate * channels * 2, channels * 2, 16)
    hdr += b"data" + struct.pack("<I", len(pcm))
    return hdr + pcm


# ------------------------------------------------------------------ a NEW sound in a bank (2026-12-24)
# The user: "within the bank files add an option to add an entirely new audio file" -- not in place of a sound: one
# more. The `.hd` is rebuilt from its records (Vagi 8 bytes, Smpl 42, Sset 4 + 2 a sample, Prog its header + its
# splits), each chunk's records one after another behind its offset table and padded with 0xFF to 16 bytes, as the
# game's own are (all 155 of them rebuild to the same bytes, checked before this was used); the Head's sizes and chunk
# offsets follow. The new wave goes on the `.bd`'s end as the game's sounds are laid out: a zero block, the sound
# (END on its last block), the 00 07 77.. terminator block.

_REC_FIXED = {b"igaV": 8, b"lpmS": 42}
_TERM_BLOCK = b"\x00\x07" + b"\x77" * 14
# templates for new records, the game's own (snd_155, a character's voice: base note = its key, so it plays at the
# wave's own rate; no detune, no velocity curve)
_SMPL_T = bytes.fromhex("00000140" "7f000100" "00010000" "0040000a" "64ffff80" "c05f003c" "003c003c" "003c003c"
                        "00000000" "00000000" "0003")
_PROG_T = bytes.fromhex("24000000" "00146440" "0000003c" "00ff0000" "00000000" "64006400" "80008000" "80008000"
                        "00000000")
_SPLIT_T = bytes.fromhex("00000d3c" "0d0d0001" "0001003c" "003c003c" "7f400000")
_VERS = bytes.fromhex("49454353" "73726556" "10000000" "00000200")


def _rec_len(tag, data, o):
    if tag in _REC_FIXED:
        return _REC_FIXED[tag]
    if tag == b"tesS":
        return 4 + 2 * data[o + 3]
    if tag == b"gorP":
        return struct.unpack_from("<I", data, o)[0] + data[o + 4] * data[o + 5]
    raise VagError("unknown .hd chunk %r" % tag)


def hd_parse(hd):
    """An `.hd` as its chunks -> {"order": [tag], "raw": {tag: bytes} (Vers, Head), "recs": {tag: [bytes | None]}}."""
    out = {"order": [], "raw": {}, "recs": {}}
    p = 0
    while p + 16 <= len(hd):
        if hd[p:p + 4] != b"IECS":
            break
        tag = bytes(hd[p + 4:p + 8])
        size = struct.unpack_from("<I", hd, p + 8)[0]
        if size < 16 or p + size > len(hd):
            raise VagError("a broken .hd chunk %r at %d" % (tag, p))
        out["order"].append(tag)
        if tag in (b"sreV", b"daeH"):
            out["raw"][tag] = bytes(hd[p:p + size])
        else:
            mx = struct.unpack_from("<I", hd, p + 12)[0]
            n = 0 if mx == 0xFFFFFFFF else mx + 1
            if n > 4096:
                raise VagError("an .hd chunk %r with %d records" % (tag, n))
            recs = []
            for k in range(n):
                o = struct.unpack_from("<I", hd, p + 16 + 4 * k)[0]
                if o == 0xFFFFFFFF:
                    recs.append(None)
                    continue
                ln = _rec_len(tag, hd, p + o)
                recs.append(bytes(hd[p + o:p + o + ln]))
            out["recs"][tag] = recs
        p += size
    if p != len(hd) or b"daeH" not in out["raw"]:
        raise VagError("not an .hd the Studio can rebuild")
    return out


def hd_build(h, bd_size):
    """hd_parse's dict (records changed or added) -> `.hd` bytes, the Head's sizes and chunk offsets set."""
    parts, at = [], {}
    pos = 0
    for tag in h["order"]:
        if tag in h["raw"]:
            c = bytearray(h["raw"][tag])
        else:
            recs = h["recs"][tag]
            c = bytearray(b"IECS" + tag + bytes(8))
            struct.pack_into("<I", c, 12, (len(recs) - 1) & 0xFFFFFFFF)
            o = 16 + 4 * len(recs)
            table, body = bytearray(), bytearray()
            for r in recs:
                if r is None:
                    table += b"\xff\xff\xff\xff"
                else:
                    table += struct.pack("<I", o + len(body))
                    body += r
            c += table + body
            c += b"\xff" * (-len(c) % 16)
            struct.pack_into("<I", c, 8, len(c))
        at[tag] = pos
        parts.append(c)
        pos += len(c)
    hi = h["order"].index(b"daeH")
    head = parts[hi]
    struct.pack_into("<II", head, 12, pos, bd_size)
    for k, tag in enumerate((b"gorP", b"tesS", b"lpmS", b"igaV")):
        if tag in at:
            struct.pack_into("<I", head, 20 + 4 * k, at[tag])
    return b"".join(bytes(x) for x in parts)


def wave_body(samples):
    """A sound as the banks lay one out: a zero block, the SPU-ADPCM (END on its last block), a terminator block."""
    return bytes(BLOCK) + encode(samples) + _TERM_BLOCK


def hd_keys(hd):
    """Every key any program of an `.hd` plays."""
    return {k for (_p, k) in key_sets(hd)}


def add_sound(bd, hd, samples, rate, key, prog=0):
    """A new sound in a PS2 bank -> (new .bd, new .hd, wave index): its wave on the .bd's end, a Vagi record (offset,
    rate), a Smpl (base note = key), a Sset of that one sample and a split of program `prog` at `key` (low = high)."""
    if not 0 < int(key) < 128:
        raise VagError("a key is 1 to 127")
    if not 1000 <= int(rate) <= 48000:
        raise VagError("a PS2 sound plays at 1000 to 48000 Hz")
    h = hd_parse(hd)
    for tag in (b"igaV", b"lpmS", b"tesS", b"gorP"):
        if tag not in h["recs"]:
            raise VagError("the bank's .hd has no %s chunk" % tag[::-1].decode())
    bd = bytes(bd) + bytes(-len(bd) % BLOCK)
    vagi, smpl, sset, progs = (h["recs"][t] for t in (b"igaV", b"lpmS", b"tesS", b"gorP"))
    last = next((r for r in reversed(vagi) if r), None)
    wave = len(vagi)
    vagi.append(struct.pack("<IH", len(bd), int(rate)) + (last[6:8] if last else b"\x00\xff"))
    s = bytearray(_SMPL_T)
    struct.pack_into("<H", s, 0, wave)
    s[11] = int(key)
    smpl.append(bytes(s))
    sset.append(b"\x00\x01\x7f\x01" + struct.pack("<H", len(smpl) - 1))
    while len(progs) <= prog:
        progs.append(None)
    p = bytearray(progs[prog] or _PROG_T[:4] + b"\x00" + _PROG_T[5:])
    off, n, size = struct.unpack_from("<I", p, 0)[0], p[4], p[5] or 20
    sp = bytearray(_SPLIT_T)
    struct.pack_into("<H", sp, 0, len(sset) - 1)
    sp[2] = sp[4] = sp[5] = int(key)
    sp = bytes(sp[:size]) + bytes(max(0, size - len(sp)))
    p = p[:off + n * size] + sp
    p[4], p[5] = n + 1, size
    progs[prog] = bytes(p)
    new_bd = bd + wave_body(samples)
    return new_bd, hd_build(h, len(new_bd)), wave


def blank_bank():
    """A bank of no sounds of its own -> (.bd, .hd): one short silence at key 0 (a bank is never empty: the game
    loads its waves into sound memory, and no list row plays key 0)."""
    head = bytearray(b"IECSdaeH" + struct.pack("<I", 0x40) + bytes(20) + b"\xff" * 32)
    h = {"order": [b"sreV", b"daeH", b"igaV", b"lpmS", b"tesS", b"gorP"],
         "raw": {b"sreV": _VERS, b"daeH": bytes(head)},
         "recs": {b"igaV": [], b"lpmS": [], b"tesS": [], b"gorP": []}}
    bd = bytes(BLOCK) + bytes([0, FLAG_END]) + bytes(14) + _TERM_BLOCK
    h["recs"][b"igaV"].append(struct.pack("<IH", 0, 22050) + b"\x00\xff")
    s = bytearray(_SMPL_T)
    s[11] = 0
    h["recs"][b"lpmS"].append(bytes(s))
    h["recs"][b"tesS"].append(b"\x00\x01\x7f\x01\x00\x00")
    sp = bytearray(_SPLIT_T)
    sp[2] = sp[4] = sp[5] = 0
    p = bytearray(_PROG_T)
    p[4] = 1
    h["recs"][b"gorP"].append(bytes(p) + bytes(sp))
    return bd, hd_build(h, len(bd))


def remove_key(bd, hd, key, prog=0):
    """A sound added with add_sound taken out of a PS2 bank -> (new .bd, new .hd, info): the split of program `prog`
    at exactly `key` (low = high = key), and its sample set, samples and wave when nothing else of the bank uses them
    (the wave's bytes cut out of the .bd, the waves after it moved up). Every OTHER key plays what it played before;
    the sets / samples / waves after a removed one are renumbered inside the .hd (only the .hd numbers them: the game's
    lists play a program and a key, never a wave's number). (2026-12-24, the user: "Add the option to delete sounds")"""
    key, prog = int(key), int(prog)
    h = hd_parse(hd)
    for tag in (b"igaV", b"lpmS", b"tesS", b"gorP"):
        if tag not in h["recs"]:
            raise VagError("the bank's .hd has no %s chunk" % tag[::-1].decode())
    vagi, smpl, sset, progs = (h["recs"][t] for t in (b"igaV", b"lpmS", b"tesS", b"gorP"))
    if not 0 <= prog < len(progs) or progs[prog] is None:
        raise VagError("the bank has no program %d" % prog)

    def splits_of(p):
        off, n, size = struct.unpack_from("<I", p, 0)[0], p[4], p[5]
        return off, n, size, [off + i * size for i in range(n)] if size else []

    p = bytearray(progs[prog])
    off, n, size, at = splits_of(p)
    hit = [q for q in at if p[q + 2] == key and p[q + 4] == key]
    if not hit:
        raise VagError("the bank has no sound of its own at key %d" % key)
    q = hit[-1]
    gone_set = struct.unpack_from("<H", p, q)[0]
    p = p[:q] + p[q + size:]
    p[4] = n - 1
    progs[prog] = bytes(p)
    info = dict(set=None, samples=[], wave=None, bytes=0)

    def set_refs():
        out = []
        for pi, pr in enumerate(progs):
            if pr is None:
                continue
            _o, _n, _s, qs = splits_of(pr)
            out += [struct.unpack_from("<H", pr, x)[0] for x in qs]
        return out

    if gone_set < len(sset) and gone_set not in set_refs() and sset[gone_set] is not None:
        rec = sset[gone_set]
        members = [struct.unpack_from("<H", rec, 4 + 2 * j)[0] for j in range(rec[3])]
        sset.pop(gone_set)
        info["set"] = gone_set
        for pi, pr in enumerate(progs):                 # the sets after it: one number lower
            if pr is None:
                continue
            pr = bytearray(pr)
            for x in splits_of(pr)[3]:
                v = struct.unpack_from("<H", pr, x)[0]
                if v > gone_set:
                    struct.pack_into("<H", pr, x, v - 1)
            progs[pi] = bytes(pr)
        for m in sorted(set(members), reverse=True):
            still = any(r is not None and m in [struct.unpack_from("<H", r, 4 + 2 * j)[0] for j in range(r[3])]
                        for r in sset)
            if still or not m < len(smpl) or smpl[m] is None:
                continue
            wave = struct.unpack_from("<H", smpl[m], 0)[0]
            smpl.pop(m)
            info["samples"].append(m)
            for si, r in enumerate(sset):               # the samples after it: one number lower
                if r is None:
                    continue
                r = bytearray(r)
                for j in range(r[3]):
                    v = struct.unpack_from("<H", r, 4 + 2 * j)[0]
                    if v > m:
                        struct.pack_into("<H", r, 4 + 2 * j, v - 1)
                sset[si] = bytes(r)
            if any(r is not None and struct.unpack_from("<H", r, 0)[0] == wave for r in smpl) \
                    or not wave < len(vagi) or vagi[wave] is None:
                continue
            o = struct.unpack_from("<I", vagi[wave], 0)[0]
            vagi.pop(wave)
            info["wave"] = wave
            for si, r in enumerate(smpl):               # the waves after it: one number lower
                if r is not None and struct.unpack_from("<H", r, 0)[0] > wave:
                    r = bytearray(r)
                    struct.pack_into("<H", r, 0, struct.unpack_from("<H", r, 0)[0] - 1)
                    smpl[si] = bytes(r)
            offs = [struct.unpack_from("<I", r, 0)[0] for r in vagi if r is not None]
            end = min([x for x in offs if x > o] or [len(bd)])
            if o in offs or o >= len(bd) or (end - o) % BLOCK:
                continue                                # its bytes are another wave's too: they stay
            bd = bytes(bd[:o]) + bytes(bd[end:])
            ln = end - o
            info["bytes"] += ln
            for vi, r in enumerate(vagi):               # the waves after it start that much sooner
                if r is not None and struct.unpack_from("<I", r, 0)[0] > o:
                    r = bytearray(r)
                    struct.pack_into("<I", r, 0, struct.unpack_from("<I", r, 0)[0] - ln)
                    vagi[vi] = bytes(r)
    if not vagi:
        raise VagError("the bank would have no wave left")
    return bytes(bd), hd_build(h, len(bd)), info
