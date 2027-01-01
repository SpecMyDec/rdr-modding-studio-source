"""Run Survival's PS2 C (the built blob) in unicorn (pip install unicorn) against a fake game: rounds, call-ins,
deaths, rewards, the shopkeeper, the store's prices, money guards, Keep Inventory, the options page's rows.
A developer's check after build.py, not part of the Studio's own tests:  python 03_Tools/ps2code/survival/emu_test.py"""
import os, sys, struct, base64
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
from unicorn import Uc, UC_ARCH_MIPS, UC_MODE_MIPS64, UC_MODE_LITTLE_ENDIAN, UC_HOOK_CODE, UC_HOOK_MEM_INVALID
from unicorn.mips_const import *
from rdrstudio import survival as S, codemods_survival_blob as B

d = S.defaults()
n = 0
for m in d["modes"]:
    if m["base"] == "survival":
        n += 1; m["survival"]["var"] = n
sv = d["modes"][3]["survival"]
sv["opening"] = 2; sv["brk"] = 3
CFG = S.ps2_config(d)
blob = base64.b64decode("".join(B.BLOB_B64))
SYM = B.SYMBOLS

mu = Uc(UC_ARCH_MIPS, UC_MODE_MIPS64 + UC_MODE_LITTLE_ENDIAN)
mu.mem_map(0, 0x2000000)
mu.mem_write(B.BASE, blob)
mu.mem_write(0xE0000, CFG)
w32 = lambda a, v: mu.mem_write(a, struct.pack("<I", v & 0xFFFFFFFF))
r32 = lambda a: struct.unpack("<I", mu.mem_read(a, 4))[0]
fbits = lambda f: struct.unpack("<I", struct.pack("<f", f))[0]
bitsf = lambda b: struct.unpack("<f", struct.pack("<I", b))[0]

STUB = 0x5F0000
stubs = {}
def stub(name, fn):
    a = STUB + 8 * len(stubs)
    mu.mem_write(a, struct.pack("<II", 0x03E00008, 0))   # jr ra; nop
    stubs[a] = (name, fn)
    return a

def reg(r): return mu.reg_read(r) & 0xFFFFFFFF
A = [UC_MIPS_REG_A0, UC_MIPS_REG_A1, UC_MIPS_REG_A2, UC_MIPS_REG_A3, UC_MIPS_REG_T0, UC_MIPS_REG_T1]

# ---- the fake game
GAME_MODE, ROSTER_ON, PROFILE, CHAR_MGR = 0x79E224, 0x79E220, 0x742120, 0x4F7CF0
PLAYERS, NPLAYERS, STORE_PLAYER, TEAMS, FRAME_TIME, HUD_FONT, SCREEN_W = 0x79E240, 0x79E23C, 0x79EFF0, 0x7607EC, 0x4F7DF0, 0x4F7378, 0x79DEE4
prof = 0x1800000
w32(PROFILE, prof); w32(prof + 8, 3); w32(GAME_MODE, 1)
w32(FRAME_TIME, fbits(1 / 30)); w32(HUD_FONT, 0x1801000); w32(SCREEN_W, 640)
log = []
drawn = []
money = {"p": 2000}
events = []

# characters
chars = {}       # addr -> dict
mgr = 0x1810000
w32(CHAR_MGR, mgr)
brain_vt = 0x1811000
char_vt = 0x1811100
player_vt = 0x1811200
CALL_IN = 0xF60D52E4

def brain_of(a0): return 0x1812000   # one brain object, its vtable brain_vt
w32(0x1812000, brain_vt)
pending = []
def deliver(_):
    brain, cmdp, c = reg(A[0]), reg(A[1]), reg(A[2])
    cmd = r32(cmdp)
    ch = chars.get(c)
    if ch is None: return 0
    ch["cmd"] = cmd
    if cmd == CALL_IN and not ch["body"]:
        pending.append(c)
    if ch.get("shop") and cmd == r32(0xE0000 + 24 + 4 * 7):   # leave
        ch["body"] = 0; w32(c + 0x0C, 0); events.append("shopkeeper left")
    return 0
w32(brain_vt + 0x40, stub("deliver", deliver))
w32(char_vt + 0x118, stub("brain", lambda _: 0x1812000))

cfg_first = 24
def u(o): return r32(0xE0000 + o)
mode0 = cfg_first
ntiers, nrounds, nitems = u(mode0 + 32), u(mode0 + 36), u(mode0 + 40)
shop_group = u(mode0 + 24)
groups = []
for t in range(ntiers):
    base = mode0 + 44 + 64 * t
    for g in range(u(base + 4)):
        groups.append((t, u(base + 8 + 4 * g)))
