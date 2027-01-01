"""The Zombies modes' linked doors, 32 doors, downed / bank / computer-player rules: what is saved and what the game reads.

    python scripts/verify_zombie_rules.py

Read-only: everything is made in memory (the models' renumbering in a temporary folder). No Studio, no ISO, no lock.
"""
import copy
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import types

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import rdrstudio.survival as S  # noqa: E402

fails = []


def check(ok, what, detail=""):
    print("  %s  %s%s" % ("PASS" if ok else "FAIL", what, "" if ok or not detail else "  -- %s" % (detail,)))
    if not ok:
        fails.append(what)


def door(i, **k):
    return dict(at=[float(i), 0.0, 0.0], turn=0.0, kind="door", width=2.0, height=2.4, price=750, **k)


def lines(sv_more, doors, zombies=True):
    m = dict(id="t", name="T", base="survival", survival=dict(S.zombie_survival() if zombies else S.default_survival(),
                                                              var=1, maps=["mans"], **sv_more))
    d = S.defaults()
    d["modes"].append(m)
    out = S.recomp_files(d, None, {"mans": S._zmap_clean(dict(doors=doors))})
    return [ln for f, t in out.items() if f.startswith("survival_mode") for ln in t.splitlines()], d


# linked doors: groups kept on the doors, groups of one dropped, clean twice the same
c = S._zmap_clean(dict(doors=[door(0, link=7), door(1), door(2, link=7), door(3, link=2), door(4, link=9), door(5, link=2)]))
check([x.get("link") for x in c["doors"]] == [1, None, 1, 2, None, 2], "groups numbered, a door alone in one is not linked",
      [x.get("link") for x in c["doors"]])
check(S._zmap_clean(copy.deepcopy(c)) == c, "saved again, the same")
gone = copy.deepcopy(c)
del gone["doors"][1]
L, _d = lines({}, gone["doors"])
z = [x for x in L if x.startswith("zlink")]
check(z == ["zlink mans 1 0 1", "zlink mans 2 2 4"], "a door taken out: the links follow their doors", z)
zd = [int(x.split()[2]) for x in L if x.startswith("zdoor")]
check(zd == [0, 1, 2, 3, 4], "zlink's numbers are the zdoor lines' (from 0)", zd)

# 32 doors
L, d = lines({}, [door(i, link=1 + i % 2) for i in range(40)])
zd = [x.split() for x in L if x.startswith("zdoor")]
check(len(zd) == 32 and [int(x[2]) for x in zd] == list(range(32)), "32 doors written", len(zd))
check(len({x[7] for x in zd} | {x[8] for x in zd}) == 64, "each door's open and shut command its own")
links = [x.split()[3:] for x in L if x.startswith("zlink")]
check([len(x) for x in links] == [16, 16], "two groups of sixteen", links)
m = d["modes"][-1]
zm = {"mans": S._zmap_clean(dict(doors=[door(i, link=1) for i in range(32)]))}
keep = S._zkeeper_files(m, 0, 0, 32)
check(all(("sv_zdo_%d.actb" % i) in keep and ("sv_zds_%d.actb" % i) in keep for i in range(32)), "the keeper opens all 32")
want = S._perk_wanted(d, None, None, zm)
arc = want["LVLS_M4/MANS4.DAT"]
check(all("zd%ds%d" % (i, s) in arc for i in range(32) for s in (1, 2)), "all 32 are put in the level")
check(not any('"link"' in str(v) for v in arc.values()), "linking a door does not make its level again")
z40 = S._ps2_zomb(m, zm)
z4 = S._ps2_zomb(m, {"mans": dict(zm["mans"], doors=[{k: v for k, v in x.items() if k != "link"} for x in zm["mans"]["doors"][:12]])})
check(z40 == z4, "the PS2's door table as with 12 doors (links left out)")

