"""Run every Survival hook stub (codemods_survival) with the built C behind it in unicorn (pip install unicorn):
each one must end where the game goes on, with the registers it is meant to change changed and every other one as it
was. unicorn has no R5900 sq / lq: the stubs are run with sd / ld in their place (same layout, the low 64 bits).
A developer's check after build.py:  python 03_Tools/ps2code/survival/emu_hooks.py"""
import os, sys, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
from unicorn import Uc, UC_ARCH_MIPS, UC_MODE_MIPS64, UC_MODE_LITTLE_ENDIAN, UC_HOOK_CODE
from unicorn import mips_const as M
from rdrstudio import survival as S, codemods_survival as CS

d = S.defaults()
d["modes"][3]["survival"]["var"] = 1
cfg = S.ps2_config(d)
words, hooks = CS.build(None, cfg)

mu = Uc(UC_ARCH_MIPS, UC_MODE_MIPS64 + UC_MODE_LITTLE_ENDIAN)
mu.mem_map(0, 0x2000000)
for a, w, _c in words:
    op = w >> 26
    if op == 31: w = (63 << 26) | (w & 0x3FFFFFF)      # sq -> sd
    elif op == 30: w = (55 << 26) | (w & 0x3FFFFFF)    # lq -> ld
    mu.mem_write(a, struct.pack("<I", w))
w32 = lambda a, v: mu.mem_write(a, struct.pack("<I", v & 0xFFFFFFFF))
r32 = lambda a: struct.unpack("<I", mu.mem_read(a, 4))[0]
fbits = lambda f: struct.unpack("<I", struct.pack("<f", f))[0]

# a small game: Showdown, mode 3, one player with a HUD, the char list empty
prof = 0x1800000
w32(0x742120, prof); w32(prof + 8, 3); w32(0x79E224, 1); w32(0x4F7DF0, fbits(1 / 30)); w32(0x79DEE4, 640)
player, hud, pvt = 0x1830000, 0x1831000, 0x1811200
w32(player, pvt); w32(player + 0x8A8, hud); w32(0x79E240, player); w32(0x79E23C, 1); w32(0x79EFF0, player)
w32(player + 0x5F0, player + 0x500); w32(player + 0x50C, 777); w32(hud + 0x587C, 1234)
w32(player + 0x18, player + 0x400); w32(player + 0x410, fbits(100.0))
w32(0x4F7CF0, 0x1810000)
STOPS = {}
def stop_at(a, name):
    STOPS[a] = name
for a in (0x104E88, 0x3813A8, 0x39DAC0, 0x179378, 0x17A078, 0x3BE688, 0x163688, 0x1656D0, 0x183910):
    mu.mem_write(a, struct.pack("<II", 0x03E00008, 0))            # jr ra; nop (game functions the C / stubs call)
for a, name in ((0x22A030, "roster on"), (0x22A188, "roster off"), (0x127638, "accept on"), (0x3582D0, "kill on"),
                (0x1336A8, "ready on"), (0x36F150, "money on"), (0x3FED88, "price on"), (0x3FEE8C, "row next"),
                (0x1FFFF00, "returned"), (0x15FEB0, "frame back"), (0x27AA70, "bank asked"), (0x27AA84, "no bank"),
                (0x354920, "alternate"), (0x354928, "own look")):
    stop_at(a, name)
mu.mem_write(0x1FFFF00, b"\0" * 8)
HUD_MONEY_HIT = []
where = []
def on_code(uc, addr, size, _):
    if addr in STOPS:
        where.append(STOPS[addr]); uc.emu_stop()
    elif addr == 0x1656D0:
        where.append("hud money fn"); uc.emu_stop()
    elif addr == 0x183910:
        where.append("row fn"); uc.emu_stop()
mu.hook_add(UC_HOOK_CODE, on_code)

NAMES = ["zero", "at", "v0", "v1", "a0", "a1", "a2", "a3", "t0", "t1", "t2", "t3", "t4", "t5", "t6", "t7", "s0", "s1",
         "s2", "s3", "s4", "s5", "s6", "s7", "t8", "t9", "k0", "k1", "gp", "sp", "fp", "ra"]
REG = {n: getattr(M, "UC_MIPS_REG_" + n.upper()) if n != "fp" else M.UC_MIPS_REG_30 for n in NAMES}

def run(name, entry, set_regs, ra=0x1FFFF00, mem=()):
    for i, n in enumerate(NAMES[1:], 1):
        if n in ("k0", "k1"): continue
        mu.reg_write(REG[n], 0x1000 + i * 0x10)
    mu.reg_write(REG["sp"], 0x1F00000)
    mu.reg_write(REG["ra"], ra)
    for a, v in mem: w32(a, v)
    for n, v in set_regs.items(): mu.reg_write(REG[n], v)
    before = {n: mu.reg_read(REG[n]) & 0xFFFFFFFF for n in NAMES}
    where.clear()
    mu.emu_start(entry, 0x1FFFFFF0, count=3000000)
    after = {n: mu.reg_read(REG[n]) & 0xFFFFFFFF for n in NAMES}
    changed = {n: (hex(before[n]), hex(after[n])) for n in NAMES if before[n] != after[n] and n not in ("k0", "k1")}
    print("%-8s -> %-14s changed %s" % (name, where[-1] if where else "?", changed))
    return after

