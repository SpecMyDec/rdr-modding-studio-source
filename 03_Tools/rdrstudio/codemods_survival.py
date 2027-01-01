"""Showdown Survival on the PS2 (feature "survival"; 2026-12-18): the Xbox recomp's src/game/survival.cpp.

The director, the options page's rows, solo play, one team, Survival money, the store's prices and unlock rounds, Keep
Inventory and the round panel are C (03_Tools/ps2code/survival: survival.c, built by build.py into
codemods_survival_blob.py, linked at 0x000C0000). This module puts that code in, the Studio's table of modes and rules
(survival.ps2_config, at 0x000E0000) and the hooks: each one saves every register (128-bit, HI/LO, f0-f19), calls a
C function with the registers it needs, and carries the answer back (through RESULT).

  0x22A028  the level loader's roster byte               sv_roster(sp): roster on + the mode's roster number
  0x1274A0  the options page's rows (page, mode)         sv_rows: replaced (the base's rows, Keep Inventory)
  0x127630  the options page's Accept                    sv_accept: Keep Inventory's choice kept
  0x3582C8  a kill's Showdown stats (killer, victim)     sv_kill: horde kills skipped (they crashed the Xbox), rewards
  0x1336A0  the select screen's ready / teams test       sv_ready: one player is enough (and Survival), one team legal
  0x36F148  a player's money set (vt+0x170)              sv_money_set: in Survival lowered only by the store
  0x35B768, 0x35BDAC  the HUD's money set to the story's sv_hud_money: the HUD keeps its own (respawns)
  0x3FED80  the store row's price                        sv_price: the mode's price / rebuy price
  0x3FEBE8  the store's next row                         sv_row_hidden: rows of a later round left out
  0x15FEA8  the HUD drawn (after its own)                sv_frame: player 1's HUD runs the director + the round panel
  0x27AA68  a character type's sound set read (.swt)     sv_sound_set: in Survival the horde types share one (sound
                                                         memory: two players + five horde banks did not fit)
  0x354914  a Showdown player made (slot, team)          sv_look: in Survival the team colour picks the look
  0x276D18  damage about to be done (to, by, zone)       sv_hit: the horde does not hurt its own, nobody the shopkeeper,
                                                         the players not each other; Double Tap doubles it (f12)
  0x22EB48  the respawn loop at a dead player (s0)       sv_respawn: a player out of lives stays down, no prompt
Memory: 0x000BC000-0x000C0000 the hooks, 0x000C0000.. the C, 0x000E0000-0x000F0000 the table (0x000F0000.. the other mods').
"""
from __future__ import annotations

import base64
import struct

from . import codemods as C

CAVE, CAVE_END = 0x000BC000, 0x000BFFF0
RESULT = 0x000BFFF0
CONFIG, CONFIG_END = 0x000E0000, 0x000F0000   # (64 KB since 2026-12-24: 0xE8000.. was free in PCSX2, a match running)
FRAME = 0x220                                  # 28 registers x 16, HI / LO, f0-f19
SAVE = ["at", "v0", "v1", "a0", "a1", "a2", "a3", "t0", "t1", "t2", "t3", "t4", "t5", "t6", "t7", "s0", "s1", "s2",
        "s3", "s4", "s5", "s6", "s7", "t8", "t9", "gp", "fp", "ra"]
HILO, FREGS = 0x1C0, 0x1D0

ROSTER, ROWS, ACCEPT, KILL, READY = 0x0022A028, 0x001274A0, 0x00127630, 0x003582C8, 0x001336A0
MONEY, HUD_NEW, HUD_RESPAWN, PRICE, ROW, FRAME_SITE = (0x0036F148, 0x0035B768, 0x0035BDAC, 0x003FED80, 0x003FEBE8,
                                                       0x0015FEA8)
