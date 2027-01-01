"""RDR Modding Studio -- local web app backend.

Serves a JSON API over the toolkit plus the three.js front end in web/.
Stdlib only. Binds to 127.0.0.1 so nothing is exposed off the machine.

    python RDR_Studio.py
"""

import base64
import json
import mimetypes
import os
import posixpath
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse
import zipfile
from typing import Any
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .dave import SlotOverflow
from . import iso9660
from . import frontmenu
# `api` is imported at module level for DiscLocked, which Session.write
# raises. api imports json and time and nothing of ours, so there is no
# cycle; the older `from . import api` inside a handler stays as it was.
from . import api
from .game import Game
from .journal import Journal, apply_mod, read_mod
from .level import Level, list_levels
from .scene import splice
from . import config as cfg

mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("application/javascript", ".mjs")

HANDOVER_GRACE = 90.0    # seconds to let the emulator open the ISO

def _app_root():
    """The directory the app's own files sit in, frozen or not.

    PyInstaller unpacks the bundle somewhere else entirely and leaves
    `__file__` pointing inside it, so paths built by walking up from this
    module resolve one directory above the bundle and silently miss. That is
    not a crash -- it is a tab that renders empty, which is how the Roadmap
    was lost in the first frozen build and not noticed until someone opened
    the one tab that needed it.

    `sys._MEIPASS` is PyInstaller's own answer to the question and is present
    only when frozen, so the unfrozen path is unchanged.
    """
    import sys
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return base
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def resource(*parts):
    """A file shipped alongside the app. Tries the bundle, then the repo.

    Both are checked because the layouts genuinely differ: a frozen build
    flattens `03_Tools/web` to `web`, while the repo keeps `ROADMAP.md` one
    level ABOVE `03_Tools`. Returning the first path that exists means one
    helper serves both without either having to know about the other.
    """
    root = _app_root()
    candidates = [os.path.join(root, *parts),
                  os.path.join(root, "..", *parts)]
    for path in candidates:
        if os.path.exists(path):
            return os.path.abspath(path)
    return os.path.abspath(candidates[0])


WEB_ROOT = resource("web")

# The environment a level is wrapped in, grouped the way you would think
# about changing it rather than by file extension. Every one of these is
# plain text and editable field-by-field -- see props.py.
# One-click looks. Each names fields by (extension, field path) so a preset
# works on any level -- the actual filenames differ per area. Values are
# written with the same 6-decimal formatting the game's own tools used, so a
# diff of a preset-touched file reads like the original.
#
# `.lgt` Ambient is the colour every surface is multiplied by; `.fog`
# ColorStart/ColorEnd and ClampDist are the haze the world fades into.
def _swap_chunk(bundle, index, new_chunk):
    """The bundle's bytes with one chunk replaced. Every edit here is
    length-preserving, so the header's offsets all stay valid."""
    c = bundle.chunks[index]
    data = bytearray(bundle.data)
    data[c.offset:c.offset + c.size] = new_chunk
    return bytes(data)


def _ops_fn(ops, pivot):
    """One world-space function for a geom_edit/mass_edit op list about `pivot`."""
    import math
    from . import turn3
    steps = []
    ax, ay, az = pivot
    for st in ops or []:
        k = st.get("op")
        if k == "translate":
            steps.append(("t", float(st.get("x", 0)), float(st.get("y", 0)),
                          float(st.get("z", 0))))
        elif k == "scale":
            sx = float(st.get("x", 1))
            steps.append(("s", sx, float(st.get("y", sx)), float(st.get("z", sx))))
        elif k == "rotate_y":
            rad = math.radians(float(st.get("deg", 0)))
            steps.append(("r", math.cos(rad), math.sin(rad), 0.0))
        elif k == "tilt":
            steps.append(("m", turn3.about(turn3.tilt(float(st.get("x", 0)), float(st.get("z", 0))), pivot), 0.0, 0.0))

    def fn(x, y, z):
        for k, a, b, c in steps:
            if k == "t":
                x, y, z = x + a, y + b, z + c
            elif k == "s":
                x, y, z = ax + (x - ax) * a, ay + (y - ay) * b, az + (z - az) * c
            elif k == "m":
                x, y, z = a(x, y, z)
            else:
                x, z = (ax + (x - ax) * a + (z - az) * b,
                        az - (x - ax) * b + (z - az) * a)
        return (x, y, z)
    return fn


def _follow_blob(s, body, lvl, blob, moves):
    """Collision inside MERGED shells follows moved models (collparts).

    `moves` = [(live zone uids, world fn)]. Pieces are claimed on the STOCK
    level and written into `blob` (the live bundle). -> (blob, info). The blob
    comes back untouched when nothing was claimed or the result will not fit;
    `info` says which."""
    from . import collparts, custcoll, rsc as RSC
    info = dict(pieces=0, faces=0, shells=0, skipped=[], nofit=False)
    try:
        stock = Level(s.vanilla, body["archive"], manifest=body.get("manifest"),
                      area=body.get("area"))
        vr = stock._load_rsc()
        if vr is None:
            return blob, info
        by = {}
        for n in stock.nodes:
            if n.kind == "zone":
                by.setdefault(n.name, []).append(n)
        smoves = []
        for uids, fn in moves:
            su = []
            for u in uids:
                c = by.get(lvl.by_uid(u).name) or []
                if len(c) == 1 and c[0].uid not in su:
                    su.append(c[0].uid)
            if su:
                smoves.append((su, fn, uids))
        if not smoves:
            return blob, info
        link = stock.links()
        skip = set()
        for n in stock.nodes:
            if n.kind == "bound" and (n.uid in link
                                      or any(abs(v) > 1e-6 for v in n.xyz())):
                bi = custcoll._res_index(n)
                if bi:
                    skip.add(bi - 1)
        live = RSC.Rsc(blob, lvl.rsc_name)
        # The collision goes where the drawn model REALLY is now: the map is
        # measured stock model -> live model (node position + vertices), so a
        # drag after a reshape, or two reshapes in a row, add up. The caller's
        # own `fn` is kept when it already agrees (exact), or when the model
        # cannot be measured.
        fitted = []
        for su, fn, uids in smoves:
            try:
                for u in uids:
                    ln = lvl.by_uid(u)
                    c = by.get(ln.name) or []
                    if len(c) != 1:
                        continue
                    P = collparts.world_verts(vr, c[0])
                    Q = collparts.world_verts(live, ln)
                    ft = collparts.fit_xform(P, Q) if P and Q else None
                    if ft:
                        g = ft[0]
                        if any(max(abs(a - b) for a, b in zip(g(*p), fn(*p))) > 0.005
                               for p in P[::max(1, len(P) // 64)]):
                            fn = g
                            info["measured"] = info.get("measured", 0) + 1
                    break
            except Exception as ex:
                info["measure_error"] = "%s: %s" % (type(ex).__name__, ex)
            fitted.append((su, fn))
        out, finfo = collparts.follow(stock, vr, live, fitted, skip=skip)
        info.update(finfo)
        if not out:
            return blob, info
        nb = blob
        for ci, b in out.items():
            nb = RSC.replace_chunk(nb, ci, b, lvl.rsc_name)
        if not s.disc.archive(body["archive"]).would_fit(lvl.rsc_name, nb)["fits"]:
            info["nofit"] = True
            info["shells"] = 0
            return blob, info
        return nb, info
    except Exception as ex:           # never let the follow break the move
        info["error"] = "%s: %s" % (type(ex).__name__, ex)
        info["shells"] = 0
        return blob, info


def _follow_note(info):
    if not info:
        return None
    if info.get("nofit"):
        return ("Its collision was NOT moved: the rebuilt collision does not "
                "fit this level's file. The old collision is still at the old place.")
    if info.get("error"):
        return "Its collision was NOT moved (%s)." % info["error"]
    if info.get("shells"):
        t = "Collision moved with it (%d piece(s), %d faces)." % (
            info["pieces"], info["faces"])
        if info.get("skipped"):
            t += " %d collision shell(s) could not be rebuilt and stayed put." % len(info["skipped"])
        return t
    if info.get("skipped"):
        return "Its collision could not be rebuilt safely and stayed where it was."
    return None


def _splice_and_write(handler, s, body, lvl, chunk, raw, out, extra=None, note=None,
                      follow=None, setinfo=None, twins=None):
    """Put a rewritten chunk back into its bundle and journal the write.

    Chunk sizes never change here -- every transform is an in-place float
    patch -- so the bundle's header offsets all stay valid and the file goes
    back into the same archive slot it came out of.
    """
    live = lvl._load_rsc()
    cur = s.disc.archive(body["archive"]).read(lvl.rsc_name)
    c = live.chunks[chunk]
    blob = bytearray(cur)
    blob[c.offset:c.offset + c.size] = out
    # Linked collision (model + collision are one thing): same-size patches to
    # other chunks of this bundle, written in the SAME undo step.
    for xi, xout in (extra or {}).items():
        xc = live.chunks[xi]
        if len(xout) != xc.size:
            raise ValueError("linked chunk %d changed size" % xi)
        blob[xc.offset:xc.offset + xc.size] = xout
    blob = bytes(blob)
    finfo = None
    if follow:
        blob, finfo = _follow_blob(s, body, lvl, blob, follow)
        fnote = _follow_note(finfo)
        if fnote:
            note = fnote if not note else note + " " + fnote
    if blob == cur:
        return handler._send(200, dict(ok=True, changed=False,
                                       note="no net change"))
    if body.get("dry"):
        return handler._send(200, dict(dry=True, bytes=len(blob),
                                       same_size=len(blob) == len(cur),
                                       collision_note=note, set=setinfo,
                                       collision=finfo))
    label = "move %s" % (body.get("label") or ("chunk %d" % chunk))
    used, slot = s.write(body["archive"], lvl.rsc_name, bytes(blob), label)
    s.note("%s :: geometry %s (%d/%d bytes)"
           % (body["archive"], body.get("label") or chunk, used, slot))
    res = dict(ok=True, changed=True, used=used, slot=slot)
    if extra:
        res["collision_moved"] = sorted(extra) if twins is None else twins
    if finfo:
        res["collision"] = finfo
    if setinfo:
        res["set"] = setinfo
    if note:
        res["collision_note"] = note
    return handler._send(200, res)


def _linked_twin_edit(s, lvl, vr, chunk, ops, about):
    """A drawn surface's linked collision, moved by the SAME ops and pivot.

    -> (extra {bound chunk: new bytes}, note). The twin is derived from STOCK
    like the model is (no drift). Skips, with a plain reason, when the model
    has no single twin or the twin was replaced by a custom shell.
    """
    import math
    from . import boundmove, custcoll
    z = custcoll.zone_for_chunk(lvl, chunk)
    if z is None:
        return {}, "This surface is not a named object, so it has no linked collision."
    partner = lvl.links().get(z.uid)
    if partner is None:
        return {}, lvl.collision_status(z.uid)["note"]
    bi = custcoll._res_index(lvl.by_uid(partner))
    if bi is None or not (0 < bi <= len(vr.chunks)) or vr.chunks[bi - 1].tag != "BND0":
        return {}, "Its collision shell is not in this level's bundle."
    cur = lvl._load_rsc()
    if cur is not None and bi - 1 < len(cur.chunks) \
            and len(cur.raw(bi - 1)) != len(vr.raw(bi - 1)):
        return {}, ("Its collision was replaced by a generated box; it was left "
                    "where it is. Re-import the model to refit it.")
    raw = vr.raw(bi - 1)
    out = raw
    try:
        for step in ops:
            k = step.get("op")
            if k == "translate":
                out = boundmove.translate(out, float(step.get("x", 0)),
                                          float(step.get("y", 0)), float(step.get("z", 0)))
            elif k == "scale":
                out = boundmove.scale(out, float(step.get("x", 1)),
                                      float(step.get("y", step.get("x", 1))),
                                      float(step.get("z", step.get("x", 1))), about=about)
            elif k == "rotate_y":
                out = boundmove.rotate_y(out, math.radians(float(step.get("deg", 0))),
                                         about=about)
            elif k == "tilt":
                out = boundmove.tilt(out, float(step.get("x", 0)), float(step.get("z", 0)), about=about)
    except boundmove.NotEditable as ex:
        return {}, "Its collision could not be moved safely: %s" % ex
    if out != raw and any(v is False for v in boundmove.audit(out).values()):
        return {}, "Its moved collision failed the self-check, so it was left alone."
    return {bi - 1: out}, "Collision moved with it."


def _reread(blob, mesh):
    """Positions as they now stand in `blob`, using the mesh's own offsets.

    Chaining transforms needs each step to see what the last one wrote.
    Re-decoding the whole packet between steps would work too, but the
    offsets are already known and cannot have moved -- nothing about an
    in-place float patch changes the packet's structure.
    """
    import struct
    return [struct.unpack_from("<3f", blob, o) for o in mesh["voff"]]


ENV_PRESETS = {
    "night": {
        "label": "Night",
        "note": "Deep blue ambient and a close, dark haze.",
        "lgt": {"Ambient": "0.090000\t0.100000\t0.160000",
                "AmbientScale": "1.000000"},
        "fog": {"ColorStart": "0.040000\t0.055000\t0.110000",
                "ColorEnd": "0.040000\t0.055000\t0.110000",
                "Enable": "1"},
    },
    "dusk": {
        "label": "Golden hour",
        "note": "Warm low sun, orange haze.",
        "lgt": {"Ambient": "0.480000\t0.360000\t0.240000",
                "AmbientScale": "1.000000"},
        "fog": {"ColorStart": "0.640000\t0.400000\t0.220000",
                "ColorEnd": "0.640000\t0.400000\t0.220000",
                "Enable": "1"},
    },
    "overcast": {
        "label": "Overcast",
        "note": "Flat grey light, pale haze.",
        "lgt": {"Ambient": "0.400000\t0.400000\t0.420000",
                "AmbientScale": "1.000000"},
        "fog": {"ColorStart": "0.660000\t0.670000\t0.700000",
                "ColorEnd": "0.660000\t0.670000\t0.700000",
                "Enable": "1"},
    },
    "clear": {
        "label": "Clear the haze",
        "note": "Turns fog off so you can see the whole map.",
        "fog": {"Enable": "0"},
    },
    "bright": {
        "label": "Full bright",
        "note": "Ambient at 1.0 -- shows the raw art with no baked tint.",
        "lgt": {"Ambient": "1.000000\t1.000000\t1.000000",
                "AmbientScale": "1.000000"},
    },
}

ENV_GROUPS = [
    ("Lighting", {"lgt", "glows", "flares", "shadows"}),
    ("Atmosphere", {"fog", "sky", "fade", "film", "dst"}),
    ("Weather", {"rain", "snow", "wind"}),
    ("Water", {"water", "gls"}),
    ("Ground cover", {"grass", "grasp", "til"}),
    ("Detail distance", {"lod", "accu"}),
    ("Particles", {"ptx", "swptx", "swptxset", "swptxemitter", "fx", "fxcr",
                   "glassfx"}),
    ("Physics", {"pmtl", "phys", "ecs", "ebox"}),
    ("Cameras & paths", {"cam", "paths", "nav", "aisp", "sneak"}),
    ("Vehicles", {"veh", "trn", "wheels", "znv"}),
    ("Audio", {"audbox", "vsnd", "swaudio", "animsnd"}),
    ("Rules & rewards", {"inv", "pow", "duel", "ntr", "flags", "sub"}),
]

# Extensions we know are human-readable text.
TEXT_EXTS = {
    "lvl", "spwn", "enm", "enemies", "bnds", "znes", "bxes", "lnes", "guns",
    "cr", "plyr", "tbl", "csv", "txt", "swui", "hud", "duel", "flags", "gait",
    "xls", "cfg", "ini", "dam", "hot", "ars", "em", "cm", "reigns",
}
# Not "rnt": it is a binary name table ("RNT0", offsets, then names -- see
# rsc.parse_rnt), and listed here it opened in the text editor as garbage.


class _Picks(list):
    """A part list that also remembers how many body LODs exist."""
    body_count = 1


def _bank_read(s, arc, name):
    """A sound bank file as the Studio has it now: the mod's .dat folder copy (with Game: Xbox picked an edit waiting
    for the PS2's "Sync to PS2"; with PS2 the disc's mirror) before the working disc's -- so Media > Audio lists / plays what was just put in, and a
    second edit of the bank builds on the first."""
    try:
        de = _data_editor_for(s)
        if de is not None:
            p = os.path.join(de.mods, *arc.lower().split("/"), *name.replace("\\", "/").lower().split("/"))
            if os.path.isfile(p):
                with open(p, "rb") as fh:
                    return fh.read()
    except Exception:                                       # noqa: BLE001
        pass
    return s.disc.read(arc, name)


_ROOM = {}


def _bank_room(s, bd_name):
    """How long a bank may be on the PS2 -> ({stock, limit, room}, tightest level). A level keeps its banks one after
    another in sound memory (xsound.SPU_SHARED_BANKS: snd_00..03 first, ending at 0x13A5E4 with the game's own; then
    every bank the level's .dat has a snd_<n>.csv for), and Ranch's end at 0x1FCBB4 with nothing over (measured from
    savestates 2026-11-30; sher70 did not load with snd_03 378 KB longer). So: the game's own size plus the room the
    tightest level that loads the bank leaves (for snd_00..03: every level's, and Ranch leaves none)."""
    from . import xsound
    v = s.vanilla
    key = (id(v), bd_name.lower())
    if key in _ROOM:
        return _ROOM[key]
    sizes = _ROOM.get((id(v), "*sizes"))
    if sizes is None:
        sizes = {}
        for e in v.archive("BANKS.DAT"):
            if e.name.lower().endswith(".bd"):
                sizes[e.name.lower()] = len(v.read("BANKS.DAT", e.name))
        _ROOM[(id(v), "*sizes")] = sizes
    top, shared_end = 0x1FCBB4, 0x13A5E4
    per = _ROOM.get((id(v), "*levels"))
    if per is None:
        per = {}
        for n, arcs in v.build_index().items():
            if n.startswith("snd_") and n.endswith(".csv") and not n.startswith("snd_cfg"):
                for a in arcs:
                    if a.upper().startswith("LVLS"):
                        per.setdefault(a, []).append(n[:-4] + ".bd")
        _ROOM[(id(v), "*levels")] = per
    best = (None, None)
    for arc in sorted(per):
        banks = per[arc]
        if bd_name.lower() not in banks:
            continue
        lvl = sum(sizes.get(b, 0) for b in banks if b not in xsound.SPU_SHARED_BANKS and b != "snd_50.bd")
        room = max(0, top - shared_end - lvl)
        if best[0] is None or room < best[0]:
            best = (room, arc.rsplit("/", 1)[-1].rsplit(".", 1)[0])
    stock = sizes.get(bd_name.lower())
    if stock is None:
        raise ValueError("no %s in the game" % bd_name)
    room = best[0] or 0
    out = ({"stock": stock, "limit": stock + room, "room": room}, best[1])
    _ROOM[key] = out
    return out


def _sound_memory_check(s):
    """Before a PS2 build (Sync to PS2): every level whose sound banks, as the build will put them on (the mod's copy,
    else the working disc's: _bank_read), no longer fit its sound memory -- whatever changed them (Xbox sounds, a
    replaced sound, a bank copied in). The banks a level loads share its room (_bank_room's model: snd_00..03 first,
    then the level's own, up to 0x1FCBB4), so two banks that each fit can be too much together. A level the model
    puts over already with the game's own banks keeps that as its limit. -> [{level, archive, over, banks: [[bank,
    grown]]}], fullest first."""
    from . import xsound
    v = s.vanilla
    _bank_room(s, "snd_03.bd")                              # the game's bank sizes and each level's banks, cached
    sizes = _ROOM[(id(v), "*sizes")]
    per = _ROOM[(id(v), "*levels")]
    names = {e.name.lower(): e.name for e in v.archive("BANKS.DAT")}
    now = {}
    for b, stock in sizes.items():
        try:
            n = len(_bank_read(s, "BANKS.DAT", names.get(b, b)))
        except Exception:                                   # noqa: BLE001
            continue
        if n != stock:
            now[b] = n
    if not now:
        return []
    top, shared_end = 0x1FCBB4, 0x13A5E4
    shared = [b for b in xsound.SPU_SHARED_BANKS if b in now]
    shared_grow = sum(now[b] - sizes[b] for b in shared)
    out = []
    for arc, banks in sorted(per.items()):
        own = [b for b in banks if b not in xsound.SPU_SHARED_BANKS and b != "snd_50.bd"]
        if not shared and not any(b in now for b in own):
            continue
        stock_used = shared_end + sum(sizes.get(b, 0) for b in own)
        used = shared_end + shared_grow + sum(now.get(b, sizes.get(b, 0)) for b in own)
        limit = max(top, stock_used)
        if used > limit:
            grown = [[b, now[b] - sizes[b]] for b in list(xsound.SPU_SHARED_BANKS) + own if b in now]
            out.append(dict(level=arc.rsplit("/", 1)[-1].rsplit(".", 1)[0].lower(), archive=arc, over=used - limit,
                            banks=grown))
    out.sort(key=lambda r: -r["over"])
    return out


def _bank_csv(s, bd_name):
    """The game's sound definition of a bank (snd_03.bd -> snd_03.csv: its PS2 rows and its Xbox rows), from
    SWAT.DAT / FRONT.DAT, else wherever the disc has it."""
    csv_name = bd_name.rsplit(".", 1)[0] + ".csv"
    where = []
    try:
        where = s.disc.locate(csv_name) or []
    except Exception:                                       # noqa: BLE001
        pass
    for arc in sorted(where, key=lambda a: (a.upper() not in ("SWAT.DAT", "FRONT.DAT"), a)):
        try:
            return s.disc.read(arc, csv_name).decode("latin-1")
        except Exception:                                   # noqa: BLE001
            continue
    raise ValueError("the game has no sound definition %s" % csv_name)


def _custom_clip(name):
    """One of the Studio's own clips (the zombies': zombie_swing_blob) by its file name, or None -- they reach SWAT.DAT
    only with a Zombies mode's Build, and Animations > Custom animations shows them before that."""
    try:
        from . import zombie_swing_blob as _ZS
        return _ZS.clips().get(str(name or "").lower())
    except Exception:                                       # noqa: BLE001
        return None


def _level_file_any(s, archive, name):
    """A level's file for the song select: as the editor reads it, else its .dat folder's own copy (with Game: Xbox a
    mods folder level is shown from a converted cache copy without its sound files -- 2026-11-30: Coliseum and a New
    .dat level showed no music there), else the disc of the game picked. None: none of them has it."""
    # the .dat folder's own copy FIRST: the editor's view of a mods-folder level can be a converted cache copy of it,
    # older than the folder (2026-11-30: it still said SndBegin 5600 after the folder had been given its own set, and
    # the edit went to SWAT.DAT's shared list)
    de = _data_editor_for(s)
    if de is not None and archive.upper() not in ("SWAT.DAT", "FRONT.DAT"):
        folder = os.path.join(de.mods, *archive.lower().split("/"))
        if os.path.isdir(folder):
            for f in os.listdir(folder):
                if f.lower() == name.lower():
                    with open(os.path.join(folder, f), "rb") as fh:
                        return fh.read()
    data = s._read_level_file(archive, name)
    if data is not None:
        return data
    try:
        return _side_disc(s).archive(archive).read(name)
    except Exception:                                       # noqa: BLE001
        return None


# The song select's facts (2026-11-30, the user's Xbox test and PCSX2):
#   * The game opens a sound list by name through every archive, SWAT.DAT first: a level's own copy of a list SWAT.DAT
#     also has is never read (changing the mansion's copy of snd_5699.csv changed nothing; Ranch's list played).
#   * A list SWAT.DAT does not have is read from the level's archive: snd_cfg_lvl_<level>.csv is only there for a New
#     .dat level, and a level given sound setup 600 (snd_600 / 698 / 699 only in its archive, bank snd_600 a copy of
#     Ranch's 5600 in banks.dat) loaded in PCSX2 with its own Showdown song in the game's parsed music table.
#   * The main menu's songs are snd_99.csv code 0 ("Front end mood music", PS2 and XBOX rows), in SWAT.DAT and
#     FRONT.DAT alike.
# So a mods-folder level gets its own sound set (a free number, a copy of the old one) the first time its songs change;
# a stock level's list is SWAT.DAT's, shared by every level of its number; the menu's is snd_99.csv.

_MUSIC_FREE = [600, 1000, 1300] + [n for n in range(6200, 9900, 100) if n != 8000]   # gaps in the game's numbers


def _xbox_ref_disc(s):
    """The Xbox game's files (the unedited reference copy when there is one), whichever game is picked; None."""
    try:
        from .xboxdisc import XboxDisc
        from .xboxmode import xbox as _xbox
        st = _xbox(_data_editor(s)).state()
        root = st.get('reference') or (st.get('backup') if st.get('backup_exists') else '') or st.get('assets')
        if not root or not os.path.isdir(root):
            return None
        cur = getattr(s, '_xref_disc', None)
        if cur is None or cur.root != root:
            cur = XboxDisc(root)
            s._xref_disc = cur
        return cur
    except Exception:                                       # noqa: BLE001
        return None


def _disc_names(d):
    try:
        return set(n.rsplit("/", 1)[-1].lower() for n in d.build_index())
    except Exception:                                       # noqa: BLE001
        out = set()
        try:
            for a in d.archives():
                try:
                    out |= {e.name.rsplit("/", 1)[-1].lower() for e in d.archive(a)}
                except Exception:                           # noqa: BLE001
                    pass
        except Exception:                                   # noqa: BLE001
            pass
        return out


def _snd_numbers_used(s):
    """Every sound number the games and the mod use: snd_<n>.csv / .bd / .hd / .xbd / .xhd anywhere, and every
    SndBegin of the mods folder's sound setups."""
    import re as _re
    pat = _re.compile(r"snd_(\d+)\.(csv|bd|hd|xbd|xhd)$")
    used = set()
    for d in (s.vanilla, _xbox_ref_disc(s)):
        if d is not None:
            for n in _disc_names(d):
                m = pat.match(n)
                if m:
                    used.add(int(m.group(1)))
    de = _data_editor_for(s)
    if de is not None and os.path.isdir(de.mods):
        for root, _dirs, files in os.walk(de.mods):
            for f in files:
                low = f.lower()
                m = pat.match(low)
                if m:
                    used.add(int(m.group(1)))
                if low.startswith("snd_cfg") and low.endswith(".csv"):
                    try:
                        mm = _re.search(r"SndBegin\s*,\s*(\d+)", open(os.path.join(root, f), "rb").read().decode("latin-1"))
                        if mm:
                            used.add(int(mm.group(1)))
                    except OSError:
                        pass
    return used


def _on_a_disc(s, archive):
    """Whether either game ships `archive` (a stock level, or Coliseum on the Xbox): its own lists stay on the disc,
    so it is never given a sound set of its own."""
    for d in (s.vanilla, _xbox_ref_disc(s)):
        try:
            if d is not None and archive.upper() in {a.upper() for a in d.archives()}:
                return True
        except Exception:                                   # noqa: BLE001
            pass
    return False


def _swat_has(s, name):
    """Whether the game finds `name` in SWAT.DAT (the mod's swat.dat folder or the disc of the game picked)."""
    de = _data_editor_for(s)
    if de is not None and os.path.isfile(os.path.join(de.mods, "swat.dat", name.lower())):
        return True
    try:
        _side_disc(s).archive("SWAT.DAT").read(name)
        return True
    except Exception:                                       # noqa: BLE001
        return False


def _music_rows(text):
    cols, rows = None, []
    for i, line in enumerate(text.split("\r\n" if "\r\n" in text else "\n")):    # as _level_music_set splits it
        cells = line.split(",")
        if cells and cells[0].strip().upper() == "SAMPLES":
            cols = [c.strip().lower() for c in cells]
            continue
        if cols is None or not cells[0].strip() or cells[0].lstrip().startswith(("#", '"#')) or \
                len(cells) < len(cols) - 1:
            continue

        def cell(k, cells=cells):
            j = cols.index(k) if k in cols else -1
            return cells[j].strip() if 0 <= j < len(cells) else ""
        try:
            code = int(cell("code"))
        except ValueError:
            continue
        rows.append(dict(line=i, code=code, stream=cells[0].strip(), vol=cell("vol"), loop=cell("loop") == "1",
                         comment=cell("comment"), platform=cell("platform")))
    return rows


def _level_music(s, archive, area=None):
    """A level's music list, as the Music tab shows it: snd_cfg_<lvl>.csv says SndBegin B, and snd_<B+99>.csv lists
    the music streams by code (1-9 the story waves, 50 / 51 Showdown's song and its end) -- the copy the game reads
    (SWAT.DAT's when it has one, else the level's own). FRONT.DAT: the main menu's songs (snd_99.csv, code 0).
    -> dict (rows: line, code, stream, vol, loop, comment, platform; reads 'swat' / 'level'; own: a mods-folder level,
    which gets its own sound set when its songs change)."""
    import re as _re
    if archive.upper() == "FRONT.DAT":
        data = _level_file_any(s, "SWAT.DAT", "snd_99.csv")
        if data is None:
            raise ValueError("the game has no snd_99.csv (the main menu's songs)")
        return dict(archive=archive, level="front", config="", begin=None, file="snd_99.csv", front=True,
                    reads="swat", own=False, rows=[r for r in _music_rows(data.decode("latin-1")) if r["code"] == 0])
    lv = s.level(archive, area=area or None)
    stem = (getattr(lv, "lvl_file", "") or "").rsplit("/", 1)[-1]
    stem = stem[:-4] if stem.lower().endswith(".lvl") else stem
    if not stem:
        raise ValueError("%s has no .lvl, so it has no sound setup" % archive)
    cfg = "snd_cfg_%s.csv" % stem.lower()
    raw = _level_file_any(s, archive, cfg)
    if raw is None:
        raise ValueError("%s has no %s of its own (its sound setup)" % (archive, cfg))
    m = _re.search(r"SndBegin\s*,\s*(\d+)", raw.decode("latin-1"))
    if not m:
        raise ValueError("%s names no SndBegin" % cfg)
    begin = int(m.group(1))
    name = "snd_%d.csv" % (begin + 99)
    de = _data_editor_for(s)
    own = de is not None and os.path.isdir(os.path.join(de.mods, *archive.lower().split("/"))) and \
        not _on_a_disc(s, archive)
    reads = "swat" if _swat_has(s, name) else "level"
    data = _level_file_any(s, "SWAT.DAT", name) if reads == "swat" else _level_file_any(s, archive, name)
    if data is None:
        return dict(archive=archive, level=stem, config=cfg, begin=begin, file=name, rows=[], reads=reads, own=own,
                    note="this level has no music list (%s)" % name)
    return dict(archive=archive, level=stem, config=cfg, begin=begin, file=name, reads=reads, own=own,
                rows=_music_rows(data.decode("latin-1")), showdown=bool(_re.match(r"LVLS_M[24]/", archive.upper())))


def _own_sound_set(s, archive, info):
    """A mods-folder level (and its other Showdown half) given a sound set of its own: a free number N, its sound
    setup saying SndBegin N, its lists snd_<N> / <N+98> / <N+99>.csv copies of the old ones, its bank a copy of the
    old one (PS2: banks.dat snd_<N>.bd / .hd in the mod; Xbox: snd_<N>.xbd / .xhd in the level's folder). Sound memory
    stays as it was (the same bank). -> (N, notes)."""
    import re as _re
    de = _data_editor_for(s)
    old = info["begin"]
    arcs = [archive]
    pm = s._mp_partner(archive, info["config"])
    if pm is not None:
        arcs.append(pm[0])
    folders = [(a, os.path.join(de.mods, *a.lower().split("/"))) for a in arcs]
    folders = [(a, f) for a, f in folders if os.path.isdir(f)]
    used = _snd_numbers_used(s)
    new = next((n for n in _MUSIC_FREE if not ({n, n + 98, n + 99} & used)), None)
    if new is None:
        raise ValueError("no free sound number left for a level's own songs")
    # the bank, both games' copies
    ps2 = {}
    banks = os.path.join(de.mods, "banks.dat")
    for ext in ("bd", "hd"):
        nm = "snd_%d.%s" % (old, ext)
        p = os.path.join(banks, nm)
        if os.path.isfile(p):
            ps2[ext] = open(p, "rb").read()
            continue
        for g in (s.game, s.vanilla):
            if g is None:
                continue
            try:
                ps2[ext] = g.archive("BANKS.DAT").read(nm)
                break
            except Exception:                               # noqa: BLE001
                continue
    if len(ps2) != 2:
        raise ValueError("the PS2's bank snd_%d is not in banks.dat: its songs can not be made its own" % old)
    xb = {}
    group = archive.lower().split("/")[0]
    for a, f in folders:
        for ext in ("xbd", "xhd"):
            p = os.path.join(f, "snd_%d.%s" % (old, ext))
            if ext not in xb and os.path.isfile(p):
                xb[ext] = open(p, "rb").read()
    xd = _xbox_ref_disc(s)
    if len(xb) != 2 and xd is not None:
        try:
            cands = [a for a in xd.archives() if a.lower().startswith(group + "/")] + list(xd.archives())
        except Exception:                                   # noqa: BLE001
            cands = []
        for a in cands:
            try:
                got = {ext: xd.archive(a).read("snd_%d.%s" % (old, ext)) for ext in ("xbd", "xhd")}
            except Exception:                               # noqa: BLE001
                continue
            xb = got
            break
    notes = []
    os.makedirs(banks, exist_ok=True)
    for ext, d in ps2.items():
        with open(os.path.join(banks, "snd_%d.%s" % (new, ext)), "wb") as fh:
            fh.write(d)
    for a, f in folders:
        names = {x.lower(): x for x in os.listdir(f)}
        cfgs = [x for x in names if x.startswith("snd_cfg") and x.endswith(".csv")]
        for k in (0, 98, 99):
            on, nn = "snd_%d.csv" % (old + k), "snd_%d.csv" % (new + k)
            d = _level_file_any(s, a, on)
            if d is None and _swat_has(s, on):
                d = _level_file_any(s, "SWAT.DAT", on)
            if d is None:
                continue
            with open(os.path.join(f, nn), "wb") as fh:
                fh.write(d)
            if on in names:
                os.remove(os.path.join(f, names[on]))
        for c in cfgs:
            t = open(os.path.join(f, names[c]), "rb").read().decode("latin-1")
            t = _re.sub(r"SndBegin\s*,\s*\d+", "SndBegin,%d" % new, t, count=1)
            with open(os.path.join(f, names[c]), "wb") as fh:
                fh.write(t.encode("latin-1"))
        for ext, d in xb.items():
            with open(os.path.join(f, "snd_%d.%s" % (new, ext)), "wb") as fh:
                fh.write(d)
            on = "snd_%d.%s" % (old, ext)
            if on in names:
                os.remove(os.path.join(f, names[on]))
        try:
            s._drop_level(a)
        except Exception:                                   # noqa: BLE001
            pass
    if len(xb) != 2:
        notes.append("the Xbox bank snd_%d was not found: on the Xbox this level has no sound effects of its own" % old)
    try:
        s._side_cache_clear()
    except Exception:                                       # noqa: BLE001
        pass
    notes.append("gave %s its own sound set %d (a copy of %d, so its songs are its own; Ranch and the others keep "
                 "theirs)" % (" and ".join(a.split("/")[-1].lower() for a, _f in folders), new, old))
    return new, notes


def _music_edit(info, data, changes, known):
    nl = "\r\n" if b"\r\n" in data else "\n"
    lines = data.decode("latin-1").split(nl)
    head = next((ln for ln in lines if ln.split(",")[0].strip().upper() == "SAMPLES"), "")
    cols = [c.strip().lower() for c in head.split(",")]
    vol_at = cols.index("vol") if "vol" in cols else -1
    by_code = {}
    for r in info["rows"]:
        by_code.setdefault(r["code"], []).append(r)
    done = []
    for ch in changes or []:
        try:
            code = int(ch.get("code"))
        except (TypeError, ValueError):
            continue
        targets = by_code.get(code, [])
        if ch.get("line") not in (None, ""):
            targets = [r for r in targets if r["line"] == int(ch["line"])]
        for r in targets:
            cells = lines[r["line"]].split(",")
            label = r["comment"] or "code %d" % code
            new = (ch.get("stream") or "").strip()
            if new:
                new = new[:-4] if new.lower().endswith(".stm") else new
                if not all(c.isalnum() or c in "_-" for c in new):
                    raise ValueError("%r is not a stream name" % new)
                if known is not None and (new.lower() + ".stm") not in known:
                    raise ValueError("the game has no stream %s" % new)
                if new.lower() != cells[0].strip().lower():
                    done.append("%s: %s -> %s" % (label, cells[0].strip(), new))
                    cells[0] = new
            if ch.get("vol") not in (None, "") and vol_at >= 0:
                v = max(0, min(127, int(ch["vol"])))
                if vol_at < len(cells) and cells[vol_at].strip() != str(v):
                    done.append("%s: volume %s -> %d" % (label, cells[vol_at].strip(), v))
                    cells[vol_at] = str(v)
            lines[r["line"]] = ",".join(cells)
    return nl.join(lines).encode("latin-1"), done


def _level_music_set(s, archive, changes, area=None, known=None):
    """A level's music list with rows changed: changes [{line, code, stream, vol}] -- line: that row only (a cue can
    list several streams, one picked at random: Coliseum's Showdown song is one of three); no line: every row of the
    code. stream: a streams.dat name, .stm or not; vol 0-127. Written where the game reads it: a mods-folder level's
    own list (given its own sound set first when SWAT.DAT's was the one played), a stock level's SWAT.DAT list (every
    level of that number), the main menu's snd_99.csv in SWAT.DAT and FRONT.DAT. known: the stream names the game
    has (lower case, .stm), to refuse a typo. -> (file, [what changed], [notes])."""
    info = _level_music(s, archive, area)
    name = info["file"]
    notes = []
    if info.get("front"):
        data = _level_file_any(s, "SWAT.DAT", name)
        full = dict(info, rows=_music_rows(data.decode("latin-1")))
        out, done = _music_edit(full, data, changes, known)
        if done:
            for arc in ("SWAT.DAT", "FRONT.DAT"):
                s.write(arc, name, out, "Music: main menu")
        return name, done, notes
    if info["reads"] == "swat" and info["own"]:
        data = _level_file_any(s, "SWAT.DAT", name)
        _out, done = _music_edit(info, data, changes, known)        # nothing written: is there a change at all?
        if not done:
            return name, [], notes
        _new, notes = _own_sound_set(s, archive, info)
        info = _level_music(s, archive, area)
        name = info["file"]
        if info["reads"] != "level":                # never fall through to SWAT.DAT's shared list for a level
            raise ValueError("%s was given its own sound set, but its music list still reads as SWAT.DAT's (%s): "
                             "nothing more was changed" % (archive, name))
    if info["reads"] == "swat":
        data = _level_file_any(s, "SWAT.DAT", name)
        out, done = _music_edit(info, data, changes, known)
        if done:
            s.write("SWAT.DAT", name, out, "Music: %s" % info["level"])
            notes.append("%s is SWAT.DAT's list: every level of sound setup %d plays these songs"
                         % (name, info["begin"]))
        return name, done, notes
    data = _level_file_any(s, archive, name)
    if data is None:
        raise ValueError(info.get("note") or "no music list")
    out, done = _music_edit(info, data, changes, known)
    if done:
        s.write(archive, name, out, "Music: %s" % info["level"])
    return name, done, notes


def _stream_bytes(s, name):
    """A stream as the mod has it now: with Game: Xbox picked the mod's Xbox copy (streams.dat/<name>.xstm), else its
    shared one (<name>.stm), else the Xbox game's own; with PS2 the working disc's (a replace writes it there) --
    so a replaced stream plays replaced (2026-11-30: the Xbox side played the game's own after a replace)."""
    if not name.lower().endswith(".stm"):
        name += ".stm"
    if s._xbox_side():
        try:
            de = _data_editor_for(s)
            folder = os.path.join(de.mods, "streams.dat")
            for f in (name[:-4] + ".xstm", name):
                p = os.path.join(folder, f.lower())
                if os.path.isfile(p):
                    with open(p, "rb") as fh:
                        return fh.read()
        except Exception:                                   # noqa: BLE001
            pass
    return _side_disc(s).read("STREAMS.DAT", name)


def _side_disc(s):
    """The disc the browsing routes read: the working disc, or with Game: Xbox picked the Xbox game's files
    (rdrstudio/xboxdisc.py: its folder, its streams in stream0..4.dat) -- the unedited reference copy when there is
    one, as the Data Editor's Xbox side reads it."""
    if not s._xbox_side():
        return s.disc
    from .xboxdisc import XboxDisc
    from .xboxmode import xbox as _xbox
    st = _xbox(_data_editor(s)).state()
    root = st.get('reference') or (st.get('backup') if st.get('backup_exists') else '') or st.get('assets')
    if not root or not os.path.isdir(root):
        return s.disc
    cur = getattr(s, '_xdisc', None)
    if cur is None or cur.root != root:
        cur = XboxDisc(root)
        s._xdisc = cur
    return cur


def _xbox_bank_write(s, ps2_name, xhd, xbd, label):
    """An Xbox bank into the mod (Master/<bank>.xhd / .xbd: the Xbox build gives them to the Xbox game as loose
    files, by name). One undo step."""
    stem = ps2_name.lower().rsplit('.', 1)[0]
    grp = s.journal.new_group()
    s._xbox_write("Master", stem + ".xhd", xhd, label, grp)
    s._xbox_write("Master", stem + ".xbd", xbd, label, grp)


def _coll_store(s, arc, manifest=None, area=None, label="collision"):
    """The collision creator's store for a level (collcreate): its mods folder (journalled through Studio.write when
    only the mods folder has the level), else the working disc's .rsc / .bnds. -> (store, where) or (None, why)."""
    from . import collcreate as CC
    store = CC.folder_store(_data_editor_for(s), arc)
    where = store.kind if store is not None else "disc"
    if store is not None and s._mods_folder_of(arc):
        grp = s.journal.new_group()
        store.writer = lambda n, d, _g=grp: s.write(arc, n, d, label, _g)
        where = "journal"
    if store is None:
        lvl = s.level(arc, manifest=manifest, area=area)
        lvl._load_rsc()
        if not lvl.rsc_name:
            return None, ("This part of the level has no model bundle (.rsc) to hold collision: pick an area that "
                          "draws geometry")
        store = CC.DiscStore(s, arc, lvl, label)
    return store, where


_XBANKS = {}


def _xbox_mod_bank_paths(s, ps2_name):
    """Where the mod keeps its own copy of an Xbox bank: the Data Editor's Master folder (the Xbox build gives the
    Xbox game .xbd / .xhd from there as loose files, by name) -> (xhd path, xbd path)."""
    stem = ps2_name.lower().rsplit('.', 1)[0]
    master = os.path.join(_data_editor(s).mods, 'Master')
    return os.path.join(master, stem + '.xhd'), os.path.join(master, stem + '.xbd')


def _xbox_mod_bank_data(s, ps2_name):
    """The mod's own copy of an Xbox bank as the Xbox side has it -> (xhd, xbd) or None: the Xbox layer's (an edit
    made with Sync edits off, 2026-12-21: a second edit read the mods folder and dropped the first) before the
    mods folder's Master copy."""
    stem = ps2_name.lower().rsplit('.', 1)[0]
    try:
        L = s._xbox_layer()
        hh, xh = L.read("Master", stem + ".xhd")
        hb, xb = L.read("Master", stem + ".xbd")
        if hh and hb and xh and xb:
            return xh, xb
    except Exception:                                           # noqa: BLE001
        pass
    ph, pb = _xbox_mod_bank_paths(s, ps2_name)
    if os.path.isfile(ph) and os.path.isfile(pb):
        with open(ph, "rb") as fh:
            xh = fh.read()
        with open(pb, "rb") as fh:
            xb = fh.read()
        return xh, xb
    return None


def _xbox_bank_files(s, ps2_name):
    """The Xbox game's own (.xhd, .xbd) bytes of a bank."""
    from .dataeditor_more import more as _more
    stem = ps2_name.lower().rsplit('.', 1)[0]
    g = _more(_data_editor(s))._xbox_game()
    if g is None:
        raise ValueError("The Xbox game files are not set (Data Editor > Settings: the Xbox game)")
    found = {}
    for a in g.archives:
        for n in g.archives[a].get('names', []):
            low = n.lower().rsplit('/', 1)[-1]
            for ext in ('.xhd', '.xbd'):
                if low == stem + ext and ext not in found:
                    found[ext] = (a, n)
        if len(found) == 2:
            break
    if len(found) < 2:
        raise ValueError("The Xbox game has no own bank %s (.xhd / .xbd)" % stem)
    return g.get(*found['.xhd']), g.get(*found['.xbd'])


def _xbox_bank(s, ps2_name, mod=False):
    """The Xbox game's own bank for a PS2 bank name (snd_03.bd -> snd_03.xhd / .xbd from the Xbox game, its .td from
    swat.dat), kept decoded for the session (rdrstudio/xsound.py). mod: the mod's copy when it has one (PS2 sounds
    put in it: Master/<bank>.xhd / .xbd), else the game's."""
    from . import xsound
    from .dataeditor_more import more as _more
    stem = ps2_name.lower().rsplit('.', 1)[0]
    g = _more(_data_editor(s))._xbox_game()
    if g is None:
        raise ValueError("The Xbox game files are not set (Data Editor > Settings: the Xbox game)")
    if mod:
        have = _xbox_mod_bank_data(s, ps2_name)
        if have is not None:
            import zlib
            xh, xb = have
            mkey = (id(g), stem, 'mod', len(xh), len(xb), zlib.crc32(xh), zlib.crc32(xb))
            if mkey not in _XBANKS:
                from . import sndbanks             # a bank made in the Studio: the names of the one it copies
                num = int(re.sub(r"\D", "", stem) or -1)
                first = sndbanks.source_of(_data_editor(s), num)
                b = xsound.Bank(xh, xb)
                if first is not None or not sndbanks.is_made(_data_editor(s), num):
                    own = _xbox_bank(s, ps2_name if first is None else "snd_%02d.bd" % first)
                    b.names = own.names            # (an empty bank, 2026-12-24: none -- its list names its sounds)
                _XBANKS[mkey] = b
            return _XBANKS[mkey]
    key = (id(g), stem)
    if key in _XBANKS:
        return _XBANKS[key]
    if not mod:                                    # a bank made in the Studio has only the mod's copy
        from . import sndbanks
        try:
            if sndbanks.is_made(_data_editor(s), int(re.sub(r"\D", "", stem) or -1)):
                return _xbox_bank(s, ps2_name, mod=True)
        except ValueError:
            pass
    found = {}
    for a in g.archives:
        for n in g.archives[a].get('names', []):
            low = n.lower().rsplit('/', 1)[-1]
            for ext in ('.xhd', '.xbd', '.td'):
                if low == stem + ext and ext not in found:
                    found[ext] = (a, n)
        if len(found) == 3:
            break
    if '.xhd' not in found or '.xbd' not in found:
        raise ValueError("The Xbox game has no own bank %s (.xhd / .xbd)" % stem)
    td = g.get(*found['.td']) if '.td' in found else None
    bank = xsound.Bank(g.get(*found['.xhd']), g.get(*found['.xbd']), td)
    _XBANKS[key] = bank
    return bank


def character_parts(bundle, dave, stem, lod=0, head=None):
    """Which MOD0 chunks make up this character, at the requested detail.

    A character is NOT four LODs. `mrd_lods.rsc` holds `mrd_lod_01`,
    `mrd_lod_02`, `mrd_face` and `hat_mrd_lod_01` -- two body LODs plus a
    face and a hat, which the game draws together. Picking one chunk by
    ordinal gives you a body with no face, or at the wrong index a floating
    head. The `.rnt` manifest names them, so use it.

    Returns [(chunk_index, name)]: one body LOD plus every accessory.

    head: for a body of several heads (sev_hd1 .. sev_hd7), which one (1 on; an .enm's WhichHead is 0-based, so
    WhichHead + 1): a level's own Jessie2 is WhichHead 4, sev_hd5, no hat -- the cutscene viewer drew every one with
    hd1 and its hat (the user, 2026-12-17). A hat of one head (hat_sev_hd1_lod_01) only goes with that head.
    """
    from .rsc import parse_rnt
    names = {}
    try:
        names = parse_rnt(dave.read(stem + "_lods.rnt"))
    except Exception:
        pass
    mods = [c.index for c in bundle.chunks if c.tag == "MOD0"]
    if not mods:
        return []
    if not names:
        # No manifest: fall back to ordinal, which is what we did before and
        # is right for the single-part props.
        pick = max(0, min(lod, len(mods) - 1))
        return [(mods[pick], None)]

    bodies, extras = [], []
    for i in mods:
        nm = names.get(i) or ""
        low = nm.lower()
        hd = re.search(r"_hd(\d+)", low)
        want_hd = "_hd%d_" % (head or 1)
        if hd and low.startswith("hat"):                   # a hat of one head (hat_sev_hd1): with it alone
            if want_hd in low:
                extras.append((i, nm))
        elif "_hd" in low:                                 # a body of several heads (the Governor's men): the one asked for
            if want_hd in low and ("_lod_" not in low or low.endswith("_lod_01")):
                extras.append((i, nm))
        elif "_lod_" in low and not low.startswith("hat"):
            bodies.append((i, nm))
        else:
            extras.append((i, nm or None))     # face, hat, anything else
    bodies.sort(key=lambda t: t[1])
    if not bodies:
        pick = max(0, min(lod, len(mods) - 1))
        return [(mods[pick], names.get(mods[pick]))]
    chosen = bodies[max(0, min(lod, len(bodies) - 1))]
    picks = _Picks([chosen] + extras)
    # How many body LODs EXIST, not how many were chosen -- the caller shows
    # this in the detail dropdown.
    picks.body_count = len(bodies)
    return picks


def merge_models(bundle, picks, bone_world=None, head=None, head_index=None, hat=None):
    """Decode several MOD0 chunks into one mesh, in bind pose.

    Parts are bind-posed HERE, per part, because they are not all posed the
    same way. The body is skinned: every vertex names a bone and is offset by
    it. Faces and hats carry `bone_count == 0` and no per-vertex bone at all
    -- they are rigid meshes authored in HEAD-LOCAL space, so they need the
    head bone's world position instead. Left alone they pile up at the model
    origin, which is why the hat used to lie at the character's feet.

    Two extra keys come back for anything that wants to ANIMATE the result
    rather than just look at it:

      influences  per vertex, [(bone_index, weight), ...] summing to 1
      groups      [(texture_slot, first_triangle, triangle_count)]

    `head_index` is the .skel index of the bone a rigid part hangs from. It
    only matters to `influences`: a face and a hat have no per-vertex bone,
    so the only honest thing to say about them is "this whole part rides the
    head bone" -- which is rigid attachment, not skinning, and is reported as
    such by `parts[].attach`.
    """
    from . import vif as vifmod
    verts: list[Any] = []
    tris: list[Any] = []
    uvs: list[Any] = []
    bones: list[Any] = []
    parts, influences, groups = [], [], []
    skinned = False
    # The exact per-surface binding (see Rsc.tex_slot_map): a container's
    # sub-mesh table names its own TEX0 by ONE-BASED chunk reference. Read
    # once -- 37 of the 310 character bundles in SWAT.DAT carry more than one
    # texture, and `red_lod_01` puts 1,872 of its 2,503 triangles on the
    # SECOND one, so "texture 0 for the whole character" is visibly wrong for
    # those.
    slotmap = bundle.tex_slot_map()
    fallback = bundle.model_texture_map()
    on_head = (head, head_index)
    for index, name in picks:
        try:
            m = bundle.model(index)
        except Exception:
            continue
        if not m or not m["tris"]:
            continue
        # hat: (place, index) of the bone this character's hat hangs from, when it is not the head
        head, head_index = hat if hat and (name or "").lower().startswith("hat") else on_head

        # "skinned" only means it came through the skinned decoder. A face or
        # a hat goes through it too and comes back with EVERY bone None, so
        # test what actually matters: does any vertex name a bone?
        rigged = any(b is not None for b in (m.get("bones") or ()))
        if rigged and bone_world:
            posed = vifmod.to_bind_pose(m, bone_world)
        elif head is not None:
            posed = [(v[0] + head[0], v[1] + head[1], v[2] + head[2])
                     for v in m["verts"]]
        else:
            posed = m["verts"]

        base = len(verts)
        tri_base = len(tris)
        verts.extend(posed)
        tris.extend((base + a, base + b, base + c) for a, b, c in m["tris"])
        uvs.extend(m["uvs"][:len(posed)])
        while len(uvs) < len(verts):
            uvs.append((0.0, 0.0))
        if rigged:
            skinned = True
            bones.extend(m["bones"])
        else:
            bones.extend([None] * len(posed))

        # Per-vertex influences. `weights` already carries the primary bone
        # first (see vif._extract_skinned_at), so it is the whole answer when
        # it is populated; the per-vertex bone is the fallback for a batch
        # that shipped no secondary-influence block.
        wl = m.get("weights") or []
        bl = m.get("bones") or []
        for i in range(len(posed)):
            e = wl[i] if i < len(wl) else None
            if not e:
                b = bl[i] if i < len(bl) else None
                e = [(b, 1.0)] if b is not None \
                    else ([(head_index, 1.0)] if head_index is not None else [])
            influences.append(list(e))

        pr = m.get("part_ranges")
        if pr:
            for res, start, count, _colour in pr:
                if count > 0:
                    groups.append((slotmap.get(res), tri_base + start, count))
        elif m["tris"]:
            groups.append((fallback.get(index), tri_base, len(m["tris"])))

        parts.append(dict(chunk=index, name=name, verts=len(posed),
                          tris=len(m["tris"]),
                          attach="skin" if rigged else "head"))
    if not verts:
        return None
    return dict(verts=verts, tris=tris, uvs=uvs, bones=bones,
                skinned=skinned, parts=parts, posed=True,
                influences=influences, groups=groups,
                bone_count=max((bundle.bone_count(i) for i, _ in picks),
                               default=0))


def head_bone(bones, world):
    """Where a hat or a face hangs. The `head` bone, else the highest one."""
    if not bones:
        return None
    for b in bones:
        if b.name.lower() == "head":
            return world[b.name]
    return max((world[b.name] for b in bones), key=lambda p: p[1])


def head_bone_index(bones, world):
    """WHICH bone a hat or a face hangs from, in .skel file order.

    Deliberately the same rule as head_bone() -- the named `head` bone, else
    the highest one -- returning the index instead of the position, because a
    viewer that animates the model needs the bone, not the point. Keeping the
    two rules identical is what makes the animated hat land where the static
    preview already puts it.
    """
    if not bones:
        return None
    for i, b in enumerate(bones):
        if b.name.lower() == "head":
            return i
    return max(range(len(bones)), key=lambda i: world[bones[i].name][1])


class JobCancelled(Exception):
    """A long job stopped because /api/job_cancel asked it to."""


_NODE_HEAD = None


def _node_blocks(text):
    """(head, [(name, block text)], tail) of a level file of named objects -- "node <name> {", "Box <name> {" or
    "Line <name> {" blocks after a "Num... N" count line -- or None when it is not one."""
    import re as _re
    global _NODE_HEAD
    if _NODE_HEAD is None:
        _NODE_HEAD = _re.compile(r'(?m)^[ \t]*(?:node|Box|Line)[ \t]+(\S+)[ \t]*\{')
    starts = list(_NODE_HEAD.finditer(text))
    if not starts and not _re.match(r'\s*Num\w+\s+0\b', text):
        return None
    blocks = []
    pos = starts[0].start() if starts else len(text)
    head = text[:pos]
    for m in starts:
        if m.start() < pos:
            return None                                     # nested: not a plain list
        depth, k = 0, m.end() - 1
        while k < len(text):
            if text[k] == '{':
                depth += 1
            elif text[k] == '}':
                depth -= 1
                if depth == 0:
                    break
            k += 1
        if depth:
            return None
        end = k + 1
        while end < len(text) and text[end] in '\r\n':
            end += 1
        blocks.append((m.group(1), text[m.start():end]))
        pos = end
    return head, blocks, text[pos:]


def _merge_nodes(old, new, theirs, rename):
    """`theirs` (the other Showdown variant's copy of a file) given the edit old -> new made to this one, object by
    object (see Studio.write). None when a file is not a list of named objects."""
    try:
        a, b, t = (x.decode('latin-1') for x in (rename(old), rename(new), theirs))
    except Exception:                                       # noqa: BLE001
        return None
    pa, pb, pt = _node_blocks(a), _node_blocks(b), _node_blocks(t)
    if pa is None or pb is None or pt is None:
        return None
    olds, news = dict(pa[1]), dict(pb[1])
    if len(olds) != len(pa[1]) or len(news) != len(pb[1]):
        return None                                         # names repeat: no safe way to tell objects apart
    gone = {n for n in olds if n not in news}
    changed = {n: blk for n, blk in news.items() if olds.get(n) != blk}
    if not gone and not changed:
        return None
    out, seen = [], set()
    for n, blk in pt[1]:
        if n in gone:
            continue
        out.append((n, changed.get(n, blk)))
        seen.add(n)
    for n, blk in pb[1]:                                    # new here: added there, in this file's order
        if n in changed and n not in seen:
            out.append((n, blk))
    head = pt[0]
    import re as _re
    head = _re.sub(r'^(\s*Num\w+[ \t]+)\d+', lambda m: m.group(1) + str(len(out)), head, count=1)
    body = ''.join(blk for _n, blk in out)
    nl = '\r\n' if '\r\n' in t else '\n'
    if body and not body.endswith(('\n', '\r')):
        body += nl
    return (head + body + pt[2]).encode('latin-1')


class Studio:
    """Shared state: the two discs plus caches."""

    # Set through `s._stream_cache = ...` from the Handler and read back
    # with getattr. A bare annotation creates no attribute, so the getattr
    # default still fires on first use.
    _stream_cache: Any

    def __init__(self, vanilla, modded, pcsx2=None, emulog=None):
        self.vanilla_path = vanilla
        self.modded_path = modded
        # no PS2 game set up (2027-01-01): the unedited disc is a stand-in made from the Xbox game's files
        # (xboxbase.py). It is never written: every edit goes to the mod's folders, as with Game: Xbox picked
        from . import xboxbase
        self.xbox_only = xboxbase.is_stand_in(vanilla)
        if self.xbox_only:
            self.modded_path = vanilla
        self.pcsx2 = pcsx2
        # Fall back to the configured log rather than leaving it None. With no
        # log path, boot_test reads nothing, finds neither "is executing" nor
        # "Elf entry", and reports booted=False -- a FAIL for a disc that
        # booted perfectly. A test that fails when the harness is
        # misconfigured, and says the same thing as a bricked disc, is worse
        # than no test: it teaches you to ignore it. Caught by running one
        # against a disc byte-identical to stock and getting a FAIL.
        self.emulog = emulog or cfg.emulog()
        self.lock = threading.RLock()
        self.game = None
        self.vanilla = None
        self._levels = {}
        self._assets = None
        self.log = []
        self.journal = None
        self._pending = None
        # Warm-up progress, read by the lock-free /api/warmup route so the
        # boot overlay can draw a real bar while the caches fill. "idle"
        # means nobody started it (tests, CLI); the overlay treats that the
        # same as done.
        self.warm: dict[str, Any] = {"state": "idle", "stage": "", "done": 0, "total": 0,
                     "started": 0.0, "seconds": 0.0}
        # The long job holding the lock right now, if it registered itself:
        # {"label", "started", "cancel"}. Read by the lock-free /api/job so
        # the boot screen and status bar can NAME what the server is doing
        # instead of "reading the disc...", and set by /api/job_cancel, which
        # the job checks between archives (DESIGN-REVIEW B1).
        self.job: dict[str, Any] | None = None
        self.open()

    def start_warmup(self):
        """Pay every expensive first-touch cost ONCE, up front, on a thread.

        The app used to boot into an empty shell and pay these costs lazily,
        on whichever click happened to arrive first -- and because every
        disc-touching route serialises on one lock, that click also stalled
        the 3-second polls behind it, which read as "the app does not load".
        The work was never the problem; paying it silently, mid-interaction,
        was. Now it happens immediately at launch, with progress the front
        end can SHOW, and navigation afterwards runs on hot caches.

        Steps take and release the studio lock one at a time, so anything a
        user does during warm-up interleaves instead of waiting for the whole
        thing. Measured order-of-magnitude costs, cold: index ~20s, level
        catalog ~7s, archive TOC walk is covered by the index (build_index
        opens every archive, which is what fills the cache the archives route
        reads).
        """
        if self.warm["state"] not in ("idle",):
            return
        self.warm.update(state="running", started=time.time())

        def _step(stage, done, total):
            self.warm.update(stage=stage, done=done, total=total,
                             seconds=round(time.time() - self.warm["started"], 1))

        def _run():
            try:
                _step("opening discs", 0, 3)
                with self.lock:
                    self.ensure_open()
                    self.warm["disc_problem"] = self._disc_problem()
                _step("reading every archive (file index)", 1, 3)
                with self.lock:
                    disc = self.disc
                disc.build_index(progress=lambda n, total, arc: _step(
                    "reading archives  %d / %d  (%s)" % (n, total, arc),
                    1, 4))
                _step("level catalogue", 2, 3)
                with self.lock:
                    from . import modes
                    modes.catalog(self.disc)
                _step("ready", 3, 3)
                # The vanilla-disc index is NOT built here any more: it is a
                # second full 66-archive walk over a second 4 GB ISO, it
                # doubled the warm-up, and only the diff panel reads it --
                # build_index() self-memoises on the first diff call.
                self.warm.update(state="done")
            except Exception as ex:                        # noqa: BLE001
                # A failed warm-up must not take the app down -- everything
                # it does is an optimisation, and the lazy paths all still
                # exist. Report and get out of the way.
                self.warm.update(state="error", stage=str(ex))

        threading.Thread(target=_run, name="warmup", daemon=True).start()

    # ------------------------------------------------------------------ discs

    def _overflow_batch(self, pending):
        """Game.patch_everywhere's copies that had no room: queued for their
        archive's rebuild (on the next Play). [(archive, used, "rebuild")]."""
        done = []
        for arc, filename, data in pending:
            self.pending.queue(arc, filename, data)
            done.append((arc, len(data), "rebuild"))
        self._mirror([(arc, filename, data) for arc, filename, data in pending])
        return done

    @property
    def pending(self):
        """Edits with no room in their slot, waiting for their archive to be
        rebuilt: all at once, on the next Play ("Rebuild and play")."""
        if self._pending is None:
            from .pendingrebuild import PendingRebuilds, data_editor_home
            self._pending = PendingRebuilds(os.path.join(data_editor_home(self.modded_path), "pending"))
        return self._pending

    def _clean_swat(self, name):
        """A SWAT.DAT file of the clean disc, also while the discs are handed over (PCSX2, a build)."""
        g = self.vanilla
        if g is not None:
            return g.read("SWAT.DAT", name)
        g = Game(self.vanilla_path, writable=False)
        try:
            return g.read("SWAT.DAT", name)
        finally:
            close = getattr(g, "close", None)
            if close:
                close()

    def rebuild_pending(self, progress=None):
        """Rebuild every archive with queued edits, each once with all of them.
        [archive] done."""
        done = []
        with self.lock:
            arcs = self.pending.archives()
            for n, arc in enumerate(arcs):
                if progress:
                    progress(n, len(arcs), arc)
                self.rebuild_with(arc)
                done.append(arc)
                self.note("%s rebuilt with its queued edits" % arc)
            if done:
                if progress:
                    progress(len(arcs), len(arcs), "putting the disc back in order")
                _data_editor(self)._order_quietly()
        return done

    def open(self):
        """Open both discs. Tolerates the working ISO being busy.

        PCSX2 holds an exclusive handle while it is running, so starting the
        Studio during a play session used to abort with errno 13 before the
        web server ever came up. The Studio is useful without write access --
        every read comes from the pristine disc -- so it now starts anyway and
        picks the working ISO up on the first request after the emulator
        closes.
        """
        with self.lock:
            self.close()
            try:
                if self.xbox_only:
                    self.game = _XboxOnlyGame(self, self.vanilla_path)
                    raise _NoWorkingDisc
                self.game = Game(self.modded_path, writable=True)
                self.game.overflow_hook = (self._overflow_batch
                                           if self.rebuild_on_overflow else None)
                self.game.pending = self.pending
            except _NoWorkingDisc:
                pass
            except PermissionError:
                self.game = None
                self.note(self._locked_reason())
            self.vanilla = Game(self.vanilla_path, writable=False)
            self.vanilla.spare = NO_LIMIT if self.xbox_only else 0
            from . import zombie_swing_blob as _ZS             # the zombies' clips stand on the disc's own steps
            _ZS.READ = self._clean_swat
            self._levels = {}
            self._side_store = {}           # its archives belonged to the discs just closed (2026-11-29)
            old = self.journal
            keep = old.entries if old else None
            session = os.path.join(cfg.MODS, "_session.rdrmod.json")
            self.journal = Journal(self.vanilla, session)
            if keep:
                self.journal.entries = keep
                self.journal._seq = len(keep)
                # and what else only memory holds: a mods-folder file's bytes before its first edit (undo's only
                # copy of it -- lost here, Ctrl+Z on a box delete said "no earlier copy"), the redo steps, and the
                # group counter (restarted at g1, a new action shared a group with an old one and undid with it)
                # -- 2026-11-18
                self.journal.bases = dict(getattr(old, "bases", {}) or {})
                self.journal.redo_stack = list(getattr(old, "redo_stack", []) or [])
                self.journal._group_seq = getattr(old, "_group_seq", 0)
            else:
                # First open of this process: pick up the previous session's
                # autosave so undo history survives a Studio restart. Without
                # this, edits made before a restart could only be reverted
                # per-file, not undone.
                try:
                    n = self.journal.load_session(session)
                    if n:
                        self.note("restored %d journal entr%s from the last session"
                                  % (n, "y" if n == 1 else "ies"))
                except Exception:
                    pass

    def _clear_session(self):
        """Forget the edit history (used after Restore Vanilla)."""
        with self.lock:
            self.journal.entries = []
            self.journal.redo_stack = []
            self.journal._seq = 0
            try:
                path = os.path.join(cfg.MODS, "_session.rdrmod.json")
                if os.path.exists(path):
                    os.remove(path)
            except Exception:
                pass

    # ------------------------------------------------------------- writing

    def locked_problem(self):
        """Why the working ISO cannot be written: (message, fix), both in the
        user's terms.

        SPLIT IN TWO, 2026-09-19, and that is the whole point of it. The single
        string this used to return reached the browser through
        `routes2._disc_busy`, which threw it away and substituted "PCSX2 has
        the working disc / Close PCSX2 and try again" -- the exact advice the
        three-way split below exists to avoid giving -- keeping the real reason
        only as `problem.detail`, which `web/transfer.js:renderProblem` puts
        behind a collapsed "Technical detail" disclosure. So the careful cause
        was computed, and then hidden under a wrong one. A refusal a user
        cannot act on is not better than a 500; it is a 500 that looks handled.

        Both halves are public now (no leading underscore) because routes2 is
        entitled to the same answer this class gives its own log.

        Two of the three causes look identical from `PermissionError` and only
        one mentions an emulator. Measured: `Copy-Item RDR_VANILLA.iso ...`
        copies the vanilla disc's ReadOnly ATTRIBUTE along with the bytes, so a
        freshly made scratch disc is read-only, and the old wording told the
        user to close a PCSX2 that was not running -- advice they cannot act
        on, for a problem one checkbox fixes. Restart Manager reports no holder
        in that case, because nothing is holding it.
        """
        # FOUR causes, not three. A MISSING disc also fails os.access(W_OK),
        # so until 2026-09-19 a working ISO that was not there reported "marked
        # read-only" and told the user to clear a tick in the Properties of a
        # file that does not exist. Same disease as the PCSX2 wording this
        # method was split up over: one sentence covering causes it cannot
        # tell apart. Found by calling locked_problem() on a path with no file.
        if not os.path.exists(self.modded_path):
            return ("The working ISO is not where the Studio expects it (%s)."
                    % self.modded_path,
                    "Restore that file, or start the Studio pointed at the "
                    "copy you mean. Nothing was written.")
        try:
            ro = not os.access(self.modded_path, os.W_OK)
        except Exception:
            ro = False
        if ro:
            return ("The working ISO is marked read-only, so nothing can be "
                    "written to it.",
                    "Clear the read-only tick in its Properties (a copy of the "
                    "vanilla disc inherits it). Nothing was written.")
        # THREE causes now, not two (REQ-078). A second writer is the only one
        # that leaves evidence naming itself, so it is asked about before the
        # emulator -- the same reasoning the read-only branch above was added
        # for. Telling someone to close a PCSX2 that is not running is advice
        # they cannot act on, and here the thing they CAN act on is named.
        lock = self.modded_path + iso9660.Iso9660.LOCK_SUFFIX
        try:
            with open(lock, encoding="utf-8") as fh:
                held = fh.read().strip() or "(empty)"
        except OSError:
            held = None
        if held:
            return ("Another process has the working ISO open for writing "
                    "(%s), and two writers are not serialised by anything, so "
                    "this one is refused." % held,
                    "Wait for it, or if nothing is running delete %s. Nothing "
                    "was written." % lock)
        return ("PCSX2 has the working ISO.",
                "Close it and try again. Nothing was written.")

    def _locked_reason(self):
        """The same answer as one sentence, for `note()` and for anything that
        wants a plain string. Always contains "working ISO" so `routes2._busy`
        still files it as a refusal rather than a fault.
        """
        msg, fix = self.locked_problem()
        return (msg + " " + fix).strip()

    # ------------------------------------------------- levels only the mods folder has
    #
    # A new level (lvl_mantomb2: the add-on's export, in mods/lvls_m2/mantomb2.dat/) is shown from that folder, or
    # from a PS2 copy of it in the cache when the folder holds only the Xbox files. Its edits used to go to the
    # working disc like every other -- which does not have it ("not on disc"), so nothing in such a level could be
    # deleted, moved or added (2026-11-18). They go into the folder now, which is what a Build puts in the game.

    def node_template(self, kind, token=""):
        """(Level, node) of a level of the working disc with a node of this kind whose name holds token -- a
        template for node_add. Searched once per (kind, token), the levels in the disc's order."""
        cache = self.__dict__.setdefault("_node_templates", {})
        key = (kind, token)
        if key in cache:
            return cache[key]
        found = None
        try:
            src = self.game or self.vanilla
            arcs = sorted(a for a in src.archives() if a.upper().startswith(("LVLS_SNG/", "LVLS_M2/", "LVLS_M4/")))
        except Exception:                                   # noqa: BLE001
            arcs = []
        for a in arcs:
            try:
                lv = self.level(a)
            except Exception:                               # noqa: BLE001
                continue
            for n in lv.nodes:
                if n.kind == kind and not getattr(n, "readonly", False) and (not token or token in n.name.lower()):
                    found = (lv, n)
                    break
            if found:
                break
        cache[key] = found
        return found

    def _mods_folder_of(self, archive):
        """The mods folder of a level the disc the editor reads has not, or None.

        That disc is the game picked's (Studio.disc): the working disc with Game: PS2, the unedited one with Game: Xbox
        (the PS2 working disc is never read then). A new level a PS2 build has put on the working disc is still shown
        from its mods folder with Game: Xbox (Studio.level), so its edits go there too -- they went to the Xbox layer,
        which the editor does not show, and every move of a model on it said KeyError "not on disc" (the unedited
        disc has no copy to measure from: the user's Mansion, lvls_m2/mantomb2.dat, 2026-12-24)."""
        try:
            src = self.vanilla if (self.vanilla is not None and self._xbox_side()) else (self.game or self.vanilla)
            if archive.upper() in {a.upper() for a in src.archives()}:
                return None
        except Exception:                                   # noqa: BLE001
            return None
        from . import collcreate as _cc
        return _cc.mods_folder(_data_editor_for(self), archive)

    def _stockless_folder(self, archive):
        """The mods folder of a new level the unedited disc has no copy of (made by the Studio / the add-on, or one of
        the Xbox game's own), when it holds the level's model bundle; else None. A reshape of its models cannot be
        measured from the unedited disc ("not on disc"), so it is made from the folder's bundles (modeladd.reshape)."""
        folder = self._mods_folder_of(archive)
        if folder:
            return folder
        try:
            if archive.upper() in {a.upper() for a in self.vanilla.archives()}:
                return None
        except Exception:                                   # noqa: BLE001
            return None
        from . import collcreate as _cc
        st = _cc.folder_store(_data_editor_for(self), archive)
        return st.folder if st is not None else None

    def _folder_only_file(self, archive, filename):
        """The mods folder of a new level on the PS2 working disc (a PS2 build put it there) for a file of it that only
        the folder holds -- its Xbox files (.xrsc, .xznes), which the PS2 disc never gets -- else None. A reshape of
        one of its models moves both bundles, one Ctrl+Z: the .rsc on the disc, the .xrsc in the folder."""
        try:
            if self.game is None or self.vanilla is None:
                return None
            arc = archive.upper()
            if arc in {a.upper() for a in self.vanilla.archives()} or \
                    arc not in {a.upper() for a in self.game.archives()}:
                return None
            from . import collcreate as _cc
            folder = _cc.mods_folder(_data_editor_for(self), archive)
            name = filename.replace("\\", "/").rsplit("/", 1)[-1].lower()
            if not folder or name not in {f.lower() for f in os.listdir(folder)}:
                return None
            try:
                self.game.archive(archive).find(filename)
                return None                                 # the disc has it: the disc's copy is the one edited
            except KeyError:
                return folder
        except Exception:                                   # noqa: BLE001
            return None

    def _mods_only_view(self, archive, filename):
        """A file of a mods folder level as the editor shows it (the cache's PS2 copy for an Xbox-only one)."""
        shown = self._mods_level_folders().get(archive.upper())
        name = filename.replace("\\", "/").rsplit("/", 1)[-1]
        if shown:
            for f in os.listdir(shown):
                if f.lower() == name.lower():
                    with open(os.path.join(shown, f), "rb") as fh:
                        return fh.read()
        return None

    def _mods_only_write(self, folder, filename, data):
        """A file into a mods folder level. A zone file of a level whose folder holds the Xbox ones goes into the
        .xznes (the editor's .znes is it with each node's resourceIndex and resourceIndexXbox swapped); its models
        (.rsc: the folder holds the Xbox bundle) are not edited here."""
        import re as _re
        name = filename.replace("\\", "/").rsplit("/", 1)[-1]
        have = {f.lower(): f for f in os.listdir(folder)}
        low = name.lower()
        target, out = name, data
        if low in have:
            target = have[low]
        elif low.endswith(".znes") and low[:-5] + ".xznes" in have:
            target = have[low[:-5] + ".xznes"]
            text = data.decode("latin-1")
            text = _re.sub(r"resourceIndex(\s+)(-?\d+)(\s+)resourceIndexXbox(\s+)(-?\d+)",
                           lambda m: "resourceIndex%s%s%sresourceIndexXbox%s%s" % (
                               m.group(1), m.group(5), m.group(3), m.group(4), m.group(2)), text)
            out = text.encode("latin-1")
        elif low.endswith((".rsc", ".rnt")) and _re.sub(r"\.(rsc|rnt)$", r".x\1", low) in have:
            raise ValueError("%s: this level's models are its Xbox files (.xrsc) -- reshape them in Blender and "
                             "export again (collision: the Collision creator)" % name)
        p = os.path.join(folder, target)
        if not out:
            # nothing: a file that was not there before the edit made it (undone)
            if os.path.exists(p):
                os.remove(p)
            return
        tmp = p + ".tmp"
        with open(tmp, "wb") as fh:
            fh.write(out)
        os.replace(tmp, p)

    # "Edit both Multiplayer level variants": a Showdown map is two levels, lvl_<name>2 (LVLS_M2) and lvl_<name>4
    # (LVLS_M4); with this on, an edit of a file of one that the other has exactly the same (its level name aside)
    # is made in the other too, in the same undo step.
    sync_mp = True          # on unless the box is unticked (2026-11-29, the user's: deletes in m2 made in m4 too)

    def _mp_partner(self, archive, filename):
        """(partner archive, partner file name, renamer) of a Showdown level file, or None."""
        import re as _re
        m = _re.fullmatch(r"(LVLS_M)([24])/(.+)([24])\.DAT", archive.upper())
        if not m or m.group(2) != m.group(4):
            return None
        a, b = m.group(2), "4" if m.group(2) == "2" else "2"
        stem = m.group(3).lower()
        other = "%s%s/%s%s.DAT" % (m.group(1), b, m.group(3), b)
        mine, theirs = ("lvl_%s%s" % (stem, a)).encode(), ("lvl_%s%s" % (stem, b)).encode()
        name = filename.replace("lvl_%s%s" % (stem, a), "lvl_%s%s" % (stem, b))

        def rename(data):
            return data.replace(mine, theirs)
        return other, name, rename

    def _read_level_file(self, archive, filename):
        """A level file's bytes as the editor has them now (the mods folder's, or the working disc's), or None."""
        if self._mods_folder_of(archive):
            return self._mods_only_view(archive, filename)
        try:
            return self.disc.archive(archive).read(filename)
        except Exception:                                   # noqa: BLE001
            return None

    def write(self, archive, filename, data, label="", group=None, grow=False, _mirror_mp=True):
        """The one place bytes reach the ISO. Everything else routes here."""
        if self.sync_mp and _mirror_mp:
            pm = self._mp_partner(archive, filename)
            if pm is not None:
                other, oname, rename = pm
                mine = self._read_level_file(archive, filename)
                theirs = self._read_level_file(other, oname)
                if mine is not None and theirs is not None and rename(mine) == theirs:
                    group = group or self.journal.new_group()
                    self.write(other, oname, rename(data), label, group, grow, _mirror_mp=False)
                    self._drop_level(other)
                elif mine is not None and theirs is not None:
                    # the two have come apart (the 4-player one has more spawns, say): a file of named objects (boxes,
                    # lines, zones, bounds) gets the edit object by object -- what was deleted here is deleted there,
                    # what was added or changed here is added / changed there; its own other objects stay
                    merged = _merge_nodes(mine, data, theirs, rename)
                    if merged is not None and merged != theirs:
                        group = group or self.journal.new_group()
                        self.write(other, oname, merged, label, group, grow, _mirror_mp=False)
                        self._drop_level(other)
        folder = self._mods_folder_of(archive) or self._folder_only_file(archive, filename)
        if folder:
            with self.lock:
                key = (archive, filename)
                if not hasattr(self.journal, "bases"):
                    self.journal.bases = {}
                if key not in self.journal.bases and not any(e.key == key for e in self.journal.entries):
                    before = self._mods_only_view(archive, filename)
                    # a file the edit makes (a model import's new zone file): b"" -- undone, it goes again
                    self.journal.bases[key] = before if before is not None else b""
                last = next((e for e in reversed(self.journal.entries) if e.key == key), None)
                outside = None
                if last is not None:
                    outside = self._mods_only_view(archive, filename)
                    if outside == last.data:
                        outside = None
                self._mods_only_write(folder, filename, data)
                self.journal.record(archive, filename, data, label, group).before = outside
                self._drop_level(archive)
                if self._xbox_side():
                    # an older Xbox-layer copy of the file (from before the level was shown from this folder) would
                    # be what the Xbox build takes instead of this edit, which was made on the folder's copy
                    try:
                        L = self._xbox_layer()
                        if L is not None and L.get(archive, filename) is not None:
                            L.drop(archive, filename)
                            self._side_cache_clear()
                    except Exception:                       # noqa: BLE001
                        pass
                return len(data), len(data)
        if self._xbox_side():
            # Game: Xbox picked: the edit goes to the mod's .dat folder only (the PS2 working disc gets it at the next
            # PS2 build: "Sync mods to PS2") -- so PCSX2 may keep running (2026-11-29)
            return self._xbox_write(archive, filename, data, label, group)
        with self.lock:
            # An edit says "I want the disc" outright, so it overrides the
            # handover grace period -- but not the emulator actually holding
            # the file, which is a real refusal.
            self.ensure_open(force=True)
            if self.game is None:
                raise api.DiscLocked(*self.locked_problem())
            # what undo goes back to: the working disc's bytes as they are now, when they are not the vanilla game's
            # (a file a Sync to PS2 put there is in no history: 2026-11-30, undoing an edit of the user's synced
            # Xbox Scorpion bank put the vanilla bank back on the disc and took their copy out of the mod)
            key = (archive, filename)
            if not hasattr(self.journal, "bases"):
                self.journal.bases = {}
            if key not in self.journal.bases and not any(e.key == key for e in self.journal.entries):
                now = None
                try:                                        # the mod's own copy (its .dat folder) first
                    de = _data_editor_for(self)
                    if de is not None:
                        p = os.path.join(de.mods, *archive.lower().split("/"),
                                         *filename.replace("\\", "/").lower().split("/"))
                        if os.path.isfile(p):
                            with open(p, "rb") as fh:
                                now = fh.read()
                except Exception:                           # noqa: BLE001
                    now = None
                if now is None:
                    try:
                        now = self.game.archive(archive).read(filename)
                    except Exception:                       # noqa: BLE001
                        now = None
                if now is not None and now != self.journal.vanilla_state(archive, filename):
                    self.journal.bases[key] = now
            try:
                used, slot = self.game.archive(archive).patch(filename, data,
                                                              grow=grow)
            except SlotOverflow as ex:
                # No room in its slot (nor, with grow, in a free gap): queued
                # for the archive's rebuild (laid out as the game's own, every
                # other edit kept), which happens once, with every queued file,
                # on the next Play. The Studio reads the new bytes back
                # meanwhile. Still one journalled edit: Ctrl+Z takes it out of
                # the queue again.
                if not self.rebuild_on_overflow:
                    raise
                self.pending.queue(archive, filename, data)
                used, slot = ex.need, ex.have   # numbers callers report; the archive grows on rebuild
            self.journal.record(archive, filename, data, label, group)
            self._drop_level(archive)
            self._mirror([(archive, filename, data)])
            try:                            # on the PS2 disc now: no longer an Xbox edit waiting for it
                de = _data_editor_for(self)
                if de is not None and de.ps2_waiting():
                    de.ps2_waiting_set(archive, filename, False)
                    self._side_cache_clear()
            except Exception:                                   # noqa: BLE001
                pass
            if filename.lower().endswith(("_lods.rsc", ".skel")):
                # the Animation tab's lists (rigs, skeletons) describe these
                for attr in ("_rig_index", "_skel_index", "_skel_names", "_skel_parents"):
                    if getattr(self, attr, None):
                        setattr(self, attr, {})
            return used, slot

    # Edits that do not fit their slot rebuild the archive to make room (set
    # False to get the old refusal back).
    rebuild_on_overflow = True

    def rebuild_with(self, archive, replace=None, add=None):
        """The archive rebuilt with these files (replace / add), and every edit
        queued for it: (stored, slot) of the first one in the new archive.
        Holds the lock; the disc handles are closed and reopened around the
        write."""
        from . import dataeditor
        if self.xbox_only:                          # the files go to the mod; the Xbox build makes the archive
            group, done = self.journal.new_group(), None
            for n, d in list((replace or {}).items()) + list((add or {}).items()):
                r = self._xbox_write(archive, n, d, "add %s" % n, group)
                done = done or r
            self._side_cache_clear()
            self._levels = {}
            self._assets = None
            return done or (0, 0)
        with self.lock:
            de = _data_editor(self)
            q_rep, q_add = self.pending.take(archive)
            all_rep = dict(q_rep, **(replace or {}))
            all_add = dict(q_add, **(add or {}))
            try:
                data = de.rebuild_archive(archive, all_rep, all_add)
            except Exception:
                for n, d in q_rep.items():         # nothing lost: back in the queue
                    self.pending.queue(archive, n, d)
                for n, d in q_add.items():
                    self.pending.queue(archive, n, d, add=True)
                raise
            replace, add = all_rep, all_add
            self._mirror([(archive, n, d) for n, d in list(all_rep.items()) + list(all_add.items())])
            self._levels = {}
            self._assets = None
            name = next(iter((replace or add or {})), None)
            return dataeditor.DataEditor.slot_of(data, name) if name else (len(data), len(data))

    def writer_for(self, archive, label="", group=None, grow=False):
        """A writer callable Level.apply() can use, so its writes are logged.

        Edits spanning several files share a group, so one user action is one
        undo step.
        """
        group = group or self.journal.new_group()

        def w(filename, data):
            return self.write(archive, filename, data, label, group, grow=grow)
        return w

    def _undo_read(self, archive, filename):
        """A mods-folder level file as it is now, for undo's check (None: not checked -- a disc file, or a level
        shown from a cache copy)."""
        cur = getattr(self.journal, "current", None)
        if cur is not None and getattr(cur, "side", None) == "xbox_only" and not self._mods_folder_of(archive):
            return self._xbox_now(archive, filename)
        if cur is not None and getattr(cur, "side", None) == "xbox" and not self._mods_folder_of(archive):
            de = _data_editor_for(self)
            p = os.path.join(de.mods, *archive.lower().split("/"), *filename.replace("\\", "/").split("/"))
            return open(p, "rb").read() if os.path.isfile(p) else None
        folder = self._mods_folder_of(archive)
        if not folder or self._mods_level_folders().get(archive.upper()) != folder:
            return None
        name = filename.replace("\\", "/").rsplit("/", 1)[-1].lower()
        for f in os.listdir(folder):
            if f.lower() == name:
                with open(os.path.join(folder, f), "rb") as fh:
                    return fh.read()
        return None

    def undo(self):
        with self.lock:
            r = self.journal.undo(self._raw_write, self._undo_read)
            if r:
                self._levels = {}
                self.note("undo: %s (%d file(s))" % (r["label"] or "edit", r["count"]))
            return r

    def redo(self):
        with self.lock:
            r = self.journal.redo(self._raw_write)
            if r:
                self._levels = {}
                self.note("redo: %s (%d file(s))" % (r["label"] or "edit", r["count"]))
            return r

    def _raw_write(self, archive, filename, data):
        """Undo/redo path -- must NOT append to the journal."""
        cur = getattr(self.journal, "current", None)
        if cur is not None and getattr(cur, "side", None) == "xbox_only" and not self._mods_folder_of(archive):
            self._xbox_layer_raw(archive, filename, data)
            return
        if cur is not None and getattr(cur, "side", None) == "xbox" and not self._mods_folder_of(archive):
            self._xbox_raw(archive, filename, data)
            return
        folder = self._mods_folder_of(archive) or self._folder_only_file(archive, filename)
        if folder:
            self._mods_only_write(folder, filename, data)
            self._drop_level(archive)
            return
        if self.game is None:
            raise ValueError('%s :: %s is a PS2 working disc edit, and the disc is in use (PCSX2 has it): close '
                             'PCSX2 to undo it' % (archive, filename))
        try:
            self.game.archive(archive).patch(filename, data)
        except SlotOverflow:
            if not self.rebuild_on_overflow:
                raise
            self.pending.queue(archive, filename, data)
        self._drop_level(archive)
        self._mirror([(archive, filename, data)])

    def _mirror(self, items):
        """Studio edits shown in the Data Editor's .dat folders (DataEditor.mirror)."""
        if not getattr(self, "mirror_to_data_editor", True):
            return
        try:
            self._xbox_layer_ps2(items)
        except Exception:                                  # noqa: BLE001
            pass
        try:
            _data_editor(self).mirror(items)
        except Exception:                                  # noqa: BLE001
            pass

    # ---- each console its own mod while Sync edits is off (rdrstudio/sideonly.py, 2026-12-06)
    def _xbox_layer(self):
        from .sideonly import XboxLayer
        de = _data_editor_for(self)
        return XboxLayer(de) if de is not None else None

    def _sync_on(self):
        from .sideonly import sync_on
        if self.xbox_only:                          # one game: nothing to keep apart
            return True
        de = _data_editor_for(self)
        return de is not None and sync_on(de)

    def _xbox_layer_ps2(self, items):
        """A PS2 edit about to go into the mods folder (the PS2's mod): with Sync edits off the Xbox keeps its own
        version of the file (the mods folder's copy from before, or the stock file); with it on, the edit is the Xbox's
        too (its own version dropped)."""
        L = self._xbox_layer()
        if L is None:
            return
        de = L.de
        sync = self._sync_on()
        changed = False
        for archive, name, data in items:
            dest = os.path.join(de.mods, *archive.lower().replace("\\", "/").split("/"),
                                *name.replace("\\", "/").lower().split("/"))
            try:
                stock = self.vanilla.archive(archive).read(name)
            except Exception:                               # noqa: BLE001
                stock = None
            after = None if (stock is not None and data == stock) else data    # what the mods folder will hold
            if sync:
                changed |= L.drop(archive, name)
                continue
            e = L.get(archive, name)
            if e is None:
                before = None
                if os.path.isfile(dest):
                    with open(dest, "rb") as fh:
                        before = fh.read()
                if before == after:
                    continue                                # nothing changes for the Xbox
                L.put(archive, name, before, "kept")
                changed = True
            elif e.get("kind") == "kept":
                _has, mine = L.read(archive, name)
                if mine == after:                           # the PS2 is back to the Xbox's version
                    L.drop(archive, name)
                    changed = True
            elif not e.get("ps2_too"):
                L.mark_ps2_too(archive, name)
                changed = True
        if changed:
            self._side_cache_clear()

    def _xbox_base(self, archive, filename):
        """A file as the Xbox side has it without its layer: the mods folder's copy, else the stock disc's."""
        de = _data_editor_for(self)
        p = os.path.join(de.mods, *archive.lower().split("/"), *filename.replace("\\", "/").split("/"))
        if os.path.isfile(p):
            with open(p, "rb") as fh:
                return fh.read()
        try:
            return self.vanilla.archive(archive).read(filename)
        except Exception:                                   # noqa: BLE001
            return None

    def _xbox_now(self, archive, filename):
        """A file as the Xbox side has it: its layer's version, else _xbox_base."""
        has, mine = self._xbox_layer().read(archive, filename)
        if has:
            if mine is None:
                try:
                    return self.vanilla.archive(archive).read(filename)
                except Exception:                           # noqa: BLE001
                    return None
            return mine
        return self._xbox_base(archive, filename)

    def _xbox_layer_raw(self, archive, filename, data):
        """An Xbox-only edit written, undone or redone: into the Xbox layer (taken out when it is what the Xbox would
        have without it)."""
        L = self._xbox_layer()
        if not data or data == self._xbox_base(archive, filename):
            L.drop(archive, filename)
        else:
            L.put(archive, filename, data, "xbox")
        self._side_cache_clear()
        self._drop_level(archive)

    def side_sync(self, target):
        """Sync to PS2 / to Xbox (the header buttons, Sync edits): the Xbox layer's edits handed across before the
        build. -> {moved}."""
        L = self._xbox_layer()
        if L is None:
            return dict(moved=0)
        n = L.sync_to_xbox() if target == "xbox" else L.sync_to_ps2()
        self._side_cache_clear()
        self._levels = {}
        return dict(moved=n)

    def close(self):
        with self.lock:
            for g in (self.game, self.vanilla):
                try:
                    if g:
                        g.close()
                except Exception:
                    pass
            self.game = self.vanilla = None
            self._levels = {}

    def note(self, msg):
        stamp = time.strftime("%H:%M:%S")
        self.log.append("[%s] %s" % (stamp, msg))
        del self.log[:-400]

    def free_for_emulator(self):
        """Can something else open the working ISO exclusively right now?

        Asked by trying it. Nothing else is reliable: a process list tells you
        PCSX2 is running but not whether it has this particular file, and the
        Studio's own handle is invisible to it either way.
        """
        try:
            with open(self.modded_path, "r+b"):
                return True
        except OSError:
            return False

    def hand_over(self):
        """Give the disc to the emulator and then STAY OUT OF THE WAY.

        This is the fix for the oldest recurring bug in the project: "I press
        Play and PCSX2 says permission denied."

        The original behaviour released the handle and let `ensure_open` take
        it back after a 3-second throttle. PCSX2 needs far longer than that to
        boot before it opens the CDVD, so the Studio reliably won the race --
        and the 4-second disc-state poll caused it on its own, with no user
        action at all.

        The first attempt at a fix was ALSO wrong, which is worth recording:
        it reclaimed as soon as the file *looked* free. Immediately after a
        handover the file IS free, because the emulator has not reached it
        yet, so that reclaimed within two seconds and changed nothing.
        "Free" cannot distinguish "not taken yet" from "finished with".

        Hence two pieces of state: when we handed over, and whether we ever
        actually saw the emulator holding it.
        """
        with self.lock:
            self._handed_over: "float | None" = time.time()
            self._emulator_took_it = False
            # Release ONLY the working ISO. The emulator has no interest in
            # the pristine one, and the `disc` property promises browsing and
            # decoding keep working during a play session -- a promise that
            # closing both handles quietly broke. It went unnoticed because
            # the old code reclaimed within three seconds, so the window in
            # which reads failed was too short to ever hit.
            try:
                if self.game:
                    self.game.close()
            except Exception:
                pass
            self.game = None
            if self.vanilla is None:
                self.vanilla = Game(self.vanilla_path, writable=False)
                self.vanilla.spare = NO_LIMIT if self.xbox_only else 0
            # Every cached Level holds a Dave bound to the handle just closed.
            # Reading a stale one raises "short read ... got 0" rather than
            # anything that names the real cause. `open()` already clears this
            # cache, which is why the bug stayed hidden while a handover only
            # lasted three seconds -- the reclaim cleaned up before anything
            # could read.
            self._levels = {}

    def ensure_open(self, force=False):
        """Reopen the discs if they were released (boot test / play mode).

        `force` is for a deliberate user action -- an edit, or Reconnect. It
        skips the handover grace period, but still cannot take a file the
        emulator is actually holding.
        """
        with self.lock:
            if self.game is not None:
                return
            # Game: Xbox picked: nothing reads or writes the PS2 working disc (Studio.disc is the stock disc and the
            # mod), so it is not taken back from PCSX2 -- each try re-opened both discs and dropped every cached
            # level every 3 s, and an edit could miss the object it was sent for (2026-11-29)
            if not force and self.vanilla is not None and self._xbox_side():
                return
            now = time.time()
            if not force and now - getattr(self, "_last_open_try", 0) < 3.0:
                return
            self._last_open_try = now

            ho = getattr(self, "_handed_over", None)
            if ho:
                if not self.free_for_emulator():
                    # The emulator has it. Remember that, so the moment it
                    # lets go we know the session is over and can reclaim.
                    self._emulator_took_it = True
                    return
                if not (force or getattr(self, "_emulator_took_it", False)
                        or now - ho > HANDOVER_GRACE):
                    # Free only because the emulator has not opened it yet.
                    # This is the window the old code kept losing.
                    return
                self._handed_over = None
            self.open()

    def take_back(self):
        """Reclaim the disc deliberately. True if we now hold it."""
        self.ensure_open(force=True)
        return self.game is not None

    @property
    def disc(self):
        """The disc to READ from.

        Normally the working ISO. While PCSX2 holds it, the pristine one --
        so browsing, decoding and inspecting keep working during a play
        session instead of the whole app erroring out. Writes never come
        through here; they go via `write()`, which refuses when locked.
        """
        self.ensure_open()
        base = self.game or self.vanilla
        # the game picked decides what is read (2026-11-29): with Game: Xbox, the stock disc and the mod's .dat
        # folders (the Xbox build's own input) -- never the PS2 working disc, so PCSX2 may hold it; with Game: PS2,
        # the working disc, and any Xbox edits not on it yet on top (a PS2 edit then builds on them, not over them)
        try:
            de = _data_editor_for(self)
            if de is not None and self.vanilla is not None:
                if self._xbox_side():
                    g = _SideGame(self.vanilla, de.mods, None, self._side_cache())
                    g._layer = self._xbox_layer()
                    return g
                w = de.ps2_waiting()
                if w:
                    return _SideGame(base, de.mods, w, self._side_cache())
        except Exception:                                   # noqa: BLE001
            pass
        return base

    def _xbox_side(self):
        """Whether Game: Xbox is picked (data_editor/xbox_game.json, read again when it changes)."""
        if self.xbox_only:
            return True
        de = _data_editor_for(self)
        if de is None:
            return False
        p = os.path.join(de.home, 'xbox_game.json')
        try:
            st = os.stat(p)
        except OSError:
            return False
        ck = (st.st_mtime_ns, st.st_size)
        if getattr(self, '_side_ck', None) != ck:
            try:
                plat = json.load(open(p, encoding='utf-8')).get('platform')
            except (OSError, ValueError):
                plat = None
            self._side_ck, self._side_x = ck, plat == 'xbox'
            self._side_store = {}
        return self._side_x

    def _side_cache(self):
        if not hasattr(self, '_side_store'):
            self._side_store = {}
        return self._side_store

    def _side_cache_clear(self):
        self._side_store = {}

    def _xbox_write(self, archive, filename, data, label="", group=None):
        """An edit with Game: Xbox picked: into the mod's .dat folder for the archive (the Xbox build's input), waiting
        for the PS2 (the next PS2 build, "Sync mods to PS2"). The PS2 working disc is not touched: PCSX2 may run."""
        de = _data_editor_for(self)
        name = filename.replace("\\", "/")
        dest = os.path.join(de.mods, *archive.lower().split("/"), *name.split("/"))
        if not self._sync_on():
            # Sync edits off (2026-12-06): the Xbox's own edit, in the Xbox layer -- the PS2 never sees it until a Sync
            with self.lock:
                key = (archive, filename)
                if not hasattr(self.journal, "bases"):
                    self.journal.bases = {}
                if key not in self.journal.bases and not any(e.key == key for e in self.journal.entries):
                    before = self._xbox_now(archive, filename)
                    self.journal.bases[key] = before if before is not None else b""
                self._xbox_layer_raw(archive, filename, data)
                self.journal.record(archive, filename, data, label, group)
                if self.journal.entries:
                    self.journal.entries[-1].side = "xbox_only"
                    self.journal._autosave(force=True)
                return len(data), len(data)
        try:
            self._xbox_layer().drop(archive, filename)      # Sync edits on: the edit is both consoles'
        except Exception:                                   # noqa: BLE001
            pass
        with self.lock:
            key = (archive, filename)
            if not hasattr(self.journal, "bases"):
                self.journal.bases = {}
            if key not in self.journal.bases and not any(e.key == key for e in self.journal.entries):
                # what undo goes back to: the .dat folder's copy when there is one (an edit from before this
                # session's history -- 2026-11-30: undoing an edit over the user's own Xbox Scorpion put the stock
                # bank back, taking theirs out), else the working disc's
                before = None
                if os.path.isfile(dest):
                    try:
                        with open(dest, "rb") as fh:
                            before = fh.read()
                    except OSError:
                        before = None
                if before is None:
                    try:
                        before = self.disc.archive(archive).read(filename)
                    except Exception:                       # noqa: BLE001
                        before = None
                self.journal.bases[key] = before if before is not None else b""
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            tmp = dest + ".tmp"
            with open(tmp, "wb") as fh:
                fh.write(data)
            os.replace(tmp, dest)
            self.journal.record(archive, filename, data, label, group)
            if self.journal.entries:
                self.journal.entries[-1].side = "xbox"
                self.journal._autosave(force=True)
            de.ps2_waiting_set(archive, filename)
            self._side_cache_clear()
            self._drop_level(archive)
            return len(data), len(data)

    def _xbox_raw(self, archive, filename, data):
        """Undo / redo of an Xbox-side edit: the .dat folder's copy put back (taken out when it is the stock file's)."""
        de = _data_editor_for(self)
        name = filename.replace("\\", "/")
        dest = os.path.join(de.mods, *archive.lower().split("/"), *name.split("/"))
        try:
            stock = self.vanilla.archive(archive).read(filename)
        except Exception:                                   # noqa: BLE001
            stock = None
        if not data or (stock is not None and data == stock):
            if os.path.isfile(dest):
                os.remove(dest)
            try:                            # its .dat folder too, when that left it empty
                top = os.path.normpath(de.mods)
                d = os.path.dirname(dest)
                while (os.path.normpath(d) != top and os.path.isdir(d) and not os.listdir(d)
                       and os.path.normcase(os.path.normpath(d)) != os.path.normcase(os.path.join(top, "Master"))):
                    os.rmdir(d)
                    d = os.path.dirname(d)
            except OSError:
                pass
            de.ps2_waiting_set(archive, filename, False)
        else:
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with open(dest, "wb") as fh:
                fh.write(data)
            de.ps2_waiting_set(archive, filename)
        self._side_cache_clear()
        self._drop_level(archive)

    def _disc_problem(self):
        """Why the game disc is not one the Studio can work on (None when it is): an Xbox disc image picked as the
        game disc passed the old first-run check with no archives at all, and every tab that reads the game's files
        then failed (2026-12-07: Balance > Weapons / Creatures would not open)."""
        try:
            disc = self.game or self.vanilla
            if disc is not None and "SWAT.DAT" in {a.upper() for a in disc.archives()}:
                return None
        except Exception:                                   # noqa: BLE001
            pass
        path = self.modded_path if self.game is not None else self.vanilla_path
        xbox = False
        try:
            with open(path, "rb") as f:
                for base in (0, 0x18300000, 0x0FD90000, 0x02080000):
                    f.seek(base + 0x10000)
                    if f.read(20) == b"MICROSOFT*XBOX*MEDIA":
                        xbox = True
                        break
        except OSError:
            pass
        if xbox:
            return ("The game disc set in Settings (%s) is the Xbox version's disc image. The Studio's game disc is "
                    "the PS2 ISO of Red Dead Revolver (USA): choose it in Settings. The Xbox game is set separately, "
                    "with the Xbox switch at the bottom right (Game: Xbox, the Xbox recomp's folder)."
                    % os.path.basename(path or ""))
        return ("The game disc set in Settings (%s) has no SWAT.DAT: it is not the PS2 disc of Red Dead Revolver "
                "(USA), and most tabs cannot read anything from it. Choose the PS2 ISO in Settings."
                % os.path.basename(path or ""))

    def edit_stamp(self):
        """A short text that changes whenever the mod is edited (route edit_stamp): the history's length and last
        entry, the working disc's size and time, the mods folder's newest file. Cheap enough to ask every few
        seconds."""
        parts = []
        try:
            ents = self.journal.entries
            parts.append("j%d:%s" % (len(ents), getattr(ents[-1], "seq", "") if ents else ""))
        except Exception:                                   # noqa: BLE001
            parts.append("j?")
        try:
            st = os.stat(self.modded_path)
            parts.append("i%d:%d" % (st.st_size, st.st_mtime_ns))
        except OSError:
            parts.append("i-")
        de = _data_editor_for(self)
        newest, count = 0, 0
        if de is not None and os.path.isdir(de.mods):
            for r, _d, fs in os.walk(de.mods):
                for f in fs:
                    if f.endswith(".tmp"):
                        continue
                    try:
                        m = os.stat(os.path.join(r, f)).st_mtime_ns
                    except OSError:
                        continue
                    count += 1
                    newest = max(newest, m)
        parts.append("m%d:%d" % (count, newest))
        try:
            parts.append("x" + self._xbox_layer().stamp())
        except Exception:                                   # noqa: BLE001
            pass
        busy = None
        if de is not None and de.job.get("state") == "running":
            busy = de.job.get("label") or "a Data Editor job"
        elif (getattr(self, "_rebuild_job", None) or {}).get("state") == "running":
            busy = "Rebuilding .dat files"
        return dict(stamp="|".join(parts), xbox=self._xbox_side(), busy=busy, sync_edits=self._sync_on())

    def side_state(self):
        de = _data_editor_for(self)
        w = de.ps2_waiting() if de is not None else {}
        L = self._xbox_layer()
        return dict(xbox=self._xbox_side(), ps2_waiting=sorted('%s/%s' % (v['archive'], v['name']) for v in w.values()),
                    xbox_own=L.names('own') if L else [], xbox_behind=L.names('behind') if L else [],
                    sync_edits=self._sync_on())

    def skeleton_index(self, archive="SWAT.DAT"):
        """`.skel` name -> bone count, for one archive.

        Which skeletons fit a clip is asked on every click in the Animation
        tab, and answering it means parsing every `.skel` in the archive --
        236 files in SWAT.DAT, and the route measured 3.1 s per click cold.
        The files do not change under us except through an edit, and an edit
        reopens the disc, so caching on (disc path, archive) is safe.
        """
        from . import skeleton as SK
        key = self._arc_key(archive)
        cache: "dict[Any, Any] | None" = getattr(self, "_skel_index", None)
        if cache is None:
            cache = self._skel_index = {}
        if getattr(self, "_skel_names", None) is None:
            self._skel_names: dict[Any, Any] = {}
        if getattr(self, "_skel_parents", None) is None:
            self._skel_parents: dict[Any, Any] = {}
        if key in cache:
            return cache[key]
        out = {}
        names = {}
        parents = {}
        for e in self.disc.toc(archive):
            if not e.name.lower().endswith(".skel"):
                continue
            try:
                _v, _d, bones, _r = SK.parse(self.disc.read(archive, e.name))
            except Exception:
                continue
            # Names, not just the count. Widening "which skeleton fits this
            # clip" from equality to "long enough" is only safe if bone i is
            # the SAME JOINT in both rigs, and the only evidence for that is
            # the names lining up. Counting alone would cheerfully offer a
            # 73-bone horse for a 52-bone walk.
            out[e.name] = len(bones)
            names[e.name] = SK.prefix_names(bones)
            # Parents too, because a NAME is only a proxy for "same joint" and
            # it is a lossy one: srd.skel calls the canonical `coattail`
            # `tail_root`. Where the name differs, the parent still says
            # whether the two rigs branch at the same place. See the near-fit
            # test in the `anim` route.
            parents[e.name] = tuple(b.parent for b in bones)
        cache[key] = out
        self._skel_names.setdefault(key, names)
        self._skel_parents.setdefault(key, parents)
        return out

    def _arc_key(self, archive):
        """A cache key for what an archive holds: the disc, the archive, and its table's size and file count -- so a
        new character (Add Character, a Data Editor build, a rebuild) shows in the lists without a restart. These
        caches used to be keyed by disc and archive alone, and kept a list made before the character existed."""
        try:
            d = self.disc.archive(archive)
            return (self.disc.path, archive, d.count, d.size)
        except Exception:                                  # noqa: BLE001
            return (self.disc.path, archive)

    def skeleton_names(self, archive="SWAT.DAT"):
        """`.skel` name -> tuple of bone names, in file order."""
        key = self._arc_key(archive)
        if key not in getattr(self, "_skel_names", {}):
            self.skeleton_index(archive)          # fills both
        return self._skel_names.get(key, {})

    def skeleton_parents(self, archive="SWAT.DAT"):
        """`.skel` name -> tuple of each bone's PARENT name, in file order."""
        key = self._arc_key(archive)
        if key not in getattr(self, "_skel_parents", {}):
            self.skeleton_index(archive)          # fills all three
        return self._skel_parents.get(key, {})

    def hosts_clip(self, archive, want, skel_name, clip_name=""):
        """Can this skeleton, LONGER than the clip needs, drive it unchanged?

        Both the Animation tab's picker and the BVH export ask this, and they
        must agree: a picker that offers a rig the exporter then refuses is
        worse than one that never offered it. So the rule lives here once.

        The plain case is a name-for-name match over the bones the clip drives;
        the surplus bones simply stay at rest. That is not a liberty the tool
        is taking, it is what the engine does. The animation applier at
        0x002D55B8 takes its loop count from the SKELETON -- `lw v0, 0(s2)`
        then `lbu v0, 0(v0)`, where s2 is the skeleton (its +4 is the array of
        80-byte bone records) and the clip is the OTHER argument (its +4 is the
        float channel array, walked from byte 12 in steps of 12, so bone i gets
        channels 3+3i..3+3i+2). Its caller at 0x00222080 then loads the clip's
        channel count, divides by 3, compares it with that same bone count, and
        where the clip falls short walks the remaining bone records resetting
        each to identity (0x002220B0-0x00222128). Stock data leans on this:
        brb.skel and tck.skel are 52 bones and every one of their clips drives
        53; pgj.skel is 52 and 252 of its 255 clips drive 53.

        ONE RENAME AT THE ACCESSORY ATTACHMENT POINT is also allowed, because a
        NAME is only a proxy for "bone i is the same joint" and on this disc it
        is lossy in exactly one place. srd.skel's bone 52 is `tail_root` where
        the canonical 53-bone rig says `coattail` -- but it has the same index,
        the same parent (`pelvis`), the same channel set (rX rY rZ), and t01..
        t06 all hang off it. It is `coattail` renamed, and refusing it meant
        Red's own skeleton was rejected for Red's own clips, so srd_load_a.anim
        opened on bdg.skel.

        A rename tolerance is a threshold, and thresholds misbehave, so it is
        fenced by four conditions that each do real work:

          * the skeleton is strictly LONGER than the clip, so it can host the
            whole thing -- this is what keeps 2-bone gun rigs out;
          * exactly ONE name over the driven span differs;
          * it is the LAST driven bone, which is where an accessory attaches
            (`.acc` SkelInsert is the one-based index of the bone after it);
          * that bone's parent name matches the canonical rig's AND is not the
            root, because every rig on the disc starts at `root` and agreeing
            there is no evidence at all.

        MEASURED over SWAT.DAT across every clip size present on the disc: the
        rename clause admits srd.skel and srdsdw.skel for the 2,600 clips that
        drive 53 bones, and nothing else at any other size. Drop the last
        condition and a 2-bone clip is offered 180 unrelated character rigs.

        NOT covered: this is a static argument about rigs, not a playback test.
        Nothing here was checked against a running game.
        """
        names = self.skeleton_names(archive)
        got = names.get(skel_name) or ()
        if len(got) <= want:
            return False
        prefix = self.canonical_prefix(archive, want, clip_name)
        if not prefix:
            return False
        if got[:want] == prefix:
            return True
        diff = [i for i in range(want) if got[i] != prefix[i]]
        if diff != [want - 1]:
            return False
        parents = self.skeleton_parents(archive)
        cpar = next((parents.get(m, ()) for m, v in names.items()
                     if len(v) == want and v[:want] == prefix), ())
        if not cpar:
            return False
        i = diff[0]
        par = parents.get(skel_name, ())[i:i + 1]
        par = par[0] if par else None
        return bool(par) and par == cpar[i] and par != prefix[0]

    def rigs_for_clip(self, archive, want, clip_name=""):
        """Every rig that can drive this clip, best first. THE only such rule.

        Returns [(label, bones, note, writable)] where `bones` is the bone list
        a renderer or the BVH writer, already cut to what the clip drives, and
        `note` is a sentence or "" -- never a warning, because nothing in this
        list is a mistake to pick.

        WHY THIS IS ONE FUNCTION. The picker, the 3D viewer and the BVH export
        each used to decide this for themselves, and three copies of a rule
        drift: the picker offered 158 skeletons for a clip the exporter would
        accept 14 of, and answered the other 144 with "is not a 53-bone
        skeleton" AFTER the user had chosen one. For the 255 pgj clips even
        the picker's own default was refused, so the ordinary path through the
        Animation tab ended in an error. A list that is computed once and used
        by everything cannot disagree with itself.

        The rule, in the order the engine allows:

          EXACT    the rig has one bone per curve triple.
          LONGER   the surplus bones stay at rest. Fenced by hosts_clip, which
                   carries the evidence and the one rename tolerance.
          SHORTER  the surplus CHANNELS have no bone. The applier at
                   0x002D55B8 takes its loop count from the SKELETON, so the
                   game does exactly this -- pgj.skel is 52 bones and 252 of
                   its 255 clips drive 53. Names must agree over the bones
                   they share, or length alone would offer a 73-bone horse rig
                   for a 52-bone walk.
          ACCESSORY a contiguous slice of a character's own .skel, because a
                   13-bone skel_hair clip has no standalone skeleton anywhere
                   on the disc.

        Ranked by name affinity FIRST, then by distance from the clip's own
        bone count. Sorting by bone count first looks right and is not: Red's
        skeleton carries his coat tail at 59 bones while many of his clips
        drive 52, so srd_load_a.anim sat behind 108 exact-length strangers and
        opened on bdg.skel. The game plays Red's animation on Red.
        """
        try:                                                # a clip made in the Studio: its template's character
            from . import animnew as _AN
            de = _data_editor_for(self)
            t = _AN.template_of(de.home, archive, clip_name) if de is not None else None
            if t:
                clip_name = t
        except Exception:                                   # noqa: BLE001
            pass
        idx = self.skeleton_index(archive)
        prefix = self.canonical_prefix(archive, want, clip_name)
        names = self.skeleton_names(archive)
        scored = []                      # (affinity_key, distance, label)
        keep = {}                        # label -> (bones, note)

        for n, c in sorted(idx.items()):
            note = ""
            if c == want:
                pass
            elif not prefix:
                continue
            elif c < want:
                if names.get(n, ())[:c] != prefix[:c]:
                    continue
                note = ("%s has %d bones and this clip drives %d, so the last "
                        "%d rotation triple(s) have nothing to move -- the "
                        "game leaves them out the same way."
                        % (n, c, want, want - c))
            elif not self.hosts_clip(archive, want, n, clip_name):
                continue
            scored.append((abs(c - want), n))
            keep[n] = (None, note)       # bones parsed lazily below

        for label, bones, note in self.accessory_skels(archive, want):
            scored.append((0, label))
            keep[label] = (bones, note or "")

        from . import bvh as BVH
        from . import skeleton as SK
        resolved = {}
        for _d, label in scored:
            if label in resolved:
                continue
            bones, note = keep[label]
            if bones is None:
                try:
                    bones = SK.parse(self.disc.read(archive, label))[2]
                except Exception:                          # noqa: BLE001
                    continue
            bones = bones[:want]
            resolved[label] = (bones, note, BVH.writable_rig(bones)[0])

        # A rig BVH cannot write is still perfectly good to WATCH -- the viewer
        # builds a bone hierarchy and does not care how many roots it has -- so
        # it stays on offer and only loses ties. That is enough to keep it from
        # ever being the default: 2 of SWAT.DAT's 236 skeletons are forests,
        # measured, so in practice the default always exports and the Export
        # button is never a trap.
        scored.sort(key=lambda t: (name_affinity(t[1], clip_name),
                                   not resolved.get(t[1], (0, 0, False))[2],
                                   t[0], str(t[1]).lower()))
        out, seen = [], set()
        for _d, label in scored:
            if label in seen or label not in resolved:
                continue
            seen.add(label)
            bones, note, writable = resolved[label]
            out.append((label, bones, note, writable))
        return out

    def part_pose(self, archive, bundle_name, mesh):
        """(offsets, skeleton name) to turn this part into a standing figure.

        Character meshes are stored in BONE-LOCAL space, so dumping them
        straight to OBJ piles every limb on the origin -- a tester opened one
        in Blender and got a crumpled ball, and called it "imploded". The bind
        pose is translation only (vif.to_bind_pose), so posing is an add of
        each vertex's own bone's world position and un-posing is the same
        subtraction.

        BOTH SIDES CALL THIS. Export adds what it returns, import subtracts
        what it returns, and neither writes anything into the file about it --
        which matters because BLENDER STRIPS COMMENTS. Any scheme that carried
        the offsets in an OBJ header would work perfectly in a test and then
        silently subtract nothing on the only path anybody uses.

        Returns ([], None) when the part is not skinned or no skeleton can be
        found. That answer is deterministic for a given disc, so export and
        import agree by construction: either both pose or neither does.
        """
        from . import skeleton as SK
        if not mesh.get("skinned") or not mesh.get("bones"):
            return [], None
        stem = bundle_name.rsplit(".", 1)[0]
        for suffix in ("_lods", ""):
            base = stem[:-len(suffix)] if suffix and stem.endswith(suffix) \
                else stem
            want = base + ".skel"
            for arc in (archive, "SWAT.DAT"):
                try:
                    bones = SK.parse(self.disc.read(arc, want))[2]
                except Exception:                          # noqa: BLE001
                    continue
                world = SK.world_positions(bones)
                bw = [world[b.name] for b in bones]
                zero = (0.0, 0.0, 0.0)
                offs = [bw[b] if (b is not None and b < len(bw)) else zero
                        for b in mesh["bones"][:len(mesh["verts"])]]
                if len(offs) < len(mesh["verts"]):
                    offs += [zero] * (len(mesh["verts"]) - len(offs))
                return offs, want
        return [], None

    def skel_world(self, archive, bundle_name):
        """Bind-pose world position of every bone of this bundle's skeleton,
        in .skel file order, or None if no skeleton can be found. Same search
        as part_pose."""
        from . import skeleton as SK
        stem = bundle_name.rsplit(".", 1)[0]
        for suffix in ("_lods", ""):
            base = stem[:-len(suffix)] if suffix and stem.endswith(suffix) \
                else stem
            for arc in (archive, "SWAT.DAT"):
                try:
                    bones = SK.parse(self.disc.read(arc, base + ".skel"))[2]
                except Exception:                          # noqa: BLE001
                    continue
                world = SK.world_positions(bones)
                return [world[b.name] for b in bones]
        return None

    def accessory_skels(self, archive, want):
        """Accessory rigs of exactly `want` bones, cut out of their character.

        An accessory animation drives ONLY the accessory -- a 13-bone
        skel_hair clip is 42 channels, not the character's 58 -- and no
        standalone .skel of that length exists, because the bones live inside
        the character's own file. So the rig has to be cut out before such a
        clip can be exported at all. See skeleton.split_accessory: SkelInsert
        is the ONE-BASED index of the first accessory bone.

        Returns [(label, bones, note)]. `note` carries any inconsistency in
        the stock data rather than swallowing it -- srd.acc overruns its own
        skeleton by one bone and ships in 57 archives.
        """
        import re
        from . import skeleton as SK
        out: list[Any] = []
        try:
            entries = list(self.disc.toc(archive))
        except Exception:                                  # noqa: BLE001
            return out
        for e in entries:
            low = e.name.lower()
            if not (low.endswith(".acc") or low.endswith(".tail")):
                continue
            stem = e.name.rsplit(".", 1)[0]
            try:
                txt = self.disc.read(archive, e.name).decode("latin-1", "replace")
                bones = SK.parse(self.disc.read(archive, stem + ".skel"))[2]
            except Exception:                              # noqa: BLE001
                continue
            for m in re.finditer(
                    r"Name\s+(\S+).*?SkelInsert\s+(\d+).*?NumBones\s+(\d+)",
                    txt, re.S):
                nm, ins, nb = m.group(1), int(m.group(2)), int(m.group(3))
                if nb != want:
                    continue
                _base, acc, note = SK.split_accessory(bones, ins, nb)
                if len(acc) != want:
                    continue
                out.append(("%s :: %s" % (stem, nm), acc, note))
        return out

    def canonical_prefix(self, archive, want, clip_name=""):
        """The bone-name prefix a `want`-bone clip expects, or None.

        Taken from the skeletons that are EXACTLY that length: whatever the
        majority of them agree on is what "bone i" means for a clip of this
        size.

        WHEN NOTHING IS EXACTLY THAT LENGTH, the clip's own family answers.
        Requiring an exact-length rig to anchor the names left 16 of SWAT.DAT's
        4,187 clips (measured) with no rig on offer at all -- 11 of them wolf
        clips driving 29 bones, while wlf.skel sits in the same archive with
        41. A 41-bone rig hosting a 29-bone clip is the ordinary LONGER case;
        it was excluded only because the anchor could not be built, so the
        answer was "nothing" for a question with an obvious answer.

        So: fall back to the rig named by the clip's own prefix. `wlf_dwn_bit`
        -> `wlf.skel` -> its first 29 names. That is the same family rule the
        ranking already trusts to put a clip on its own character, and it is
        strictly narrower than "anything goes" -- a rig still has to agree with
        it name-for-name to be offered.
        """
        from collections import Counter
        names = self.skeleton_names(archive)
        votes = Counter(v[:want] for v in names.values() if len(v) == want)
        if votes:
            return votes.most_common(1)[0][0]
        stem = str(clip_name or "").split("_", 1)[0].lower()
        if stem:
            for label, v in names.items():
                base = str(label).rsplit(".", 1)[0].lower()
                if base == stem and len(v) >= want:
                    return v[:want]
        return None

    def character_rig_index(self, archive="SWAT.DAT"):
        """Every character bundle in one archive with the rig size it needs.

        The Animation tab uses this to offer only the models a given clip's
        skeleton can actually drive. Reading it costs one pass over the
        bundles' chunk tables -- 310 bundles in SWAT.DAT, 0.27 s measured
        cold -- so it is cached per (disc, archive) rather than per request.
        """
        from .rsc import Rsc
        key = self._arc_key(archive)
        cache: "dict[Any, Any] | None" = getattr(self, "_rig_index", None)
        if cache is None:
            cache = self._rig_index = {}
        if key in cache:
            return cache[key]
        dave = self.disc.archive(archive)
        rows = []
        for e in dave:
            if not e.name.endswith("_lods.rsc"):
                continue
            try:
                b = Rsc(dave.read(e.name), e.name)
            except Exception:
                continue
            counts = [b.bone_count(c.index) for c in b.chunks
                      if c.tag == "MOD0"]
            if not counts:
                continue
            rows.append(dict(stem=e.name[:-9], file=e.name,
                             bone_count=max(counts),
                             textures=len(b.texture_table())))
        rows.sort(key=lambda r: r["stem"])
        cache[key] = rows
        return rows

    def keep_level(self, archive, manifest, area, lvl):
        """Put an already-consistent Level back in the cache after a write.

        Studio.write drops the cached Level for safety, but Level.apply has
        just reparsed this one against the bytes it wrote -- rebuilding it
        from the ISO on the next request repeats that work for nothing.
        """
        with self.lock:
            self._levels[(archive, manifest, area)] = lvl
            self._levels[(archive, manifest, lvl.area)] = lvl

    # A new level in the Data Editor's mods folder that is not on the working disc yet -- an imported Xbox level
    # (Coliseum: the Xbox game has it, the PS2 disc not) or a New .dat map before its first Build: listed with the
    # disc's levels and opened from its folder (packed in memory), to look at; a Build puts it on the disc, where
    # it can be edited like the others. One mod for both games: on the Xbox side as on the PS2 side.
    def _mods_level_folders(self):
        """{ARCHIVE: folder} of the levels the working disc has not: the mods folder's new ones, then the Xbox game's
        own the PS2 disc lacks (Coliseum), made the PS2's in the cache to show (rdrstudio/xboxmode.py)."""
        out = {}
        de = _data_editor_for(self)
        if de is None:
            return out
        try:
            from .xboxmode import xbox as _xbox
            X = _xbox(de)
            xlevels = X.xbox_level_archives()
        except Exception:                                   # noqa: BLE001
            X, xlevels = None, {}
        self._xbox_levels = set(getattr(X, "shipped_levels", set())) if X is not None else set()
        try:
            src = self.game or self.vanilla
            disc = {a.upper() for a in src.archives()} if src is not None else set()
        except Exception:                                   # noqa: BLE001
            disc = set()
        for group in ("lvls_m2", "lvls_m4", "lvls_sng"):
            top = os.path.join(de.mods, group)
            if not os.path.isdir(top):
                continue
            for f in os.listdir(top):
                folder = os.path.join(top, f)
                stem = "lvl_" + f[:-4].lower()
                if not (f.lower().endswith(".dat") and os.path.isdir(folder)):
                    continue
                have = {n.lower() for n in os.listdir(folder)}
                try:
                    xbox_game = X is not None and X.platform() == "xbox"
                except Exception:                           # noqa: BLE001
                    xbox_game = False
                # the PS2 bundle and the Xbox one side by side: shown from a PS2 copy of the Xbox files only when
                # those are the newer (a Blender pair). A pair the editor keeps (New .dat makes the .xrsc; its zone
                # edits go to the .znes) is shown from the folder itself: shown from the .xznes, a deleted model came
                # back and the next delete removed the wrong one (2026-11-18)
                def _newest(ext):
                    ts = [os.path.getmtime(os.path.join(folder, n)) for n in os.listdir(folder)
                          if n.lower().startswith(stem) and n.lower().endswith(ext)]
                    return max(ts) if ts else None
                xz, pz = _newest(".xznes"), _newest(".znes")
                xbox_view = xbox_game and stem + ".xrsc" in have and xz is not None and (pz is None or xz >= pz - 2)
                if stem + ".rsc" in have and not xbox_view:
                    out[("%s/%s" % (group, f)).upper()] = folder
                elif stem + ".xrsc" in have and X is not None:
                    # a new level imported for the Xbox only: shown from a PS2 copy made in the cache (the mods
                    # folder itself is left as it is)
                    try:
                        out[("%s/%s" % (group, f)).upper()] = X.converted_folder_level(
                            ("%s/%s" % (group, f)).upper(), folder)
                    except Exception:                       # noqa: BLE001
                        pass
        self._mods_only = set(out)
        for arc, path in sorted(xlevels.items()):
            if arc in out or arc in disc:
                continue
            try:
                out[arc] = X.converted_level(arc, path)
            except Exception:                               # noqa: BLE001
                continue
        return out

    def mods_levels(self, listed):
        """Catalog entries for the mods folder's new levels the working disc does not have (see above)."""
        from . import modes as _modes
        out = []
        folders = self._mods_level_folders()
        native = getattr(self, "_xbox_levels", set())
        for arc, _folder in sorted(folders.items()):
            if arc in listed:
                continue
            group, fname = arc.split("/", 1)
            name = fname[:-4].upper()                      # as the game's own are listed (RANCH2)
            showdown = group in ("LVLS_M2", "LVLS_M4")
            players = "2P" if group == "LVLS_M2" else "4P" if group == "LVLS_M4" else ""
            if arc in native:
                # one of the Xbox game's own (Coliseum): with the game's levels, as on the Xbox
                mode = "showdown2" if group == "LVLS_M2" else "showdown4" if group == "LVLS_M4" else "bonus"
                out.append(dict(archive=arc, name=name, group=group, base=name.upper(), mode=mode,
                                mode_label=_modes.MODE_LABELS[mode],
                                missions=[], players=players, from_mods=True, xbox_level=True))
                continue
            where = "Xbox" if arc not in getattr(self, "_mods_only", set()) else "mods folder"
            out.append(dict(archive=arc, name=name + (" (M, %s)" % where if showdown else " (S, %s)" % where),
                            group=group, base=name.upper(), mode="custom", mode_label="Custom levels",
                            missions=[], kind="showdown" if showdown else "single", players=players,
                            from_mods=True))
        return out

    def level(self, archive, reload=False, manifest=None, area=None):
        with self.lock:
            self.ensure_open()
            key = (archive, manifest, area)
            if reload:
                # `reload` means distrust everything, and until REQ-077 it only
                # reached the TOP layer. There are three more underneath: the
                # parsed Level here, then Game._cache holding a `Dave` whose
                # TOC was read once at construction, then that Dave's
                # IsoBacking holding the archive's extent captured from
                # iso.get(), then the ISO handle itself (now unbuffered --
                # see iso9660.Iso.__init__).
                #
                # Dropping the Dave rebuilds the middle two. It costs a TOC
                # re-parse, which is a handful of reads, NOT the 0.34-1.14 s
                # Level rebuild -- and a caller passing reload=1 is paying that
                # anyway. Writes through this process do not need it: patch()
                # keeps the in-memory TOC correct, and _drop_level is
                # deliberately left alone so the ordinary post-edit refresh
                # stays cheap. This is for the case where the bytes moved
                # under us -- another process, or a restore.
                for g in (self.game, self.vanilla):
                    if g is not None:
                        g._cache.pop(archive.upper(), None)
            # a level of the mods folder read again when its folder's files changed since (2026-11-29: an exported
            # .xrsc dropped into a new .dat -- by the Data Editor or Explorer -- left the open Studio showing the
            # blank level it had read before)
            cached = self._levels.get(key)
            if cached is not None and getattr(cached, '_mods_sig', None) is not None and \
                    self._view_sig(archive) != cached._mods_sig:
                self._levels.pop(key, None)
            if reload or key not in self._levels:
                # Fall back to the pristine disc while the working one is
                # locked by the emulator: browsing and inspecting still work,
                # only writing is unavailable. (self.disc: the game picked's view -- 2026-11-29)
                src = self.disc
                try:
                    on_disc = archive.upper() in {a.upper() for a in src.archives()}
                except Exception:                           # noqa: BLE001
                    on_disc = True
                sig = self._view_sig(archive)
                if not on_disc:
                    folder = self._mods_level_folders().get(archive.upper())
                    if folder:
                        src = _FolderLevelGame(src, archive, folder)
                lv = Level(src, archive, manifest, area=area)
                lv._mods_sig = sig
                lv.grow_by_rebuild = bool(src is self.game and self.rebuild_on_overflow)
                # A level whose parse hit a READ error is short some objects,
                # and caching it means editing a half-level for the rest of the
                # session. A decode error is different -- that file will fail
                # the same way every time, so caching it is correct.
                if any("short read" in e or "decompress" in e or "closed file" in e for e in lv.errors):
                    return lv
                self._levels[key] = lv
                # Alias the resolved area too: the first open asks with
                # area=None, every follow-up names the area the payload
                # returned, and the two keys used to build the same Level
                # twice (measured 0.34 s each on TOMB4).
                self._levels[(archive, manifest, lv.area)] = lv
            return self._levels[key]

    def asset_index(self, rebuild=False):
        """The disc-wide asset catalogue, built once and cached to disc.

        Built from the pristine disc: the catalogue answers "what models
        exist and where", which edits to placement files do not change.
        """
        with self.lock:
            if self._assets is None:
                from . import assets as assets_mod
                self._assets = assets_mod.AssetIndex(
                    self.vanilla, os.path.join(cfg.BACKUPS,
                                               "asset-index.json"))
        self._assets.data(rebuild=rebuild)
        return self._assets

    def _view_sig(self, archive):
        """What a level's view is read from: the game picked, its .dat folder's files, the waiting list."""
        de = _data_editor_for(self)
        try:
            w = os.path.getmtime(de._waiting_path()) if de is not None else 0
        except OSError:
            w = 0
        try:
            lay = self._xbox_layer().stamp() if self._xbox_side() else None
        except Exception:                                   # noqa: BLE001
            lay = None
        return (self._xbox_side(), self._mods_sig(archive), w, lay)

    def _mods_sig(self, archive):
        """The mods folder's files of a level (names, sizes, times), or None when it has no folder there."""
        de = _data_editor_for(self)
        if de is None:
            return None
        folder = os.path.join(de.mods, *archive.lower().split('/'))
        try:
            return tuple(sorted((e.name, e.stat().st_size, e.stat().st_mtime_ns) for e in os.scandir(folder)
                                if e.is_file()))
        except OSError:
            return None

    def _drop_level(self, archive):
        """Invalidate every cached view of an archive (all manifests/areas)."""
        with self.lock:
            for key in [k for k in self._levels if k[0] == archive]:
                self._levels.pop(key, None)

    def restore(self, clear_mods=False, save=True, save_name=None, include_new=True):
        """Copy the pristine disc over the working one. With clear_mods the Data Editor's own mod files go too
        (kept as a Saved Mod first): else they count as waiting and the next Build puts them back on the disc.
        -> (saved Mod name or None, files cleared)."""
        out = (None, 0)
        with self.lock:
            self.close()
            if not self.xbox_only:            # (no PS2 game: the history and, when asked, the mod's files only)
                shutil.copyfile(self.vanilla_path, self.modded_path)
            self.pending.clear()              # queued edits of the disc just replaced
            try:
                _data_editor(self).mirror_reset()
            except Exception:                              # noqa: BLE001
                pass
            # The history describes edits that no longer exist on disc; keeping
            # it would offer undos of a world that was just wiped away.
            if self.journal:
                self._clear_session()
            if clear_mods:
                try:
                    from . import dataeditor_more as _more
                    out = _more.more(_data_editor(self)).clear_for_reset(save, save_name, include_new)
                except Exception as ex:                         # noqa: BLE001
                    self.note("reset: the Data Editor's mod files stayed (%s)" % ex)
            self.open()
            self.note("restored modded ISO from vanilla")
        return out

    def diff(self):
        """Every file whose CONTENT differs from vanilla.

        Compares decompressed bytes, not stored bytes. Re-saving a file at
        zlib level 9 changes its stored form even when the content is
        byte-identical to vanilla, and reporting that as a modification would
        be a lie. Stored-bytes equality is used only as a fast "definitely
        unchanged" path.
        """
        with self.lock:
            # Nothing to compare while the working ISO is released. Say so
            # rather than raising AttributeError on None.
            self.ensure_open(force=True)
            if self.game is None:
                # The cause, not a guess at it: the disc can also be missing,
                # read-only, or held by another writer, and only one of the
                # four is the emulator. See locked_problem().
                raise api.DiscLocked(*self.locked_problem())
            changed = []
            for arc in self.game.archives():
                if self.job is not None and self.job.get("cancel"):
                    raise JobCancelled(self.job.get("label", ""))
                try:
                    a = self.game.archive(arc)
                    b = self.vanilla.archive(arc)
                except Exception:
                    continue
                bmap = {e.name: e for e in b}
                for e in a:
                    v = bmap.get(e.name)
                    if v is None:
                        continue
                    if (e.name.lower() not in getattr(a, "_files", ()) and e.size_comp == v.size_comp
                            and a.backing.read_at(e.offset, e.size_comp)
                            == b.backing.read_at(v.offset, v.size_comp)):
                        continue  # identical on disc, nothing to decompress
                    try:
                        if a.read(e) == b.read(v):
                            continue  # repacked but content-identical
                    except Exception:
                        pass  # undecodable -> fall through and report it
                    changed.append(dict(archive=arc, name=e.name,
                                        size=e.size_full,
                                        vanilla_size=v.size_full))
                self.game._cache.pop(arc.upper(), None)
                self.vanilla._cache.pop(arc.upper(), None)
            return changed

    # --------------------------------------------------------- checkpoints

    def checkpoint(self, label=""):
        """Save a restore point of everything that differs from vanilla.

        Built from the real diff rather than the journal, so it captures the
        disc's actual state even across restarts or edits made another way.
        Only changed files are stored, so a checkpoint is kilobytes rather
        than the 2.2 GB a full ISO copy would cost.
        """
        import base64
        import hashlib
        import json as _json
        with self.lock:
            changed = self.diff()
            files = []
            for c in changed:
                data = self.game.archive(c["archive"]).read(c["name"])
                files.append(dict(archive=c["archive"], file=c["name"],
                                  size=len(data),
                                  sha256=hashlib.sha256(data).hexdigest()[:16],
                                  data_b64=base64.b64encode(data).decode("ascii")))
            stamp = time.strftime("%Y%m%d-%H%M%S")
            safe = "".join(ch for ch in label if ch.isalnum() or ch in " _-").strip()
            safe = safe.replace(" ", "_")
            name = "%s%s" % (stamp, "_" + safe if safe else "")
            os.makedirs(cfg.BACKUPS, exist_ok=True)
            path = os.path.join(cfg.BACKUPS, name + ".checkpoint.json")
            doc = dict(format="rdrmod/1", name=label or ("checkpoint " + stamp),
                       notes="restore point", game="SLUS-20500",
                       created=time.strftime("%Y-%m-%d %H:%M:%S"),
                       checkpoint=True, files=files)
            with open(path, "w") as f:
                _json.dump(doc, f, indent=1)
            self.note("checkpoint '%s': %d changed file(s) -> %s"
                      % (doc["name"], len(files), path))
            return dict(ok=True, path=path, name=doc["name"], files=len(files))

    def checkpoints(self):
        out: list[Any] = []
        if not os.path.isdir(cfg.BACKUPS):
            return out
        import json as _json
        for fn in sorted(os.listdir(cfg.BACKUPS), reverse=True):
            if not fn.endswith(".checkpoint.json"):
                continue
            path = os.path.join(cfg.BACKUPS, fn)
            try:
                with open(path) as f:
                    doc = _json.load(f)
            except Exception:
                continue
            out.append(dict(path=path, file=fn, name=doc.get("name"),
                            created=doc.get("created"),
                            files=len(doc.get("files", [])),
                            bytes=os.path.getsize(path)))
        return out

    def restore_checkpoint(self, path):
        """Put the disc back exactly as it was when the checkpoint was taken.

        Anything changed since that is not in the checkpoint is reverted to
        vanilla first, so this is a true restore rather than an overlay.
        """
        import json as _json
        with self.lock:
            with open(path) as f:
                doc = _json.load(f)
            wanted = {(f["archive"], f["file"]) for f in doc.get("files", [])}
            group = self.journal.new_group()
            reverted = 0
            # One autosave for the whole restore, not one per file -- the
            # session document is tens of megabytes. See Journal.batch().
            with self.journal.batch():
                for c in self.diff():
                    key = (c["archive"], c["name"])
                    if key in wanted:
                        continue
                    original = self.vanilla.archive(c["archive"]).read(c["name"])
                    self.write(c["archive"], c["name"], original,
                               "restore checkpoint: revert %s" % c["name"], group)
                    reverted += 1
                applied, failed = apply_mod(doc, self.game)
                for a in applied:
                    data = self.game.archive(a["archive"]).read(a["file"])
                    self.journal.record(a["archive"], a["file"], data,
                                        "restore checkpoint '%s'" % doc.get("name"),
                                        group)
            self._levels = {}
            self.note("restored checkpoint '%s': %d file(s) applied, %d reverted"
                      % (doc.get("name"), len(applied), reverted))
            return dict(ok=not failed, name=doc.get("name"),
                        applied=len(applied), reverted=reverted, failed=failed)

    def file_diff(self, archive, name, context=3):
        """Line-level diff of one file against vanilla, when it is text."""
        import difflib
        with self.lock:
            try:
                stock = self.vanilla.archive(archive).read(name)
            except Exception:
                return dict(ok=False, error="no vanilla copy of %s" % name)
            current = self.game.archive(archive).read(name)
            if stock == current:
                return dict(ok=True, identical=True, lines=[])
            probe = current[:2048]
            texty = probe and sum(
                1 for c in probe if 32 <= c < 127 or c in (9, 10, 13)
            ) > len(probe) * 0.95
            if not texty:
                return dict(ok=True, identical=False, binary=True,
                            stock_size=len(stock), size=len(current),
                            lines=[])
            a = stock.decode("latin-1").splitlines()
            b = current.decode("latin-1").splitlines()
            lines = list(difflib.unified_diff(
                a, b, fromfile="vanilla", tofile="yours",
                n=context, lineterm=""))
            return dict(ok=True, identical=False, binary=False,
                        lines=lines[:4000], truncated=len(lines) > 4000)

    def revert_file(self, archive, name):
        """Restore one file from vanilla, leaving every other mod intact.

        Surgical undo: reads the pristine bytes and patches them back into the
        same slot. Always fits, because it is exactly what shipped there.
        """
        with self.lock:
            original = self.vanilla.archive(archive).read(name)
            used, slot = self.write(archive, name, original,
                                    "revert %s to vanilla" % name)
            self.note("reverted %s :: %s to vanilla (%d/%d bytes)"
                      % (archive, name, used, slot))
            return dict(ok=True, archive=archive, name=name,
                        used=used, slot=slot, size=len(original))

    # ------------------------------------------------------------- weapons

    def edit_gun(self, typename, changes, everywhere=True, dry=False):
        """Change a weapon's stats in every copy of swat.guns on the disc.

        Most gameplay files exist in SWAT.DAT *and* every level archive, and
        the level copy appears to win at runtime -- so editing only SWAT.DAT
        looks like it did nothing. Default is all 63 copies.
        """
        import zlib
        from . import guns

        with self.lock:
            archives = (self.game.locate("swat.guns") if everywhere
                        else ["SWAT.DAT"])
            applied, failed = [], []
            # One weapon edit = one undo step, however many copies it touches.
            group = self.journal.new_group()
            for arc in archives:
                d = self.game.archive(arc)
                try:
                    e = d.find("swat.guns")
                    new = guns.set_fields(d.read(e), typename, changes)
                    if e.compressed:
                        co = zlib.compressobj(9, 8, -15)
                        stored = len(co.compress(new) + co.flush())
                    else:
                        stored = len(new)
                    if stored > e.slot:
                        failed.append(dict(archive=arc, error=(
                            "needs %d stored bytes, slot is %d" % (stored, e.slot))))
                        continue
                    if dry:
                        applied.append(dict(archive=arc, stored=stored, slot=e.slot))
                    else:
                        used, slot = self.write(
                            arc, "swat.guns", new,
                            "%s: %s" % (typename, ", ".join(
                                "%s=%s" % kv for kv in changes.items())),
                            group=group)
                        applied.append(dict(archive=arc, stored=used, slot=slot))
                except Exception as ex:
                    failed.append(dict(archive=arc,
                                       error="%s: %s" % (type(ex).__name__, ex)))
            if not dry:
                self.note("%s edited in %d archive(s), %d failed"
                          % (typename, len(applied), len(failed)))
            return dict(ok=not failed, dry=dry, weapon=typename,
                        archives=len(archives), applied=applied, failed=failed)

    # ------------------------------------------------------------ creatures

    def edit_swt(self, filename, changes, everywhere=True, dry=False,
                 group=None):
        """Change combat fields in every copy of a `.swt` on the disc.

        A thin alias for `edit_creature` with a different field writer. The
        machinery -- locate every copy, check each against its own slot,
        journal them all as ONE undo step -- is identical and worth having in
        one place: a weapon edit touches 62 copies of `swat.guns`, and the
        same is true here.
        """
        from . import swt
        return self.edit_creature(filename, changes, everywhere=everywhere,
                                  dry=dry, group=group,
                                  setter=swt.set_fields, kind="combat")

    def edit_creature(self, filename, changes, everywhere=True, dry=False,
                      group=None, setter=None, kind="creature", archives=None,
                      grow=False):
        """Change creature fields in every copy of a .cr on the disc.

        Same shape as edit_gun: dry-run reports which copies fit, a real run
        journals all writes as ONE undo group. Creature edits are EXPERIMENTAL
        -- the Steam Deck build of this mod never worked in game, so nothing
        here claims success beyond "bytes applied and disc still boots".

        `group` lets a CALLER own the undo step. A preset that edits every
        creature on the disc calls this once per `.cr`, so opening a group
        here made "Moon gravity" 181 undo steps for one click. The default is
        unchanged: on its own this is still one step.

        `grow` relocates a copy that outgrew its slot into its archive's free
        run, exactly as the "allow files to grow" tick already does for a
        dropped file. Off by default and opt-in for the same reason it is
        there: relocation moves a payload, and the set of files with an
        undiscovered alignment need is not known to be empty (see
        dave.SECTOR_PINNED). What it is NOT is impossible: the character-stat
        route's old overflow advice said so in as many words, and measured
        on stock, 747 of the 939 files in that family fit SWAT.DAT's free
        run. See CAPABILITIES.md C-018 -- the retired sentence is quoted
        there and deliberately not repeated here, because the M3 check
        greps the whole toolkit for it.

        `archives` narrows the sweep to a caller-chosen subset. A model swap
        needs it: repointing `FileNameRender` is only legal in an archive that
        already holds the target bundle, and the median bundle is in 2 of the
        66 archives. Everything else -- the per-copy slot check, the failure
        list, the single undo group -- is identical, which is the whole reason
        this is a parameter rather than a second copy of the loop.
        """
        import zlib
        from . import creature
        write_fields = setter or creature.set_fields

        with self.lock:
            # `self.game` is None whenever the working ISO is not ours -- the
            # emulator has it, or it opened read-only. `write()` guards this
            # and raises the same thing the routes turn into a `disc_busy`
            # refusal, but this function reaches `game.locate` and
            # `game.archive` BEFORE the first write, so without this the
            # dry-run died on `'NoneType' has no attribute 'archive'` and the
            # user got a 500 fault instead of a refusal. The SAME exception as
            # `write()` on purpose -- it used to be the same hand-typed
            # sentence, which is how it came to name the emulator for all four
            # causes.
            if self.game is None:
                raise api.DiscLocked(*self.locked_problem())
            if archives is None:
                archives = (self.game.locate(filename) if everywhere
                            else ["SWAT.DAT"])
            applied, failed = [], []
            group = group or self.journal.new_group()
            for arc in archives:
                d = self.game.archive(arc)
                try:
                    e = d.find(filename)
                    old = d.read(e)
                    new = write_fields(old, changes)
                    if e.compressed:
                        co = zlib.compressobj(9, 8, -15)
                        stored = len(co.compress(new) + co.flush())
                    else:
                        stored = len(new)
                    # Both byte counts ride on every row, refused or not.
                    # `routes2` projects these straight into `api.plan`, and a
                    # refusal that cannot say how far over it is is not a
                    # message. Purely additive: `stored`, `slot`, `archive` and
                    # `error` all keep their old names and meanings.
                    row = dict(archive=arc, bytes_before=len(old),
                               bytes_after=len(new), stored=stored, slot=e.slot)
                    if stored > e.slot:
                        # Say whether there is room to MOVE it, not just that
                        # it does not fit where it sits. The two need opposite
                        # advice, and the caller cannot tell them apart from a
                        # byte count.
                        gap = d.largest_gap()[1]
                        row = dict(row, gap=gap, grow_possible=gap >= stored)
                        if not (grow and gap >= stored):
                            failed.append(dict(row, error=(
                                "needs %d stored bytes, slot is %d"
                                % (stored, e.slot))))
                            continue
                        row = dict(row, grown=True)
                    if dry:
                        applied.append(row)
                    else:
                        used, slot = self.write(
                            arc, filename, new,
                            "%s: %s" % (filename, ", ".join(
                                "%s=%s" % kv for kv in changes.items())),
                            group=group, grow=grow)
                        applied.append(dict(row, stored=used, slot=slot))
                except Exception as ex:
                    failed.append(dict(archive=arc,
                                       error="%s: %s" % (type(ex).__name__, ex)))
            if not dry:
                self.note("%s edited in %d archive(s), %d failed"
                          % (filename, len(applied), len(failed)))
            # `group` rides back so a caller writing a PAIR of files (the
            # Creatures panel saves a .cr and a .swt together) can hand it to
            # the second write and keep the pair one undo step.
            return dict(ok=not failed, dry=dry, creature=filename, kind=kind,
                        group=group, archives=len(archives),
                        applied=applied, failed=failed)

    # ------------------------------------------------------------------- boot

    # The intro sequence alone runs about 100 seconds. A shorter run cannot
    # tell a disc that plays from one that is frozen behind the logos, and
    # this project has already published a "boot passed" that meant nothing
    # for exactly that reason. 45s was less than half the floor; 185s is the
    # length that has actually distinguished a good disc from a bad one here.
    BOOT_SECONDS = 185
    BOOT_FLOOR = 100

    def boot_test(self, seconds=None):
        seconds = self.BOOT_SECONDS if seconds is None else int(seconds)
        if not self.pcsx2 or not os.path.exists(self.pcsx2):
            return dict(ok=False, error="PCSX2 not found at %r" % self.pcsx2)
        log = self.emulog
        launched_at = time.time()
        # PCSX2 refuses the ISO (errno 13) while our writable handle is open,
        # so release everything for the duration of the run. The next API
        # call reopens automatically.
        self.close()
        from . import system
        proc = system.start([self.pcsx2, "-fastboot", "-nogui", self.modded_path])
        self.note("launched PCSX2 for boot test (%ds)" % seconds)
        time.sleep(seconds)
        try:
            proc.terminate()
            proc.wait(timeout=10)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass

        self.open()

        # PCSX2 REWRITES emulog.txt from scratch on every launch, so the whole
        # file is this run's log -- there is nothing to diff against. Reading
        # from the previous size found an empty tail and reported healthy
        # boots as failures. Guard staleness by timestamp instead: if the log
        # predates the launch, PCSX2 never wrote and the result is unknown.
        text = ""
        stale = True
        if log and os.path.exists(log):
            if os.path.getmtime(log) >= launched_at - 5:
                stale = False
                with open(log, "r", errors="replace") as f:
                    text = f.read()
        if stale:
            self.note("boot test: emulator log not updated -- did PCSX2 start?")
            return dict(ok=False, booted=False, tlb_miss=0, stale=True,
                        error="PCSX2 did not write %s -- it may have failed to "
                              "launch, or is configured without file logging"
                              % log)
        tlb = text.count("TLB Miss")
        booted = "is executing" in text or "Elf entry" in text
        ok = booted and tlb == 0
        # A clean log is not a playing game. The run has to outlast the intro
        # before "it booted" means the disc is actually good, so a short run
        # says so in its own result rather than letting PASS speak for it.
        short = seconds < self.BOOT_FLOOR
        self.note("boot test: booted=%s tlb_miss=%d -> %s%s"
                  % (booted, tlb, "PASS" if ok else "FAIL",
                     " (only %ds -- proves little)" % seconds if short else ""))
        return dict(ok=ok, booted=booted, tlb_miss=tlb, seconds=seconds,
                    conclusive=not short, floor=self.BOOT_FLOOR,
                    caveat=("This ran %d seconds. The intro alone is about %d, "
                            "so a clean log here cannot tell a disc that plays "
                            "from one frozen behind the logos."
                            % (seconds, self.BOOT_FLOOR)) if short else "",
                    tail="\n".join(text.splitlines()[-60:]))


# ------------------------------------------------- progression write adapter
#
# progression.py takes a `Game` OR a bare `Dave`, and reaches for exactly
# three things: `.archive(name)`, then `.read`/`.find`/`.patch` on it, plus a
# `.writable` flag. It calls `Dave.patch` itself, which writes real bytes
# while leaving the journal with no record of them -- so an edit made this way
# could not be undone and would not appear in Changes.
#
# Rather than fork the module's careful slot arithmetic, hand it an object
# with that same tiny surface whose `patch` is `Studio.write`. Dry runs never
# reach patch at all, so they cost nothing and touch nothing.

class _ProgressionArchive:
    def __init__(self, studio, archive, label):
        self._s, self._arc, self._label = studio, archive, label

    def read(self, filename):
        return self._s.disc.archive(self._arc).read(filename)

    def find(self, filename):
        # plan() reads .slot and .compressed off this entry to decide whether
        # a change fits; it must describe the archive being WRITTEN.
        return self._s.disc.archive(self._arc).find(filename)

    def patch(self, filename, data):
        return self._s.write(self._arc, filename, data, self._label)


class _ProgressionDisc:
    writable = True

    def __init__(self, studio, label):
        self._s, self._label = studio, label

    def archive(self, name):
        return _ProgressionArchive(self._s, name, self._label)


# ---------------------------------------------------------- the feature gate

# Routes in THIS module that belong to a feature the manifest can hold back.
#
# routes2.py carries a feature id per route and drops the route from its
# dispatch table when the feature is off. Nothing equivalent existed here, so
# features.py's promise --
#
#     "A feature switched off here is genuinely absent from the server: the
#      route is never added to the dispatch table"
#
# -- was only ever true of the ~30 routes that had been moved into routes2.
# The other ~109 live in this module and answered on every build.
#
# It mattered. strings_editor is marked internal, and README.txt tells the
# reader the text editor is held back because it "is not good enough to hand
# over yet". On the release build GET /api/strings answered 200 with real
# data, and POST /api/string_set wrote UTF-16 tables into the user's working
# disc. Held back in the documentation, shipped in the binary.
#
# `INTERNAL_ONLY` means exactly that and does not pretend to be a feature id.
# Borrowing an unrelated id to mean "internal build only" reads as a fact
# about that feature to the next person, and it is not one.
INTERNAL_ONLY = "@internal"

# In-app guides: short name -> file. A fixed table, so the route can never be
# asked for an arbitrary path.
_GUIDES = {"modding": "MODDING_GUIDE.md",
           "custom-models": "HOWTO-CUSTOM-MODELS.md",
           "user-guide": "USER_GUIDE.md"}

_FEATURE_ROUTES = {
    "strings": "strings_editor",
    "string_set": "strings_editor",
    # The Roadmap tab is gone from both editions and ROADMAP.md is furnished
    # only into the internal bundle, so in a release build this route has
    # nothing to read. Gated rather than deleted: the internal build still
    # uses it.
    "roadmap": INTERNAL_ONLY,
}


def rank_skeletons(names, clip):
    """Order skeleton candidates so the clip's OWN character comes first.

    Nothing inside a `.anim` names its skeleton, so the tool matched on bone
    count alone and then took whichever name sorted first. That is arbitrary,
    and arbitrary is usually wrong: `ctn_cir_rgt_run.anim` would open against
    `aka.skel` because A beats C, and the character you were looking at moved
    like someone else.

    The clip's name says whose it is. `ctn_*` is ctn's, `srd_*` is Red's --
    the same prefix the model picker already keys on.

    MEASURED over the 4,166 clips in SWAT.DAT with a bone layout: the prefix
    names a real skeleton for 91.9% of them, and that skeleton has the right
    bone count for 77.2%. Alphabetical order disagreed with the name in 3,137
    cases, so this changes the default for roughly three clips in four.

    Ranking, never filtering. A wrong guess here is a pose, not a write, and
    the picker still lists everything that fits so the player can switch --
    which is the point: land on what the game does, then let them try others.
    """
    return sorted(names, key=lambda n: (name_affinity(n, clip), str(n).lower()))


def name_affinity(skel_name, clip):
    """How strongly this skeleton's name says it belongs to this clip.

    0 best, 3 worst. Split out from rank_skeletons because callers that also
    care about bone count need the TIER, not a position in a sorted list.
    """
    stem = str(clip or "").rsplit(".", 1)[0].lower()
    head = stem.split("_")[0]
    base = str(skel_name).rsplit(".", 1)[0].lower()
    # An accessory rig is labelled "<character> :: <accessory>", so take the
    # character off the front of that too.
    base = base.split(" :: ")[0]
    if base == stem:
        return 0                      # the whole clip name is a skeleton
    if head and base == head:
        return 1                      # its character's own skeleton
    if head and base.startswith(head):
        return 2                      # a variant of that character
    return 3


def _feature_allows(route):
    """False if `route` belongs to a feature this build holds back.

    Fails CLOSED on any error: an unreadable manifest must not silently open
    a route that was meant to be absent.
    """
    want = _FEATURE_ROUTES.get(route)
    if want is None:
        return True
    try:
        from . import features
        if want == INTERNAL_ONLY:
            return features.build() == "internal"
        return features.enabled(want)
    except Exception:
        return False


# ---------------------------------------------------------------- HTTP layer

def names_swat_get(studio, skel_name):
    """A skeleton's bone names from SWAT.DAT (where every character's .skel is), or None."""
    if not skel_name:
        return None
    try:
        return studio.skeleton_names("SWAT.DAT").get(skel_name)
    except Exception:                                      # noqa: BLE001
        return None


def _build_waiting(studio):
    """What the top bar's Build button would do: queued rebuilds and Data Editor files waiting for a Build."""
    de = _data_editor(studio)
    if studio.game is None:
        # PCSX2 has the disc: counting reads it, and must not race a booting emulator -- the last count stands
        c = getattr(de, "_wait_cache", None)
        n, folders = c[1] if c else (0, [])
    else:
        try:
            n, folders = de.waiting()
        except Exception:                                  # noqa: BLE001
            n, folders = 0, []
    q = studio.pending.summary()
    return dict(queued=q, data_editor=n, folders=folders,
                running=de.job.get("state") == "running",
                any=bool(q) or n > 0)


def _data_editor(studio):
    """DISC > Data Editor (rdrstudio/dataeditor.py), made on first use."""
    de = getattr(studio, "_data_editor", None)
    if de is None:
        from . import dataeditor
        de = studio._data_editor = dataeditor.DataEditor(studio)
    return de


class Handler(BaseHTTPRequestHandler):
    server_version = "RDRStudio/0.1"
    # `serve()` injects the real Studio before the first request (see
    # `Handler.studio = studio` at the bottom of this file), so every route
    # body can rely on it. Declared as Studio rather than None so the checker
    # can read the 256 `s = self.studio` uses below; the value stays None at
    # class-definition time exactly as before.
    studio: "Studio" = None     # type: ignore[assignment]

    def log_message(self, fmt, *args):
        pass  # keep the console clean; the app has its own log panel

    # ------------------------------------------------------------- utilities

    def _send(self, code, body, ctype="application/json"):
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode("utf-8")
        elif isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        # An edit this request queued for a rebuild (no room in its slot):
        # the page says so, and Play becomes "Rebuild and play".
        try:
            st = self.studio
            q = st.pending.take_new() if st is not None and st._pending is not None else []
            if q:
                self.send_header("X-RDR-Rebuild-Queued", ",".join(q))
        except Exception:                                  # noqa: BLE001
            pass
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionAbortedError):
            pass

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if not n:
            return {}
        return json.loads(self.rfile.read(n).decode("utf-8"))

    # The stream listing costs ~0.8 s cold (8,361 header reads plus the 256
    # sound-bank CSVs that carry the captions). Three routes want the same
    # rows, and the browsing UI hits all three, so it is cached on the Studio
    # -- keyed by disc path, because `s.disc` silently swaps to the pristine
    # ISO while PCSX2 holds the working one and the two are different discs.
    def _stream_rows(self):
        from . import streams as _st
        s = self.studio
        disc = _side_disc(s)                # Game: Xbox picked -> the Xbox game's (stream0..4.dat)
        key = disc.path
        cached = getattr(s, "_stream_cache", None)
        if cached and cached[0] == key:
            return cached[1]
        rows = _st.list_streams(disc)
        s._stream_cache = (key, rows)
        return rows

    def _streams_summary(self):
        from . import streams as _st
        return _st.summary(self._stream_rows())

    def _static(self, path):
        rel = posixpath.normpath(urllib.parse.unquote(path)).lstrip("/")
        if rel in ("", "."):
            rel = "index.html"
        full = os.path.join(WEB_ROOT, rel.replace("/", os.sep))
        if not os.path.abspath(full).startswith(os.path.abspath(WEB_ROOT)):
            return self._send(403, {"error": "forbidden"})
        if not os.path.isfile(full):
            return self._send(404, {"error": "not found: %s" % rel})
        ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
        with open(full, "rb") as f:
            self._send(200, f.read(), ctype)

    # ------------------------------------------------------------------- GET

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        q = urllib.parse.parse_qs(parsed.query)
        if not path.startswith("/api/"):
            return self._static(path)
        # Slow-request log, to stderr, permanently. A day was lost to "the app
        # does not load levels" because nothing recorded which route was
        # holding the one lock everything serialises on -- the answer had to
        # be reconstructed by curling routes one at a time from outside. Only
        # requests over a second are logged: the 3-second polls are the noise
        # this is protecting FROM, not the signal.
        t0 = time.perf_counter()
        try:
            # `disc_state` exists to REPORT ownership; it is polled every few
            # seconds and must never acquire the disc as a side effect. That
            # poll alone was enough to steal the ISO back from a booting PCSX2.
            if path[5:] not in ("config", "log", "disc_state", "warmup",
                                "settings", "profiles", "profile_get", "job", "anims_export_status",
                                "codemods", "codemods_status") and not path[5:].startswith("de_"):
                self.studio.ensure_open()
            return self._api_get(path[5:], q)
        except Exception as ex:
            import traceback
            traceback.print_exc()
            return self._send(500, {"error": "%s: %s" % (type(ex).__name__, ex)})
        finally:
            dt = time.perf_counter() - t0
            if dt > 1.0:
                print("[slow] GET %-28s %6.1fs" % (path[5:], dt),
                      file=sys.stderr, flush=True)

    def _api_get(self, route, q):
        s = self.studio
        one = lambda k, d=None: (q.get(k) or [d])[0]  # noqa: E731

        if not _feature_allows(route):
            return self._send(404, {"error": "no such route: %s" % route})

        if route.startswith("de_"):
            return self._de_get(route, q)

        if route == "config":
            return self._send(200, dict(
                vanilla=s.vanilla_path, modded=s.modded_path,
                pcsx2=s.pcsx2, emulog=s.emulog,
                modded_exists=os.path.exists(s.modded_path), xbox_only=s.xbox_only,
                pcsx2_exists=bool(s.pcsx2 and os.path.exists(s.pcsx2)),
            ))

        if route == "settings":
            from . import settings as settings_mod
            # `path` is reported so a caller can say WHERE the answers live
            # without recomputing it -- the server's environment is the only
            # one that knows, and a test driving this over HTTP may not be
            # running on the same OS as the Studio.
            return self._send(200, dict(settings=settings_mod.load(),
                                        defaults=settings_mod.DEFAULTS,
                                        path=settings_mod.path()))

        if route == "profiles":
            from . import settings as settings_mod
            return self._send(200, dict(profiles=settings_mod.profiles()))
        if route == "profile_get":
            from . import settings as settings_mod
            try:
                return self._send(200, dict(profile=settings_mod.get_profile(one("name", ""))))
            except ValueError as ex:
                return self._send(400, dict(error=str(ex)))

        if route == "characters":
            # Every *_lods.rsc on the disc: the cast, plus rigged props.
            out, seen = [], {}
            # SWAT.DAT last: a character added in the Studio lives only there.
            for arc in list_levels(s.disc) + ["SWAT.DAT"]:
                try:
                    d = s.disc.archive(arc)
                except Exception:
                    continue
                for e in d:
                    if e.ext != "rsc" or not e.name.endswith("_lods.rsc"):
                        continue
                    if e.name in seen:
                        continue
                    seen[e.name] = True
                    out.append(dict(file=e.name, stem=e.name[:-9],
                                    archive=arc, bytes=e.size_full))
            out.sort(key=lambda r: r["stem"])
            return self._send(200, dict(characters=out))

        if route == "character":
            from .rsc import Rsc
            from . import skeleton as skel, vif as vifmod
            arc, name = one("archive"), one("name")
            lod = int(one("lod", "0"))
            try:
                bundle = Rsc(s.disc.archive(arc).read(name), name)
            except Exception as ex:
                return self._send(404, dict(error=str(ex)))
            stem = name[:-9]
            picks = character_parts(bundle, s.disc.archive(arc), stem, lod)
            if not picks:
                return self._send(404, dict(error="%s has no models" % name))
            lods = getattr(picks, "body_count", 1)

            # Bone-local vertices mean nothing on their own; the paired .skel
            # puts them back together into a standing figure.
            bones, bworld, head = [], [], None
            for src in ("SWAT.DAT", arc):
                try:
                    _, _, parsed, _ = skel.parse(
                        s.disc.archive(src).read(stem + ".skel"))
                except Exception:
                    continue
                world = skel.world_positions(parsed)
                bones = [dict(name=b.name, pos=world[b.name]) for b in parsed]
                bworld = [world[b.name] for b in parsed]
                head = head_bone(parsed, world)
                break
            model = merge_models(bundle, picks, bworld, head)
            if not model:
                return self._send(404, dict(error="no part of %s decoded" % name))
            verts = model["verts"]

            flat: list[float] = []
            for v in verts:
                flat.extend(round(c, 4) for c in v)
            idx = []
            for t in model["tris"]:
                idx.extend(t)
            uvs: list[float] = []
            for uv in model["uvs"][:len(verts)]:
                uvs.extend(round(c, 5) for c in uv)
            table = bundle.texture_table()
            return self._send(200, dict(
                name=name, stem=stem, archive=arc, lod=lod, lods=lods,
                positions=flat, indices=idx,
                uvs=uvs if len(uvs) * 3 == len(flat) * 2 else [],
                verts=len(verts), tris=len(model["tris"]),
                skinned=bool(model.get("skinned")),
                bone_count=model.get("bone_count", 0),
                parts=model.get("parts", []),
                # [texture index, first triangle, triangle count]: which part of
                # the mesh each of the bundle's textures covers (a custom model
                # often has one texture per piece of clothing)
                groups=[[g[0], g[1], g[2]] for g in model.get("groups", [])],
                bones=bones, textures=len(table)))

        if route == "character_rigs":
            # Which character models could be driven by a clip that needs
            # `bones` bones. The bone count is the ONLY link -- a model's
            # per-vertex bone is an index into its skeleton's file order, so
            # feeding it a skeleton of a different length reads bones that
            # are not there. Byte 1 of a MOD0 states the rig size (see
            # Rsc.bone_count), which is what this filters on.
            from .rsc import Rsc
            arc = one("archive") or "SWAT.DAT"
            try:
                want_bones = int(one("bones", "0"))
            except ValueError:
                want_bones = 0
            try:
                rows = s.character_rig_index(arc)
            except Exception:
                # An archive with no character bundles is a normal answer, not
                # a fault -- most level archives hold none, and the caller then
                # falls back to SWAT.DAT.
                rows = []
            # Exact rig size first, then models rigged to MORE bones than the
            # clip drives. The surplus joints simply stay at bind pose, and
            # that is safe here for the same reason it is safe for skeletons:
            # the canonical rigs nest, so bone i is the same joint in both.
            #
            # This is the answer to "why do most animations only have a few
            # character models". Measured on the vanilla disc: 2,601 of 4,187
            # clips drive 53 bones, and only 12 of the 306 character bundles
            # in SWAT.DAT are rigged to exactly 53 -- while 140 more are
            # rigged to 52, which is the same rig minus one trailing bone.
            # Strict equality hid all 140.
            #
            # A model rigged to FEWER bones than the clip drives is NOT
            # offered: its per-vertex bone index would run off the end of its
            # own skeleton, which is a torn mesh rather than a stiff one.
            if not want_bones:
                out = list(rows)
            else:
                prefix = s.canonical_prefix(arc, want_bones)
                names = s.skeleton_names(arc)

                def agrees(r):
                    """Does this model's own rig mean the same thing this
                    clip does, over the bones they share?"""
                    if not prefix:
                        return False
                    stem = (r.get("stem") or r.get("name") or "").split("_lods")[0]
                    got = names.get(stem + ".skel")
                    if not got:
                        return False
                    ov = min(len(got), want_bones)
                    return got[:ov] == prefix[:ov]

                exact, near = [], []
                for r in rows:
                    c = r["bone_count"]
                    if c == want_bones:
                        r["fit"] = "exact"
                        exact.append(r)
                    elif agrees(r):
                        r["fit"] = ("%d extra bones, held at rest" % (c - want_bones)
                                    if c > want_bones else
                                    "%d fewer bones; those channels are ignored"
                                    % (want_bones - c))
                        near.append((abs(c - want_bones), r))
                out = exact + [r for _, r in sorted(near, key=lambda t: t[0])]
                if one("all"):
                    # Every other character too, retargeted by BONE NAME onto
                    # the clip: its own skeleton, each bone driven by the clip's
                    # bone of the same name (exact, then ignoring _ and case),
                    # the rest left at rest. Best first.
                    def _norm(x):
                        return re.sub(r"[^a-z0-9]", "", x.lower())
                    clip = list(names.get(one("skel") or "", ()) or names_swat_get(s, one("skel")) or ())
                    cx = {n.lower() for n in clip}
                    cn = {_norm(n) for n in clip}
                    have_ids = {id(r) for r in out}
                    extra = []
                    # a bundle with no .skel of its own: the skeleton its character's .cr names (FileNameSkel)
                    render_skel = {}
                    try:
                        from . import modelswap as _msw
                        for _cr, _v in _msw.facts_for(s.disc, s.vanilla).stock.items():
                            render_skel.setdefault(_v["render"], _v["skel"])
                    except Exception:                      # noqa: BLE001
                        pass
                    for r in rows:
                        if id(r) in have_ids:
                            continue
                        stem = (r.get("stem") or "").split("_lods")[0]
                        skel_file = stem + ".skel"
                        own = names.get(skel_file) or names_swat_get(s, skel_file)
                        if not own and render_skel.get(stem):
                            skel_file = render_skel[stem] + ".skel"
                            own = names.get(skel_file) or names_swat_get(s, skel_file)
                        r["skel"] = skel_file
                        if not own and clip and 0 < (r.get("bone_count") or 0) <= len(clip):
                            # no skeleton of its own anywhere: rigged in the standard order, so posed on the
                            # clip's own skeleton by index (its bones are the clip's first ones)
                            r["fit"] = "no skeleton of its own: posed on this clip's"
                            r["matched"] = r["bone_count"]
                            extra.append(r)
                            continue
                        if not own or not clip:
                            continue
                        m = sum(1 for n in own if n.lower() in cx or _norm(n) in cn)
                        if not m:
                            continue
                        r["fit"] = "%d of %d bones matched by name" % (m, len(own))
                        r["by_name"] = True
                        r["matched"] = m
                        extra.append(r)
                    extra.sort(key=lambda r: (-r["matched"] / max(1, r["bone_count"] or 1), r["stem"]))
                    out = out + extra
            return self._send(200, dict(archive=arc, bones=want_bones,
                                        models=out, total=len(rows),
                                        exact=sum(1 for r in out
                                                  if r.get("fit") == "exact")))

        if route == "character_rig":
            # The same character the Creatures tab draws, plus what it takes
            # to MOVE it: per-vertex bone influences, the bind pose those
            # influences are relative to, and the exact per-surface texture
            # slots. The Creatures tab does not need any of that, so it is a
            # separate route rather than more weight on `character`.
            #
            # The bind pose in this engine is translation-only -- a bone's
            # bind transform is just its accumulated offset
            # (skeleton.world_positions), with no rotation anywhere -- so a
            # client can skin with
            #     v' = sum_j w_j * M_j * (v_bind - bind_j)
            # and nothing else is needed. That is why only bind POSITIONS go
            # over the wire, not bind matrices.
            from .rsc import Rsc
            from . import skeleton as skel
            arc, name = one("archive"), one("name")
            lod = int(one("lod", "0"))
            try:
                bundle = Rsc(s.disc.archive(arc).read(name), name)
            except Exception as ex:
                return self._send(404, dict(error=str(ex)))
            stem = name[:-9] if name.endswith("_lods.rsc") else name
            picks = character_parts(bundle, s.disc.archive(arc), stem, lod, int(one("head", "0") or 0) or None)
            if not picks:
                return self._send(404, dict(error="%s has no models" % name))
            lods = getattr(picks, "body_count", 1)

            # WHICH skeleton to bind-pose against is a parameter, not the
            # model's own file. A clip is posed on one specific skeleton and
            # the mesh has to be bound to THAT one or the two disagree at
            # every joint -- and 81 of the 306 character bundles have no
            # <stem>.skel of their own at all, so insisting on it would
            # refuse a quarter of the cast. Any skeleton of the right length
            # is legitimate: the per-vertex bone is an index into file order.
            want = one("skel") or (stem + ".skel")
            order = [a for a in (one("skel_archive"), "SWAT.DAT", arc) if a]
            bones, bworld, head, hidx, skel_src = [], [], None, None, None
            for src in order:
                try:
                    _, _, parsed, _ = skel.parse(
                        s.disc.archive(src).read(want))
                except Exception:
                    continue
                world = skel.world_positions(parsed)
                at = {b.name: i for i, b in enumerate(parsed)}

                def _pi(b):
                    pn = b.parent if isinstance(b.parent, str) or b.parent is None else getattr(b.parent, "name", None)
                    return at.get(pn, -1)
                bones = [dict(name=b.name, pos=world[b.name], parent=_pi(b)) for b in parsed]
                bworld = [world[b.name] for b in parsed]
                head = head_bone(parsed, world)
                hidx = head_bone_index(parsed, world)
                skel_src = src
                break
            if not bones:
                return self._send(404, dict(
                    error="no %s on the disc, so there is no rig to animate "
                          "this model on" % want))
            rig = max((bundle.bone_count(i) for i, _ in picks), default=0)
            near = False
            if rig and rig < len(bones):
                # A model rigged to FEWER bones than the clip's skeleton, whose own
                # skeleton names the same joints in the same order over the bones
                # it has (52 of a 53-bone rig, or a custom character's own .skel):
                # the same rule the model list offers it by. Its vertices name
                # bones 0..rig-1, which are those same joints here; the clip's
                # surplus bones simply move nothing.
                own = None
                for src in (arc, "SWAT.DAT"):
                    own = s.skeleton_names(src).get(stem + ".skel")
                    if own:
                        break
                names = [b["name"] for b in bones]
                near = (bool(own) and len(own) == rig and tuple(own) == tuple(names[:rig])) or not own \
                    or want.lower() == stem + ".skel"      # its own, with a joint more than it uses (own01: the gun he holds)
            if rig and len(bones) != rig and not near:
                return self._send(400, dict(
                    error="%s is rigged to %d bones and %s has %d. A vertex "
                          "names its bone by index into the skeleton's file "
                          "order, so the two have to be the same length."
                          % (name, rig, want, len(bones))))

            # the hat where the character's own .swt has it: np3's hangs on his back (spine_02), own01 holds it, 52 wear none
            from . import hatbone as HB
            hat = None
            for src in (arc, "SWAT.DAT"):
                spec = HB.spec_for(s.disc.archive(src), stem)
                if spec.known:
                    if spec.wears is False:
                        picks = type(picks)([p for p in picks if not HB.is_hat(p[1])]) or picks
                    k = next((i for i, b in enumerate(bones) if b["name"] == spec.bone), None)
                    if k is not None:
                        hat = (bworld[k], k)
                    break
            model = merge_models(bundle, picks, bworld, head, hidx, hat=hat)
            if not model:
                return self._send(404, dict(error="no part of %s decoded" % name))
            verts = model["verts"]
            nb = len(bones)

            flat = []
            for v in verts:
                flat.extend(round(c, 4) for c in v)
            idx = []
            for t in model["tris"]:
                idx.extend(t)
            uvs = []
            for uv in model["uvs"][:len(verts)]:
                uvs.extend(round(c, 5) for c in uv)

            # Four influences per vertex is what a GPU skinning shader takes.
            # Measured over all 306 bundles that decode to a model (570,435
            # vertices at LOD 0): 380,220 name one bone, 83,286 two, 22,076
            # three, and none more than three -- so nothing is being dropped
            # here. Say so when it does happen rather than quietly
            # renormalising behind the reader's back.
            si, sw, over, orphan, rigid = [], [], 0, 0, 0
            for e in model.get("influences") or []:
                e = [(b, w) for b, w in e if b is not None and 0 <= b < nb]
                if not e:
                    # No bone at all: pin to the root so the vertex travels
                    # with the figure instead of collapsing onto the origin,
                    # which is what all-zero weights produce in the shader.
                    e = [(0, 1.0)]
                    orphan += 1
                if len(e) > 4:
                    over += 1
                    e = sorted(e, key=lambda t: -t[1])[:4]
                tot = sum(w for _, w in e) or 1.0
                for j in range(4):
                    si.append(e[j][0] if j < len(e) else 0)
                    sw.append(round(e[j][1] / tot, 5) if j < len(e) else 0.0)
            for p in model.get("parts", []):
                if p.get("attach") != "skin":
                    rigid += p["verts"]

            # its face's expressions (MPH0), for a cutscene's facial track: which of the points above each one moves
            face = None
            if one("face"):
                import struct as _struct
                from .rsc import face_order, mph_targets
                try:
                    raw = next(bundle.raw(c.index) for c in bundle.chunks if c.tag == "MPH0")
                    many, at = _struct.unpack_from("<H", raw, 2)[0], 0
                    try:
                        order = face_order(s.disc.archive(arc).read(stem + "_face.mod"))
                    except Exception:                      # noqa: BLE001
                        try:
                            order = face_order(s.disc.read("SWAT.DAT", stem + "_face.mod"))
                        except Exception:                  # noqa: BLE001
                            order = None
                    for p in model.get("parts", []):
                        if p["verts"] == many and p.get("attach") != "skin":
                            face = dict(start=at, count=many, targets=[
                                dict(name=n, index=i, move=[round(v, 5) for v in m])
                                for n, i, m in mph_targets(raw, bundle.model(p["chunk"]), order)])
                            break
                        at += p["verts"]
                except Exception:                          # noqa: BLE001
                    face = None
            table = bundle.texture_table()
            groups: list[dict[str, Any]] = []
            for slot, start, count in model.get("groups") or ():
                if groups and groups[-1]["texture"] == slot \
                        and groups[-1]["start"] + groups[-1]["count"] == start * 3:
                    groups[-1]["count"] += count * 3
                else:
                    groups.append(dict(start=start * 3, count=count * 3,
                                       texture=slot))
            used = sorted({g["texture"] for g in groups
                           if g["texture"] is not None})
            return self._send(200, dict(
                name=name, stem=stem, archive=arc, lod=lod, lods=lods, face=face,
                skel=want, skel_archive=skel_src,
                own_skel=(want.lower() == (stem + ".skel").lower()),
                positions=flat, indices=idx,
                uvs=uvs if len(uvs) * 3 == len(flat) * 2 else [],
                skin_index=si, skin_weight=sw,
                verts=len(verts), tris=len(model["tris"]),
                skinned=bool(model.get("skinned")),
                bone_count=model.get("bone_count", 0),
                parts=model.get("parts", []),
                rigid_verts=rigid, orphan_verts=orphan, over_four=over,
                bones=bones, groups=groups,
                textures=[dict(i=i, name=table[i][1]["name"],
                               width=table[i][1]["width"],
                               height=table[i][1]["height"])
                          for i in used if 0 <= i < len(table)]))

        if route == "level_characters":
            # The cast actually present in a level. An enemy node's `Type` is
            # the three-letter stem of a *_lods.rsc in the same archive, so a
            # mission can be shown populated with its real actors instead of
            # a field of identical capsules.
            from .rsc import Rsc
            from . import skeleton as skel, vif as vifmod
            arc = one("archive")
            lod = int(one("lod", "1"))
            lvl = s.level(arc, area=one("area") or None)
            wanted: dict[str, int] = {}
            for n in lvl.nodes:
                t = n.props.get("Type")
                if n.kind == "enemy" and isinstance(t, str) and t.strip():
                    wanted.setdefault(t.strip().lower(), 0)
                    wanted[t.strip().lower()] += 1

            dave = s.disc.archive(arc)
            names = {e.name for e in dave}

            # The player, for the spawn markers. levelflow.csv says who you
            # play each mission as -- mission 1 is `mrd` (Red), most of the
            # rest `srd`. Without this a spawn is an anonymous cone in a level
            # full of named actors.
            player = None
            try:
                from . import campaign as camp
                stem = arc.rsplit("/", 1)[-1].rsplit(".", 1)[0].lower()
                for m in camp.summary(s.disc)["missions"]:
                    lvl_name = (m.get("Level") or "").lower().replace("lvl_", "")
                    if not lvl_name:
                        continue
                    if stem.startswith(lvl_name[:8]) or lvl_name.startswith(stem[:8]):
                        who = (m.get("Character") or "").strip().lower()
                        if who and (who + "_lods.rsc") in names:
                            player = who
                            break
            except Exception:
                pass
            if player:
                wanted.setdefault(player, 0)

            out = []
            for stem, count in sorted(wanted.items()):
                file = stem + "_lods.rsc"
                if file not in names:
                    out.append(dict(type=stem, count=count, model=None,
                                    why="no %s in this archive" % file))
                    continue
                try:
                    bundle = Rsc(dave.read(file), file)
                    picks = character_parts(bundle, dave, stem, lod)
                    bworld, head = [], None
                    for src in ("SWAT.DAT", arc):
                        try:
                            _, _, parsed, _ = skel.parse(
                                s.disc.archive(src).read(stem + ".skel"))
                        except Exception:
                            continue
                        world = skel.world_positions(parsed)
                        bworld = [world[b.name] for b in parsed]
                        head = head_bone(parsed, world)
                        break
                    model = merge_models(bundle, picks, bworld, head)
                except Exception as ex:
                    out.append(dict(type=stem, count=count, model=None,
                                    why=str(ex)))
                    continue
                if not model:
                    out.append(dict(type=stem, count=count, model=None,
                                    why="no part of %s decoded" % file))
                    continue

                verts = model["verts"]      # merge_models already posed them

                flat = []
                for v in verts:
                    flat.extend(round(c, 4) for c in v)
                idx = []
                for t in model["tris"]:
                    idx.extend(t)
                uvs = []
                for uv in model["uvs"][:len(verts)]:
                    uvs.extend(round(c, 5) for c in uv)
                out.append(dict(
                    type=stem, count=count, file=file, lod=lod,
                    parts=[p["name"] for p in model.get("parts", [])],
                    model=dict(positions=flat, indices=idx,
                               uvs=uvs if len(uvs) * 3 == len(flat) * 2 else [],
                               groups=[[g[0], g[1], g[2]] for g in model.get("groups", [])],
                               verts=len(verts), tris=len(model["tris"]))))
            return self._send(200, dict(archive=arc, characters=out,
                                        player=player))

        if route == "character.png":
            # A texture out of an arbitrary bundle. The level texture route
            # resolves the LEVEL's rsc, which is the wrong bundle entirely for
            # a character living in the same archive.
            from .rsc import Rsc
            from . import texture as T
            try:
                bundle = Rsc(s.disc.archive(one("archive")).read(one("name")),
                             one("name"))
            except Exception as ex:
                return self._send(404, dict(error=str(ex)))
            table = bundle.texture_table()
            i = int(one("i", "0"))
            if not (0 <= i < len(table)):
                return self._send(404, dict(error="no texture %d" % i))
            _, info, mip, pal = table[i]
            res = T.decode(bundle.raw(mip.index),
                           T.parse_palette(bundle.raw(pal.index)))
            if not res:
                return self._send(404, dict(error="texture %d did not decode" % i))
            w, h, rgba = res
            return self._send(200, T.encode_png(w, h, rgba), "image/png")

        if route == "edit_stamp":
            # Sync edits (the switch under Reset to stock, 2026-12-06): what changes when anything is edited -- the
            # Studio's history, the PS2 working disc, the Data Editor's mods folder -- so the page syncs the other game
            return self._send(200, s.edit_stamp())
        if route.startswith("ai_logic_"):
            # Logic > AI Logic: the .stateb state machines (rdrstudio/ailogic.py, 2026-12-06)
            from . import ailogic as _ai
            if route == "ai_logic_meta":
                return self._send(200, _ai.meta())
            if route == "ai_logic_archives":
                return self._send(200, dict(rows=_ai.archives(s)))
            if route == "ai_logic_list":
                return self._send(200, dict(rows=_ai.files(s, one("archive"), one("q") or "", one("ext") or "stateb")))
            if route == "ai_logic_file":
                return self._send(200, _ai.read(s, one("archive"), one("name")))
            if route == "ai_logic_machine":
                # Logic Bricks: a behaviour table with every state file it names (2026-12-08)
                return self._send(200, _ai.machine(s, one("archive"), one("name")))
        if route == "side_sync":
            # the header's Sync to PS2 / to Xbox, before its build: the Xbox layer's edits handed across (2026-12-06)
            return self._send(200, s.side_sync(one("target") or "xbox"))
        if route == "sync_edits_set":
            from .sideonly import set_sync
            de = _data_editor_for(s)
            if de is not None:
                set_sync(de, one("on") in ("1", "true", "yes"))
            return self._send(200, dict(ok=True, sync_edits=s._sync_on()))
        if route == "side_state":
            # Game: Xbox edits not on the PS2 working disc yet (the header's Sync mods to PS2)
            return self._send(200, s.side_state())
        if route == "disc_state":
            # Whether the working ISO is grabbable right now, WITHOUT taking
            # it. Polled by the header so "why won't the game open" is visible
            # instead of something you have to already understand.
            #
            # NOTE this route must not call ensure_open(). It is polled every
            # few seconds, and reopening here is what used to snatch the disc
            # back out from under a booting PCSX2.
            held = s.game is not None
            free = False if held else s.free_for_emulator()
            # a build writing the working disc right now (Play waits for it: PCSX2 would read a half-written disc)
            building = None
            de = getattr(s, "_data_editor", None)
            if de is not None and de.job.get("state") == "running":
                building = de.job.get("label") or "Data Editor build"
            elif (getattr(s, "_rebuild_job", None) or {}).get("state") == "running":
                building = "Rebuilding .dat files"
            else:
                try:
                    from . import codemods as _cm
                    if _cm.job_status().get("state") == "running":
                        building = "Code Mods build"
                except Exception:                               # noqa: BLE001
                    pass
            return self._send(200, dict(
                studio_holds=held, free_for_emulator=(not held) and free,
                locked_by_other=(not held) and not free,
                handed_over=bool(getattr(s, "_handed_over", False)),
                pending_rebuild=s.pending.summary(),
                rebuild_job=getattr(s, "_rebuild_job", None),
                build_waiting=_build_waiting(s), building=building))

        if route in ("codemods", "codemods_status"):
            # Code Mods (the original research's noclip/freeze/camera-lock hooks). READ-ONLY: looks at the stock ISO,
            # the working ISO and the RDR_CODEMODS.iso output without taking the disc from anyone.
            from . import codemods
            if route == "codemods_status":
                return self._send(200, codemods.job_status())
            return self._send(200, codemods.describe(
                s.vanilla_path, s.modded_path,
                os.path.join(os.path.dirname(s.modded_path), "RDR_CODEMODS.iso")))

        if route == "levels":
            # Levels carry which part of the game they belong to: a campaign
            # mission number, a Showdown 2P/4P variant, or unused by the
            # mission list. On disc the three sit intermixed.
            from . import modes
            try:
                cat = modes.catalog(s.disc, stock=s.vanilla)
                cat += s.mods_levels({e["archive"].upper() for e in cat})
                try:                    # too big for the PS2: a warning beside it in the list (2026-11-29)
                    from .dataeditor_more import more as _more
                    big = _more(_data_editor(s)).ps2_level_sizes()
                    for e in cat:
                        if e["archive"].lower() in big:
                            e["ps2_big"] = big[e["archive"].lower()]
                except Exception:                           # noqa: BLE001
                    pass
                # the game's levels in their groups again (Coliseum among the Showdown maps)
                order = {"campaign": 0, "bonus": 1, "showdown2": 2, "showdown4": 3, "frontend": 4, "custom": 5}
                cat.sort(key=lambda e: (order.get(e["mode"], 9),
                                        e["missions"][0]["number"] if e.get("missions") else 99, e["name"]))
                return self._send(200, cat)
            except Exception:
                out = []
                for a in list_levels(s.disc):
                    out.append(dict(archive=a, name=a.rsplit("/", 1)[-1][:-4],
                                    group=a.split("/")[0], mode="campaign",
                                    mode_label="Campaign", missions=[],
                                    base=a.rsplit("/", 1)[-1][:-4]))
                return self._send(200, out)

        if route == "modes":
            from . import modes
            return self._send(200, modes.summary(s.disc))

        if route == "hidden":
            # Cut and dev content left on the retail disc. SWAT.DAT carries
            # .lvl manifests that no shipped archive owns -- dated backups,
            # "-borked" versions, demo-era layouts -- and 100+ enemy rosters
            # for levels that never shipped (arena, bank, barbershop...).
            import re as _re
            d = s.disc.archive("SWAT.DAT")
            names = {e.name for e in d}
            shipped_stems = set()
            for a in list_levels(s.disc):
                shipped_stems.add(a.rsplit("/", 1)[-1][:-4].lower())

            manifests = []
            for e in d:
                if e.ext != "lvl":
                    continue
                stem = e.name[:-4].replace("lvl_", "")
                refs = []
                try:
                    text = d.read(e).decode("latin-1")
                    refs = [t.strip() for t in
                            text.replace("{", " ").replace("}", " ").split()
                            if "." in t]
                except Exception:
                    pass
                present = sum(1 for r in refs if r.lower() in names)
                manifests.append(dict(
                    manifest=e.name, stem=stem, refs=len(refs),
                    present=present, loadable=present > 0,
                    shipped=stem in shipped_stems or stem[:8] in shipped_stems))

            rosters = []
            for e in d:
                if e.ext != "enm":
                    continue
                m = _re.match(r"(?:copy of )?lvl_([a-z0-9_\-\.]+?)(?:_var_\d+)?\.enm$",
                              e.name)
                if not m:
                    continue
                stem = m.group(1)
                base = _re.sub(r"\d+$", "", stem)
                if stem in shipped_stems or base in shipped_stems or \
                        stem[:8] in shipped_stems:
                    continue
                rosters.append(dict(file=e.name, stem=stem, size=e.size_full))

            curiosities = [n for n in sorted(names)
                           if "konami" in n or n.startswith("copy of ")
                           or "borked" in n or "demo" in n]
            return self._send(200, dict(
                manifests=sorted(manifests, key=lambda m: (m["shipped"], m["manifest"])),
                rosters=sorted(rosters, key=lambda r: r["file"]),
                curiosities=curiosities))

        if route == "archives":
            # `headroom` is what you could reclaim by repacking, and
            # `repack_status` says whether repacking this archive is known to
            # be safe. They belong together: headroom you must not take is not
            # headroom. See rdrstudio/dave.py for how the three states are
            # decided -- each "verified" was earned by playing the game past
            # its title screen, and "untested" stays its own answer.
            from .dave import repack_status
            out = []
            for a in s.disc.archives():
                d = s.disc.archive(a)
                try:
                    _, gap = d.largest_gap()
                except Exception:
                    gap = None
                out.append(dict(archive=a, magic=d.magic, count=d.count,
                                size=d.size, largest_gap=gap,
                                repack_status=repack_status(a)))
            # The cache is NOT dropped here any more.
            #
            # This used to `s.disc._cache.pop(a.upper(), None)` after each
            # archive, presumably to bound memory while walking all 66. The
            # cost was invisible until measured: it re-parses every archive
            # from a 2.2 GB ISO on every call AND leaves the cache empty for
            # whatever runs next, so the route was slow and it made the next
            # route slow too. Cold, this call ran over 180 seconds and the
            # `levels` request behind it took another 20.
            #
            # Because every disc-touching route serialises on one lock and the
            # front end polls every 3 seconds, that turned into a backlog the
            # server could not drain: the window opened with an empty level
            # list and stayed there. Reported as "not loading any levels" --
            # it was loading them, behind three minutes of work.
            #
            # Keeping the parsed TOCs costs tens of MB against a tool that
            # already holds decoded level geometry, and every other route was
            # already relying on that cache existing.
            return self._send(200, out)

        if route == "level":
            arc = one("archive")
            lvl = s.level(arc, reload=one("reload") == "1",
                          manifest=one("manifest") or None,
                          area=one("area") or None)
            out = lvl.to_json()
            # An archive can hold several playable areas -- Brimstone's is
            # the town plus six interiors -- so the viewport needs to know
            # which one it is showing and what else it could show.
            from .rsc import area_stem
            out["area"] = lvl.area
            out["areas"] = [dict(rsc=a, name=area_stem(a))
                            for a in lvl.areas()]
            out["own"] = bool(s._stockless_folder(arc))     # a level of the user's own: its moves go another way
            # the level's exits (doorwork): their AI room boxes drawn as "Level exit" (2026-12-09: an exit was an
            # unmarked AI room, often hidden, so it "did not show up")
            try:
                from . import doorwork as _dwx
                out["level_exits"] = _dwx.list_exits(s, arc, lvl)
            except Exception:                               # noqa: BLE001
                out["level_exits"] = {}
            # whose file each is, for Layers > Only this sub area's objects (doorwork.area_files)
            try:
                out["area_files"] = _dwx.area_files(s, arc)
            except Exception:                               # noqa: BLE001
                out["area_files"] = {}
            return self._send(200, out)

        if route in ("assets", "assets_summary"):
            index = s.asset_index(rebuild=one("rebuild") == "1")
            # One parser for both routes. If the list and the counts beside
            # it read the query differently they drift, and a category with
            # "412" next to it opens on an empty table.
            filters = dict(
                query=one("q", ""), category=one("category") or None,
                archive=one("archive") or None, area=one("area") or None,
                form=one("form") or None, reach=one("reach") or None,
                size=one("size") or None, flag=one("flag") or None,
                shared_only=one("shared") == "1")
            if route == "assets":
                return self._send(200, index.search(
                    limit=int(one("limit", "400")), **filters))
            out = index.summary(**filters)
            # The counts for the facet the user is already standing in must
            # ignore that facet, or every row but the chosen one reads zero
            # and there is no way back out of a filter.
            for axis in ("category", "form", "reach", "size"):
                if filters.get(axis):
                    out["facets"][axis] = index.summary(
                        exclude=axis, **filters)["facets"][axis]
            # Flags are the one axis you can pick several of, so "how many
            # rows does this row give me" is a different sum -- dropping the
            # axis wholesale advertised counts no click could produce. See
            # AssetIndex.flag_facet. With nothing picked it returns exactly
            # what the plain tally did, so this is safe to run every time.
            out["facets"]["flag"] = index.flag_facet(**filters)
            out["categories"] = out["facets"]["category"]
            return self._send(200, out)

        if route == "asset":
            index = s.asset_index()
            name = one("name", "")
            arc = one("archive") or None
            if arc:
                return self._send(200, index.placements_for(
                    name, arc, one("area") or None))
            rec = index.asset(name)
            if rec is None:
                return self._send(404, dict(error="no asset named %r" % name))
            return self._send(200, rec)

        if route == "campaign":
            from . import campaign
            data = campaign.summary(s.disc)
            # Link each mission to the level archive it loads, so the
            # campaign view can open it in 3D.
            levels = {a.rsplit("/", 1)[-1][:-4].lower(): a
                      for a in list_levels(s.disc)}
            for m in data["missions"]:
                key = m["Level"].lower()
                if key.startswith("lvl_"):
                    key = key[4:]
                arc = levels.get(key)
                if arc is None:
                    # Archive names are truncated on disc (lvl_traingood ->
                    # TRAINGOO.DAT), so fall back to the longest prefix match.
                    cands = [(len(k), a) for k, a in levels.items()
                             if key.startswith(k) or k.startswith(key)]
                    if cands:
                        arc = max(cands)[1]
                m["archive"] = arc
            return self._send(200, data)

        if route == "creatures":
            from . import creature
            return self._send(200, dict(
                creatures=creature.list_creatures(s.disc),
                groups=creature.FIELD_GROUPS))

        if route == "creature":
            from . import creature, swt as swtmod
            name = one("name")
            data = s.disc.read("SWAT.DAT", name)
            try:
                stock = creature.read_fields(s.vanilla.read("SWAT.DAT", name))
            except Exception:                              # noqa: BLE001
                # A character added in the Studio (Add Character) is not on
                # the unedited disc: its own values are its stock.
                stock = creature.read_fields(data)

            # The combat sheet lives in a SECOND file. `.cr` holds health and
            # movement; every damage number is in `<stem>.swt`, and neither
            # file has the other's fields -- .swt has no hit points at all.
            # Returning them together is what lets one panel answer "how tough
            # is this character" instead of sending the user to the Files tab
            # to find a name they would have to already know.
            combat = combat_stock = None
            stem = name.rsplit(".", 1)[0] + ".swt"
            if s.disc.locate(stem):
                try:
                    combat = swtmod.read(s.disc.read("SWAT.DAT", stem))
                    try:
                        combat_stock = swtmod.summary(
                            s.vanilla.read("SWAT.DAT", stem))
                    except Exception:                      # noqa: BLE001
                        combat_stock = swtmod.summary(s.disc.read("SWAT.DAT", stem))
                except Exception:                          # noqa: BLE001
                    # A character whose .swt will not parse still has a
                    # perfectly good .cr, and the panel is more useful with
                    # half the data than with an error page.
                    combat = combat_stock = None
            return self._send(200, dict(
                name=name, fields=creature.read_fields(data), stock=stock,
                copies=len(s.disc.locate(name)),
                combat_file=stem if combat else None,
                combat=combat, combat_stock=combat_stock,
                combat_copies=len(s.disc.locate(stem)) if combat else 0))

        if route == "guns":
            from . import guns
            data = s.disc.read("SWAT.DAT", "swat.guns")
            return self._send(200, dict(
                weapons=guns.summary(data), groups=guns.FIELD_GROUPS,
                # Enum fields get a dropdown of the values the disc uses
                # instead of a free number box. See guns.CHOICES.
                choices=guns.CHOICES,
                copies=len(s.disc.locate("swat.guns"))))

        if route == "gun":
            from . import guns
            data = s.disc.read("SWAT.DAT", "swat.guns")
            w = guns.find(data, one("name"))
            if w is None:
                return self._send(404, {"error": "no weapon named %r" % one("name")})
            vanilla = guns.find(s.vanilla.read("SWAT.DAT", "swat.guns"), one("name"))
            return self._send(200, dict(
                weapon=w.to_json(full=True),
                stock={k: v["value"] for k, v in vanilla.fields.items()} if vanilla else {},
                editable=sorted(guns.EDITABLE)))

        if route == "movies":
            # The FMV cutscenes. They sit in PSS/ on the ISO itself, not in a
            # Dave archive, so they are read straight off the disc image.
            from . import pss
            want = one("name")
            files = [f for f in s.disc.iso.files()
                     if f.path.upper().endswith(".PSS")]
            files.sort(key=lambda f: f.path)
            if not want:
                return self._send(200, dict(movies=[
                    dict(path=f.path, name=f.path.split("/")[-1],
                         bytes=f.size) for f in files]))
            hit = next((f for f in files
                        if f.path.split("/")[-1].lower() == want.lower()), None)
            if not hit:
                return self._send(404, {"error": "no movie %r" % want})
            # Scan the WHOLE file: the duration comes from the last pack's
            # SCR, so a truncated read reports a truncated running time.
            data = s.disc.iso.read_at(hit.lba * 2048, hit.size)
            try:
                info = pss.scan(data)
            except ValueError as ex:
                return self._send(200, dict(ok=False, name=want, error=str(ex)))
            size = pss.video_size(data)
            return self._send(200, dict(
                ok=True, name=hit.path.split("/")[-1], path=hit.path,
                bytes=hit.size, packs=info["packs"], seconds=info["seconds"],
                mux_rate_bps=info["mux_rate_bps"], streams=info["streams"],
                width=size[0] if size else None,
                height=size[1] if size else None))

        if route == "movie_export":
            # Handed out with an .mpg extension because that is what it is --
            # an MPEG-2 Program Stream. Most players open it directly; the
            # audio is Sony's private-stream ADPCM, so some will show video
            # only, which is the file's nature and not a fault in the export.
            want = one("name") or ""
            hit = next((f for f in s.disc.iso.files()
                        if f.path.upper().endswith(".PSS")
                        and f.path.split("/")[-1].lower() == want.lower()), None)
            if not hit:
                return self._send(404, {"error": "no movie %r" % want})
            data = s.disc.iso.read_at(hit.lba * 2048, hit.size)
            self.send_response(200)
            self.send_header("Content-Type", "video/mpeg")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Content-Disposition",
                             'attachment; filename="%s.mpg"'
                             % want.rsplit(".", 1)[0])
            self.end_headers()
            self.wfile.write(data)
            return

        if route == "stills":
            # The `.ipu` full-screen images: menus, logos, loading screens.
            # 251 entries but only 63 distinct files -- the same three are
            # copied into ~62 level archives -- so the listing deduplicates by
            # name and counts the copies rather than repeating them.
            from . import ipu
            rows = []
            rows_by_name: dict[str, Any] = {}
            for arc in s.disc.archives():
                try:
                    toc = s.disc.toc(arc)
                except Exception:
                    continue
                for e in toc:
                    if e.ext.lower() != "ipu":
                        continue
                    if e.name in rows_by_name:
                        rows_by_name[e.name]["copies"] += 1
                        continue
                    try:
                        data = s.disc.read(arc, e.name)
                    except Exception as ex:
                        row = dict(name=e.name, archive=arc, ok=False,
                                   error=str(ex), copies=1, bytes=0)
                    else:
                        row = ipu.describe(e.name, data)
                        row.update(archive=arc, copies=1)
                    rows_by_name[e.name] = row
                    rows.append(row)
            rows.sort(key=lambda r: r["name"])
            return self._send(200, dict(
                stills=rows, distinct=len(rows),
                total_entries=sum(r["copies"] for r in rows),
                # Stated in the API response, not only in the UI, so a caller
                # that skips the UI learns where the pictures come from. This
                # said "pixels are NOT decoded" long after ipudec.py landed;
                # still_png had been serving decoded pictures the whole time.
                renderable=True,
                note="Dimensions are read from each file's header. The "
                     "bitstream is MPEG-2 intra data with no sequence or "
                     "picture header -- the game programs those parameters "
                     "into the PS2 IPU itself -- so still_png decodes it with "
                     "the parameters recovered from the game's IPU driver "
                     "(rdrstudio/ipudec.py). still_export hands out the exact "
                     "bytes."))

        if route == "still_png":
            # The decoded picture, as a PNG the browser can show. The decoder
            # is rdrstudio/ipudec.py; every parameter in it was recovered from
            # the game's own IPU driver rather than searched for.
            from . import ipu, ipudec
            want = one("name") or ""
            arc = one("archive") or ""
            hit = None
            for a in ([arc] if arc else s.disc.archives()):
                try:
                    toc = s.disc.toc(a)
                except Exception:
                    continue
                for e in toc:
                    if e.name.lower() == want.lower():
                        hit = (a, e)
                        break
                if hit:
                    break
            if not hit:
                return self._send(404, {"error": "no still %r" % want})
            data = s.disc.read(hit[0], hit[1].name)
            try:
                w, h, rgb = ipudec.decode(data)
            except Exception as ex:
                return self._send(200, dict(ok=False, name=want,
                                            error="%s: %s" % (type(ex).__name__, ex)))
            try:
                import io as _io
                from PIL import Image
            except ImportError:
                return self._send(500, {"error": "Pillow is not installed"})
            buf = _io.BytesIO()
            Image.frombytes("RGB", (w, h), bytes(rgb)).save(buf, "PNG")
            png = buf.getvalue()
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", str(len(png)))
            self.end_headers()
            self.wfile.write(png)
            return

        if route == "still_export":
            # The exact bytes, container and all. Nothing is transcoded,
            # because nothing here can decode them yet -- handing out a file
            # that claimed to be a PNG would be a lie.
            from . import ipu
            want = one("name") or ""
            arc = one("archive") or ""
            hit = None
            for a in ([arc] if arc else s.disc.archives()):
                try:
                    toc = s.disc.toc(a)
                except Exception:
                    continue
                for e in toc:
                    if e.name.lower() == want.lower():
                        hit = (a, e)
                        break
                if hit:
                    break
            if not hit:
                return self._send(404, {"error": "no still %r" % want})
            try:
                data = s.disc.read(hit[0], hit[1].name)
            except Exception as ex:
                return self._send(404, {"error": str(ex)})
            if not ipu.is_ipu(data):
                return self._send(400, {"error": "%s is not an ipum file"
                                                 % want})
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Content-Disposition",
                             'attachment; filename="%s"' % want)
            self.end_headers()
            self.wfile.write(data)
            return

        if route == "sounds":
            # Every sound in a `.bd` bank, taken from the `.hd` region table.
            #
            # This used to say "split on the ADPCM END flag", and it was still
            # saying it after the code below had moved to the `.hd` -- the same
            # stale sentence that also sat in app.js and cost an earlier pass a
            # session, because the two index spaces are not the same list and
            # the prose named the wrong one. Measured: 154 of the 155 banks
            # disagree between them (snd_00 is 30 by the `.hd` and 58 by the
            # flag), because 3,432 of the 3,486 regions close with a one-block
            # END|LOOP|LOOP_START terminator the flag counts as its own sound.
            # The flag survives only as the fallback inside sounds_with_rates,
            # for the 1 bank whose header does not parse.
            from . import vag
            arc = one("archive") or "BANKS.DAT"
            name = one("name")
            if not name:
                banks = sorted(e.name for e in s.disc.archive(arc)
                               if e.name.lower().endswith(".bd"))
                # banks made in the Studio (sndbanks) waiting in the mod's BANKS.DAT folder for the next build
                from . import sndbanks
                have = {b.lower() for b in banks}
                made = sndbanks.made(_data_editor_for(s))
                for b in made:
                    n = "snd_%d.bd" % b
                    if n not in have:
                        try:
                            if _bank_read(s, arc, n):
                                banks.append(n)
                        except Exception:                       # noqa: BLE001
                            pass
                return self._send(200, dict(archive=arc, banks=banks,
                                            made=[dict(bank=b, **v) for b, v in sorted(made.items())]))
            try:
                data = _bank_read(s, arc, name)
            except Exception as ex:
                return self._send(404, {"error": str(ex)})
            gate = vag.looks_like_adpcm(data)
            if gate < 0.99:
                return self._send(200, dict(
                    ok=False, name=name, gate=round(gate, 4),
                    error="this is not SPU-ADPCM (scores %.3f, needs 0.99)"
                          % gate))
            # Prefer the `.hd`: it states each sound's offset AND its sample
            # rate, which the body cannot. Rates really do vary inside one
            # bank -- snd_00 alone carries 12000 through 24000 -- so playing
            # everything at one rate is audibly wrong.
            hd = None
            try:
                hd = _bank_read(s, arc, name[:-3] + ".hd")
            except Exception:
                pass
            snds = vag.sounds_with_rates(data, hd)
            return self._send(200, dict(
                ok=True, archive=arc, name=name, bytes=len(data),
                gate=round(gate, 4), rates_from=snds[0]["source"] if snds else None,
                sounds=[dict(index=x["index"], offset=x["offset"],
                             blocks=x["blocks"], rate=x["rate"],
                             samples=x["blocks"] * vag.SAMPLES_PER_BLOCK)
                        for x in snds]))

        if route == "sound_memory_check":
            # Before a PS2 build: the levels whose sound banks no longer fit (_sound_memory_check) -- a level over
            # its sound memory does not load (sher70 with snd_03 378 KB longer, 2026-11-30)
            try:
                return self._send(200, dict(ok=True, levels=_sound_memory_check(s)))
            except Exception as ex:                             # noqa: BLE001
                return self._send(200, dict(ok=False, error_text=str(ex), levels=[]))

        if route == "xsound_banks":
            # Media > Audio with Game: Xbox picked: the Xbox game's own banks (an .xhd / .xbd pair each), named as the
            # PS2's (snd_03.bd) so the bank catalogue's titles fit; xbox_only: the ones the PS2 has not
            from .dataeditor_more import more as _more
            g = _more(_data_editor(s))._xbox_game()
            if g is None:
                return self._send(200, {"ok": False, "error": "The Xbox game files are not set (Data Editor > Settings)"})
            stems = set()
            for a in g.archives:
                for n in g.archives[a].get('names', []):
                    low = n.lower().rsplit('/', 1)[-1]
                    if low.startswith('snd_') and low.endswith('.xhd'):
                        stems.add(low[:-4])
            try:
                ps2 = {e.name.lower()[:-3] for e in s.vanilla.archive("BANKS.DAT") if e.name.lower().endswith(".bd")}
            except Exception:                                  # noqa: BLE001
                ps2 = set()
            from . import sndbanks
            made = sndbanks.made(_data_editor(s))
            for b in made:                         # made in the Studio: the mod's own (Master) copy
                if _xbox_mod_bank_data(s, "snd_%d.bd" % b) is not None:
                    stems.add("snd_%d" % b)
                    ps2.add("snd_%d" % b)
            banks = sorted(st + ".bd" for st in stems)
            return self._send(200, {"ok": True, "banks": banks, "xbox_only": sorted(st + ".bd" for st in stems - ps2),
                                    "made": [dict(bank=b, **v) for b, v in sorted(made.items())]})

        if route == "xsound_list":
            # Media > Audio: the Xbox game's own sounds of a bank (rdrstudio/xsound.py), named from its .td, stereo
            # pairs as one; with index, the one whose sound has the shape of the PS2's sound #index is marked
            from . import vag, xsound
            name = one("name")
            mod = one("mod") in ("1", "true")                  # the Xbox side: the mod's copy (PS2 sounds put in)
            try:
                bank = _xbox_bank(s, name, mod=mod)
                entries = bank.entries()
            except Exception as ex:                            # noqa: BLE001
                return self._send(200, {"ok": False, "error": str(ex)})
            suggest = None
            idx = one("index")
            paired = None
            if idx not in (None, ""):                          # the game's own table's pair for this PS2 sound
                try:
                    hd0 = s.vanilla.read("BANKS.DAT", name[:-3] + ".hd")
                    for e in xsound.pair_plan(_bank_csv(s, name), hd0, bank):
                        if e["index"] == int(idx):
                            keys = set(e["xbox_keys"])
                            paired = next((i for i, en in enumerate(entries) if keys & set(en["keys"])), None)
                except Exception:                              # noqa: BLE001
                    paired = None
            try:                                               # each entry's PS2 sound, the other way round
                hd0 = s.vanilla.read("BANKS.DAT", name[:-3] + ".hd")
                back = {}
                for e in xsound.pair_plan(_bank_csv(s, name), hd0, bank):
                    for k in e["xbox_keys"]:
                        back.setdefault(k, (e["index"], e["name"]))
                for en in entries:
                    hit = next((back[k] for k in en["keys"] if k in back), None)
                    en["ps2_index"], en["ps2_name"] = hit if hit else (None, None)
            except Exception:                                  # noqa: BLE001
                pass
            if idx not in (None, "") and not mod:
                try:
                    data = _bank_read(s, "BANKS.DAT", name)
                    hd = _bank_read(s, "BANKS.DAT", name[:-3] + ".hd")
                    snd = vag.sounds_with_rates(data, hd)[int(idx)]
                    pcm = vag.decode(data, snd["offset"], snd["blocks"] * vag.BLOCK)
                    e = xsound.envelope(pcm, snd["rate"] or 22050)
                    best = (0.0, None)
                    for i, en in enumerate(entries):
                        a, r = bank.sound(en["keys"], 0)
                        best = max(best, (xsound.likeness(e, xsound.envelope(a, r)), i))
                    if best[1] is not None and best[0] > 0.6:
                        suggest = best[1]
                except Exception:                              # noqa: BLE001
                    suggest = None
            return self._send(200, {"ok": True, "entries": entries, "suggest": suggest, "paired": paired})

        if route == "xsound_bank_plan":
            # Media > Audio, "Xbox weapon sounds" / "Xbox versions...": every PS2 sound of a bank with the Xbox sound
            # the game's own snd_<n>.csv gives it (its PS2 rows and its Xbox rows, xsound.pair_plan), each marked
            # whether the Xbox's differs from the PS2's (the Xbox kept most old recordings as they were)
            import numpy as np
            from . import vag, xsound
            name = one("name")
            try:
                bank = _xbox_bank(s, name)
                data = _bank_read(s, "BANKS.DAT", name)
                hd = _bank_read(s, "BANKS.DAT", name[:-3] + ".hd")
                text = _bank_csv(s, name)
                plan = xsound.pair_plan(text, hd, bank)
            except Exception as ex:                            # noqa: BLE001
                return self._send(200, {"ok": False, "error": str(ex)})
            snds = vag.sounds_with_rates(data, hd)
            # "different" against the GAME's own sounds (after a change the bank's are the Xbox's already)
            try:
                vdata = s.vanilla.read("BANKS.DAT", name)
                vsnds = vag.sounds_with_rates(vdata, s.vanilla.read("BANKS.DAT", name[:-3] + ".hd"))
                if len(vsnds) != len(snds):
                    raise ValueError
            except Exception:                                  # noqa: BLE001
                vdata, vsnds = data, snds
            try:
                room, tight = _bank_room(s, name)
            except Exception:                                  # noqa: BLE001
                room, tight = None, None
            for e in plan:
                sd = snds[e["index"]]
                vd = vsnds[e["index"]]
                try:
                    a, r = bank.sound(e["xbox_keys"], 0)
                    pcm = np.array(vag.decode(vdata, vd["offset"], vd["blocks"] * vag.BLOCK), float)
                    lk = xsound.likeness(xsound.envelope(pcm, vd["rate"] or 22050), xsound.envelope(a, r))
                    e.update(like=round(lk, 2), differs=lk < 0.9, xbox_secs=round(len(a) / r, 2))
                except Exception:                              # noqa: BLE001
                    e.update(like=None, differs=False, xbox_secs=None)
                e.update(ps2_rate=sd["rate"], ps2_secs=round(sd["blocks"] * 28 / (sd["rate"] or 22050), 2))
            return self._send(200, {"ok": True, "name": name, "entries": plan, "sounds": len(snds),
                                    "bank_bytes": len(data), "room": room, "tight": tight})

        if route == "xsound_wav":
            # one Xbox sound (an entry's keys side by side: a stereo pair plays in stereo) as a WAV
            from . import xsound
            try:
                bank = _xbox_bank(s, one("name"), mod=one("mod") in ("1", "true"))
                keys = [int(k) for k in (one("keys") or "").split(",") if k.strip()]
                frames, rate = bank.sound(keys, int(one("v") or 0))
            except Exception as ex:                            # noqa: BLE001
                return self._send(404, {"error": str(ex)})
            wav = xsound.wav_bytes(frames, rate)
            self.send_response(200)
            self.send_header("Content-Type", "audio/wav")
            self.send_header("Content-Length", str(len(wav)))
            self.end_headers()
            self.wfile.write(wav)
            return

        if route == "sound_wav":
            # One sound as a playable WAV.
            #
            # This lived in `_api_post` and nothing could reach it. The front
            # end plays a sound by pointing an <audio src> at it and saves one
            # with an <a download>, both of which are GETs, so every ▶ and
            # every save in the bank browser got `404 no such route:
            # sound_wav`; a POST reached the branch and died on `NameError:
            # one` -- `one()` only exists in _api_get. That is why "BANKS
            # sounds do not load": not the codec, not the DAVE container, a
            # route in the wrong method.
            #
            # It also has to index sounds the SAME WAY the listing does.
            # `sounds` and `sound_import` both use sounds_with_rates (the .hd
            # region table); this used split_sounds (the END flag). They are
            # not the same list: measured across the disc, 154 of the 155
            # banks disagree, because nearly every sound ends with a one-block
            # terminator -- 3,432 of the 3,486 regions close with the same
            # 16 bytes, `00 07 77 77...`, flags END|LOOP|LOOP_START -- and the
            # END flag counts that block as a sound of its own. snd_00 is 30
            # sounds by the .hd and 58 by the flag, snd_50 is 130 against 260.
            # So #17 in the table played whatever sat at flag-index 17, and
            # above the halfway mark it 404'd.
            from . import vag
            arc = one("archive") or "BANKS.DAT"
            name = one("name")
            snd_idx = int(one("index", "0"))
            try:
                data = s.vanilla.read(arc, name) if one("game") == "1" else _bank_read(s, arc, name)
            except Exception as ex:
                return self._send(404, {"error": str(ex)})
            hd = None
            try:
                hd = (s.vanilla.read(arc, name[:-3] + ".hd") if one("game") == "1" else _bank_read(s, arc, name[:-3] + ".hd"))
            except Exception:
                pass
            snds = vag.sounds_with_rates(data, hd)
            if not 0 <= snd_idx < len(snds):
                return self._send(404, {"error": "sound %d of %d"
                                                 % (snd_idx, len(snds))})
            snd = snds[snd_idx]
            # The bank's own rate wins. `rate` stays a parameter for the 1 of
            # 155 banks whose .hd does not parse (snd_9999.bd), where there is
            # nothing to be authoritative about; 22050 is what the decoded
            # lengths sound sensible at.
            rate = int(one("rate") or 0) or snd["rate"] or 22050
            wav = vag.to_wav(vag.decode(data, snd["offset"],
                                        snd["blocks"] * vag.BLOCK), rate=rate)
            self.send_response(200)
            self.send_header("Content-Type", "audio/wav")
            self.send_header("Content-Length", str(len(wav)))
            self.send_header("Content-Disposition",
                             'inline; filename="%s_%02d.wav"'
                             % (name.rsplit(".", 1)[0], snd_idx))
            self.end_headers()
            self.wfile.write(wav)
            return

        # ------------------------------------------------------- game rules
        # rdrstudio/progression.py. Every one of these is a thin wrapper: the
        # module already returns JSON-ready dicts with a confidence tag on
        # each claim, and the UI renders those tags rather than flattening
        # them. `s.disc` is passed even to difficulty_info, which does not
        # strictly need a disc, so the difficulty names and the two unlock
        # messages are read out of swat.strtbl NOW instead of trusted from a
        # constant -- the page shows them as evidence.

        if route == "progression":
            from . import progression
            return self._send(200, progression.summary(s.disc))

        if route == "progression_levelflow":
            from . import progression
            return self._send(200, progression.read_levelflow(s.disc))

        if route == "progression_unlockables":
            from . import progression
            return self._send(200, progression.read_unlockables(s.disc))

        if route == "progression_difficulty":
            from . import progression
            return self._send(200, progression.difficulty_info(s.disc))

        if route == "progression_cheats":
            from . import progression
            return self._send(200, progression.cheats(s.disc))

        if route == "progression_can_unlock_difficulty":
            # Answers "why is that control greyed out" with the addresses,
            # instead of hiding the control and leaving it a mystery.
            from . import progression
            return self._send(200, progression.unlock_all_difficulties_note())

        # ---------------------------------------------------- AI vocabulary
        # Read-only reference. aivocab bakes both name tables in as data and
        # touches neither the ISO nor the executable, so this answers with no
        # disc open.

        if route == "aivocab":
            from . import aivocab
            return self._send(200, dict(
                conditions=[c.to_json() for c in aivocab.CONDITIONS],
                count=len(aivocab.CONDITIONS),
                unnamed_ids=list(aivocab.UNNAMED_IDS),
                never_used=list(aivocab.NEVER_USED),
                action_min=aivocab.ACTION_MIN,
                action_max=aivocab.ACTION_MAX,
                action_names_available=False,
                action_note=aivocab.ACTION_NO_NAME))

        # -------------------------------------------------- streamed audio
        # The 8,361 `.stm` files: voice, music and ambience. Headers only --
        # decoding is pure Python at 1-2 M samples/s, so the corpus would take
        # ~16 minutes. The listing reads 1.35% of the archive and takes under
        # a second; audio is fetched one file at a time, on click.

        if route == "level_music":
            # the level editor's song select (_level_music): the level's music list and the music streams to pick from
            try:
                info = _level_music(s, one("archive") or "", one("area") or None)
            except Exception as ex:                         # noqa: BLE001
                return self._send(200, {"error": str(ex), "rows": []})
            rows = self._stream_rows()
            info["music"] = sorted((dict(name=r["name"], seconds=round(r.get("seconds") or 0, 1),
                                         caption=r.get("caption") or "", looping=bool(r.get("looping")))
                                    for r in rows if r.get("kind") == "music"), key=lambda d: d["name"])
            return self._send(200, info)

        if route == "load_show_options":
            # Level > Load screen: every human character and body animation the load screen can use (loadhold)
            from . import loadhold as _lh
            try:
                return self._send(200, {"characters": _lh.characters(s), "anims": _lh.anim_list(s),
                                       "weapon_anims": _lh.weapon_anim_list(s)})
            except Exception as ex:                         # noqa: BLE001
                return self._send(200, {"error": str(ex), "characters": [], "anims": []})

        if route == "anim_added":
            # the animations the Studio added (animnew.added): Animations offers to delete those
            from . import animnew as _AN
            de = _data_editor_for(s)
            return self._send(200, {"added": _AN.added(de.home) if de is not None else {}})

        if route == "load_show_sounds":
            # Level > Load screen > Sounds: its animations' sound keyframes, named (loadhold.sounds_info)
            from . import loadhold as _lh
            try:
                if one("list") is not None:
                    return self._send(200, {"list": int(one("list")), "sounds": _lh.sound_list(s, int(one("list")))})
                return self._send(200, _lh.sounds_info(s, one("archive") or ""))
            except Exception as ex:                         # noqa: BLE001
                return self._send(200, {"error": str(ex)})

        if route == "load_hold":
            # Level > Load screen: a single player level's load screen time (loadhold.py)
            from . import loadhold as _lh
            try:
                return self._send(200, _lh.info(s, one("archive") or ""))
            except Exception as ex:                         # noqa: BLE001
                return self._send(200, {"error": str(ex)})

        if route == "load_show_preview":
            # Level > Load screen preview (loadpreview.py): the .lsh's values, the film colour filter, the name's font
            from . import loadpreview as _lp
            try:
                return self._send(200, _lp.preview(s, one("archive") or "", one("code") or None, one("clip") or None,
                                                    one("clip_end") or None))
            except Exception as ex:                         # noqa: BLE001
                return self._send(200, {"error": str(ex)})

        if route == "load_show_actor":
            # Level > Load screen preview: an extra character's files (loadhold.actor_files)
            from . import loadhold as _lh
            try:
                return self._send(200, _lh.actor_files(s, one("code") or "", one("clip") or ""))
            except Exception as ex:                         # noqa: BLE001
                return self._send(200, {"error": str(ex)})

        if route == "track_speeds":
            # 3D editor > Track...: the speeds the level's scripts set (trackspeed.py)
            from . import trackspeed as _ts
            try:
                return self._send(200, {"speeds": _ts.listing(s, one("archive") or "")})
            except Exception as ex:                         # noqa: BLE001
                return self._send(200, {"error": str(ex), "speeds": []})

        if route == "load_show_room":
            # Level > Load screen: whether the PS2 level has the memory for these extras (loadhold.ps2_room)
            from . import loadhold as _lh
            try:
                import json as _json
                return self._send(200, {"room": _lh.ps2_room(s, one("archive") or "", _json.loads(one("extras") or "{}"))})
            except Exception as ex:                         # noqa: BLE001
                return self._send(200, {"error": str(ex)})

        if route == "load_show_props":
            # Level > Load screen: the models a prop can be (loadhold.prop_models)
            from . import loadhold as _lh
            try:
                return self._send(200, {"props": _lh.prop_models(s)})
            except Exception as ex:                         # noqa: BLE001
                return self._send(200, {"error": str(ex)})

        if route == "load_show_font.png":
            from . import loadpreview as _lp
            png = _lp.font_png(s, one("archive") or "", int(one("page", "0") or 0))
            if png is None:
                return self._send(404, {"error": "no such font page"})
            return self._send(200, png, "image/png")

        if route == "load_show_tex.png":
            from . import loadpreview as _lp
            png = _lp.tex_png(s, one("archive") or "", one("name") or "")
            if png is None:
                return self._send(404, {"error": "no such texture"})
            return self._send(200, png, "image/png")

        if route == "load_show_file.bin":
            # a file as the load show sees it: the level's own copy, else SWAT.DAT's (the preview's clip and skeleton)
            from . import loadpreview as _lp
            data = _lp._file(s, one("archive") or "", one("name") or "")
            if data is None:
                return self._send(404, {"error": "not found"})
            return self._send(200, data, "application/octet-stream")

        if route == "streams":
            return self._send(200, dict(
                summary=self._streams_summary(), streams=self._stream_rows()))

        if route == "streams_groups":
            from . import streams as _st
            rows = self._stream_rows()
            groups = _st.group_streams(rows)
            # How many of each group loop. `summary` already counts them
            # disc-wide (179 of 8,361) but `group_streams` does not carry it
            # per group, and per group is what the browser needs: looping is
            # the one property you cannot hear in the first few seconds and
            # cannot read off a filename, and it is exactly what somebody
            # about to replace a music bed has to know first. Counted here
            # rather than in streams.py, which is not this lane's file.
            for grp in groups:
                n = 0
                for sec in grp.get("sections") or []:
                    for st in sec.get("streams") or []:
                        if st.get("looping"):
                            n += 1
                grp["looping"] = n
            return self._send(200, dict(groups=groups,
                                        summary=self._streams_summary()))

        if route == "streams_search":
            from . import streams as _st
            q = one("q") or ""
            hits = _st.search(self._stream_rows(), q) if q.strip() else []
            # The captions are the game's own text, so this finds a line by
            # its words even when the filename says nothing about them.
            return self._send(200, dict(q=q, count=len(hits), hits=hits[:400],
                                        truncated=len(hits) > 400))

        if route == "streams_header":
            from . import streams as _st
            try:
                return self._send(200, _st.read_header(_side_disc(s), one("name") or ""))
            except Exception as ex:
                return self._send(404, {"error": str(ex)})

        if route == "streams_wav":
            # ONE file per request. A 90-second stereo music cue is ~3.5 s of
            # pure-Python ADPCM; never call this in a loop to build a listing.
            from . import streams as _st
            want = one("name") or ""
            try:
                wav = _st.to_wav(_stream_bytes(s, want))
            except Exception as ex:
                return self._send(404, {"error": str(ex)})
            self.send_response(200)
            self.send_header("Content-Type", "audio/wav")
            self.send_header("Cache-Control", "no-store")     # a replaced stream plays as it is now
            self.send_header("Content-Length", str(len(wav)))
            self.send_header("Content-Disposition",
                             'inline; filename="%s.wav"'
                             % want.rsplit(".", 1)[0])
            self.end_headers()
            self.wfile.write(wav)
            return

        if route == "guide":
            # The user guides live inside the app (frozen: _internal/docs/,
            # source: 05_Docs/) and are read in the in-app Guides viewer, so
            # the app folder itself is just the exe, README.txt and licenses.
            fname = _GUIDES.get(one("name", ""))
            if not fname:
                return self._send(200, {"ok": True,
                                        "guides": sorted(_GUIDES)})
            for path in (resource("docs", fname), resource("05_Docs", fname)):
                if os.path.isfile(path):
                    with open(path, encoding="utf-8") as fh:
                        return self._send(200, {"ok": True, "name": fname,
                                                "text": fh.read()})
            return self._send(200, {"ok": False,
                                    "error": "guide not found: %s" % fname})

        if route == "roadmap":
            # Served from the file rather than copied into the UI, so the page
            # and the repo cannot disagree about the state of the project.
            #
            # `os` and `time` are NOT imported here. Doing so made them local
            # to this whole function, so the `config` route above -- which uses
            # the module-level `os` and runs long before this line -- started
            # raising UnboundLocalError. `config` is what run_tests polls to
            # decide the server is alive, so every live test silently skipped.
            path = resource("ROADMAP.md")
            try:
                with open(path, encoding="utf-8") as fh:
                    text = fh.read()
            except Exception as ex:
                return self._send(200, {"ok": False, "error": str(ex),
                                        "path": os.path.abspath(path)})
            return self._send(200, {
                "ok": True, "text": text,
                "bytes": len(text.encode("utf-8")),
                "modified": time.strftime(
                    "%Y-%m-%d %H:%M", time.localtime(os.path.getmtime(path)))})

        if route == "history":
            # The UI polls this, which makes it the natural place to land a
            # debounced session save -- see Journal.flush_autosave().
            s.journal.flush_autosave()
            # `limit` is the journal's own window, and until now no caller could
            # widen it. Journal.history(limit=200) returns self.entries[-limit:]
            # -- a SLIDING window -- so once a session passes 200 entries, each
            # new one evicts the oldest and the row count pins at 200. An edit
            # then stops costing an OBSERVABLE undo step, which is different
            # from not costing one: undo itself is correct at any depth, only
            # the report is capped.
            #
            # That cost a registered row. test_new_routes asserts "one import is
            # one undo step" by counting live rows either side, and on
            # 2026-09-18 it read 139 -> 139 and failed. Measured against the
            # real Journal, the boundary is exact:
            #
            #     199 entries -> 199 rows, +1 -> 200   observable
            #     200 entries -> 200 rows, +1 -> 200   NOT observable
            #
            # The default is unchanged, so the UI polls exactly what it did
            # before; a caller that needs to see past the window now asks.
            try:
                lim = int(one("limit", "200"))
            except ValueError:
                return self._send(400, {"error": "limit must be a whole number"})
            if lim < 1:
                return self._send(400, {"error": "limit must be 1 or more"})
            return self._send(200, dict(
                entries=s.journal.history(limit=lim), can_undo=s.journal.can_undo,
                can_redo=s.journal.can_redo,
                touched=[list(k) for k in s.journal.touched_files()]))

        if route == "checkpoints":
            return self._send(200, s.checkpoints())

        if route == "file_diff":
            return self._send(200, s.file_diff(one("archive"), one("name")))

        if route == "mods":
            out = []
            if os.path.isdir(cfg.MODS):
                for fn in sorted(os.listdir(cfg.MODS)):
                    if not fn.endswith(".rdrmod.json"):
                        continue
                    # _session.rdrmod.json is the crash autosave. The restore
                    # route already refuses it as "a safety net, not a version"
                    # -- but this listing offered it to the Changes tab, where
                    # "Load onto my disc" applies a multi-megabyte snapshot
                    # with no confirmation. Machine files stay out of menus.
                    if fn.startswith("_"):
                        continue
                    path = os.path.join(cfg.MODS, fn)
                    try:
                        doc = read_mod(path)
                    except Exception:
                        continue
                    out.append(dict(path=path, file=fn, name=doc.get("name"),
                                    notes=doc.get("notes", ""),
                                    created=doc.get("created"),
                                    files=len(doc.get("files", []))))
            return self._send(200, out)

        if route == "capacity":
            arc = one("archive")
            lvl = s.level(arc, area=one("area") or None)
            rows = []
            for filename in sorted(lvl.sources):
                try:
                    rows.append(lvl.capacity(filename))
                except Exception:
                    continue
            for r in rows:
                r["kinds"] = sorted({n.kind for n in lvl.nodes
                                     if n.source == r["file"]})
                r["objects"] = sum(1 for n in lvl.nodes if n.source == r["file"])
            rows.sort(key=lambda r: -r["approx_text"])
            return self._send(200, dict(archive=arc, files=rows))

        if route == "editable_fields":
            from .scene import EDITABLE_ENEMY_FIELDS
            return self._send(200, EDITABLE_ENEMY_FIELDS)

        if route == "geometry":
            lvl = s.level(one("archive"), manifest=one("manifest") or None,
                          area=one("area") or None)
            if getattr(lvl, "_geo_json", None) is None:
                lvl._geo_json = json.dumps(lvl.geometry()).encode("utf-8")
            return self._send(200, lvl._geo_json)

        if route == "textures":
            lvl = s.level(one("archive"), area=one("area") or None)
            r = lvl._load_rsc()
            if r is None:
                return self._send(200, dict(source=None, textures=[]))
            # `bpp` and `swizzled` ride on every row so the grid can offer
            # Replace... only where texture.encode_into will actually take it.
            # The panel used to gate on `pal_kind == "PAL0"`, which is EVERY
            # texture on the disc (5,687 of 5,687) -- so its "read only"
            # branch was dead code and the button was offered on thousands of
            # textures that fail after the user has already picked a PNG.
            # rdr-fmt measured the split; CAPABILITIES.md C-027.
            #
            # Both conditions mirror texture.encode_into's own refusals
            # (texture.py: only 256-colour textures, and no tiled one under
            # 16 pixels wide). That module owns the policy --
            # this is a second reading of it, which is exactly the kind of
            # copy that drifts, so a `can_replace()` there would be better and
            # is asked for in LANE-REQUESTS.md.
            from . import texture as _tex
            rows = []
            for i, (tex_i, info, mip, pal) in enumerate(r.texture_table()):
                try:
                    head = r.raw(mip.index)
                    bpp = _tex.pixel_format(head)
                    swizzled = bool(_tex.is_swizzled(head))
                except Exception:                          # noqa: BLE001
                    bpp, swizzled = None, False
                refused = ("swizzled" if swizzled and info["width"] < 16
                           else "bpp" if (bpp is not None and bpp != 8)
                           else None)
                rows.append(dict(i=i, name=info["name"], chunk=mip.index,
                                 pal=pal.index, bytes=mip.size,
                                 pal_kind=pal.tag, bpp=bpp,
                                 swizzled=swizzled,
                                 replaceable=refused is None,
                                 refused=refused,
                                 width=info["width"], height=info["height"]))
            return self._send(200, dict(source=lvl.rsc_name, textures=rows))

        if route == "texture_users":
            # Which models actually draw with this texture. Only answerable
            # now that the binding is exact -- under the old nearest-preceding
            # guess this list would have been fiction.
            lvl = s.level(one("archive"), area=one("area") or None)
            r = lvl._load_rsc()
            if r is None:
                return self._send(200, dict(users=[]))
            slotmap = r.tex_slot_map()
            want = int(one("i", "0"))
            from .scene import chunk_of
            names = {}
            for n in lvl.nodes:
                ci = chunk_of(n)
                if ci is not None:
                    names.setdefault(ci, n.name)
            users = []
            for c in r.chunks:
                if c.tag != "MOD0":
                    continue
                p = r.parts(c.index)
                if not p:
                    continue
                tris = sum(rec.get("indices", 0) for rec in p
                           if slotmap.get(rec["resource"]) == want)
                if tris:
                    users.append(dict(chunk=c.index,
                                      name=names.get(c.index,
                                                     "MOD0_%d" % c.index),
                                      strip=tris, parts=len(p)))
            users.sort(key=lambda u: -u["strip"])
            return self._send(200, dict(i=want, area=lvl.rsc_name,
                                        users=users[:200],
                                        total=len(users)))

        if route == "texture.png":
            from . import texture as T
            # Area-aware: a texture index only means something inside one
            # bundle, so painting a secondary area without it served the
            # wrong artwork entirely.
            lvl = s.level(one("archive"), area=one("area") or None)
            r = lvl._load_rsc()
            if r is None:
                return self._send(404, {"error": "no resource bundle"})
            i = int(one("i", "0"))
            if i >= XBOX_TEX:
                # an Xbox model's texture (Game: Xbox picked, _xbox_render): from the Xbox bundle
                try:
                    r = _xbox_view_rsc(s, lvl) if r is not None else None
                except Exception:                           # noqa: BLE001
                    r = None
                if r is None:
                    return self._send(404, {"error": "no Xbox bundle"})
            table = r.texture_table()
            if i >= XBOX_TEX:
                i -= XBOX_TEX
                memo_key = XBOX_TEX + i
            else:
                memo_key = i
            if not (0 <= i < len(table)):
                return self._send(404, {"error": "no texture %d" % i})
            _, info, mip, pal = table[i]
            memo = getattr(lvl, "_tex_png", None)
            if memo is None:
                memo = lvl._tex_png = {}
            png_bytes = memo.get(memo_key)
            if png_bytes is None:
                res = T.decode(r.raw(mip.index),
                               T.parse_palette(r.raw(pal.index)))
                if not res:
                    return self._send(404,
                                      {"error": "could not decode texture %d" % i})
                w, h, rgba = res
                png_bytes = memo[memo_key] = T.encode_png(w, h, rgba)
            # The pure-Python decode cost 1.44 s per level open (measured,
            # TOMB4's 79 textures); an edited texture drops the whole Level
            # from the cache, so an hour of browser cache is safe.
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", str(len(png_bytes)))
            self.send_header("Cache-Control", "max-age=3600")
            self.end_headers()
            try:
                self.wfile.write(png_bytes)
            except (ConnectionError, OSError):
                pass
            return

        if route == "textmod":
            # a plain-text .mod (version: 1.10) of a level archive as one mesh: the gatling gun's gat_lod_01.mod, which
            # the game draws for a level's zone_gun* (its own chunk is a placeholder cube -- Ghost Town, 2026-12-13)
            from . import modtext as _MT
            try:
                arc_ = s.disc.archive(one("archive"))
                want = one("name")
                hit = next((e.name for e in arc_ if e.name.lower() == want.lower()), want)
                data = arc_.read(hit)
                if _MT.is_text_mod(data):
                    m = _MT.mesh(data)
                    verts, tris = m["verts"], m["tris"]
                else:
                    # the binary .mod (2.x: a vehicle's wheels): positions through each packet's adjuncts
                    import sys as _sys
                    from .dataeditor import _LIB
                    if _LIB not in _sys.path:
                        _sys.path.insert(0, _LIB)
                    from rdrformats import mod as _MOD
                    bm = _MOD.read(data)
                    verts = [tuple(p[:3]) for p in bm.positions]
                    tris = []
                    for pk in bm.packets():
                        for pr in pk.primitives:
                            for a, b, c in pr.triangles():
                                if max(a, b, c) < len(pk.adjuncts):
                                    tris.append((pk.adjuncts[a].position, pk.adjuncts[b].position, pk.adjuncts[c].position))
            except Exception as ex:                         # noqa: BLE001
                return self._send(404, {"error": str(ex)})
            pos = [round(c, 4) for v in verts for c in v]
            idx = [i for t in tris for i in t]
            m = dict(verts=verts, tris=tris)
            return self._send(200, dict(positions=pos, indices=idx, verts=len(m["verts"]), tris=len(m["tris"])))

        if route == "model":
            # One model, decoded on its own, so any panel can show a 3D
            # preview of the thing it is talking about without pulling in the
            # whole level. Same shape as one entry of render_geometry, so the
            # viewer code is shared rather than forked.
            lvl = s.level(one("archive"), area=one("area") or None)
            r = lvl._load_rsc()
            if r is None:
                return self._send(404, {"error": "no resource bundle"})
            try:
                chunk = int(one("chunk", "-1"))
            except ValueError:
                chunk = -1
            if not (0 <= chunk < len(r.chunks)) or r.chunks[chunk].tag != "MOD0":
                return self._send(404,
                                  {"error": "chunk %s is not a model" % chunk})
            try:
                m = r.model(chunk)
            except Exception as exc:
                return self._send(404, {"error": "decode failed: %s" % exc})
            if not m or not m["tris"]:
                return self._send(404,
                                  {"error": "chunk %d decoded empty" % chunk})

            slotmap = r.tex_slot_map()
            table = r.texture_table()
            vpos: list[float] = []
            idx = []
            uvs = []
            cols: list[Any] = []
            for v in m["verts"]:
                vpos.extend(round(x, 3) for x in v)
            for t in m["tris"]:
                idx.extend(t)
            for uv in m["uvs"][:len(m["verts"])]:
                uvs.extend(round(x, 5) for x in uv)
            for c4 in m["colors"][:len(m["verts"])]:
                cols.extend(min(1.0, c / 128.0) for c in c4[:3])

            groups = []
            for res, start, count, colour in m.get("part_ranges") or ():
                if count <= 0:
                    continue
                slot = slotmap.get(res)
                if groups and groups[-1]["texture"] == slot \
                        and groups[-1]["colour"] == colour \
                        and groups[-1]["start"] + groups[-1]["count"] == start * 3:
                    groups[-1]["count"] += count * 3
                else:
                    groups.append(dict(start=start * 3, count=count * 3,
                                       texture=slot, colour=colour))
            used = sorted({g["texture"] for g in groups
                           if g["texture"] is not None})
            return self._send(200, dict(
                archive=lvl.archive, area=lvl.rsc_name, chunk=chunk,
                positions=vpos, indices=idx,
                uvs=uvs if len(uvs) * 3 == len(vpos) * 2 else [],
                colors=cols if len(cols) == len(vpos) else [],
                groups=groups, parts=m.get("parts", 1),
                verts=len(m["verts"]), tris=len(m["tris"]),
                textures=[dict(i=i, name=table[i][1]["name"],
                               width=table[i][1]["width"],
                               height=table[i][1]["height"]) for i in used]))

        if route == "render_geometry":
            lvl = s.level(one("archive"), manifest=one("manifest") or None,
                          area=one("area") or None)
            # kept per game picked (2026-12-09): one kept copy for both served the first game's models after Game: PS2 /
            # Xbox was switched -- an opened level drawn with the PS2's models with Xbox picked, and the other way round
            side = "xbox" if s._xbox_side() else "ps2"
            kept = getattr(lvl, "_render_json_side", None)
            if getattr(lvl, "_render_json", None) is None or kept != side:
                geo = lvl.render_geometry()
                try:
                    # Game: Xbox picked: the Xbox's own models drawn where the mod left them stock (2026-12-06)
                    geo = _xbox_render(s, lvl, geo) or geo
                except Exception as ex:                     # noqa: BLE001
                    geo["xbox_view_error"] = "%s: %s" % (type(ex).__name__, ex)
                lvl._render_json = json.dumps(geo).encode("utf-8")
                lvl._render_json_side = side
            return self._send(200, lvl._render_json)

        if route == "toc":
            arc = one("archive")
            filt = (one("q") or "").lower()
            # `ext` is an EXACT extension match, which `q` cannot express: `q`
            # is a substring, so `q=.anim` also matched the 2,420 `.animsnd`
            # files, and they ate half the row budget before the caller saw a
            # clip it could actually use.
            ext = (one("ext") or "").lower().lstrip(".")
            # The cap stops a 47,115-file archive being dumped by accident, but
            # a flat 4,000 silently truncated SWAT.DAT's 6,607 `.anim` matches
            # mid-alphabet -- everything after `red_flt_...`, i.e. most of the
            # player's own animations. A caller that knows it wants a big
            # filtered list may ask for one.
            try:
                limit = max(1, min(60000, int(one("limit") or 4000)))
            except ValueError:
                limit = 4000
            d = s.disc.archive(arc)
            rows = []
            for e in d:
                if ext and e.ext.lower() != ext:
                    continue
                if filt and filt not in e.name:
                    continue
                rows.append(dict(i=e.index, name=e.name, ext=e.ext,
                                 offset=e.offset, size=e.size_full,
                                 stored=e.size_comp, slot=e.slot,
                                 headroom=e.headroom,
                                 compressed=e.compressed, aligned=e.aligned,
                                 text=e.ext in TEXT_EXTS))
            rows.sort(key=lambda r: r["name"])
            # `count` is the TRUE number of matches and `rows` may be fewer, so
            # say which outright rather than leaving a caller to notice that two
            # numbers it may never have compared disagree.
            return self._send(200, dict(archive=arc, count=len(rows),
                                        total=d.count, rows=rows[:limit],
                                        truncated=len(rows) > limit))

        if route == "file":
            import re as _re
            arc, name = one("archive"), one("name")
            d = s.disc.archive(arc)
            e = d.find(name)
            data = d.read(e)
            file_info = dict(archive=arc, name=name, ext=e.ext, size=len(data),
                        slot=e.slot, stored=e.size_comp, compressed=e.compressed)
            # Heuristic text detection as a fallback: many extensions are
            # text without being on the known list.
            probe = data[:2048]
            texty = probe and sum(1 for c in probe
                                  if 32 <= c < 127 or c in (9, 10, 13)) > len(probe) * 0.95
            if e.ext in TEXT_EXTS or texty:
                file_payload = dict(file_info, kind="text", text=data.decode("latin-1"))
                # Skeletons are text (so still directly editable) but read far
                # better as a tree with world positions worked out -- offer
                # both rather than making the user choose.
                from . import skeleton as _skel
                if _skel.is_skeleton(data):
                    try:
                        v, declared, bones, _root = _skel.parse(data)
                        file_payload["tree"] = _skel.listing(data)
                        file_payload["tree_note"] = (
                            "%d bones, version %d." % (len(bones), v)
                            # The header is right, not stale: the runtime
                            # skins exactly NumBones joints, and the ones
                            # listed after them are attachment points (the
                            # weapon and prop joints on the characters that
                            # were checked). This sentence used to call the
                            # game's own file wrong.
                            + ("  NumBones says %d: the skinned body. The "
                               "%d after them are joints the header does not "
                               "count, used as attachment points."
                               % (declared, len(bones) - declared)
                               if declared < len(bones) else
                               "  NumBones says %d." % declared
                               if declared != len(bones) else "")
                            + "  offset is relative to the parent, world is "
                              "accumulated.  T/R/S = channels animation may drive.")
                    except Exception:
                        pass
                return self._send(200, file_payload)
            # Skeletons are plain text but read far better as a tree with
            # world-space positions worked out.
            from . import skeleton as _skel
            if _skel.is_skeleton(data):
                try:
                    v, declared, bones, root = _skel.parse(data)
                    return self._send(200, dict(
                        file_info, kind="skeleton", listing=_skel.listing(data),
                        bones=[b.to_json() for b in bones],
                        version=v, declared=declared,
                        stale_header=declared != len(bones)))
                except Exception:
                    pass

            # Behaviour tables get a structural listing rather than raw hex:
            # names, float parameters and opcode indices with their offsets.
            # The CONDITIONS are named now -- aivocab carries both name tables
            # out of SLUS_205.00, so `dist` reads as `dist = id 8 (creature)`
            # instead of a bare token. The ACTIONS are still numbers and stay
            # numbers: no action name ships on this disc, and inventing one is
            # the single mistake this whole layer is built to avoid.
            #
            # The actb keys stay in the payload. app.js reads s.floats, s.ints,
            # s.names, s.opcodes and s.unresolved_text; dropping them would
            # blank the header line rather than improve it.
            from . import actb as _actb
            if _actb.is_actb(data):
                try:
                    from . import aivocab as _voc
                    parsed = _actb.parse(data, limit=4000)
                    return self._send(200, dict(
                        file_info, kind="behaviour",
                        listing=_voc.listing(data),
                        rows=_voc.annotate(parsed),
                        summary=dict(_actb.summary(data), **_voc.summary(data))))
                except Exception:
                    # Any surprise in the vocabulary layer must not cost the
                    # user the plain listing they had before.
                    try:
                        return self._send(200, dict(
                            file_info, kind="behaviour",
                            listing=_actb.listing(data),
                            summary=_actb.summary(data)))
                    except Exception:
                        pass

            # Animations: show what the header says even though the curve
            # data itself is still compressed.
            hdr = _skel.anim_header(data)
            if hdr:
                file_info["anim"] = hdr

            offset = int(one("offset", "0"))
            window = data[offset:offset + 4096]
            strings = [dict(off=m.start(), s=m.group().decode("latin-1"))
                       for m in _re.finditer(rb"[ -~]{4,}", data)][:800]
            return self._send(200, dict(
                file_info, kind="binary", offset=offset,
                hex=window.hex(),
                ascii="".join(chr(c) if 32 <= c < 127 else "." for c in window),
                strings=strings))

        if route == "custom_anims":
            # Animations > Custom animations (2026-12-22, the user): the Studio's own clips (the zombies')
            from . import zombie_swing_blob as _ZS
            return self._send(200, {"clips": sorted(_ZS.clips())})

        if route == "file.bin":
            # Raw export of any file on the disc.
            arc, name = one("archive"), one("name")
            data = _custom_clip(name) if _custom_clip(name) is not None and arc.upper() == "SWAT.DAT" else None
            if data is None:
                data = s.disc.archive(arc).read(name)
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Disposition",
                             'attachment; filename="%s"'
                             % name.replace("/", "_").replace('"', ""))
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            try:
                self.wfile.write(data)
            except (BrokenPipeError, ConnectionAbortedError):
                pass
            return None

        if route == "props":
            # Any of the engine's ~100 plain-text formats, as editable
            # fields. Lighting, fog, sky, water, weather, particles, LOD
            # distances, shop stock -- all of it is text, and all of it was
            # sitting behind "opaque binary" until it was actually checked.
            from . import props as P
            arc, name = one("archive"), one("name")
            try:
                raw = s.disc.archive(arc).read(name)
            except Exception as exc:
                return self._send(404, {"error": str(exc)})
            if not P.is_textual(raw):
                return self._send(200, dict(archive=arc, name=name,
                                            textual=False, fields=[],
                                            total=0, blocks=[]))
            out = P.summary(raw)
            out.update(archive=arc, name=name, textual=True, bytes=len(raw))
            try:
                e = s.disc.archive(arc).find(name)
                out.update(slot=e.slot, headroom=e.slot - e.size_comp)
            except Exception:
                pass
            return self._send(200, out)

        if route == "character_export":
            # A character part as an OBJ. Exported in BONE-LOCAL space, which
            # is how it is stored -- the standing figure you see in the viewer
            # is that same data pushed through the skeleton, and exporting the
            # posed version would be unimportable.
            from . import geomedit
            from .rsc import Rsc
            arc, name = one("archive"), one("name")
            chunk = int(one("chunk", "-1"))
            try:
                try:
                    bundle = Rsc(s.vanilla.archive(arc).read(name), name)
                except Exception:                          # noqa: BLE001
                    # an added character (not on the unedited disc)
                    bundle = Rsc(s.disc.archive(arc).read(name), name)
            except Exception as ex:
                return self._send(404, dict(error=str(ex)))
            if not (0 <= chunk < len(bundle.chunks)) \
                    or bundle.chunks[chunk].tag != "MOD0":
                return self._send(404, {"error": "chunk %s is not a model"
                                                 % chunk})
            m = bundle.model(chunk)
            if not m:
                return self._send(404, {"error": "chunk %d will not decode"
                                                 % chunk})
            if not geomedit.editable(m):
                return self._send(400, {"error": "this part has no editable "
                                                 "vertex data"})
            p = geomedit.precision(m)
            # Pose it. Exported bone-local it arrives in Blender as a crumpled
            # ball with every limb on the origin, which is what a tester hit.
            offs, skel_used = s.part_pose(arc, name, m)
            meta = dict(archive=arc, bundle=name, chunk=chunk,
                        space="bind pose (standing)" if offs else "bone-local")
            if skel_used:
                meta["skeleton"] = skel_used
            if p:
                meta["step_m"] = "%.6f" % p["step"]
                meta["range_m"] = "%.2f" % p["range"]
            posed = m
            if offs:
                posed = dict(m)
                posed["verts"] = [(v[0] + o[0], v[1] + o[1], v[2] + o[2])
                                  for v, o in zip(m["verts"], offs)]
            obj = geomedit.to_obj(posed,
                                  "%s_%d" % (name.rsplit(".", 1)[0], chunk),
                                  meta)
            return self._send(200, obj.encode("latin-1"),
                              "text/plain; charset=latin-1")

        if route == "character_rsc":
            # The whole character as the game's compiled bundle, for the RDR
            # Blender add-on (File > Import > Red Dead Revolver bundle): a zip
            # of <stem>_lods.rsc and .rnt from the WORKING disc (your edits
            # in it), with the .skel and .cr it uses when SWAT.DAT has them.
            import io as _io
            import re as _re
            import zipfile as _zf
            arc, name = one("archive"), one("name")
            d = s.disc.archive(arc)
            stem = name.rsplit(".", 1)[0]
            code = stem[:-5] if stem.endswith("_lods") else stem
            buf = _io.BytesIO()
            with _zf.ZipFile(buf, "w", _zf.ZIP_DEFLATED) as z:
                z.writestr(name, d.read(name))
                try:
                    z.writestr(stem + ".rnt", d.read(stem + ".rnt"))
                except Exception:                          # noqa: BLE001
                    pass
                sw = s.disc.archive("SWAT.DAT")
                try:
                    cr = sw.read(code + ".cr")
                    z.writestr(code + ".cr", cr)
                    m = _re.search(rb"(?m)^\s*FileNameSkel\s+(\S+)", cr)
                    sk = (m.group(1).decode("latin-1") if m else code) + ".skel"
                    z.writestr(sk, sw.read(sk))
                except Exception:                          # noqa: BLE001
                    pass
            return self._send(200, buf.getvalue(), "application/zip")

        if route == "character_parts":
            # The editable pieces of a character bundle, for a UI to list.
            from . import geomedit
            from .rsc import Rsc
            arc, name = one("archive"), one("name")
            try:
                bundle = Rsc(s.disc.archive(arc).read(name), name)
            except Exception as ex:
                return self._send(404, dict(error=str(ex)))
            names = {}
            try:
                from .rsc import parse_rnt
                rnt = parse_rnt(s.disc.archive(arc).read(
                    name.rsplit(".", 1)[0] + ".rnt"))
                names = rnt or {}
            except Exception:
                pass
            rows = []
            for c in bundle.chunks:
                if c.tag != "MOD0":
                    continue
                try:
                    m = bundle.model(c.index)
                except Exception:
                    continue
                if not m or not m["tris"]:
                    continue
                p = geomedit.precision(m)
                rows.append(dict(
                    chunk=c.index, name=names.get(c.index) or ("part %d" % c.index),
                    verts=len(m["verts"]), tris=len(m["tris"]),
                    skinned=bool(m.get("skinned")),
                    editable=geomedit.editable(m),
                    step=round(p["step"], 6) if p else None,
                    range=round(p["range"], 2) if p else None))
            return self._send(200, dict(archive=arc, bundle=name, parts=rows))

        if route == "mission_enemies":
            # Logic > Missions, the bottom half: a level's enemy rosters (.enm) and the enemies in one -- the one
            # for the mission's variation (lvl_<level>_var_<n>.enm) when asked. Each enemy as the 3D editor's
            # inspector has it (uid, name, file, its fields as written), edited through GET enemy / POST enemy_set.
            archive = one("archive")
            if not archive:
                return self._send(400, {"error": "need a level archive"})
            try:
                lvl = s.level(archive)
            except Exception as ex:                             # noqa: BLE001
                return self._send(200, {"ok": False, "error_text": "%s could not be opened: %s" % (archive, ex)})
            files = lvl.enm_files()
            want = (one("file") or "").lower()
            pick = next((f for f in files if f.lower() == want), None) or (sorted(files)[0] if files else None)
            enemies = []
            for n in (lvl.enemy_nodes(pick) if pick else []):
                try:
                    pos = list(n.xyz())
                except Exception:                               # noqa: BLE001
                    pos = None
                enemies.append(dict(uid=n.uid, name=n.props.get("Name") or n.name, source=n.source,
                                    props=dict(n.props), pos=pos,
                                    angle=(n.angle.value if getattr(n, "angle", None) else 0.0)))
            return self._send(200, {"ok": True, "archive": archive, "files": sorted(files), "file": pick,
                                    "enemies": enemies})

        if route == "weapon_model_export":
            # Stats > Weapons & stats > Weapon model: the weapon's model as the game has it, the PS2's .mod (as on
            # the working disc) or converted to the Xbox's .xmod.
            target = one("target")
            fmt = (one("format", "mod") or "mod").lower()
            if not target:
                return self._send(400, {"error": "need the model, as `target`"})
            arcs = s.disc.locate(target)
            if not arcs:
                return self._send(404, {"error": "the working disc has no %s" % target})
            arc = next((a for a in arcs if a.upper() == "SWAT.DAT"), arcs[0])
            data = s.disc.read(arc, target)
            stem = target.rsplit(".", 1)[0]
            if fmt == "xmod":
                try:
                    data, _notes = _weapon_model_convert(s.disc, data, target, True)
                except Exception as ex:                         # noqa: BLE001
                    return self._send(200, {"ok": False, "problem": {
                        "message": "the model could not be made the Xbox's: %s" % ex}})
                fname = stem + ".xmod"
            else:
                fname = stem + ".mod"
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Content-Disposition", 'attachment; filename="%s"' % fname)
            self.end_headers()
            self.wfile.write(data)
            return

        if route == "coll_obj_export":
            # Level > Collision: the level's collision by itself as an .obj (collcreate.export_obj): one object per
            # collision node, game space, its flags kept for the way back in
            from . import collcreate as CC
            arc = one("archive") or ""
            try:
                store, where = _coll_store(s, arc, one("manifest") or None, one("area") or None)
                if store is None:
                    return self._send(400, {"error": where})
                text, st = CC.export_obj(store, arc.rsplit("/", 1)[-1][:-4].lower(), one("space") or "blender")
            except CC.CollError as ex:
                return self._send(400, {"error": str(ex)})
            data = text.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("X-Collision-Objects", str(st["objects"]))
            self.send_header("X-Collision-Triangles", str(st["triangles"]))
            self.send_header("X-Collision-Space", st["space"])
            self.end_headers()
            self.wfile.write(data)
            return

        if route == "level_blenders":                      # which Blenders there are to make a .blend with
            from . import blendlevel as BL
            return self._send(200, dict(versions=[v for v, _p in BL.blenders()]))

        if route == "level_export":
            # A WHOLE level as one OBJ + MTL + textures, zipped.
            #
            # Different job from geom_export below, which hands back one
            # surface for reshaping and re-importing. This is for taking the
            # map somewhere else -- somebody modding another game asked for
            # exactly this -- so it wants EVERY area of the archive at once,
            # placed, with materials that resolve.
            #
            # Read from the WORKING disc, not vanilla: someone exporting a map
            # wants the level as they have edited it. geom_export reads vanilla
            # for the opposite reason -- it round-trips back in.
            import io as _io
            import tempfile
            import zipfile as _zip
            from . import export as EX
            arc = one("archive")
            if not arc:
                return self._send(400, {"error": "need an archive"})
            want_col = one("collision", "1") not in ("0", "false", "no")
            want_tex = one("textures", "1") not in ("0", "false", "no")
            # Defaults to ON, like collision and textures beside it. OBJ has no
            # scene graph, so an OBJ-only export cannot say which meshes are
            # art and which are collision -- and that split is the reason to
            # take a level out of the game at all. Shipping it off by default
            # meant the ordinary click handed people the one format that drops
            # the feature, silently.
            want_glb = one("glb", "1") not in ("0", "false", "no")
            # "native" writes every chunk at its stored coordinates: no tile
            # layout, and no shove to keep sibling areas from interpenetrating.
            lay = "native" if one("layout", "auto") == "native" else "auto"
            # Comma-separated area bundle names or stems; empty means all.
            want_areas = [a for a in one("areas", "").split(",") if a.strip()]
            fmt = one("format", "model")
            if fmt in ("rsc", "xrsc"):
                # the level's own files, as the game reads them: for the PS2 (.rsc, .znes ...) or made the Xbox's
                # (.xrsc, .xznes ...), zipped -- for another mod, Blender's importer, or the other game
                try:
                    stem = "lvl_" + arc.rsplit("/", 1)[-1][:-4].lower()
                    files = {}
                    folder = s._mods_level_folders().get(arc.upper()) if arc.upper() not in {
                        a.upper() for a in (s.game or s.vanilla).archives()} else None
                    if folder:
                        for f in os.listdir(folder):
                            p = os.path.join(folder, f)
                            if os.path.isfile(p) and f.lower().startswith(stem) and not f.lower().endswith(
                                    (".xrsc", ".xrnt", ".xznes", ".xtex", ".xmod", ".xalpha", ".xbd", ".xhd")):
                                files[f] = open(p, "rb").read()
                    else:
                        from .game import Game as _Game
                        g = _Game(s.modded_path, writable=False)
                        try:
                            a = g.archive(arc)
                            for e in a:
                                n = e.name.rsplit("/", 1)[-1]
                                if not e.name.endswith("/") and n.lower().startswith(stem):
                                    files[n] = a.read(e)
                        finally:
                            g.close()
                    if not files:
                        return self._send(400, {"error": "%s has no level files (%s...)" % (arc, stem)})
                    from .xboxmode import xbox as _xbox
                    out = _xbox(_data_editor(s)).level_files(arc, files, fmt == "xrsc")
                except Exception as ex:                    # noqa: BLE001
                    return self._send(400, {"error": "export failed: %s" % ex})
                buf = _io.BytesIO()
                with _zip.ZipFile(buf, "w", _zip.ZIP_DEFLATED, compresslevel=6) as z:
                    for n in sorted(out):
                        z.writestr(n, out[n])
                s.note("exported %s's level files for the %s: %d files"
                       % (arc, "Xbox" if fmt == "xrsc" else "PS2", len(out)))
                self._send(200, buf.getvalue(), "application/zip")
                return
            tmp = tempfile.mkdtemp(prefix="rdrlvl")
            try:
                # A FRESH read-only handle on the same working file, not the
                # live `s.disc`. MEASURED on TOMB4: 7.6 s this way against
                # 179 s through the shared disc -- a whole-level export touches
                # every archive the level uses, and the live disc does
                # something per read that a private handle does not. It reads
                # the same bytes, because edits are written through to the
                # file, so the export still reflects what the user changed.
                #
                # It also keeps a long job off the object the rest of the UI is
                # using. Three minutes of a frozen window is the failure this
                # project has already shipped once.
                from .game import Game as _Game
                try:
                    src = _Game(s.modded_path)
                except Exception as ex:                    # noqa: BLE001
                    return self._send(400, {"error": "cannot open the working "
                                                     "disc: %s" % ex})
                try:
                    st = EX.export_level(src, arc, tmp, collision=want_col,
                                         surfaces=True, textures=want_tex,
                                         areas=want_areas or None, layout=lay,
                                         glb=want_glb)
                except Exception as ex:                    # noqa: BLE001
                    return self._send(400, {"error": "export failed: %s" % ex})
                finally:
                    try:
                        src.close()
                    except Exception:                      # noqa: BLE001
                        pass
                buf = _io.BytesIO()
                n_files = 0
                n_tex = 0
                # compresslevel is KEYWORD-only in effect: ZipFile's fourth
                # POSITIONAL is allowZip64, so `..., ZIP_DEFLATED, 6)` set
                # allowZip64=6 and left compresslevel=None -- this export
                # had never actually deflated at 6, only at zlib's default.
                # Found by rdr-re 2026-09-18 while typing studio.py.
                with _zip.ZipFile(buf, "w", _zip.ZIP_DEFLATED,
                                  compresslevel=6) as z:
                    for base, _dirs, files in os.walk(tmp):
                        for f in sorted(files):
                            full = os.path.join(base, f)
                            rel = os.path.relpath(full, tmp)
                            z.write(full, rel.replace("\\", "/"))
                            n_files += 1
                            if f.lower().endswith(".png"):
                                n_tex += 1
                blob = buf.getvalue()
                s.note("exported %s as a model set: %d area(s), %d objects, "
                       "%d triangles, %d textures, %d files, %.1f MB"
                       % (arc, st.get("area_count", 1), st.get("objects", 0),
                          st.get("tris", 0), n_tex, n_files,
                          len(blob) / 1048576.0))
                # The client names the file (see saveFile in app.js); this
                # just hands over the bytes.
                self._send(200, blob, "application/zip")
                return
            finally:
                shutil.rmtree(tmp, ignore_errors=True)

        if route == "geom_export":
            # One surface as an OBJ you can open in Blender. Exported from
            # VANILLA, so what comes back can be compared against stock and
            # the transform stays exact.
            from . import geomedit
            stock = Level(s.vanilla, one("archive"), area=one("area") or None)
            vr = stock._load_rsc()
            chunk = int(one("chunk", "-1"))
            if vr is None or not (0 <= chunk < len(vr.chunks)):
                return self._send(404, {"error": "no chunk %d" % chunk})
            if vr.chunks[chunk].tag != "MOD0":
                return self._send(400, {"error": "chunk %d is a %s, not a "
                                                 "model"
                                        % (chunk, vr.chunks[chunk].tag)})
            m = vr.model(chunk)
            if not m or not geomedit.editable(m):
                return self._send(400, {"error": "this surface cannot be "
                                                 "exported for editing"})
            name = one("name") or ("chunk_%d" % chunk)
            obj = geomedit.to_obj(m, name, dict(
                archive=stock.archive, area=stock.rsc_name or "",
                chunk=chunk))
            return self._send(200, obj.encode("latin-1"),
                              "text/plain; charset=latin-1")

        if route == "strings":
            # Every displayed string in the game, searchable. The same table
            # is duplicated across archives (a level carries the strings it
            # needs), so results are grouped by identifier and the copies are
            # listed -- editing one usually means editing all of them.
            from . import strtbl as ST
            # NOT `q` -- `one()` closes over the query dict of that name, so
            # a local `q` here silently turns every later one() call into an
            # AttributeError on a string.
            needle = (one("q") or "").strip().lower()
            slot = int(one("slot", "0"))
            scope = one("archive") or None
            limit = min(int(one("limit", "500")), 4000)

            found: dict[Any, Any] = {}
            file_count = 0
            archives = [scope] if scope else s.disc.archives()
            for arc in archives:
                try:
                    dv = s.disc.archive(arc)
                except Exception:
                    continue
                for e in dv:
                    if e.ext != "strtbl":
                        continue
                    try:
                        t = ST.parse(dv.read(e))
                    except Exception:
                        continue
                    file_count += 1
                    for name, r in t.entries(slot):
                        if name is None:
                            continue
                        if needle and needle not in name.lower() \
                                and needle not in r.text.lower():
                            continue
                        row = found.setdefault(name, dict(
                            name=name, text=r.text, font=r.font,
                            scale=[round(r.sx, 4), round(r.sy, 4)],
                            copies=[]))
                        row["copies"].append(dict(archive=arc, file=e.name))
                        # Copies do diverge between archives; surface it
                        # rather than pretending the first one is canonical.
                        if r.text != row["text"]:
                            row["varies"] = True
                s.disc._cache.pop(arc.upper(), None)

            rows = sorted(found.values(), key=lambda r: r["name"].lower())
            return self._send(200, dict(
                strings=rows[:limit], total=len(rows), files=file_count,
                capped=len(rows) > limit,
                languages={str(k): v for k, v in ST.LANG_NAMES.items()}))

        if route == "field_search":
            # Find one setting everywhere it occurs, across the whole disc.
            #
            # There are ~1.46M parsed fields in ~55,000 text files. Searching
            # all of them for every query would be slow and useless; scoping
            # by extension is both fast and what you actually want, because
            # a setting belongs to a format. "Enable in every .fog" is a
            # question with an answer; "Enable everywhere" is not.
            from . import props as P
            key = (one("key") or "").strip().lower()
            ext = (one("ext") or "").strip().lower().lstrip(".")
            scope = one("archive") or None
            # A whole format sweep is the normal case, not an edge case:
            # 301 .lgt files carry 602 Ambient fields, so a 600 cap truncated
            # the answer to a question that has a complete one.
            limit = min(int(one("limit", "4000")), 20000)
            if not ext:
                return self._send(400, {"error": "an extension is required"})

            hits = []
            file_count = scanned = 0
            archives = [scope] if scope else s.disc.archives()
            for arc in archives:
                if len(hits) >= limit:
                    break
                try:
                    dv = s.disc.archive(arc)
                except Exception:
                    continue
                for e in dv:
                    if e.ext != ext:
                        continue
                    scanned += 1
                    if len(hits) >= limit:
                        break
                    try:
                        raw = dv.read(e)
                    except Exception:
                        continue
                    if not P.is_textual(raw):
                        continue
                    got = False
                    for f in P.parse(raw):
                        if key and key not in f.key.lower() \
                                and key not in f.path.lower():
                            continue
                        got = True
                        hits.append(dict(archive=arc, file=e.name,
                                         path=f.path, key=f.key,
                                         value=f.raw, kind=f.kind,
                                         line=f.line))
                        if len(hits) >= limit:
                            break
                    if got:
                        file_count += 1
                s.disc._cache.pop(arc.upper(), None)

            # Group identical values so "they are all 1 except these three"
            # is visible at a glance -- that is usually the actual question.
            vals: dict[Any, int] = {}
            for h in hits:
                vals[h["value"]] = vals.get(h["value"], 0) + 1
            common = sorted(vals.items(), key=lambda kv: -kv[1])[:12]
            return self._send(200, dict(
                hits=hits, files=file_count, scanned=scanned,
                capped=len(hits) >= limit,
                distinct=len(vals),
                common=[dict(value=v, count=n) for v, n in common]))

        if route == "env_presets":
            return self._send(200, [dict(key=k, label=v["label"],
                                         note=v["note"])
                                    for k, v in ENV_PRESETS.items()])

        if route == "anim_bvh":
            # Download an animation as BVH, which Blender imports natively.
            # See rdrstudio/bvh.py for what is verified and what is not -- the
            # channel-to-bone mapping is confirmed, the Euler composition order
            # is not, hence the `euler` parameter. The decode + rig choice live
            # in animbatch.clip_to_bvh, shared with "Export all animations" so
            # the single clip and the batch cannot pick different rigs.
            from . import animbatch as AB
            arc, name = one("archive"), one("name")
            # YZX, not XYZ: the order the engine composes in (0x00146B68).
            euler = (one("euler") or "YZX").upper()
            try:
                if arc == PUP_ARC:                         # a cutscene's part
                    from . import pupshow as PS
                    _t, _s, cnt, frm, _f, flat, _o = _pup_clip(s, name)
                    arc, raw_bytes = PS.TRACK_ARCHIVE, PS.raw_anim(cnt, frm, flat)
                else:
                    raw_bytes = s.disc.read(arc, name)
            except Exception as ex:
                return self._send(400, {"error": str(ex)})
            try:
                a = AB.decode_clip(raw_bytes, name)
            except Exception as ex:
                return self._send(400, {"error": str(ex)})
            try:
                r = AB.clip_to_bvh(s, arc, name, skeleton=one("skeleton"),
                                   euler=euler, a=a)
            except AB.ClipRefused as ex:
                d = {"error": str(ex)}
                if ex.candidates:
                    d["candidates"] = ex.candidates
                return self._send(400, d)
            except ValueError as ex:
                return self._send(400, {"error": str(ex)})
            body = r["text"].encode("utf-8")
            fn = name.rsplit(".", 1)[0] + ".bvh"
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Disposition",
                             'attachment; filename="%s"' % fn)
            # A shorter rig is legal and is what the game does, but the user
            # should not have to work out why their BVH has fewer joints than
            # the clip has channels. It cannot go in the file: a comment above
            # HIERARCHY is what Blender's importer chokes on.
            if r["note"]:
                self.send_header("X-RDR-Note", r["note"])
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        if route == "rig_skel":
            # The skeleton TEXT for any label the picker offers, including the
            # ones that are not files. An accessory rig is a slice of a
            # character's own .skel, offered as "ct2 :: skel_hair", so a viewer
            # that loads rigs by filename had nothing to fetch and fell through
            # to whatever sorted first -- measured, 28 clips in SWAT.DAT are
            # offered ONLY an accessory rig.
            arc = one("archive", "")
            label = one("skel", "")
            clip = one("name", "")
            if not arc or not label:
                return self._send(400, {"error": "need an archive and a skel"})
            from . import skeleton as SK
            try:
                if "::" not in label:
                    body = s.disc.read(arc, label)
                else:
                    want = int(one("bones", "0") or 0)
                    hit = next((b for lbl, b, _n, _w
                                in s.rigs_for_clip(arc, want, clip)
                                if lbl == label), None)
                    if hit is None:
                        return self._send(404, {"error": "no rig named %r for "
                                                "this clip" % label})
                    body = SK.to_text(hit).encode("utf-8")
            except Exception as ex:                        # noqa: BLE001
                return self._send(404, {"error": str(ex)})
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        if route == "pupshows":
            # The puppet shows (real-time cutscenes) with motion on this disc, each with its tracks. pupshow.py.
            from . import pupshow as PS
            if not hasattr(s, "_pupshows"):
                s._pupshows = PS.list_shows(s.disc)
            from . import realtime as RT
            edits = RT.state(_data_editor_for(s))["edits"]
            movies = {v[2]: RT.TITLES.get(m, m) for m, v in RT.MOVIES.items()}
            return self._send(200, dict(ok=True, shows=[dict(x, title=movies.get(x["show"], ""), edited=x["show"] in edits,
                                                             level_name=PS.name_of(x["level"]),
                                                             face=PS.face_title(x["show"]) if x["level"] == "fac" else "")
                                                        for x in s._pupshows]))

        if route == "pup_near":
            # a level's camera (a .cam shot) -> the cutscene of that level whose own camera comes nearest to it, and when
            import struct as _struct
            from . import pupshow as PS
            area = (one("area") or "").lower()
            area = area[:-4] if area.endswith(".rsc") else area
            at = [float(v) for v in (one("at") or "0,0,0").split(",")]
            if not hasattr(s, "_pupshows"):
                s._pupshows = PS.list_shows(s.disc)
            mine = {area, *PS.TOGETHER.get(area, ())}
            shows = [x["show"] for x in s._pupshows if x["seconds"] and (PS.place_of(x["show"])[0] in mine or PS.group_of(x["show"]) in mine)]
            best = None
            for show in shows:
                try:
                    tracks = PS.parse_pup(s.disc.read(PS.TRACK_ARCHIVE, show + ".pup"))
                    data = s.disc.read(PS.MOTION_ARCHIVE, show + ".iani")[PS.HEADER:]
                except Exception:                          # noqa: BLE001
                    continue
                per, off = sum(c for _n, c in tracks), 0
                for n, c in tracks:
                    if n == "camera":
                        break
                    off += c
                else:
                    continue
                for k in range(0, len(data) // (4 * per), 3):
                    p = _struct.unpack_from("<3f", data, 4 * (k * per + off))
                    d = sum((a - b) ** 2 for a, b in zip(p, at)) ** 0.5
                    if best is None or d < best[0]:
                        best = (d, show, k)
            return self._send(200, dict(ok=True, shows=len(shows), distance=round(best[0], 2) if best else None,
                                        show=best[1] if best else None, frame=best[2] if best else 0))

        if route == "pup_place":
            # a place no level of the final game has (Bear Mountain's camp, the station and its train): pupset.py
            from . import pupset as PP
            try:
                return self._send_body(PP.place(_data_editor_for(s), one("movie", "")), "application/json",
                                       headers={"Content-Encoding": "gzip"})
            except Exception as ex:                        # noqa: BLE001
                return self._send(404, {"error": str(ex)})

        if route == "pup_prop":
            # a thing a show moves (a rifle, a bag): its model with its pictures, for the viewers
            got = _prop_model(s, one("name", ""))
            why = getattr(s, "_prop_model_errors", {}).get(one("name", ""), "")
            return self._send(200 if got else 404, got or {"error": "no such model", "why": why})

        if route == "cutscenes":
            # Level > Cutscenes: the pre-rendered movies that can play as their shows, every show, and what is chosen
            from . import pupshow as PS
            from . import realtime as RT
            if not hasattr(s, "_pupshows"):
                s._pupshows = PS.list_shows(s.disc)
            from . import protoset as PT
            st = RT.state(_data_editor_for(s))
            have = set(PT.SETS) if PT.looks_right(st["proto"]) else set()
            return self._send(200, dict(
                ok=True, on=st["on"], edited=sorted(st["edits"]), proto=st["proto"], proto_ok=bool(have),
                proto_sets=len(PT.SETS),
                movies=[dict(movie=m, title=RT.TITLES.get(m, m), level=v[0], show=v[2],
                             missing_set="" if m in have else v[3], from_proto=m in PT.SETS, ps2=RT.on_ps2(m),
                             tested=m in RT.TESTED) for m, v in RT.MOVIES.items()],
                shows=[dict(show=x["show"], seconds=x["seconds"],
                            title=PS.face_title(x["show"]) if x["show"].startswith("fac_") else "",
                            people=sum(t["kind"] == "character" for t in x["tracks"])) for x in s._pupshows]
                + [dict(show=n, seconds=round((e["new"].get("frames") or 0) / 30.0, 1), title=e["new"].get("title") or n, mine=True,
                        level=e["new"].get("level") or "", people=sum(a["kind"] == "character" for a in e.get("added") or []))
                   for n, e in sorted(st["edits"].items()) if e.get("new")]))

        if route in ("videos", "movie_watch.mp4"):
            # Media > Videos/Pictures: both games' movies, watched (movieroutes.py, movies.py)
            from . import movieroutes as MR
            return MR.get(self, s, route, q)

        if route == "show_fx":
            # a show's effects for the viewer (showfx.py): each effect track's emitters and particle systems
            from . import pupshow as PS
            from . import showfx as FX
            show = one("show", "")
            try:
                cast = PS.parse_cast(s.disc.read(PS.TRACK_ARCHIVE, show + ".csv").decode("latin-1"))
            except Exception:                              # noqa: BLE001
                return self._send(200, dict(ok=True, effects=[]))
            level = PS.place_of(show)[0]
            arc = (_area_archive(s, level) if level else None) or PS.TRACK_ARCHIVE
            names = {}
            for a in (arc, PS.TRACK_ARCHIVE):
                try:
                    names[a] = {e.name.lower(): e.name for e in s.disc.archive(a)}
                except Exception:                          # noqa: BLE001
                    names[a] = {}

            def read(n):
                for a in (arc, PS.TRACK_ARCHIVE):
                    real = names[a].get(n.lower())
                    if real:
                        try:
                            return s.disc.read(a, real)
                        except Exception:                  # noqa: BLE001
                            continue
                return None
            rows = [(t, who, kind) for t, (who, kind, _sk) in cast.items()]
            return self._send(200, dict(ok=True, archive=arc, effects=FX.effects(read, rows)))

        if route == "cut_choices":
            # what a cutscene can be given: the game's characters, weapons and things, animations, sounds and levels
            return self._send(200, dict(ok=True, **_cut_choices(s)))

        if route in ("pup_scene", "pup_scene.bin"):
            # a whole show for the viewer: its tracks, shots and cast, and its motion, with the edits made on it
            from . import pupshow as PS
            from . import realtime as RT
            show = one("show", "")
            edit = RT.state(_data_editor_for(s))["edits"].get(show) or {}
            try:
                pup, text, data, mine, left = _show_files(s, show, edit)
                tracks = PS.parse_pup(pup)
                if route == "pup_scene.bin":
                    data = RT.edited_motion(tracks, data, edit)
                    return self._send_body(data[PS.HEADER:], "application/octet-stream")
                pup = PS.edit_shots(pup, edit)
                cast = PS.parse_cast(text)
            except Exception as ex:                        # noqa: BLE001
                return self._send(404, {"error": str(ex)})
            names = {e.name.lower() for e in s.disc.archive(PS.TRACK_ARCHIVE)}
            known = {n[:-5] for n in names if n.endswith(".skel") and n[:-5] + "_lods.rsc" in names}
            people = _show_people(s, show)
            rows, off = [], 0
            for n, cnt in tracks:
                kind = PS.kind_of(n, cnt, cast)
                who = cast.get(n, ("", "", ""))[0]
                if kind == "prop" and not who:             # no list with it: its model by the track's own name (rfl02 -> rfl)
                    who = re.sub(r"\d+$", "", n.lower()) + "_lod_01"
                code, head = None, None
                if kind == "character":
                    # the character the cast's name is in the level that plays it (its .enm: Type, WhichHead) -- the
                    # Sev men's tracks are sev_01, sev02 .., no character's code
                    typ, wh = people.get((who or "").lower(), (None, None))
                    code = mine.get(n) or (typ if typ in known else None) or RT.code_of(n, known)
                    head = wh + 1 if wh is not None and code == typ and n not in mine else None
                rows.append(dict(name=n, floats=cnt, offset=off, kind=kind, actor=who, code=code, head=head))
                off += cnt
            talking = None
            for r in rows:                                 # whose face a facial track is: by the list's name, else its own
                if r["kind"] == "facial":
                    own = PS.face_owner(r["name"])
                    r["of"] = next((q["name"] for q in rows if q["kind"] == "character" and r["actor"]
                                    and q["actor"].lower() == r["actor"].lower()), None) or next(
                        (q["name"] for q in rows if q["kind"] == "character" and own in (q["name"].lower(), (q["code"] or ""))), None)
                    if not r["of"] and not any(q["kind"] == "character" for q in rows) and RT.code_of(own, known):
                        talking = r["of"] = "(body)"       # a talking face: on its character, standing
                        body_code = RT.code_of(own, known)
            if talking:
                rows.append(dict(name=talking, floats=0, offset=0, kind="character", actor="", code=body_code))
            shots = [dict(frames=f, shown=[n for (n, _c), v in zip(tracks, vis) if v] + ([talking] if talking else []))
                     for f, vis in PS.parse_shots(pup)]
            level, only, note = PS.place_of(show)
            if edit.get("new"):
                level, only, note = edit["new"].get("level") or "", "", ""
            arc = _area_archive(s, level) if level else None
            movie = next((m for m, v in RT.MOVIES.items() if v[2] == show), None)
            from . import pupset as PP
            own = movie if movie in PP.MOVIES and PP.ready(_data_editor_for(s), RT.state(_data_editor_for(s))) else None
            if own:
                note = ""
            return self._send(200, dict(ok=True, show=show, stride=off, tracks=rows, shots=shots,
                                        talking=talking,
                                        place=dict(archive=arc, area=level, only=only, set=own, also=[
                                            dict(archive=_area_archive(s, x), area=x) for x in PS.TOGETHER.get(level, ())
                                            if _area_archive(s, x)], note=note if arc or not level else
                                                   "%s is not on this disc." % level),
                                        replaced=sorted(edit.get("tracks") or {}),
                                        moves=edit.get("moves") or [], cuts=edit.get("cuts") or [],
                                        shot_edits=edit.get("shots") or [], left=left,
                                        cast=edit.get("cast") or {}, models=edit.get("models") or {},
                                        added=edit.get("added") or [], removed=edit.get("removed") or [],
                                        new=edit.get("new"), replaces=edit.get("replaces") or "",
                                        stream=edit.get("sound") or "", dissolves=edit.get("dissolves") or [],
                                        sound=bool(edit.get("sound")) or show in PS.SOUNDS or any(v[2] == show for v in RT.MOVIES.values()),
                                        movie=next((m for m, v in RT.MOVIES.items() if v[2] == show), None)))

        if route == "pup_sound.wav":
            # a show's sound: a pre-rendered movie's own (pssaudio.py; the station's is only in the Xbox's movie), else the
            # stream the game's scripts start with it
            import io as _io
            import wave as _wave
            from . import pssaudio as PA
            from . import pupshow as PS
            from . import realtime as RT
            from . import stm as _stm
            show = one("show") or ""
            mine = (RT.state(_data_editor_for(s))["edits"].get(show) or {}).get("sound")
            if mine:
                try:
                    rate, _n, chans = _stm.decode(s.disc.archive("STREAMS.DAT").read(mine + ".stm"))
                except Exception as ex:                    # noqa: BLE001
                    return self._send(404, {"error": str(ex)})
            movie = "" if mine else (one("movie") or next((m for m, v in RT.MOVIES.items() if v[2] == show), "")).lower()
            hit = movie and next((f for f in s.vanilla.iso.files()
                                  if f.path.split("/")[-1].split(";")[0].lower() == movie + ".pss"), None)
            if mine:
                pass
            elif hit:
                rate, chans = PA.decode(s.vanilla.iso.read_at(hit.lba * 2048, hit.size))
            elif movie:
                try:
                    from .xboxmode import xbox as _xbox
                    data = RT.movie_stm_xbox(_xbox(_data_editor_for(s)).state()["backup"], movie)
                except Exception:                          # noqa: BLE001
                    data = None
                if not data:
                    return self._send(404, {"error": "the PS2 disc has no such movie"})
                rate, _n, chans = _stm.decode(data)
            elif show in PS.SOUNDS:
                try:
                    rate, _n, chans = _stm.decode(s.vanilla.archive("STREAMS.DAT").read(PS.SOUNDS[show] + ".stm"))
                except Exception as ex:                    # noqa: BLE001
                    return self._send(404, {"error": str(ex)})
            else:
                return self._send(404, {"error": "the game plays this show without a sound of its own"})
            flat = chans[0][:0]
            for pair in zip(*chans):
                flat.extend(pair)
            buf = _io.BytesIO()
            with _wave.open(buf, "wb") as w:
                w.setnchannels(len(chans))
                w.setsampwidth(2)
                w.setframerate(rate)
                w.writeframes(flat.tobytes())
            return self._send_body(buf.getvalue(), "audio/wav")

        if route in ("pup_track", "pup_track.bin"):
            # One track of a show as the game's uncompressed .anim (clip name <track>_pup_<show>.anim): the
            # Animations tab plays it like any clip, on the skeletons and models SWAT.DAT has for it.
            from . import pupshow as PS
            clip = one("name", "")
            try:
                track, show, count, frames, fps, flat, own = _pup_clip(s, clip)
            except Exception as ex:                        # noqa: BLE001
                return self._send(404, {"error": str(ex)})
            if route == "pup_track.bin":
                body = PS.raw_anim(count, frames, flat)
                self.send_response(200)
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                try:
                    self.wfile.write(body)
                except (BrokenPipeError, ConnectionAbortedError):
                    pass
                return None
            out = dict(ok=True, name=clip, show=show, track=track, magic="raw", channels=count, own=own,
                       frames=frames, keys=frames, fps=fps)
            if count >= 6 and (count - 3) % 3 == 0:
                want = (count - 3) // 3
                rigs = s.rigs_for_clip(PS.TRACK_ARCHIVE, want, clip)
                stem = track.lower(), re.sub(r"\d+$", "", track.lower()), PS.face_owner(track)      # rfl02: rfl.skel first
                rigs = sorted(rigs, key=lambda r: r[0].lower()[:-5] not in stem)
                out.update(bones=want, skeletons=[lbl for lbl, _b, _n, _w in rigs],
                           exportable=[lbl for lbl, _b, _n, w in rigs if w],
                           skeleton_notes={lbl: n for lbl, _b, n, _w in rigs if n})
            return self._send(200, out)

        if route == "anim":
            # A decoded animation: the header, which channels move, and the
            # actual curves. See rdrstudio/anim.py -- the LAYOUT is settled and
            # verified byte-exact on all 3,771 cm2 files, but what the channels
            # MEAN is not, so this reports numbers and says so rather than
            # claiming to pose a skeleton.
            from . import anim as A
            from . import skeleton as SK
            arc, name = one("archive"), one("name")
            try:
                data = s.disc.read(arc, name)
            except Exception as ex:
                data = _custom_clip(name) if arc.upper() == "SWAT.DAT" else None   # (the Studio's own clips)
                if data is None:
                    return self._send(404, {"error": str(ex)})
            magic = A.magic_of(data)
            # `magic` is bytes, and bytes are not JSON. Serialising it raw
            # made every ok=False reply below a 500, so all 182 uncompressed
            # clips lost their Curves view in Files AND their skeleton
            # suggestions in the viewer -- the error path itself was broken.
            tag = (magic[:3].decode("ascii")
                   if all(32 <= b < 127 for b in magic[:3]) else magic.hex())

            def fitting_skels(want):
                # One line, because the rule lives in Studio.rigs_for_clip and
                # the BVH export route asks the same function. What used to be
                # here was a second copy of it, and the copies drifted until
                # the picker was offering rigs the exporter refused.
                return [lbl for lbl, _b, _n, _w in
                        s.rigs_for_clip(arc, want, name)]

            # cmp is a second codec with its own runtime class (read at
            # 0x002D35F0 / 0x002D3F08). It exposes the same surface as cm2 --
            # channels, keys, at_key, animated -- so everything downstream
            # works unchanged.
            if data[:4] == b"cmp\x00":
                from . import animcmp as CM
                try:
                    a = CM.parse(data)
                except CM.CmpError as ex:
                    return self._send(200, dict(
                        ok=False, name=name, magic=tag, bytes=len(data),
                        error=str(ex)))
            elif data[:4] == b"\x00\x00\x00\x00":
                # The third codec: no compression, just float32 per channel
                # per key after a 17-byte header. 181 clips, and all of them
                # used to be refused here because anim.parse only accepts cm2
                # -- which is why every accessory animation (hair, scarf, coat
                # tail, jaw) looked broken. See animraw.py.
                from . import animraw as RW
                try:
                    a = RW.parse(data)
                except RW.RawError as ex:
                    return self._send(200, dict(
                        ok=False, name=name, magic=tag, bytes=len(data),
                        error=str(ex)))
            else:
                try:
                    a = A.parse(data)
                except A.AnimError as ex:
                    # Say WHICH codec: the remaining undecoded .anim files are
                    # a different format rather than broken.
                    summary_out = dict(
                        ok=False, name=name, magic=tag, bytes=len(data),
                        error=str(ex),
                        note=("all three codecs decode here now -- cm2, cmp "
                              "and the uncompressed one -- so reaching this "
                              "branch means the file is none of them, or is "
                              "damaged."))
                    # The uncompressed codec (see scripts/verify_anim_raw.py,
                    # read off the loader at 0x002CF320): a 17-byte header
                    # then f32[channels*keys], nothing else. When the size
                    # matches that formula to the byte, the header's channel
                    # count is trustworthy -- so the viewer still gets told
                    # which skeletons fit, instead of a blank picker.
                    if len(data) >= 17:
                        import struct as _struct
                        frames = _struct.unpack_from("<I", data, 4)[0] & 0xffff
                        channels = _struct.unpack_from("<I", data, 8)[0] & 0xffff
                        keys = (frames // 2 + 1) if (data[0x10] & 0x08) \
                            else frames
                        if (len(data) == 17 + 4 * channels * keys
                                and channels >= 6
                                and (channels - 3) % 3 == 0):
                            summary_out.update(channels=channels,
                                       bones=(channels - 3) // 3,
                                       skeletons=fitting_skels(
                                           (channels - 3) // 3))
                    return self._send(200, summary_out)
            summary_out = a.to_json()
            summary_out.update(ok=True, name=name, archive=arc, magic=tag)
            # Curves, downsampled to something a browser can draw. Every
            # animated channel, plus the three the game scales separately.
            animated_ch = [c for c in range(a.channels) if a.animated(c)]
            step = max(1, len(animated_ch) // 48)
            # at_key() dequantises the WHOLE channel vector, so asking it once
            # per (curve, key) did that work up to 48 times over. Once per key
            # instead: same numbers, and it is the bulk of what the Animation
            # tab waits on every time you click a clip.
            keyvals = [a.at_key(k) for k in range(a.keys)]
            summary_out["curves"] = [
                dict(channel=c,
                     group="A (channels 0-2)" if c < 3 else "B (channels 3+)",
                     values=[round(keyvals[k][c], 6) for k in range(a.keys)])
                for c in animated_ch[::step]
            ]
            # NOT `constant_channels` -- to_json() already uses that name for
            # the COUNT, and overwriting it with a list would silently break
            # anything reading the summary.
            summary_out["constants"] = [
                dict(channel=c, value=round(keyvals[0][c], 6) if keyvals
                     else round(a.at_key(0)[c], 6))
                for c in range(a.channels) if not a.animated(c)
            ][:64]
            summary_out["curves_shown"] = len(summary_out["curves"])
            # Which skeletons this clip could be exported against. Gated on
            # the 3 + 3*bones layout; *measured* over SWAT.DAT, all 4,005
            # decodable clips (3,771 cm2 + 234 cmp) satisfy it.
            want = (a.channels - 3) // 3
            rigs = (s.rigs_for_clip(arc, want, name)
                    if a.channels == 3 + 3 * want else [])
            summary_out["bones"] = want
            # EVERY name in this list can drive this clip. There is no such
            # thing as a wrong choice here any more, so the front end offers
            # exactly these and nothing else -- it used to list all 236
            # skeletons in the archive and tag the unusable ones "wrong bone
            # count", which is a warning about a mistake the tool invited.
            summary_out["skeletons"] = [lbl for lbl, _b, _n, _w in rigs]
            # ...and of those, the ones a BVH file can actually represent, so
            # the Export button can be right BEFORE it is pressed. Only a
            # multi-root skeleton is excluded, and there are 2 on the disc.
            summary_out["exportable"] = [lbl for lbl, _b, _n, w in rigs if w]
            summary_out["skeleton_notes"] = {lbl: n for lbl, _b, n, _w in rigs if n}
            return self._send(200, summary_out)

        if route == "level_events":
            # Everything a level contains that is NOT a placed matrix: the
            # doors into other areas, the named camera shots, the glows, the
            # sun, the flag list, the AI spawn groups, and -- for a train
            # level -- the module layout that turns a pile of pieces at the
            # origin into a kilometre of track. See rdrstudio/levelmeta.py;
            # every derived number is flagged as derived.
            from . import levelmeta
            arc = one("archive")
            lvl = s.level(arc, area=one("area") or None)
            # a level only the mods folder has is read from its own files (the disc does not have it: it showed no
            # doors, cameras, glows or AI spawn points at all)
            src = _LevelFiles(lvl, s) if s._mods_folder_of(arc) else s.disc
            ev = levelmeta.everything(src, arc, lvl)
            # the doors from one sub area straight to another (Sub Area Links > Doors between sub areas): drawn in the
            # area each stands in (2026-12-11)
            try:
                from . import subdoors as _SD
                ev["subdoors"] = _SD.all_doors(_SD._home(s).home).get(arc.upper(), [])
            except Exception:                                   # noqa: BLE001
                ev["subdoors"] = []
            return self._send(200, ev)

        if route == "level_props":
            # The environment files belonging to one level area, grouped so
            # the editor can offer "the weather and lighting of this map"
            # rather than a flat file list.
            from . import props as P
            lvl = s.level(one("archive"), area=one("area") or None)
            # `rsc_name` is only filled in once the bundle has been loaded,
            # and this route does not need the bundle. `area` is the .rsc
            # filename and is set during _load(), so derive the prefix from
            # that instead -- files are named lvl_<area>_<thing>.<ext>.
            stem = (lvl.area or lvl.rsc_name or "").rsplit(".", 1)[0].lower()
            groups = []
            try:
                on_disc = list(s.disc.archive(lvl.archive))
            except KeyError:                    # a brand new level, not on the disc before its first build
                on_disc = []
            for title, exts in ENV_GROUPS:
                rows = []
                for e in on_disc:
                    if e.ext not in exts:
                        continue
                    # Prefer this area's own files; a Brimstone archive
                    # holds seven areas' worth and mixing them is how the
                    # bar's fog ends up on the gunshop.
                    own = bool(stem) and e.name.lower().startswith(stem)
                    rows.append(dict(name=e.name, ext=e.ext, own=own,
                                     bytes=e.size_full,
                                     headroom=e.slot - e.size_comp))
                if rows:
                    rows.sort(key=lambda r: (not r["own"], r["name"]))
                    groups.append(dict(title=title, files=rows))
            return self._send(200, dict(archive=lvl.archive,
                                        area=lvl.area or lvl.rsc_name,
                                        stem=stem, groups=groups))

        if route == "search_content":
            # Search INSIDE decompressed file contents, disc-wide or scoped.
            term = (one("q") or "").encode("latin-1", "ignore")
            if len(term) < 3:
                return self._send(200, dict(hits=[], note="need 3+ characters"))
            scope = one("archive")
            ext = (one("ext") or "").lower().lstrip(".")
            limit = min(int(one("limit", "200")), 1000)
            ci = one("ci", "1") == "1"
            needle = term.lower() if ci else term
            hits = []
            archives = [scope] if scope else s.disc.archives()
            for arc in archives:
                if len(hits) >= limit:
                    break
                try:
                    d = s.disc.archive(arc)
                except Exception:
                    continue
                for e in d:
                    if len(hits) >= limit:
                        break
                    if ext and e.ext != ext:
                        continue
                    try:
                        raw = d.read(e)
                    except Exception:
                        continue
                    hay = raw.lower() if ci else raw
                    pos = hay.find(needle)
                    if pos < 0:
                        continue
                    ctx = raw[max(0, pos - 40):pos + len(term) + 60]
                    hits.append(dict(
                        archive=arc, name=e.name, ext=e.ext, offset=pos,
                        count=hay.count(needle),
                        context="".join(chr(c) if 32 <= c < 127 else "."
                                        for c in ctx)))
                s.disc._cache.pop(arc.upper(), None)
            return self._send(200, dict(hits=hits, capped=len(hits) >= limit,
                                        archives=len(archives)))

        if route == "search":
            term = (one("q") or "").lower()
            if len(term) < 2:
                return self._send(200, [])
            # Collect EVERYTHING, then sort, then cut. The old code broke out
            # of the loop at 500 and sorted afterwards, so what came back was an
            # arbitrary 500 in index order that had merely been sorted -- a
            # subset that looks alphabetical and is not, with no hint that
            # anything was missing.
            try:
                limit = max(1, min(20000, int(one("limit") or 500)))
            except ValueError:
                limit = 500
            hits = []
            idx = s.disc.build_index()
            for name, arcs in idx.items():
                if term in name:
                    hits.append(dict(name=name, archives=arcs, n=len(arcs)))
            hits.sort(key=lambda h: h["name"])
            total = len(hits)
            return self._send(200, dict(total=total, shown=min(total, limit),
                                        truncated=total > limit,
                                        hits=hits[:limit]))

        if route == "log":
            return self._send(200, s.log[-200:])

        if route == "warmup":
            # Lock-free on purpose: this is what the boot overlay polls while
            # the warm thread HOLDS the lock. Behind the lock it would answer
            # exactly when it is no longer needed.
            return self._send(200, s.warm)

        if route == "job":
            # Lock-free for the same reason as warmup: it is asked exactly
            # while a job holds the lock.
            j = s.job
            if j is None:
                return self._send(200, dict(running=False))
            return self._send(200, dict(
                running=True, label=j.get("label", ""),
                seconds=round(time.time() - j.get("started", time.time()), 1),
                cancelling=bool(j.get("cancel"))))

        if route == "diff":
            return self._send(200, s.diff())

        # Routes added by the 2026-08 redesign. They live in their own module
        # and answer in their own envelope; nothing above this line changed.
        from . import routes2
        if routes2.has_get(route):
            return routes2.handle_get(self, s, route, q)

        # Save Editor (rdr-save). Same delegation shape as routes2 above; the
        # module lives in 03_Tools/savedata/ and owns its own envelope.
        from savedata import routes_save
        if routes_save.has_get(route):
            return routes_save.handle_get(self, s, route, q)

        return self._send(404, {"error": "no such route: %s" % route})

    # ------------------------------------------------------------------ POST

    # ------------------------------------------------------------ DISC > Data Editor

    def _de_get(self, route, q):
        from . import dataeditor as _dem
        de = _data_editor(self.studio)
        one = lambda k, d=None: (q.get(k) or [d])[0]  # noqa: E731
        if route == "de_job":
            return self._send(200, de.job_status())
        if route == "de_overview":
            ov = de.overview()
            try:                        # .dat folders of levels too big for the PS2 (a warning beside each)
                from .dataeditor_more import more as _more
                ov["ps2_big"] = _more(de).ps2_level_sizes()
            except Exception:                               # noqa: BLE001
                pass
            return self._send(200, ov)
        if route == "de_file":
            base = de.workbench if one("in") == "workbench" else None
            data = de.read_file(one("key", ""), base)
            text = None
            if de.is_text(de._safe(one("key", ""), base)) and len(data) < 4 << 20:
                text = data.decode("latin-1")
            return self._send(200, dict(key=one("key"), size=len(data), text=text,
                                        hex=None if text is not None else data[:4096].hex()))
        if route == "de_archive_names":
            return self._send(200, dict(names=de.archive_names(one("archive", ""))))
        if route == "de_levels":
            arcs = de.archives()
            mp = sorted({a.split("/")[1][:-5] for a in arcs if a.startswith("lvls_m2/")})
            sng = sorted({a.split("/")[1][:-4] for a in arcs if a.startswith("lvls_sng/")})
            return self._send(200, dict(showdown=mp, story=sng))
        if route.startswith("de_x_"):
            # the rest of the RDR Data Editor app: Workbench, Saved Mods, HUD text ... (dataeditor_more.py)
            from . import dataeditor_more as _more
            try:
                r = _more.handle_get(self, route, q)
            except (ValueError, OSError, KeyError) as ex:
                return self._send(200, dict(ok=False, error_text=str(ex)))
            if r is not None:
                code, body, ctype = r
                return self._send(code, body, ctype) if ctype else self._send(code, body)
        return self._send(404, {"error": "no such route: %s" % route})

    def _de_post(self, route, body):
        from . import dataeditor as _dem
        de = _data_editor(self.studio)
        if route.startswith("de_manual") and self.client_address[0] not in ("127.0.0.1", "::1", "localhost"):
            # These name paths on this machine to read and write. The Studio
            # can be served on a LAN (--lan); a network peer may not ask it to
            # write anywhere on the disk. Only this machine's own window may.
            return self._send(200, dict(ok=False, error_text="Manual extracting/building works only in the Studio on "
                                        "this computer, not over the network."))
        try:
            if route == "de_add":
                # every file as it is given, Xbox ones too: nothing converted on the way in (the PS2 build makes a
                # PS2 copy of an Xbox file the mod has no PS2 file for; the Xbox build uses the Xbox files)
                return self._send(200, dict(added=de.add_files(body.get("folder", ""), body.get("files") or []),
                                            notes=[]))
            if route == "de_dat_place":
                return self._send(200, de.dat_place(body.get("name", ""), body.get("into", "")))
            if route == "de_import":
                notes = [de.import_archive(f["name"], base64.b64decode(f["data"]), body.get("into", ""),
                                           bool(body.get("replace")))
                         for f in body.get("files") or []]
                return self._send(200, dict(results=notes))
            if route == "de_delete_dat":
                # Data Editor: Delete .dat (a new level: both halves, its menu row, thumbnail and unlock) -- 2026-11-18
                try:
                    return self._send(200, de.delete_dat(body.get("archive", ""), bool(body.get("permanent")),
                                                         bool(body.get("dry"))))
                except ValueError as ex:
                    return self._send(400, {"error": str(ex)})
            if route == "de_delete":
                return self._send(200, dict(deleted=de.delete_files(body.get("keys") or [],
                                                                    bool(body.get("permanent")))))
            if route == "de_save":
                base = de.workbench if body.get("in") == "workbench" else None
                de.save_text(body.get("key", ""), body.get("text", ""), base)
                return self._send(200, dict(ok=True))
            if route == "de_mode":
                de.set_master_mode(body.get("names") or [], "add" if body.get("mode") == "add" else "replace")
                return self._send(200, dict(ok=True))
            if route == "de_from_game":
                return self._send(200, dict(copied=de.from_game(body.get("archive", ""), body.get("names") or [],
                                                                to=body.get("to") or None), to=body.get("to") or "dat"))
            if route == "de_adopt":
                return self._send(200, dict(ok=de.adopt(body.get("archive", ""))))
            if route == "de_cancel":
                return self._send(200, de.cancel())
            if route in ("de_build", "de_restore", "de_newdat"):
                de.check_pcsx2()          # refused at once, with the reason, instead of from inside the job
            if route == "de_build":
                return self._send(200, dict(started=de.start("Build into the working disc", de.build)))
            if route == "de_restore":
                return self._send(200, dict(started=de.start("Restore", de.restore, body.get("archives") or [])))
            if route == "de_newdat":
                return self._send(200, dict(started=de.start(
                    "New .dat", de.new_level, "sng" if body.get("kind") == "sng" else "showdown",
                    body.get("name", ""), body.get("template") or None, body.get("title") or None,
                    body.get("subtitle") or None, bool(body.get("replace")), bool(body.get("no_geometry")),
                    bool(body.get("blank")))))
            if route == "de_manual_extract":
                return self._send(200, dict(started=de.start(
                    "Extract an archive", de.manual_extract, body.get("archive", ""), body.get("to", ""))))
            if route == "de_manual_build":
                return self._send(200, dict(started=de.start(
                    "Build an archive", de.manual_build, body.get("folder", ""), body.get("output", ""))))
            if route == "de_manual_extract_all":
                return self._send(200, dict(started=de.start(
                    "Extract every archive", de.manual_extract_all, body.get("to", ""))))
            if route.startswith("de_x_"):
                from . import dataeditor_more as _more
                r = _more.handle_post(self, route, body)
                if r is not None:
                    return self._send(200, r)
        except _dem.Busy as ex:
            return self._send(200, dict(ok=False, busy=True, error_text=str(ex)))
        except (ValueError, OSError, KeyError, zipfile.BadZipFile) as ex:
            return self._send(200, dict(ok=False, error_text=str(ex)))
        return self._send(404, {"error": "no such route: %s" % route})

    def _send_body(self, body, ctype, headers=None):
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionAbortedError):
            pass

    def _anim_fbx(self, parsed):
        from . import animbatch as AB, fbxanim as FA
        q = urllib.parse.parse_qs(parsed.query)
        one = lambda k: (q.get(k) or [None])[0]                      # noqa: E731
        s = self.studio
        try:
            n = int(self.headers.get("Content-Length") or 0)
            data = self.rfile.read(n) if n > 0 else b""
            if not data:
                raise FA.FbxError("no FBX was sent")
            arc, name = one("archive"), one("name")
            with s.lock:
                s.ensure_open()
                if arc == PUP_ARC:                                    # a cutscene's part
                    from . import pupshow as PS
                    _t, _s, cnt, frm, _f, flat, _o = _pup_clip(s, name)
                    arc2, raw_bytes = PS.TRACK_ARCHIVE, PS.raw_anim(cnt, frm, flat)
                else:
                    arc2, raw_bytes = arc, s.disc.read(arc, name)
                a = AB.decode_clip(raw_bytes, name)
                ref = AB.clip_to_bvh(s, arc2, name, skeleton=one("skeleton"), euler="YZX", a=a)["text"]
            keys, fps = FA.clip_rate(ref)
            new = one("new") == "1"
            if new:
                keys, fps = 0, 30.0                                   # a new clip: the FBX's own length, 30 a second
            raw, rep = FA.to_bvh(data, ref, keys, fps, new=new)
            text, m = FA.remap(raw, ref, new=new)
            m["missing"], m["extra"] = rep.get("missing") or [], rep.get("extra") or []
        except FA.FbxError as ex:
            return self._send(200, dict(ok=False, error_text=str(ex)))
        except Exception as ex:                                       # noqa: BLE001
            return self._send(200, dict(ok=False, error_text="%s: %s" % (type(ex).__name__, ex)))
        if rep.get("retarget"):
            notes = ["retargeted: the FBX's armature %s is another program's humanoid -- %d of the clip's bones follow "
                     "its bones (turned from their own rest, its T-pose lined up with the game's), the rest follow "
                     "their parents" % (rep.get("armature"), len(rep.get("mapped") or []))]
            m["missing"], m["extra"] = [], []
        else:
            notes = ["%d of the clip's %d bones from the FBX's armature %s" % (m["matched"],
                                                                              m["matched"] + len(m["missing"]),
                                                                              rep.get("armature"))]
        ch = rep.get("changed")
        if ch is not None and not new:
            notes.append(("moved differently from the clip: %s" % ", ".join(ch[:14]) + (" ..." if len(ch) > 14 else ""))
                         if ch else "no bone moves differently from the clip")
            notes.append("the other bones keep the clip's exact values (an FBX's curves wobble a little)")
        if m["missing"]:
            notes.append("kept as the clip has them (not in the FBX): " + ", ".join(m["missing"][:12])
                         + (" ..." if len(m["missing"]) > 12 else ""))
        if m["extra"]:
            notes.append("FBX bones the clip has not, left out: " + ", ".join(m["extra"][:12])
                         + (" ..." if len(m["extra"]) > 12 else ""))
        if rep.get("rest"):
            notes.append("its rest pose is %s%s" % (rep["rest"] if "game" in rep["rest"] else
                                                     "a pose of the clip (%s): its bones taken as the clip's own"
                                                     % rep["rest"], (" -- but %.0f cm off on average: this FBX is not on the "
                         "game's skeleton, the motion may be off" % (100 * rep["rest_miss"])) if rep.get("rest_miss", 0) > 0.05
                         else ""))
        src_s = rep.get("source_frames", 0) / (rep.get("source_fps") or 30.0)
        notes.append("sampled at %g a second for %s %d keys (the FBX: %d frames at %g a second, %.2f s)%s"
                     % (fps, "the new clip's" if new else "the clip's", rep.get("keys") or keys,
                        rep.get("source_frames", 0), rep.get("source_fps", 0), src_s,
                        "; its last pose held for %d key(s)" % rep["held"] if rep.get("held") else ""))
        return self._send(200, dict(ok=True, bvh=text, notes=notes, zup=True))

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/api/anim_fbx":
            # an .fbx's animation as a BVH of this clip (fbxanim.py): Blender reads the FBX in the background; the BVH
            # then goes through anim_import like any other (2026-12-17)
            return self._anim_fbx(parsed)
        if parsed.path == "/api/level_blend":
            # the 3D editor's level with all its objects (.glb) -> a Blender project in collections (blendlevel.py, 2026-12-29)
            from . import blendlevel as BL
            q = urllib.parse.parse_qs(parsed.query)
            try:
                n = int(self.headers.get("Content-Length") or 0)
                out, fname, said = BL.make(self.rfile.read(n) if n > 0 else b"", (q.get("name") or ["level"])[0],
                                           (q.get("blender") or [""])[0])
            except Exception as ex:                        # noqa: BLE001
                return self._send(200, dict(ok=False, error_text=str(ex)))
            return self._send_body(out, "application/octet-stream", {"X-RDR-File": fname, "X-RDR-Said": said})
        if parsed.path in ("/api/movie_replace", "/api/movie_restore"):
            # the body is a video's bytes, not JSON (movieroutes.py)
            from . import movieroutes as MR
            try:
                return MR.post(self, self.studio, parsed)
            except Exception as ex:                        # noqa: BLE001
                return self._send(200, dict(ok=False, error_text=str(ex)))
        try:
            # `play` hands the disc over itself; opening it first only to
            # close it again is pointless and widens the race.
            #
            # Everything else here is an intent to MODIFY, so it reclaims the
            # disc outright (force=True) rather than waiting out the handover
            # grace period. That matters for correctness, not just latency:
            # read-modify-write routes read through `s.disc`, which falls back
            # to the PRISTINE image while the working one is released -- so
            # without this a "change this string" would read vanilla bytes,
            # diff them against vanilla, and decide nothing needed writing.
            # If the emulator genuinely holds the file, `write()` still
            # refuses and nothing is written.
            # `settings` writes a preferences file under %LOCALAPPDATA% and
            # never reads or writes the disc. Reclaiming the ISO for it would
            # steal the file back from a running PCSX2 every time somebody
            # ticked a checkbox in the View panel.
            # The exports only READ the working ISO, and taking it back from
            # a running PCSX2 to copy it would stop the game the user is
            # testing. mod_import touches neither disc.
            if parsed.path[5:] not in ("boot", "release", "play", "settings",
                                       "settings_reset", "export_patch",
                                       "export_iso", "export_open",
                                       "mod_import", "job_cancel",
                                       "codemods_build") and not parsed.path[5:].startswith("de_") \
                    and not self.studio._xbox_side():
                # (Game: Xbox picked: edits go to the mod, not the PS2 disc -- taking it from PCSX2 on every request
                # re-opened both discs each time and the next request read from closed files: 2026-11-29)
                self.studio.ensure_open(force=True)
            body = self._body()
            from . import journal as _jr
            _jr._JOIN.token = str(body.get("join") or "") if isinstance(body, dict) else ""
            try:
                return self._api_post(parsed.path[5:], body)
            finally:
                _jr._JOIN.token = ""
        except Exception as ex:
            import traceback
            traceback.print_exc()
            return self._send(500, {"error": "%s: %s" % (type(ex).__name__, ex)})

    def _api_post(self, route, body):
        s = self.studio

        if s.xbox_only and route in _PS2_ROUTES:
            return self._send(200, dict(ok=False, error=NO_PS2, error_text=NO_PS2))

        if not _feature_allows(route):
            return self._send(404, {"error": "no such route: %s" % route})

        if route.startswith("de_"):
            return self._de_post(route, body)

        if route in ("geom_moves", "geom_set_query", "object_groups_query", "object_groups"):
            from . import geommoves
            return geommoves.post(self, s, route, body)

        if route.startswith("ai_logic_"):
            from . import ailogic as _ai
            try:
                if route == "ai_logic_check":
                    return self._send(200, _ai.check(body.get("doc") or {}, body.get("name") or "", s,
                                                     body.get("archive") or "SWAT.DAT"))
                if route == "ai_logic_save":
                    return self._send(200, _ai.save(s, body.get("archive") or "", body.get("name") or "",
                                                    body.get("doc") or {}))
                if route == "ai_logic_new":
                    return self._send(200, _ai.new(s, body.get("archive") or "", body.get("name") or "",
                                                   body.get("doc"), body.get("copy_of") or None))
            except Exception as ex:                         # noqa: BLE001
                return self._send(200, dict(ok=False, error_text="%s: %s" % (type(ex).__name__, ex)))

        if route == "character_rsc_import_all":
            # Creatures > Replace All Characters: ONE character bundle (.rsc + .rnt, or the Xbox's .xrsc + .xrnt) over
            # the model of every humanoid character -- every character whose skeleton has the bone count the model is
            # rigged to (the others, animals and the like, would crash on it and are left as they are). Each target's
            # copy has its meshes named for that character (<render>_lod_01 ...); an Xbox bundle is made the PS2's
            # with each target's skeleton. Every copy of every bundle on the disc, as ONE undo step; an archive with no
            # room is rebuilt on the next Build or Play. `dry` lists what it would do.
            import base64 as _b64
            import re as _re
            import sys as _sys
            from . import dataeditor as _dem
            if _dem._LIB not in _sys.path:
                _sys.path.insert(0, _dem._LIB)
            rsc_in = _b64.b64decode(body.get("rsc_b64") or "")
            rnt_in = _b64.b64decode(body.get("rnt_b64") or "") if body.get("rnt_b64") else None
            xbox_in = (body.get("rsc_name") or "").lower().endswith(".xrsc")
            if rnt_in is None:
                return self._send(200, dict(ok=False, error_text=(
                    "Pick the names file too: the .rnt with the .rsc (or the .xrnt with the .xrsc)")))
            import modconvert as _MC
            # the bone count the model is rigged to
            try:
                if xbox_in:
                    _tex, meshes = _MC.read_bundle(rsc_in, rnt_in, True)
                    want = max([(m.header_totals or (0, 0, 0))[2] for _n, m in meshes] or [0])
                else:
                    if rsc_in[:4] != b"RSC0":
                        return self._send(200, dict(ok=False, error_text=(
                            "That is not a compiled bundle (.rsc): it does not start with RSC0")))
                    from .rsc import Rsc as _Rsc
                    r0 = _Rsc(rsc_in, "model_lods.rsc")
                    want = max([r0.bone_count(c.index) for c in r0.chunks if c.tag == "MOD0"] or [0])
            except Exception as ex:                             # noqa: BLE001
                return self._send(200, dict(ok=False, error_text="The bundle could not be read: %s" % ex))
            if not want:
                return self._send(200, dict(ok=False, error_text="The bundle has no rigged model in it"))
            # every character: its .cr's model bundle and skeleton
            # humanoid = a skeleton with at least that many bones whose first ones are the same joints as the model's
            # rig (the 52 of the standard humanoid skeleton: gbw's 59, Black's 62, Red's 53 add tails and coattails
            # after them; ani, ct2 and dar order theirs differently, and the animals have fewer)
            from . import skeleton as _SK
            swat = s.disc.archive("SWAT.DAT")
            names_of = {}

            def _bone_names(skel):
                if skel not in names_of:
                    try:
                        names_of[skel] = [x.name for x in _SK.parse(swat.read(skel + ".skel"))[2]]
                    except Exception:                           # noqa: BLE001
                        names_of[skel] = None
                return names_of[skel]
            chars = []
            for e in swat:
                if not e.name.lower().endswith(".cr"):
                    continue
                code = e.name.lower()[:-3]
                try:
                    crt = swat.read(e.name).decode("latin-1")
                except Exception:                               # noqa: BLE001
                    continue
                mr = _re.search(r"^\s*FileNameRender\s+(\S+)", crt, _re.M)
                ms = _re.search(r"^\s*FileNameSkel\s+(\S+)", crt, _re.M)
                render = (mr.group(1) if mr else code).lower()
                skel = (ms.group(1) if ms else code).lower()
                if s.disc.locate(render + "_lods.rsc"):
                    chars.append((code, render, skel))
            # the model's rig: the joints of the skeleton most characters with exactly that many bones play on
            from collections import Counter as _Counter
            exact = _Counter(sk for _c, _r, sk in chars if len(_bone_names(sk) or ()) == want)
            ref_skel = exact.most_common(1)[0][0] if exact else None
            ref = (_bone_names(ref_skel) or [])[:want] if ref_skel else None
            by_render, skipped = {}, {}
            for code, render, skel in chars:
                nm = _bone_names(skel)
                if not nm or not ref or len(nm) < want or nm[:want] != ref:
                    skipped.setdefault(render, (code, skel, len(nm or ())))
                    continue
                t = by_render.setdefault(render, dict(render=render, skel=skel, codes=[]))
                t["codes"].append(code)
            for r in by_render:
                skipped.pop(r, None)
            if not by_render:
                return self._send(200, dict(ok=False, error_text=(
                    "No character's skeleton matches the %d bones this model is rigged to" % want)))
            # each target's bundle: converted per skeleton (Xbox), then its meshes named for the target
            disc = s.disc

            class _Disc:
                def find(self, fname, prefer=()):
                    for a in disc.locate(fname):
                        try:
                            return a, disc.read(a, fname)
                        except Exception:                       # noqa: BLE001
                            continue
                    return None, None
            per_skel, notes, plan, bad = {}, [], [], []
            for render, t in sorted(by_render.items()):
                if xbox_in:
                    # the dry run sizes every copy with ONE conversion (they differ only in bone positions): the
                    # real run converts once per skeleton, which takes a while for a hundred of them
                    key = "_dry" if body.get("dry") else t["skel"]
                    if key not in per_skel:
                        nn = []
                        try:
                            per_skel[key] = _MC.convert_bundle(rsc_in, rnt_in, t["skel"] + "_lods", False, {},
                                                               [_Disc()], nn)
                        except Exception as ex:                 # noqa: BLE001
                            per_skel[key] = None
                            nn.append("%s: %s" % (t["skel"], ex))
                        notes.extend(nn)
                    got = per_skel[key]
                    if not got:
                        bad.append(render)
                        continue
                    rsc, rnt = got
                else:
                    rsc, rnt = rsc_in, rnt_in
                try:
                    rsc, rnt = _dem.DataEditor._own_bundle(rsc, rnt, render)
                except ValueError as ex:
                    return self._send(200, dict(ok=False, error_text=str(ex)))
                name = render + "_lods.rsc"
                copies = []
                for a in s.disc.locate(name):
                    fit = s.disc.archive(a).would_fit(name, rsc)
                    copies.append(dict(archive=a, fits=fit["fits"]))
                plan.append(dict(render=render, codes=t["codes"], name=name, rsc=rsc, rnt=rnt, copies=copies))
            summary = dict(want=want, characters=sum(len(p["codes"]) for p in plan), models=len(plan),
                           copies=sum(len(p["copies"]) for p in plan),
                           rebuilds=len({c["archive"] for p in plan for c in p["copies"] if not c["fits"]}),
                           skipped=len(skipped), skipped_some=sorted(skipped)[:12], failed=bad, notes=notes[:10],
                           models_list=[dict(render=p["render"], codes=p["codes"], copies=len(p["copies"])) for p in plan])
            if body.get("dry"):
                return self._send(200, dict(ok=True, dry=True, **summary))
            group = s.journal.new_group()
            for p in plan:
                stem = p["render"] + "_lods"
                for c in p["copies"]:
                    a = c["archive"]
                    s.write(a, p["name"], p["rsc"], "replace all characters: %s" % p["name"], group)
                    try:
                        s.disc.archive(a).find(stem + ".rnt")
                    except KeyError:
                        continue
                    s.write(a, stem + ".rnt", p["rnt"], "replace all characters: %s" % p["name"], group)
            s.note("Replace All Characters: %d models (%d characters) replaced in %d archive copies"
                   % (summary["models"], summary["characters"], summary["copies"]))
            return self._send(200, dict(ok=True, dry=False, **summary))

        if route == "character_rsc_import":
            # A character bundle exported by the RDR Blender add-on (.rsc, and
            # its .rnt) over every copy of that bundle on the disc, as ONE undo
            # step. An archive with no room for it is rebuilt to make room.
            import base64 as _b64
            from . import dataeditor as _dem
            name = (body.get("name") or "").lower()
            rsc = _b64.b64decode(body.get("rsc_b64") or "")
            rnt = _b64.b64decode(body.get("rnt_b64") or "") if body.get("rnt_b64") else None
            stem0 = name.rsplit(".", 1)[0]
            code0 = stem0[:-5] if stem0.endswith("_lods") else stem0
            notes = []
            if (body.get("rsc_name") or "").lower().endswith(".xrsc"):
                # the Xbox's bundle: made the PS2's, its meshes moved with THIS character's skeleton
                if rnt is None:
                    return self._send(200, dict(ok=False, error_text="Pick the .xrnt with the .xrsc (both)"))
                from .dataeditor_more import more as _more
                got, notes = _more(_data_editor(s)).xbox_to_ps2({stem0 + ".xrsc": rsc, stem0 + ".xrnt": rnt})
                if (stem0 + ".rsc") not in got:
                    return self._send(200, dict(ok=False, error_text="; ".join(n.replace("LEVEL ", "") for n in notes)
                                                or "the .xrsc could not be converted"))
                rsc, rnt = got[stem0 + ".rsc"], got[stem0 + ".rnt"]
            if rnt is not None and rnt[:4] == b"RNT0":
                # meshes named for another character (a model made as gbw, put on srd): renamed to this one's, as Add
                # Character does -- the game finds a character's meshes as <code>_lod_01 ...
                try:
                    rsc, rnt = _dem.DataEditor._own_bundle(rsc, rnt, code0)
                except ValueError as ex:
                    return self._send(200, dict(ok=False, error_text=str(ex)))
            if rsc[:4] != b"RSC0":
                return self._send(200, dict(ok=False, error_text="That is not a compiled bundle (.rsc): it does not start with RSC0"))
            stem = name.rsplit(".", 1)[0]
            code = stem[:-5] if stem.endswith("_lods") else stem
            if rnt is not None:
                if rnt[:4] != b"RNT0":
                    return self._send(200, dict(ok=False, error_text="The names file is not an .rnt (RNT0)"))
                import sys as _sys
                _sys.path.insert(0, _dem._LIB)
                from rdrformats import rsc as _rr
                mods = [n for t, _num, n in _rr.read_names(rnt) if t == "MOD0"]
                if code + "_lod_01" not in mods:
                    return self._send(200, dict(ok=False, error_text=(
                        "The .rnt names no %s_lod_01, the body the game loads for %s (it names: %s). "
                        "Export it from Blender with Model name %s_lod_01." % (code, code, ", ".join(mods) or "nothing", code))))
            copies = [a for a in s.disc.locate(name)] if body.get("everywhere", True) else [body.get("archive")]
            copies = [a for a in copies if a]
            if not copies:
                return self._send(200, dict(ok=False, error_text="No archive on the disc has %s" % name))
            # the model and the skeleton the character plays it on must agree on the bone count, or it crashes
            try:
                from .rsc import Rsc as _Rsc
                want = max([_Rsc(rsc, name).bone_count(c.index) for c in _Rsc(rsc, name).chunks if c.tag == "MOD0"] or [0])
                skel = None
                for a in ("SWAT.DAT",) + tuple(copies):
                    try:
                        crt = s.disc.archive(a).read(code0 + ".cr").decode("latin-1")
                        import re as _re
                        m = _re.search(r"^\s*FileNameSkel\s+(\S+)", crt, _re.M)
                        skel = m.group(1).lower() if m else None
                        break
                    except Exception:                          # noqa: BLE001
                        continue
                have = s.skeleton_index("SWAT.DAT").get((skel or code0) + ".skel")
                if want and have and want != have:
                    return self._send(200, dict(ok=False, error_text=(
                        "That model is rigged to %d bones and %s plays on %s.skel, which has %d: it would crash. Export it "
                        "on %s's skeleton (or a character with %d bones)." % (want, code0, skel or code0, have, code0, have))))
            except Exception:                                  # noqa: BLE001
                pass
            plan = []
            for a in copies:
                fit = s.disc.archive(a).would_fit(name, rsc)
                plan.append(dict(archive=a, stored=fit["stored"], slot=fit["slot"], fits=fit["fits"]))
            if body.get("dry"):
                return self._send(200, dict(dry=True, copies=plan, rebuilds=sum(1 for p in plan if not p["fits"]), notes=notes))
            group = s.journal.new_group()
            for a in copies:
                s.write(a, name, rsc, "character bundle %s" % name, group)
                if rnt is not None:
                    try:
                        s.disc.archive(a).find(stem + ".rnt")
                    except KeyError:
                        continue  # this copy of the bundle has no names file beside it
                    s.write(a, stem + ".rnt", rnt, "character bundle %s" % name, group)
            s.note("%s replaced in %d archive(s) from a .rsc import" % (name, len(copies)))
            return self._send(200, dict(ok=True, copies=plan, rebuilds=sum(1 for p in plan if not p["fits"]), notes=notes))

        if route == "creature_bundle":
            # the model bundle a character draws (its .cr's FileNameRender), for Replace model in Creatures
            code = (body.get("code") or "").lower().removesuffix(".cr")
            try:
                crt = s.disc.archive("SWAT.DAT").read(code + ".cr").decode("latin-1")
            except Exception:                                  # noqa: BLE001
                return self._send(200, dict(ok=False, error_text="SWAT.DAT has no %s.cr" % code))
            import re as _re
            m = _re.search(r"^\s*FileNameRender\s+(\S+)", crt, _re.M)
            render = m.group(1).lower() if m else code
            file = render + "_lods.rsc"
            return self._send(200, dict(ok=True, code=code, render=render, file=file, archive="SWAT.DAT",
                                        copies=len(s.disc.locate(file))))

        if route == "creature_delete":
            # BALANCE > Creatures > Delete Character: custom characters only
            # (a character the unedited disc has is refused). A Data Editor job.
            from . import dataeditor as _dem
            de = _data_editor(s)
            try:
                plan = de.delete_plan(body.get("code", ""))
                if body.get("dry"):
                    return self._send(200, dict(ok=True, **plan))
                if plan["base_game"]:
                    return self._send(200, dict(ok=False, error_text=(
                        "%s is one of the game's own characters: only characters you added can be deleted" % plan["code"])))
                return self._send(200, dict(ok=True, started=de.start(
                    "Delete character %s" % body.get("code", ""), de.delete_character, body.get("code", ""))))
            except (_dem.Busy, ValueError) as ex:
                return self._send(200, dict(ok=False, error_text=str(ex)))

        if route == "creature_add":
            # BALANCE > Creatures > Add Character: a new character slot in
            # SWAT.DAT, cloned from another (rdrstudio/dataeditor.py). Adds are
            # not undoable; Reset to stock takes it away.
            from . import dataeditor as _dem
            try:
                import base64 as _b64c
                rsc = _b64c.b64decode(body["rsc_b64"]) if body.get("rsc_b64") else None
                rnt = _b64c.b64decode(body["rnt_b64"]) if body.get("rnt_b64") else None
                skl = _b64c.b64decode(body["skel_b64"]) if body.get("skel_b64") else None
                extra = {f["name"]: _b64c.b64decode(f["data"]) for f in (body.get("extra") or [])
                         if f.get("name") and f.get("data")}
                # an Xbox model (.xrsc + .xrnt) and Xbox textures / models among the files: made the PS2's first
                from .dataeditor_more import more as _more
                xb = {}
                if rsc is not None and (body.get("rsc_name") or "").lower().endswith(".xrsc"):
                    stem = body["rsc_name"][:-5]
                    xb[stem + ".xrsc"], xb[stem + ".xrnt"] = rsc, rnt
                for n in list(extra):
                    if n.lower().endswith((".xtex", ".xmod", ".skel")):
                        xb[n] = extra[n] if not n.lower().endswith((".xtex", ".xmod")) else extra.pop(n)
                if skl is not None:
                    xb.setdefault((body.get("code") or "x") + ".skel", skl)
                xnotes = []
                if any(k.lower().endswith((".xrsc", ".xtex", ".xmod")) for k in xb):
                    got, xnotes = _more(_data_editor(s)).xbox_to_ps2(xb)
                    lvl = [n for n in xnotes if n.startswith("LEVEL ")]
                    if lvl:
                        raise ValueError(lvl[0][6:])
                    for n, d in got.items():
                        if n.lower().endswith(".rsc"):
                            rsc = d
                        elif n.lower().endswith(".rnt"):
                            rnt = d
                        elif not n.lower().endswith(".skel"):
                            extra[n] = d
                if rsc is None:
                    # no bundle: a loose model (.mod, or an .xmod made one above) and its textures built into one
                    # (2026-11-29: the Workbench's Xbox copies of a character are <code>_lod_01.xmod + .xtex files)
                    mods = [(n, d) for n, d in extra.items() if n.lower().endswith(".mod")]
                    if mods:
                        _data_editor(s)
                        import modconvert as _MCa
                        texs = {n: d for n, d in extra.items() if n.lower().endswith(".tex")}
                        rsc, rnt = _MCa.bundle_from_mods(mods, texs, xnotes)
                        xnotes.append("Your model built into a bundle from %s and %d texture(s)"
                                      % (", ".join(n for n, _d in mods), len(texs)))
                own = body.get("copy") is not None or bool(extra) or bool(xb) or rsc is not None
                if own and (rsc is None or rnt is None):
                    # (only with "Use a model from my files": "Copy from an existing character" sends no files -- its
                    # model is the source's; 2026-11-29 this check refused every copy)
                    got_names = sorted(set(extra) | set(xb) | ({body.get("rsc_name")} if body.get("rsc_name") else set()))
                    raise ValueError("No model came through: pick its .rsc + .rnt, the Xbox .xrsc + .xrnt, or a .mod / "
                                     ".xmod with its .tex / .xtex textures. Received: %s.%s"
                                     % (", ".join(got_names) or "nothing",
                                        (" Converting them: " + "; ".join(xnotes)) if xnotes else ""))
                added = _data_editor(s).add_character(body.get("source", ""), body.get("code", ""), rsc, rnt, skl, extra,
                                                      body.get("copy"))
            except (_dem.Busy, ValueError) as ex:
                return self._send(200, dict(ok=False, error_text=str(ex)))
            return self._send(200, dict(ok=True, added=added, name=(body.get("code") or "").strip().lower() + ".cr",
                                        notes=locals().get("xnotes") or []))

        if route == "codemods_build":
            # Builds a NEW file, 02_Modded/RDR_CODEMODS.iso, from the stock or the working ISO.
            # Neither source is written to; the build runs on a thread and /api/codemods_status
            # reports it. Nothing is built unless at least one mod is ticked.
            from . import codemods
            feats = [k for k in (body.get("features") or []) if k in codemods.KEYS]
            base = s.vanilla_path if body.get("base") == "stock" else s.modded_path
            out = os.path.join(os.path.dirname(s.modded_path), "RDR_CODEMODS.iso")
            ok, why = codemods.start_build(base, out, feats)
            return self._send(200, dict(ok=ok, started=ok, problem=None if ok else why, output=out,
                                        base=base, features=feats))

        if route == "job_cancel":
            # Lock-free: the job it cancels is the one holding the lock. It
            # only raises a flag; the job stops at its next check.
            j = s.job
            if j is None:
                return self._send(200, dict(ok=True, cancelled=False))
            j["cancel"] = True
            return self._send(200, dict(ok=True, cancelled=True,
                                        label=j.get("label", "")))

        if route == "settings":
            # No `dry` here on purpose. Everywhere else in this API `dry`
            # separates a costed plan from a write to the disc; a preference
            # has no plan and no disc, and a settings route that could
            # silently no-op would be the same trap that cost a boot test
            # three runs.
            from . import settings as settings_mod
            try:
                return self._send(200, settings_mod.save(
                    body.get("settings", body)))
            except ValueError as ex:
                return self._send(400, dict(error=str(ex)))

        if route in ("profile_save", "profile_load", "profile_delete", "profile_import"):
            from . import settings as settings_mod
            try:
                name = body.get("name", "")
                if route == "profile_save":
                    return self._send(200, dict(profiles=settings_mod.save_profile(name, body.get("local") or {})))
                if route == "profile_load":
                    return self._send(200, dict(local=settings_mod.load_profile(name)))
                if route == "profile_delete":
                    return self._send(200, dict(profiles=settings_mod.delete_profile(name)))
                return self._send(200, dict(profiles=settings_mod.import_profile(name, body.get("profile"))))
            except ValueError as ex:
                return self._send(400, dict(error=str(ex)))

        if route == "note":
            # a line for the activity log from the page (the Build button's "Build complete", which spans a queued
            # rebuild and a Data Editor build -- neither knows when the other is done)
            msg = str(body.get("text") or "").strip()[:300]
            if msg:
                s.note(msg)
            return self._send(200, dict(ok=True))

        if route == "settings_reset":
            from . import settings as settings_mod
            return self._send(200, settings_mod.reset())

        if route == "place_asset":
            from . import assets as assets_mod
            try:
                result = assets_mod.place(
                    s, s.asset_index(), body["archive"], body["name"],
                    body.get("pos"), area=body.get("area"),
                    dry=bool(body.get("dry")), source=body.get("source"))
            except ValueError as ex:
                return self._send(400, dict(error=str(ex)))
            if result.get("applied"):
                s.note("%s: placed %s as %s" % (body["archive"], body["name"],
                                                result.get("new_name")))
            return self._send(200, result)

        if route == "move":
            grow = bool(body.get("grow"))
            lvl = s.level(body["archive"], manifest=body.get("manifest"),
                          area=body.get("area"))
            for c in body["changes"]:       # (numbers shift when a build puts the zombie pieces in again: by name then)
                if c.get("name"):
                    c["uid"] = lvl.uid_named(int(c["uid"]), c.pop("name"), c.pop("kind", None))
            # Model + collision are ONE thing: a moved model's linked
            # collision shell moves by the same delta, server-side, in this
            # same undo step (no client opt-in).
            from . import collparts
            sets = []          # (anchor uid, member uids incl. anchor, new pos)
            alone = bool(body.get("alone"))   # "Edit collision on its own": no pairing either way
            if not body.get("manifest") and not alone:
                try:
                    live_rsc = lvl._load_rsc()
                    have = {int(c["uid"]) for c in body["changes"]}
                    added = []
                    for c in body["changes"]:
                        if "pos" not in c:
                            continue
                        n = lvl.by_uid(int(c["uid"]))
                        if n.kind != "zone" or live_rsc is None:
                            continue
                        mem = [n.uid]
                        if body.get("set", True):
                            d = [a - b for a, b in zip(c["pos"], n.xyz())]
                            for u in collparts.group_of(lvl, live_rsc, n.uid):
                                if u in have:
                                    if u != n.uid:
                                        mem.append(u)
                                    continue
                                m = lvl.by_uid(u)
                                added.append(dict(
                                    uid=u, via=n.uid,
                                    pos=[b + x for b, x in zip(m.xyz(), d)]))
                                have.add(u)
                                mem.append(u)
                        sets.append((n.uid, mem, [float(v) for v in c["pos"]]))
                    body["changes"] = list(body["changes"]) + added
                except Exception:
                    sets = []
            if not alone:
                body["changes"] = lvl.with_collision(body["changes"])
            group = s.journal.new_group()
            # A level in the mods folder: a model's own collision shell follows by its points (boundmove, on every
            # bundle the level has), not by its node's matrix -- the shipped levels' bound matrices are all identity,
            # and the editor draws a shell from its points, so a matrix move left it drawn behind (2026-11-18)
            shell_moves = []
            if not alone and not body.get("dry") and s._mods_folder_of(body["archive"]):
                keep = []
                for c in body["changes"]:
                    if "via" in c and "pos" in c:
                        bn = lvl.by_uid(int(c["uid"]))
                        if bn.kind == "bound":
                            shell_moves.append((bn.name, [a - b for a, b in zip(c["pos"], bn.xyz())]))
                            continue
                    keep.append(c)
                body["changes"] = keep
                # a model's other collision pieces (bound_x_01p2 ...) move with it too (2026-11-18)
                from . import modeladd as _MA
                bnames = [n.name for n in lvl.nodes if n.kind == "bound"]
                for c in keep:
                    if "pos" not in c:
                        continue
                    zn = lvl.by_uid(int(c["uid"]))
                    if zn.kind != "zone":
                        continue
                    d = [a - b for a, b in zip(c["pos"], zn.xyz())]
                    for pn in _MA.pieces_of(bnames, zn.name):
                        if not any(pn == m for m, _d in shell_moves):
                            shell_moves.append((pn, d))
            edits = lvl.merge(*[
                lvl.move(int(c["uid"]), c["pos"], allow_grow=grow)
                for c in body["changes"] if "pos" in c
            ] + [
                lvl.resize(int(c["uid"]), c["size"]) for c in body["changes"]
                if "size" in c
            ] + [
                lvl.rotate(int(c["uid"]), c["angle"]) for c in body["changes"]
                if "angle" in c
            ])
            label = body.get("label") or "move %d object(s)" % len(body["changes"])
            result = lvl.apply(edits, dry=bool(body.get("dry")),
                               writer=s.writer_for(body["archive"], label,
                                                   group=group, grow=grow),
                               allow_grow=grow)
            if shell_moves and result.get("applied"):
                from . import boundmove as _bm, collcreate as _cc
                st = _cc.folder_store(_data_editor_for(s), body["archive"])
                if st is not None:
                    st.writer = lambda n, d: s.write(body["archive"], n, d, label, group)
                    try:
                        for nname, d in shell_moves:
                            _f, text, span = _cc._locate(st, nname)
                            p_num, x_num = _cc._node_numbers(text, span)
                            for fname, xbox, num in ((st.ps2, False, p_num), (st.xbox, True, x_num)):
                                if not fname or num <= 0:
                                    continue
                                data = st.read(fname)
                                ch = _cc._lib()[2].read_chunks(data)
                                body_b = _bm.translate(ch[num - 1].data, d[0], d[1], d[2])
                                data, _i = _cc._set_chunk(data, num - 1, body_b, xbox)
                                st.write(fname, data)
                        result["shells_moved"] = [n for n, _d in shell_moves]
                        result["reload"] = True     # the bundle was rewritten: the kept Level would be stale
                    except Exception as ex:                 # noqa: BLE001
                        result["collision_note"] = "Its collision was not moved with it: %s" % ex
            if sets:
                result["set"] = [dict(uid=a, count=len(m)) for a, m, _ in sets
                                 if len(m) > 1]
            # the merged shells' follow measures from the unedited disc's level: a level it has not (a new one, in
            # the mods folder) has no merged shells of the game's to follow -- its models' own shells moved above
            try:
                on_vanilla = body["archive"].upper() in {a.upper() for a in s.vanilla.archives()}
            except Exception:                               # noqa: BLE001
                on_vanilla = False
            if result.get("applied") and sets and not body.get("dry") and on_vanilla:
                # The collision welded into the merged shells follows, in the
                # same undo step. Deltas are measured from STOCK (no drift).
                try:
                    stock = Level(s.vanilla, body["archive"], area=body.get("area"))
                    sp = {}
                    for n in stock.nodes:
                        if n.kind == "zone":
                            sp.setdefault(n.name, []).append(n.xyz())
                    moves = []
                    newpos = {int(c["uid"]): c["pos"] for c in body["changes"]
                              if "pos" in c}

                    def _tr(u):
                        q = sp.get(lvl.by_uid(u).name) or []
                        if len(q) != 1 or u not in newpos:
                            return None
                        d = [float(a) - b for a, b in zip(newpos[u], q[0])]
                        return lambda x, y, z, d=d: (x + d[0], y + d[1], z + d[2])
                    for a, mem, _ in sets:
                        for u in mem:
                            if u != a and _tr(u):
                                moves.append(([u], _tr(u)))
                    for a, mem, _ in sets:
                        if _tr(a):
                            moves.append((mem, _tr(a)))
                    cur = s.disc.archive(body["archive"]).read(lvl.rsc_name)
                    nb, finfo = _follow_blob(s, body, lvl, cur, moves)
                    if nb != cur:
                        s.write(body["archive"], lvl.rsc_name, nb, label, group)
                        result["reload"] = True
                    result["collision"] = finfo
                    fnote = _follow_note(finfo)
                    if fnote:
                        result["collision_note"] = fnote
                except Exception as ex:
                    result["collision_note"] = ("Its collision was NOT moved "
                                                "(%s: %s)." % (type(ex).__name__, ex))
            if result.get("applied"):
                s.note("%s: wrote %d change(s) to %d file(s)"
                       % (body["archive"], len(body["changes"]),
                          len(result["written"])))
                # apply() has already reparsed this Level in place; putting it
                # back in the cache spares the reload that follows every edit
                # a full rebuild (measured 1.14 s on TOMB per gizmo drag).
                # (Not when the geometry bundle was just rewritten: the cached
                # Level would hold stale chunk offsets.)
                if not result.get("reload"):
                    s.keep_level(body["archive"], body.get("manifest"),
                                 body.get("area"), lvl)
                if any(c.get("via") is not None for c in body["changes"]):
                    result["reload"] = True
            return self._send(200, result)

        if route == "set_solid":
            # Per-model solid / walk-through (the ONLY collision control).
            lvl = s.level(body["archive"], manifest=body.get("manifest"),
                          area=body.get("area"))
            uid = int(body["uid"])
            if body.get("status"):
                st = dict(lvl.collision_status(uid))
                # Sets + collision welded into the merged shells (collparts).
                try:
                    from . import collparts
                    n0 = lvl.by_uid(uid)
                    rs = lvl._load_rsc()
                    if n0.kind == "zone" and rs is not None \
                            and not body.get("manifest"):
                        g = collparts.group_of(lvl, rs, uid)
                        st["set"] = [lvl.by_uid(u).name for u in g if u != uid]
                        if lvl.links().get(uid) is None:
                            c = collparts.claim(lvl, rs, g)
                            st["merged"] = dict(pieces=c["pieces"], faces=c["faces"])
                            if c["pieces"]:
                                st["note"] = (
                                    "Its collision is welded into the level's shared "
                                    "collision (%d piece(s)). It moves with the model; "
                                    "nothing is left behind." % c["pieces"])
                            else:
                                st["note"] = (
                                    "No collision piece sits wholly inside this model, "
                                    "so moving it moves the picture only.")
                except Exception:
                    pass
                return self._send(200, st)
            try:
                edits = lvl.set_solid(uid, bool(body.get("solid", True)))
            except ValueError as ex:
                return self._send(400, {"error": str(ex)})
            n = lvl.by_uid(uid)
            return self._send(200, lvl.apply(
                edits, dry=bool(body.get("dry")),
                writer=s.writer_for(body["archive"], "%s: %s" % (
                    n.name, "solid" if body.get("solid", True) else "walk-through"))))

        if route == "set_field":
            lvl = s.level(body["archive"], manifest=body.get("manifest"),
                          area=body.get("area"))
            n = lvl.by_uid(int(body["uid"]))
            # `Table` and `Type` name files that must exist on disc, and a
            # typo in either is a crash rather than a visible mistake. They
            # are checked against the archive's own `.cr`/`.tbl` list before
            # anything is spliced. This route's shape is unchanged -- it can
            # only now refuse a value it would previously have written.
            if body["key"] in ("Table", "Type"):
                from . import cast as _cast
                doc = _cast.cast(s.disc, body["archive"])
                resolve = (_cast.resolve_table if body["key"] == "Table"
                           else _cast.resolve_type)
                fixed = resolve(doc, body["value"])
                if fixed is None:
                    return self._send(400, {"error": (
                        "%s is not a %s in %s -- nothing was written"
                        % (body["value"],
                           "behaviour table" if body["key"] == "Table"
                           else "character", body["archive"]))})
                body = dict(body, value=fixed)
            result = lvl.apply(
                lvl.set_field(int(body["uid"]), body["key"], body["value"]),
                dry=bool(body.get("dry")),
                writer=s.writer_for(body["archive"],
                                    "%s: %s = %s" % (n.name, body["key"],
                                                     body["value"])))
            return self._send(200, result)

        if route == "duplicate":
            lvl = s.level(body["archive"], manifest=body.get("manifest"),
                          area=body.get("area"))
            edits, new_name = lvl.duplicate(int(body["uid"]),
                                            body.get("offset", (1.0, 0.0, 1.0)))
            result = lvl.apply(
                edits, dry=bool(body.get("dry")),
                writer=s.writer_for(body["archive"], "create %s" % new_name))
            result["new_name"] = new_name
            if result.get("applied"):
                s.note("%s: duplicated -> %s" % (body["archive"], new_name))
            return self._send(200, result)

        if route == "delete":
            lvl = s.level(body["archive"], manifest=body.get("manifest"),
                          area=body.get("area"))
            n = lvl.by_uid(int(body["uid"]))
            name = n.name
            result = lvl.apply(
                lvl.delete(int(body["uid"])), dry=bool(body.get("dry")),
                writer=s.writer_for(body["archive"], "delete %s" % name))
            if result.get("applied"):
                s.note("%s: deleted %s" % (body["archive"], name))
            return self._send(200, result)

        if route == "delete_many":
            # A box selection deleted as ONE action (2026-11-18). The browser used to send one delete per object,
            # finding the next by NAME after each (names repeat: player1_spawn_1 went twice) and stopping at the
            # first refusal, so a box select left most of what it held behind. Here: every target named up front,
            # deleted from the highest uid down -- uids are positions in the node list, so the ones below a deleted
            # node keep theirs -- one journal group, one Ctrl+Z; a refusal is reported and the rest still go.
            # links: a model's own collision shell (bound_X of zone_X) goes with it.
            lvl = s.level(body["archive"], manifest=body.get("manifest"), area=body.get("area"))
            uids = {int(u) for u in body.get("uids") or []}
            if body.get("links", True):
                lk = lvl.links()
                from . import modeladd as _MA0
                bnodes = {n.name: n.uid for n in lvl.nodes if n.kind == "bound"}
                for u in list(uids):
                    try:
                        zn = lvl.by_uid(u)
                        if zn.kind == "zone" and lk.get(u) is not None:
                            uids.add(lk[u])
                        if zn.kind == "zone":
                            uids |= {bnodes[pn] for pn in _MA0.pieces_of(list(bnodes), zn.name)}
                    except KeyError:
                        pass
            want = {}
            for u in uids:
                try:
                    want[u] = lvl.by_uid(u).name
                except KeyError:
                    pass
            label = body.get("label") or ("delete %d object(s)" % len(want) if len(want) != 1
                                           else "delete %s" % next(iter(want.values())))
            group = s.journal.new_group()
            deleted, failed = [], []
            # a level only the mods folder has: the chunks of the models and shells deleted are emptied too (below),
            # their numbers read now, before the nodes go
            chunks_of = {}
            mstore = None
            if s._mods_folder_of(body["archive"]):
                from . import collcreate as _CC, modeladd as _MA
                mstore = _CC.folder_store(_data_editor_for(s), body["archive"])
                if mstore is not None:
                    for u, nm in want.items():
                        try:
                            k = lvl.by_uid(u).kind
                            if k == "zone":
                                chunks_of[nm] = ("zone", _MA._zone_nums(mstore, nm))
                            elif k == "bound":
                                chunks_of[nm] = ("bound", _MA._bound_nums(mstore, nm))
                        except Exception:                   # noqa: BLE001
                            pass
            for u in sorted(want, reverse=True):
                try:
                    n = lvl.by_uid(u)
                    if n.name != want[u]:
                        raise ValueError("the level changed under it (uid %d is now %s)" % (u, n.name))
                    res = lvl.apply(lvl.delete(u), writer=s.writer_for(body["archive"], label, group=group))
                    if not res.get("applied"):
                        raise ValueError(res.get("error") or "the file would not take it")
                    deleted.append(want[u])
                except Exception as ex:                     # noqa: BLE001
                    failed.append(dict(name=want[u], error="%s" % ex))
            if mstore is not None and deleted and chunks_of:
                # emptied only where no node draws that chunk any more (a placed copy can share its source's)
                try:
                    mstore.writer = lambda n, d: s.write(body["archive"], n, d, label, group)
                    users = _MA.chunk_users(mstore)
                    zones_e, bounds_e = [], []
                    for nm in deleted:
                        kind, nums = chunks_of.get(nm, (None, {}))
                        free = {p: n for p, n in nums.items() if not users.get((kind, p, n))}
                        if not free:
                            continue
                        if kind == "zone":
                            zones_e.append(free)
                        elif kind == "bound":
                            bounds_e.append((free.get("ps2", 0), free.get("xbox", 0)))
                    if zones_e:
                        _MA.empty_model_chunks(mstore, zones_e)
                    if bounds_e:
                        _CC._empty_chunks(mstore, bounds_e)
                    s._drop_level(body["archive"])
                except Exception as ex:                     # noqa: BLE001
                    s.note("%s: the deleted models' chunks were not emptied (%s)" % (body["archive"], ex))
            if deleted:
                s.note("%s: deleted %d object(s): %s" % (body["archive"], len(deleted), ", ".join(deleted[:40])))
            for f in failed:
                s.note("%s: could not delete %s: %s" % (body["archive"], f["name"], f["error"]))
            return self._send(200, dict(applied=bool(deleted), deleted=deleted, failed=failed))

        if route == "delete_surface":
            # A drawn model no object of the level names any more (2027-01-01, the user: "I can't delete the night skybox I
            # added for some reason": its zone was gone, its model still in the bundle -- the game draws it nowhere, the editor
            # did, and Delete knew objects only). Its chunk is emptied as a deleted model's is; one Ctrl+Z.
            from . import collcreate as _CC, modeladd as _MA
            arc, num = body["archive"], int(body["chunk"]) + 1          # (numbers are one-based)
            lvl = s.level(arc, manifest=body.get("manifest"), area=body.get("area"))
            store = _CC.folder_store(_data_editor_for(s), arc) if s._mods_folder_of(arc) else None
            if store is None:
                return self._send(200, dict(applied=False, error="this model is part of the original level and no object "
                                            "places it, so there is nothing to take away"))
            r = lvl._load_rsc()
            if r is None or not 0 < num <= len(r.chunks) or r.chunks[num - 1].tag != "MOD0":
                return self._send(200, dict(applied=False, error="there is no model with that number"))
            plat = "xbox" if str(lvl.rsc_name).lower().endswith(".xrsc") else "ps2"
            if _MA.chunk_users(store).get(("zone", plat, num)):
                return self._send(200, dict(applied=False, error="an object of the level still uses this model: delete that one"))
            label = "delete a loose model"
            group = s.journal.new_group()
            store.writer = lambda n, d: s.write(arc, n, d, label, group)
            _MA.empty_model_chunks(store, [{plat: num}])
            s._drop_level(arc)
            s.note("%s: deleted the loose model %d" % (arc, num - 1))
            return self._send(200, dict(applied=True))

        if route == "env_preset":
            # A whole look, applied across the level's lighting and fog files
            # as ONE undo step. Dry-run everything before writing anything --
            # a preset that fitted one file and overflowed the next would
            # leave the level half-changed.
            from . import props as P
            key = body.get("preset")
            preset = ENV_PRESETS.get(key)
            if not preset:
                return self._send(400, {"error": "no preset %r" % key})
            lvl = s.level(body["archive"], area=body.get("area"))
            stem = (lvl.area or lvl.rsc_name or "").rsplit(".", 1)[0].lower()
            dv = s.disc.archive(lvl.archive)

            targets = []
            for ext, field_edits in preset.items():
                if ext in ("label", "note"):
                    continue
                mine = [e for e in dv if e.ext == ext
                        and e.name.lower().startswith(stem)]
                if ext == "lgt":
                    # Only the world's own lighting; `_cre_` lights actors
                    # and `_shb_` the shadow blob.
                    world = [e for e in mine if "_lvl_" in e.name.lower()]
                    mine = world or mine[:1]
                for e in mine:
                    raw = dv.read(e.name)
                    present = {f.path: f for f in P.parse(raw)}
                    use = {}
                    for k, v in field_edits.items():
                        # Fields live at different depths per file: `.lgt` is
                        # flat, `.fog` nests under a Fog block.
                        hit = next((p for p in present
                                    if p == k or p.endswith("/" + k)), None)
                        if hit:
                            use[hit] = v
                    if use:
                        targets.append((e.name, raw, use))

            if not targets:
                return self._send(404, {"error": "this level has no lighting "
                                                 "or fog files to change"})

            planned = []
            for name, raw, use in targets:
                try:
                    out = P.apply(raw, use)
                except KeyError as ex:
                    return self._send(400, {"error": str(ex)})
                e = dv.find(name)
                if e.compressed:
                    import zlib
                    co = zlib.compressobj(9, 8, -15)
                    stored = len(co.compress(out) + co.flush())
                else:
                    stored = len(out)
                if stored > e.slot:
                    return self._send(200, dict(
                        ok=False, fits=False, file=name,
                        error="%s would need %d bytes of a %d-byte slot"
                              % (name, stored, e.slot)))
                planned.append((name, out, len(use)))

            if body.get("dry"):
                return self._send(200, dict(dry=True, fits=True,
                                            files=[p[0] for p in planned],
                                            fields=sum(p[2] for p in planned)))

            group = s.journal.new_group()
            label = "%s: %s" % (lvl.area or lvl.archive, preset["label"])
            for name, out, _ in planned:
                s.write(lvl.archive, name, out, label, group)
            s.note("%s :: preset '%s' over %d file(s)"
                   % (lvl.archive, preset["label"], len(planned)))
            return self._send(200, dict(ok=True, label=preset["label"],
                                        files=[p[0] for p in planned],
                                        fields=sum(p[2] for p in planned)))

        if route == "geom_shape":
            # What transform is currently on this chunk, measured against
            # vanilla rather than remembered?
            #
            # geom_edit always derives from the stock disc, so the ops it
            # receives are a total. That total used to live only in the
            # browser, where it was lost on reload and went stale on undo --
            # the disc stepped back, the remembered total did not, and the
            # next drag re-applied the move that had just been undone. Reading
            # it back means the tool never has to remember it.
            from . import geomedit
            # This route froze the game for a night. The verts moved but the
            # per-part cull spheres (VIF unpack to VU 0x29, part_offset+12)
            # did not, and the VU microprogram consumes them at runtime --
            # verts-only froze the 185 s run, verts+spheres plays. Every
            # transform below now moves the spheres through the same maths.
            lvl = s.level(body["archive"], area=body.get("area"))
            chunk = int(body["chunk"])
            if s._stockless_folder(body["archive"]):
                # a level only the mods folder has: no unedited copy -- the total since this session first
                # reshaped it (modeladd.reshape keeps that), 2026-11-18
                from . import modeladd as MA
                node = MA.node_for_chunk(lvl, chunk)
                if node is None:
                    return self._send(200, {"shape": None, "why": "no model or collision draws chunk %d" % chunk})
                return self._send(200, {"shape": MA.shape_now(s, body["archive"], lvl, node), "residual": 0.0,
                                        "exact": True, "why": None})
            stock = Level(s.vanilla, body["archive"], area=body.get("area"))
            vr, cr = stock._load_rsc(), lvl._load_rsc()
            if vr is None or cr is None or chunk >= len(vr.chunks):
                return self._send(404, {"error": "no chunk %d" % chunk})
            tag = vr.chunks[chunk].tag
            if tag == "BND0":
                # Collision carries a real vertex list, and every bound op
                # transforms it, so the same fit works. The AABB header is
                # deliberately wider than the vertices, which is exactly why
                # the vertices and not the box are what get measured.
                try:
                    a = geomedit.bound_verts(vr.raw(chunk))
                    b = geomedit.bound_verts(cr.raw(chunk))
                except geomedit.NotEditable as ex:
                    return self._send(200, {"shape": None, "why": str(ex)})
                shape, resid = geomedit.recover(a, b)
                if shape is None:
                    return self._send(200, {"shape": None,
                                            "why": "vertex counts differ"})
                exact = resid <= 1e-3
                return self._send(200, {
                    "shape": shape, "residual": resid, "exact": exact,
                    "why": None if exact else
                           "this bound was reshaped in a way no move/turn/"
                           "scale describes (worst vertex %.3f m out)" % resid})
            if tag != "MOD0":
                return self._send(200, {"shape": None,
                                        "why": "chunk %d is a %s, not geometry"
                                               % (chunk, tag)})
            a, b = vr.model(chunk), cr.model(chunk)
            if not a or not b:
                return self._send(200, {"shape": None,
                                        "why": "chunk will not decode"})
            shape, resid = geomedit.recover(a, b)
            if shape is None:
                return self._send(200, {"shape": None,
                                        "why": "vertex counts differ"})
            # A yaw-and-scale cannot describe an arbitrary reshape (an OBJ
            # import, say). Say so instead of returning a transform that does
            # not actually reproduce the geometry.
            exact = resid <= 1e-3
            return self._send(200, {
                "shape": shape, "residual": resid, "exact": exact,
                "why": None if exact else
                       "this chunk was reshaped in a way no move/turn/scale "
                       "describes (worst vertex is %.3f m out)" % resid})

        if route == "geom_edit":
            # Move, scale or rotate a piece of the world itself -- not an
            # instance node, the actual surface. Positions are floats inside
            # the VIF packet, so this is an in-place patch of the same length
            # and always fits the archive slot.
            #
            # The transform is always applied to the VANILLA geometry, never
            # to whatever is on the working disc. Applying deltas on top of
            # deltas drifts (32-bit float), and it also makes "put it back"
            # impossible; deriving from stock every time means the edit is
            # exact and revertible.
            from . import geomedit
            # This route froze the game for a night. The verts moved but the
            # per-part cull spheres (VIF unpack to VU 0x29, part_offset+12)
            # did not, and the VU microprogram consumes them at runtime --
            # verts-only froze the 185 s run, verts+spheres plays. Every
            # transform below now moves the spheres through the same maths.
            lvl = s.level(body["archive"], area=body.get("area"))
            chunk = int(body["chunk"])
            if s._stockless_folder(body["archive"]):
                # A level only the mods folder has (a new level, a model placed from another level): the unedited
                # disc has none of it ("not on disc"). Rebuilt from its own bundles, PS2 and Xbox, with its
                # collision shell taking the same move/turn/scale -- one Ctrl+Z (modeladd.reshape, 2026-11-18).
                from . import modeladd as MA, collcreate as CC
                node = MA.node_for_chunk(lvl, chunk)
                if node is None:
                    return self._send(404, {"error": "no model or collision draws chunk %d" % chunk})
                pivot = None
                if body.get("about"):
                    off = list(node.xyz()) if node.kind == "zone" else [0.0, 0.0, 0.0]
                    pivot = [float(body["about"][k]) + off[k] for k in range(3)]
                try:
                    r = MA.reshape(s, body["archive"], lvl, [node], body.get("ops") or [],
                                   body.get("label") or "reshape %s" % node.name, pivot=pivot,
                                   collision=not body.get("alone"))
                except (MA.ModelError, CC.CollError, KeyError, IndexError, ValueError) as ex:
                    return self._send(400, {"error": "%s could not be reshaped: %s" % (node.name, ex)})
                if r["changed"]:
                    s.note("%s :: reshaped %s" % (body["archive"], ", ".join(r["moved"])))
                return self._send(200, r)
            stock = Level(s.vanilla, body["archive"], area=body.get("area"))
            vr = stock._load_rsc()
            if vr is None or chunk >= len(vr.chunks):
                return self._send(404, {"error": "no chunk %d" % chunk})
            tag = vr.chunks[chunk].tag

            if tag == "BND0":
                # Collision. Authored much coarser than the art -- Brimstone
                # has 342 visible zones and 16 collision meshes -- so there
                # is no per-building pairing to follow automatically. The
                # bound is moved as its own object.
                #
                # M16. This branch used to call geomedit's bound movers, and
                # they move two of the FOUR places a BND0 records where it
                # is: the triangles and the header AABB. Left behind were the
                # stored centre (+0x20), the distance from the world origin
                # to the farthest AABB corner (+0x3C), and segment B -- a
                # tree of world-space boxes that IS the shell's broadphase
                # index. A shell moved that way has its index still pointing
                # at the old place and nothing at the new one, so it collides
                # in neither, which is exactly what a tester reported as
                # "moving it removes collision".
                #
                # `boundmove` moves all four. The damage the old path did is
                # invisible to every cheap check -- right length, re-parses,
                # draws correctly -- which is why this survived: measured,
                # the old mover breaks three of audit()'s five invariants on
                # 400 of 400 real shells, and the two it does NOT break are
                # the two a naive check would look at.
                from . import boundmove
                import math
                raw = vr.raw(chunk)
                bd = vr.bound(chunk)
                if bd is None:
                    return self._send(400, {
                        "error": "this BND0 is the model-derived form, which "
                                 "needs the .mod format finished first"})
                about = body.get("about") or geomedit.bound_centre(bd)
                out = raw
                try:
                    for step in (body.get("ops") or []):
                        k = step.get("op")
                        if k == "translate":
                            out = boundmove.translate(
                                out, float(step.get("x", 0)),
                                float(step.get("y", 0)),
                                float(step.get("z", 0)))
                        elif k == "scale":
                            out = boundmove.scale(
                                out, float(step.get("x", 1)),
                                float(step.get("y", step.get("x", 1))),
                                float(step.get("z", step.get("x", 1))),
                                about=about)
                        elif k == "rotate_y":
                            out = boundmove.rotate_y(
                                out, math.radians(float(step.get("deg", 0))),
                                about=about)
                        elif k == "tilt":
                            out = boundmove.tilt(out, float(step.get("x", 0)), float(step.get("z", 0)), about=about)
                        else:
                            return self._send(400,
                                              {"error": "unknown op %r" % k})
                except boundmove.NotEditable as ex:
                    # Refused before anything is written, and it says which
                    # shell and why rather than throwing a 500.
                    return self._send(400, {
                        "error": "this collision shell cannot be moved "
                                 "safely: %s" % ex})

                # Ask the shell whether it still agrees with itself about
                # where it is, and refuse rather than write one that does
                # not. Every one of the 2,870 stock shells on the disc passes
                # these, so a False here is this edit's fault and not the
                # disc's. Cheap -- it is a parse and some comparisons -- and
                # it is the only check that can tell a shell that MOVED from
                # one that merely had its triangles moved.
                if out != raw:
                    bad = sorted(k for k, v in boundmove.audit(out).items()
                                 if v is False)
                    if bad:
                        return self._send(500, {
                            "error": "refusing to write: the moved shell no "
                                     "longer agrees with itself about where "
                                     "it is (%s). Nothing was written."
                                     % ", ".join(bad)})
                return _splice_and_write(self, s, body, lvl, chunk, raw, out)

            if tag != "MOD0":
                return self._send(404, {"error": "chunk %d is a %s, which is "
                                                 "not geometry" % (chunk, tag)})
            m = vr.model(chunk)
            if not m:
                return self._send(404, {"error": "chunk %d will not decode"
                                                 % chunk})
            if not geomedit.editable(m):
                return self._send(400, {
                    "error": "this mesh is skinned -- its positions are "
                             "quantised against the VIF ROW register, so it "
                             "cannot be moved by patching floats"})

            raw = vr.raw(chunk)
            about = body.get("about") or geomedit.centre(m)
            parts = vr.parts(chunk)
            out = raw
            mm = m
            for step in (body.get("ops") or []):
                kind = step.get("op")
                if kind == "translate":
                    dx = float(step.get("x", 0))
                    dy = float(step.get("y", 0))
                    dz = float(step.get("z", 0))
                    out = geomedit.translate(out, mm, dx, dy, dz)
                    out = geomedit.move_spheres(
                        out, parts, lambda x, y, z: (x + dx, y + dy, z + dz))
                elif kind == "scale":
                    sx = float(step.get("x", 1))
                    sy = float(step.get("y", step.get("x", 1)))
                    sz = float(step.get("z", step.get("x", 1)))
                    out = geomedit.scale(out, mm, sx, sy, sz, about=about)
                    ax, ay, az = about
                    out = geomedit.move_spheres(
                        out, parts,
                        lambda x, y, z: (ax + (x - ax) * sx,
                                         ay + (y - ay) * sy,
                                         az + (z - az) * sz))
                elif kind == "rotate_y":
                    import math
                    rad = math.radians(float(step.get("deg", 0)))
                    out = geomedit.rotate_y(out, mm, rad, about=about)
                    ax, ay, az = about
                    ca, sa = math.cos(rad), math.sin(rad)
                    out = geomedit.move_spheres(
                        out, parts,
                        lambda x, y, z: (ax + (x - ax) * ca + (z - az) * sa,
                                         y,
                                         az - (x - ax) * sa + (z - az) * ca))
                elif kind == "tilt":
                    from . import turn3
                    rx, rz = float(step.get("x", 0)), float(step.get("z", 0))
                    out = geomedit.tilt(out, mm, rx, rz, about=about)
                    out = geomedit.move_spheres(out, parts, turn3.about(turn3.tilt(rx, rz), about))
                else:
                    return self._send(400, {"error": "unknown op %r" % kind})
                # Each step reads the positions the previous one wrote.
                mm = dict(m, verts=_reread(out, m))

            extra, cnote = _linked_twin_edit(s, lvl, vr, chunk,
                                             body.get("ops") or [], about)
            # One object, several drawn pieces, one welded collision: the
            # pieces inside this model's box take the same transform, and the
            # collision inside the merged shells follows (collparts).
            follow = setinfo = None
            twins = sorted(extra)
            from . import collparts, custcoll, massedit, scene as _scene
            z = custcoll.zone_for_chunk(lvl, chunk)
            if z is not None and collparts.identity_rot(z):
                ta = z.xyz()
                wpivot = [about[i] + ta[i] for i in range(3)]
                members = [z.uid]
                if body.get("set", True):
                    names = []
                    for u in collparts.group_of(lvl, lvl._load_rsc(), z.uid):
                        m = lvl.by_uid(u)
                        mc = _scene.chunk_of(m)
                        if u == z.uid or mc is None or mc == chunk or mc in extra \
                                or not collparts.identity_rot(m):
                            continue
                        tm = m.xyz()
                        try:
                            pl = massedit.plan(vr, [mc], body.get("ops") or [],
                                               about=[wpivot[i] - tm[i] for i in range(3)])
                        except Exception:
                            continue
                        extra[mc] = pl["chunks"][mc]
                        members.append(u)
                        names.append(m.name)
                    if names:
                        setinfo = dict(count=len(names) + 1, also=names)
                follow = [(members, _ops_fn(body.get("ops") or [], wpivot))]
                if not twins:
                    cnote = None        # "no linked collision" is no longer the story
            return _splice_and_write(self, s, body, lvl, chunk, raw, out,
                                     extra=extra, note=cnote, follow=follow,
                                     setinfo=setinfo, twins=twins)

        if route == "mass_edit":
            # M6. The same transform over a SELECTION, about ONE pivot, in ONE
            # write.
            #
            # Deliberately NOT a loop over `geom_edit`. That route's pivot
            # defaults to each mesh's own centre, so calling it N times scales
            # every model about its own middle and leaves the arrangement
            # exactly where it was -- measured at x1.0000 against x2.0000 for
            # the real thing (REQ-015). It would also be N writes and N
            # journal entries, and a mass move that half-applies leaves a
            # level that no single undo restores.
            #
            # Like `geom_edit`, the transform is derived from the VANILLA
            # geometry rather than from whatever is on the working disc, so
            # the ops are a total, the result does not drift through repeated
            # float32 deltas, and "put it back" stays possible.
            from . import massedit
            lvl = s.level(body["archive"], area=body.get("area"))
            chunks = [int(c) for c in (body.get("chunks") or [])]
            if len(chunks) < 2:
                return self._send(400, {
                    "error": "mass_edit is for a selection of 2 or more; use "
                             "geom_edit for a single chunk"})
            if s._stockless_folder(body["archive"]):
                # a level only the mods folder has: every model (and its collision) about one pivot, on every
                # bundle, one Ctrl+Z (modeladd.reshape; the values are a change from now) -- 2026-11-18
                from . import modeladd as MA, collcreate as CC
                nodes = [MA.node_for_chunk(lvl, c) for c in chunks]
                nodes = [n for n in nodes if n is not None]
                try:
                    pivot = [float(v) for v in body["about"]] if body.get("about") else \
                        MA.selection_centre(s, body["archive"], lvl, nodes)
                    sc = [o for o in body.get("ops") or [] if o.get("op") == "scale"]
                    report = dict(models=len(nodes), pivot=pivot,
                                  proportional=all(float(o.get("y", o.get("x", 1))) == float(o.get("x", 1)) ==
                                                   float(o.get("z", o.get("x", 1))) for o in sc),
                                  collision_untouched=[], collision_note=None)
                    if body.get("dry"):
                        return self._send(200, dict(report, dry=True))
                    r = MA.reshape(s, body["archive"], lvl, nodes, body.get("ops") or [],
                                   body.get("label") or "move %d models" % len(nodes), pivot=pivot, total=False,
                                   collision=not body.get("alone"))
                except (MA.ModelError, CC.CollError, KeyError, IndexError, ValueError) as ex:
                    return self._send(400, {"error": str(ex)})
                return self._send(200, dict(report, ok=True, changed=r["changed"],
                                            collision_note=r["collision_note"]))
            stock = Level(s.vanilla, body["archive"], area=body.get("area"))
            vr = stock._load_rsc()
            if vr is None:
                return self._send(404, {"error": "no geometry bundle here"})
            try:
                planned = massedit.plan(vr, chunks, body.get("ops") or [],
                                        about=body.get("about"))
            except massedit.Refused as ex:
                # A refusal names the model it refused, and nothing has been
                # written -- the whole selection is planned before any of it
                # reaches the disc.
                return self._send(400, {"error": str(ex)})
            except (IndexError, KeyError, ValueError) as ex:
                return self._send(400, {"error": "%s: %s"
                                                 % (type(ex).__name__, ex)})

            # Reported on every reply, including the refusals and the dry run.
            # `proportional` is False for a per-axis scale, and the collision
            # note says IN WORDS that the BND0 shells stayed put -- that is
            # M16, not this milestone, and silence about it is the exact shape
            # of bug this lane fears most.
            report = dict(models=planned["models"],
                          pivot=[float(v) for v in planned["pivot"]],
                          proportional=planned["proportional"],
                          collision_untouched=planned["collision_untouched"],
                          collision_note=planned["collision_note"])

            live = lvl._load_rsc()
            if live is None:
                return self._send(404, {
                    "error": "the working disc has no geometry bundle for "
                             "this area"})
            cur = s.disc.archive(body["archive"]).read(lvl.rsc_name)
            try:
                blob = massedit.splice(cur, live, planned)
            except massedit.Refused as ex:
                return self._send(400, dict(report, error=str(ex)))
            # Collision inside the merged shells follows the selection.
            from . import collparts, custcoll
            zs = [custcoll.zone_for_chunk(lvl, c) for c in chunks]
            zs = [z for z in zs if z is not None]
            only_move = all(o.get("op") == "translate" for o in body.get("ops") or [])
            if zs and all(collparts.identity_rot(z) for z in zs) and (
                    only_move or all(max(abs(v) for v in z.xyz()) < 1e-6 for z in zs)):
                blob, finfo = _follow_blob(
                    s, body, lvl, blob,
                    [([z.uid for z in zs],
                      _ops_fn(body.get("ops") or [], planned["pivot"]))])
                report["collision"] = finfo
                fnote = _follow_note(finfo)
                if finfo.get("shells"):
                    report["collision_note"] = fnote
                    report["collision_untouched"] = []
                elif fnote:
                    report["collision_note"] = fnote
                elif report.get("collision_note"):
                    report["collision_note"] = (
                        "No collision pieces sit wholly inside this selection, "
                        "so no collision was moved.")
            if blob == cur:
                return self._send(200, dict(report, ok=True, changed=False,
                                            note="no net change"))
            if body.get("dry"):
                return self._send(200, dict(report, dry=True, bytes=len(blob),
                                            same_size=len(blob) == len(cur)))
            label = body.get("label") or ("move %d models" % planned["models"])
            used, slot = s.write(body["archive"], lvl.rsc_name, blob, label)
            s.note("%s :: mass edit over %d model(s) about one pivot "
                   "(%d/%d bytes)"
                   % (body["archive"], planned["models"], used, slot))
            return self._send(200, dict(report, ok=True, changed=True,
                                        used=used, slot=slot))

        if route == "material_set":
            # Recolour one surface. The material block is a fixed 68 bytes at
            # an offset the part record names, so this cannot change any
            # length and cannot overflow a slot.
            from . import geomedit
            # This route froze the game for a night. The verts moved but the
            # per-part cull spheres (VIF unpack to VU 0x29, part_offset+12)
            # did not, and the VU microprogram consumes them at runtime --
            # verts-only froze the 185 s run, verts+spheres plays. Every
            # transform below now moves the spheres through the same maths.
            lvl = s.level(body["archive"], area=body.get("area"))
            chunk = int(body["chunk"])
            part = int(body.get("part", 0))
            rgba = body.get("colour")
            stock = Level(s.vanilla, body["archive"], area=body.get("area"))
            vr = stock._load_rsc()
            if vr is None or not (0 <= chunk < len(vr.chunks)) \
                    or vr.chunks[chunk].tag != "MOD0":
                return self._send(404, {"error": "chunk %s is not a model"
                                                 % chunk})
            recs = vr.parts(chunk)
            if not recs or not (0 <= part < len(recs)):
                return self._send(404, {"error": "no part %d in chunk %d"
                                                 % (part, chunk)})
            raw = vr.raw(chunk)
            off = recs[part]["material"]
            if rgba is None:
                return self._send(200, dict(
                    chunk=chunk, part=part, offset=off,
                    colour=geomedit.material_colour(raw, off)))
            try:
                out = geomedit.set_material_colour(raw, off, rgba)
            except geomedit.NotEditable as ex:
                return self._send(400, {"error": str(ex)})

            # Every part sharing this offset shares the material, so say so
            # rather than letting the user wonder why a neighbour changed.
            shared = sum(1 for r0 in recs if r0["material"] == off)
            body = dict(body, label=body.get("label") or
                        ("tint chunk %d" % chunk))
            r = _splice_and_write(self, s, body, lvl, chunk, raw, out)
            return r

        if route == "character_import":
            # An edited character part back from Blender. Same contract as
            # level geometry: positions only, matched by index. Positions are
            # re-quantised to the 16-bit codes the format uses, which is
            # exact -- every one of the 2,313,761 skinned vertices on the disc
            # re-encodes to the byte it came from.
            from . import geomedit
            from .rsc import Rsc
            arc, name = body["archive"], body["name"]
            chunk = int(body["chunk"])
            try:
                try:
                    stock_rsc = Rsc(s.vanilla.archive(arc).read(name), name)
                except Exception:                          # noqa: BLE001
                    stock_rsc = Rsc(s.disc.archive(arc).read(name), name)  # an added character
            except Exception as ex:
                return self._send(404, dict(error=str(ex)))
            if not (0 <= chunk < len(stock_rsc.chunks)) \
                    or stock_rsc.chunks[chunk].tag != "MOD0":
                return self._send(404, {"error": "chunk %s is not a model"
                                                 % chunk})
            m = stock_rsc.model(chunk)
            if not m:
                return self._send(404, {"error": "chunk %d will not decode"
                                                 % chunk})
            raw = stock_rsc.raw(chunk)
            try:
                verts = geomedit.from_obj(body.get("obj") or "")
                # Undo the bind pose the export applied. Recomputed here from
                # the same part and the same skeleton rather than read out of
                # the file, because Blender strips comments and anything
                # carried in the header would be gone by now -- the importer
                # would then subtract nothing and quietly move every vertex.
                offs, skel_used = s.part_pose(arc, name, m)
                if offs and len(offs) == len(verts):
                    verts = [(v[0] - o[0], v[1] - o[1], v[2] - o[2])
                             for v, o in zip(verts, offs)]
                    # Safety net for "exported one part, imported another":
                    # bone-local positions live inside a small quantiser range
                    # (about +/-4 m), so anything far outside it means the
                    # subtraction used a different skeleton than the addition.
                    pr = geomedit.precision(m)
                    if pr:
                        lim = pr["range"]
                        far = max((max(abs(c) for c in v) for v in verts),
                                  default=0.0)
                        if far > lim:
                            return self._send(400, {
                                "error":
                                    "after removing the bind pose these "
                                    "vertices sit up to %.1f m from their "
                                    "bone, past the %.1f m this format can "
                                    "store. That usually means the OBJ came "
                                    "from a different part, or was scaled in "
                                    "Blender -- scaling the mesh does not "
                                    "scale the skeleton." % (far, lim)})
                out = geomedit.apply_obj(raw, m, verts)
            except geomedit.NotEditable as ex:
                return self._send(400, {"error": str(ex)})

            moved = sum(1 for a, b in zip(verts, m["verts"])
                        if any(abs(x - y) > 1e-6 for x, y in zip(a, b)))
            # Report saturation honestly: a vertex pushed past the 16-bit
            # range clamps, and silently clamping is how a model comes back
            # subtly wrong.
            reread = Rsc(_swap_chunk(stock_rsc, chunk, out), name).model(chunk)
            drift = max((max(abs(a - b) for a, b in zip(w, g))
                         for w, g in zip(verts, reread["verts"])), default=0.0)
            p = geomedit.precision(m)
            if body.get("dry"):
                return self._send(200, dict(
                    dry=True, vertices=len(verts), moved=moved,
                    worst_error=round(drift, 6),
                    step=round(p["step"], 6) if p else None,
                    saturated=bool(p and drift > p["step"] * 1.5)))

            cur = s.disc.archive(arc).read(name)
            live = Rsc(cur, name)
            c = live.chunks[chunk]
            blob = bytearray(cur)
            blob[c.offset:c.offset + c.size] = out
            used, slot = s.write(arc, name, bytes(blob),
                                 "import %s part %d" % (name, chunk))
            s.note("%s :: %s part %d imported (%d verts moved, %d/%d bytes)"
                   % (arc, name, chunk, moved, used, slot))
            return self._send(200, dict(ok=True, moved=moved,
                                        worst_error=round(drift, 6),
                                        used=used, slot=slot))

        if route == "character_part_offset":
            # A hat or face moved by hand (2026-11-29, the user's: a changed face sat off): every vertex shifted by
            # (dx, dy, dz) metres -- the bind pose is translation only, so a shift of the stored (bone-local)
            # positions is the same shift on the standing figure -- in every copy of the bundle, ONE undo step.
            from . import geomedit
            from .rsc import Rsc as _Rsc, replace_chunk as _replace_chunk, parse_rnt as _parse_rnt
            name = (body.get("name") or "").lower()
            try:
                chunk = int(body["chunk"])
                dx, dy, dz = (float(body.get(k) or 0) for k in ("dx", "dy", "dz"))
            except (KeyError, TypeError, ValueError):
                return self._send(200, dict(ok=False, error_text="Give the part and how far to move it"))
            if max(abs(dx), abs(dy), abs(dz)) > 2.0:
                return self._send(200, dict(ok=False, error_text="Move at most 2 m at a time"))

            def names_of(arc):
                try:
                    return _parse_rnt(s.disc.archive(arc).read(name.rsplit(".", 1)[0] + ".rnt")) or {}
                except Exception:                              # noqa: BLE001
                    return {}
            want = names_of(body.get("archive")).get(chunk)
            outs, worst, notes, synced = {}, 0.0, [], False
            if not (dx or dy or dz) and not (want or "").lower().endswith("_face"):
                return self._send(200, dict(ok=False, error_text="Give a distance to move it"))
            for a in [a for a in s.disc.locate(name) if a] or [body.get("archive")]:
                try:
                    cur = s.disc.archive(a).read(name)
                    idx = {v: k for k, v in names_of(a).items()}.get(want, chunk) if want else chunk
                    R = _Rsc(cur, name)
                    m = R.model(idx)
                    if not m or not geomedit.editable(m):
                        raise ValueError("part %d has no editable vertices" % idx)
                    raw = geomedit.transform(R.raw(idx), m, lambda x, y, z: (x + dx, y + dy, z + dz))
                    out = _replace_chunk(cur, idx, raw, label=name)
                    back = _Rsc(out, name).model(idx)["verts"]
                    if (want or "").lower().endswith("_face"):
                        # the expressions' base positions (MPH0) moved with it: the game animates the face from them,
                        # and left behind the face sprang back as it moved (2026-11-29, the user's in-game test)
                        from .rsc import mph_resync as _mph_resync
                        mp = [c for c in _Rsc(out, name).chunks if c.tag == "MPH0"]
                        if mp:
                            try:
                                out = _replace_chunk(out, mp[0].index, _mph_resync(_Rsc(out, name).raw(mp[0].index), back),
                                                     label=name)
                                synced = True
                            except ValueError as ex:
                                notes.append("%s: its expressions could not follow (%s)" % (a, ex))
                    worst = max([worst] + [max(abs(g[0] - v[0] - dx), abs(g[1] - v[1] - dy), abs(g[2] - v[2] - dz))
                                           for v, g in zip(m["verts"], back)])
                except Exception as ex:                        # noqa: BLE001
                    return self._send(200, dict(ok=False, error_text="%s in %s: %s. Nothing was changed." % (name, a, ex)))
                outs[a] = out
            p = None
            try:
                p = geomedit.precision(_Rsc(next(iter(outs.values())), name).model(idx))
            except Exception:                                  # noqa: BLE001
                pass
            if p and worst > p["step"] * 1.5:
                return self._send(200, dict(ok=False, error_text=(
                    "That moves it past the %.1f m this part can reach from its bone (points would be cut off by %.3f m). "
                    "Nothing was changed." % (p["range"] / 2, worst))))
            group = s.journal.new_group()
            for a, out in outs.items():
                s.write(a, name, out, "%s moved %.3f %.3f %.3f m" % (want or "part %d" % chunk, dx, dy, dz), group)
            s.note("%s :: %s moved (%.3f, %.3f, %.3f) m in %d archive(s)" % (name, want or chunk, dx, dy, dz, len(outs)))
            return self._send(200, dict(ok=True, archives=len(outs), part=want, expressions=synced, notes=notes))

        if route == "character_part_copy":
            # A hat or face of another character (its model, textures and all, exactly as the game draws it) in place
            # of this character's -- in every copy of the bundle on the disc, ONE undo step (2026-11-29: zzt's hat
            # onto another character; an OBJ of another point count cannot replace a hat, a copy can)
            from .rsc import Rsc as _Rsc, add_model as _add_model, parse_rnt as _parse_rnt
            name = (body.get("name") or "").lower()
            src_arc, src_name = body.get("src_archive"), (body.get("src_name") or "").lower()
            try:
                src_chunk, chunk = int(body["src_chunk"]), int(body["chunk"])
            except (KeyError, TypeError, ValueError):
                return self._send(200, dict(ok=False, error_text="Pick the part to copy and the part it replaces"))
            try:
                src = s.disc.archive(src_arc).read(src_name)
            except Exception as ex:                            # noqa: BLE001
                return self._send(200, dict(ok=False, error_text="%s could not be read (%s)" % (src_name, ex)))

            def part_name(arc, bundle, idx):
                try:
                    return (_parse_rnt(s.disc.archive(arc).read(bundle.rsplit(".", 1)[0] + ".rnt")) or {}).get(idx)
                except Exception:                              # noqa: BLE001
                    return None
            want = part_name(body.get("archive"), name, chunk)
            copies = [a for a in s.disc.locate(name) if a] or [body.get("archive")]
            plan, outs = [], {}
            for a in copies:
                try:
                    cur = s.disc.archive(a).read(name)
                    idx = chunk
                    if want:                                   # each copy's own number for that part
                        names = {v: k for k, v in (_parse_rnt(s.disc.archive(a).read(name.rsplit(".", 1)[0] + ".rnt"))
                                                   or {}).items()}
                        idx = names.get(want, chunk)
                    out, rep = _add_model(cur, src, src_chunk, label=name, into=idx)
                    if (want or "").lower().endswith("_face"):
                        # a face's expressions are morph targets (the bundle's MPH0) addressed to ITS vertices: the
                        # source's come along in place of this bundle's (2026-11-29: srd's face on mrd scrambled once
                        # it moved -- mrd's morphs drove srd's mesh; every face bundle on the disc has both or neither)
                        sm = [c for c in _Rsc(src, src_name).chunks if c.tag == "MPH0"]
                        tm = [c for c in _Rsc(out, name).chunks if c.tag == "MPH0"]
                        if len(sm) != 1 or len(tm) != 1:
                            raise ValueError("a face needs its morph targets (MPH0) on both sides: %s has %d, %s has %d"
                                             % (src_name, len(sm), name, len(tm)))
                        from .rsc import replace_chunk as _replace_chunk
                        out = _replace_chunk(out, tm[0].index, _Rsc(src, src_name).raw(sm[0].index), label=name)
                        rep["morphs"] = True
                    # the replaced part's own added textures, now used by nothing, out of the file (2026-12-08: each
                    # hat tried left its texture behind -- PS2 video memory); .rnt-named textures are always kept
                    from .rsc import drop_unused_textures as _drop_unused
                    named = None
                    for ext in ((".xrnt", ".rnt") if name.endswith(".xrsc") else (".rnt",)):
                        try:
                            named = (_parse_rnt(s.disc.archive(a).read(name.rsplit(".", 1)[0] + ext)) or {}).keys()
                            break
                        except Exception:                      # noqa: BLE001
                            pass
                    if named is not None:                      # no manifest to check names against: leave it all
                        out, drep = _drop_unused(out, named, label=name)
                        rep["dropped"] = drep.get("textures", 0)
                        rep["freed"] = drep.get("freed", 0)
                except Exception as ex:                        # noqa: BLE001
                    return self._send(200, dict(ok=False, error_text="%s in %s: %s. Nothing was changed." % (name, a, ex)))
                fit = s.disc.archive(a).would_fit(name, out)
                plan.append(dict(archive=a, stored=fit["stored"], slot=fit["slot"], fits=fit["fits"]))
                outs[a] = out
            if body.get("dry"):
                return self._send(200, dict(ok=True, dry=True, copies=plan, part=want,
                                            rebuilds=sum(1 for p in plan if not p["fits"]),
                                            textures=len(rep.get("textures") or [])))
            group = s.journal.new_group()
            for a, out in outs.items():
                s.write(a, name, out, "%s from %s" % (want or "part %d" % chunk, src_name), group)
            s.note("%s :: %s replaced by %s's chunk %d in %d archive(s)" % (name, want or chunk, src_name, src_chunk,
                                                                             len(outs)))
            return self._send(200, dict(ok=True, copies=plan, part=want, rebuilds=sum(1 for p in plan if not p["fits"]),
                                        dropped=rep.get("dropped", 0), freed=rep.get("freed", 0)))

        if route == "character_model_import":
            # EXPERIMENTAL: an OBJ with ANY vertex count replaces a character
            # part; skinning is copied from the nearest original vertex. See
            # skinwrite.py for what is proven and what is not (one
            # in-game boot of a custom character, 2026-11-12).
            from . import skinwrite
            arc, name = body.get("archive"), body.get("name")
            try:
                chunk = int(body["chunk"])
            except (KeyError, TypeError, ValueError):
                return self._send(400, {"error": "Pick a character part first."})
            if not (body.get("obj") or "").strip():
                return self._send(400, {"error": "That file is empty. Export "
                                        "the mesh as .obj from Blender and "
                                        "choose that file."})
            bw = s.skel_world(arc, name or "")
            if not bw:
                return self._send(400, {"error": "No skeleton was found for "
                                        "this character, so a new mesh cannot "
                                        "be attached to its bones. Nothing "
                                        "was changed."})
            try:
                cur = s.disc.archive(arc).read(name)
                out, rep = skinwrite.import_obj(cur, chunk, body["obj"], bw,
                                                label=name)
            except skinwrite.SkinError as ex:
                if "not a rigged" in str(ex):
                    return self._send(400, {"error": "A hat (or another part fixed to one bone) can only be reshaped "
                                            "from an OBJ (the same points moved), not replaced by a different mesh. "
                                            "To put another character's hat on, use its ⇄ change button; a new "
                                            "hat of your own comes in with the whole character as an .rsc (the "
                                            "Blender add-on). Nothing was changed."})
                return self._send(400, {"error": str(ex).rstrip(". ")
                                        + ". Nothing was changed."})
            except Exception as ex:                    # noqa: BLE001
                return self._send(400, {"error": "Import failed: %s. Nothing "
                                        "was changed." % ex})
            fit = s.disc.archive(arc).would_fit(name, out)
            rep["stored"], rep["slot"] = fit["stored"], fit["slot"]
            rep["rebuild"] = not fit["fits"] and s.rebuild_on_overflow
            rep["fits"], rep["headroom"] = fit["fits"] or rep["rebuild"], fit["headroom"]
            if body.get("dry"):
                return self._send(200, dict(rep, dry=True))
            if not rep["fits"]:
                return self._send(400, {
                    "error": "Too big: this model needs %d bytes but the "
                             "original only had room for %d (%d too many). "
                             "Nothing was changed. Reduce the triangle count "
                             "(Blender: Decimate) and import again."
                             % (fit["stored"], fit["slot"],
                                fit["stored"] - fit["slot"])})
            used, slot = s.write(arc, name, out,
                                 "custom character mesh %s part %d" % (name, chunk))
            s.note("%s :: %s part %d custom character mesh (%d tris, %d/%d "
                   "bytes) EXPERIMENTAL" % (arc, name, chunk,
                                            rep["triangles"], used, slot))
            return self._send(200, dict(
                rep, ok=True, used=used, slot=slot,
                message="Done: part %d now has your mesh (%d triangles, %d of "
                        "%d bytes used). Skinning was copied from the nearest "
                        "original vertices. EXPERIMENTAL: shown drawing and "
                        "animating in PCSX2 on one character so far." % (chunk, rep["triangles"], used, slot),
                next="Next: press Boot test and look at the character. "
                     "Ctrl+Z undoes this."))

        if route == "geom_import":
            # An OBJ back from Blender. Positions only, matched by index --
            # see geomedit.apply_obj for why that is the whole contract.
            from . import geomedit
            # This route froze the game for a night. The verts moved but the
            # per-part cull spheres (VIF unpack to VU 0x29, part_offset+12)
            # did not, and the VU microprogram consumes them at runtime --
            # verts-only froze the 185 s run, verts+spheres plays. Every
            # transform below now moves the spheres through the same maths.
            lvl = s.level(body["archive"], area=body.get("area"))
            chunk = int(body["chunk"])
            stock = Level(s.vanilla, body["archive"], area=body.get("area"))
            vr = stock._load_rsc()
            if vr is None or not (0 <= chunk < len(vr.chunks)) \
                    or vr.chunks[chunk].tag != "MOD0":
                return self._send(404, {"error": "chunk %s is not a model"
                                                 % chunk})
            m = vr.model(chunk)
            if not m:
                return self._send(404, {"error": "chunk %d will not decode"
                                                 % chunk})
            try:
                verts = geomedit.from_obj(body.get("obj") or "")
                out = geomedit.apply_obj(vr.raw(chunk), m, verts)
            except geomedit.NotEditable as ex:
                return self._send(400, {"error": str(ex)})

            moved = sum(1 for a, b in zip(verts, m["verts"])
                        if any(abs(x - y) > 1e-6 for x, y in zip(a, b)))
            if body.get("dry"):
                return self._send(200, dict(dry=True, vertices=len(verts),
                                            moved=moved))
            r = _splice_and_write(self, s, body, lvl, chunk,
                                  vr.raw(chunk), out)
            return r

        if route == "model_import":
            # A CUSTOM MODEL: an OBJ with any number of vertices replaces a
            # level model. geom_import above cannot (it matches vertices by
            # index); this writes a fresh VIF display list -- see levelvif.py
            # for what is proven about it and what only the console can prove.
            #
            # Built on the CURRENT working-disc bundle, so earlier edits stay.
            # The slot is fixed: a level archive has ~2 KB of free space in
            # total, so the answer to "will it fit" is part of the reply.
            from . import levelvif
            from .dave import SlotOverflow
            lvl = s.level(body["archive"], area=body.get("area"))
            try:
                chunk = int(body["chunk"])
            except (KeyError, TypeError, ValueError):
                return self._send(400, {"error": "Pick a model first, then "
                                                 "import."})
            if lvl.rsc_name is None:
                lvl._load_rsc()            # name is resolved lazily
            if not (body.get("obj") or "").strip():
                return self._send(400, {"error": "That file is empty. Export "
                                        "the model as .obj from Blender and "
                                        "choose that file."})
            cur = s.disc.archive(body["archive"]).read(lvl.rsc_name)
            tex = {k: int(v) for k, v in (body.get("textures") or {}).items()}
            try:
                out, rep = levelvif.import_obj(
                    cur, chunk, body.get("obj") or "", resource_for=tex,
                    label=lvl.rsc_name)
            except (levelvif.MeshError, ValueError) as ex:
                return self._send(400, {"error": levelvif.friendly(ex)})
            except Exception as ex:                    # noqa: BLE001
                return self._send(400, {"error": levelvif.friendly(ex)})
            fit = s.disc.archive(body["archive"]).would_fit(lvl.rsc_name, out)
            rep["stored"], rep["slot"] = fit["stored"], fit["slot"]
            rep["fits"], rep["headroom"] = fit["fits"], fit["headroom"]
            # Bigger than its old space: queued for the archive's rebuild on the
            # next Play (Rebuild and play), as every other edit with no room.
            grow_ok = bool(s.rebuild_on_overflow)
            # Model + collision are ONE thing: a matching solid box is made
            # for the new model (new bound_ chunk + node, or the existing
            # twin's chunk refitted). Whether the console honours it is
            # proven only by ingame-proof/collision_*.png; the note says so.
            cplan = None
            rep["collision"] = "off"
            if body.get("collision", True):
                from . import custcoll
                try:
                    cplan = custcoll.plan(lvl, out, chunk, body.get("obj") or "")
                except Exception as ex:                # noqa: BLE001
                    cplan = dict(ok=False, why="Collision could not be "
                                 "generated: %s" % ex)
                if cplan["ok"]:
                    cfit = s.disc.archive(body["archive"]).would_fit(
                        lvl.rsc_name, cplan["bundle"])
                    if cfit["fits"] or grow_ok:
                        out = cplan["bundle"]
                        fit = cfit
                        rep["stored"], rep["slot"] = fit["stored"], fit["slot"]
                        rep["fits"], rep["headroom"] = cfit["fits"], fit["headroom"]
                    else:
                        cplan = dict(ok=False, why="No room for the collision "
                                     "chunk: the level file is %d byte(s) too "
                                     "small for model + collision. The model "
                                     "alone fits, so it is imported WITHOUT "
                                     "collision (walk-through)."
                                     % (cfit["stored"] - cfit["slot"]))
                rep["collision"] = cplan["mode"] if cplan["ok"] else "none"
                rep["collision_note"] = (cplan["note"] if cplan["ok"]
                                         else cplan["why"])
            rep["note"] = (rep.get("collision_note")
                           or "Collision is NOT changed: the old shell still "
                              "blocks you and new walls are not solid.") + (
                " Whether the console honours it is untested until a boot "
                "test shows it.")
            rep["rebuild"] = not fit["fits"] and grow_ok
            if rep["rebuild"]:
                rep["fits"] = True
                rep["note"] += (" It is bigger than the original's space (%d of %d bytes): %s is rebuilt to make room "
                                "on the next Rebuild and play." % (fit["stored"], fit["slot"], body["archive"]))
            if body.get("dry"):
                return self._send(200, dict(rep, dry=True))
            if not fit["fits"] and not grow_ok:
                return self._send(400, {
                    "error": "Too big: this model needs %d bytes but the "
                             "original only had room for %d (%d too many). "
                             "Nothing was changed. Reduce the triangle count "
                             "(Blender: Decimate modifier) and import again."
                             % (fit["stored"], fit["slot"],
                                fit["stored"] - fit["slot"])})
            label = "custom model %s" % (body.get("label") or ("chunk %d" % chunk))
            group = s.journal.new_group()
            try:
                used, slot = s.write(body["archive"], lvl.rsc_name, out, label,
                                     group)
                if cplan and cplan["ok"] and cplan["edits"]:
                    res = lvl.apply(cplan["edits"],
                                    writer=s.writer_for(body["archive"], label,
                                                        group))
                    if not res.get("applied"):
                        # Cannot happen after the dry-run in plan(); if it
                        # does, undo the model write rather than half-apply.
                        s.journal.undo(s._raw_write)
                        return self._send(400, {"error": "The collision node "
                            "did not fit its file, so nothing was changed."})
            except SlotOverflow as ex:
                return self._send(400, {"error": str(ex)})
            s.note("%s :: custom model in chunk %d (%d verts, %d tris, "
                   "%d/%d bytes)" % (body["archive"], chunk,
                                     rep["vertices"], rep["triangles"],
                                     used, slot))
            return self._send(200, dict(
                rep, ok=True, changed=True, used=used, slot=slot,
                message="Done: model %d now has your shape (%d triangles, "
                        "%d of %d bytes used). %s"
                        % (chunk, rep["triangles"], used, slot,
                           rep.get("collision_note") or "Collision is unchanged."),
                next="Next: press Boot test in the top bar (or run RDR_MODDED.iso "
                     "in PCSX2) to see it. Ctrl+Z undoes this."))

        if route == "model_add":
            # A custom model into the level where the user clicked (modeladd.py): an .obj / .glb read by the page
            # into a plain mesh, or a game model (.rsc .xrsc .mod .xmod) read here; on every bundle the level has.
            import base64 as _b64
            from . import collcreate as CC, modeladd as MA
            arc = body["archive"]
            try:
                if body.get("mesh"):
                    tris, mats, texs = MA.from_mesh(body["mesh"])
                else:
                    nat = body.get("native") or {}
                    tris, mats, texs = MA.from_native(nat.get("filename") or "", _b64.b64decode(nat.get("data") or ""))
                from . import movingpart as MP
                motion = MP.clean_motion(body.get("motion"))
                at = ([float(v) for v in body.get("pos") or (0, 0, 0)], float(body.get("turn") or 0),
                      float(body.get("scale") or 1), bool(body.get("keep_place")))
                if motion and motion["kind"] == "clip" and motion.get("matrices"):
                    # the file's own animation moves with the model into the level (2026-12-17)
                    motion["world"] = MP.clip_to_world(motion.pop("matrices"), MA.place_matrix(tris, *at))
                tris = MA.place(tris, *at)
                r = MA.add_to_level(s, arc, tris, mats, texs, body.get("name") or "custom",
                                    bool(body.get("collision", True)), body.get("manifest"), body.get("area"),
                                    motion=motion)
            except (MA.ModelError, CC.CollError, KeyError, ValueError, TypeError) as ex:
                return self._send(200, dict(ok=False, error_text=str(ex)))
            except Exception as ex:                                     # noqa: BLE001
                if type(ex).__name__ != "MotionError":
                    raise
                return self._send(200, dict(ok=False, error_text=str(ex)))
            s.note("%s: model %s added (%d triangles)%s" % (arc, r["name"], r["triangles"],
                                                            (", " + r["motion"]) if r.get("motion") else ""))
            return self._send(200, dict(ok=True, **r))

        if route == "model_skybox":
            # a model made the level's sky (it follows the player) or back: its zone renamed (modeladd.set_skybox)
            from . import collcreate as CC, modeladd as MA
            arc = body["archive"]
            try:
                lvl = s.level(arc, manifest=body.get("manifest"), area=body.get("area"))
                r = MA.set_skybox(s, arc, lvl, str(body.get("zone") or ""), bool(body.get("on")))
            except (MA.ModelError, CC.CollError, KeyError, ValueError, TypeError) as ex:
                return self._send(200, dict(ok=False, error_text=str(ex)))
            return self._send(200, dict(ok=True, **r))

        if route == "model_motion":
            # A moving part's motion changed (movingpart.py): its animation chunk (SAN0, right after its model)
            # written again on every bundle the level has -- a stock one too (Ranch's windmill faster). The pivot and
            # the skeleton stay. One Ctrl+Z.
            from . import movingpart as MP
            arc = body["archive"]
            try:
                motion = MP.clean_motion(body.get("motion"))
                if motion is None:
                    raise MP.MotionError("pick a motion: spin, swing or slide")
                r = MP.set_motion(s, arc, body.get("zone") or "", motion, body.get("manifest"), body.get("area"))
            except (MP.MotionError, KeyError, ValueError, TypeError) as ex:
                return self._send(200, dict(ok=False, error_text=str(ex)))
            s.note("%s: %s now %s" % (arc, r["zone"], r["motion"]))
            return self._send(200, dict(ok=True, **r))

        if route == "coll_autogen":
            # Collision generated from the level's models (collauto.py), as new shells bound_auto_NN: a start to edit.
            # replace: the earlier generated ones (bound_auto_*) taken out first. One undo step on a mods folder level
            # only it has, or a disc level.
            import re as _re
            from . import collauto as CA, collcreate as CC
            arc = body["archive"]
            lvl = s.level(arc, manifest=body.get("manifest"), area=body.get("area"))
            try:
                cell = max(0.05, min(5.0, float(body.get("cell") or 0.3)))
                tile = max(10.0, min(200.0, float(body.get("tile") or 40.0)))
            except (TypeError, ValueError):
                cell, tile = 0.3, 40.0
            replace_auto = body.get("replace", True)
            tris = CA.level_triangles(lvl, skip_existing=body.get("skip_existing", True),
                                      # a level of the mods folder draws only what its zone nodes name: a chunk none
                                      # names is a deleted model's (the stock levels draw some surfaces no node names)
                                      unclaimed=not s._mods_folder_of(arc),
                                      ignore=(lambda nm: bool(_re.match(r"bound_auto_\d+$", nm))) if replace_auto
                                      else (lambda nm: False))
            skipped = getattr(lvl, "_autogen_skipped", 0)
            if not tris:
                return self._send(200, dict(ok=False, error_text=(
                    "Every model here has collision already (%d skipped): nothing to generate" % skipped) if skipped
                    else "This level has no models to make collision from"))
            simple_note = ""
            if body.get("simple", True):   # props as boxes, flat pieces as slabs (2026-12-25)
                try:
                    box_max = max(0.0, min(50.0, float(body.get("box_max") if body.get("box_max") is not None else 6.0)))
                except (TypeError, ValueError):
                    box_max = 6.0
                smooth = bool(body.get("smooth", True))   # (smooth outlines, stairs as ramps: 2026-12-25)
                st_ = (CA.smooth_triangles(lvl, box_max=box_max, ramps=bool(body.get("ramps", True))) if smooth
                       else CA.simple_triangles(lvl, box_max=box_max))
                if st_:
                    tris = st_
                    b_, sl_, k_ = getattr(lvl, "_autogen_simple", (0, 0, 0))
                    simple_note = "%d model(s) as boxes, %d as slabs, %d with their own faces" % (b_, sl_, k_)
                    if smooth:
                        n_, m_, r_ = getattr(lvl, "_autogen_smooth", (0, 0, 0))
                        simple_note += "; %d small model(s) merged into %d smooth outline(s), %d stair(s) as ramps" % (n_, m_, r_)
                        cell = min(cell, 0.05)   # (welding only: the rounded corners kept)
            verts, faces = CA.simplify(tris, cell)
            parts = CA.shells(verts, faces, tile)
            store = CC.folder_store(_data_editor_for(s), arc)
            grp = s.journal.new_group()
            if store is not None and s._mods_folder_of(arc):
                store.writer = lambda n, d: s.write(arc, n, d, "auto collision", grp)
            if store is None:
                lvl._load_rsc()
                if not lvl.rsc_name:
                    return self._send(200, dict(ok=False, error_text="This part of the level has no model bundle"))
                store = CC.DiscStore(s, arc, lvl, "auto collision")
                store.group = grp
            removed = 0
            try:
                if body.get("replace", True):
                    old = set()
                    for f in store.bnds:
                        old |= set(_re.findall(r"node\s+(bound_auto_\d+)\s*\{", store.read(f).decode("latin-1")))
                    removed = CC.remove_many(store, sorted(old))
                names = CC.add_many(store, parts, "auto", True)
            except CC.CollError as ex:
                return self._send(200, dict(ok=False, error_text=str(ex)))
            if store.kind == "folder" and store.writer is None:
                CC.remember(store)
            s._drop_level(arc)
            s.note("%s: auto collision, %d shells (%d faces from %d model triangles)" % (arc, len(names), len(faces),
                                                                                        len(tris)))
            return self._send(200, dict(ok=True, shells=len(names), faces=len(faces), source=len(tris), removed=removed,
                                        simple=simple_note,
                                        where="journal" if (store.kind == "disc" or store.writer) else "folder"))

        if route == "navpath_generate":
            # AI nav paths over the level's walkable ground (navgen.py), into its path .lnes: the nav paths there
            # replaced (replace) or added beside them. One undo step.
            from . import navgen
            import time as _time
            arc = body["archive"]
            lvl = s.level(arc, manifest=body.get("manifest"), area=body.get("area"))
            g = lvl.geometry()
            tris = []
            for m in g.get("meshes", []):
                if re.match(r"(?i)^bound_sky", str(m.get("name") or "")):
                    continue                    # (a sky dome's collision is no ground: a whole network went on it)
                P, I = m["positions"], m["indices"]
                vs = [tuple(P[k:k + 3]) for k in range(0, len(P), 3)]
                tris += [(vs[I[k]], vs[I[k + 1]], vs[I[k + 2]]) for k in range(0, len(I), 3)]
            if not tris:
                return self._send(200, dict(ok=False, error_text="This level has no collision to find its ground from"))
            lnes = sorted({n.source for n in lvl.nodes if n.kind == "line"})
            target = next((f for f in lnes if any(n.source == f and "navpath" in n.name.lower()
                                                  for n in lvl.nodes)), None)
            target = target or next((f for f in (e.name for e in lvl.dave) if f.lower().endswith("_path.lnes")), None)
            if not target:
                return self._send(200, dict(ok=False, error_text="This level has no path file (lvl_<name>_path.lnes) "
                                                                 "to write nav paths into"))
            t0 = _time.time()
            try:
                spacing = max(1.0, min(20.0, float(body.get("spacing") or 10.0)))
            except (TypeError, ValueError):
                spacing = 10.0
            cliffs = None
            if body.get("avoid_cliffs"):
                try:
                    cliffs = max(5.0, min(60.0, float(body.get("max_angle") or 35.0)))
                except (TypeError, ValueError):
                    cliffs = 35.0
            lines = navgen.generate(tris, spacing=spacing, cliffs=cliffs)
            if not lines:
                return self._send(200, dict(ok=False, error_text="No walkable ground found in the collision"))
            text = lvl._read(target).decode("latin-1")
            new, removed, added = navgen.rewrite_paths(text, lines, replace=bool(body.get("replace", True)))
            grp = s.journal.new_group()
            s.write(arc, target, new.encode("latin-1"), "generate AI nav paths", grp)
            # the AI's graph (lvl_<x>_nav.rsc, NTG0) is the path file compiled: made again with it, the Xbox copy too
            # when the level has one. A graph kept from the template froze the game as the AI started (2026-11-18)
            nav_name = re.sub(r"_path\.lnes$", "_nav.rsc", target, flags=re.I)
            try:
                nav = navgen.build_nav(new)
                have = {e.name.lower() for e in lvl.dave}
                folder = s._mods_folder_of(arc)
                if folder:
                    have |= {f.lower() for f in os.listdir(folder)}
                if nav_name.lower() in have:
                    s.write(arc, nav_name, nav, "generate AI nav paths", grp)
                xname = nav_name[:-4] + ".xrsc"
                if folder and xname.lower() in have:
                    s.write(arc, xname, navgen.xbox_nav(nav), "generate AI nav paths", grp)
            except Exception as ex:                         # noqa: BLE001
                s.note("%s: the AI nav graph was not made again (%s); the build makes it" % (arc, ex))
            pts = sum(len(x) for x in lines)
            s.note("%s: %d AI nav paths generated (%d points) in %s" % (arc, added, pts, target))
            return self._send(200, dict(ok=True, file=target, added=added, removed=removed, points=pts,
                                        spacing=round(getattr(navgen.generate, "spacing_used", spacing), 1),
                                        seconds=round(_time.time() - t0, 1)))

        if route == "mp_sync":
            # the "Edit both Multiplayer level variants" box (web: Collision editor panel)
            if "on" in body:
                s.sync_mp = bool(body["on"])
            arc = body.get("archive") or ""
            pm = s._mp_partner(arc, "x") if arc else None
            return self._send(200, dict(ok=True, on=s.sync_mp, partner=pm[0] if pm else None))

        if route == "door_make_working":
            # Sub Area Links: a .sub door made to work in game -- prompt + Square (doorwork.py, 2026-12-10)
            from . import doorwork as DW
            try:
                return self._send(200, DW.make_working(s, body["archive"], body.get("id"), body.get("name") or None))
            except (DW.DoorError, KeyError, ValueError) as ex:
                return self._send(200, dict(ok=False, error_text=str(ex)))

        if route == "pup_scene_import":
            # A whole cutscene back from Blender (.glb, glbscene.py): the parts that changed, kept with the cutscene edits
            import base64 as _b64
            import numpy as _np
            from . import glbscene as GB
            from . import pupshow as PS
            from . import realtime as RT
            from . import skeleton as SK
            show = body.get("show", "")
            de = _data_editor_for(s)
            st = RT.state(de)
            edit = st["edits"].get(show) or {}
            try:
                pup, _text, data, _codes, _left = _show_files(s, show, edit)
                tracks = PS.parse_pup(pup)
                data = RT.edited_motion(tracks, data, edit)[PS.HEADER:]
                per = sum(c for _n, c in tracks)
                motion = _np.frombuffer(data, "<f4", len(data) // 4 // per * per).reshape(-1, per)
                rows, skels, off = [], {}, 0
                given = {t["name"]: t for t in body.get("tracks") or []}
                for n, c in tracks:
                    g = given.get(n) or {}
                    rows.append(dict(name=n, floats=c, offset=off, kind=g.get("kind"), of=g.get("of")))
                    if g.get("kind") == "character" and g.get("code"):
                        _v, _d, bones, _r = SK.parse(s.disc.read(PS.TRACK_ARCHIVE, g["code"] + ".skel"))
                        at = {x.name: i for i, x in enumerate(bones)}
                        skels[n] = [(x.name, at[x.parent] if x.parent in at else -1, tuple(x.offset or (0, 0, 0))) for x in bones]
                    off += c
                got, notes = GB.changes(_b64.b64decode(body["glb"]), rows, motion, skels)
            except Exception as ex:                        # noqa: BLE001
                return self._send(400, {"error": str(ex)})
            out = dict(ok=True, show=show, changed=[n for n, _v in got], notes=notes, written=False)
            if body.get("dry") or not got:
                return self._send(200, out)
            mine = st["edits"].setdefault(show, {})
            for n, rows_ in got:
                mine.setdefault("tracks", {})[n] = RT.keep_track(de, show, n, rows_.tobytes())
            names = {n for n, _v in got}                   # what was moved here before is in the new motion
            mine["moves"] = [m for m in mine.get("moves") or [] if m.get("track") not in names]
            RT.save_state(de, st)
            return self._send(200, dict(out, written=True))

        if route == "pup_import":
            # A cutscene's part edited in Blender: the .bvh back as that track (kept with the cutscene edits)
            from . import animraw as RA
            from . import bvh as BVH
            from . import pupshow as PS
            from . import realtime as RT
            from . import skeleton as SK
            try:
                track, show, count, frames, _fps, flat, own = _pup_clip(s, body["name"])
                if "facial" in track.lower():
                    raise ValueError("A face has no bones to bring back from Blender.")
                bones = None
                if body.get("skeleton"):
                    _v, _d, bones, _r = SK.parse(s.disc.read(PS.TRACK_ARCHIVE, body["skeleton"]))
                new, rep = BVH.bvh_to_anim(PS.raw_anim(count, frames, flat), body["bvh"], bones=bones, euler=None,
                                           tolerance=BVH.DCC_TOLERANCE, rounding="nearest", allow_reshape=True,
                                           reshape_threshold=0)
                got = RA.parse(new)
            except Exception as ex:                        # noqa: BLE001
                return self._send(400, {"error": str(ex)})
            rows = [list(got.at_key(min(k, got.keys - 1))) for k in range(frames)]
            changed = sum(abs(v - w) > 1e-5 for r, k in zip(rows, range(frames)) for v, w in zip(r, flat[k * count:]))
            out = dict(ok=True, name=body["name"], changed_samples=changed, total_samples=count * frames, frames=frames,
                       given=got.keys, report={k: v for k, v in rep.items() if isinstance(v, (int, float, str, bool, list))})
            if body.get("dry") or not changed:
                return self._send(200, dict(out, written=False))
            import array as _array
            vals = _array.array("f")
            for r in rows:                                 # back to the show's own: a root at its place in the level
                vals.extend([r[0] + own[0], r[1] + own[1], r[2] + own[2]] + r[3:])
            de = _data_editor_for(s)
            path = RT.keep_track(de, show, track, vals.tobytes())
            st = RT.state(de)
            st["edits"].setdefault(show, {}).setdefault("tracks", {})[track] = path
            RT.save_state(de, st)
            return self._send(200, dict(out, written=True))

        if route == "cutscenes_set":
            # {on: [movies]} and / or {show, moves, shots, add_shots}: kept in cutscenes.json, put in by Build (Xbox)
            from . import realtime as RT
            de = _data_editor_for(s)
            st = RT.state(de)
            if "on" in body:
                st["on"] = [m for m in RT.MOVIES if m in set(body["on"])]
            if "proto" in body:
                from . import protoset as PT
                path = (body["proto"] or "").strip().strip('"')
                if path and not PT.looks_right(path):
                    path = os.path.join(path, "SWAT.ZIP") if PT.looks_right(os.path.join(path, "SWAT.ZIP")) else ""
                    if not path:
                        return self._send(200, dict(ok=False, error_text="That is not the prototype's SWAT.ZIP."))
                st["proto"] = path
            if body.get("show"):
                e = st["edits"].setdefault(body["show"], {})
                for k in ("moves", "shots", "cuts", "cast", "models", "added", "removed", "sound", "replaces", "dissolves"):
                    if k in body:
                        e[k] = body[k]
                if "new" in body and body["new"]:
                    e["new"] = dict(e.get("new") or {}, **body["new"])
                    if "start" not in e["new"]:
                        e["new"]["start"] = _level_start(s, e["new"].get("level") or "")
                if body.get("delete") and e.get("new"):
                    e.clear()
                for t in body.get("put_back") or []:       # replaced tracks given back; "*": all of them
                    e["tracks"] = {} if t == "*" else {n: f for n, f in (e.get("tracks") or {}).items() if n != t}
                for shot, track, shown in body.get("add_shots") or []:
                    e["shots"] = [x for x in e.get("shots") or [] if x[:2] != [shot, track]] + [[shot, track, shown]]
                if not any(e.get(k) for k in ("moves", "shots", "cuts", "tracks", "cast", "models", "added", "removed", "sound",
                                              "replaces", "new", "dissolves")):
                    st["edits"].pop(body["show"])
            RT.save_state(de, st)
            return self._send(200, dict(ok=True, on=st["on"]))

        if route == "level_exit_add":
            # a level exit: "Press [] to <text>" there, Square ends the level (doorwork.make_exit, 2026-12-10)
            from . import doorwork as DW
            try:
                arc = body["archive"]
                lvl = s.level(arc, manifest=body.get("manifest"), area=body.get("area"))
                return self._send(200, DW.make_exit(s, arc, [float(v) for v in body["pos"]], body.get("text") or None,
                                                    lvl=lvl))
            except (DW.DoorError, KeyError, ValueError) as ex:
                return self._send(200, dict(ok=False, error_text=str(ex)))

        if route == "level_chain_exit":
            # one click: the level's own end triggers off, a level exit here, no stats screen, the next chapter's
            # load show black (doorwork.make_chain_exit, 2026-12-09)
            from . import doorwork as DW
            try:
                arc = body["archive"]
                lvl = s.level(arc, manifest=body.get("manifest"), area=body.get("area"))
                return self._send(200, DW.make_chain_exit(s, arc, [float(v) for v in body["pos"]],
                                                          body.get("text") or None, lvl=lvl))
            except (DW.DoorError, KeyError, ValueError) as ex:
                return self._send(200, dict(ok=False, error_text=str(ex)))

        if route == "level_auto_end":
            # does the level end by itself (op1428 in its scripts), or only at its level exits (doorwork, 2026-12-10)
            from . import doorwork as DW
            try:
                if "on" in body:
                    return self._send(200, DW.set_auto_end(s, body["archive"], bool(body["on"]), hint=body.get("hint"),
                                                                lock=body.get("lock")))
                return self._send(200, dict(ok=True, **DW.auto_end(s, body["archive"])))
            except (DW.DoorError, KeyError, ValueError) as ex:
                return self._send(200, dict(ok=False, error_text=str(ex)))

        if route == "door_skel":
            # Sub Area Links: the door's character keeps its own proportions (Xbox recomp)
            from . import loadout as _lo
            try:
                return self._send(200, _lo.door_skel_write(s, body["archive"], body.get("id"), body.get("type") or "",
                                                           body.get("model") or ""))
            except (KeyError, ValueError, IndexError) as ex:
                return self._send(200, dict(ok=False, error_text=str(ex)))

        if route == "door_loadout":
            # Sub Area Links: a door's weapons and ammo, given as the player goes through it (Xbox recomp)
            from . import loadout as _lo
            try:
                if "weapons" in body:
                    return self._send(200, _lo.door_write(s, body["archive"], body.get("id"), body["weapons"],
                                                          bool(body.get("replace"))))
                return self._send(200, dict(ok=True, **_lo.door_read(s, body["archive"], body.get("id"))))
            except (KeyError, ValueError, IndexError) as ex:
                return self._send(200, dict(ok=False, error_text=str(ex)))

        if route == "level_loadout":
            # Player loadout per chapter (loadout.py): get, or set one chapter with "row"
            from . import loadout as _lo
            try:
                if "row" in body:
                    return self._send(200, _lo.write(s, body["archive"], body["row"], body.get("character"),
                                                     body.get("weapons"), body.get("ammo")))
                return self._send(200, dict(ok=True, **_lo.read(s, body["archive"])))
            except (KeyError, ValueError) as ex:
                return self._send(200, dict(ok=False, error_text=str(ex)))

        if route == "xbox_seamless":
            # Remove load screens (Xbox): get, or set with "on" (hookmods.set_seamless)
            from . import hookmods as _hm
            de = _data_editor_for(s)
            if de is None:
                return self._send(200, dict(ok=False, error_text="The Data Editor folder is not set up"))
            if "on" in body:
                _hm.set_seamless(de, bool(body["on"]))
            return self._send(200, dict(ok=True, on=_hm.seamless(de)))

        if route == "subdoors":
            # Sub Area Links > Doors between sub areas (Xbox): list, add {from, to, pos, arrive}, remove <index>
            from . import subdoors as SD
            try:
                if body.get("add"):
                    a = body["add"]
                    return self._send(200, SD.add(s, body["archive"], a.get("from"), a.get("to"), a.get("pos") or [],
                                                  a.get("arrive"), a.get("character"), a.get("after_done"),
                                                  a.get("set_var"), a.get("if_var")))
                if body.get("set"):
                    o = body["set"]
                    return self._send(200, SD.set_options(s, body["archive"], o.get("index"), o.get("after_done"),
                                                          o.get("set_var"), o.get("if_var"), o.get("character"),
                                                          o.get("weapons"), o.get("keep_bank"), o.get("conds"),
                                                          o.get("ck_restart"), o.get("ck_retry"),
                                                          o.get("stack_ammo"), o.get("say"), o.get("say_shut")))
                if body.get("choices"):                         # what a door there can wait for (who, AI states, flags)
                    return self._send(200, SD.cond_choices(s, body["archive"], body["choices"]))
                if body.get("remove") is not None:
                    return self._send(200, SD.remove(s, body["archive"], body["remove"]))
                return self._send(200, SD.read(s, body["archive"]))
            except Exception as ex:                             # noqa: BLE001
                return self._send(200, dict(ok=False, error_text=str(ex)))

        if route == "door_levels":
            # Sub Area Links: the sub area levels brought into an archive; remove: one's files out again
            from . import doorwork as DW
            try:
                if body.get("remove"):
                    return self._send(200, DW.remove_level_files(s, body["archive"], body["remove"]))
                return self._send(200, dict(ok=True, levels=DW.added_levels(s, body["archive"])))
            except (DW.DoorError, KeyError, ValueError) as ex:
                return self._send(200, dict(ok=False, error_text=str(ex)))

        if route == "door_remove":
            # a door taken out with its rooms and rules; drop_level: the files brought in for its level too
            from . import doorwork as DW
            try:
                return self._send(200, DW.remove_door(s, body["archive"], body.get("id"),
                                                      drop_level=bool(body.get("drop_level")),
                                                      dry=bool(body.get("dry"))))
            except (DW.DoorError, KeyError, ValueError, IndexError) as ex:
                return self._send(200, dict(ok=False, error_text=str(ex)))

        if route == "door_status":
            from . import doorwork as DW
            try:
                return self._send(200, dict(ok=True, **DW.status(s, body["archive"], body.get("id"))))
            except (DW.DoorError, KeyError, ValueError, IndexError) as ex:
                return self._send(200, dict(ok=False, error_text=str(ex)))

        if route == "door_bring_level":
            # a door leading to a level of another archive: that level's files copied into this archive's mod folder
            from . import doorwork as DW
            try:
                return self._send(200, DW.bring_level(s, body["archive"], body["level"], dry=bool(body.get("dry"))))
            except (DW.DoorError, KeyError, ValueError) as ex:
                return self._send(200, dict(ok=False, error_text=str(ex)))

        if route == "car_link":
            # A zone linked to its train car, or unlinked (2026-12-18, the user: "start on the train car .veh
            # editor"): the car's own .veh lists NumDamageZones / NumWindows / NumZoneGuns. The game's train manager
            # looks each name up as zone_<name>_<NN> (NN = which copy of the car) and HANGS if one is missing, so
            # only a zone from the car's own files whose every copy exists is accepted. body: archive, zone,
            # list ("" = in none). One undo step.
            from . import levelmeta
            from . import doorwork as _DW
            arc, zone, lst = body.get("archive"), (body.get("zone") or "").strip(), (body.get("list") or "").strip()
            if not arc or not zone:
                return self._send(200, dict(ok=False, error_text="archive and zone are needed"))
            if lst and lst not in levelmeta.CAR_LISTS:
                return self._send(200, dict(ok=False, error_text="unknown list " + lst))
            lvl = s.level(arc, area=body.get("area") or None)
            src = _LevelFiles(lvl, s) if s._mods_folder_of(arc) else s.disc
            node = next((n for n in lvl.nodes if n.kind == "zone" and n.name.lower() == zone.lower()), None)
            if node is None:
                return self._send(200, dict(ok=False, error_text="%s is not a zone of %s" % (zone, arc)))
            cars = levelmeta.train_cars(src, arc)
            mod = re.sub(r"\.[a-z0-9]+$", "", (node.source or "").lower())
            car = cars.get(mod)
            if car is None:
                return self._send(200, dict(ok=False, error_text="%s is not in a train car's own files" % zone))
            m = re.match(r"(?i)zone_(.+)_(\d\d)$", zone)
            if not m:
                return self._send(200, dict(ok=False, error_text="the game finds a car's zones as zone_<name>_01; %s is not named like that" % zone))
            short = m.group(1)
            if lst:
                have = {n.name.lower() for n in lvl.nodes if n.kind == "zone"}
                missing = ["zone_%s_%02d" % (short, k) for k in range(1, max(1, car["count"]) + 1)
                           if ("zone_%s_%02d" % (short, k)).lower() not in have]
                if missing:
                    return self._send(200, dict(ok=False, error_text=(
                        "the train has %d of this car, so the game looks for %s too; without it the level would "
                        "hang at the start" % (car["count"], ", ".join(missing)))))
            lists = {k: [x for x in v if x.lower() != short.lower()] for k, v in car["lists"].items()}
            if lst:
                lists[lst].append(short)
            if lists == car["lists"]:
                return self._send(200, dict(ok=True, zone=zone, list=lst, car=mod, written=[]))
            raw = levelmeta._raw(src, arc, car["file"])
            group = s.journal.new_group()
            _DW._put(s, arc, car["file"], levelmeta.car_text(raw, lists),
                     ("link %s to %s as %s" % (short, mod, lst)) if lst else "unlink %s from %s" % (short, mod), group)
            try:
                s._drop_level(arc)
            except Exception:                                   # noqa: BLE001
                pass
            s.note("%s: %s %s" % (arc, zone, ("in %s's %s" % (mod, lst)) if lst else "linked to no car"))
            return self._send(200, dict(ok=True, zone=zone, list=lst, car=mod, written=[car["file"]]))
        if route in ("track_set", "track_copy"):
            # 3D editor > View settings > Track... (2026-12-19): the order a track level lays its pieces in, its sets,
            # how fast it moves (track_set: sets, speeds), and a piece copied under a new name (track_copy: piece, name)
            # to be given scenery of its own.
            from . import levelmeta
            from . import doorwork as _DW
            arc = body.get("archive") or ""
            try:
                lvl = s.level(arc, area=body.get("area") or None)
                src = _LevelFiles(lvl, s) if s._mods_folder_of(arc) else s.disc
                tr = levelmeta.track(src, arc)
                if not tr:
                    raise ValueError("this level has no track (.til)")
                group = s.journal.new_group()
                written = []
                if route == "track_set":
                    sets = [dict(random=int(x.get("random") or 0), pieces=[str(p) for p in x.get("pieces") or []])
                            for x in body.get("sets") or []]
                    wrong = levelmeta.check_track(sets, tr["tiles"])
                    if wrong:
                        raise ValueError(wrong)
                    raw = levelmeta._raw(src, arc, tr["file"])
                    new = levelmeta.track_text(raw, sets)
                    if new != raw:
                        _DW._put(s, arc, tr["file"], new, "track: %d set(s)" % len(sets), group)
                        written.append(tr["file"])
                    sp = {k: float(v) for k, v in (body.get("speeds") or {}).items() if abs(float(v) - tr["speeds"].get(k, float(v))) > 1e-6}
                    if sp:
                        if any(v < 0 or v > 60 for v in sp.values()):
                            raise ValueError("a speed is 0 to 60 metres a second")
                        _DW._put(s, arc, tr["speed_file"], levelmeta.speeds_text(levelmeta._raw(src, arc, tr["speed_file"]), sp),
                                 "track speed", group)
                        written.append(tr["speed_file"])
                    if body.get("script_speeds"):
                        from . import trackspeed as _ts
                        written += _ts.change(s, arc, body["script_speeds"], group)
                else:
                    piece = next((t for t in tr["tiles"] if t.lower() == str(body.get("piece") or "").lower()), None)
                    short = str(body.get("name") or "").strip()
                    if not piece:
                        raise ValueError("pick one of this level's pieces")
                    if not re.match(r"^[a-z][a-z0-9]{2,7}$", short, re.I):
                        raise ValueError("a short name of 3-8 letters and digits, a letter first (mine01)")
                    new = piece[:piece.lower().index("_tile_") + 6] + short
                    if new.lower() in {t.lower() for t in tr["tiles"]}:
                        raise ValueError("there is a piece called %s already" % short)
                    names = [n for n in _DW._names(s, arc) if n.lower().startswith(piece.lower())]
                    files = {n: _DW._read(s, arc, n) for n in names}        # (its _nav.rsc is not text)
                    made = levelmeta.piece_copy({n: d for n, d in files.items() if d}, piece, new)
                    if not any(n.endswith(".znes") for n in made):
                        raise ValueError("%s has no files of its own to copy" % piece)
                    for n, d in sorted(made.items()):
                        _DW._put(s, arc, n, d, "track piece %s from %s" % (short, piece), group)
                        written.append(n)
                    raw = levelmeta._raw(src, arc, tr["file"]).decode("latin-1")
                    nl = "\r\n" if "\r\n" in raw else "\n"
                    m = re.search(r"(?m)^([ \t]*)%s([ \t]*)\r?\n" % re.escape(tr["tiles"][-1]), raw)
                    raw = raw[:m.end()] + m.group(1) + new + m.group(2) + nl + raw[m.end():]
                    _DW._put(s, arc, tr["file"], raw.encode("latin-1"), "track piece %s in the list" % short, group)
                    written.append(tr["file"])
                s._drop_level(arc)
                s.note("%s: track %s" % (arc, "saved" if route == "track_set" else "piece copied"))
                return self._send(200, dict(ok=True, written=written))
            except Exception as ex:                             # noqa: BLE001
                return self._send(200, dict(ok=False, error_text=str(ex)))
        if route == "tile_attach":
            # A zone made to ride a track piece, or taken off it (2026-12-18, the user: "allow to attach objects to
            # other objects for when they move in game"): the piece's own <tile>.til, NumAttachedZones { names } --
            # read by the game's track manager (0x193388) after the piece's own files. body: archive, zone,
            # tile (the piece's module, e.g. lvl_traingood_tile_tgh10; "" = on no piece). A zone rides one piece:
            # it is taken off any other first. One undo step.
            from . import levelmeta
            from . import doorwork as _DW
            arc, zone, tile = body.get("archive"), (body.get("zone") or "").strip(), (body.get("tile") or "").strip()
            if not arc or not zone:
                return self._send(200, dict(ok=False, error_text="archive and zone are needed"))
            lvl = s.level(arc, area=body.get("area") or None)
            src = _LevelFiles(lvl, s) if s._mods_folder_of(arc) else s.disc
            have = levelmeta.tile_attachments(src, arc)
            palette = {n.lower(): n for t in levelmeta.tiles(src, arc) for n in t["palette"] + t["sequence"]}
            if tile and tile.lower() not in palette:
                return self._send(200, dict(ok=False, error_text="%s is not a track piece of %s" % (tile, arc)))
            group = s.journal.new_group()
            changed, created = [], []
            for mod, rec in have.items():                     # off every other piece
                if mod == tile.lower():
                    continue
                keep = [z for z in rec["zones"] if z.lower() != zone.lower()]
                if len(keep) != len(rec["zones"]):
                    _DW._put(s, arc, rec["file"], levelmeta.attachments_text(keep), "detach %s" % zone, group)
                    changed.append(rec["file"])
            if tile:
                rec = have.get(tile.lower())
                names = list(rec["zones"]) if rec else []
                if not any(z.lower() == zone.lower() for z in names):
                    names.append(zone)
                    fname = rec["file"] if rec else tile.lower() + ".til"
                    if not rec:
                        created.append(fname)                 # a piece's first .til: a new file (no undo step)
                    _DW._put(s, arc, fname, levelmeta.attachments_text(names), "attach %s to %s" % (zone, palette[tile.lower()]), group)
                    changed.append(fname)
            try:
                s._drop_level(arc)
            except Exception:                                   # noqa: BLE001
                pass
            s.note("%s: %s %s" % (arc, zone, ("rides " + palette[tile.lower()]) if tile else "rides no track piece"))
            return self._send(200, dict(ok=True, zone=zone, tile=palette.get(tile.lower(), "") if tile else "",
                                        written=changed, created=created))
        if route == "event_edit":
            # A light glow, camera shot, AI spawn point or door added or removed (eventedit.py): a text edit of
            # its own file, through Studio.write (Ctrl+Z; a mods folder level's own folder).
            from . import eventedit as EE
            arc = body["archive"]
            lvl = s.level(arc, manifest=body.get("manifest"), area=body.get("area"))
            kind, op = body.get("kind"), body.get("op")
            src = body.get("source")
            if not src:
                ext = EE.KIND_EXT.get(kind, "")
                have = [e.name for e in lvl.dave if e.name.lower().endswith(ext)] if ext else []
                empty_sub = None
                if have and kind == "transition" and op == "add":
                    # a .sub with every door removed (NumSubLevels 0): nothing to copy, so made as a first door
                    # again, its MasterNameDisplay kept (2026-12-09: "this file has no door to copy")
                    from . import doorwork as _dw0
                    old_sub = (_dw0._read(s, arc, have[0]) or b"").decode("latin-1")
                    if not re.search(r"^\s*SubLevel\s*\{", old_sub, re.M):
                        empty_sub = old_sub
                if (not have or empty_sub is not None) and kind == "transition" and op == "add":
                    # a level with no doors yet: its first one makes its .sub (2026-12-10, asked: doors in every level)
                    from . import doorwork as _dw
                    master = (getattr(lvl, "lvl_file", None) or ("lvl_" + arc.split("/")[-1].split(".")[0])).rsplit(".", 1)[0]
                    others = [e.name[:-4] for e in lvl.dave if e.name.lower().endswith(".lvl")
                              and e.name[:-4].lower() != master.lower()]
                    try:                                    # a level brought in (not built yet) first
                        others = [x["level"] for x in _dw.added_levels(s, arc)] + others
                    except Exception:                       # noqa: BLE001
                        pass
                    dest = body.get("level") or (others[0] if others else master)
                    sub = have[0] if empty_sub is not None else master + ".sub"
                    shown = master.replace("lvl_", "").capitalize()
                    if empty_sub:
                        m_disp = re.search(r"MasterNameDisplay[ 	]+(\S+)", empty_sub)
                        shown = m_disp.group(1) if m_disp else shown
                    text = EE.new_sub(master, shown, body.get("pos") or [0, 0, 0], dest)
                    _dw._put(s, arc, sub, text.encode("latin-1"), "add the level's first door", s.journal.new_group())
                    s.note("%s: made %s with its first door (to %s)" % (arc, sub, dest))
                    return self._send(200, dict(ok=True, source=sub, name="the level's first door (to %s)" % dest,
                                                created=True))
                if not have:
                    return self._send(200, dict(ok=False, error_text="This level has no %s file to add a %s to"
                                                % (ext or "?", kind)))
                src = have[0]
            try:
                text = lvl._read(src).decode("latin-1")
                hd = body.get("heading")
                new, name = EE.edit(text, kind, op, index=body.get("index"), pos=body.get("pos"),
                                    group=body.get("group"),
                                    heading=float(hd) if hd is not None else (None if op == "move" else 0.0))
                s.write(arc, src, new.encode("latin-1"),
                        "%s %s" % ({"add": "add", "move": "move"}.get(op, "delete"), kind),
                        s.journal.new_group())
            except (EE.EventError, KeyError, ValueError, TypeError) as ex:
                return self._send(200, dict(ok=False, error_text=str(ex)))
            s.note("%s: %s %s in %s" % (arc, op, kind, src))
            return self._send(200, dict(ok=True, source=src, name=name))

        if route == "node_add":
            # A new volume, spline, player spawn or enemy where the user clicked: a copy of one of this level's
            # own of that kind (and type), else of one from a level of the disc, moved there.
            arc = body["archive"]
            lvl = s.level(arc, manifest=body.get("manifest"), area=body.get("area"))
            kind, token = body.get("kind"), (body.get("token") or "").lower()
            pos = [float(v) for v in body["pos"]]
            players = body.get("players")

            def _pos(n):
                return [float(c.value if hasattr(c, "value") else c) for c in n.pos]

            def fits(n):
                if n.kind != kind or getattr(n, "readonly", False):
                    return False
                if kind == "spawn":
                    return players is None or int(n.props.get("players", 0)) == int(players)
                return not token or token in n.name.lower()
            try:
                tpl = next((n for n in lvl.nodes if fits(n)), None)
                if tpl is not None:
                    tp = _pos(tpl)
                    edits, new_name = lvl.duplicate(tpl.uid, [pos[i] - tp[i] for i in range(3)])
                else:
                    if kind == "spawn":
                        return self._send(200, dict(applied=False, error="This level has no %s-player spawn "
                                                    "section to add to" % players))
                    ext = {"box": ".bxes", "line": ".lnes", "enemy": ".enm"}.get(kind)
                    dest = lvl.roomiest(ext) if ext else None
                    if not dest:
                        return self._send(200, dict(applied=False, error="This level has no %s file for a new %s"
                                                    % (ext, kind)))
                    found = s.node_template(kind, token)
                    if not found:
                        return self._send(200, dict(applied=False, error="No %s%s on the disc to copy"
                                                    % (kind, " of type " + token if token else "")))
                    slvl, sn = found
                    from . import scene as _scene
                    sdata = slvl._read(sn.source)
                    ddata = lvl._read(dest)
                    sp = _pos(sn)
                    e1, new_name = _scene.transplant_block(sdata, sn, ddata, [pos[i] - sp[i] for i in range(3)])
                    edits = {dest: e1 + _scene.bump_count(ddata, dest, +1)}
            except (KeyError, IndexError, ValueError) as ex:
                return self._send(200, dict(applied=False, error=str(ex)))
            result = lvl.apply(edits, writer=s.writer_for(arc, "create %s" % new_name))
            result["new_name"] = new_name
            if result.get("applied"):
                s.note("%s: added %s" % (arc, new_name))
            return self._send(200, result)

        if route == "verts_set":
            # A spline's whole point list, kept in the editor until Save Level (points moved, points taken out, 2026-12-27)
            lvl = s.level(body["archive"], manifest=body.get("manifest"), area=body.get("area"))
            try:
                n = lvl.by_uid(int(body["uid"]))
                if body.get("name") and n.name != body["name"]:
                    raise KeyError("%s is not where it was: open the level again" % body["name"])
                edits = lvl.set_verts(n.uid, body["points"])
            except (KeyError, IndexError, TypeError, ValueError) as ex:
                return self._send(200, dict(ok=False, applied=False, error_text=str(ex.args[0] if ex.args else ex)))
            result = lvl.apply(edits, writer=s.writer_for(body["archive"], "points of %s" % n.name, grow=bool(body.get("grow"))),
                               allow_grow=bool(body.get("grow")))
            result["ok"] = bool(result.get("applied"))
            if result["ok"]:
                s.note("%s: %s now has %d point(s)" % (body["archive"], n.name, len(body["points"])))
            else:
                result.setdefault("error_text", result.get("error") or "it does not fit the file's place on the disc "
                                  "(tick \"allow files to grow\")")
            return self._send(200, result)

        if route == "vertex_move":
            # A spline's points moved (the level editor: select a spline, T, drag its points, Save points).
            # Level.set_vertex per point, one undo step.
            lvl = s.level(body["archive"], manifest=body.get("manifest"), area=body.get("area"))
            try:
                uid = int(body["uid"])
                edits = []
                for c in body["changes"]:
                    one = lvl.set_vertex(uid, int(c["index"]), [float(v) for v in c["xyz"]])
                    for _f, e in one.items():
                        edits += e
                n = lvl.by_uid(uid)
            except (KeyError, IndexError, TypeError, ValueError) as ex:
                return self._send(200, dict(applied=False, error=str(ex)))
            result = lvl.apply({n.source: edits}, writer=s.writer_for(body["archive"], "reshape %s" % n.name))
            if result.get("applied"):
                s.note("%s: %s reshaped (%d point(s))" % (body["archive"], n.name, len(body["changes"])))
            return self._send(200, result)

        if route == "coll_obj_import":
            # Level > Collision: an .obj as the level's collision (collcreate.import_obj): each object a collision
            # node; replace: the level's own collision taken out first. One undo step.
            from . import collcreate as CC
            arc = body.get("archive") or ""
            text = body.get("obj") or ""
            replace = body.get("replace", True) is not False
            solid = body.get("solid", True) is not False
            space = body.get("space") if body.get("space") in CC.SPACES else None      # None: the file's, else guessed
            try:
                shapes = CC.parse_obj(text)
            except (CC.CollError, ValueError) as ex:
                return self._send(200, dict(ok=False, error_text="The .obj could not be read: %s" % ex))
            tris = sum(max(1, len(f) - 2) for sh in shapes for f in sh[2])
            if body.get("dry"):
                sp, why, by_name, down_new = space, "as asked", 0, 0
                try:                                           # the level's own collision, for the PS2 warning
                    st0, _w = _coll_store(s, arc, body.get("manifest"), body.get("area"))
                    before = CC.collision_triangles(st0) if st0 is not None else 0
                    if st0 is not None:
                        if sp is None:
                            said = CC.obj_space(text)
                            sp, why = (said, "the file says so") if said else CC.guess_space(st0, shapes)
                        known = {CC._base_name(n) for n, *_r in CC._nodes(st0)}
                        sh0 = shapes if (sp or "blender") == "game" else [
                            (nm, [CC._to_space(v, "blender") for v in vs], fs, fl, fi) for nm, vs, fs, fl, fi in shapes]
                        down_new = len(CC.new_down_faces(st0, sh0))
                        by_name = sum(1 for sh in shapes if sh[3] is None and sh[4] is None
                                      and CC._base_name(sh[0]) in known)
                except Exception:                              # noqa: BLE001
                    before = 0
                budget = max(CC.PS2_COLLISION_BUDGET, before)
                return self._send(200, dict(ok=True, dry=True, objects=len(shapes), triangles=tris, before=before,
                                            over_ps2=tris > budget, ps2_budget=budget,
                                            flags=sum(1 for sh in shapes if sh[3] is not None), flags_by_name=by_name,
                                            space=sp or "blender", space_why=why, down_new=down_new))
            try:
                store, where = _coll_store(s, arc, body.get("manifest"), body.get("area"), "collision from .obj")
                if store is None:
                    return self._send(200, dict(ok=False, error_text=where))
                r = CC.import_obj(store, text, replace=replace, solid=solid, space=space,
                                  turn_up=bool(body.get("turn_up")))
            except CC.CollError as ex:
                return self._send(200, dict(ok=False, error_text=str(ex)))
            except (KeyError, TypeError, ValueError) as ex:
                return self._send(200, dict(ok=False, error_text="The collision could not be written: %s" % ex))
            if where == "folder":
                CC.remember(store)
            s._drop_level(arc)
            s.note("%s: collision from an .obj -- %d node(s), %d triangles%s (%s)"
                   % (arc, r["nodes"], r["triangles"], ", %d old taken out" % r["removed"] if r["removed"] else "",
                      where))
            return self._send(200, dict(ok=True, where=where, **r))

        if route == "coll_edit":
            # The collision creator (web: Collision creator panel): a new shell from game-space triangles, a
            # shell's triangles replaced (faces deleted, corners dragged, moved), a shell removed, or the last of
            # these undone -- on every bundle the level has, the mods folder's when it has one (collcreate.py).
            from . import collcreate as CC
            arc = body.get("archive") or ""
            op = body.get("op")
            try:
                if op == "undo":
                    if body.get("where") == "folder":
                        if CC.undo_folder() is None:
                            return self._send(200, dict(ok=False, error_text="Nothing to undo"))
                    else:
                        r = s.undo()
                        if not r:
                            return self._send(200, dict(ok=False, error_text="Nothing to undo"))
                    s._drop_level(arc)
                    return self._send(200, dict(ok=True, undone=True))
                store = CC.folder_store(_data_editor_for(s), arc)
                where = store.kind if store is not None else "disc"
                if store is not None and s._mods_folder_of(arc):
                    # a level only the mods folder has: through Studio.write, which writes it there and keeps it in
                    # the journal -- Ctrl+Z takes a collision edit back like any other
                    grp = s.journal.new_group()
                    store.writer = lambda n, d, _g=grp: s.write(arc, n, d, "collision %s" % op, _g)
                    where = "journal"
                if store is None:
                    lvl = s.level(arc, manifest=body.get("manifest"), area=body.get("area"))
                    lvl._load_rsc()
                    if not lvl.rsc_name:
                        return self._send(200, dict(ok=False, error_text="This part of the level has no model "
                                                    "bundle (.rsc) to hold collision: pick an area that draws "
                                                    "geometry"))
                    store = CC.DiscStore(s, arc, lvl, "collision %s" % op)
                if op == "add":
                    r = CC.add(store, body["verts"], body["faces"], body.get("name") or "custom",
                               bool(body.get("solid", True)))
                elif op == "replace":
                    r = CC.replace(store, body.get("node"), body["verts"], body["faces"], body.get("chunk"))
                elif op == "remove":
                    r = CC.remove(store, body["node"])
                else:
                    return self._send(400, {"error": "op must be add, replace, remove or undo"})
            except CC.CollError as ex:
                return self._send(200, dict(ok=False, error_text=str(ex)))
            except (KeyError, TypeError, ValueError) as ex:
                return self._send(200, dict(ok=False, error_text="The collision could not be written: %s" % ex))
            if where == "folder":
                CC.remember(store)
            s._drop_level(arc)
            s.note("%s: collision %s %s (%s)" % (arc, op, r.get("name"), where))
            return self._send(200, dict(ok=True, where=where,
                                        platforms=[p for p in ("ps2", "xbox") if getattr(store, p, None)], **r))

        if route == "collision_add":
            # LEVEL: a NEW collision box anywhere (world AABB lo..hi), not tied
            # to a model import: a new BND0 chunk in the level bundle and a new
            # bound_<stem>_NN node. One undo step; no room -> rebuilt on the
            # next Rebuild and play.
            from . import custcoll
            arc = body["archive"]
            lvl = s.level(arc, manifest=body.get("manifest"), area=body.get("area"))
            try:
                lo = [float(v) for v in body["lo"]]
                hi = [float(v) for v in body["hi"]]
            except (KeyError, TypeError, ValueError):
                return self._send(400, {"error": "need lo and hi, three numbers each"})
            if any(h <= l for l, h in zip(lo, hi)):
                return self._send(400, {"error": "the box needs a size above 0 on every axis"})
            lvl._load_rsc()                  # resolves rsc_name (set when the bundle is first read)
            if not lvl.rsc_name:
                return self._send(200, dict(ok=False, error_text="This part of the level has no model bundle (.rsc) to "
                                            "hold a collision shell: pick an area that draws geometry"))
            bundle = s.disc.archive(arc).read(lvl.rsc_name)
            cplan = custcoll.plan_box(lvl, bundle, lo, hi, body.get("name") or "custom", bool(body.get("solid", True)))
            if not cplan["ok"]:
                return self._send(200, dict(ok=False, error_text=cplan["why"]))
            fit = s.disc.archive(arc).would_fit(lvl.rsc_name, cplan["bundle"])
            rep = dict(ok=True, name=cplan["name"], chunk=cplan["chunk"], file=cplan.get("file"),
                       rebuild=not fit["fits"],
                       note="Collision: added %s (new chunk %d), a %s box of its own."
                            % (cplan["name"], cplan["chunk"], "solid" if body.get("solid", True) else "walk-through"))
            if body.get("dry"):
                return self._send(200, dict(rep, dry=True))
            label = "new collision %s" % cplan["name"]
            group = s.journal.new_group()
            s.write(arc, lvl.rsc_name, cplan["bundle"], label, group)
            res = lvl.apply(cplan["edits"], writer=s.writer_for(arc, label, group))
            if not res.get("applied"):
                s.journal.undo(s._raw_write)
                return self._send(200, dict(ok=False, error_text="The collision node could not be written, so nothing "
                                            "was changed: %s" % (res.get("error") or "no room")))
            s.note("%s: new collision box %s (chunk %d)" % (arc, cplan["name"], cplan["chunk"]))
            return self._send(200, dict(rep, applied=True))

        if route == "anim_glb_save":
            # "Export all animations" with the current model: the page bakes
            # each clip on the model (anim3d.js bakeClipGlb) and hands the
            # .glb here, to go in the exports folder's animations/<model>.anim.
            import base64 as _b64
            import re as _re
            from .share import exports_dir
            folder = _re.sub(r'[^A-Za-z0-9_. -]+', '_', str(body.get("folder") or "model.anim")).strip(". ") or "model.anim"
            out_dir = os.path.join(exports_dir(), "animations", folder)
            fname = body.get("name")
            if not fname:
                return self._send(200, dict(ok=True, folder=out_dir))
            fname = _re.sub(r'[^A-Za-z0-9_. -]+', '_', os.path.basename(str(fname))).strip(". ")
            if not fname.lower().endswith((".glb", ".csv")):
                return self._send(400, dict(error="only .glb and .csv files go here"))
            os.makedirs(out_dir, exist_ok=True)
            data = body.get("text")
            raw = data.encode("utf-8") if isinstance(data, str) else _b64.b64decode(body.get("data") or "")
            with open(os.path.join(out_dir, fname), "wb") as fh:
                fh.write(raw)
            return self._send(200, dict(ok=True, folder=out_dir, path=os.path.join(out_dir, fname), bytes=len(raw)))

        if route == "anim_new":
            # A brand new animation from a BVH (an FBX is made one first: anim_fbx &new=1) on the skeleton of the clip
            # picked, added to the archive under its own name (animnew.py; 2026-12-18). dry: checked, nothing written.
            from . import animnew as AN
            from . import doorwork as _DW
            arc, tmpl, text = body.get("archive"), body.get("template"), body.get("bvh")
            try:
                if not arc or arc == PUP_ARC:
                    raise AN.NewAnimError("pick a clip of a character first (in an archive, not a cutscene's part): "
                                          "the new animation takes its skeleton")
                name = AN.check_name(body.get("name"))
                if name in _DW._names(s, arc):              # the disc's and the mod's (one waiting for a build too)
                    raise AN.NewAnimError("%s has a %s already: pick another name (or Import into that clip)"
                                          % (arc, name))
                from . import animbatch as _AB
                traw = s.disc.read(arc, tmpl)
                tbvh = _AB.clip_to_bvh(s, arc, tmpl, a=_AB.decode_clip(traw, tmpl))["text"]
                zup = body.get("zup")                       # an FBX's BVH: Blender wrote it Z-up (anim_fbx says so)
                data, rep = AN.make(traw, tmpl, text or "", tbvh, None if zup is None else bool(zup))
                tdeg = float(body.get("turn") or 0)
                if tdeg:                                    # Facing: turned round (the preview's choice)
                    data = AN.turn(data, tdeg)
                    rep["turned"] = tdeg
                if body.get("loop"):                        # Loop smoothly (the preview's tick): no jump each loop
                    data, lrep = AN.smooth_loop(data, in_place=body.get("in_place", True) is not False)
                    rep.update(lrep)
                    rep["keys"] = int.from_bytes(data[4:8], "little")
            except AN.NewAnimError as ex:
                return self._send(200, dict(ok=False, error_text=str(ex)))
            except Exception as ex:                             # noqa: BLE001
                return self._send(200, dict(ok=False, error_text="%s: %s" % (type(ex).__name__, ex)))
            if body.get("dry"):
                import base64 as _b64                       # the page plays it before it is added (2026-12-18)
                return self._send(200, dict(ok=True, dry=True, name=name, data_b64=_b64.b64encode(data).decode("ascii"),
                                            **rep))
            _DW._put(s, arc, name, data, "new animation %s" % name, s.journal.new_group())
            de = _data_editor_for(s)
            if de is not None:
                AN.remember(de.home, arc, name, tmpl)
            if hasattr(s, "_cut_lists"):                    # Level > Cutscenes' Add offers it at once
                del s._cut_lists
            try:
                listed = bool(s.game.archive(arc).find(name))
            except Exception:                               # noqa: BLE001
                listed = False
            if not listed and de is not None:
                # the archive's table had no room: it waits in the mod for the build -- the disc view shows it
                # meanwhile (it only showed after a restart, 2026-12-18)
                de.ps2_waiting_set(arc, name)
            try:
                s._side_cache_clear()
            except Exception:                               # noqa: BLE001
                pass
            s.note("%s: new animation %s (%d keys, from %s's skeleton)" % (arc, name, rep["keys"], tmpl))
            return self._send(200, dict(ok=True, name=name, on_disc=listed, **rep))

        if route == "anim_import":
            # An edited BVH back into a .anim. Same contract as geom_import --
            # dry-run first, report the numbers, then one write through
            # s.write() so it lands in the undo journal.
            #
            # Two things make this stricter than geom_import. First, the source
            # is the CURRENT file on the working disc, not vanilla: the mask,
            # the scales and the key count all come out of it, and re-importing
            # on top of an earlier import has to see that earlier import.
            # Second, "same length" is NOT the same as "still fits": most .anim
            # entries are deflated and different bytes compress differently, so
            # the stored size is measured the way the archive will store it
            # before anything is written.
            from . import anim as A
            from . import bvh as BVH
            from . import skeleton as SK
            arc, name = body.get("archive"), body.get("name")
            text = body.get("bvh")
            if not arc or not name or text is None:
                return self._send(400, {"error": "need archive, name and bvh"})
            try:
                cur = s.disc.read(arc, name)
            except Exception as ex:
                return self._send(404, dict(error=str(ex)))

            # Optional cross-check against a named skeleton -- joint NAMES only.
            bones = None
            if body.get("skeleton"):
                try:
                    _v, _d, bones, _r = SK.parse(
                        s.disc.read(arc, body["skeleton"]))
                except Exception as ex:
                    return self._send(400, {
                        "error": "cannot read skeleton %s: %s"
                                 % (body["skeleton"], ex)})
            # tolerance=0 is a meaningful request (quantise every sample blind),
            # so it must not be coerced back to the default by an `or`.
            tol = body.get("tolerance")
            thr = body.get("reshape_threshold")
            try:
                out, rep = BVH.bvh_to_anim(
                    cur, text, bones=bones,
                    euler=body.get("euler") or None,
                    tolerance=BVH.DCC_TOLERANCE if tol is None else float(tol),
                    rounding=body.get("rounding") or "nearest",
                    allow_reshape=bool(body.get("allow_reshape")),
                    reshape_threshold=0 if thr is None else int(thr),
                    # an FBX's curves come baked and simplified by its exporter: a held channel wobbles a little more
                    # (Blender's FBX export: 0.16 degrees on a clip it did not change; 2026-12-17)
                    noise_floor=max(0.0, min(100.0, float(body.get("noise_floor") or 1.0))))
            except (BVH.ImportRefused, ValueError) as ex:
                return self._send(400, {"error": str(ex)})
            except A.AnimError as ex:
                # NOT "is not a cm2 clip" any more. Import takes all three
                # codecs now (CAPABILITIES.md C-020), so naming cm2 as the
                # requirement told a cmp or uncompressed clip the one thing
                # that is no longer why it failed. rdr-fmt, REQ-004(b).
                return self._send(400, {
                    "error": "%s could not be read as an animation: %s"
                             % (name, ex)})

            # How big will this actually be once the archive stores it?
            e = s.disc.archive(arc).find(name)
            if e.compressed:
                import zlib
                co = zlib.compressobj(9, 8, -15)
                stored = len(co.compress(out) + co.flush())
                if stored >= len(out):
                    stored = len(out)
            else:
                stored = len(out)
            rep = dict(rep, archive=arc, name=name,
                       stored=stored, slot=e.slot,
                       headroom=e.slot - stored,
                       compressed=bool(e.compressed))
            # The same clip in OTHER archives. 552 clip names sit in more than
            # one: mrd_load_a.anim is in SWAT.DAT and in LVLS_SNG/PERFNEW.DAT,
            # and the level's load show (its own lvl_perfnew.lsh) plays the
            # copy in ITS archive -- so an edit made in SWAT.DAT never showed
            # in the game. Every copy that is still this clip as it was
            # (before this edit, or as the disc shipped it) gets the edit too,
            # as one undo step. A copy someone changed on its own is left
            # alone and named.
            copies, own_copies = [], []
            try:
                holders = s.disc.build_index().get(name.lower()) or s.disc.build_index().get(name) or []
            except Exception:                                  # noqa: BLE001
                holders = []
            try:
                stock = s.vanilla.archive(arc).read(name) if s.vanilla is not None else None
            except Exception:                                  # noqa: BLE001
                stock = None
            if body.get("copies", True) is not False:
                for other in holders:
                    if other.upper() == arc.upper():
                        continue
                    try:
                        theirs = s.disc.read(other, name)
                    except Exception:                          # noqa: BLE001
                        continue
                    if theirs == out:
                        continue
                    if theirs == cur or (stock is not None and theirs == stock):
                        copies.append(other)
                    else:
                        own_copies.append(other)
            rep = dict(rep, copies=copies, copies_left=own_copies)

            # An unedited round trip: every sample as it was. Nothing to write
            # -- even when the re-encoder lays the same samples out in more
            # bytes, which used to be refused as "over its slot" for a clip
            # nobody had touched. (Unless a copy elsewhere is still behind
            # this one: then that is what gets written.)
            if (rep["identical"] or not rep.get("changed_samples")) and not (copies and cur != stock):
                return self._send(200, dict(
                    rep, ok=True, written=False,
                    note="every sample is as it was on the disc, so nothing was "
                         "written"))
            if rep["identical"] or not rep.get("changed_samples"):
                out = cur                     # this one has the edit already: only the copies are behind
            # Bigger than its slot: s.write queues the archive for a rebuild
            # (laid out as the game's own, every other edit kept) that the
            # next Build or Play runs -- the same path every other edit that
            # grows takes. It used to be refused outright.
            rep["grows"] = stored > e.slot
            if rep["grows"]:
                rep["note"] = ("%d bytes against a %d-byte slot: %s is rebuilt to make room on the next "
                               "Build (or Play)" % (stored, e.slot, arc))
            if body.get("dry"):
                return self._send(200, dict(rep, dry=True))

            label = body.get("label") or ("import %s" % name)
            group = s.journal.new_group() if (copies and s.journal is not None) else None
            if cur != out:
                used, slot = s.write(arc, name, out, label, group)
            else:
                used, slot = len(out), e.slot
            for other in copies:
                s.write(other, name, out, label, group)
            s.note("%s :: %s imported (%d/%d samples changed, %d/%d bytes)%s"
                   % (arc, name, rep["changed_samples"], rep["total_samples"],
                      used, slot, ("; also into " + ", ".join(copies)) if copies else ""))
            return self._send(200, dict(rep, ok=True, written=True,
                                        used=used, slot=slot))

        if route == "string_set":
            # Rewrite a string in every archive that carries it, as one undo.
            #
            # Unlike almost everything else here this is NOT byte-count
            # neutral: text is length-prefixed UTF-16, so a longer string
            # grows the file and can overflow its archive slot. Every copy is
            # dry-run first and the whole edit is refused if any one of them
            # would not fit -- a string that changed in nine archives out of
            # ten would be worse than one that did not change at all.
            from . import strtbl as ST
            name = body.get("name")
            text = body.get("text")
            slot = int(body.get("slot", 0))
            if not name or text is None:
                return self._send(400, {"error": "need name and text"})

            planned_writes, refused = [], []
            targets = body.get("copies")
            if not targets:
                return self._send(400, {"error": "no copies given"})
            for t in targets:
                arc, fn = t["archive"], t["file"]
                try:
                    dv = s.disc.archive(arc)
                    raw = dv.read(fn)
                    tab = ST.parse(raw)
                    tab.set_text(name, text, slot)
                    out = tab.encode()
                except Exception as ex:
                    refused.append(dict(archive=arc, file=fn, why=str(ex)))
                    continue
                if out == raw:
                    continue
                e = dv.find(fn)
                if e.compressed:
                    import zlib
                    co = zlib.compressobj(9, 8, -15)
                    stored = len(co.compress(out) + co.flush())
                else:
                    stored = len(out)
                if stored > e.slot:
                    refused.append(dict(
                        archive=arc, file=fn,
                        why="the new text needs %d bytes of a %d-byte slot; "
                            "shorten it by about %d character(s)"
                            % (stored, e.slot, (stored - e.slot + 1) // 2)))
                    continue
                planned_writes.append((arc, fn, out, stored, e.slot))

            if refused:
                return self._send(200, dict(ok=False, applied=0,
                                            refused=refused,
                                            would_apply=len(planned_writes),
                                            note="nothing was written"))
            if body.get("dry"):
                return self._send(200, dict(
                    dry=True, ok=True, would_apply=len(planned_writes),
                    tightest=min((p[4] - p[3] for p in planned_writes), default=0),
                    refused=[]))

            group = s.journal.new_group()
            label = "text %s = %r" % (name, text[:40])
            for arc, fn, out, _, _ in planned_writes:
                s.write(arc, fn, out, label, group)
            s.note("%s (%d copies)" % (label, len(planned_writes)))
            return self._send(200, dict(ok=True, applied=len(planned_writes),
                                        refused=[], label=label))

        if route == "field_bulk_set":
            # Set one field to one value across many files, as ONE undo step.
            #
            # Everything is dry-run first and the whole batch is refused if
            # ANY file would overflow its archive slot. A half-applied bulk
            # edit is far worse than a refused one: you would have to work
            # out which of 90 files took it.
            from . import props as P
            value = body.get("value")
            targets = body.get("targets") or []
            if value is None or not targets:
                return self._send(400, {"error": "need value and targets"})

            planned, refused = [], []
            for tgt in targets:
                arc, name, path = tgt["archive"], tgt["file"], tgt["path"]
                try:
                    dv = s.disc.archive(arc)
                    raw = dv.read(name)
                    out = P.apply(raw, {path: value})
                except Exception as ex:
                    refused.append(dict(archive=arc, file=name,
                                        why=str(ex)))
                    continue
                if out == raw:
                    continue
                e = dv.find(name)
                if e.compressed:
                    import zlib
                    co = zlib.compressobj(9, 8, -15)
                    stored = len(co.compress(out) + co.flush())
                else:
                    stored = len(out)
                if stored > e.slot:
                    refused.append(dict(
                        archive=arc, file=name,
                        why="needs %d bytes of a %d-byte slot"
                            % (stored, e.slot)))
                    continue
                planned.append((arc, name, out))

            if refused:
                return self._send(200, dict(ok=False, applied=0,
                                            refused=refused,
                                            would_apply=len(planned),
                                            note="nothing was written -- fix "
                                                 "or deselect the refusals "
                                                 "first"))
            if body.get("dry"):
                return self._send(200, dict(dry=True, ok=True,
                                            would_apply=len(planned),
                                            refused=[]))

            group = s.journal.new_group()
            label = "set %s = %s (%d file(s))" % (
                targets[0].get("path", "?"), value, len(planned))
            for arc, name, out in planned:
                s.write(arc, name, out, label, group)
            s.note("bulk: %s" % label)
            return self._send(200, dict(ok=True, applied=len(planned),
                                        refused=[], label=label))

        if route == "props_save":
            # Patch named fields in place. Only the value spans move, so a
            # file in a tight archive slot still fits as long as the new
            # text is no longer than the old -- which is why this exists
            # instead of re-serialising the whole file.
            from . import props as P
            arc, name = body["archive"], body["name"]
            edits = body.get("edits") or {}
            if not edits:
                return self._send(400, {"error": "no edits"})
            d = s.disc.archive(arc)
            raw = d.read(name)
            try:
                out = P.apply(raw, edits)
            except KeyError as exc:
                return self._send(400, {"error": str(exc)})
            if body.get("dry"):
                import zlib
                e = d.find(name)
                if e.compressed:
                    co = zlib.compressobj(9, 8, -15)
                    stored = len(co.compress(out) + co.flush())
                else:
                    stored = len(out)
                return self._send(200, dict(dry=True, stored=stored,
                                            slot=e.slot,
                                            fits=stored <= e.slot,
                                            headroom=e.slot - stored,
                                            changed=out != raw))
            label = "%s: %s" % (name, ", ".join(sorted(edits))[:60])
            used, slot = s.write(arc, name, out, label)
            s.note("%s :: %s (%d field(s), %d/%d bytes)"
                   % (arc, name, len(edits), used, slot))
            return self._send(200, dict(ok=True, used=used, slot=slot,
                                        fields=len(edits)))

        if route == "savetext":
            arc, name = body["archive"], body["name"]
            data = body["text"].encode("latin-1")
            d = s.disc.archive(arc)
            e = d.find(name)
            if body.get("dry"):
                import zlib
                if e.compressed:
                    co = zlib.compressobj(9, 8, -15)
                    stored = len(co.compress(data) + co.flush())
                else:
                    stored = len(data)
                rebuild = stored > e.slot and s.rebuild_on_overflow
                return self._send(200, dict(dry=True, stored=stored,
                                            slot=e.slot, fits=stored <= e.slot or rebuild,
                                            rebuild=rebuild, headroom=e.slot - stored))
            used, slot = s.write(arc, name, data, "edit %s" % name)
            s.note("%s :: %s saved (%d/%d bytes of slot)" % (arc, name, used, slot))
            return self._send(200, dict(ok=True, used=used, slot=slot))

        if route == "patch_everywhere":
            name = body["name"]
            find, repl = body["find"].encode("latin-1"), body["replace"].encode("latin-1")
            def fn(data):
                return data.replace(find, repl)
            applied, skipped = s.game.patch_everywhere(
                name, fn, dry=bool(body.get("dry")))
            s.note("%s: %d applied, %d skipped%s"
                   % (name, len(applied), len(skipped),
                      " (dry run)" if body.get("dry") else ""))
            s._levels = {}
            return self._send(200, dict(applied=applied, skipped=skipped))

        if route == "file_drop":
            # Drag-and-drop placement: replace when the name exists in the
            # chosen archive, add when it does not. Replace rides the same
            # journalled write path as every shipped edit (undoable, grow
            # honoured); add rides dave.add, which verifies the whole TOC
            # after insertion and is NOT undoable -- the response says which
            # path each file took, and the dry run says it before any write.
            import base64
            import zlib as _z
            arc = body["archive"]
            name = (body.get("name") or "").strip()
            data = base64.b64decode(body.get("data_b64") or "")
            if not arc or not name:
                return self._send(400, {"error": "need an archive and a name"})
            from .dave import SlotOverflow
            grow = bool(body.get("grow"))
            dry = bool(body.get("dry"))

            def stored_size(payload, keep_raw=False):
                """How many bytes the payload will OCCUPY once written.

                Mirrors dave.patch and dave.add exactly: deflate at level 9,
                and fall back to raw when "compression" grew it. Pricing the
                write with the deflate length alone refuses files that would
                have fitted -- and what people drop over a `.tex` or a `.mod`
                is a PNG or already-packed geometry, i.e. precisely the
                incompressible case where deflate comes back BIGGER.
                """
                if keep_raw:
                    return len(payload)
                co = _z.compressobj(9, _z.DEFLATED, -15)
                packed = co.compress(payload) + co.flush()
                return min(len(packed), len(payload))

            d = s.disc.archive(arc)
            try:
                e = d.find(name)
            except Exception:
                e = None
            if e is not None:
                stored = stored_size(data, keep_raw=not e.compressed)
                fits = stored <= e.slot
                gap = d.largest_gap()[1] if not fits else 0
                # No room in place: the archive is rebuilt to make room (the
                # RDR Data Editor's layout), still one undoable edit.
                rebuild = (not fits and s.rebuild_on_overflow
                           and not (grow and gap >= stored))
                plan = dict(mode="replace", name=e.name, stored=stored,
                            slot=e.slot, fits=fits or rebuild, rebuild=rebuild,
                            grow_possible=(not fits and gap >= stored),
                            undoable=True)
                if dry:
                    return self._send(200, dict(plan, dry=True))
                if not fits and not grow and not rebuild:
                    return self._send(200, dict(
                        plan, ok=False,
                        error="needs %d stored bytes, slot is %d -- tick "
                              "\"allow files to grow\" or shrink the file"
                              % (stored, e.slot)))
                try:
                    used, slot = s.write(arc, name, data,
                                         "place %s into %s" % (name, arc),
                                         grow=grow)
                except SlotOverflow as ex:
                    return self._send(200, dict(plan, ok=False,
                                                error=str(ex)))
                s.note("placed %d bytes over %s :: %s"
                       % (len(data), arc, name))
                # `dict(plan, ...)`, never `dict(..., **plan)`: the plan
                # already carries `slot`, so spreading it beside a second
                # `slot=` raised TypeError -- AFTER s.write had landed the
                # bytes. Every overwrite therefore answered 500 while the
                # archive really had changed, which is what "Place Files
                # cannot overwrite .mod and .tex" was. The add half never hit
                # it, which is why the add half is the half that got verified.
                return self._send(200, dict(plan, ok=True, used=used,
                                            slot=slot))
            # New file. dave.add re-decodes the whole TOC after insertion and
            # refuses rather than write a wrong name; there is no old content,
            # so this path is not undoable and says so.
            try:
                r = d.add(name, data, dry=dry)
            except ValueError:
                # can_add said no. Ask it again directly, because a refusal
                # has to reach the caller as a LIST of reasons the plan can
                # render and block on -- `error` alone makes the browser
                # client throw before it ever reads the plan, and a dry run
                # that answers "no" has answered, not failed.
                r = dict(d.can_add(name, stored_size(data)),
                         index=d.insertion_index(name),
                         stored_bytes=stored_size(data))
            except Exception as ex:                        # noqa: BLE001
                return self._send(200, dict(ok=False, mode="add", name=name,
                                            undoable=False, why=[str(ex)],
                                            error=str(ex)))
            r = dict(r, mode="add", name=name, undoable=False, dry=dry,
                     why=list(r.get("reasons") or []))
            if r["why"] and s.rebuild_on_overflow and not r.get("added"):
                # No room for one more entry (table slot, name block or
                # bytes): the archive is rebuilt with the new file in it.
                plan = dict(mode="add", name=name, undoable=False, dry=dry,
                            rebuild=True, why=[], reasons_in_place=r["why"])
                if dry:
                    return self._send(200, plan)
                s.pending.queue(arc, name, data, add=True)
                s.note("%s queued for %s: it is added when the archive is rebuilt (Rebuild and play)"
                       % (name, arc))
                return self._send(200, dict(plan, ok=True, added=True, queued=True))
            if dry:
                return self._send(200, r)
            if r.get("added"):
                s.note("added %s to %s (%d bytes)" % (name, arc, len(data)))
                r["ok"] = True
                return self._send(200, r)
            return self._send(200, dict(
                r, ok=False,
                error="cannot add %s: %s" % (name, "; ".join(r["why"]))))

        if route == "file_import":
            # Replace ANY file on the disc with uploaded bytes. Slot-checked,
            # journalled, compression state preserved -- the generic
            # "change anything" primitive.
            import base64
            import zlib as _z
            arc, name = body["archive"], body["name"]
            data = base64.b64decode(body["data_b64"])
            d = s.disc.archive(arc)
            e = d.find(name)
            if e.compressed:
                co = _z.compressobj(9, 8, -15)
                stored = len(co.compress(data) + co.flush())
            else:
                stored = len(data)
            rebuild = stored > e.slot and s.rebuild_on_overflow
            if body.get("dry"):
                return self._send(200, dict(dry=True, stored=stored,
                                            slot=e.slot, fits=stored <= e.slot or rebuild,
                                            rebuild=rebuild, headroom=e.slot - stored))
            if stored > e.slot and not rebuild:
                return self._send(200, dict(
                    ok=False, error="needs %d stored bytes, slot is %d"
                    % (stored, e.slot)))
            used, slot = s.write(arc, name, data, "import %s" % name)
            s.note("imported %d bytes over %s :: %s" % (len(data), arc, name))
            return self._send(200, dict(ok=True, used=used, slot=slot))

        if route in ("still_estimate", "still_replace"):
            # Put your own picture on a menu, a loading screen or the boot
            # logo. Encoding is rdrstudio/ipuenc.py; the only hard part here is
            # the BUDGET, and getting it wrong is the difference between a
            # useful estimate and one that lies on more than half the screens.
            #
            # The budget is NOT the size of the .ipu file. 60 of the 63 stills
            # are stored deflate-compressed, and on 36 of them the raw file is
            # LARGER than the slot it lives in -- options_bg_10k.ipu is 9,784
            # bytes raw in a 6,304-byte slot. Re-encoding can also go the other
            # way: mpload_hold_1.ipu re-encodes 89 bytes smaller raw but 123
            # bytes BIGGER stored. So the test mirrors dave.patch exactly:
            # compress, fall back to raw if compression grew it, compare to the
            # slot.
            #
            # And against the SMALLEST slot among every archive holding the
            # name: 7 stills live in more than one archive and 6 of those have
            # different slots in different ones, so a single encode has to fit
            # the tightest or the write lands only partly.
            import base64
            import zlib as _z
            from . import ipu as _ipu, ipuenc, ipudec

            want = body.get("name") or ""
            archives = s.disc.locate(want)
            if not archives:
                return self._send(404, {"error": "no still named %r" % want})
            # Checked here, by name, because the alternative was a KeyError
            # inside the encode try/except that came back as "could not read
            # that image: 'data_b64'" -- a message that blames the user's
            # picture for a caller that never sent one. A missing field is a
            # caller bug and has to read as one.
            if not body.get("data_b64"):
                return self._send(400, {"error": (
                    "no picture in the request: still_estimate and "
                    "still_replace both want the image as base64 under the "
                    "key 'data_b64'")})

            slots = {}
            for a in archives:
                e = s.disc.archive(a).find(want)
                slots[a] = (e.slot, e.compressed)
            budget = min(v[0] for v in slots.values())
            tightest = min(slots, key=lambda a: slots[a][0])
            any_compressed = any(v[1] for v in slots.values())

            original = s.disc.read(archives[0], want)
            try:
                head = _ipu.parse(original)
            except _ipu.NotIpu as ex:
                return self._send(400, {"error": str(ex)})
            w, h = head["width"], head["height"]

            def stored_len(raw):
                if not any_compressed:
                    return len(raw)
                co = _z.compressobj(9, 8, -15)
                p = co.compress(raw) + co.flush()
                return min(len(p), len(raw))

            try:
                # rgb_from_image takes a path or a PIL image, so raw upload
                # bytes have to be wrapped -- handing it bytes makes Pillow try
                # to read them as a filename and fail on the PNG signature.
                import io as _io
                rgb = ipuenc.rgb_from_image(
                    _io.BytesIO(base64.b64decode(body["data_b64"])), w, h,
                    fit=body.get("fit", "cover"))
            except Exception as ex:
                return self._send(400, {"error": "could not read that image: "
                                                 "%s" % ex})

            # Best quality first, stop at the first that fits. q_scale_code 1
            # is what the shipped files use; higher is coarser.
            ladder, chosen = [], None
            for q in range(1, 32):
                enc = ipuenc.encode(rgb, w, h, q_scale_code=q)
                st = stored_len(enc)
                ladder.append(dict(q=q, raw=len(enc), stored=st,
                                   fits=st <= budget))
                if st <= budget:
                    chosen = (q, enc, st)
                    break

            info = dict(name=want, width=w, height=h, archives=len(archives),
                        slot=budget, tightest_archive=tightest,
                        original_raw=len(original),
                        original_stored=stored_len(original), ladder=ladder)
            if chosen is None:
                info.update(ok=False, error=(
                    "even the coarsest quality does not fit: %d stored bytes "
                    "against a %d-byte slot. A simpler image -- flatter "
                    "colour, less fine detail -- compresses far better."
                    % (ladder[-1]["stored"], budget)))
                return self._send(200, info)

            q, enc, st = chosen
            info.update(ok=True, quality=q, stored=st, headroom=budget - st,
                        quality_note=("full quality" if q == 1
                                      else "quality reduced to fit the slot"))
            if route == "still_estimate":
                info["dry"] = True
                return self._send(200, info)

            # What we are about to write must decode back. Cheap, and it means
            # a bad encode is caught here rather than as a black screen.
            try:
                dw, dh, _ = ipudec.decode(enc)
            except Exception as ex:
                return self._send(200, dict(ok=False, error=(
                    "refusing to write: the encoded image does not decode "
                    "back (%s). That is an encoder bug, not a problem with "
                    "your picture." % ex)))
            if (dw, dh) != (w, h):
                return self._send(200, dict(ok=False, error=(
                    "refusing to write: encode returned %dx%d, expected %dx%d"
                    % (dw, dh, w, h))))

            # ONE undo step for one user action. Replacing a still touches up
            # to 62 archives, and without a shared group that was 62 presses
            # of Ctrl+Z for a thing the tool described as "replace this
            # screen". `journal.batch()` only defers the autosave; it does not
            # assign a group, which is why this looked handled and was not.
            done, failed = [], []
            group = s.journal.new_group()
            for a in archives:
                try:
                    s.write(a, want, enc, "replace still %s" % want, group)
                    done.append(a)
                except Exception as ex:
                    failed.append(dict(archive=a, error=str(ex)))
            s.note("replaced %s in %d of %d archives (quality %d, %d of %d "
                   "bytes)" % (want, len(done), len(archives), q, st, budget))
            info.update(ok=bool(done), written=done, failed=failed)
            return self._send(200, info)

        if route == "texture_import":
            import base64
            from . import texture as T
            arc = body["archive"]
            lvl = s.level(arc, area=body.get("area"))
            r = lvl._load_rsc()
            if r is None:
                return self._send(404, {"error": "%s has no resource bundle" % arc})
            table = r.texture_table()
            i = int(body["i"])
            if not (0 <= i < len(table)):
                return self._send(404, {"error": "no texture %d" % i})
            _, info, mip, pal = table[i]

            png = base64.b64decode(body["png_b64"])
            w, h, rgba = T.read_png(png)
            new_mip, new_pal = T.encode_into(r.raw(mip.index), r.raw(pal.index),
                                             rgba, w, h)

            # RSC chunks live inside one archive file, so patch the whole file
            # with both chunks replaced -- byte counts are unchanged.
            rsc_bytes = bytearray(r.data)
            rsc_bytes[mip.offset:mip.offset + mip.size] = new_mip
            rsc_bytes[pal.offset:pal.offset + pal.size] = new_pal
            used, slot = s.write(arc, lvl.rsc_name, bytes(rsc_bytes),
                                 "replace texture %s" % info["name"])
            s._drop_level(arc)
            s.note("replaced texture %s in %s" % (info["name"], arc))
            return self._send(200, dict(ok=True, name=info["name"],
                                        width=w, height=h, used=used, slot=slot))

        if route == "level_music_set":
            # the level editor's song select: the level's own music list with the picked streams (_level_music_set)
            known = {r["name"].lower() for r in self._stream_rows()}
            try:
                fn, done, notes = _level_music_set(s, body.get("archive") or "", body.get("rows") or [],
                                                   body.get("area") or None, known=known)
            except Exception as ex:                         # noqa: BLE001
                return self._send(400, {"error": str(ex)})
            return self._send(200, dict(ok=True, file=fn, changed=done, notes=notes))

        if route == "load_hold_set":
            # Level > Load screen: the level's .lsh gets MinLoadTime; the PS2's executable the code mod that reads it
            # (PS2 side), the Xbox recomp the seconds in rdrstudio_hooks.cfg
            from . import loadhold as _lh, hookmods as _hk
            arc = body.get("archive") or ""
            try:
                out = _lh.set_time(s, arc, body.get("seconds") or 0)
            except Exception as ex:                         # noqa: BLE001
                return self._send(400, {"error": str(ex)})
            notes = []
            de = _data_editor_for(s)
            if de is not None:
                try:
                    _hk.write_xbox(de)
                except Exception as ex:                     # noqa: BLE001
                    notes.append("The Xbox recomp's copy of the time was not written: %s" % ex)
                if not s._xbox_side():
                    try:
                        log = []
                        if de._apply_lineup_mod(log.append):
                            notes.append("The PS2 game's executable was given the load screen code.")
                        notes += [l.strip() for l in log if l.strip()]
                    except Exception as ex:                 # noqa: BLE001
                        notes.append("The PS2 game's executable gets the load screen code at the next Sync to PS2 "
                                     "(not now: %s)" % ex)
            s.note("load screen time of %s: %g s" % (arc, out.get("seconds") or 0))
            return self._send(200, dict(out, ok=True, notes=notes))

        if route == "anim_smooth_loop":
            # An animation you added, made to loop without a jump (animnew.smooth_loop; 2026-12-18, the user's load
            # screen dance "resets to its start point each loop"). Your own added ones only: the game's clips are
            # compressed and loop already.
            from . import animnew as AN
            from . import doorwork as _DW
            arc, name = body.get("archive"), (body.get("name") or "").lower()
            de = _data_editor_for(s)
            mine = {n.lower() for n in (AN.added(de.home).get(str(arc).upper()) or [])} if de is not None else set()
            try:
                if name not in mine:
                    raise AN.NewAnimError("%s is not an animation you added: only those can be smoothed here" % name)
                raw = _DW._read(s, arc, name)
                if raw is None:
                    raise AN.NewAnimError("%s is not in %s" % (name, arc))
                if len(raw) < 17 or raw[16] != 0:
                    raise AN.NewAnimError("%s is stored compressed: only a Studio-made animation can be smoothed" % name)
                data, rep = AN.smooth_loop(raw, in_place=body.get("in_place", True) is not False)
            except AN.NewAnimError as ex:
                return self._send(200, dict(ok=False, error_text=str(ex)))
            if body.get("dry"):
                import base64 as _b64
                return self._send(200, dict(ok=True, dry=True, data_b64=_b64.b64encode(data).decode("ascii"), **rep))
            _DW._put(s, arc, name, data, "smooth loop %s" % name, s.journal.new_group())
            try:
                s._side_cache_clear()
            except Exception:                               # noqa: BLE001
                pass
            s.note("%s: %s %s" % (arc, name, rep.get("loop_note", "")))
            return self._send(200, dict(ok=True, name=name, **rep))
        if route == "anim_delete":
            # an animation the Studio added taken out of the mod (animnew.delete); first asked: where it is still used
            from . import animnew as _AN
            arc, name = body.get("archive") or "", body.get("name") or ""
            try:
                if not body.get("force"):
                    used = _AN.uses(s, arc, name)
                    if used:
                        return self._send(200, {"ok": False, "uses": used})
                    return self._send(200, {"ok": False, "uses": []})
                where = _AN.delete(s, arc, name)
                def _has(g):
                    try:
                        return bool(g.archive(arc).find(name))
                    except Exception:                       # noqa: BLE001
                        return False
                on_disc = _has(s.game) and not _has(s.vanilla) if getattr(s, "game", None) is not None else False
            except Exception as ex:                         # noqa: BLE001
                return self._send(400, {"error": str(ex)})
            s.note("%s: added animation %s deleted" % (arc, name))
            return self._send(200, {"ok": True, "where": where, "on_disc": on_disc})

        if route == "load_show_sounds_set":
            # Level > Load screen > Sounds: one animation's sounds (a level copy of the clip with them, loadhold.set_sounds)
            from . import loadhold as _lh
            try:
                out = _lh.set_sounds(s, body.get("archive") or "", body.get("key") or "", body.get("events") or [])
            except Exception as ex:                         # noqa: BLE001
                return self._send(400, {"error": str(ex)})
            s.note("load screen sounds of %s: %s" % (body.get("archive"), body.get("key")))
            return self._send(200, out)

        if route == "load_show_set":
            # Level > Load screen: character (any; own_pose for the game's seven), loop / end animation, name
            from . import loadhold as _lh
            arc = body.get("archive") or ""
            try:
                out = _lh.apply(s, arc, code=body.get("code") or None, loop=body.get("loop") or None,
                                end=body.get("end") or None, name=body.get("name"),
                                own_pose=bool(body.get("own_pose")), weapon=body.get("weapon") or None,
                                wanims=body.get("wanims") or None,
                                pose_weapon=body.get("pose_weapon", True) is not False,
                                scene=body.get("scene") or None,
                                lines=body.get("lines"), line_gap=float(body.get("line_gap") or 0),
                                line_scale=float(body.get("line_scale") or 0),
                                extras=body.get("extras"))
            except Exception as ex:                         # noqa: BLE001
                return self._send(400, {"error": str(ex)})
            de = _data_editor_for(s)
            if de is not None:                               # the recomp: the level's own character, loaded as well
                try:
                    from . import hookmods as _hk
                    _hk.write_xbox(de)
                except Exception:                           # noqa: BLE001
                    pass
            if de is not None and not s._xbox_side():        # the face guard (codemods_loadhold) onto the PS2 disc
                try:
                    de._apply_lineup_mod(lambda *_a: None)
                except Exception:                           # noqa: BLE001
                    pass
            s.note("load screen of %s: %s, %s / %s" % (arc, out.get("char_code"), out.get("anim_loop"),
                                                       out.get("anim_end")))
            return self._send(200, dict(out, ok=True))

        if route == "load_anims_set":
            # Level > Load screen: the level's load show loop and end animations (loadhold.poses)
            from . import loadhold as _lh
            arc = body.get("archive") or ""
            try:
                out = _lh.set_anims(s, arc, body.get("loop") or "", body.get("end") or "")
            except Exception as ex:                         # noqa: BLE001
                return self._send(400, {"error": str(ex)})
            s.note("load screen animations of %s: %s / %s" % (arc, out.get("anim_loop"), out.get("anim_end")))
            return self._send(200, dict(out, ok=True))

        if route == "load_character_set":
            # Level > Load screen: the level's load show character (one the game ships, loadhold.presets)
            from . import loadhold as _lh
            arc = body.get("archive") or ""
            try:
                out = _lh.set_character(s, arc, body.get("code") or "")
            except Exception as ex:                         # noqa: BLE001
                return self._send(400, {"error": str(ex)})
            s.note("load screen character of %s: %s" % (arc, out.get("character")))
            return self._send(200, dict(out, ok=True))

        if route == "stream_import":
            # Replace one song/ambience stream with a WAV. M13.
            #
            # Streams are stored RAW -- 0 of 8,361 entries in STREAMS.DAT are
            # compressed -- so unlike a .tbl or a .csv, length here really is
            # size and there is no deflate surprise. What there is instead is
            # almost no room: the median entry has 512 spare bytes, 2,064 have
            # ZERO, and the two biggest (endcredits_xbox at 26 MB) have none.
            # So a replacement is bounded by the slot it is going into, and
            # the honest thing is to say by how much BEFORE writing.
            from . import stm
            import base64
            arc = body.get("archive") or "STREAMS.DAT"
            name = body.get("name")
            if not name:
                return self._send(400, {"error": "this needs a stream name"})
            try:
                wav = base64.b64decode(body.get("wav_b64") or "")
            except Exception as ex:
                return self._send(400, {"error": "bad wav_b64: %s" % ex})
            # Game: Xbox picked: the Xbox game's stream (stream0..4.dat) is the one replaced -- its slot is the
            # limit. Into the mod's streams.dat/ as <name>.stm when the PS2 has the stream with room for it too (both
            # games get it: the Xbox build writes it into its slot, the PS2 build into STREAMS.DAT), else as
            # <name>.xstm, the Xbox's alone (2026-11-30)
            xside = s._xbox_side()
            ps2_entry = None
            try:
                if xside:
                    entry = _side_disc(s).archive("STREAMS.DAT").find(name)
                    try:
                        ps2_entry = s.disc.archive(arc).find(name)
                    except Exception:                       # noqa: BLE001
                        ps2_entry = None
                else:
                    dave = s.disc.archive(arc)
                    entry = dave.find(name)
            except Exception as ex:
                return self._send(404, dict(error=str(ex)))

            given_stm = None
            if body.get("stm_b64"):
                # a finished .stm (the loop editor's: its loop start AND end, made by de_x_stm_make) -- as it is
                try:
                    given_stm = base64.b64decode(body["stm_b64"])
                    h = stm.parse_header(given_stm)
                except Exception as ex:                     # noqa: BLE001
                    return self._send(400, {"error": "not a stream: %s" % ex})
                rate = h["rate"]
                chans = [range(h["data_size"] * 2 // max(1, h["channels"]))] * max(1, h["channels"])
            else:
                try:
                    rate, chans = stm.from_wav(wav)
                except Exception as ex:
                    return self._send(400, {"error": "%s" % ex})
            if rate not in (48000, 24000, 12000):
                # Said plainly rather than resampled silently. The driver
                # compares this field against exactly these three and rejects
                # anything else, so a 44.1k WAV -- which is what most tools
                # produce -- would make a file the game will not load.
                return self._send(400, {
                    "error": "the driver accepts 48000, 24000 or 12000 Hz "
                             "only, and this WAV is %d Hz." % rate,
                    "fix": "Resample it to 24000 Hz (what most of the disc "
                           "uses) or 48000 Hz before importing. This will not "
                           "resample for you: doing it silently would hide a "
                           "choice that changes how the music sounds."})

            loop_at = body.get("loop_at")
            if given_stm is not None:
                out = given_stm
                loop_at = h["loop_point"] or None
            else:
                try:
                    out = stm.encode(chans, rate,
                                     loop_at=None if loop_at is None
                                     else int(loop_at))
                except ValueError as ex:
                    return self._send(400, {"error": "%s" % ex})

            fits = len(out) <= entry.slot
            plan = dict(
                name=name, archive=arc,
                bytes_before=entry.size_full, bytes_after=len(out),
                slot=entry.slot, headroom=entry.slot - len(out),
                fits=fits, rate=rate, channels=len(chans),
                seconds=round(len(chans[0]) / float(rate), 2),
                looped=loop_at is not None,
                undo=dict(steps=1))
            both = bool(xside and ps2_entry is not None and len(out) <= ps2_entry.slot)
            if xside:
                plan["games"] = "both" if both else "xbox"
                plan["ps2_slot"] = ps2_entry.slot if ps2_entry is not None else None
            if not fits:
                return self._send(200, dict(
                    ok=False, plan=plan,
                    problem=dict(
                        code="slot_overflow",
                        message="%s needs %d bytes and its slot is %d -- %d "
                                "over." % (name, len(out), entry.slot,
                                           len(out) - entry.slot),
                        fix="Use a shorter clip, or the same length at a "
                            "lower rate. Streams are stored uncompressed, so "
                            "seconds map straight to bytes: this slot holds "
                            "about %.1f s at %d Hz %s."
                            % (entry.slot / float(rate * len(chans) / 2.0),
                               rate,
                               "stereo" if len(chans) == 2 else "mono"),
                        detail="")))
            if body.get("dry"):
                return self._send(200, dict(ok=True, dry=True, plan=plan))

            if xside:
                # the Xbox's copy always (<name>.xstm: the Xbox build takes it over a .stm), the PS2's too when it
                # fits there -- one undo step
                grp = s.journal.new_group()
                xname = name[:-4] + ".xstm" if name.lower().endswith(".stm") else name + ".xstm"
                used, _sl = s._xbox_write(arc, xname, out, "replace Xbox stream %s" % name, grp)
                slot = entry.slot
                try:
                    _data_editor_for(s).ps2_waiting_set(arc, xname, on=False)    # the PS2 build leaves it out
                except Exception:                           # noqa: BLE001
                    pass
                if both:
                    s.write(arc, name, out, "replace stream %s" % name, grp)
            else:
                used, slot = s.write(arc, name, out,
                                     "replace stream %s" % name)
            s.note("%s :: replaced %s (%d/%d bytes, %.2fs %dHz %s%s)"
                   % (arc, name, used, slot, plan["seconds"], rate,
                      "stereo" if len(chans) == 2 else "mono",
                      ", looped" if loop_at is not None else ""))
            return self._send(200, dict(ok=True, applied=True, plan=plan,
                                        used=used, slot=slot))

        if route == "weapon_model_import":
            # Stats > Weapons & stats > Weapon model: a .mod (the PS2's) or .xmod (the Xbox's, made the PS2's) put
            # over the weapon's model, in EVERY archive copy (as weapon_import below): each slot is checked first and
            # nothing is written unless it fits them all. `dry` defaults to TRUE, as weapon_import's.
            import base64 as _b64
            import sys as _sys
            from .dataeditor import _LIB
            if _LIB not in _sys.path:
                _sys.path.insert(0, _LIB)
            from rdrformats import mod as _modfmt
            target = body.get("target")
            fname = (body.get("filename") or "").strip()
            dry = body.get("dry", True)
            if not target or not body.get("data"):
                return self._send(200, dict(ok=False, dry=bool(dry), written=False, problem=dict(
                    message="this needs the weapon's model and a .mod or .xmod file.",
                    fix="Pick a weapon, then Import .mod / .xmod.")))
            try:
                data = _b64.b64decode(body["data"])
            except Exception:                                   # noqa: BLE001
                return self._send(400, {"error": "the file did not arrive whole"})
            notes = []
            if fname.lower().endswith(".xmod"):
                try:
                    data, notes = _weapon_model_convert(s.disc, data, target, False)
                except Exception as ex:                         # noqa: BLE001
                    return self._send(200, dict(ok=False, dry=bool(dry), written=False, problem=dict(
                        message="%s could not be made the PS2's: %s" % (fname, ex),
                        fix="Is it an Xbox .xmod (a model, not a bundle .xrsc)?")))
            try:
                m = _modfmt.read(data)
                tris = sum(len(prim.triangles()) for pk in m.packets() for prim in pk.primitives)
            except Exception as ex:                             # noqa: BLE001
                return self._send(200, dict(ok=False, dry=bool(dry), written=False, problem=dict(
                    message="%s is not a model the Studio can read: %s" % (fname or "the file", ex),
                    fix="Export a .mod or .xmod from the Blender add-on or another weapon.")))
            copies = list(s.disc.locate(target))
            if not copies:
                return self._send(200, dict(ok=False, dry=bool(dry), written=False, problem=dict(
                    message="the working disc has no %s." % target, fix="Pick another weapon.")))
            from . import modimport as _mi
            too_small, stored = [], None
            for ca in copies:
                ce = s.disc.archive(ca).find(target)
                need = _mi.stored_size(data, compressed=ce.compressed)
                stored = need if stored is None else max(stored, need)
                if need > ce.slot:
                    too_small.append((ca, ce.slot, need))
            plan = dict(target=target, copies=len(copies), bytes=len(data), stored=stored,
                        slot=min(s.disc.archive(ca).find(target).slot for ca in copies), notes=notes,
                        triangles=tris)
            if too_small:
                ca, cslot, need = min(too_small, key=lambda t: t[1])
                return self._send(200, dict(ok=False, dry=bool(dry), written=False, plan=plan, problem=dict(
                    code="slot_overflow",
                    message="this model needs %d bytes but the copy in %s only has %d." % (need, ca, cslot),
                    fix="Use a smaller model (fewer triangles), or a New weapon with its own model.")))
            if dry:
                return self._send(200, dict(ok=True, dry=True, written=False, plan=plan))
            grp = s.journal.new_group()
            with s.journal.batch():
                for ca in copies:
                    used, slot = s.write(ca, target, data, "import weapon model %s (%s)" % (target, fname), grp)
            s.note("imported %s over %s in %d archive copies" % (fname, target, len(copies)))
            return self._send(200, dict(ok=True, dry=False, written=True, plan=plan,
                                        message="%s is now %s, in all %d copies on the working disc." % (
                                            target, fname, len(copies)),
                                        next="Press Play to see it (Build (Xbox) for the Xbox game). Ctrl+Z undoes it."))

        if route == "weapon_import":
            # M15: an OBJ becomes a weapon model. Plans and refuses here; the
            # repoint half is REQ-045 and is not in this build.
            #
            # `dry` DEFAULTS TO TRUE on this route. studio.py's older routes
            # read `bool(body.get("dry"))`, so an omitted flag means WRITE,
            # while routes2/api.is_dry reads the same absence as DRY. The two
            # halves of this file disagree, and the losing side of that
            # disagreement is a model silently overwritten. So this one takes
            # the safe reading AND states which it took in every response --
            # `dry` and `written` are always present, so a caller can never
            # be left guessing whether anything happened.
            from . import api, modimport
            arc = body.get("archive") or modimport.WEAPON_ARCHIVE
            target = body.get("target") or body.get("name")
            if not target:
                return self._send(200, api.Refusal(
                    "bad_request", "this needs the model to import over, as "
                    "`target`.", fix="Pick a weapon first.").body())
            obj_text = body.get("obj")
            if not obj_text:
                return self._send(200, api.Refusal(
                    "bad_request", "this needs the .obj text, as `obj`.",
                    fix="Choose an .obj file to import.").body())
            dry = body.get("dry", True)

            try:
                plan, problem, data = modimport.plan(
                    s.disc, obj_text, target, archive=arc,
                    material=body.get("material") or "imported",
                    texture=body.get("texture") or "westgun",
                    # No tick-box any more: sharing is a WARNING in the UI
                    # (plan.shared_by names who changes), not a gate.
                    allow_shared=bool(body.get("allow_shared", True)))
            except modimport.ImportRefused as ex:
                return self._send(200, dict(ok=False, dry=bool(dry),
                                            written=False,
                                            problem=ex.as_problem()))
            except Exception as ex:
                return self._send(404, dict(error=str(ex)))

            if problem is not None:
                # The plan still rides along: "it does not fit" with no number
                # is not something a user can act on, and openSheet needs a
                # plan present or it renders an unpressable button.
                return self._send(200, dict(ok=False, dry=bool(dry),
                                            written=False, plan=plan,
                                            problem=problem))
            if dry:
                return self._send(200, dict(ok=True, dry=True, written=False,
                                            plan=plan))

            # `data` is what plan() costed -- not a rebuild. If the two ever
            # diverged, the bytes checked against the slot would not be the
            # bytes written to it.
            # Every level archive carries its own identical copy of each
            # weapon model (62 of them + SWAT.DAT, measured), and the level
            # being played may read its own. So the import goes into EVERY
            # copy, all-or-nothing: each slot is checked before any byte moves.
            copies = [a for a in s.disc.locate(plan["target"])] or [arc]
            too_small = []
            for ca in copies:
                ce = s.disc.archive(ca).find(plan["target"])
                if plan["stored"] > ce.slot:
                    too_small.append((ca, ce.slot))
            if too_small:
                ca, cslot = min(too_small, key=lambda t: t[1])
                return self._send(200, dict(
                    ok=False, dry=False, written=False, plan=plan,
                    problem=dict(
                        code="slot_overflow",
                        message="this model needs %d bytes packed but the copy "
                                "in %s only has %d." % (plan["stored"], ca, cslot),
                        fix="Reduce the model's triangle count.", detail="")))
            grp = s.journal.new_group()
            with s.journal.batch():
                for ca in copies:
                    used, slot = s.write(ca, plan["target"], data,
                                         "import weapon model %s" % plan["target"],
                                         grp)
            s.note("%s :: imported %s into %d archive copies (%d tris, %d/%d bytes packed)"
                   % (arc, plan["target"], len(copies), plan["triangles"], used, slot))
            who = plan.get("weapons_affected") or []
            return self._send(200, dict(
                ok=True, dry=False, written=True, applied=True, plan=plan,
                used=used, slot=slot,
                message="Done: %s now has your shape (%d triangles, %d of %d "
                        "bytes used)%s." % (
                            plan["target"], plan["triangles"], used, slot,
                            "; changes %d weapons: %s" % (
                                len(who), ", ".join(who)) if len(who) > 1
                            else ""),
                next="Next: press Boot test in the top bar (or run RDR_MODDED.iso "
                     "in PCSX2) to see it. Ctrl+Z undoes this."))

        if route == "xsound_bank_use":
            # the picked sounds of a bank's plan (xsound_bank_plan) in, one after another (each as xsound_use):
            # quality "xbox" (at least 32 kHz, the bank grows), "own" (the PS2 sound's own rate, the bank grows as
            # much as the Xbox's is longer) or "fit" (each in its own slot, the rate down to fit: the bank keeps its
            # size). One undo step; dry: the numbers only.
            from . import xsound
            arc = "BANKS.DAT"
            name = body.get("name")
            want = {int(i) for i in (body.get("indexes") or [])}
            quality = body.get("quality") or "xbox"
            try:
                bank = _xbox_bank(s, name)
                data = _bank_read(s, arc, name)
                hd = _bank_read(s, arc, name[:-3] + ".hd")
                plan = [e for e in xsound.pair_plan(_bank_csv(s, name), hd, bank) if e["index"] in want]
            except Exception as ex:                            # noqa: BLE001
                return self._send(200, {"ok": False, "error": str(ex)})
            if not plan:
                return self._send(200, {"ok": False, "error": "nothing picked"})
            from . import vag
            snds = vag.sounds_with_rates(data, hd)
            rates = {sd["index"]: sd["rate"] for sd in snds}
            try:
                room, tight = _bank_room(s, name)
            except Exception:                                  # noqa: BLE001
                room, tight = None, None
            orig_data, orig_hd = data, hd
            sounds = {}
            for e in plan:
                try:
                    sounds[e["index"]] = bank.sound(e["xbox_keys"], 0)
                except Exception as ex:                        # noqa: BLE001
                    skipped_one = {"name": e["name"], "error": str(ex)}
                    sounds[e["index"]] = skipped_one
            forced = {}
            if quality == "budget" and room is not None:
                # "Fit the game's own bank size": the picked sounds share what the bank may hold (the game's own size,
                # and the room its tightest level leaves -- none for snd_00..03) with what the other sounds take
                slots = {sd["index"]: sd["blocks"] * vag.BLOCK for sd in snds}
                picked = [e for e in plan if not isinstance(sounds[e["index"]], dict)]
                others = len(data) - sum(slots[e["index"]] for e in picked)
                budget = room["limit"] - others
                items = []
                for e in picked:
                    fr, xr = sounds[e["index"]]
                    items.append((len(xsound.prepare_mono(fr, xr)), xr, xsound.best_rate(rates.get(e["index"]), xr)))
                if budget < 16 * 2 * len(items):
                    return self._send(200, {"ok": False, "error": (
                        "The sounds not ticked already take more than the game's own %s size (%d KB now, the game's "
                        "%d KB): sounds put in earlier made it bigger. Tick those too (they get shared out with the "
                        "rest), or undo the earlier change (Ctrl+Z) first." % (name, len(data) // 1024,
                                                                              room["stock"] // 1024))})
                for _try in range(8):
                    rs = xsound.budget_rates(items, budget)
                    forced = {e["index"]: r for e, r in zip(picked, rs)}
                    need = sum(xsound.adpcm_bytes(n, xr, r) for (n, xr, w), r in zip(items, rs))
                    if need <= budget:
                        break
                    budget -= max(1024, need - budget)
            for _pass in range(3):
                data, hd, done, skipped = orig_data, orig_hd, [], []
                for e in plan:
                    snd = sounds[e["index"]]
                    if isinstance(snd, dict):
                        skipped.append(snd)
                        continue
                    frames, xrate = snd
                    try:
                        if quality == "budget":
                            data, hd, rep = xsound.put_sound(data, hd, e["index"], frames, xrate, grow=True,
                                                             grow_max=1 << 24, rate=forced.get(e["index"]),
                                                             shrink=True)
                        else:
                            data, hd, rep = xsound.put_sound(data, hd, e["index"], frames, xrate,
                                                             grow=quality != "fit",
                                                             rate=None if quality == "xbox" else rates.get(e["index"]))
                        done.append(dict(rep, name=e["name"], xbox_name=e["xbox_name"]))
                    except Exception as ex:                    # noqa: BLE001
                        skipped.append({"name": e["name"], "error": str(ex)})
                if quality != "budget" or room is None or len(data) <= room["limit"]:
                    break
                forced = {k: max(6000, int(r * 0.95)) for k, r in forced.items()}     # a little over: all down 5%
            rep = {"name": name, "done": done, "skipped": skipped, "bank_before": len(orig_data),
                   "bank_bytes": len(data), "grows": len(data) - len(orig_data), "quality": quality,
                   "stock_bytes": room["stock"] if room else None, "limit": room["limit"] if room else None,
                   "over_limit": (len(data) - room["limit"]) if room else None, "tight": tight}
            if body.get("dry") or not done:
                return self._send(200, dict(rep, ok=bool(done), dry=True,
                                            error=None if done else "none of them could go in"))
            grp = s.journal.new_group()
            label = "%s: %d sound(s) from the Xbox" % (name, len(done))
            s.write(arc, name, data, label, grp)
            s.write(arc, name[:-3] + ".hd", hd, label, grp)
            s.note("%s: %d sound(s) from the Xbox (%s), the bank %d -> %d bytes"
                   % (name, len(done), quality, len(orig_data), len(data)))
            return self._send(200, dict(rep, ok=True, written=True))

        if route == "xsound_import_wav":
            # Media > Audio with Game: Xbox picked, "replace": a WAV in place of an Xbox sound (its keys; a stereo pair
            # gets it on both sides), Xbox ADPCM at the WAV's rate (at most 48 kHz), mono -> the mod's Xbox bank
            import base64
            import numpy as np
            from . import vag, xsound
            name = body.get("name")
            keys = [int(k) for k in (body.get("keys") or [])]
            try:
                wav = base64.b64decode(body.get("wav_b64") or "")
                pcm, rate = vag.from_wav(wav)
                bank = _xbox_bank(s, name, mod=True)
                xh, xb = _xbox_mod_bank_data(s, name) or _xbox_bank_files(s, name)
            except Exception as ex:                            # noqa: BLE001
                return self._send(200, {"ok": False, "error": str(ex)})
            if not keys or any(k not in {sp["lo"] for sp in bank.splits} for k in keys):
                return self._send(200, {"ok": False, "error": "the Xbox bank has no sound at key(s) %s" % keys})
            a = np.asarray(pcm, np.float64)
            if rate > 48000:
                a, rate = xsound.resample(a, rate, 48000), 48000
            nh, nb = xsound.replace_splits(xh, xb, {k: (a, int(rate)) for k in keys})
            rep = {"name": name, "keys": keys, "rate": int(rate), "secs": round(len(a) / rate, 3)}
            if body.get("dry"):
                return self._send(200, dict(rep, ok=True, dry=True))
            _xbox_bank_write(s, name, nh, nb, "%s keys %s from a WAV" % (name, ", ".join(str(k) for k in keys)))
            return self._send(200, dict(rep, ok=True, written=True))

        if route == "xsound_from_ps2":
            # Media > Audio with Game: Xbox picked, "ps2" on a sound: the PS2 game's own sound #index in place of the
            # Xbox sound(s) at keys (a stereo pair: both sides get it) -- Xbox ADPCM, at the PS2 sound's rate, every
            # variant of those splits; written to the mod's Master folder (<bank>.xhd / .xbd: the Xbox build gives
            # them to the Xbox game as loose files). xsound.replace_splits keeps the bank's other sounds as they are.
            # One undo step. (2026-11-30)
            import numpy as np
            from . import vag, xsound
            name = body.get("name")
            idx = int(body.get("index", 0))
            keys = [int(k) for k in (body.get("keys") or [])]
            if not keys:
                return self._send(200, {"ok": False, "error": "pick the Xbox sound it goes in place of"})
            try:
                bank = _xbox_bank(s, name, mod=True)
                xh, xb = _xbox_mod_bank_data(s, name) or _xbox_bank_files(s, name)
                data = s.vanilla.read("BANKS.DAT", name)
                hd = s.vanilla.read("BANKS.DAT", name[:-3] + ".hd")
                sd = vag.sounds_with_rates(data, hd)[idx]
            except Exception as ex:                            # noqa: BLE001
                return self._send(200, {"ok": False, "error": str(ex)})
            have = {sp["lo"] for sp in bank.splits}
            if any(k not in have for k in keys):
                return self._send(200, {"ok": False, "error": "the Xbox bank has no sound at key(s) %s" % keys})
            pcm = np.array(vag.decode(data, sd["offset"], sd["blocks"] * vag.BLOCK), np.float64)
            rate = int(sd["rate"] or 22050)
            nh, nb = xsound.replace_splits(xh, xb, {k: (pcm, rate) for k in keys})
            rep = {"name": name, "index": idx, "keys": keys, "rate": rate, "secs": round(len(pcm) / rate, 3),
                   "xbd_before": len(xb), "xbd_bytes": len(nb)}
            if body.get("dry"):
                return self._send(200, dict(rep, ok=True, dry=True))
            _xbox_bank_write(s, name, nh, nb, "%s #%d into the Xbox's keys %s"
                             % (name, idx, ", ".join(str(k) for k in keys)))
            s.note("%s: the PS2's sound %d in the Xbox bank at keys %s (%d Hz)" % (name, idx, keys, rate))
            return self._send(200, dict(rep, ok=True, written=True))

        if route == "xsound_use":
            # Media > Audio: an Xbox sound in place of one PS2 sound (2026-11-30: the Xbox's Scorpion on the PS2). As
            # sound_import, in place -- the bank is a flat run of blocks and the .hd holds absolute offsets, so the
            # new sound fits the old one's slot: made mono (a stereo pair mixed), resampled to the highest rate that
            # fits (at most the Xbox's own), SPU-ADPCM encoded, ended with the sound's own terminator block; the .hd
            # given that rate (its Vagi record, in place). One undo step.
            import struct
            import numpy as np
            from . import vag, xsound
            arc = "BANKS.DAT"
            name = body.get("name")
            idx = int(body.get("index", 0))
            keys = [int(k) for k in (body.get("keys") or [])]
            variant = int(body.get("variant") or 0)
            try:
                bank = _xbox_bank(s, name)
                frames, xrate = bank.sound(keys, variant)
                data = _bank_read(s, arc, name)
                hd = _bank_read(s, arc, name[:-3] + ".hd")
            except Exception as ex:                            # noqa: BLE001
                return self._send(200, {"ok": False, "error": str(ex)})
            # the bank grows only as far as the PS2's fullest level that loads it has room (_bank_room: none for
            # snd_00..03 -- Ranch fills sound memory to the last byte); past that the rate comes down
            try:
                room, tight = _bank_room(s, name)
                grow_max = max(0, room["limit"] - len(data))
            except Exception:                                  # noqa: BLE001
                room, tight, grow_max = None, None, xsound.GROW_MAX
            try:
                out, new_hd, rep = xsound.put_sound(data, hd, idx, frames, xrate,
                                                    grow=body.get("grow", True) is not False, grow_max=grow_max)
            except xsound.PutError as ex:
                return self._send(200, {"ok": False, "error": str(ex)})
            rep = dict(rep, name=name, tight=tight, limit=room["limit"] if room else None,
                       over_limit=(len(out) - room["limit"]) if room else None)
            if body.get("dry"):
                return self._send(200, dict(rep, ok=True, dry=True))
            grp = s.journal.new_group()
            label = "%s #%d from the Xbox (%s)" % (name, idx, ", ".join(str(k) for k in keys))
            s.write(arc, name, out, label, grp)
            s.write(arc, name[:-3] + ".hd", new_hd, label, grp)
            s.note("%s: sound %d replaced by the Xbox's keys %s (%d bytes, %d Hz%s)"
                   % (name, idx, keys, rep["encoded_bytes"], rep["rate"],
                      ", the bank %d bytes longer" % rep["grows"] if rep["grows"] else ""))
            return self._send(200, dict(rep, ok=True, written=True))

        if route == "sound_import":
            # Replace one sound in a bank with a WAV.
            #
            # Patched in place, so the re-encoded sound must fit the slot the
            # original occupied -- the bank is a flat run of blocks and the
            # `.hd` holds absolute offsets into it, so moving anything would
            # invalidate every later sound.
            from . import vag
            arc = body.get("archive") or "BANKS.DAT"
            name = body.get("name")
            idx = int(body.get("index", 0))
            import base64
            try:
                wav = base64.b64decode(body.get("wav_b64") or "")
            except Exception as ex:
                return self._send(400, {"error": "bad wav_b64: %s" % ex})
            try:
                data = _bank_read(s, arc, name)
            except Exception as ex:
                return self._send(404, dict(error=str(ex)))
            hd = None
            try:
                hd = _bank_read(s, arc, name[:-3] + ".hd")
            except Exception:
                pass
            snds = vag.sounds_with_rates(data, hd)
            if not 0 <= idx < len(snds):
                return self._send(404, {"error": "sound %d of %d"
                                                 % (idx, len(snds))})
            try:
                samples, in_rate = vag.from_wav(wav)
            except vag.VagError as ex:
                return self._send(400, {"error": str(ex)})
            enc = vag.encode(samples)
            slot = snds[idx]["blocks"] * vag.BLOCK
            rep = dict(name=name, index=idx, slot_bytes=slot,
                       encoded_bytes=len(enc), spare=slot - len(enc),
                       wav_rate=in_rate, plays_at=snds[idx]["rate"],
                       samples=len(samples))
            if len(enc) > slot:
                return self._send(400, dict(
                    rep, ok=False,
                    error="the encoded sound needs %d bytes of a %d-byte slot "
                          "(over by %d). Shorten the clip: a bank is patched "
                          "in place and the .hd holds absolute offsets, so "
                          "nothing may grow." % (len(enc), slot, len(enc) - slot)))
            if body.get("dry"):
                return self._send(200, dict(rep, ok=True, dry=True))
            out = bytearray(data)
            off = snds[idx]["offset"]
            out[off:off + len(enc)] = enc
            # Pad the remainder with silent END blocks so the voice stops
            # rather than running into whatever the old sound left behind.
            pad = off + len(enc)
            while pad + vag.BLOCK <= off + slot:
                blk = bytearray(vag.BLOCK)
                blk[1] = vag.FLAG_END
                out[pad:pad + vag.BLOCK] = blk
                pad += vag.BLOCK
            used, arc_slot = s.write(arc, name, bytes(out),
                                     "sound %s #%d from WAV" % (name, idx))
            s.note("%s: replaced sound %d (%d bytes of %d)"
                   % (name, idx, len(enc), slot))
            return self._send(200, dict(rep, ok=True, written=True,
                                        used=used, archive_slot=arc_slot))

        # ------------------------------------------------------- game rules
        # progression.py patches the Dave directly, which would leave the
        # undo history blind to the edit. `_ProgressionDisc` gives it the two
        # methods it actually uses and routes the patch through s.write, so
        # these edits journal and revert like every other write in the tool.
        if route in ("progression_mission", "progression_unlockable",
                     "progression_bhunter"):
            from . import progression
            dry = body.get("dry", True) is not False
            row = int(body["row"])
            if route == "progression_mission":
                label = "levelflow.csv row %d: %s = %s" % (
                    row, body["key"], body["value"])
            elif route == "progression_unlockable":
                label = "unlockables.csv row %d: %s = %s" % (
                    row, body["key"], body["value"])
            else:
                label = "levelflow.csv row %d: BHunter health/dead-eye" % row
            disc = _ProgressionDisc(s, label)
            try:
                if route == "progression_mission":
                    out = progression.set_mission_field(
                        disc, row, body["key"], body["value"], dry=dry)
                elif route == "progression_unlockable":
                    out = progression.set_unlockable_field(
                        disc, row, body["key"], body["value"], dry=dry)
                else:
                    out = progression.set_bhunter_knobs(
                        disc, row, health=body.get("health"),
                        deadeye=body.get("deadeye"), dry=dry)
            except progression.WriteRefused as ex:
                # Verbatim. These messages are written for the developer and already
                # say what to do instead; rewording them here loses that.
                return self._send(400, {"error": str(ex)})
            if out.get("written"):
                s.note(label)
            return self._send(200, out)

        if route == "campaign_cell":
            from . import campaign
            fname = campaign.FILES[body["file"]]
            data = s.disc.read("SWAT.DAT", fname)
            new = campaign.set_cell(data, int(body["row"]), int(body["col"]),
                                    body["value"])
            used, slot = s.write("SWAT.DAT", fname, new,
                                 "%s row %s col %s = %s"
                                 % (fname, body["row"], body["col"], body["value"]))
            return self._send(200, dict(ok=True, used=used, slot=slot))

        if route == "unlock_all":
            from . import campaign
            fname = campaign.FILES["unlockables"]
            data = s.disc.read("SWAT.DAT", fname)
            new, changed = campaign.unlock_all(data, body.get("type") or None)
            if not changed:
                return self._send(200, dict(ok=True, changed=0,
                                            note="already all unlocked"))
            used, slot = s.write("SWAT.DAT", fname, new,
                                 "unlock %d entries" % changed)
            s.note("unlocked %d entries in unlockables.csv" % changed)
            return self._send(200, dict(ok=True, changed=changed,
                                        used=used, slot=slot))

        # `group` lets the caller chain the two halves of one character edit:
        # the `.cr` write returns its journal group and the `.swt` write joins
        # it, so "health 400, punch 33" is ONE Ctrl+Z -- which is what the
        # Creatures panel promises. Undo only pops the TRAILING run of a
        # group, so a stale id cannot drag older edits along with it.
        if route == "creature_save":
            return self._send(200, s.edit_creature(
                body["name"], body["changes"],
                everywhere=body.get("everywhere", True),
                dry=bool(body.get("dry")), group=body.get("group")))

        if route == "combat_save":
            return self._send(200, s.edit_swt(
                body["name"], body["changes"],
                everywhere=body.get("everywhere", True),
                dry=bool(body.get("dry")), group=body.get("group")))

        if route == "gun_save":
            return self._send(200, s.edit_gun(
                body["name"], body["changes"],
                everywhere=body.get("everywhere", True),
                dry=bool(body.get("dry"))))

        if route in ("undo", "redo"):
            r = s.undo() if route == "undo" else s.redo()
            return self._send(200, dict(
                ok=bool(r), label=r["label"] if r else None,
                count=r["count"] if r else 0,
                archive=r["archive"] if r else None,
                file=r["file"] if r else None,
                can_undo=s.journal.can_undo, can_redo=s.journal.can_redo))

        if route == "mod_save":
            name = (body.get("name") or "untitled").strip()
            safe = "".join(c for c in name if c.isalnum() or c in " _-").strip()
            safe = safe.replace(" ", "_") or "untitled"
            path = os.path.join(cfg.MODS, safe + ".rdrmod.json")
            s.journal.export(path, name, body.get("notes", ""))
            files = len(s.journal.final_state())
            s.note("saved mod '%s' (%d file(s)) -> %s" % (name, files, path))
            return self._send(200, dict(ok=True, path=path, name=name,
                                        files=files))

        if route == "mod_load":
            path = body["path"]
            doc = read_mod(path)
            applied, failed = apply_mod(doc, s.disc)
            # One autosave for the whole mod. Recording each file individually
            # rewrote the entire session document -- 28 MB on a working session
            # -- once per file, which is what made loading a 650-file mod take
            # 322 seconds against about 6 seconds of real work.
            # Applying a mod is ONE action. It was one journal entry per file,
            # so a 650-file mod was 650 presses of Ctrl+Z while the tool said
            # "Ctrl+Z to undo".
            group = s.journal.new_group()
            with s.journal.batch():
                for a in applied:
                    data = s.disc.archive(a["archive"]).read(a["file"])
                    s.journal.record(a["archive"], a["file"], data,
                                     "apply mod '%s'" % doc.get("name", "?"),
                                     group)
            s._levels = {}
            # Advertise the mod on the front-end Options page. Cosmetic, and
            # deliberately guarded: a list of names must never be able to fail
            # a mod load. Cheap next to the trap described above -- one small
            # archive member read and patched ONCE, not per file.
            # The page is also its own registry (it records what it lists), so
            # this appends rather than replacing. Caveat, because it is real:
            # the patch goes through Dave outside the journal, so an undo or a
            # checkpoint restore will NOT drop the name again. The list
            # over-reports, never under-reports.
            # See 03_Tools/rdrstudio/frontmenu.py.
            # `s.game`, NOT `s.disc`: the disc property falls back to the
            # PRISTINE ISO while PCSX2 holds the working one, so a write
            # through it aims at the vanilla disc. It fails safe today only
            # because vanilla is opened writable=False -- the right outcome by
            # the wrong route, and one flag change away from writing the
            # master. Skip instead, and say so. (Caught by rdr-app on review.)
            game = s.game
            if game is not None:
                try:
                    frontmenu.add_mod(game.archive(frontmenu.ARCHIVE),
                                      doc.get("name") or "untitled")
                except Exception as ex:                       # noqa: BLE001
                    print("  could not list '%s' on the front-end menu: %s"
                          % (doc.get("name"), ex))
            s.note("applied mod '%s': %d file(s), %d failed"
                   % (doc.get("name"), len(applied), len(failed)))
            return self._send(200, dict(ok=not failed, name=doc.get("name"),
                                        notes=doc.get("notes", ""),
                                        applied=applied, failed=failed))

        if route == "revert_file":
            return self._send(200, s.revert_file(body["archive"], body["name"]))

        if route == "checkpoint":
            return self._send(200, s.checkpoint(body.get("label", "")))

        if route == "checkpoint_restore":
            return self._send(200, s.restore_checkpoint(body["path"]))

        if route == "release":
            # Let PCSX2 open the ISO: the Studio's writable handle blocks it
            # (errno 13). hand_over() keeps the Studio out until the file is
            # genuinely free again -- s.close() alone was not enough, because
            # the next request took it straight back.
            s.hand_over()
            s.log.append("[%s] released ISO handles for PCSX2"
                         % time.strftime("%H:%M:%S"))
            return self._send(200, dict(ok=True))

        if route == "rebuild_pending":
            # "Rebuild and play", first half: every archive with queued edits
            # rebuilt once, as a job the page polls (disc_state.rebuild_job).
            from . import dataeditor as _dem0
            if _dem0.DataEditor.pcsx2_running():
                return self._send(200, dict(ok=False, error_text=_dem0.DataEditor.PCSX2_BUSY))
            job = getattr(s, "_rebuild_job", None)
            if job and job.get("state") == "running":
                return self._send(200, dict(ok=True, job=job))
            job = s._rebuild_job = dict(state="running", done=0, total=len(s.pending.archives()),
                                        archive="", error="", rebuilt=[], started=time.time())

            def _run():
                try:
                    def prog(n, total, arc):
                        job.update(done=n, total=total, archive=arc)
                    r = s.rebuild_pending(prog)
                    job.update(state="done", done=len(r), rebuilt=r)
                except Exception as ex:                    # noqa: BLE001
                    job.update(state="error", error=str(ex))
            threading.Thread(target=_run, name="rebuild_pending", daemon=True).start()
            return self._send(200, dict(ok=True, job=job))

        if route == "play":
            # Release, then launch, in that order and from one click. Doing it
            # by hand is a trap: the Studio reclaims the write handle on its
            # next action, so a disc that was free a second ago is locked
            # again by the time the emulator's file dialog opens.
            if not s.pcsx2 or not os.path.exists(s.pcsx2):
                return self._send(400, dict(
                    error="PCSX2 not found at %r" % s.pcsx2))
            if s.pending.archives():
                # Rebuild and play: the queued edits go on the disc first.
                try:
                    s.rebuild_pending()
                except Exception as ex:                    # noqa: BLE001
                    return self._send(500, dict(error="could not rebuild the queued .dat files: %s" % ex))
            s.hand_over()
            try:
                from . import system
                system.start([s.pcsx2, "-fastboot", s.modded_path])
            except Exception as ex:
                return self._send(500, dict(error="could not launch: %s" % ex))
            s.note("released the disc and launched PCSX2")
            return self._send(200, dict(ok=True, launched=True))

        if route == "restore":
            saved, n = s.restore(bool(body.get("clear_mods")), body.get("save", True) is not False,
                                 body.get("save_name") or None, body.get("include_new", True) is not False)
            return self._send(200, dict(ok=True, saved_mod=saved, cleared=n))

        if route == "boot":
            return self._send(200, s.boot_test(body.get("seconds")))

        # Routes added by the 2026-08 redesign. Every one of them dry-runs by
        # default and opens exactly one journal group; see rdrstudio/routes2.py.
        from . import routes2
        if routes2.has_post(route):
            return routes2.handle_post(self, s, route, body)

        from savedata import routes_save
        if routes_save.has_post(route):
            return routes_save.handle_post(self, s, route, body)

        return self._send(404, {"error": "no such route: %s" % route})


def _lan_ip():
    """Best-guess LAN address, for printing a reachable URL."""
    import socket
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))  # no packets sent; just picks a route
        return s.getsockname()[0]
    except Exception:
        return socket.gethostbyname(socket.gethostname())
    finally:
        s.close()


def serve(studio, port=8731, open_browser=True, host="127.0.0.1"):
    Handler.studio = studio
    httpd = ThreadingHTTPServer((host, port), Handler)
    url = "http://127.0.0.1:%d/" % port
    print("RDR Modding Studio")
    print("  vanilla : %s" % studio.vanilla_path)
    print("  modded  : %s" % studio.modded_path)
    print("  serving : %s" % url)
    if host not in ("127.0.0.1", "localhost"):
        print("  network : http://%s:%d/   <- reachable from your LAN" % (_lan_ip(), port))
        print("  WARNING : no authentication. Anyone on this network can edit")
        print("            or restore your working ISO. Use on trusted Wi-Fi only.")
    print("  Ctrl-C to stop\n")
    if open_browser:
        threading.Timer(1.0, lambda: __import__("webbrowser").open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nstopping")
    finally:
        httpd.server_close()
        studio.close()


class _LevelFiles:
    """levelmeta's game interface (read, toc) over one Level's own archive -- a mods folder level's files."""

    def __init__(self, lvl, studio=None):
        self.lvl = lvl
        self.studio = studio

    def read(self, archive, name):
        # Game: Xbox -- the Xbox's own view first (its Xbox-only edits): perfnew's door file had 26 doors there and 1
        # in the PS2 copy, so the level editor drew none of them and "Show in the level editor" found nothing
        # (2026-12-11)
        st = self.studio
        if st is not None:
            try:
                if st._xbox_side():
                    data = st._xbox_now(archive, name)
                    if data is not None:
                        return data
            except Exception:                                   # noqa: BLE001
                pass
        return self.lvl._read(name)

    def toc(self, archive):
        return list(self.lvl.dave)


NO_LIMIT = 64 << 20              # room a file has to grow in, where no disc limits it


class _SideEntry:
    """A file a .dat folder adds to an archive (Studio.disc's view): what Level asks of a Dave entry."""
    __slots__ = ("index", "name", "name_offset", "offset", "size_full", "size_comp", "slot")

    def __init__(self, name, size):
        self.index, self.name, self.name_offset, self.offset = -1, name, 0, 0
        self.size_full = self.size_comp = size
        self.slot = size + NO_LIMIT                         # a file in a folder: it may grow

    compressed = False

    @property
    def ext(self):
        base = self.name.rsplit("/", 1)[-1]
        return base.rsplit(".", 1)[-1].lower() if "." in base else ""

    # Read by the `toc` route like a Dave entry's (2026-11-30: SWAT.DAT with added files failed the
    # animation viewer with "'_SideEntry' object has no attribute 'headroom'").
    @property
    def headroom(self):
        return self.slot - self.size_comp

    aligned = True


class _OverlayDave:
    """An archive with a .dat folder's files read in place of (or beside) its own -- read only."""

    def __init__(self, dave, files):
        self._d = dave
        own = {e.name.lower() for e in dave} if dave is not None else set()
        base_of = {}
        for n in own:
            base_of.setdefault(n.rsplit("/", 1)[-1], n)
        self._files = {}
        for rel, path in files.items():
            if rel in own:
                self._files[rel] = path
            elif rel.rsplit("/", 1)[-1] in base_of and "/" in rel:      # a character dropped in as a folder
                self._files[base_of[rel.rsplit("/", 1)[-1]]] = path
            else:
                self._files[rel] = path
        self._new = [_SideEntry(n, os.path.getsize(pth)) for n, pth in sorted(self._files.items()) if n not in own]
        self._extra = {e.name: e for e in self._new}

    def __iter__(self):
        if self._d is not None:
            yield from self._d
        yield from self._new

    @property
    def entries(self):
        return list(self)

    def find(self, name):
        try:
            return self._d.find(name)
        except Exception:                                   # noqa: BLE001
            e = self._extra.get(name.lower())
            if e is None:
                raise
            return e

    def read(self, x):
        n = (x if isinstance(x, str) else x.name).replace("\\", "/").lower()
        p = self._files.get(n)
        if p is not None:
            with open(p, "rb") as fh:
                return fh.read()
        return self._d.read(x)

    def patch(self, *_a, **_k):
        raise RuntimeError("this view is read only: edits go through Studio.write")

    def __getattr__(self, attr):
        return getattr(self._d, attr)


class _NoWorkingDisc(Exception):
    """Studio.open: no PS2 game set up, so there is no working disc to open."""


NO_PS2 = ("No PS2 game is set up in this Studio (only the Xbox one), so there is no PS2 disc to do this with. To add "
          "your PS2 disc: Settings (top bar) > Set up the PS2 game.")
# requests that are about the PS2 working disc or PCSX2 only
_PS2_ROUTES = {"play", "boot", "release", "checkpoint", "checkpoint_restore", "export_patch", "export_iso",
               "codemods_build", "rebuild_pending", "de_build", "de_restore", "mod_load"}


class _XboxOnlyGame:
    """Studio.game with no PS2 game set up: the stand-in disc with the mod's folders read over it. Nothing writes it:
    Studio.write puts edits in the mod's folders."""

    writable = False

    def __init__(self, studio, path):
        self._s = studio
        self._base = Game(path, writable=False)
        self._base.spare = NO_LIMIT                         # no PS2 disc whose free space could run out

    def _view(self):
        de = _data_editor_for(self._s)
        if de is None:
            return self._base
        g = _SideGame(self._base, de.mods, None, self._s._side_cache())
        g._layer = self._s._xbox_layer()
        return g

    def archive(self, name):
        return self._view().archive(name)

    def read(self, archive, name):
        return self.archive(archive).read(name)

    def toc(self, archive):
        return list(self.archive(archive))

    def build_index(self, progress=None):
        idx = self._base.build_index(progress)
        extra = {}
        for arc in self._base.archives():
            new = getattr(self.archive(arc), "_new", None)
            for e in new or ():
                extra.setdefault(e.name, []).append(arc)
        if not extra:
            return idx
        out = dict(idx)
        for n, arcs in extra.items():
            out[n] = list(out.get(n, [])) + arcs
        return out

    def locate(self, filename):
        return self.build_index().get(filename.lower(), [])

    def glob(self, pattern):
        import fnmatch
        pat = pattern.lower()
        return {n: a for n, a in self.build_index().items() if fnmatch.fnmatch(n, pat)}

    def patch(self, archive, filename, fn, **_kw):
        return self._s.write(archive, filename, fn(self.read(archive, filename)), "edit %s" % filename)

    def patch_everywhere(self, filename, fn, dry=False, **_kw):
        done, skipped, group = [], [], self._s.journal.new_group()
        for arc in self.locate(filename):
            try:
                new = fn(self.read(arc, filename))
                if not dry:
                    self._s.write(arc, filename, new, "edit %s" % filename, group)
                done.append((arc, len(new), len(new)))
            except Exception as ex:                         # noqa: BLE001 - reported, as Game.patch_everywhere does
                skipped.append((arc, "%s: %s" % (type(ex).__name__, ex)))
        return done, skipped

    def close(self):
        self._base.close()

    def __getattr__(self, attr):
        return getattr(self._base, attr)


class _SideGame:
    """Studio.disc with Game: Xbox picked (the stock disc + every file of the mod's .dat folders: what the Xbox build
    is made from) or with Game: PS2 and Xbox edits waiting (the working disc + those files). `only`: the waiting list
    ({key: {archive, name}}), or None for every file. 2026-11-29."""

    TTL = 3.0

    def __init__(self, base, mods, only, cache):
        self._base, self._mods, self._only, self._cache = base, mods, only, cache

    def _files(self, name):
        from .dataeditor import is_xbox_only
        folder = os.path.join(self._mods, *name.lower().split("/"))
        out = {}
        if self._only is not None:
            for v in self._only.values():
                if v.get("archive", "").lower() == name.lower():
                    pth = os.path.join(folder, *v["name"].replace("\\", "/").split("/"))
                    if os.path.isfile(pth):
                        out[v["name"].replace("\\", "/").lower()] = pth
            return out
        if os.path.isdir(folder):
            for r, _d, fs in os.walk(folder):
                for f in fs:
                    lo = f.lower()
                    if lo in ("readme.txt", "rdr_folder.txt") or lo.endswith(".tmp") or is_xbox_only(f):
                        continue
                    out[os.path.relpath(os.path.join(r, f), folder).replace(os.sep, "/").lower()] = os.path.join(r, f)
        layer = getattr(self, "_layer", None)
        if layer is not None:                               # the Xbox's own versions (Sync edits off)
            layer.overlay(name, out)
        return out

    def archive(self, name):
        import time as _t
        key = (self._only is None, name.upper())
        hit = self._cache.get(key)
        if hit and _t.time() - hit[0] < self.TTL:
            return hit[1]
        d = self._base.archive(name)
        files = self._files(name)
        out = _OverlayDave(d, files) if files else d
        self._cache[key] = (_t.time(), out)
        return out

    def read(self, archive, name):
        # through the overlay: a file waiting in the mod (a new animation whose archive had no room) read by name --
        # it was listed but "no such file" (2026-12-18)
        return self.archive(archive).read(name)

    def __getattr__(self, attr):
        return getattr(self._base, attr)


class _FolderLevelGame:
    """The game, with one level archive more: a mods folder level packed in memory (Studio.level)."""

    def __init__(self, game, archive, folder):
        from . import dave as D
        from .dataeditor import DataEditor, _Bytes
        self._game = game
        self._name = archive.upper()
        self._dave = D.Dave(_Bytes(D.create(DataEditor.pack_folder(folder))), archive)

    def archive(self, name):
        if name.upper() == self._name:
            return self._dave
        return self._game.archive(name)

    def archives(self):
        return list(self._game.archives()) + [self._name]

    def __getattr__(self, attr):
        return getattr(self._game, attr)


# ---- Game: Xbox picked: a level drawn with the Xbox's own models (2026-12-06) --------------------------------------
# The level editor reads a level of both games from the PS2 files (what is edited); the Xbox build keeps the Xbox's own
# mesh for every model the mod did not change and converts only the changed / new ones (modconvert.convert_level). So
# with Game: Xbox picked the 3D view draws the same: each node's model from the Xbox bundle (its resourceIndexXbox)
# when the PS2 model it names is the stock one, else the PS2 one (what the build converts). Only what is DRAWN changes:
# the nodes, chunk numbers and every edit stay the PS2 files'. The Xbox textures are served at XBOX_TEX + their number.

XBOX_TEX = 100000
_XVIEW_CACHE = {}


def _xbox_view_rsc(s, lvl):
    """The Xbox bundle of an opened level (both games), converted to the PS2's encoding to decode (every chunk at its
    number), from the unedited Xbox game (the reference, else "unedited assets", else the recomp's assets); or None."""
    import sys as _sys
    from .dataeditor import _LIB
    from .rsc import Rsc
    from . import dave as D
    de = _data_editor_for(s)
    name = getattr(lvl, "rsc_name", None)
    if de is None or not name or not name.lower().endswith(".rsc"):
        return None
    from .xboxmode import xbox as _xbox
    X = _xbox(de)
    st = X.state()
    roots = list(X.mx.xbox_ref_folders()) + [st.get("backup") if st.get("backup_exists") else "", st.get("assets")]
    group, fname = lvl.archive.lower().split("/", 1)
    src = None
    for root in roots:
        if not root or not os.path.isdir(root):
            continue
        for g in (group, group.upper()):
            for f in (fname, fname.upper()):
                p = os.path.join(root, g, f)
                if os.path.isfile(p):
                    src = p
                    break
            if src:
                break
        if src:
            break
    if src is None:
        return None
    xname = name[:-4] + ".xrsc"
    stem = name[:-4].lower()
    key = (src, os.path.getsize(src), int(os.path.getmtime(src)), xname.lower())
    hit = _XVIEW_CACHE.get(key)
    if hit is not None:
        return hit
    a = D.Dave(D.FileBacking(src))
    # the Xbox's own zone files of the bundle: which node each of its models is (matched to the PS2's by name)
    xzones = []
    for e in a:
        n = e.name.replace("\\", "/").rsplit("/", 1)[-1].lower()
        if n.endswith(".xznes") and n.startswith(stem + "_"):
            xzones.append(a.read(e).decode("latin-1"))
    stamp = "%s|%d|%d" % key[:3]
    folder = os.path.join(de.cache, "xbox_view", group, fname)
    cached = os.path.join(folder, name.lower())
    data = None
    try:
        if open(cached + ".from", encoding="utf-8").read() == stamp:
            data = open(cached, "rb").read()
    except OSError:
        data = None
    if data is None:
        xdata = None
        for e in a:
            if e.name.replace("\\", "/").rsplit("/", 1)[-1].lower() == xname.lower():
                xdata = a.read(e)
                break
        if xdata is None:
            return None
        if _LIB not in _sys.path:
            _sys.path.insert(0, _LIB)
        import modconvert as MC
        try:
            ps2_like = s.vanilla.archive(lvl.archive).read(name)
        except Exception:                                   # noqa: BLE001
            ps2_like = None
        data = MC.convert_level_xonly(xdata, [], name[:-4], ps2_like=ps2_like)
        os.makedirs(folder, exist_ok=True)
        with open(cached, "wb") as fh:
            fh.write(data)
        with open(cached + ".from", "w", encoding="utf-8") as fh:
            fh.write(stamp)
    r = Rsc(data, name)
    r.xbox_zones = xzones
    _XVIEW_CACHE.clear()                                   # one level's at a time: they are big
    _XVIEW_CACHE[key] = r
    return r


def _mesh_entry(r, index, name, tex_off=0, precision=3):
    """One model of a bundle as render_geometry's entry (its textures numbered from tex_off), or None."""
    m = r.model(index)
    if not m or not m["tris"]:
        return None
    slotmap, textable = r.tex_slot_map(), r.texture_table()
    pos, idx, cols, uvs = [], [], [], []
    for v in m["verts"]:
        pos.extend(round(x, precision) for x in v)
    for t in m["tris"]:
        idx.extend(t)
    for c4 in m["colors"][:len(m["verts"])]:
        cols.extend(min(1.0, c / 128.0) for c in c4[:3])
    for uv in m["uvs"][:len(m["verts"])]:
        uvs.extend(round(x, 5) for x in uv)
    groups = []
    for res, start, count, colour in m.get("part_ranges") or ():
        if count <= 0:
            continue
        slot = slotmap.get(res)
        if groups and groups[-1]["texture"] == slot and groups[-1]["colour"] == colour \
                and groups[-1]["start"] + groups[-1]["count"] == start * 3:
            groups[-1]["count"] += count * 3
        else:
            groups.append(dict(start=start * 3, count=count * 3, texture=slot, colour=colour))
    best = max((g for g in groups if g["texture"] is not None), key=lambda g: g["count"], default=None)
    tex = best["texture"] if best else None
    for g in groups:
        if g["texture"] is not None:
            g["texture"] += tex_off
    lit = any(cols[i] > 0.0 for i in range(0, len(cols), 3)) if cols else False
    return dict(positions=pos, indices=idx, colors=cols if len(cols) == len(pos) else [],
                uvs=uvs if len(uvs) * 3 == len(pos) * 2 else [], groups=groups, lit=lit,
                texture=None if tex is None else tex + tex_off,
                texture_name=textable[tex][1]["name"] if tex is not None and tex < len(textable) else None)


def _xbox_render(s, lvl, geo):
    """render_geometry's result with the Xbox's own models in place of the stock PS2 ones (see above), or None when
    Game: Xbox is not picked or the level is not one of both games."""
    if not s._xbox_side() or getattr(lvl, "manifest", None):
        return None
    arc = lvl.archive.upper()
    if arc in getattr(s, "_mods_only", set()) or arc in getattr(s, "_xbox_levels", set()) and \
            arc not in {a.upper() for a in s.vanilla.archives()}:
        return None                                         # already read from the Xbox files
    r = lvl._load_rsc()
    xr = _xbox_view_rsc(s, lvl)
    if r is None or xr is None:
        return None
    from .rsc import Rsc
    try:
        stock = Rsc(s.vanilla.archive(lvl.archive).read(lvl.rsc_name), lvl.rsc_name)
    except Exception:                                       # noqa: BLE001
        stock = None
    # PS2 chunk -> Xbox chunk: by node name, the PS2 zone files' numbers to the Xbox's own (as the Xbox build maps them,
    # modconvert.convert_level; the PS2 files' resourceIndexXbox is 0 on most nodes)
    import sys as _sys
    from .dataeditor import _LIB
    if _LIB not in _sys.path:
        _sys.path.insert(0, _LIB)
    import modconvert as MC
    stem = lvl.rsc_name[:-4].lower()
    texts = []
    for e in lvl.dave:
        n = e.name.replace("\\", "/").rsplit("/", 1)[-1].lower()
        if n.endswith(".znes") and n.startswith(stem + "_"):
            try:
                texts.append(lvl.dave.read(e).decode("latin-1"))
            except Exception:                               # noqa: BLE001
                continue
    x_by_name = {nm: k for k, nm in MC.zone_numbers(getattr(xr, "xbox_zones", []), True).items()}
    xmap = {p - 1: x_by_name[nm] - 1 for p, nm in MC.zone_numbers(texts, False).items() if nm in x_by_name}
    swapped = kept = 0
    for m in geo.get("meshes", []):
        c = m.get("chunk")
        x = xmap.get(c)
        if x is None or not (0 <= x < len(xr.chunks)) or xr.chunks[x].tag != "MOD0":
            continue
        # changed by the mod (or new): the PS2 model, as the build converts it
        if stock is None or c >= len(stock.chunks) or stock.chunks[c].tag != "MOD0" or r.raw(c) != stock.raw(c):
            kept += 1
            continue
        try:
            e = _mesh_entry(xr, x, m.get("name"), XBOX_TEX)
        except Exception:                                   # noqa: BLE001
            e = None
        if e is None:
            continue
        m.update(e)
        swapped += 1
    geo["xbox_view"] = dict(models=swapped, changed=kept)
    return geo


PUP_ARC = "@pupshows"                     # the Animations tab's list of cutscene parts


def _pup_clip(s, clip):
    """A cutscene's part as a clip: (track, show, values, frames, fps, [values a frame], the root's own place). A show keeps
    a root's place in the level, a clip how far it is from where the skeleton has it: that is taken off (`own`), so the
    part plays, exports and comes back like any clip."""
    from . import pupshow as PS
    from . import realtime as RT
    from . import skeleton as SK
    track, show = PS.split_clip(clip)
    edit = RT.state(_data_editor_for(s))["edits"].get(show) or {}
    if edit.get("moves") or edit.get("tracks"):
        tracks = PS.parse_pup(s.disc.read(PS.TRACK_ARCHIVE, show + ".pup"))
        data = RT.edited_motion(tracks, s.disc.read(PS.MOTION_ARCHIVE, show + ".iani"), edit)
        count, frames, fps, flat = PS.values_of(tracks, data, track)
    else:
        count, frames, fps, flat = PS.track_values(s.disc, show, track)
    if count in (15, 16) and "facial" in track.lower():    # a talking face: its character, standing still
        import array as _array
        names = {e.name.lower() for e in s.disc.archive(PS.TRACK_ARCHIVE)}
        code = RT.code_of(PS.face_owner(track), {n[:-5] for n in names if n.endswith(".skel")})
        if not code:
            raise PS.PupError("no character is known for %s" % track)
        count = 3 + 3 * len(SK.parse(s.disc.read(PS.TRACK_ARCHIVE, code + ".skel"))[2])
        return track, show, count, frames, fps, _array.array("f", bytes(4 * count * frames)), (0.0, 0.0, 0.0)
    own = (0.0, 0.0, 0.0)
    if count >= 100:
        names = {e.name.lower() for e in s.disc.archive(PS.TRACK_ARCHIVE)}
        code = RT.code_of(track, {n[:-5] for n in names if n.endswith(".skel")})
        if code:
            own = tuple(SK.parse(s.disc.read(PS.TRACK_ARCHIVE, code + ".skel"))[2][0].offset or own)
    for k in range(0, len(flat), count) if any(own) else ():
        for i in range(3):
            flat[k + i] -= own[i]
    return track, show, count, frames, fps, flat, own


def _area_archive(s, area):
    """The level archive that has an area's models (its own level before one that only visits it)."""
    if not hasattr(s, "_area_arcs"):
        s._area_arcs = {}
    if area not in s._area_arcs:
        hits = []
        for a in list_levels(s.disc):
            try:
                if any(e.name.lower() == area + ".rsc" for e in s.disc.archive(a)):
                    hits.append(a)
            except Exception:                              # noqa: BLE001
                continue
        stem = area[4:]
        hits.sort(key=lambda a: (not a.upper().startswith("LVLS_SNG"), a.rsplit("/", 1)[-1][:-4].lower() != stem[:8], a))
        s._area_arcs[area] = hits[0] if hits else None
    return s._area_arcs[area]


def _show_files(s, show, edit):
    """A show as its cast is now: (.pup, .csv text, .iani, {track: character}, [what could not be put in])."""
    from . import cutcast as CC
    from . import pupshow as PS
    from . import realtime as RT

    def read(name):
        try:
            return s.disc.read(PS.TRACK_ARCHIVE, name)
        except Exception:                                  # noqa: BLE001
            return None

    def base():
        pup = s.disc.read(PS.TRACK_ARCHIVE, show + ".pup")
        csv = read(show + ".csv")
        return pup, csv.decode("latin-1") if csv else PS.default_cast(PS.parse_pup(pup)), s.disc.read(PS.MOTION_ARCHIVE, show + ".iani")
    if not CC.changed(edit):
        return base() + ({}, [])
    key = (show, json.dumps({k: edit.get(k) for k in ("cast", "models", "removed", "added", "new")}, sort_keys=True))
    if getattr(s, "_show_made", (None,))[0] != key:        # asked for twice in a row: the scene, then its motion
        names = {e.name.lower() for e in s.disc.archive(PS.TRACK_ARCHIVE)}
        known = {n[:-5] for n in names if n.endswith(".skel") and n[:-5] + "_lods.rsc" in names}
        s._show_made = (key, CC.make(read, show, edit, base, lambda t: RT.code_of(t, known)))
    return s._show_made[1]


def _show_people(s, show):
    """{name (lower): (Type, WhichHead or None)} of the characters of the level that plays a show: the .enm files of
    the archive whose script plays it (Battle Royale's opening: ROYDUSK6's lvl_royale_var_6), else of its level's."""
    from . import pupshow as PS
    if not hasattr(s, "_show_people"):
        s._show_people = {}
    if show in s._show_people:
        return s._show_people[show]
    if not hasattr(s, "_show_archives"):                  # every level script read once: show -> archives that play it
        where = {}
        try:
            for a in s.disc.archives():
                if a.upper() == "SWAT.DAT":
                    continue
                d = s.disc.archive(a)
                for e in d:
                    if e.name.lower().endswith(".actb"):
                        for m in set(re.findall(rb"lvl_\w+?_pupshow_\d+", d.read(e).lower())):
                            where.setdefault(m.decode(), []).append(a)
        except Exception:                                   # noqa: BLE001
            pass
        s._show_archives = {k: sorted(set(v)) for k, v in where.items()}
    arcs = list(s._show_archives.get(show.lower(), []))
    if not arcs:
        level = PS.place_of(show)[0]
        a = _area_archive(s, level) if level else None
        arcs = [a] if a else []
    out = {}
    for a in arcs:
        try:
            d = s.disc.archive(a)
            for e in d:
                if not e.name.lower().endswith(".enm"):
                    continue
                text = d.read(e).decode("latin-1")
                for m in re.finditer(r"(?s)Enemy\s*\{(.*?)\n\s*\}", text.replace("\r", "")):
                    g = dict(re.findall(r"(?m)^\s*(Type|Name|WhichHead)\s+(\S+)", m.group(1)))
                    if g.get("Name") and g.get("Type"):
                        wh = int(g["WhichHead"]) if re.fullmatch(r"\d+", g.get("WhichHead", "")) else None
                        out.setdefault(g["Name"].lower(), (g["Type"].lower(), wh))
        except Exception:                                   # noqa: BLE001
            continue
    s._show_people[show] = out
    return out


def _cut_choices(s):
    from . import cutcast as _CC
    if not hasattr(s, "_cut_lists"):
        from . import pupshow as PS
        files = {e.name.lower() for e in s.disc.archive("SWAT.DAT")}
        codes = sorted(n[:-5] for n in files if n.endswith(".skel") and n[:-5] + "_lods.rsc" in files and n[:-5] + ".cr" in files)
        names, models = {}, {}
        for n in files:                                    # who is who: the casts of the game's shows, then the Showdown list
            if n.endswith(".csv") and "pupshow" in n:
                try:
                    for t, (who, kind, _sk) in PS.parse_cast(s.disc.read("SWAT.DAT", n).decode("latin-1")).items():
                        if kind == "character" and t.lower() in files_codes(codes) and not re.match(r"(?i)(player|actor)", who):
                            names.setdefault(t.lower(), who)
                        elif kind == "model" and who and not who.lower().startswith("kfx"):
                            models[who.lower()] = models.get(who.lower(), 0) + 1
                except Exception:                          # noqa: BLE001
                    continue
        try:
            for who, code in re.findall(r"([A-Z][A-Za-z.' -]+?) ?\(m(\w{3})\)", s.disc.read("SWAT.DAT", "snd_98.csv").decode("latin-1")):
                names[code.lower()] = who.strip()
        except Exception:                                  # noqa: BLE001
            pass
        guns = []
        try:
            text = s.disc.read("SWAT.DAT", "swat.guns").decode("latin-1")
            for name, model in re.findall(r"(?s)TypeName\s+(\S+).*?ModelName\s+(\S+)", text):
                if model.lower() + ".mod" in files and not name.endswith("_u"):
                    guns.append(dict(name=name.replace("_", " "), model=model.lower()))
        except Exception:                                  # noqa: BLE001
            pass
        for m in (x[:-4] for x in files if x.endswith(".mod")):
            if not re.search(r"_face$|_lod_0[2-9]$|^lvl_|_hd\d|_hat|shadow|bound|collision", m) and m.split("_lod_")[0] not in codes:
                models.setdefault(m, 0)
        s._cut_lists = dict(
            characters=[dict(code=c, name=names.get(c, "")) for c in codes], weapons=guns,
            things=sorted((m for m in models if m + ".mod" in files and m not in _CC.BONELESS), key=lambda m: (-models[m], m)),
            clips=sorted(n[:-5] for n in files if n.endswith(".anim")),
            sounds=sorted(set(PS.SOUNDS.values())),
            levels=[dict(level=k, name=v) for k, v in PS.NAMES.items() if k.startswith("lvl_") and _area_archive(s, k)])
    return s._cut_lists


def _level_start(s, level):
    """[x, y, z, heading] where a level's player starts (its .spwn), or None."""
    try:
        text = s.disc.read(_area_archive(s, level), level + ".spwn").decode("latin-1")
        return [float(v) for v in re.search(r"Position\s+(\S+)\s+(\S+)\s+(\S+)\s+Heading\s+(\S+)", text).groups()]
    except Exception:                                      # noqa: BLE001
        return None


def files_codes(codes, _kept={}):
    """The codes as a set, made once."""
    if _kept.get("of") is not codes:
        _kept.update(of=codes, set=set(codes))
    return _kept["set"]


def _prop_model(s, name):
    """{positions, uvs, indices, groups: [{start, count, texture}], textures: {name: a .png as a data address}} of a
    model a show moves (rfl_lod_01), or None."""
    import base64
    from . import texture as TX
    from .modeladd import _lib
    if not hasattr(s, "_prop_models"):
        s._prop_models = {}
    if name in s._prop_models:
        return s._prop_models[name]
    out = None
    try:
        builder, modfmt = _lib()[:2]
        from rdrformats import tex as _tex

        def read(f):
            for arc in s.disc.locate(f) or []:
                return s.disc.read(arc, f)
            raise KeyError(f)
        tris, mats = builder.triangles_of(modfmt.read(read(name + ".mod")))
        pos, uv, idx, groups, pics = [], [], [], [], {}
        for m, mat in enumerate(mats):
            start = len(idx)
            for t in tris:
                if t.material == m:
                    for c in t.corners:
                        idx.append(len(pos) // 3)
                        pos.extend(round(v, 4) for v in c.position)
                        uv.extend(round(v, 4) for v in (c.uv1 or (0.0, 0.0)))
            tname = (mat.textures or [""])[0].lower()
            if tname and tname not in pics:
                try:
                    im = _tex.read(read(tname + ".tex")).image
                    pics[tname] = "data:image/png;base64," + base64.b64encode(
                        TX.encode_png(im.shape[1], im.shape[0], im.tobytes())).decode()
                except Exception:                          # noqa: BLE001
                    pics[tname] = None
            if len(idx) > start:
                groups.append(dict(start=start, count=len(idx) - start, texture=tname if pics.get(tname) else None))
        out = dict(ok=True, name=name, positions=pos, uvs=uv, indices=idx, groups=groups,
                   textures={k: v for k, v in pics.items() if v})
    except Exception as ex:                                # noqa: BLE001
        # (the reason kept: 2026-12-21 the installed app gave every weapon a placeholder cube, the source did not)
        s._prop_model_errors = getattr(s, "_prop_model_errors", {})
        s._prop_model_errors[name] = "%s: %s" % (type(ex).__name__, ex)
        out = None
    s._prop_models[name] = out
    return out


def _data_editor_for(studio):
    """The Data Editor of this Studio (its mods folder), or None."""
    try:
        return _data_editor(studio)
    except Exception:                                       # noqa: BLE001
        return None


def _weapon_model_convert(disc, data, name, to_xbox):
    """A weapon model between the PS2's .mod and the Xbox's .xmod (dataeditor_lib/modconvert.convert_model: a skinned
    model is bone relative on the PS2 and model space on the Xbox, moved with its .skel read from the working disc; a
    one bone prop is the same on both). -> (bytes, notes)."""
    import sys as _sys
    from .dataeditor import _LIB
    if _LIB not in _sys.path:
        _sys.path.insert(0, _LIB)
    import modconvert as MC

    class _Disc:
        def find(self, fname, prefer=()):
            for a in disc.locate(fname):
                try:
                    return a, disc.read(a, fname)
                except Exception:                               # noqa: BLE001
                    continue
            return None, None
    notes = []
    out = MC.convert_model(data, name, to_xbox, {}, [_Disc()], notes)
    return out, notes