hook = {a: w for a, w, _c in hooks}
def target(site):
    w = hook[site]
    return (site & 0xF0000000) | ((w & 0x3FFFFFF) << 2)

# roster: game sp's [0x80] gets the mode's roster number; on -> 0x22A030
a = run("roster", target(CS.ROSTER), {"v0": 0x7A0000}, mem=[(0x1F00080, 9)])
print("          roster number now", r32(0x1F00080), "byte", mu.mem_read(0x79E220, 1)[0])
# rows: returns to ra
run("rows", target(CS.ROWS), {"a0": 0x1860000, "a1": 3}, ra=0x1FFFF00)
# accept: the two original instructions then on (sp - 0x30, s0 stored)
a = run("accept", target(CS.ACCEPT), {"a0": 0x1860000, "s0": 0xABCD})
print("          [sp]", hex(r32(a["sp"])))
# kill: a player killing a horde enemy that is not in a group: no skip -> 0x3582D0 (sp - 0x30, v1 = 0x7A0000)
run("kill", target(CS.KILL), {"a0": player, "a1": 0x1890000})
# kill by a non-player: skipped -> returns to ra
run("kill npc", target(CS.KILL), {"a0": 0x1890000, "a1": player})
# ready: one player confirmed, nobody choosing, teams "illegal" -> s1 1, s0 1; a0 = [s4+0x460], v1 = [a0]
w32(0x1880460, 0x1881000); w32(0x1881000, 0x1882000)
a = run("ready", target(CS.READY), {"s6": 1, "fp": 1, "s0": 0, "s4": 0x1880000}, mem=[(0x1F00000, 0)])
# money: lowering 777 -> 5 from elsewhere is refused (a1 back to 777); sp - 0x20
run("money", target(CS.MONEY), {"a0": player, "a1": 5, "ra": 0x123450})
# hud money: the director is off here, so the value passes (a1 unchanged) -> 0x1656D0
run("hud", target(CS.HUD_NEW), {"a0": hud, "a1": 42}, ra=0x35B770)
# price: fp 0 -> the list's [s6+0xC] (a row not in the mode: unchanged)
mu.mem_write(0x1850000, b"nothing\0"); w32(0x1870000 + 0xC, 321)
run("price", target(CS.PRICE), {"fp": 0, "s6": 0x1870000, "s1": 0x1850000})
# row: not hidden -> the row function with a0 kept
run("row", target(CS.ROW), {"s1": 0x1850000, "a0": 0x1850000}, ra=0x3FEBF0)
# frame: the HUD's own then the director -> returns to ra
run("frame", target(CS.FRAME_SITE), {"a0": hud, "s3": hud}, ra=0x15FEB0)

# sound set: in Survival (roster on, mode 3) a horde type takes the first horde type's set; another type keeps its own
for name, setv in ((b"rhd", 156), (b"UGL", 115), (b"mani", 101)):
    mu.mem_write(0x1890000, name + b"\0"); w32(0x18A0000 + 0x23C, setv)
    a = run("sound " + name.decode(), target(CS.SOUND_SET), {"s0": 0x1890000, "s1": 0x18A0000})
    print("          set now", r32(0x18A0000 + 0x23C), "a1", a["a1"])

# a Showdown player's look: in Survival its team's (a1), elsewhere its slot's
for mode, slot, team in ((3, 0, 1), (3, 1, 0), (3, 2, 2), (3, 0, 0), (0, 0, 1), (0, 1, 0)):
    a = run("look m%d s%d t%d" % (mode, slot, team), target(CS.LOOK), {"s4": slot, "s1": team}, mem=[(prof + 8, mode)])
    want = team if mode == 3 else slot
    assert where[-1] == ("alternate" if want else "own look") and a["a1"] == want, (mode, slot, team, where, a["a1"])
w32(prof + 8, 3)
print("looks OK")

# damage: between two horde characters none (false, back to the caller), else on into the function
w32(0x79E224, 1); run("roster", target(CS.ROSTER), {"v0": 0x7A0000}, mem=[(0x1F00080, 9)]); run("frame", target(CS.FRAME_SITE), {"a0": hud, "s3": hud}, ra=0x15FEB0)
group = r32(CS.CONFIG + 24 + 44 + 8)
stop_at(0x276D20, "damage on")
for a_, g_ in ((0x1890000, group), (0x1892000, group), (player, 0)): w32(a_ + 0xCC, g_)
for victim, by, want in ((0x1890000, 0x1892000, "returned"), (player, 0x1892000, "damage on"), (0x1890000, player, "damage on"), (0x1890000, 0, "damage on")):
    a = run("hit", target(CS.HIT), {"a0": victim, "t2": by})
    assert where[-1] == want and (a["v0"] == 0 if want == "returned" else a["sp"] == 0x1F00000 - 0x30), (hex(victim), hex(by), where, a["v0"])
print("hits OK")
