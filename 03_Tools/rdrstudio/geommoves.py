"""Moved / turned / scaled models of a level, saved together, and the user's own object groups (2026-12-27).

Before this every drag of a model whose shape is baked into the level (a building, a train car: its node stands at 0,0,0)
wrote both model bundles and loaded the whole level again, one piece at a time -- the user's video: a train car's wheels
left behind, the map gone for seconds after every drag. The editor now keeps the drags and Save Level sends them here at
once.

A move is a change from how the model stands NOW, as p -> s R p + t about the world's origin: any row of drags about any
pivots adds up to one of those, and a group's pieces share one. R = a lean `tilt` [x, z], then a spin `rot` about the up
axis, in degrees (turn3; the tilt and rotate_y ops).
`alone`: only the surfaces named -- a model's collision then has a move of its own, or stays.

Groups: data_editor/object_groups.json, {map: [{"name", "members": ["zone|zone_wreck_boxer_01", ...]}]} -- by object name
(numbers shift with every edit); the 2- and 4-player copies of a Showdown map share theirs.
"""
import json
import math
import os
import re

from . import turn3

FILE = "object_groups.json"


def _ops(s, turned, t):
    rot, rx, rz = turned
    out = []
    if abs(s - 1.0) > 1e-9:
        out.append(dict(op="scale", x=s))
    if abs(rx) > 1e-9 or abs(rz) > 1e-9:
        out.append(dict(op="tilt", x=rx, z=rz))
    if abs(rot) > 1e-9:
        out.append(dict(op="rotate_y", deg=rot))
    if any(abs(v) > 1e-9 for v in t):
        out.append(dict(op="translate", x=t[0], y=t[1], z=t[2]))
    return out


def compose_total(shape, c, z, s, turned, t):
    """The total (about the unedited model's centre c, its node at z) after the world change (s, turned, t) on top of
    the total `shape` it has. -> {tx, ty, tz, s, rot, rx, rz}"""
    m = turn3.turn(*turned)
    q = turn3.put(m, [c[0] + shape["tx"] + z[0], c[1] + shape["ty"] + z[1], c[2] + shape["tz"] + z[2]])
    n = [s * q[k] + t[k] - z[k] - c[k] for k in range(3)]
    rx, rz = shape.get("rx", 0.0), shape.get("rz", 0.0)
    if any(turned[1:]) or rx or rz:
        rot, rx, rz = turn3.parts(turn3.mul(m, turn3.turn(shape["rot"], rx, rz)))
    else:
        rot = shape["rot"] + turned[0]
    return dict(tx=n[0], ty=n[1], tz=n[2], s=shape["s"] * s, rot=rot, rx=rx, rz=rz)


def _clean(moves):
    out = []
    for m in moves or []:
        s, t = float(m.get("s", 1)), [float(v) for v in (m.get("t") or [0, 0, 0])]
        rot = tuple(float(v) for v in [m.get("rot", 0)] + list(m.get("tilt") or [0, 0]))
        if not (0.001 < s < 1000) or len(t) != 3 or len(rot) != 3 or not all(math.isfinite(v) for v in [s, *rot] + t):
            raise ValueError("a move with no sensible numbers")
        ch = sorted({int(c) for c in m.get("chunks") or []})
        if ch and _ops(s, rot, t):
            out.append((ch, s, rot, t, bool(m.get("alone"))))
    return out


def _renumber(lvl, moves):
    """Each move's surface numbers put right by the names the page sent with them (a Build gives surfaces others)."""
    from . import scene
    by, num = {}, {}
    for n in lvl.nodes:
        if n.kind in ("zone", "bound"):
            c = scene.chunk_of(n)
            by.setdefault(c, set()).add(n.name)
            num.setdefault(n.name, set()).add(c)
    for m in moves or []:
        ch, names = list(m.get("chunks") or []), list(m.get("names") or [])
        for i, (c, name) in enumerate(zip(ch, names)):
            if not name or name in by.get(int(c), ()):
                continue
            if len(num.get(name, ())) != 1:
                raise ValueError("%s is not where it was in this level: open the level again" % name)
            ch[i] = next(iter(num[name]))
        m["chunks"] = ch


