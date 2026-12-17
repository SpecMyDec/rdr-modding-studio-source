"""More lines under the load screen character's name, on the PS2 (part of the "loadhold" code mod; 2026-12-09).

How the game draws the name (SLUS_205.00, read from the code 2026-12-09): the load show's draw (0x00222240) copies
CharacterDisplayName (the run-time object's +0x7AC: the parsed .lsh is kept from +0x6B0, so the file's +0xFC) with
sprintf "%s", turns "_" into spaces, widens it to 16-bit characters (32 at most) and calls the text drawer
0x0017A078(a0 font, a1 text, a2 options -- its colour at +0x38 --, a3 0, t0 0, f12 x, f13 y, f14 / f15 scale) at
0x002223B8, with the position (+0x7CC / +0x7D0), scale (+0x7D4) and colour / fade of the name's fields.

This mod adds fields to the .lsh reader (registered by the loadhold cave's wrapper of the parser's first field,
emptied before each parse): CharacterDisplayLine1..8 (text, 31 characters, "_" for spaces like the name) and two
numbers, CharacterDisplayLineGap (the distance from one line to the next, in the name's position units; 0 = 16 x the
name's scale) and CharacterDisplayLineScale (a line's size against the name's; 0 = the same). The draw call at
0x002223B8 goes to this cave: the name, then each line that has text, one gap lower each time, with the same font,
options (colour, fade) and x.
"""
from __future__ import annotations

import struct

from . import codemods as C

# free in the 0x000F0000 block (nothing else uses 0x000F0000-0x000F1FFF; research F2000-, alttex F6000-, ...)
CAVE = 0x000F0000
DATA = 0x000F0600                 # +0 gap (float), +4 scale (float), +16 8 lines x 32, +272 the 16-bit buffer (64)
NAMES = 0x000F0800                # the field names (8 x 24 + 2 x 28)
CAVE_END = 0x000F0A00
NLINES = 8
LINE_KEYS = ["CharacterDisplayLine%d" % (k + 1) for k in range(NLINES)]
GAP_KEY = "CharacterDisplayLineGap"
SCALE_KEY = "CharacterDisplayLineScale"
FIELD_REG = 0x00100888
TEXT_DRAW = 0x0017A078
DRAW_SITE = 0x002223B8            # jal TEXT_DRAW: the character's name on the load screen
VANILLA = {DRAW_SITE: C._jal_word(TEXT_DRAW)}
FLOAT_TYPE = 6


def _sh(a, rt, off, base, c=""):
    a.raw((41 << 26) | (C._r(base) << 21) | (C._r(rt) << 16) | (off & 0xFFFF), c or "sh %s, %d(%s)" % (rt, off, base))


def _names():
    """(address, key) of every field name in NAMES."""
    out, at = [], NAMES
    for key in LINE_KEYS + [GAP_KEY, SCALE_KEY]:
        out.append((at, key))
        at += (len(key) + 1 + 3) & ~3
    return out


