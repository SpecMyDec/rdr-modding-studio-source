"""Moving parts of a level: a model that spins, swings or slides in the game, looping -- and, when solid, carries its
collision with it (players ride it: a lift, a turning platform).

2026-12-13, found in the game's code and tried in it (Xbox recomp, Ranch): a zone whose name holds "anim" plays the
animation (SAN0) and skeleton (SKE0) chunks RIGHT AFTER its model in the level bundle -- the model's chunk number + 1
and + 2 -- looping at 30 frames a second. The model stays in world space as it rests; the skeleton is one bone at the
part's pivot. A zone named zone_platform_<x>_anim_01 with a <zone>.plat file ("NumBounds 1 / bound_platform_<x>_anim_01
root") moves that bound with the bone every frame: the bound's faces are around the pivot, its node ActivePhysics.
The chunks are the same bytes on the PS2 and the Xbox. Formats: dataeditor_lib/rdrformats/zoneanim.py (the Blender
add-on's).

Studio motions use the game's axes: y is up.
"""
import math
import re

MOTIONS = ("spin", "swing", "slide")
AXES = ("y", "x", "z")
MAX_SECONDS = 100.0
ACTIVE = {"ReferenceInLevel": True, "ActivePhysics": True}
# zone name beginnings the game gives other behaviour (doors, cracks, platforms, trains ...)
RESERVED = ("gun", "fade", "skydome", "tilemgr", "trainmgr", "railveh", "door", "cannon", "crack", "item", "glass",
            "clockhand", "platform", "gondola", "trap_", "burn", "junk", "pch", "shadow", "explosionbox", "tombtrain",
            "rain", "alpha")


class MotionError(Exception):
    pass


def _za():
    from .collcreate import _lib as cl
    cl()
    from rdrformats import zoneanim
    return zoneanim


def clean_motion(m):
    """A motion dict from the page made safe: {kind, axis, seconds, degrees, distance, reverse, pivot}, or None."""
    if not m or (m.get("kind") or "none") == "none":
        return None
    kind = str(m.get("kind")).lower()
    if kind not in MOTIONS:
        raise MotionError("unknown motion %r (spin, swing or slide)" % kind)
    axis = str(m.get("axis") or "y").lower()
    if axis not in AXES:
        raise MotionError("the axis is x, y (up) or z")
    try:
        seconds = float(m.get("seconds") or 4.0)
        degrees = float(m.get("degrees") if m.get("degrees") is not None else 30.0)
        distance = float(m.get("distance") if m.get("distance") is not None else 2.0)
    except (TypeError, ValueError):
        raise MotionError("seconds, degrees and distance are numbers")
    if not 0.2 <= seconds <= MAX_SECONDS:
        raise MotionError("a loop takes 0.2 to %d seconds" % MAX_SECONDS)
    pivot = str(m.get("pivot") or ("top" if kind == "swing" else "centre")).lower()
    if pivot not in ("centre", "bottom", "top"):
        pivot = "centre"
    return dict(kind=kind, axis=axis, seconds=seconds, degrees=max(0.0, min(180.0, degrees)),
                distance=max(-100.0, min(100.0, distance)), reverse=bool(m.get("reverse")), pivot=pivot)


def pivot_of(points, where="centre"):
    """The pivot of a model from its corners (game space): the middle of its box, or the middle of its bottom / top."""
    lo = [min(p[k] for p in points) for k in range(3)]
    hi = [max(p[k] for p in points) for k in range(3)]
    mid = [(lo[k] + hi[k]) / 2.0 for k in range(3)]
    if where == "bottom":
        mid[1] = lo[1]
    elif where == "top":
        mid[1] = hi[1]
    return tuple(mid)


def frames_for(motion, pivot):
    """[(px, py, pz, rx, ry, rz)] a frame at 30 a second, one loop, for a clean motion."""
    za = _za()
    m = motion
    sign = -1.0 if m["reverse"] else 1.0
    n = max(2, int(round(m["seconds"] * 30)))
    if m["kind"] == "slide":
        off = [0.0, 0.0, 0.0]
        off["xyz".index(m["axis"])] = m["distance"] * sign
        return za.bob_values(pivot, off, m["seconds"])
    i = "xyz".index(m["axis"])
    out, prev = [], None
    for f in range(n):
        if m["kind"] == "spin":
            ang = sign * 2 * math.pi * f / n
        else:
            ang = sign * math.radians(m["degrees"]) * math.sin(2 * math.pi * f / n)
        r = [0.0, 0.0, 0.0]
        r[i] = ang
        out.append(tuple(pivot) + tuple(r))
    return out


def safe_stem(name):
    n = re.sub(r"[^A-Za-z0-9_]+", "_", name or "part").strip("_").lower()[:20] or "part"
    if n.startswith(RESERVED):
        n = "part_" + n
    return n


