"""A brand new animation from a BVH or an FBX (2026-12-18, the user: "Add an option to add brand new animations").

The new clip takes its skeleton from a clip picked in the Animations tab (the template: same character, same
channels), its length from the file, and is written in the game's UNCOMPRESSED form -- the 17-byte header and one
float a channel a key (animraw.py; the form the Studio's cutscene parts already play in both games), at 30 keys a
second. The file's motion goes through the ordinary BVH import (bvh.bvh_to_anim: joint order, Euler order, a Blender
file's Z-up), onto a blank clip of the new length; a file at another rate is resampled to 30 a second.

The clip is added to the archive under its new name; the game plays it where something names it (a cutscene's Add,
a script, a .msd ...).
"""
import array
import math
import re
import struct

FPS = 30.0
HEAD = 17


class NewAnimError(Exception):
    pass


def _book(home):
    import os
    return os.path.join(home, "new_anims.json")


def remember(home, archive, name, template):
    """Which clip a new one was made on (its skeleton): rigs_for_clip finds the rig through it -- a new name says no
    character (2026-12-18: the new clip "won't preview ... No matching skeleton")."""
    import json
    try:
        d = json.load(open(_book(home), encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    d["%s|%s" % (archive.upper(), name.lower())] = template
    json.dump(d, open(_book(home), "w", encoding="utf-8"), indent=1)


def template_of(home, archive, name):
    import json
    try:
        d = json.load(open(_book(home), encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return d.get("%s|%s" % ((archive or "").upper(), (name or "").lower()))


def check_name(name):
    n = (name or "").strip().lower()
    if not n.endswith(".anim"):
        n += ".anim"
    if not re.fullmatch(r"[a-z0-9_]{1,40}\.anim", n):
        raise NewAnimError("a name is letters, digits and _ (at most 40), e.g. srd_my_wave")
    return n


def _blank(channels, frames):
    return struct.pack("<4sIIIB", b"\0\0\0\0", frames, channels, 0, 0) + bytes(4 * channels * frames)


def _unwrap(a, b):
    """b moved by whole turns to be nearest a (an angle crossing +-pi is not a spin back)."""
    while b - a > math.pi:
        b -= 2 * math.pi
    while b - a < -math.pi:
        b += 2 * math.pi
    return b


def resample(raw, channels, frames, frame_time):
    """An uncompressed clip at 1/frame_time keys a second -> the same motion at 30. Positions linear, angles the short
    way round."""
    vals = array.array("f")
    vals.frombytes(raw[HEAD:HEAD + 4 * channels * frames])
    seconds = (frames - 1) * frame_time
    n = max(2, int(round(seconds * FPS)) + 1)
    out = array.array("f")
    for k in range(n):
        t = k / FPS / frame_time if frame_time > 0 else 0.0
        i = min(int(math.floor(t)), frames - 1)
        j = min(i + 1, frames - 1)
        u = t - i if j != i else 0.0
        for c in range(channels):
            a = vals[i * channels + c]
            b = vals[j * channels + c]
            if c >= 3:
                b = _unwrap(a, b)
            out.append(a + (b - a) * u)
    return struct.pack("<4sIIIB", b"\0\0\0\0", n, channels, 0, 0) + out.tobytes(), n


def _offsets(text):
    """{joint: (x, y, z)} of a BVH's HIERARCHY."""
    out, name = {}, None
    for line in text.replace("\r\n", "\n").split("\n"):
        t = line.split()
        if not t:
            continue
        k = t[0].upper()
        if k in ("ROOT", "JOINT"):
            name = " ".join(t[1:])
        elif k == "END":
            name = None
        elif k == "OFFSET" and name is not None and name not in out:
            out[name] = tuple(float(v) for v in t[1:4])
        elif k == "MOTION":
            break
    return out


def is_zup(bvh_text, template_bvh):
    """Is the file Blender's Z-up? Its bones' offsets against the template's own (Y-up) BVH, as they are and turned
    (x, y, z) -> (x, z, -y): the nearer wins. None when there is nothing to compare."""
    a, b = _offsets(bvh_text), _offsets(template_bvh or "")
    same = [n for n in a if n in b and n != list(a)[0]]
    if not same:
        return None
    as_is = sum(math.dist(a[n], b[n]) for n in same)
    turned = sum(math.dist((a[n][0], a[n][2], -a[n][1]), b[n]) for n in same)
    return turned < as_is


def turn(raw, degrees):
    """An uncompressed clip turned round the up axis (2026-12-18, the user: "have the option to flip the animation
    around to fit the direction of the skeleton"). The game composes Ry . Rz . Rx, so a turn in front of the root's is
    a plain number on its y angle (channel 4); its path (x, z) turns with it, round the origin."""
    if not degrees:
        return raw
    frames, channels = struct.unpack_from("<II", raw, 4)
    vals = array.array("f")
    vals.frombytes(raw[HEAD:HEAD + 4 * channels * frames])
    t = math.radians(degrees)
    c, s = math.cos(t), math.sin(t)
    for k in range(frames):
        o = k * channels
        x, z = vals[o], vals[o + 2]
        vals[o], vals[o + 2] = x * c + z * s, -x * s + z * c
        y = vals[o + 4] + t
        vals[o + 4] = math.atan2(math.sin(y), math.cos(y))
    return raw[:HEAD] + vals.tobytes()


def smooth_loop(raw, seconds=0.4, in_place=True):
    """An uncompressed clip made to loop without a jump (2026-12-18, the user: a custom animation on the load screen
    "had this stutter effect each loop where it kind of resets to its start point"). A clip cut from a longer take ends
    somewhere else than it starts, and the game goes straight from the last key back to the first.
      * in_place: the root's drift across the ground (x, z) taken off evenly over the whole clip, so it ends where it
        starts -- the dance stays on its spot instead of sliding and snapping back;
      * a cross-fade: the clip's last `seconds` laid over its first, easing from the one into the other, and that much
        shorter. The loop's seam is then two keys that followed each other in the take -- same place AND same speed
        (easing only the end into the first key's pose matched the place, not the speed: a joint still jerked).
    -> (bytes, report)."""
    frames, channels = struct.unpack_from("<II", raw, 4)
    if frames < 8:
        return raw, dict(loop_note="too short to smooth")
    vals = array.array("f")
    vals.frombytes(raw[HEAD:HEAD + 4 * channels * frames])
    last = frames - 1
    drift = [0.0, 0.0]
    if in_place:
        for ci, c in enumerate((0, 2)):
            d = vals[last * channels + c] - vals[c]
            drift[ci] = d
            for k in range(frames):
                vals[k * channels + c] -= d * k / last
    w = max(2, min(frames // 3, int(round(seconds * FPS))))
    n = frames - w
    out = array.array("f", vals[:n * channels])
    for i in range(w):
        u = (i + 0.5) / w
        s_ = u * u * (3 - 2 * u)                 # 0: the end of the take, 1: its start
        for c in range(channels):
            a = vals[(n + i) * channels + c]     # the take's end ...
            b = vals[i * channels + c]           # ... over its start
            if c >= 3:
                b = _unwrap(a, b)
            x = a + (b - a) * s_
            if c >= 3:
                x = math.atan2(math.sin(x), math.cos(x))
            out[i * channels + c] = x
    head = bytearray(raw[:HEAD])
    struct.pack_into("<I", head, 4, n)
    return bytes(head) + out.tobytes(), dict(
        loop_note="loops smoothly: its last %.2f s cross-faded into its start (%d -> %d keys)%s" % (
            w / FPS, frames, n,
            ", the drift of %.2f m across the ground taken off" % math.hypot(*drift) if in_place and math.hypot(*drift) > 0.005 else ""))


def make(template_raw, template_name, bvh_text, template_bvh=None, zup=None):
    """-> (the new clip's bytes, report). template_raw: the picked clip (its channels are the new one's);
    template_bvh: its own BVH (Export BVH's), to tell a Blender Z-up file from a Y-up one."""
    from . import animbatch as AB
    from . import bvh as BVH
    a = AB.decode_clip(template_raw, template_name)
    channels = a.channels
    if channels < 6 or (channels - 3) % 3:
        raise NewAnimError("%s is not a skeleton's clip" % template_name)
    m = BVH.parse_bvh(bvh_text)
    frames = m.frames
    if frames < 2:
        raise NewAnimError("the file has %d frame(s): an animation needs at least 2" % frames)
    if frames > 20000:
        raise NewAnimError("the file has %d frames: at most 20,000" % frames)
    blank = _blank(channels, frames)
    try:
        out, rep = BVH.bvh_to_anim(blank, bvh_text, tolerance=BVH.DCC_TOLERANCE, noise_floor=0.0,
                                   zup=(zup if zup is not None else is_zup(bvh_text, template_bvh)) is True)
    except BVH.ImportRefused as ex:
        raise NewAnimError(str(ex))
    ft = m.frame_time or (1.0 / FPS)
    note = ""
    if abs(ft - 1.0 / FPS) > 1e-4:
        out, n = resample(out, channels, frames, ft)
        note = "made 30 keys a second from the file's %g (%d -> %d keys)" % (round(1.0 / ft, 2), frames, n)
        frames = n
    return out, dict(channels=channels, joints=(channels - 3) // 3, keys=frames, seconds=round((frames - 1) / FPS, 2),
                     bytes=len(out), resample_note=note, conversion_note=rep.get("conversion_note") or "",
                     template=template_name)


def added(home):
    """{'ARCHIVE': [name, ...]} of the animations the Studio added (new_anims.json)."""
    import json
    try:
        d = json.load(open(_book(home), encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    out = {}
    for k in d:
        arc, _, name = k.partition("|")
        out.setdefault(arc.upper(), []).append(name)
    return out


def uses(s, archive, name):
    """Where an added animation is still used: ["Load screen: ...", "Cutscene: ..."]."""
    import json
    import os
    from .studio import _data_editor_for
    clip = name[:-5] if name.lower().endswith(".anim") else name
    out = []
    try:
        from . import loadhold as LH
        for arc in LH.archives(s):
            a = arc.get("archive") if isinstance(arc, dict) else arc
            _f, text = LH.read(s, a)
            if text and re.search(r"(?im)^\s*\w*Anim\w*\s+%s\s*$" % re.escape(clip), text):
                out.append("Load screen: %s" % a)
    except Exception:                                           # noqa: BLE001
        pass
    de = _data_editor_for(s)
    try:
        cut = json.load(open(os.path.join(de.home, "cutscenes.json"), encoding="utf-8")) if de is not None else {}
        for show, e in (cut.get("edits") or {}).items():
            if re.search(r'"clip":\s*"%s"' % re.escape(clip), json.dumps(e)):
                out.append("Cutscene: %s" % show)
    except (OSError, ValueError):
        pass
    return out


def delete(s, archive, name):
    """An animation the Studio added taken out: from the Xbox's own layer, the mod's .dat folder, the build's queue and
    the record. A copy already put on the working disc's archive stays there (an archive cannot drop a file) until the
    next build from a clean disc. -> [where it was taken from]."""
    import json
    import os
    from .studio import _data_editor_for
    from .dataeditor_more import recycle
    de = _data_editor_for(s)
    if de is None:
        raise NewAnimError("no mod is open")
    key = "%s|%s" % (archive.upper(), name.lower())
    book = json.load(open(_book(de.home), encoding="utf-8")) if os.path.exists(_book(de.home)) else {}
    if key not in book:
        raise NewAnimError("%s is not an animation the Studio added: the game's own are not deleted" % name)
    where = []
    try:
        lay = s._xbox_layer()
        if lay is not None and lay.get(archive, name) is not None:
            lay.drop(archive, name)
            where.append("the Xbox's own files")
    except Exception:                                           # noqa: BLE001
        pass
    top = os.path.join(de.mods, *archive.lower().split("/"))
    if os.path.isdir(top):
        hits = [os.path.join(r, f) for r, _d, fs in os.walk(top) for f in fs if f.lower() == name.lower()]
        if hits:
            recycle(hits)
            where.append("the mod's .dat folder")
    try:
        if s.pending.drop(archive, name):
            where.append("the build's queue")
    except Exception:                                           # noqa: BLE001
        pass
    try:
        de.ps2_waiting_set(archive, name, on=False)
    except Exception:                                           # noqa: BLE001
        pass
    book.pop(key, None)
    json.dump(book, open(_book(de.home), "w", encoding="utf-8"), indent=1)
    for attr in ("_cut_lists",):
        if hasattr(s, attr):
            delattr(s, attr)
    try:
        s._side_cache_clear()
    except Exception:                                           # noqa: BLE001
        pass
    return where
