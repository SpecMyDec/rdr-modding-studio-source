"""Zombie clips a mod brings along (2026-12-31): the crawl, the climbs out of the ground and through windows, other walks and
swings. The Studio ships none of these; a Mod exported where they are carries them (Settings/zombie_clips/ in the .rdrmod), and
the project that imports it keeps them in its zombie_clips folder:

  zombie_clips/clips/*.anim      laid over the Studio's own (zombie_swing_blob.clips)
  zombie_clips/rise/*.anim       the climbs out of the ground
  zombie_clips/windows/*.anim    climbing in at a window

Without them: no crawlers, and a zombie comes up or in on the game's own moves."""
import os
import sys

DIR = "zombie_clips"
HOME = ""                       # the project's folder (dataeditor.DataEditor sets it)
KINDS = ("clips", "rise", "windows")


def _own(kind):
    """The owner's own module's (zombie_bo3_blob.py: personal builds only), or None."""
    try:
        from . import zombie_bo3_blob as _bo3
        return getattr(_bo3, kind)()
    except (ImportError, AttributeError):
        return None


def _read(kind):
    own = _own(kind)
    if own is not None:
        return dict(own)
    out, d = {}, os.path.join(HOME, DIR, kind) if HOME else ""
    if d and os.path.isdir(d):
        for f in sorted(os.listdir(d)):
            if f.lower().endswith(".anim"):
                with open(os.path.join(d, f), "rb") as fh:
                    out[f] = fh.read()
    return out


def use(home):
    """The project open now (its folder), or its clips read in again."""
    global HOME
    HOME = home
    sv = sys.modules.get(__package__ + ".survival")
    if sv is not None:
        sv.clips_changed()


def clips():
    return _read("clips")


def rise():
    return _read("rise")


def windows():
    return _read("windows")


def packed():
    """{"clips/<file>": bytes ...} for a Mod's export, where they are the owner's module's (a project's own folder goes along
    as it is)."""
    return {"%s/%s" % (k, n): b for k in KINDS for n, b in (_own(k) or {}).items()}
