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

MOTIONS = ("spin", "swing", "slide", "path", "clip")
MAX_PATH = 64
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


def _clean_path(m):
    """A path motion (2026-12-17, the user: "place platforms and have them be on tracks to move in patterns"):
    {points: [[x, y, z] metres from where it stands], waits: [seconds at the start and at each point], back: go back
    along it (else straight on to the start), seconds: the moving time of one loop}."""
    pts = []
    for p in (m.get("points") or [])[:MAX_PATH]:
        try:
            v = [float(p[0]), float(p[1]), float(p[2])]
        except (TypeError, ValueError, IndexError):
            raise MotionError("each point of a path is three numbers: x y z")
        if max(abs(x) for x in v) > 1000:
            raise MotionError("a path point is at most 1000 m from where the part stands")
        pts.append(v)
    if not pts:
        raise MotionError("a path needs at least one point to go to")
    waits = []
    for w in (m.get("waits") or []):
        try:
            waits.append(max(0.0, min(60.0, float(w))))
        except (TypeError, ValueError):
            waits.append(0.0)
    waits = (waits + [0.0] * (len(pts) + 1))[:len(pts) + 1]
    try:
        seconds = float(m.get("seconds") or 6.0)
    except (TypeError, ValueError):
        raise MotionError("seconds is a number")
    if not 0.2 <= seconds + sum(waits) <= MAX_SECONDS:
        raise MotionError("a loop (moving and waiting) takes 0.2 to %d seconds" % MAX_SECONDS)
    pivot = str(m.get("pivot") or "centre").lower()
    return dict(kind="path", points=pts, waits=waits, back=bool(m.get("back")), seconds=max(0.1, seconds),
                pivot=pivot if pivot in ("centre", "bottom", "top") else "centre", axis="y", reverse=False)


def _clean_clip(m):
    """A clip from the model's own file (a .glb's animation): {world: [16 numbers a frame, column-major, the move of
    the whole part in game space at 30 a second]} -- or {matrices: ...} in the file's space, turned into game space by
    the import (clip_to_world)."""
    key = "world" if m.get("world") else "matrices"
    mats = m.get(key) or []
    if not 2 <= len(mats) <= int(MAX_SECONDS * 30):
        raise MotionError("an animation from a file has 2 to %d frames (30 a second)" % int(MAX_SECONDS * 30))
    out = []
    for f in mats:
        try:
            v = [float(x) for x in f]
        except (TypeError, ValueError):
            raise MotionError("a frame of the animation is 16 numbers")
        if len(v) != 16:
            raise MotionError("a frame of the animation is 16 numbers")
        out.append(v)
    pivot = str(m.get("pivot") or "centre").lower()
    return {"kind": "clip", key: out, "pivot": pivot if pivot in ("centre", "bottom", "top") else "centre",
            "axis": "y", "reverse": False, "seconds": len(out) / 30.0}


def clean_motion(m):
    """A motion dict from the page made safe: {kind, axis, seconds, degrees, distance, reverse, pivot}, or None."""
    if not m or (m.get("kind") or "none") == "none":
        return None
    kind = str(m.get("kind")).lower()
    if kind not in MOTIONS:
        raise MotionError("unknown motion %r (spin, swing, slide, path or clip)" % kind)
    if kind == "path":
        return _clean_path(m)
    if kind == "clip":
        return _clean_clip(m)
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


def _m4(cols):
    """Column-major 16 numbers -> rows [[...4]...]."""
    return [[cols[c * 4 + r] for c in range(4)] for r in range(4)]


def _mm(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]


def _inv_rigid(m):
    """Inverse of a rotation (+ uniform scale) and translation."""
    r = [row[:3] for row in m[:3]]
    s2 = sum(r[k][0] ** 2 for k in range(3)) or 1.0
    it = [[r[j][i] / s2 for j in range(3)] for i in range(3)]
    t = [m[i][3] for i in range(3)]
    nt = [-sum(it[i][k] * t[k] for k in range(3)) for i in range(3)]
    return [it[0] + [nt[0]], it[1] + [nt[1]], it[2] + [nt[2]], [0.0, 0.0, 0.0, 1.0]]


def clip_to_world(mats, place_rows):
    """A file's animation (each frame: the part's move in the file's space, column-major) -> the same move in game
    space: P . D . P^-1, P the import's placement (modeladd.place_matrix)."""
    inv = _inv_rigid(place_rows)
    out = []
    for f in mats:
        w = _mm(_mm(place_rows, _m4(f)), inv)
        out.append([w[r][c] for c in range(4) for r in range(4)])
    return out


