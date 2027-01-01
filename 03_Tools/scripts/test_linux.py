"""The Studio's Linux side, with no game at hand: run on any system, by hand or by .github/workflows/appimage.yml.

1. casefs: a file is found whatever its capitals (on Linux; on Windows the system does that itself).
2. system.to_bin: a file goes to the desktop's bin and its way back is noted (Linux).
3. A made-up game of a few text files, PS2 disc and Xbox folder, with names in the capitals real copies of the game
   come in; a Mod whose names have others; imported and built for the Xbox. What the game would read is checked.
"""
import io
import json
import os
import shutil
import struct
import sys
import tempfile
import time
import zipfile

T = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, T)
sys.path.insert(0, os.path.join(T, "rdrstudio", "dataeditor_lib"))
TMP = tempfile.mkdtemp(prefix="rdr_linux_test_")
os.environ["XDG_DATA_HOME"] = os.path.join(TMP, "share")
os.environ["LOCALAPPDATA"] = os.path.join(TMP, "share")
import rdrstudio                                           # noqa: E402,F401 - puts casefs in place
from rdrstudio import config as cfg, dave, system  # noqa: E402

BAD = []


def check(what, ok, more=""):
    print("  %s %s%s" % ("ok  " if ok else "FAIL", what, "" if ok else "   " + str(more)[:300]), flush=True)
    if not ok:
        BAD.append(what)


def names():
    d = os.path.join(TMP, "Names", "LVLS_M2", "Town.DAT")
    os.makedirs(d)
    with open(os.path.join(d, "Level.TXT"), "w") as f:
        f.write("one")
    low = os.path.join(TMP, "names", "lvls_m2", "town.dat")
    check("open", open(os.path.join(low, "level.txt")).read() == "one")
    check("isfile, isdir, exists, getsize", os.path.isfile(os.path.join(low, "LEVEL.txt")) and os.path.isdir(low)
          and os.path.exists(low) and os.path.getsize(os.path.join(low, "level.txt")) == 3)
    check("not there stays not there", not os.path.exists(os.path.join(low, "other.txt")))
    with open(os.path.join(low, "LEVEL.TXT"), "w") as f:
        f.write("two")
    check("written over, not beside", os.listdir(d) == ["Level.TXT"] and open(os.path.join(d, "Level.TXT")).read() == "two",
          os.listdir(d))
    with open(os.path.join(low, "new.txt"), "w") as f:
        f.write("n")
    check("seen right after it was made", os.path.isfile(os.path.join(low, "NEW.TXT")))
    os.makedirs(os.path.join(low, "sub", "deep"), exist_ok=True)
    os.makedirs(os.path.join(low, "SUB", "DEEP"), exist_ok=True)
    check("makedirs makes no second folder", sorted(os.listdir(d)) == ["Level.TXT", "new.txt", "sub"], os.listdir(d))
    os.replace(os.path.join(low, "new.txt"), os.path.join(low, "New.txt"))
    check("only the capitals renamed", "New.txt" in os.listdir(d), os.listdir(d))
    for n in ("b", "C", "a"):
        open(os.path.join(low, "sub", n), "w").close()
    check("listed in name order", os.listdir(os.path.join(low, "sub")) == ["a", "b", "C", "deep"],
          os.listdir(os.path.join(low, "sub")))
    check("walk in name order", [f for _r, _d, f in os.walk(os.path.join(low, "SUB"))][0] == ["a", "b", "C"])
    shutil.copytree(low, os.path.join(TMP, "copy"))
    check("copytree, copy2", os.path.isfile(os.path.join(TMP, "Copy", "SUB", "c")))
    shutil.copy2(os.path.join(low, "level.txt"), os.path.join(TMP, "COPY", "LEVEL.txt"))
    shutil.rmtree(os.path.join(TMP, "Copy"))
    check("rmtree", not os.path.exists(os.path.join(TMP, "copy")))
    with zipfile.ZipFile(os.path.join(TMP, "a.zip"), "w") as z:
        z.write(os.path.join(low, "level.txt"), "x")
    check("zipfile", zipfile.ZipFile(os.path.join(TMP, "A.ZIP")).read("x") == b"two")
    os.remove(os.path.join(low, "level.txt"))
    check("remove", "Level.TXT" not in os.listdir(d))


