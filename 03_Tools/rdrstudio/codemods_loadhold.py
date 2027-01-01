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
#                                   +32 "KeepCharacter", +48 its value (32), +80 the kept model's destination (64)
CAVE_END = 0x000F9000

FIELD_REG = 0x00100888            # cdecl-ish (a0 reader, a1 type, a2 name, a3 dest, t0 count, t1 flags)
LOAD_DONE = 0x00199928            # (job) -> 1 when the load has finished
PARSE_SITE = 0x002268B4           # the parser's first field (CoolScreenTime): jal FIELD_REG
SKIP_SITE = 0x00220324            # "already loaded? then no show": jal LOAD_DONE
LOOP_SITE = 0x00221EB0            # the show's loop test: jal LOAD_DONE
LODS_LOAD = 0x0021C2F8            # the load show's character model ("<name>_lods" loaded and registered)
MODEL_INST = 0x0021CE60           # the load show's model built from it
LODS_SITE = 0x00224AAC            # jal MODEL_INST, just after the load show loaded its own character's model
KEEP_KEY = "KeepCharacter"        # the level's own load screen character, when another one is picked
FACE_UPDATE = 0x00185E60          # a character's face update (a0 its face, a1 its type's face block)
FACE_SITE = 0x00185324            # the one call of it, per character per frame: jal FACE_UPDATE
VANILLA = {PARSE_SITE: C._jal_word(FIELD_REG), SKIP_SITE: C._jal_word(LOAD_DONE), LOOP_SITE: C._jal_word(LOAD_DONE),
           FACE_SITE: C._jal_word(FACE_UPDATE), LODS_SITE: C._jal_word(MODEL_INST)}
FLOAT_TYPE = 6                    # the parser's float field type (CoolScreenTime, HoldTime[n], the fades)
KEY = "MinLoadTime"


def _slt(a, rd, rs, rt, c=""):
    a._rr(42, rd, rs, rt, c=c)