HUD_MONEY_FN, ROW_FN, HUD_DRAW_FN = 0x001656D0, 0x00183910, 0x00163688
SOUND_SET = 0x0027AA68
LOOK = 0x00354914
HIT = 0x00276D18
RESPAWN, RESPAWN_NEXT = 0x0022EB48, 0x0022ED38
SLOTS = 0x0023D580                     # lui v1,0x7a / addiu v0,zero,6: Showdown's AI character slots
HUD_PARTS = {0x0015FE5C: 0x001741B8, 0x0015FE7C: 0x0016C7A0,      # health (and money), ammo
             0x0015FC94: 0x001706D8, 0x0015FCDC: 0x0016AD20,      # the arrows to enemies
             0x0015E6D0: 0x00162568, 0x0015FE44: 0x00160720}      # the money
FIRE_CLIP_FN = 0x001F4FE8              # a character's fire clip played (a0 its aim controller, f12 the speed)
FIRE_SITES = (0x001F1B78, 0x001F1BE0, 0x001F1C14)   # its three calls in 0x1F18F8 (sv_fire_speed)
LOCK_ROUNDS_FN = 0x00366B90           # Lock Blast: the most marks = the gun's rounds (the Xbox's 0x13D2E0) ...
LOCK_SITES = (0x0036142C, 0x00366C48, 0x0036BC70, 0x0036C5D4, 0x00370ABC)   # ... its five calls -> sv_lockmax
SOLVE_FN, SOLVE_SITE = 0x00140E80, 0x001CEAB4   # a skeleton solved (a0 it) and its one call -> sv_cut_bones first
SOLVE2_FN, SOLVE2_SITES = 0x00140FC8, (0x0013E0C0, 0x00222134, 0x00224030)   # its other version (the characters')
ROUNDS_X = 0x0016E0D0                  # the ammo display's rounds loop (0x16D7D0): lwc1 f0, 0x44(sp) -- x read to step on
CAMERA = 0x003BFBB8                    # the camera matrix handed to the renderer (a0 = 12 floats): addiu sp,-0x50 / move v0,a0
IGNITE = 0x00333FA0                    # a character set on fire (a0 the fire manager, a1 its description): addiu sp,-0x10 / sd ra,0(sp)
VANILLA = {ROSTER: 0x9043E220, ROSTER + 4: 0x10600056, ROSTER + 8: 0x3C050052,
           ROWS: 0x27BDFFF0, ROWS + 4: 0x24020001,
           ACCEPT: 0x27BDFFD0, ACCEPT + 4: 0xFFB00000,
           KILL: 0x27BDFFD0, KILL + 4: 0x3C03007A,
           READY: 0x8E840460, READY + 4: 0x8C830000,
           MONEY: 0x27BDFFE0, MONEY + 4: 0xFFB00000,
           HUD_NEW: C._jal_word(HUD_MONEY_FN), HUD_NEW + 4: 0x8E250A20,
           HUD_RESPAWN: C._jal_word(HUD_MONEY_FN), HUD_RESPAWN + 4: 0,
           PRICE: 0x53C00001, PRICE + 4: 0x8EDE000C, PRICE + 8: 0x8E440024,
           ROW: C._jal_word(ROW_FN), ROW + 4: 0x0220202D,
           FRAME_SITE: C._jal_word(HUD_DRAW_FN), FRAME_SITE + 4: 0x3C11004F,
           SOUND_SET: 0x8E25023C, SOUND_SET + 4: 0x18A00005, SOUND_SET + 8: 0x3C02004F,
           LOOK: 0x1A800004, LOOK + 4: 0xAE12035C,
           HIT: 0x27BDFFD0, HIT + 4: 0x0100582D,
           RESPAWN: 0xC6A10000, RESPAWN + 4: 0xC6C0000C,
           SLOTS: 0x3C03007A, SLOTS + 4: 0x24020006,
           CAMERA: 0x27BDFFB0, CAMERA + 4: 0x0080102D,
           IGNITE: 0x27BDFFF0, IGNITE + 4: 0xFFBF0000,
           **{site: C._jal_word(FIRE_CLIP_FN) for site in FIRE_SITES},
           ROUNDS_X: 0xC7A00044,
           SOLVE_SITE: C._jal_word(SOLVE_FN),
           **{site: C._jal_word(SOLVE2_FN) for site in SOLVE2_SITES},
           **{site: C._jal_word(LOCK_ROUNDS_FN) for site in LOCK_SITES},
           **{site: C._jal_word(fn) for site, fn in HUD_PARTS.items()}}