# the rules, not set and set
L, _d = lines({}, [door(0)])
got = [x for x in L if re.match(r"(down|banks|allybots) ", x)]
check(got == ["down 1 45 5 2.5 7.5 50 5 500 1", "banks own", "allybots 1"], "a Zombies mode's defaults", got)
L, _d = lines({}, [], zombies=False)
got = [x for x in L if re.match(r"(down|banks|allybots) ", x)]
check(got == ["down 0 45 5 2.5 7.5 50 5 500 1", "banks shared", "allybots 0"], "another Survival mode's defaults", got)
L, _d = lines(dict(down=dict(on=False, bleed=1, hold=3, quick="x", crawl=500, health=80), banks="shared", ally_bots=False), [door(0)])
got = [x for x in L if re.match(r"(down|banks|allybots) ", x)]
check(got == ["down 0 5 3 2.5 100 80 5 500 1", "banks shared", "allybots 0"], "set, and kept within their limits", got)
L, _d = lines(dict(down=dict(lose=200, losemax=0, perks=False)), [door(0)])
got = [x for x in L if x.startswith("down ")]
check(got == ["down 1 45 5 2.5 7.5 50 100 0 0"], "what going down costs", got)
check(all(len(v) == 17 + int.from_bytes(v[4:8], "little") * 162 * 4 for v in S.down_clips().values()) and len(S.down_clips()) == 2, "the two downed poses are whole")

# the Xbox's doors: seven states, a step each (acttime starts over with every step), the last one the open one
k7 = S._zkeeper_files(m, 0, 0, 2, 7)
acts = S.AF.parse(k7["sv_zdo_1.actb"])["actions"]
said = json.dumps(acts, default=str)
check(len(acts) == 7 and said.count(S.door_zone(1)) == 6, "a door opens in six steps", len(acts))
check(len(k7["sv_zdo_1.actb"]) > len(keep["sv_zdo_1.actb"]) and k7["sv_zds_1.actb"] == keep["sv_zds_1.actb"], "shut is state 1 as before")
w7 = S._perk_wanted(d, None, None, zm, states=7)["LVLS_M4/MANS4.DAT"]
check(all("zd%ds%d" % (i, n) in w7 for i in range(32) for n in range(1, 8)), "32 doors, seven states each")
check(S._door_crk(7).count("State_") == 7 and S._door_crk() == S.DOOR_CRK, "a .crk block for every state")

# the shield, the bullets while down, the old crawl speed
pieces = {"mans": S._zmap_clean(dict(doors=[door(0)], shield_tables=[dict(at=[1, 2, 3], turn=370)],
                                     shield_parts=[dict(at=[n, 0, 0], turn=90) for n in range(5)]))}
m2 = dict(id="t", name="T", base="survival", survival=dict(S.zombie_survival(), var=1, maps=["mans"]))
d2 = S.defaults()
d2["modes"].append(m2)


def shield(zmaps=pieces):
    out = S.recomp_files(d2, None, zmaps)
    return [ln for f, t in out.items() if f.startswith("survival_mode") for ln in t.splitlines() if re.match(r"shield|downgun", ln)]


check(shield() == ["downgun 32", "shield 1 1000", "shieldworn 75 50 25", "shieldtable mans 1.000 2.000 3.000 10.0"] + [
    "shieldpart mans %d %.3f 0.000 0.000 90.0" % (n + 1, n) for n in range(3)], "the shield's lines", shield())
check(shield({}) == ["downgun 32", "shield 1 1000", "shieldworn 75 50 25"], "no table on the map: only its first line", shield({}))
m2["survival"].update(shield=dict(on=False, health=250), down=dict(gun=8))
check(shield() == ["downgun 8", "shield 0 250"], "off: no places", shield())
check("shield_tables" not in S._zmap_clean(dict(doors=[door(0)])), "a map without a shield is saved as before")

# the burning places: a line each, and a save from the editor (which never sends them) leaves the list as it is
fires = [[1, 2, 3, 1.2, "wreck"], [4, 5.5, 6, 1.19, "wreck"], ["bad"], [7, 8, 9]]
lines = [ln for f, t in S.recomp_files(d2, None, {"mans": {"fires": fires}}).items() if f.startswith("survival_mode")
         for ln in t.splitlines() if ln.startswith("zfire")]
check(lines == ["zfire mans 1.000 2.000 3.000 sv_wreck_fire2", "zfire mans 4.000 5.500 6.000 sv_wreck_fire1",
                "zfire mans 7.000 8.000 9.000 sv_wreck_fire1"], "a line a fire", lines)