def build(img):
    """-> (words, hooks, register_at): register_at is the routine the loadhold parser wrapper calls (a0 = the reader)."""
    if img is not None:
        for at, w in VANILLA.items():
            if img.word(at) != w:
                raise ValueError("0x%08X is not the vanilla load show code -- not the vanilla executable?" % at)
    names = dict((k, a) for a, k in _names())
    # ---- the fields, registered (and emptied) once per .lsh parse; a0 = the reader
    r = C.Asm(CAVE)
    r.addiu("sp", "sp", -32)
    r.sd("ra", 0, "sp")
    r.sd("s0", 8, "sp")
    r.sd("s1", 16, "sp")
    r.addu("s0", "a0", "zero", "the reader")
    r.la("t2", DATA)
    r.sw("zero", 0, "t2", "gap = 0 until this file says otherwise")
    r.sw("zero", 4, "t2", "scale = 0")
    for k in range(NLINES):
        r.sb("zero", 16 + 32 * k, "t2", "line %d empty" % (k + 1))
    for k, key in enumerate(LINE_KEYS):
        r.addu("a0", "s0", "zero")
        r.addu("a1", "zero", "zero", "a string field")
        r.la("a2", names[key], '"%s"' % key)
        r.la("a3", DATA + 16 + 32 * k)
        r.addiu("t0", "zero", 1)
        r.jal(FIELD_REG)
        r.addu("t1", "zero", "zero", "flags 0 (delay slot)")
        r.addiu("t3", "zero", 32)
        _sh(r, "t3", 6, "v0", "32 characters at most")
    for off, key in ((0, GAP_KEY), (4, SCALE_KEY)):
        r.addu("a0", "s0", "zero")
        r.addiu("a1", "zero", FLOAT_TYPE, "a float field")
        r.la("a2", names[key], '"%s"' % key)
        r.la("a3", DATA + off)
        r.addiu("t0", "zero", 1)
        r.jal(FIELD_REG)
        r.addu("t1", "zero", "zero", "flags 0 (delay slot)")
    r.ld("s1", 16, "sp")
    r.ld("s0", 8, "sp")
    r.ld("ra", 0, "sp")
    r.jr("ra")
    r.addiu("sp", "sp", 32)
    code = r.assemble()

    # ---- the name's draw, then the lines
    draw_at = (code[-1][0] + 4 + 15) & ~15
    d = C.Asm(draw_at)
    d.addiu("sp", "sp", -96)
    d.sd("ra", 0, "sp")
    for n, reg in enumerate(("s0", "s1", "s2", "s3", "s4")):
        d.sd(reg, 8 + 8 * n, "sp")
    d.addu("s1", "a0", "zero", "the font")
    d.addu("s2", "a2", "zero", "the options (colour, fade)")
    d.swc1("f12", 48, "sp", "x")
    d.swc1("f13", 52, "sp", "y")
    d.swc1("f14", 56, "sp", "scale x")
    d.swc1("f15", 60, "sp", "scale y")
    d.swc1("f20", 64, "sp", "f20 kept for the caller")
    d.jal(TEXT_DRAW, "the name, as the game draws it")
    d.nop()
    d.la("s0", DATA)
    d.addu("s3", "zero", "zero", "line index")
    d.lwc1("f20", 52, "sp", "y of the line above (f20 saved above)")
    d.label("next")
    d.addiu("t9", "zero", NLINES)
    d.beq("s3", "t9", "done")
    d.nop()
    # s4 = the line's text
    d.addiu("s4", "s0", 16)
    d.addu("t9", "s3", "zero")
    d.label("off")
    d.beq("t9", "zero", "have")
    d.nop()
    d.addiu("s4", "s4", 32)
    d.beq("zero", "zero", "off")
    d.addiu("t9", "t9", -1)
    d.label("have")
    d.lbu("t0", 0, "s4", "empty line?")
    d.beq("t0", "zero", "skip")
    d.nop()
    # widen to 16-bit, "_" -> " "
    d.la("t1", DATA + 272, "the 16-bit buffer")
    d.addu("t2", "s4", "zero")
    d.addiu("t5", "zero", 31)
    d.label("wide")
    d.lbu("t3", 0, "t2")
    d.addiu("t4", "zero", 0x5F)
    d.bne("t3", "t4", "keep")
    d.nop()
    d.addiu("t3", "zero", 0x20)
    d.label("keep")
    _sh(d, "t3", 0, "t1")
    d.beq("t3", "zero", "wide_end")
    d.addiu("t2", "t2", 1)
    d.addiu("t1", "t1", 2)
    d.addiu("t5", "t5", -1)
    d.bne("t5", "zero", "wide")
    d.nop()
    _sh(d, "zero", 0, "t1", "31 characters: ended")
    d.label("wide_end")
    # y += gap (0: 16 x the name's scale); scale x / y x line scale (0: 1)
    d.lwc1("f0", 0, "s0", "the gap")
    d.lw("t6", 0, "s0", "(its bits: 0.0 = none)")
    d.bne("t6", "zero", "gap_own")
    d.nop()
    d.lwc1("f0", 60, "sp", "the name's scale y")
    d.li_s("f1", 16.0)
    d.mul_s("f0", "f0", "f1", "16 x the name's scale")
    d.label("gap_own")
    d.add_s("f20", "f20", "f0", "one line lower")
    d.lwc1("f2", 4, "s0", "the line scale")
    d.lw("t6", 4, "s0", "(its bits: 0.0 = none)")
    d.bne("t6", "zero", "scale_own")
    d.nop()
    d.li_s("f2", 1.0)
    d.label("scale_own")
    d.lwc1("f14", 56, "sp")
    d.mul_s("f14", "f14", "f2")
    d.lwc1("f15", 60, "sp")
    d.mul_s("f15", "f15", "f2")
    d.lwc1("f12", 48, "sp", "x: the name's")
    d.mov_s("f13", "f20")
    d.addu("a0", "s1", "zero")
    d.la("a1", DATA + 272)
    d.addu("a2", "s2", "zero")
    d.addu("a3", "zero", "zero")
    d.jal(TEXT_DRAW, "the line")
    d.addu("t0", "zero", "zero")
    d.label("skip")
    d.beq("zero", "zero", "next")
    d.addiu("s3", "s3", 1)
    d.label("done")
    d.lwc1("f20", 64, "sp")
    for n, reg in enumerate(("s0", "s1", "s2", "s3", "s4")):
        d.ld(reg, 8 + 8 * n, "sp")
    d.ld("ra", 0, "sp")
    d.jr("ra")
    d.addiu("sp", "sp", 96)
    code2 = d.assemble()
    words = code + code2
    if words[-1][0] + 4 > DATA:
        raise ValueError("the load screen lines cave is too big (%#x)" % (words[-1][0] + 4))
    words += [(DATA + k, 0, "gap / scale / lines") for k in range(0, 272, 4)]
    words += [(DATA + 272 + k, 0, "16-bit buffer") for k in range(0, 64, 4)]
    for at, key in _names():
        b = key.encode("ascii") + b"\0"
        b += b"\0" * ((-len(b)) % 4)
        words += [(at + i, struct.unpack_from("<I", b, i)[0], '"%s"' % key) for i in range(0, len(b), 4)]
    if words[-1][0] + 4 > CAVE_END:
        raise ValueError("the load screen line names do not fit")
    hooks = [(DRAW_SITE, C._jal_word(draw_at), "jal: the name, then the lines under it")]
    return words, hooks, CAVE