def bin_():
    p = os.path.join(TMP, "gone ü.txt")
    for _ in range(2):
        with open(p, "w") as f:
            f.write("x")
        system.to_bin(p)
    t = os.path.join(system.data_home(), "Trash")
    check("two files of one name in the bin", sorted(os.listdir(os.path.join(t, "files"))) == ["gone ü.2.txt", "gone ü.txt"],
          os.listdir(os.path.join(t, "files")))
    note = open(os.path.join(t, "info", "gone ü.txt.trashinfo")).read()
    check("the way back is noted", "Path=" in note and "gone%20%C3%BC.txt" in note and not os.path.exists(p), note)


# ---------------------------------------------------------------- the made-up game
def iso(path, files):
    """A plain ISO9660 disc of {"DIR/NAME": bytes}."""
    both = lambda n, f: struct.pack("<" + f, n) + struct.pack(">" + f, n)      # noqa: E731

    def rec(name, lba, size, folder):
        r = (b"\0" + both(lba, "I") + both(size, "I") + bytes(7) + bytes([2 if folder else 0, 0, 0]) + both(1, "H")
             + bytes([len(name)]) + name)
        r += bytes(len(r) + 1 & 1)
        return bytes([len(r) + 1]) + r
    dirs = {"": []}
    for p in files:
        d = p.rpartition("/")[0]
        if d and d not in dirs:
            dirs[d] = []
            dirs[""].append(d)
        dirs[d].append(p)
    at = {d: 20 + i for i, d in enumerate(dirs)}
    lba, where = 20 + len(dirs), {}
    for p, b in files.items():
        where[p] = lba
        lba += (len(b) + 2047) // 2048 or 1
    out = bytearray(lba * 2048)
    for d, kids in dirs.items():
        b = rec(b"\0", at[d], 2048, True) + rec(b"\1", 20, 2048, True)
        for k in sorted(kids):
            b += rec(k.encode(), at[k], 2048, True) if k in dirs else \
                rec(k.rpartition("/")[2].encode() + b";1", where[k], len(files[k]), False)
        assert len(b) <= 2048
        out[at[d] * 2048:at[d] * 2048 + len(b)] = b
    for p, b in files.items():
        out[where[p] * 2048:where[p] * 2048 + len(b)] = b
    pvd = bytearray(2048)
    pvd[0:7], pvd[8:40], pvd[40:72] = b"\1CD001\1", b"PLAYSTATION".ljust(32), b"TEST".ljust(32)
    pvd[80:88], pvd[120:124], pvd[124:128], pvd[128:132] = both(lba, "I"), both(1, "H"), both(1, "H"), both(2048, "H")
    r = rec(b"\0", 20, 2048, True)
    pvd[156:156 + len(r)] = r
    out[16 * 2048:17 * 2048] = pvd
    out[17 * 2048:17 * 2048 + 7] = b"\xffCD001\1"
    with open(path, "wb") as f:
        f.write(out)


