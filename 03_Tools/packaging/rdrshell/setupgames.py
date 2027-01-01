"""Set-up with one game or both (2027-01-01, the user: "people who only have Xbox or PS2 versions don't need the other").

The PS2 game skipped: the Studio reads the game through one unedited disc, so that disc is made from the Xbox game's own
files (rdrstudio/xboxbase.py) and set as both the original and the working disc. It is never written: every edit goes to
the mod's folders and Build makes the Xbox game's files from them, as it always did with Game: Xbox picked. The Xbox
game skipped: nothing of it is asked for again until Game: Xbox is picked.

No window and no dialogs here, so the whole of it can be run by a test. shell.py opens the dialogs.
"""

import json
import os
import shutil

from rdrshell import paths

GB = 1 << 30
NEED = 2 * GB                                               # the disc (1.1 GB) and room to work


def _base():
    from rdrstudio import xboxbase
    return xboxbase


def xbox_only(s):
    v = s.get("vanilla_iso") or ""
    try:
        return bool(v) and _base().is_stand_in(v)
    except Exception:                                      # noqa: BLE001
        return False


# ------------------------------------------------------------------- the Xbox game's folder

def describe_xbox(path):
    """{ok, path, exe, assets, message} of a folder (or an RDR.exe) the user picked."""
    path = os.path.normpath(str(path or "").strip().strip('"'))
    if os.path.isfile(path):
        path = os.path.dirname(path)
    if not os.path.isdir(path):
        return {"ok": False, "path": path, "message": "That folder is not there."}
    B = _base()
    # the recomp's folder itself, its assets folder, or a folder with either in it
    for d in [path, os.path.dirname(path)] + sorted(os.path.join(path, x) for x in os.listdir(path)
                                                    if os.path.isdir(os.path.join(path, x)))[:60]:
        exe, assets = os.path.join(d, "RDR.exe"), os.path.join(d, "assets")
        if os.path.isfile(exe) and not B.problem(assets):
            return {"ok": True, "path": d, "exe": exe, "assets": assets,
                    "message": "The Xbox recomp (RDR.exe) and the game's files: good."}
    if os.path.isfile(os.path.join(path, "RDR.exe")):
        return {"ok": False, "path": path,
                "message": "RDR.exe is here, but the game's files are not complete in its assets folder (swat.dat, "
                           "front.dat and the lvls_ folders). Start the recomp once and let it set itself up, or put "
                           "your game's files there, then choose the folder again."}
    if not B.problem(path):
        return {"ok": True, "path": path, "exe": "", "assets": path,
                "message": "The Xbox game's files, without the recomp's RDR.exe: you can edit, but Build and Play need "
                           "the recomp (Settings > Xbox recomp, later)."}
    return {"ok": False, "path": path,
            "message": "That folder has neither the recomp's RDR.exe nor the Xbox game's files (swat.dat, front.dat, "
                       "the lvls_ folders). Choose the folder RDR.exe is in."}


def find_xbox(s):
    """The Xbox game set before, or the recomp in its usual places; None when neither is there."""
    g = _read_game(s)
    tries = [os.path.dirname(g["exe"])] if g.get("exe") else []
    tries += [g["assets"]] if g.get("assets") else []
    try:
        from rdrstudio.xboxmode import default_exe
        if default_exe():
            tries.append(os.path.dirname(default_exe()))
    except Exception:                                      # noqa: BLE001
        pass
    for p in tries:
        d = describe_xbox(p)
        if d["ok"]:
            return d
    return None


# ------------------------------------------------------------------- the settings it goes in

def home(s):
    """The Data Editor's folder (the mod), as pendingrebuild.data_editor_home gives it."""
    return s.get("data_editor_dir") or os.path.join(os.path.dirname(os.path.abspath(s["working_iso"])), "data_editor")


def _game_file(s):
    return os.path.join(home(s), "xbox_game.json")


def _read_game(s):
    try:
        with open(_game_file(s), encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _write_game(s, **kw):
    d = dict(_read_game(s), **kw)
    os.makedirs(home(s), exist_ok=True)
    tmp = _game_file(s) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1)
    os.replace(tmp, _game_file(s))


def use_xbox(s, path, platform=None):
    """The Xbox game set beside the PS2 one (or alone: platform 'xbox')."""
    d = describe_xbox(path)
    if not d["ok"]:
        return d
    kw = {"exe": d["exe"]}
    # an assets folder beside RDR.exe is found by itself
    kw["assets"] = "" if d["exe"] else d["assets"]
    if platform:
        kw["platform"] = platform
    try:
        _write_game(s, **kw)
    except OSError as ex:
        return dict(d, ok=False, message="The Studio could not save that: %s" % ex)
    return d


