"""Saved Mods (DISC > Data Editor): what is saved comes back whole, an older save leaves alone what it does not have.

    python scripts/verify_saved_mods.py

Everything in a temporary folder. No Studio, no ISO, no lock, nothing to the Recycle Bin.
"""
import json
import os
import shutil
import sys
import tempfile
import types

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import rdrstudio.dataeditor_more as DM  # noqa: E402
from rdrstudio import modfile as MF  # noqa: E402

fails = []


def check(ok, what, detail=""):
    print("  %s  %s%s" % ("PASS" if ok else "FAIL", what, "" if ok or not detail else "  -- %s" % (detail,)))
    if not ok:
        fails.append(what)


def put(root, name, text, when=None):
    p = os.path.join(root, *name.split("/"))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        f.write(text)
    if when:
        os.utime(p, (when, when))


def tree(root):
    out = {}
    for r, _d, fs in os.walk(root):
        for f in fs:
            p = os.path.join(r, f)
            out[os.path.relpath(p, root).replace(os.sep, "/")] = (open(p, encoding="utf-8").read(), int(os.stat(p).st_mtime))
    return out


top = tempfile.mkdtemp()
DM.recycle = lambda paths, permanent=False: [shutil.rmtree(p) if os.path.isdir(p) else os.remove(p) for p in paths if os.path.exists(p)]
try:
    said = []
    home = os.path.join(top, "home")
    de = types.SimpleNamespace(home=home, mods=os.path.join(home, "mods"), workbench=os.path.join(home, "workbench"),
                               cache=os.path.join(home, "cache"), _log=lambda m, *a: said.append(m))
    mx = DM.More.__new__(DM.More)
    mx.de, mx.saved, mx.current_path = de, os.path.join(home, "Saved Mods"), os.path.join(home, "current_mod.txt")
    mx._busy_check = lambda *a: None
    for d in (de.mods, de.workbench, de.cache, mx.saved):
        os.makedirs(d)
    put(home, "mods/lvls_m2/x2.dat/lvl_x2_custom.znes", "ps2", 1_700_000_500)
    put(home, "mods/lvls_m2/x2.dat/lvl_x2_custom.xznes", "xbox", 1_700_000_100)
    put(home, "zombie_maps.json", '{"x": 1}')
    put(home, "weapon_extras.json", '{"old_pistol": 2}')
    put(home, "perk_icons.json", '{"icons": 1}')
    put(home, "perk_icons/juggernog.png", "picture")
    put(home, "xbox_only.json", '{"swat.dat/a.swt": {}}')
    put(home, "xbox_only/swat.dat/a.swt", "the Xbox's own", 1_700_000_300)
    put(home, "cache/xbox_made.json", '{"swat.dat/a": [1, 2]}')
    keep = ("mods", "zombie_maps.json", "weapon_extras.json", "perk_icons", "xbox_only", "cache/xbox_made.json")
    first = {k: v for k, v in tree(home).items() if k.startswith(keep)}
    mx.save_mod("One")
    # another mod now
    put(home, "mods/lvls_m2/y2.dat/lvl_y2.lvl", "y")
    put(home, "weapon_extras.json", '{"revolver": 9}')
    put(home, "survival_perk_placeholders.json", '{"juggernog": "x"}')
    put(home, "xbox_only/swat.dat/b.swt", "b")
    put(home, "perk_icons/juggernog.png", "another")
    put(home, "cache/xbox_made.json", "{}")
    second = {k: v for k, v in tree(home).items() if k.startswith(keep) or "placeholders" in k}
    mx.save_mod("Two")
    mx.load_mod("One")
    now = {k: v for k, v in tree(home).items() if k.startswith(keep) or k == "survival_perk_placeholders.json"}
    check({k: v[0] for k, v in now.items()} == {k: v[0] for k, v in first.items()}, "loaded: the files and lists as they were saved",
          sorted(set(now) ^ set(first)))
    check(all(now[k][1] == first[k][1] for k in first if k.startswith(("mods", "xbox_only/"))), "their dates too (a build takes the newer version)")
    mx.load_mod("Two")
    now = {k: v for k, v in tree(home).items() if k.startswith(keep) or "placeholders" in k and "/" not in k}
    check({k: v[0] for k, v in now.items()} == {k: v[0] for k, v in second.items()}, "and the other one back", sorted(set(now) ^ set(second)))
    # a save of an older Studio: no perk pictures, extras ... in it
    old = os.path.join(mx.saved, "Old")
    put(old, "RDRMods/swat.dat/c.swt", "c")
    put(old, "Settings/zombie_maps.json", '{"old": 1}')
    said.clear()
    mx.load_mod("Old")
    t = tree(home)
    check(json.loads(t["weapon_extras.json"][0]) == {"revolver": 9} and "xbox_only/swat.dat/b.swt" in t and "older Studio" in " ".join(said),
          "an older save: what it does not have stays, and it is said")
    check(json.loads(t["zombie_maps.json"][0]) == {"old": 1} and "mods/swat.dat/c.swt" in t, "and what it has is loaded")
    check(MF.WHOLE not in MF.EXTRA and not os.path.exists(os.path.join(home, MF.WHOLE)), "the mark stays in the save")
finally:
    shutil.rmtree(top, ignore_errors=True)

print("\n%s" % ("%d FAILED" % len(fails) if fails else "all checks passed"))
sys.exit(1 if fails else 0)