def game():
    """Import a Mod into an empty project and build it for the Xbox."""
    level = {"town.sub": b"Sub\n{\n\tName Town\n}\n", "town.csv": b"a,b\n1,2\n", "town.znes": b"zones 0\n"}
    swat = {"weapons.csv": b"gun,damage\npistol,10\n", "readme.txt": b"stock\n"}
    ps2 = {"SYSTEM.CNF": b"BOOT2 = cdrom0:\\SLUS_205.00;1\r\n", "SWAT.DAT": dave.create(swat),
           "LVLS_M2/TOWN.DAT": dave.create(level)}
    disc, work = os.path.join(TMP, "Game.ISO"), os.path.join(TMP, "work.iso")
    iso(disc, ps2)
    shutil.copyfile(disc, work)
    xb = os.path.join(TMP, "Recomp")
    os.makedirs(os.path.join(xb, "Assets", "LVLS_M2"))
    for n, b in (("RDR.exe", b"MZ"), ("CMakeCache.txt", b""), ("Assets/Default.XBE", b"XBEH" + bytes(400)),
                 ("Assets/Swat.DAT", dave.create(swat)),
                 ("Assets/LVLS_M2/Town.DAT", dave.create({k.replace(".znes", ".xznes"): v for k, v in level.items()}))):
        with open(os.path.join(xb, *n.split("/")), "wb") as f:
            f.write(b)
    home = os.path.join(TMP, "project")
    cfg.DATA_EDITOR, cfg.MODS, cfg.BACKUPS = home, os.path.join(TMP, "mods"), os.path.join(TMP, "backups")
    cfg.EXPORTS = cfg.EXTRACTED = os.path.join(TMP, "exports")
    for d in (home, cfg.MODS, cfg.BACKUPS, cfg.EXPORTS):
        os.makedirs(d, exist_ok=True)
    from rdrstudio import studio as ST
    s = ST.Studio(disc, work, None, os.path.join(TMP, "log.txt"))
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("mod.ini", "[mod]\nname=Test\n")
        z.writestr("Swat.dat/Weapons.CSV", "gun,damage\npistol,99\n")
        z.writestr("lvls_m2/town.dat/TOWN.csv", "a,b\n1,777\n")
        z.writestr("LVLS_M2/Town.dat/brandnew.txt", "new file\n")
        z.writestr("Settings/times.json", json.dumps({}))
    return s, b.getvalue(), xb


def build():
    s, mod, xb = game()
    from rdrstudio import dataeditor_more as DM, studio as ST, xboxmode
    m = DM.more(ST._data_editor(s))
    x = xboxmode.Xbox(m.de)
    x.set(platform="xbox", exe=os.path.join(xb, "rdr.EXE"), backup_asked=True)
    st = x.state()
    check("the game is known by its files", st["exe_ok"] and st["assets_ok"], st)
    print("   ", m.import_mod("Test.rdrmod", mod))
    t0 = time.time()
    x.build()
    print("    built in %.1f s" % (time.time() - t0))

    def has(rel, name):
        p = os.path.join(xb, "Assets", *rel.split("/"))
        d = dave.Dave(dave.FileBacking(p))
        e = next((e for e in d if e.name.lower() == name), None)
        return d.read(e) if e else None
    loose = {}
    for r, _d, fs in os.walk(os.path.join(xb, "mods")):
        for f in fs:
            loose[f.lower()] = open(os.path.join(r, f), "rb").read()
    print("    loose:", sorted(loose))
    check("the gun's damage", b"99" in (has("SWAT.DAT", "weapons.csv") or b""), has("SWAT.DAT", "weapons.csv"))
    check("the level's own file", b"777" in (has("LVLS_M2/TOWN.DAT", "town.csv") or b""))
    check("the new file", has("LVLS_M2/TOWN.DAT", "brandnew.txt") == b"new file\n", has("LVLS_M2/TOWN.DAT", "brandnew.txt"))
    check("what the mod has not is as it was", has("SWAT.DAT", "readme.txt") == b"stock\n")
    check("one SWAT.DAT, one level folder", sum(n.lower() == "swat.dat" for n in os.listdir(os.path.join(xb, "Assets"))) == 1
          and sum(n.lower() == "lvls_m2" for n in os.listdir(os.path.join(xb, "Assets"))) == 1,
          os.listdir(os.path.join(xb, "Assets")))
    back = os.path.join(xb, "unedited assets")
    check("the unedited game was kept", os.path.isdir(back) and sorted(os.listdir(back)))
    s.close()


if __name__ == "__main__":
    try:
        print("names")
        names()
        if os.name == "posix":
            print("the bin")
            bin_()
        print("a made-up game")
        build()
    finally:
        if "--keep" in sys.argv:
            print(TMP)
        else:
            shutil.rmtree(TMP, ignore_errors=True)
    print("%d failed" % len(BAD) if BAD else "all passed")
    sys.exit(1 if BAD else 0)