def zone_name(stem, solid, taken):
    """zone_<stem>_anim_01 (zone_platform_<stem>_anim_01 when solid), unique among `taken`."""
    base = safe_stem(stem)
    k = 1
    while True:
        body = base if k == 1 else "%s%d" % (base, k)
        z = ("zone_platform_%s_anim_01" if solid else "zone_%s_anim_01") % body
        if z not in taken:
            return z
        k += 1


def bound_name(zone):
    return "bound_" + zone[len("zone_"):]


def plat_text(zone):
    return "NumBounds\t1 \r\n%s\troot\r\nNumTargets\t0 \r\n" % bound_name(zone)


def is_moving_zone(name):
    return "anim" in (name or "").lower()


# ------------------------------------------------------------------------------------------------ reading

def clip_at(chunks, mesh_index0):
    """(SAN0 bytes, SKE0 bytes) right after the model at 0-based chunk mesh_index0 of a chunk list [(tag, data)] or
    [Chunk], or None."""
    def tag(c):
        return c[0] if isinstance(c, tuple) else c.tag

    def data(c):
        return c[1] if isinstance(c, tuple) else c.data
    i = mesh_index0
    if 0 <= i and i + 2 < len(chunks) and tag(chunks[i + 1]) == "SAN0" and tag(chunks[i + 2]) == "SKE0":
        return data(chunks[i + 1]), data(chunks[i + 2])
    return None


def describe(values):
    """What a clip does, in words, from its decoded frames: (kind, summary)."""
    if not values:
        return "still", "no frames"
    n = len(values)
    secs = n / 30.0
    span = [max(v[c] for v in values) - min(v[c] for v in values) for c in range(6)]
    moves = [span[c] for c in range(3)]
    turns = [span[c] for c in range(3, 6)]
    if max(turns) < 1e-3 and max(moves) < 1e-3:
        return "still", "%d frames, it stays where it is (moved by physics or a script)" % n
    if max(turns) >= 1e-3:
        c = max(range(3), key=lambda k: turns[k])
        if turns[c] > 5.5:
            return "spin", "spins round %s once in %.1f s" % ("xyz"[c], secs)
        return "swing", "swings %.0f degrees round %s, %.1f s a loop" % (math.degrees(turns[c]) / 2, "xyz"[c], secs)
    c = max(range(3), key=lambda k: moves[k])
    return "slide", "slides %.2f m along %s and back, %.1f s a loop" % (moves[c], "xyz"[c], secs)


# zones the game plays a clip in when something happens (shot, kicked open, a script), not on a loop
TRIGGERED = ("zone_crack", "zone_door", "zone_item", "zone_trap_", "zone_cannon")


def skin_info(san, ske, precision=4):
    """A clip of more than one bone (a flag: root + joint2..joint5) for the 3D view: {bones: [{name, parent, local}],
    frames, channels, values (flat, `channels` a frame)}, or None. SKE0: a 12-byte header (+0 bone count), then 0xB0 a
    bone: name at +0, its parent's record offset at +0x4C (0: none), local offset at +0x50. SAN0: the root's
    translation and rotation (6), then 3 rotations for each further bone (Sher70's flag: 3 + 3 + 4 x 3 = 18)."""
    import struct
    za = _za()
    a = za.read_san0(san)
    n = ske[0]
    if n < 2 or a["channels"] != 6 + 3 * (n - 1):
        return None
    bones = []
    for k in range(n):
        o = 0xC + k * 0xB0
        if o + 0x5C > len(ske):
            return None
        name = ske[o:o + 32].split(b"\0")[0].decode("latin-1", "replace")
        par = struct.unpack_from("<I", ske, o + 0x4C)[0]
        parent = (par - 0xC) // 0xB0 if par else -1
        local = [round(x, precision) for x in struct.unpack_from("<3f", ske, o + 0x50)]
        bones.append(dict(name=name, parent=parent, local=local))
    vals = [round(x, precision) for v in a["values"] for x in v]
    return dict(bones=bones, frames=a["frames"], channels=a["channels"], values=vals, name=a["name"])