def before_change(s):
    """The mod stays where it is when the discs change: its folder is named by the working disc's when none is set."""
    old = s.get("vanilla_iso") or ""
    if old and not s.get("data_editor_dir") and os.path.isdir(home(s)):
        s["data_editor_dir"] = home(s)
    if old and xbox_only(s):
        s["stand_in"] = old


def state(s):
    """What the set-up page opens with."""
    again = s.get("setup_again") or ""
    return {"again": again if _has_discs(s) else "",
            "note": "Your mod is kept. So far it was made with the Xbox game alone: shipped levels you changed in the 3D "
                    "editor keep the Xbox's numbering, so check those on the PS2 after the first build."}


def _has_discs(s):
    return all(s.get(k) and os.path.isfile(s[k]) for k in ("vanilla_iso", "working_iso"))


def finish(s):
    """Set-up is done: the next start opens the Studio, and a stand-in disc no longer used is removed."""
    s.pop("setup_again", None)
    old = s.pop("stand_in", "")
    if old and os.path.normcase(old) != os.path.normcase(s.get("vanilla_iso") or ""):
        try:
            if _base().is_stand_in(old):                   # only ever a file this page made
                os.remove(old)
                os.remove(old + ".json")
        except OSError:
            pass
    paths.save(s)


def cancel(s):
    s.pop("setup_again", None)
    paths.save(s)


# ------------------------------------------------------------------- the disc made from the Xbox game

def _free(d):
    while d and not os.path.isdir(d):
        up = os.path.dirname(d)
        if up == d:
            break
        d = up
    try:
        return shutil.disk_usage(d).free
    except OSError:
        return 0


def work_info(s, path, folder=""):
    """Where the disc goes: the place it is in already, else beside the recomp's folder (not in it: a new version of the
    recomp may replace that), else the app's own folder."""
    if not folder:
        v = s.get("vanilla_iso") or ""
        if v and xbox_only(s):
            folder = os.path.dirname(v)
        else:
            d = describe_xbox(path)
            near = os.path.join(os.path.dirname(d.get("path") or path), "RDR Modding Studio")
            folder = near if _free(near) > 3 * GB else os.path.join(paths.APP_DIR, "working")
    free = _free(folder)
    return {"dir": folder, "path": os.path.join(folder, "RDR_FROM_XBOX.iso"),
            "free": "%.1f GB free on %s -- 1.1 GB needed" % (free / GB, os.path.splitdrive(folder)[0] or folder)}


def make(s, path, folder, push):
    """The unedited disc made from the Xbox game, and the Studio set up on it. push(percent, text); -1: it failed, in
    words. -> True when done."""
    B = _base()
    d = describe_xbox(path)
    if not d["ok"]:
        push(-1, d["message"])
        return False
    iso = os.path.join(folder, "RDR_FROM_XBOX.iso")
    # the unedited copy of the game's files when there is one: mods built into the game are not taken for the game
    clean = os.path.join(os.path.dirname(d["assets"]), "unedited assets")
    given = _read_game(s).get("backup") or ""
    source = next((x for x in (given, clean) if x and not B.problem(x)), d["assets"])
    try:
        os.makedirs(folder, exist_ok=True)
        have = B.info(iso)
        if not (have and have.get("stamp") == B.stamp(source) and have.get("version") == B.VERSION):
            if _free(folder) < NEED:
                raise OSError(28, "no room")
            B.make(source, iso, lambda part, text: push(min(99.0, 100.0 * part), "%d%%  --  %s" % (100 * part, text)))
        before_change(s)
        s["vanilla_iso"] = s["working_iso"] = iso
        s["pcsx2_exe"] = s.get("pcsx2_exe") or ""
        paths.ensure_dirs(s)
        r = use_xbox(s, path, platform="xbox")
        if not r["ok"]:
            raise ValueError(r["message"])
        if s.get("stand_in") == iso:
            s.pop("stand_in")
        paths.save(s)
        push(100, "The Studio has read the Xbox game.")
        return True
    except OSError as ex:
        if getattr(ex, "errno", None) == 28:
            why = "The drive has not enough room (about 2 GB are needed while it works). Choose another place."
        elif isinstance(ex, PermissionError):
            why = "That folder may not be written. Choose one under Documents, or on another drive."
        else:
            why = "It did not finish: %s" % ex
    except Exception as ex:                                # noqa: BLE001
        why = "It did not finish: %s" % (str(ex).strip() or ex.__class__.__name__)
    push(-1, why)
    return False
