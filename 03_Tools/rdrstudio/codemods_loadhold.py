"""Load screen time on the PS2 (Script Hooks: "loadhold"; the Xbox's is the recomp's src/game/load_hold.cpp).

How the game does it (SLUS_205.00, read from the code 2026-12-01): a level's load screen is its "load show" (the
level archive's loadshow.lsh or lvl_<level>.lsh, LoadShowData: camera shots with HoldTime[0-4], the character's loop
and end animation, the fades). 0x002202A0 starts it: when the load is not finished yet (0x00199928(job), 1 = done, at
0x00220324) it runs 0x00221E50 -- frames (0x002223E8) until the same test says done -- then 0x00221ED8, the end
(holster animation, fade out). A load that finishes first skips the show; so a show ends the moment the level is in.

This mod gives each level a minimum: the level's .lsh may carry "MinLoadTime <seconds>" (written by the Studio's
Level > Load screen tab). The .lsh parser (0x00226860, a field list by name: 0x00100888(reader, type, name, dest,
count, flags)) is given one more float field, MinLoadTime -> this cave's data (0 before each parse: a file without
it holds nothing). Both "load finished?" tests answer no until the load is finished AND the show has run that long
(real seconds, the EE's clock), so a fast load still plays its show. The test is PollSema: it says "loaded" once,
so that answer is kept and given to the game when the time is up. 0 = the game's own behaviour.
"""
from __future__ import annotations

import struct

from . import codemods as C

# free in the 0x000F0000 block: alttex's data ends at 0x000F8047, unlocknew starts at 0x000F9000
CAVE = 0x000F8800
DATA = 0x000F8F00                 # +0 MinLoadTime (float s), +4 show time, +8 loaded kept, +12 last Count, +16 name
CAVE_END = 0x000F9000

FIELD_REG = 0x00100888            # cdecl-ish (a0 reader, a1 type, a2 name, a3 dest, t0 count, t1 flags)
LOAD_DONE = 0x00199928            # (job) -> 1 when the load has finished
PARSE_SITE = 0x002268B4           # the parser's first field (CoolScreenTime): jal FIELD_REG
SKIP_SITE = 0x00220324            # "already loaded? then no show": jal LOAD_DONE
LOOP_SITE = 0x00221EB0            # the show's loop test: jal LOAD_DONE
VANILLA = {PARSE_SITE: C._jal_word(FIELD_REG), SKIP_SITE: C._jal_word(LOAD_DONE), LOOP_SITE: C._jal_word(LOAD_DONE)}
FLOAT_TYPE = 6                    # the parser's float field type (CoolScreenTime, HoldTime[n], the fades)
KEY = "MinLoadTime"


def _slt(a, rd, rs, rt, c=""):
    a._rr(42, rd, rs, rt, c=c)