def save(handler, st, body):
    """Every waiting model move written as one undo step. -> {ok, models, collision_note}"""
    arc = body["archive"]
    _renumber(st.level(arc, manifest=body.get("manifest"), area=body.get("area")), body.get("moves"))
    moves = _clean(body.get("moves"))
    label = body.get("label") or "move models"
    done, notes, failed, left = 0, [], [], []
    if st._stockless_folder(arc):
        from . import modeladd as MA, collcreate as CC
        for ch, s, rot, t, alone in moves:
            lvl = st.level(arc, manifest=body.get("manifest"), area=body.get("area"))
            nodes, names = [], set()
            for c in ch:
                n = MA.node_for_chunk(lvl, c)
                if n is None:       # a leftover: its object was taken out of the level, so there is nothing to move. Never a
                    left.append(c)  # reason to refuse the save (2026-12-30: Save, Play and Build stuck on one such crate)
                else:
                    nodes.append(n)
            if not alone:       # a model's own collision goes with it: not moved a second time by itself
                bn = [n.name for n in nodes if n.kind == "bound"]
                for n in nodes:
                    if n.kind == "zone":
                        names |= set(MA.pieces_of(bn, n.name))
                nodes = [n for n in nodes if n.name not in names]
            if not nodes:
                continue
            try:
                r = MA.reshape(st, arc, lvl, nodes, _ops(s, rot, t), label, pivot=[0.0, 0.0, 0.0], total=False,
                               collision=not alone)
            except (MA.ModelError, CC.CollError, KeyError, IndexError, ValueError) as ex:
                failed.append("%s: %s" % (nodes[0].name if len(nodes) == 1 else "%d models" % len(nodes), ex))
                continue
            done += len(nodes)
            if r.get("collision_note"):
                notes.append(r["collision_note"])
    else:
        from . import scene
        from .level import Level
        lvl = st.level(arc, manifest=body.get("manifest"), area=body.get("area"))
        by = {}
        for n in lvl.nodes:
            if n.kind in ("zone", "bound"):
                by.setdefault(scene.chunk_of(n), n)
        stock = Level(st.vanilla, arc, area=body.get("area"))
        vr = stock._load_rsc()
        for ch, s, rot, t, alone in moves:
            skip = set()
            if not alone:
                for c in ch:
                    p = lvl.links().get(by[c].uid) if c in by and by[c].kind == "zone" else None
                    if p is not None:
                        skip.add(scene.chunk_of(lvl.by_uid(p)))
            for c in ch:
                if c in skip:
                    continue
                name = by[c].name if c in by else "surface %d" % c
                sh = _ask(handler, "geom_shape", dict(archive=arc, area=body.get("area"), chunk=c))
                if not sh.get("shape") or sh.get("exact") is False:
                    failed.append("%s: %s" % (name, sh.get("why") or sh.get("error") or "its shape cannot be read"))
                    continue
                z = list(by[c].xyz()) if c in by and by[c].kind == "zone" else [0.0, 0.0, 0.0]
                tot = compose_total(sh["shape"], _centre(vr, c), z, s, rot, t)
                r = _ask(handler, "geom_edit", dict(archive=arc, area=body.get("area"), chunk=c, label=name, set=False,
                                                    alone=alone, ops=_ops(tot["s"], (tot["rot"], tot["rx"], tot["rz"]),
                                                                          [tot["tx"], tot["ty"], tot["tz"]])))
                if r.get("error") or r.get("ok") is False:
                    failed.append("%s: %s" % (name, r.get("error") or r.get("error_text")))
                    continue
                done += 1
                if r.get("collision_note") and r["collision_note"] not in notes:
                    notes.append(r["collision_note"])
    return dict(ok=not failed or done > 0, models=done, failed=failed, left=sorted(set(left)),
                collision_note=" ".join(notes[:4]) or None)


def _centre(vr, c):
    from . import geomedit
    if vr.chunks[c].tag == "BND0":
        return list(geomedit.centre(geomedit.bound_verts(vr.raw(c))))
    return list(geomedit.centre(vr.model(c)))


def _ask(handler, route, body):
    """Another route of the Studio's, answered here instead of sent to the page."""
    got = []

    def catch(_code, b, *_a, **_k):
        got.append(b)
    handler.__dict__["_send"] = catch
    try:
        handler._api_post(route, body)
    finally:
        handler.__dict__.pop("_send", None)
    return got[-1] if got and isinstance(got[-1], dict) else dict(error="no answer")


def members(st, body):
    """The objects that move with model `uid` as one (collparts.group_of, the shipped levels' many-piece models)."""
    from . import collparts
    lvl = st.level(body["archive"], manifest=body.get("manifest"), area=body.get("area"))
    if st._stockless_folder(body["archive"]):
        return dict(ok=True, uids=[int(body["uid"])])       # (a level of the user's own: their groups say what goes together)
    try:
        return dict(ok=True, uids=[int(u) for u in collparts.group_of(lvl, lvl._load_rsc(), int(body["uid"]))])
    except Exception:                                       # noqa: BLE001
        return dict(ok=True, uids=[int(body["uid"])])


def key(archive, area=None):
    from . import survival
    return survival.zmap_key(archive) or (str(archive).upper() + ("|" + area if area else ""))


def _read(home):
    try:
        with open(os.path.join(home, FILE), encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def groups(de, archive, area=None):
    """The map's groups; None when none were ever made or taken apart there."""
    return _read(de.home).get(key(archive, area))


def set_groups(de, archive, area, given):
    out, used = [], set()
    for g in given or []:
        mem = [str(m)[:160] for m in (g.get("members") or []) if re.match(r"^[a-z_]+\|.+$", str(m))]
        mem = [m for m in dict.fromkeys(mem) if m not in used]      # an object is of one group
        if len(mem) < 2:
            continue
        used |= set(mem)
        out.append(dict(name=(str(g.get("name") or "").strip() or "Group %d" % (len(out) + 1))[:60], members=mem))
    d = _read(de.home)
    d[key(archive, area)] = out                     # (kept when empty too: the wheels were taken off on purpose)
    p = os.path.join(de.home, FILE)
    with open(p + ".tmp", "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1)
    os.replace(p + ".tmp", p)
    return out


def post(handler, st, route, body):
    if route == "geom_moves":
        return handler._send(200, save(handler, st, body))
    if route == "geom_set_query":
        return handler._send(200, members(st, body))
    from .studio import _data_editor_for
    de = _data_editor_for(st)
    if route == "object_groups_query":
        got = groups(de, body["archive"], body.get("area"))
        # a level of the user's own with no groups yet: the editor puts wheels with their cars (loadObjGroups)
        return handler._send(200, dict(ok=True, groups=got or [], auto=got is None and bool(st._stockless_folder(body["archive"]))))
    return handler._send(200, dict(ok=True, groups=set_groups(de, body["archive"], body.get("area"), body.get("groups"))))


ROUTES = ("geom_moves", "geom_set_query", "object_groups_query", "object_groups")
