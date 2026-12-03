"""An animation made for one skeleton, played on another (Level > Load screen's poses on another character).

A clip's channels are POSITIONAL (anim.py: 0-2 the root's translation, then three rotations per bone, in the
skeleton's bone order); nothing in the file names a bone. The male skeletons share one bone order (red, the 53-bone
one Red's clips are made on, and the 52-bone mrd / jck / dgo / bfs are the same list), so their clips swap freely.
Annie (ani, 60 bones) and Shadow Wolf (ttk, 56) have hair bones early in the list: from bone 5 on every channel lands
on the wrong bone, which is the broken look.

retarget() rebuilds a clip for another skeleton BY BONE NAME: each target bone takes the source bone of its name's
three rotations; a bone the source does not have (hair, a coat tail) takes its rotation from the target character's
own clip (its first key, held: hair hangs as it does on that character); the root's height is moved by the two
skeletons' root offsets, so the feet stay on the ground. The skeletons carry no rest rotations (a bone is an offset
only), so a rotation means the same on both. Frames, key count and the flags (loop, half rate) are the source's, so
the timing is unchanged. Written as cm2 (the codec 3,771 of the disc's clips use), read back to check.
"""
from __future__ import annotations

import math
import struct

from . import anim as _cm2, animcmp as _cmp, animraw as _raw


def decode(data):
    """-> (frames, keys, flags byte, the four bytes at 0x0C, [[channel values] per key])."""
    magic = data[:4]
    if magic == b'cm2\0':
        a = _cm2.parse(data)
    elif magic == b'cmp\0':
        a = _cmp.parse(data)
    elif _raw.looks_raw(data):
        a = _raw.parse(data)
    else:
        raise ValueError('not an animation this can read')
    rows = [list(a.at_key(k)) for k in range(a.keys)]
    return a.frames, a.keys, data[0x10], data[0x0C:0x10], rows


def encode_cm2(frames, flags, word_0c, rows):
    """cm2 bytes for these keys (rows: one list of channel values per key; the key count must be what the flags
    say for `frames`: frames, or frames // 2 + 1 at half rate)."""
    keys = len(rows)
    chans = len(rows[0])
    if any(len(r) != chans for r in rows):
        raise ValueError('every key needs the same channels')
    want = frames // 2 + 1 if flags & 0x08 else frames
    if keys != want:
        raise ValueError('%d keys for %d frames (half rate %s): the game expects %d' % (keys, frames,
                                                                                     bool(flags & 8), want))
    cols = [[r[c] for r in rows] for c in range(chans)]

    def scale(group):
        m = max((abs(v) for c in group for v in c), default=0.0)
        return 32767.0 / m if m > 0 else 1000.0

    sa = scale(cols[:3])
    sb = scale(cols[3:]) if chans > 3 else 32768.0 / math.pi

    def q(v, s):
        return max(-32768, min(32767, int(round(v * s))))

    animated = []
    for c, col in enumerate(cols):
        s = sa if c < 3 else sb
        qs = [q(v, s) for v in col]
        animated.append(min(qs) != max(qs))
    mask = bytearray((chans + 7) // 8)
    for c, on in enumerate(animated):
        if on:
            mask[c >> 3] |= 1 << (c & 7)
    out = bytearray(b'cm2\0')
    out += struct.pack('<II', frames, chans)
    out += bytes(word_0c[:4]).ljust(4, b'\0')
    out += bytes([flags & 0xFF])
    n = sum(animated)
    out += struct.pack('<I', n)
    out += mask
    for c, col in enumerate(cols):
        if not animated[c]:
            out += struct.pack('<h', q(col[0], sa if c < 3 else sb))
    live = [c for c in range(chans) if animated[c]]
    for k in range(keys):
        for c in live:
            out += struct.pack('<h', q(cols[c][k], sa if c < 3 else sb))
    out += struct.pack('<ff', sa, sb)
    return bytes(out)


def bone_names(skel_data):
    from . import skeleton as _sk
    return [b.name for b in _sk.parse(skel_data)[2]]


def root_height(skel_data):
    from . import skeleton as _sk
    b = _sk.parse(skel_data)[2]
    return float(b[0].offset[1]) if b else 0.0


def fits(src_names, dst_names):
    """True when a clip made for src plays right on dst as it is (the same bone at every position both have)."""
    n = min(len(src_names), len(dst_names))
    return all(src_names[i] == dst_names[i] for i in range(n))


def retarget(src_data, src_names, dst_names, ref_data=None, root_dy=0.0):
    """src_data (a clip for the skeleton src_names) rebuilt for dst_names. ref_data: a clip of the target's own
    (its bones the source lacks take their rotation from it). -> cm2 bytes."""
    frames, keys, flags, w0c, rows = decode(src_data)
    if len(rows[0]) != 3 + 3 * len(src_names):
        raise ValueError('the clip has %d channels, its skeleton %d bones' % (len(rows[0]), len(src_names)))
    ref = None
    if ref_data:
        _f, _k, _fl, _w, rr = decode(ref_data)
        if rr and len(rr[0]) == 3 + 3 * len(dst_names):
            ref = rr[0]
    at = {n: i for i, n in enumerate(src_names)}
    out_rows = []
    for r in rows:
        row = [r[0], r[1] + root_dy, r[2]]
        for j, name in enumerate(dst_names):
            i = at.get(name)
            if i is not None:
                row += r[3 + 3 * i:6 + 3 * i]
            elif ref is not None:
                row += ref[3 + 3 * j:6 + 3 * j]
            else:
                row += [0.0, 0.0, 0.0]
        out_rows.append(row)
    data = encode_cm2(frames, flags, w0c, out_rows)
    # read back: every sample within one quantisation step of what was meant
    _f, _k, _fl, _w, back = decode(data)
    worst = max(abs(a - b) for ra, rb in zip(back, out_rows) for a, b in zip(ra, rb))
    if worst > 0.01:
        raise ValueError('the rebuilt clip does not read back (off by %g)' % worst)
    return data