def build(img):
    if img is not None:
        for at, w in VANILLA.items():
            if img.word(at) != w:
                raise ValueError("0x%08X is not the vanilla load show code -- not the vanilla executable?" % at)
    # more lines under the character's name (codemods_loadlines, 2026-12-09): its fields are registered from here too
    from . import codemods_loadlines as LL
    ll_words, ll_hooks, ll_reg = LL.build(img)
    # more characters and props on the load screen (codemods_loadextras, 2026-12-18): C at 0x000A0000
    from . import codemods_loadextras as LX
    lx_words, lx_hooks = LX.build(img)
    reg = C.Asm(CAVE)
    # the parser's first field registration, wrapped: MinLoadTime registered (and reset) first, then the original
    reg.addiu("sp", "sp", -64)
    for k, r in enumerate(("ra", "a0", "a1", "a2", "a3", "t0", "t1")):
        reg.sd(r, 8 * k, "sp")
    reg.jal(ll_reg, "the name's extra lines: CharacterDisplayLine1..8, ...LineGap, ...LineScale (a0 = the reader)")
    reg.nop()
    reg.ld("a0", 8, "sp", "the reader again")
    reg.jal(LX.register_entry(), "more characters and props: Extra1..4, Prop1..8 (codemods_loadextras)")
    reg.nop()
    reg.ld("a0", 8, "sp", "the reader again")
    reg.la("t2", DATA, "the hold's data")
    reg.sw("zero", 0, "t2", "MinLoadTime = 0 until this file says otherwise")
    reg.sw("zero", 8, "t2", "no 'loaded' kept")
    reg.addiu("a1", "zero", FLOAT_TYPE, "a float field")
    reg.la("a2", DATA + 16, '"MinLoadTime"')
    reg.la("a3", DATA, "-> the hold's seconds")
    reg.addiu("t0", "zero", 1, "one value")
    reg.jal(FIELD_REG)
    reg.addu("t1", "zero", "zero", "flags 0 (delay slot)")
    # KeepCharacter: a string field (type 0, 32 characters), empty until this file says otherwise
    reg.la("t2", DATA)
    reg.sb("zero", 48, "t2", "KeepCharacter = '' until this file says otherwise")
    reg.ld("a0", 8, "sp", "the reader")
    reg.addu("a1", "zero", "zero", "a string field")
    reg.la("a2", DATA + 32, '"KeepCharacter"')
    reg.la("a3", DATA + 48, "-> its value")
    reg.addiu("t0", "zero", 1)
    reg.jal(FIELD_REG)
    reg.addu("t1", "zero", "zero", "flags 0 (delay slot)")
    reg.addiu("t3", "zero", 32)
    reg.raw((41 << 26) | (C._r("v0") << 21) | (C._r("t3") << 16) | 6, "sh t3, 6(v0): 32 characters at most")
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
    kname = KEEP_KEY.encode("ascii") + b"\0"
    kname += b"\0" * ((-len(kname)) % 4)
    words += [(DATA + 32 + i, struct.unpack_from("<I", kname, i)[0], '"KeepCharacter"') for i in range(0, len(kname), 4)]
    words += [(DATA + 48 + i, 0, "KeepCharacter's value") for i in range(0, 32, 4)]
    words += [(DATA + 80 + i, 0, "the kept model") for i in range(0, 64, 4)]
    test_at = d.labels["hold_test"]
    # A character's face update (0x00185324 jal 0x00185E60, a1 = its type's face block at +0xC0: {face model, morph
    # set}): skipped when either is missing. After a load screen whose character the level does not otherwise have, a
    # type's block was left without its morph set; the update read through null -- the Xbox closed, the PS2 drew
    # garbage near the world's origin (2026-12-02, perfnew with gbw). The same guard is in the Xbox recomp
    # (load_hold.cpp FaceBlockGuard).
    face_at = (code2[-1][0] + 4 + 15) & ~15
    f = C.Asm(face_at)
    f.lw("t0", 0, "a1", "the face model")
    f.beq("t0", "zero", "face_skip")
    f.nop()
    f.lw("t0", 4, "a1", "the morph set")
    f.beq("t0", "zero", "face_skip")
    f.nop()
    f.j(FACE_UPDATE, "both there: the game's face update (returns to the caller)")
    f.nop()
    f.label("face_skip")
    f.jr("ra", "missing: no face update")
    f.nop()
    code3 = f.assemble()
    if code3[-1][0] + 4 > DATA:
        raise ValueError("the load screen time cave is too big")
    words += code3
    # The level's own load screen character, loaded as well when another is shown (KeepCharacter): a level's player gets
    # its face morphs (MPH0 "mrd" in mrd_lods) only through the load screen loading that character's model; with
    # another character there the player's face had none (Xbox closed, PS2 garbage near the origin, 2026-12-02). The
    # load show's own call (0x00224A90), with a frame laid out as its own, the destination in DATA+80.
    keep_at = (code3[-1][0] + 4 + 15) & ~15
    k = C.Asm(keep_at)
    k.addiu("sp", "sp", -0x1D0)
    k.sd("ra", 0x170, "sp")
    regs = ("a0", "a1", "a2", "a3", "t0", "t1", "t2", "t3")
    for n, r in enumerate(regs):
        k.sd(r, 0x178 + 8 * n, "sp", "the model build's arguments")
    k.la("t4", DATA)
    k.lbu("t5", 48, "t4", "KeepCharacter set?")
    k.beq("t5", "zero", "keep_out")
    k.nop()
    k.sw("zero", 356, "sp")
    k.sw("zero", 360, "sp")
    k.sb("zero", 112, "sp")
    k.la("t6", DATA + 80, "the kept model's destination")
    k.sw("zero", 40, "t6")
    k.sw("t6", 8, "sp", "arg 10")
    k.addiu("v1", "zero", -1)
    k.sw("v1", 32, "sp", "arg 13")
    k.addiu("v0", "sp", 112)
    k.sw("v0", 0, "sp", "arg 9")
    k.sw("zero", 16, "sp")
    k.sw("zero", 24, "sp")
    k.la("a0", DATA + 48, "the level's own character")
    k.addiu("a1", "sp", 64)
    k.addiu("a2", "sp", 352)
    k.addu("a3", "zero", "zero")
    k.addiu("t0", "sp", 80)
    k.addiu("t1", "sp", 356)
    k.addiu("t2", "sp", 360)
    k.jal(LODS_LOAD, "its model loaded and registered, as the load show's own")
    k.addiu("t3", "sp", 96, "(delay slot)")
    k.label("keep_out")
    for n, r in enumerate(regs):
        k.ld(r, 0x178 + 8 * n, "sp")
    k.ld("ra", 0x170, "sp")
    k.j(MODEL_INST, "the load show's own model build (returns to it)")
    k.addiu("sp", "sp", 0x1D0)
    code4 = k.assemble()
    if code4[-1][0] + 4 > DATA:
        raise ValueError("the load screen time cave is too big")
    words += code4
    hooks = [(PARSE_SITE, C._jal_word(CAVE), "jal: register MinLoadTime, then CoolScreenTime"),
             (SKIP_SITE, C._jal_word(start_at), "jal: the show's clock starts; loaded and held long enough?"),
             (LOOP_SITE, C._jal_word(test_at), "jal: loaded and held long enough?"),
             (FACE_SITE, C._jal_word(face_at), "jal: a face update only with a face model and morph set"),
             (LODS_SITE, C._jal_word(keep_at), "jal: the level's own character's model too, then the model build")]
    return words + ll_words + lx_words, hooks + ll_hooks + lx_hooks