def blob():
    """(base, bytes, {symbol: address}) of the built C."""
    from . import codemods_survival_blob as B
    return B.BASE, base64.b64decode("".join(B.BLOB_B64)), dict(B.SYMBOLS)


def _sq(a, rt, off, base="sp"):
    a.raw((31 << 26) | (C._r(base) << 21) | (C._r(rt) << 16) | (off & 0xFFFF), "sq %s, %d(%s)" % (rt, off, base))


def _lq(a, rt, off, base="sp"):
    a.raw((30 << 26) | (C._r(base) << 21) | (C._r(rt) << 16) | (off & 0xFFFF), "lq %s, %d(%s)" % (rt, off, base))


def _slot(r):
    return 16 * SAVE.index(r)


def _call_c(a, fn, args):
    """Every register saved, fn(args...) called, its answer at RESULT, every register back. An argument is
    ("reg", name) the register as it was, ("sp",) the stack pointer as it was, ("stack", off) the word at
    [the old sp + off], ("imm", value)."""
    a.addiu("sp", "sp", -FRAME, "every register kept")
    for r in SAVE:
        _sq(a, r, _slot(r))
    a.raw((C._r("t0") << 11) | 16, "mfhi t0")
    a.sd("t0", HILO, "sp")
    a.raw((C._r("t0") << 11) | 18, "mflo t0")
    a.sd("t0", HILO + 8, "sp")
    for k in range(20):
        a.swc1("f%d" % k, FREGS + 4 * k, "sp")
    for i, src in enumerate(args):
        to = ("a0", "a1", "a2", "a3")[i]
        if src[0] == "reg":
            a.lw(to, _slot(src[1]), "sp", "%s = %s" % (to, src[1]))
        elif src[0] == "sp":
            a.addiu(to, "sp", FRAME, "%s = sp" % to)
        elif src[0] == "stack":
            a.lw(to, FRAME + src[1], "sp", "%s = [sp+%d]" % (to, src[1]))
        else:
            a.la(to, src[1])
    a.jal(fn)
    a.nop()
    a.la("t0", RESULT)
    a.sw("v0", 0, "t0", "the answer")
    for k in range(20):
        a.lwc1("f%d" % k, FREGS + 4 * k, "sp")
    a.ld("t0", HILO, "sp")
    a.raw((C._r("t0") << 21) | 17, "mthi t0")
    a.ld("t0", HILO + 8, "sp")
    a.raw((C._r("t0") << 21) | 19, "mtlo t0")
    for r in SAVE:
        _lq(a, r, _slot(r))
    a.addiu("sp", "sp", FRAME)


def _result(a, reg):
    hi, lo = C.hi_lo(RESULT)
    a.lui(reg, hi, "%s = the answer" % reg)
    a.lw(reg, lo if lo < 0x8000 else lo - 0x10000, reg)