def build(img):
    if img is not None:
        for at, w in VANILLA.items():
            if img.word(at) != w:
                raise ValueError("0x%08X is not the vanilla load show code -- not the vanilla executable?" % at)
    reg = C.Asm(CAVE)
    # the parser's first field registration, wrapped: MinLoadTime registered (and reset) first, then the original
    reg.addiu("sp", "sp", -64)
    for k, r in enumerate(("ra", "a0", "a1", "a2", "a3", "t0", "t1")):
        reg.sd(r, 8 * k, "sp")
    reg.la("t2", DATA, "the hold's data")
    reg.sw("zero", 0, "t2", "MinLoadTime = 0 until this file says otherwise")
    reg.sw("zero", 8, "t2", "no 'loaded' kept")
    reg.addiu("a1", "zero", FLOAT_TYPE, "a float field")
    reg.la("a2", DATA + 16, '"MinLoadTime"')
    reg.la("a3", DATA, "-> the hold's seconds")
    reg.addiu("t0", "zero", 1, "one value")
    reg.jal(FIELD_REG)
    reg.addu("t1", "zero", "zero", "flags 0 (delay slot)")
    for k, r in enumerate(("ra", "a0", "a1", "a2", "a3", "t0", "t1")):
        reg.ld(r, 8 * k, "sp")
    reg.j(FIELD_REG, "the original registration (CoolScreenTime), returning to the parser")
    reg.addiu("sp", "sp", 64)
    code = reg.assemble()

    # the "load finished?" test (0x00199928 = PollSema(job): it says yes ONCE, taking the signal): a yes is kept
    # (+8) and answered once the show has run its time -- real time, the EE's Count (294.912 MHz) summed in units of
    # 1024 cycles (+4) from the show's start (the skip test, +12 the last Count)
    start_at = (CAVE + 4 * len(code) + 15) & ~15
    d = C.Asm(start_at)
    d.la("t0", DATA)
    d.raw(0x40000000 | (C._r("t1") << 16) | (9 << 11), "mfc0 t1, Count")
    d.sw("t1", 12, "t0", "the show starts: its clock from now")
    d.sw("zero", 4, "t0")
    d.sw("zero", 8, "t0", "no 'loaded' kept yet")
    d.label("hold_test")
    d.addiu("sp", "sp", -16)
    d.sd("ra", 0, "sp")
    d.la("t0", DATA)
    d.lw("t3", 8, "t0", "a 'loaded' kept already?")
    d.bne("t3", "zero", "hold_loaded")
    d.nop()
    d.jal(LOAD_DONE, "the game's own test (a0 = the load job, set in the caller's delay slot)")
    d.nop()
    d.la("t0", DATA)
    d.beq("v0", "zero", "hold_out", "still loading: the game's answer (0)")
    d.addiu("t3", "zero", 1)
    d.sw("t3", 8, "t0", "loaded: kept")
    d.label("hold_loaded")
    d.raw(0x40000000 | (C._r("t1") << 16) | (9 << 11), "mfc0 t1, Count")
    d.lw("t2", 12, "t0", "the last Count")
    d.sw("t1", 12, "t0")
    d.subu("t1", "t1", "t2", "cycles since (wraps fine)")
    d.srl("t1", "t1", 10)
    d.lw("t2", 4, "t0")
    d.addu("t1", "t1", "t2")
    d.sw("t1", 4, "t0", "the show's time, 1024-cycle units")
    d.lwc1("f0", 0, "t0", "MinLoadTime, seconds")
    d.li_s("f1", 294912000.0 / 1024)
    d.mul_s("f0", "f0", "f1", "-> 1024-cycle units")
    d.raw((17 << 26) | (16 << 21) | (0 << 11) | (0 << 6) | 36, "cvt.w.s f0, f0")
    d.raw((17 << 26) | (0 << 21) | (C._r("t2") << 16) | (0 << 11), "mfc1 t2, f0")
    _slt(d, "t3", "t1", "t2", "time < wanted")
    d.bne("t3", "zero", "hold_out", "loaded, but the show plays on (0)")
    d.addu("v0", "zero", "zero")
    d.sw("zero", 0, "t0", "this load's hold used: the next load holds only if its own file says so")
    d.sw("zero", 8, "t0")
    d.addiu("v0", "zero", 1, "the kept 'loaded' answered")
    d.label("hold_out")
    d.ld("ra", 0, "sp")
    d.jr("ra")
    d.addiu("sp", "sp", 16)
    code2 = d.assemble()
    if code2[-1][0] + 4 > DATA:
        raise ValueError("the load screen time cave is too big")
    words = code + code2
    name = KEY.encode("ascii") + b"\0"
    name += b"\0" * ((-len(name)) % 4)
    words += [(DATA + k, 0, n) for k, n in ((0, "MinLoadTime"), (4, "show time"), (8, "loaded kept"), (12, "last Count"))]
    words += [(DATA + 16 + k, struct.unpack_from("<I", name, k)[0], '"MinLoadTime"') for k in range(0, len(name), 4)]
    test_at = d.labels["hold_test"]
    hooks = [(PARSE_SITE, C._jal_word(CAVE), "jal: register MinLoadTime, then CoolScreenTime"),
             (SKIP_SITE, C._jal_word(start_at), "jal: the show's clock starts; loaded and held long enough?"),
             (LOOP_SITE, C._jal_word(test_at), "jal: loaded and held long enough?")]
    return words, hooks