home = tempfile.mkdtemp()
real, S._de = S._de, lambda s: types.SimpleNamespace(home=home)
try:
    path = os.path.join(home, S.ZOMBIE_MAPS_FILE)
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"mans": {"fires": fires, "doors": [door(0)]}}, f)
    for pieces2 in (dict(doors=[door(0), door(1)]), dict()):
        r = S.post_zmap_set(None, None, dict(archive="LVLS_M2/MANS2.DAT", map=pieces2))
        with open(path, encoding="utf-8") as f:
            kept = json.load(f)
        check(r["ok"] and kept["mans"]["fires"] == fires and len(kept["mans"]["doors"]) == len(pieces2.get("doors", [])),
              "saved in the editor: the fires stay", (r, kept))
finally:
    S._de = real
    shutil.rmtree(home, ignore_errors=True)
home = tempfile.mkdtemp()
try:
    de = types.SimpleNamespace(home=home)
    for was, now in ((25, 15), (40, 40)):
        m2["survival"]["down"] = dict(crawl=was)
        with open(S._path(de), "w", encoding="utf-8") as f:
            json.dump(d2, f)
        got = S.load(de)["modes"][-1]["survival"]["down"]
        check(got == dict(crawl=now, v=2), "a stored crawl speed of %d is %d" % (was, now), got)
    m2["survival"]["down"] = dict(crawl=25, v=2)
    with open(S._path(de), "w", encoding="utf-8") as f:
        json.dump(d2, f)
    check(S.load(de)["modes"][-1]["survival"]["down"]["crawl"] == 25, "25 typed since then stays")
finally:
    shutil.rmtree(home, ignore_errors=True)

# the AI's rooms and view: two floors joined by a ramp, a room each, every cell with ground a path point of its floor
import rdrstudio.navgen as N  # noqa: E402


def quad(x0, z0, x1, z1, y0, y1=None):
    y1 = y0 if y1 is None else y1
    a, b, c, e = (x0, y0, z0), (x1, y1, z0), (x1, y1, z1), (x0, y0, z1)
    return [(a, b, c), (a, c, e)]


tris = quad(0, 0, 30, 20, 0.0) + quad(30, 0, 38, 4, 0.0, 4.0) + quad(38, 0, 44, 20, 4.0) + quad(5, 8, 38, 20, 4.0)
nav = N.build_nav(N.rewrite_paths("NumLineNodes 0\r\n", N.generate(tris, spacing=2.0), True)[0])
text, view, told = N.rooms_and_view(tris, nav)
rooms = N.room_boxes(text)
pts = N.nav_points(nav)
check(len(rooms) == 2 and N.view_rooms(view)[0] == 2, "a room for each floor", [r[1:3] for r in rooms])
check(N.view_rooms(view)[1] < len(pts), "the view names points there are")
base, at, bad = 0x80, 4, 0
for (_n, c, z, _p) in rooms:
    nx, _y, nz, ptr, count, cap = struct.unpack_from("<3fIHH", view, base + at)
    for i in range(count):
        q = struct.unpack_from("<I", view, base + ptr + 4 * i)[0]
        n = struct.unpack_from("<H", view, base + q)[0]
        cy = c[1] - z[1] / 2
        bad += n != 0xFFFF and not cy - 1.5 <= pts[n][1] <= cy + z[1] + 0.5
    at = ptr + 4 * max(count, cap)
check(not bad, "each floor's cells name points of that floor", bad)
check(N.pad_view(N.pad_view(view, True), False)[0x80:len(view)] == view[0x80:] and len(N.pad_view(view, True)) % 0x80 == 0,
      "the two consoles' views differ by their padding only")
check(N.move_view(view, nav, nav) == view, "the same paths: the same view")

# the user's own models follow the doors' numbers
home = tempfile.mkdtemp()
try:
    de = types.SimpleNamespace(home=home)
    with open(os.path.join(home, S.PERK_MODELS_FILE), "w") as f:
        json.dump({"juggernog": 1, "door_mans_0": "a", "door_mans_2": "c", "door_mans_11": "l", "door_mansx_2": "x", "wall_mans_2": "w"}, f)
    S._own_models_shift(de, "mans", [("door", 0), ("door", 1)])   # the first, then what was the third
    got = S.perk_models(de)
    check(got == {"juggernog": 1, "door_mans_9": "l", "door_mansx_2": "x", "wall_mans_2": "w"}, "own models move down with their doors", got)