def anim_info(san, ske, zone=None, precision=4):
    """The clip for the 3D view: {pivot, frames, values (flat, 6 a frame), kind, summary, name}. kind: spin / swing /
    slide (looping), still, triggered (played when shot / opened / by a script: not looped in the view), other."""
    za = _za()
    a = za.read_san0(san)
    piv = za.read_ske0(ske)["pivot"]
    if a["channels"] != 6:
        sk = skin_info(san, ske, precision)
        if sk:
            return dict(pivot=[round(x, precision) for x in piv], frames=a["frames"], values=[], kind="skinned",
                        summary="%d bones: plays in the view (each corner follows its bone)" % len(sk["bones"]),
                        name=a["name"], skin=sk)
        return dict(pivot=[round(x, precision) for x in piv], frames=a["frames"], values=[], kind="other",
                    summary="%d bones: shown still" % (a["channels"] // 6), name=a["name"])
    kind, summary = describe(a["values"])
    if zone and zone.lower().startswith(TRIGGERED) and kind != "still":
        kind, summary = "triggered", "plays its clip when it is shot, opened or set off (not on a loop): " + summary
    vals = [round(x, precision) for v in a["values"] for x in v]
    return dict(pivot=[round(x, precision) for x in piv], frames=a["frames"], values=vals, kind=kind, summary=summary,
                name=a["name"])


# ------------------------------------------------------------------------------------------------ writing

def clip_chunks(level_stem, zone, pivot, frames):
    za = _za()
    return [("SAN0", za.san0(za.anim_name(level_stem, zone), frames)), ("SKE0", za.ske0(pivot))]


def new_san0_like(old_san, pivot, frames):
    """A SAN0 with the same name as old_san for new frames (a changed motion)."""
    za = _za()
    return za.san0(za.read_san0(old_san)["name"], frames)


def transformed_clip(san, ske, point, turn_y):
    """The clip of a part that was moved / turned round the up axis / scaled: positions through `point` (the same
    function its model's corners went through), rotations turned with it (R' = Ry . R . Ry^-1). -> (san, ske)."""
    za = _za()
    a = za.read_san0(san)
    if a["channels"] != 6:
        raise MotionError("a clip of more than one bone is not moved here")
    piv = point(za.read_ske0(ske)["pivot"])
    ry = za.euler_to_matrix(0.0, turn_y, 0.0)
    ryi = za.euler_to_matrix(0.0, -turn_y, 0.0)
    out, prev = [], None
    for v in a["values"]:
        p = point(v[:3])
        if abs(turn_y) > 1e-9:
            m = za._mul(ry, za._mul(za.euler_to_matrix(*v[3:6]), ryi))
            e = za.matrix_to_euler(m, prev)
        else:
            e = tuple(v[3:6])
        prev = e
        out.append(tuple(p) + tuple(e))
    return za.san0(a["name"], out), za.ske0(piv)


def set_motion(studio, arc, zone, motion, manifest=None, area=None):
    """A moving part's clip made again for `motion` (its pivot and skeleton kept), on every bundle the level has: the
    mods folder's (journalled when the level is only there), else the working disc's. -> {zone, motion, bundles}."""
    from . import collcreate as CC, modeladd as MA, scene
    from .studio import _data_editor_for
    if not is_moving_zone(zone):
        raise MotionError("%s is no moving part (a moving part's zone has \"anim\" in its name)" % (zone or "?"))
    label = "moving part motion"
    lvl = studio.level(arc, manifest=manifest, area=area)
    store = CC.folder_store(_data_editor_for(studio), arc)
    targets = []
    if store is not None:
        if studio._mods_folder_of(arc):
            grp = studio.journal.new_group()
            store.writer = lambda n, d, _g=grp: studio.write(arc, n, d, label, _g)
        nums = MA._zone_nums(store, zone)
        if not nums:
            # a stock part whose zone file the mods folder has no copy of (the folder holds the files edits touched):
            # the level's own node numbers, the folder's bundles numbering their chunks as the game's
            node = next((n for n in lvl.nodes if n.kind == "zone" and n.name == zone), None)
            ci = scene.chunk_of(node) if node is not None else None
            if ci is not None:
                nums["ps2"] = ci + 1
            try:
                x = int(float((node.props or {}).get("resourceIndexXbox") or 0)) if node is not None else 0
            except (TypeError, ValueError):
                x = 0
            if x > 0:
                nums["xbox"] = x
        for plat, num in nums.items():
            fname = MA._bundle(store, plat)
            if fname:
                targets.append((fname, plat == "xbox", num))
    else:
        lvl._load_rsc()
        node = next((n for n in lvl.nodes if n.kind == "zone" and n.name == zone), None)
        ci = scene.chunk_of(node) if node is not None else None
        if ci is None or not lvl.rsc_name:
            raise MotionError("%s is in none of this level's zone files" % zone)
        store = CC.DiscStore(studio, arc, lvl, label)
        targets.append((lvl.rsc_name, False, ci + 1))
    if not targets:
        raise MotionError("%s is in none of this level's zone files" % zone)
    za = _za()
    R = MA._lib()[4]
    frames = None
    for fname, xbox, num in targets:
        data = store.read(fname)
        clip = clip_at(R.read_chunks(data), num - 1)
        if clip is None:
            raise MotionError("%s has no animation right after its model in %s" % (zone, fname))
        san, ske = clip
        pivot = za.read_ske0(ske)["pivot"]
        if za.read_san0(san)["channels"] != 6:
            raise MotionError("%s moves more than one bone: not changed here" % zone)
        frames = frames_for(motion, pivot)
        store.write(fname, MA._put(data, num + 1, "SAN0", new_san0_like(san, pivot, frames), xbox))
    if store.kind == "folder" and store.writer is None:
        CC.remember(store)
    studio._drop_level(arc)
    return dict(zone=zone, motion=describe(frames)[1], bundles=len(targets))