def _path_frames(m, pivot):
    pts = [[0.0, 0.0, 0.0]] + m["points"]
    legs = list(zip(pts, pts[1:]))
    stops = list(range(len(pts) - 1))                   # the wait index at each leg's start
    if m["back"]:
        legs += [(b, a) for a, b in reversed(list(zip(pts, pts[1:])))]
        stops += list(range(len(pts) - 1, 0, -1))
    else:
        legs.append((pts[-1], pts[0]))
        stops.append(len(pts) - 1)
    lens = [math.dist(a, b) for a, b in legs]
    total = sum(lens) or 1.0
    plan = []                                           # (kind, seconds, a, b)
    for k, (a, b) in enumerate(legs):
        w = m["waits"][stops[k]] if k < len(stops) else 0.0
        if w > 0:
            plan.append(("wait", w, a, a))
        if lens[k] > 0:
            plan.append(("move", m["seconds"] * lens[k] / total, a, b))
    span = sum(p[1] for p in plan) or 1.0
    n = max(2, int(round(span * 30)))
    out = []
    for f in range(n):
        t = span * f / n
        for kind, sec, a, b in plan:
            if t <= sec or (kind, sec, a, b) == plan[-1]:
                u = 0.0 if kind == "wait" or sec <= 0 else min(1.0, t / sec)
                u = 0.5 - 0.5 * math.cos(math.pi * u)   # eases off and on at each point
                out.append(tuple(pivot[i] + a[i] + (b[i] - a[i]) * u for i in range(3)) + (0.0, 0.0, 0.0))
                break
            t -= sec
    return out


def _clip_frames(m, pivot):
    za = _za()
    out, prev = [], None
    for f in m["world"]:
        w = _m4(f)
        cols = [[w[r][c] for r in range(3)] for c in range(3)]
        lens = [math.sqrt(sum(x * x for x in col)) or 1.0 for col in cols]
        rot = [[w[r][c] / lens[c] for c in range(3)] for r in range(3)]
        pos = [sum(w[r][k] * pivot[k] for k in range(3)) + w[r][3] for r in range(3)]
        e = za.matrix_to_euler(rot, prev)
        prev = e
        out.append(tuple(pos) + tuple(e))
    return out


def summary(motion, frames):
    """What a motion does, in words."""
    if motion and motion.get("kind") == "path":
        n = len(motion["points"])
        return "follows a path of %d point%s%s, %.1f s a loop" % (
            n, "" if n == 1 else "s", " and back" if motion["back"] else "", len(frames) / 30.0)
    if motion and motion.get("kind") == "clip":
        return "plays its own animation, %.1f s a loop" % (len(frames) / 30.0)
    return describe(frames)[1]


def frames_for(motion, pivot):
    """[(px, py, pz, rx, ry, rz)] a frame at 30 a second, one loop, for a clean motion."""
    za = _za()
    m = motion
    if m["kind"] == "path":
        return _path_frames(m, pivot)
    if m["kind"] == "clip":
        if not m.get("world"):
            raise MotionError("the animation was not turned into the level's space")
        return _clip_frames(m, pivot)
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


def transformed_clip(san, ske, point, turned):
    """The clip of a part that was moved / turned / scaled: positions through `point` (the same function its model's
    corners went through), rotations turned with it (`turned`, a 3x3 T: R' = T . R . T^-1). -> (san, ske)."""
    za = _za()
    a = za.read_san0(san)
    if a["channels"] != 6:
        raise MotionError("a clip of more than one bone is not moved here")
    piv = point(za.read_ske0(ske)["pivot"])
    ry, ryi = turned, tuple(zip(*turned))
    still = max(abs(ry[i][j] - (i == j)) for i in range(3) for j in range(3)) < 1e-9
    out, prev = [], None
    for v in a["values"]:
        p = point(v[:3])
        if not still:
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
    return dict(zone=zone, motion=summary(motion, frames), bundles=len(targets))