groups.append((-1, shop_group))
prev = 0
addr = 0x1820000
for i, (t, g) in enumerate(groups):
    c = addr + i * 0x800
    w32(c, char_vt); w32(c + 0xCC, g); w32(c + 0x0C, 0); w32(c + 0x1D0, 0)
    hp = c + 0x400; w32(c + 0x18, hp); w32(hp + 0x10, fbits(100.0))
    chars[c] = dict(group=g, tier=t, body=0, cmd=0, shop=(t == -1), born=0, died=None)
    if prev: w32(prev + 0x1D0, c)
    else: w32(mgr + 0x24, c)
    prev = c

# the player
player = 0x1830000
hud = 0x1831000
w32(player, player_vt); w32(player + 0x8A8, hud); w32(PLAYERS, player); w32(NPLAYERS, 1); w32(STORE_PLAYER, player)
php = player + 0x400; w32(player + 0x18, php); w32(php + 0x10, fbits(100.0))
w32(player + 0x5F0, player + 0x500); w32(player + 0x500 + 0xC, 2000)
w32(hud + 0x587C, 2000)
inv = 0x1832000; w32(player + 0x94, inv); w32(inv + 0, inv + 0x100); w32(inv + 8, inv + 0x400)
mu.mem_write(inv + 0x400, bytes([1] + [0] * 63)); w32(inv + 0x100, 0x1833000)   # weapon 0 owned
def money_get(_): return r32(player + 0x50C)
def money_set(_):
    w32(player + 0x50C, reg(A[1])); events.append("money %d" % reg(A[1])); return 0
w32(player_vt + 0x16C, stub("money_get", money_get))
w32(player_vt + 0x170, stub("money_set", money_set))
w32(player_vt + 0x14C, stub("owns", lambda _: 1 if reg(A[1]) == 0 else 0))
gave = []
w32(player_vt + 0x10C, stub("give", lambda _: gave.append((reg(A[1]), reg(A[2]))) or 0))
# teams: player on team 1, a bot on team 2 (count +0, members +0x104)
w32(TEAMS + 0x148, 1); w32(TEAMS + 0x148 + 0x104, player)

FIXED = {0x104E88: ("find_combo", lambda _: 0), 0x3813A8: ("weapon_index", lambda _: 0),
         0x39DAC0: ("cartridges", lambda _: 24), 0x179378: ("text_options", lambda _: 0),
         0x17A078: ("text_draw", lambda _: drawn.append(read_wide(reg(A[1])))),
         0x3BE688: ("draw_layer", lambda _: 2)}
def read_wide(a):
    s = []
    for k in range(64):
        c = struct.unpack("<H", mu.mem_read(a + 2 * k, 2))[0]
        if not c: break
        s.append(chr(c))
    return "".join(s)
for a in FIXED:
    mu.mem_write(a, struct.pack("<II", 0x03E00008, 0))

RET = 0x1FFFF00
mu.mem_write(RET, struct.pack("<II", 0, 0))
def on_code(uc, address, size, _):
    if address in stubs:
        name, fn = stubs[address]
        v = fn(None)
        uc.reg_write(UC_MIPS_REG_V0, v or 0)
    elif address in FIXED:
        name, fn = FIXED[address]
        v = fn(None)
        uc.reg_write(UC_MIPS_REG_V0, (v or 0) if isinstance(v, int) else 0)
    elif address == RET:
        uc.emu_stop()
mu.hook_add(UC_HOOK_CODE, on_code)

def call(fn, *args):
    for r, v in zip(A, args):
        mu.reg_write(r, v & 0xFFFFFFFF if v >= 0 else v)
    mu.reg_write(UC_MIPS_REG_SP, 0x1F00000)
    mu.reg_write(UC_MIPS_REG_RA, RET)
    mu.emu_start(SYM[fn] if isinstance(fn, str) else fn, RET + 4, count=2000000)
    return reg(UC_MIPS_REG_V0)

# ---- the level loads
w32(0x1F00000 + 0x80, 7)
print("roster ->", call("sv_roster", 0x1F00000), "byte", mu.mem_read(ROSTER_ON, 1)[0], "var written", r32(0x1F00000 + 0x80))
# select screen checks (front end values)
print("ready(1 player) ->", call("sv_ready", 1, 0, 1, 0), "mode now", r32(prof + 8))
w32(prof + 8, 0)
print("ready(1 player, bounty) ->", call("sv_ready", 1, 0, 1, 0), "mode now", r32(prof + 8))
print("ready(2, bounty->surv stays) ->", call("sv_ready", 2, 0, 1, 0))