def build(img, config):
    """-> (cave words, hook words) for codemods.build. config: survival.ps2_config's bytes."""
    if img is not None:
        for at, w in VANILLA.items():
            if img.word(at) != w:
                raise ValueError("Survival: 0x%08X is %08X, not the vanilla executable's %08X" % (at, img.word(at), w))
    if len(config) > CONFIG_END - CONFIG:
        raise ValueError("Survival: the modes' table is %d bytes (at most %d)" % (len(config), CONFIG_END - CONFIG))
    base, code, sym = blob()
    if base + len(code) > CONFIG:
        raise ValueError("Survival: the built code runs into the table")
    a = C.Asm(CAVE)
    hooks = []

    # ---- the roster byte: on in a Survival mode (with its roster number); the loader's branch carried on
    hooks += [(ROSTER, C._j_word(a.pc), "j roster cave"), (ROSTER + 4, 0, "nop")]
    _call_c(a, sym["sv_roster"], [("sp",)])
    _result(a, "v1")
    a.beq("v1", "zero", "roster_off")
    a.nop()
    a.j(ROSTER + 8, "on: on at the lui (its delay slot)")
    a.nop()
    a.label("roster_off")
    a.j(0x0022A188, "off: the loader's no-roster way")
    a.lui("a1", 0x52, "(the delay slot it had)")

    # ---- the options page's rows, replaced
    hooks += [(ROWS, C._j_word(a.pc), "j rows"), (ROWS + 4, 0, "nop")]
    _call_c(a, sym["sv_rows"], [("reg", "a0"), ("reg", "a1"), ("reg", "ra")])
    a.jr("ra")
    a.nop()

    # ---- Accept
    hooks += [(ACCEPT, C._j_word(a.pc), "j accept"), (ACCEPT + 4, 0, "nop")]
    _call_c(a, sym["sv_accept"], [("reg", "a0")])
    a.addiu("sp", "sp", -0x30, "(the two it had)")
    a.sd("s0", 0, "sp")
    a.j(ACCEPT + 8)
    a.nop()

    # ---- a kill's stats
    hooks += [(KILL, C._j_word(a.pc), "j kill"), (KILL + 4, 0, "nop")]
    _call_c(a, sym["sv_kill"], [("reg", "a0"), ("reg", "a1")])
    _result(a, "v0")
    a.beq("v0", "zero", "kill_go")
    a.nop()
    a.jr("ra", "skipped")
    a.nop()
    a.label("kill_go")
    a.addiu("sp", "sp", -0x30, "(the two it had)")
    a.lui("v1", 0x7A)
    a.j(KILL + 8)
    a.nop()

    # ---- the select screen: s6 confirmed, [sp] someone choosing, fp someone confirmed, s0 teams legal -> s1, s0
    hooks += [(READY, C._j_word(a.pc), "j ready"), (READY + 4, 0, "nop")]
    _call_c(a, sym["sv_ready"], [("reg", "s6"), ("stack", 0), ("reg", "fp"), ("reg", "s0")])
    _result(a, "s1")
    a.srl("s0", "s1", 1, "s0 = teams legal")
    a.andi("s1", "s1", 1, "s1 = ready")
    a.lw("a0", 0x460, "s4", "(the two it had)")
    a.lw("v1", 0, "a0")
    a.j(READY + 8)
    a.nop()

    # ---- money set
    hooks += [(MONEY, C._j_word(a.pc), "j money"), (MONEY + 4, 0, "nop")]
    _call_c(a, sym["sv_money_set"], [("reg", "a0"), ("reg", "a1"), ("reg", "ra")])
    _result(a, "a1")
    a.addiu("sp", "sp", -0x20, "(the two it had)")
    a.sd("s0", 0, "sp")
    a.j(MONEY + 8)
    a.nop()

    # ---- the HUD's money set to the story's
    hud = a.pc
    hooks += [(HUD_NEW, C._jal_word(hud), "jal hud money"), (HUD_RESPAWN, C._jal_word(hud), "jal hud money")]
    _call_c(a, sym["sv_hud_money"], [("reg", "a0"), ("reg", "a1")])
    _result(a, "a1")
    a.j(HUD_MONEY_FN)
    a.nop()

    # ---- the store row's price (fp; 0 = the list's)
    hooks += [(PRICE, C._j_word(a.pc), "j price"), (PRICE + 4, 0, "nop")]
    a.bne("fp", "zero", "price_have")
    a.nop()
    a.lw("fp", 0xC, "s6", "the list's price (as the beql did)")
    a.label("price_have")
    _call_c(a, sym["sv_price"], [("reg", "s1"), ("reg", "fp")])
    _result(a, "fp")
    a.j(PRICE + 8)
    a.nop()

    # ---- the store's next row (s1): left out while its round is ahead
    hooks.append((ROW, C._jal_word(a.pc), "jal row"))
    _call_c(a, sym["sv_row_hidden"], [("reg", "s1")])
    _result(a, "v0")
    a.beq("v0", "zero", "row_show")
    a.nop()
    a.j(0x003FEE8C, "left out: the loop's next row")
    a.nop()
    a.label("row_show")
    a.j(ROW_FN)
    a.nop()

    # ---- the HUD drawn: its own first, then the director and the round panel
    # (the game-over screen leaves the game's HUD out: sv_hud_hidden)
    hooks.append((FRAME_SITE, C._jal_word(a.pc), "jal frame"))
    a.addiu("sp", "sp", -16)
    a.sd("ra", 0, "sp")
    a.sd("a0", 8, "sp")
    _call_c(a, sym["sv_hud_hidden"], [("stack", 8)])
    _result(a, "v0")
    a.bne("v0", "zero", "hud_out")
    a.nop()
    a.ld("a0", 8, "sp")
    a.jal(HUD_DRAW_FN)
    a.nop()
    a.label("hud_out")
    _call_c(a, sym["sv_frame"], [("stack", 8)])
    a.ld("ra", 0, "sp")
    a.jr("ra")
    a.addiu("sp", "sp", 16)

    # ---- a character type's sound set (s0 its name, s1 the type): the horde's one in Survival; <= 0 asks for no bank
    hooks += [(SOUND_SET, C._j_word(a.pc), "j sound set"), (SOUND_SET + 4, 0, "nop")]
    _call_c(a, sym["sv_sound_set"], [("reg", "s0"), ("reg", "s1")])
    _result(a, "a1")
    a.raw((6 << 26) | (C._r("a1") << 21) | 3, "blez a1, +3 (no set: no bank)")
    a.nop()
    a.j(SOUND_SET + 8, "its bank asked for (the lui it had)")
    a.nop()
    a.j(0x0027AA84, "none")
    a.nop()

    # ---- a Showdown player made: s4 its slot, s1 its team -> a1 the look (<= 0: the character's own textures)
    hooks.append((LOOK, C._j_word(a.pc), "j look"))             # its sw s2, 0x35C(s0) stays, the j's delay slot
    _call_c(a, sym["sv_look"], [("reg", "s4"), ("reg", "s1")])
    _result(a, "a1")
    a.raw((6 << 26) | (C._r("a1") << 21) | 3, "blez a1, +3 (its own look)")
    a.nop()
    a.j(LOOK + 12, "the alternate loaded (a1 = which)")
    a.nop()
    a.j(LOOK + 20, "its own")
    a.nop()

    # ---- damage: a0 who takes it, t2 (the seventh argument) who did it, a2 the zone struck -> 0 go on, 1 none done
    # (two of the horde, the shopkeeper, two players), 2 twice the damage (Double Tap: f12)
    hooks.append((HIT, C._j_word(a.pc), "j hit"))               # its move t3, t0 stays, the j's delay slot
    # every argument kept (sv_hitargs: a0-a3, t0-t2, f12) -- a zombie's second hit calls it again with them
    a.la("at", sym["sv_hitargs"])
    for k, r in enumerate(("a0", "a1", "a2", "a3", "t0", "t1", "t2")):
        a.sw(r, 4 * k, "at")
    a.swc1("f12", 28, "at")
    _call_c(a, sym["sv_hit"], [("reg", "a0"), ("reg", "t2"), ("reg", "a2")])
    _result(a, "v0")
    a.beq("v0", "zero", "hit_go")
    a.nop()
    a.addiu("v1", "zero", 2)
    a.bne("v0", "v1", "hit_none")
    a.nop()
    hi, lo = C.hi_lo(sym["sv_dt_mult"])
    a.lui("v1", hi, "v1 = Double Tap's times (its strength, the machine's settings)")
    a.lwc1("f0", lo if lo < 0x8000 else lo - 0x10000, "v1")
    a.raw(0x46006302, "mul.s f12, f12, f0 (Double Tap)")
    a.beq("zero", "zero", "hit_go")
    a.nop()
    a.label("hit_none")
    a.jr("ra", "none done")
    a.addiu("v0", "zero", 0)
    a.label("hit_go")
    a.addiu("sp", "sp", -0x30, "(the one it had)")
    a.j(HIT + 8)
    a.nop()

    # ---- the HUD's health / money, ammo and arrows: left out while the game-over screen is up (sv_hud_off)
    for k, (site, fn) in enumerate(sorted(HUD_PARTS.items())):
        hooks.append((site, C._jal_word(a.pc), "jal hud part gate"))
        a.la("t9", sym["sv_hud_off"])
        a.lw("t9", 0, "t9")
        a.bne("t9", "zero", "hud_part_off%d" % k)
        a.nop()
        a.j(fn)
        a.nop()
        a.label("hud_part_off%d" % k)
        a.jr("ra")
        a.addu("v0", "zero", "zero")

    # ---- a character's fire clip: its speed (f12) times sv_fire_speed (Double Tap / Pack-a-Punch fire rate, 2026-12-23)
    fire = a.pc
    for site in FIRE_SITES:
        hooks.append((site, C._jal_word(fire), "jal fire clip speed"))
    _call_c(a, sym["sv_fire_speed"], [("reg", "a0")])
    _result(a, "t9")
    a.mtc1("t9", "f0", "f0 = the times")
    a.nop()
    a.raw(0x46006302, "mul.s f12, f12, f0")
    a.j(FIRE_CLIP_FN, "the clip played (ra: the call's own)")
    a.nop()

    # ---- the ammo display's rounds (2026-12-23): rows of 12 instead of one row off the screen (sv_rounds_step moves the
    # matrix's x / y at sp +0x44 / +0x48 after every 12th round; s0 the rounds drawn, f25 the step)
    hooks.append((ROUNDS_X, C._jal_word(a.pc), "jal rounds step"))   # (its delay slot: slt v0, s0, s6 -- kept)
    a.raw((0x11 << 26) | (C._r("t9") << 16) | (25 << 11), "mfc1 t9, f25 (the step)")
    _call_c(a, sym["sv_rounds_step"], [("reg", "s0"), ("sp",), ("reg", "t9")])
    a.lwc1("f0", 0x44, "sp", "(the replaced read: x)")
    a.jr("ra")
    a.nop()

    # ---- Lock Blast's most marks (Abilities tab; 2026-12-23 on the PS2): the gun's rounds, raised to the setting (12 at
    # most) by sv_lockmax -- the Xbox's LockMaxAdd / LockMaxFull
    lock = a.pc
    for site in LOCK_SITES:
        hooks.append((site, C._jal_word(lock), "jal lock most"))
    a.addiu("sp", "sp", -16)
    a.sd("ra", 0, "sp")
    a.jal(LOCK_ROUNDS_FN)
    a.nop()
    a.ld("ra", 0, "sp")
    a.addiu("sp", "sp", 16)
    _call_c(a, sym["sv_lockmax"], [("reg", "v0")])
    _result(a, "v0")
    a.jr("ra")
    a.nop()

    # ---- dismemberment (2026-12-23 on the PS2): a skeleton about to be solved -> its lost bones shrunk (sv_cut_bones)
    hooks.append((SOLVE_SITE, C._jal_word(a.pc), "jal cut bones"))
    _call_c(a, sym["sv_cut_bones"], [("reg", "a0")])
    a.j(SOLVE_FN, "solved (ra: the call's own)")
    a.nop()
    cut2 = a.pc
    for site in SOLVE2_SITES:
        hooks.append((site, C._jal_word(cut2), "jal cut bones (2)"))
    _call_c(a, sym["sv_cut_bones"], [("reg", "a0")])
    a.j(SOLVE2_FN, "solved (ra: the call's own)")
    a.nop()

    # ---- the camera handed to the renderer (a0 its matrix): the game-over screen's own (sv_camera, 0 = the game's)
    hooks += [(CAMERA, C._j_word(a.pc), "j camera"), (CAMERA + 4, 0, "nop")]
    _call_c(a, sym["sv_camera"], [("reg", "a0")])
    _result(a, "v1")
    a.beq("v1", "zero", "cam_own")
    a.nop()
    a.addu("a0", "v1", "zero")
    a.label("cam_own")
    a.addiu("sp", "sp", -0x50, "(the two it had)")
    a.raw(0x0080102D, "move v0, a0")
    a.j(CAMERA + 8)
    a.nop()

    # ---- a character set on fire: the horde's fire chain (sv_ignite: 1 -> not, the game's function left at once)
    hooks += [(IGNITE, C._j_word(a.pc), "j ignite"), (IGNITE + 4, 0, "nop")]
    _call_c(a, sym["sv_ignite"], [("reg", "a1")])
    _result(a, "v1")
    a.beq("v1", "zero", "ign_go")
    a.nop()
    a.jr("ra", "no fire")
    a.nop()
    a.label("ign_go")
    a.addiu("sp", "sp", -0x10, "(the two it had)")
    a.sd("ra", 0, "sp")
    a.j(IGNITE + 8)
    a.nop()

    # ---- the respawn loop at a dead player (s0): out of lives -> its next player, no prompt, no respawn
    hooks += [(RESPAWN, C._j_word(a.pc), "j respawn"), (RESPAWN + 4, 0, "nop")]
    _call_c(a, sym["sv_respawn"], [("reg", "s0")])
    _result(a, "v1")                                        # (v1 is loaded again at 0x22EB50)
    a.beq("v1", "zero", "respawn_go")
    a.nop()
    a.j(RESPAWN_NEXT, "out of lives: the next player")
    a.nop()
    a.label("respawn_go")
    a.raw(0xC6A10000, "lwc1 f1, 0(s5) (as it had)")
    a.raw(0xC6C0000C, "lwc1 f0, 0xC(s6) (as it had)")
    a.j(RESPAWN + 8)
    a.nop()

    # ---- the AI characters' slots as a level loads (6 in Showdown): a Survival match has the story's 15 (14 enemies at
    # once and the shopkeeper; 2026-12-21: with 6 the horde never had more than 5 up)
    hooks += [(SLOTS, C._j_word(a.pc), "j slots"), (SLOTS + 4, 0, "nop")]
    _call_c(a, sym["sv_slots"], [])
    _result(a, "v0")
    a.lui("v1", 0x7A, "(as it had)")
    a.j(SLOTS + 8)
    a.nop()

    caves = a.assemble()
    if caves[-1][0] >= CAVE_END:
        raise ValueError("Survival: the hooks run past 0x%08X" % CAVE_END)
    words = list(caves)
    words.append((RESULT, 0, "the answer"))
    code = code + bytes((-len(code)) % 4)
    for k in range(0, len(code), 4):
        words.append((base + k, struct.unpack_from("<I", code, k)[0], ""))
    cfg = config + bytes((-len(config)) % 4)
    for k in range(0, len(cfg), 4):
        words.append((CONFIG + k, struct.unpack_from("<I", cfg, k)[0], ""))
    return words, hooks