def repair_bounds(de, log=print):
    """Every mods-folder level's moving parts: a riding collision that is not around its part any more (moved by itself
    in an older Studio -- 2026-12-23, the user's two platforms on Zombie Test had theirs 16 m off: "My moving platforms
    I added to the custom map have no collision after moving them") moved back around it, on every bundle. The right
    place: the part's model's middle less its pivot (the bone carries the collision from the pivot). -> notes."""
    import os
    from . import collcreate as CC, modeladd as MA, boundmove
    notes = []
    root = getattr(de, "mods", None)
    if not root or not os.path.isdir(root):
        return notes
    for group in sorted(os.listdir(root)):
        top = os.path.join(root, group)
        if not os.path.isdir(top):
            continue
        for d in sorted(os.listdir(top)):
            if not d.lower().endswith(".dat") or not os.path.isdir(os.path.join(top, d)):
                continue
            if not any(f.lower().endswith(".plat") for f in os.listdir(os.path.join(top, d))):
                continue                                    # (no riding platform in it)
            arc = "%s/%s" % (group.upper(), d.upper())
            try:
                store = CC.folder_store(de, arc)
            except Exception:                               # noqa: BLE001
                store = None
            if store is None:
                continue
            for f in sorted(os.listdir(os.path.join(top, d))):
                if not f.lower().endswith(".plat"):
                    continue
                zone = f[:-5]
                if not is_moving_zone(zone):
                    continue
                bound = bound_name(zone)
                try:
                    znums = MA._zone_nums(store, zone)
                    bnums = MA._bound_nums(store, bound)
                except Exception:                           # noqa: BLE001
                    continue
                for plat, num in znums.items():
                    fname = MA._bundle(store, plat)
                    if not fname or plat not in bnums:
                        continue
                    xbox = plat == "xbox"
                    data = store.read(fname)
                    chunks = _za_chunks(data)
                    clip = clip_at(chunks, num - 1)
                    if clip is None:
                        continue
                    try:
                        piv = _za().read_ske0(clip[1])["pivot"]
                        tris, _m, _t = MA._decode_ref(MA._chunk(data, num), data, num, xbox)
                        want = [MA._ctr(tris)[k] - piv[k] for k in range(3)]
                        ref = MA._chunk(data, bnums[plat])
                        have = MA._bound_ctr(ref)
                    except Exception:                       # noqa: BLE001
                        continue
                    dx, dy, dz = (want[k] - have[k] for k in range(3))
                    if (dx * dx + dz * dz) ** 0.5 < 0.5 and abs(dy) < 0.5:
                        continue
                    try:
                        out = boundmove.translate(ref, dx, dy, dz)
                    except boundmove.NotEditable as ex:
                        notes.append("%s %s: its collision is %.1f m off its part and could not be moved back (%s)"
                                     % (arc, zone, (dx * dx + dz * dz) ** 0.5, ex))
                        continue
                    store.write(fname, MA._put(data, bnums[plat], "BND0", out, xbox))
                    notes.append("%s: %s's riding collision was %.1f m off the part (moved by itself) -- put back "
                                 "around it (%s)" % (arc, zone, (dx * dx + dz * dz + dy * dy) ** 0.5,
                                                     "Xbox" if xbox else "PS2"))
    for n in notes:
        log("  " + n)
    return notes


def _za_chunks(data):
    from rdrformats import rsc as _R
    return _R.read_chunks(data)


SKY_BOUND_RE = r"(?i)^bound_skydome"


def drop_sky_bounds(de, log=print):
    """Collision pieces of a sky (bound_skydome_*, made when a sky model came in with collision) taken out of every
    mods-folder level's .bnds and the Xbox-only copies: a sky is far round the player and stops nothing, and on the
    Xbox the pieces that did not fit in the physics world crashed the level as it started (2026-12-23, the user's
    Zombie Test: 120 sky pieces, 48 of them not in the world -> a null write in 0xC4970). Nothing else is touched;
    the sky still draws. -> notes."""
    import os
    notes = []
    folders = []
    root = getattr(de, "mods", None)
    if root and os.path.isdir(root):
        for group in sorted(os.listdir(root)):
            top = os.path.join(root, group)
            if os.path.isdir(top):
                folders += [os.path.join(top, d) for d in sorted(os.listdir(top))
                            if d.lower().endswith(".dat") and os.path.isdir(os.path.join(top, d))]
    side = os.path.join(os.path.dirname(root), "xbox_only") if root else None
    if side and os.path.isdir(side):
        folders += [dp for dp, _dn, _fn in os.walk(side)]
    node_re = re.compile(r"(?ms)^node\s+(\S+)\s*\{.*?^\}[ \t]*\r?\n?")
    for folder in folders:
        for f in sorted(os.listdir(folder)):
            if not f.lower().endswith(".bnds"):
                continue
            path = os.path.join(folder, f)
            try:
                text = open(path, "rb").read().decode("latin-1")
            except OSError:
                continue
            kill = [m for m in node_re.finditer(text) if re.search(SKY_BOUND_RE, m.group(1))]
            if not kill:
                continue
            for m in reversed(kill):
                text = text[:m.start()] + text[m.end():]
            text = re.sub(r"(NumInstNodes\s+)(\d+)", lambda m: m.group(1) + str(max(0, int(m.group(2)) - len(kill))),
                          text, count=1)
            tmp = path + ".tmp"
            with open(tmp, "wb") as fh:
                fh.write(text.encode("latin-1"))
            os.replace(tmp, path)
            notes.append("%s: %d collision pieces of the sky taken out (a sky stops nothing, and they crashed the "
                         "level on the Xbox)" % (os.path.join(os.path.basename(folder), f), len(kill)))
    for n in notes:
        log(n)
    return notes