frame = 0
def step(frames):
    global frame
    for _ in range(frames):
        frame += 1
        # the slots' scripts: a called slot gets a body next frame; it dies after 3 s; its body goes 3 s later
        for c in list(pending):
            ch = chars[c]
            ch["body"] = 1; w32(c + 0x0C, 0x1840000); ch["born"] = frame; w32(c + 0x400 + 0x10, fbits(100.0))
            pending.remove(c)
        for c, ch in chars.items():
            if ch["body"] and not ch["shop"]:
                if ch["died"] is None and frame - ch["born"] > 90:
                    ch["died"] = frame; w32(c + 0x400 + 0x10, fbits(0.0))
                    call("sv_kill", player, c)
                elif ch["died"] is not None and frame - ch["died"] > 90:
                    ch["body"] = 0; ch["died"] = None; w32(c + 0x0C, 0)
        drawn.clear()
        call("sv_frame", hud)

def logdump():
    n = r32(SYM["sv_log_n"])
    out = []
    for k in range(max(0, n - 64), n):
        e = [r32(SYM["sv_log"] + 16 * (k & 63) + 4 * q) for q in range(4)]
        out.append("%04x %d %d %d" % tuple(e))
    return out

for sec in range(0, 120, 4):
    step(120)
    print("t=%3ds" % (sec + 4), "|", " / ".join(drawn), "| money", r32(player + 0x50C))
print("log:")
for line in logdump()[-40:]:
    print("  ", line)
print("teams:", r32(TEAMS), hex(r32(TEAMS + 0x104)), r32(TEAMS + 0x148))
print("events:", events[:6], "... (%d)" % len(events))
# the store hooks
name_addr = 0x1850000
mu.mem_write(name_addr, b"Sawn_Off\0")
print("price Sawn_Off (owned) ->", call("sv_price", name_addr, 0), "hidden ->", call("sv_row_hidden", name_addr))
mu.mem_write(name_addr, b"Widowmaker\0")
print("price Widowmaker ->", call("sv_price", name_addr, 0), "hidden ->", call("sv_row_hidden", name_addr))
print("money set lower (not the store) ->", call("sv_money_set", player, 5, 0x123456), "store ->", call("sv_money_set", player, 5, 0x3FF430))
print("hud money ->", call("sv_hud_money", hud, 0))
# keep inventory: player down then up
w32(php + 0x10, fbits(0.0)); step(5); w32(php + 0x10, fbits(100.0)); step(30)
print("gave back:", gave)
# ---- the options page
page = 0x1860000
wvt = 0x1861000
shown = {}
w32(wvt + 0x54, stub("show", lambda _: shown.__setitem__(reg(A[0]), reg(A[1])) or 0))
names = {0x450: "modes", 0x458: "bounty", 0x45C: "fight", 0x460: "wins", 0x468: "dueling", 0x46C: "powerups"}
for off in names:
    wd = 0x1862000 + off * 0x10
    w32(page + off, wd); w32(wd, wvt); w32(wd + 0x128C, 5 if off == 0x450 else 3)
keep = 0x1870000; w32(keep, wvt); w32(keep + 0x128C, 2); w32(keep + 0x1290, 0)
FIXED[0x104E88] = ("find_combo", lambda _: keep)
for mode in (0, 1, 2, 3, 4):
    shown.clear()
    call("sv_rows", page, mode, 0x1277E4)
    print("rows mode %d:" % mode, {names.get((k - 0x1862000) // 0x10, "keep"): v for k, v in shown.items()},
          "modes chosen", r32(0x1862000 + 0x450 * 0x10 + 0x1290))
w32(keep + 0x1290, 1); call("sv_accept", page)
shown.clear(); call("sv_rows", page, 3, 0x1277E4); print("after Accept Off: keep chosen", r32(keep + 0x1290))

# ---- Restart Level: the match's reset sets the money to 0 (allowed), the next frame starts the rounds over
w32(prof + 8, 3)
live = [c for c, ch in chars.items() if ch["body"] and not ch["shop"]]
drawn.clear(); step(2); before = drawn[-2:]
assert call("sv_money_set", player, 0, 0x354634) == 0
w32(player + 0x50C, 0); drawn.clear(); step(2)
print("restart:", before, "->", drawn[-2:], "| horde up before", len(live), "standing after",
      sum(1 for c in live if r32(c + 0x400 + 0x10)))
assert drawn[-2] == "Survival" and drawn[-1].startswith("Round 1 in"), drawn
assert not any(r32(c + 0x400 + 0x10) for c in live)
step(400); assert any(s == "Round 1" for s in drawn), drawn[-4:]
print("restart OK")