finally:
    shutil.rmtree(home, ignore_errors=True)

# the editor's own link code (web/app.js), run in node when there is one
js = open(os.path.join(HERE, "web", "app.js"), encoding="utf-8").read()
check(int(re.search(r"\bZM_MAX_DOORS = (\d+)", js).group(1)) == S.ZMAX_DOORS, "the editor's door limit is the server's")
node = shutil.which("node")
if node:
    fn = re.search(r"(?s)function zmLinkSet\(.*?\n}\n", js).group(0) + re.search(r"const zmLinked = .*\n", js).group(0)
    prog = fn + """
const D = [{}, {}, {}, {}, {}];
const out = [];
zmLinkSet(D, 0, 1, true); zmLinkSet(D, 2, 3, true); out.push(zmLinked(D, 1));
zmLinkSet(D, 1, 2, true); out.push(zmLinked(D, 0), zmLinked(D, 3));
zmLinkSet(D, 0, 3, false); out.push(zmLinked(D, 2), zmLinked(D, 3));
zmLinkSet(D, 0, 1, false); zmLinkSet(D, 0, 2, false); out.push(zmLinked(D, 0), D.filter((d) => d.link).length);
console.log(JSON.stringify(out));"""
    r = subprocess.run([node, "-e", prog], capture_output=True, text=True)
    got = json.loads(r.stdout or "null")
    check(got == [[0], [1, 2, 3], [0, 1, 2], [0, 1], [], [], 0], "ticks: both ways, through a group, and undone", got or r.stderr[-300:])
else:
    print("  SKIP  the editor's link ticks: no node here")

# how a zombie comes in at an open spawn (2026-12-27): kept, dropped when unknown, on the rule line; a window's own sill or none
sp = [[1, 2, 3, 90], [1, 2, 3, 90, 0], [1, 2, 3, 90, -1, "ground"], [1, 2, 3, 90, 0, "clip:my_clip-1"], [1, 2, 3, 90, 0, "clip:no good"],
      [1, 2, 3, 90, -1, "fly"], [1, 2, 3]]
zm = S._zmap_clean(dict(doors=[door(0)], open_spawns=sp, barricades=[dict(at=[0, 0, 0], window=True, sill=False), dict(at=[4, 0, 0], window=True, sill=True)]))
check(zm["open_spawns"] == [[1, 2, 3, 90], [1, 2, 3, 90, 0], [1, 2, 3, 90, -1, "ground"], [1, 2, 3, 90, 0, "clip:my_clip-1"], [1, 2, 3, 90, 0],
                            [1, 2, 3, 90], [1, 2, 3, 0]], "spawn ways kept, unknown ones pop in", zm["open_spawns"])
check(S._zmap_clean(copy.deepcopy(zm)) == zm, "spawns and windows saved again, the same")
check(zm["barricades"][0].get("sill") is False and "sill" not in zm["barricades"][1], "sill: only its absence is written")
d = S.defaults()
d["modes"].append(dict(id="t", name="T", base="survival", survival=dict(S.zombie_survival(), var=1, maps=["mans"])))
z = [x for f, t in S.recomp_files(d, None, {"mans": zm}).items() if f.startswith("survival_mode") for x in t.splitlines() if x.startswith("zopen")]
check(z[:4] == ["zopen mans 1.000 2.000 3.000", "zopen mans 1.000 2.000 3.000 0", "zopen mans 1.000 2.000 3.000 -1 90.0 ground",
                "zopen mans 1.000 2.000 3.000 0 90.0 clip:my_clip-1"], "the rule lines: old ones as they were", z)
got = set()
for spec in S._perk_wanted(d, lambda a, n: None, zmaps={"mans": zm}).values():
    got |= {k for k in spec if re.fullmatch(r"zs\d+", k)}
check(got == {"zs1"}, "no sill piece where the map has its own", got)

print("\n%s" % ("%d FAILED" % len(fails) if fails else "all checks passed"))
sys.exit(1 if fails else 0)
