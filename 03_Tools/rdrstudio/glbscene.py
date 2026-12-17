"""A cutscene edited in Blender, back from its .glb (web/sceneglb.js wrote it): what changed in each track.

Blender gives everything back changed a little: its bones lie along their own axes, its keys are at the scene's frame rate
(24 unless it was set), a rotation comes back as another one that looks the same. So nothing is taken as it is:

  * a bone's turn is read off what it does to the skin (its place now times its place at rest undone), which no choice of
    axes changes;
  * the motion that was exported is put on the file's own keys and compared there; what differs is the edit, and that
    alone is put on the cutscene's own motion. A part nobody touched keeps every number it had, cuts stay cuts.
"""
import json
import struct

import numpy as np

KINDS = {5120: "i1", 5121: "u1", 5122: "<i2", 5123: "<u2", 5125: "<u4", 5126: "<f4"}
WIDE = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}
# metres, radians, an expression's share: less is Blender's rounding; more of it when its keys are not at the cutscene's 30 a second
MOVED, TURNED, FACED = 0.003, 0.006, 0.02
MOVED_OFF, TURNED_OFF, FACED_OFF = 0.02, 0.06, 0.08


class Scene:
    def __init__(self, data):
        if data[:4] != b"glTF":
            raise ValueError("that is not a .glb file (in Blender: File > Export > glTF 2.0, format glTF Binary)")
        n = struct.unpack_from("<I", data, 12)[0]
        self.j = json.loads(data[20:20 + n].decode("utf-8"))
        self.bin = data[28 + n:]
        self.nodes = self.j.get("nodes", [])
        self.parent = {c: i for i, x in enumerate(self.nodes) for c in x.get("children", [])}
        self.keys = {}                                     # node -> {path: (times, values, how)}
        for a in self.j.get("animations", []):
            for c in a["channels"]:
                node, s = c["target"].get("node"), a["samplers"][c["sampler"]]
                if node is None or c["target"]["path"] in self.keys.get(node, {}):
                    continue
                self.keys.setdefault(node, {})[c["target"]["path"]] = (
                    self.read(s["input"])[:, 0].astype(float), self.read(s["output"]).astype(float), s.get("interpolation", "LINEAR"))

    def read(self, n):
        a = self.j["accessors"][n]
        v, w = self.j["bufferViews"][a["bufferView"]], WIDE[a["type"]]
        t = np.dtype(KINDS[a["componentType"]])
        o, step = v.get("byteOffset", 0) + a.get("byteOffset", 0), v.get("byteStride") or t.itemsize * w
        raw = np.frombuffer(self.bin, np.uint8, step * (a["count"] - 1) + t.itemsize * w, o) if a["count"] else np.zeros(0, np.uint8)
        rows = np.lib.stride_tricks.as_strided(raw, (a["count"], t.itemsize * w), (step, 1)).copy() if a["count"] else raw.reshape(0, t.itemsize * w)
        out = rows.view(t).reshape(a["count"], w)
        if a.get("normalized"):
            out = out / float(np.iinfo(t).max)
        return out

    def named(self, name, test):
        """The node of that name, else of that name with Blender's number after it (dgo.001)."""
        for want in (lambda n: n == name, lambda n: n.rsplit(".", 1)[0] == name):
            for i, x in enumerate(self.nodes):
                if want(x.get("name", "")) and test(i, x):
                    return i
        return None

    def at(self, node, path, times):
        """A node's translation / rotation / scale / weights at each of the times."""
        x = self.nodes[node]
        got = self.keys.get(node, {}).get(path)
        if got is None:
            if path == "weights":
                return None
            v = np.array(x.get(path) or {"translation": (0, 0, 0), "rotation": (0, 0, 0, 1), "scale": (1, 1, 1)}[path], float)
            return np.repeat(v[None], len(times), 0)
        t, v, how = got
        if path == "weights":
            v = v.reshape(len(t), -1)
        if how == "CUBICSPLINE":
            v = v.reshape(len(t), 3, -1)[:, 1]
        return between(t, v, times, how == "STEP", path == "rotation")

    def place(self, node, times, memo):
        """Where a node is in the scene at each of the times: matrices."""
        if node in memo:
            return memo[node]
        x = self.nodes[node]
        if "matrix" in x and node not in self.keys:
            m = np.repeat(np.array(x["matrix"], float).reshape(4, 4).T[None], len(times), 0)
        else:
            m = np.repeat(np.eye(4)[None], len(times), 0)
            m[:, :3, :3] = matrix(self.at(node, "rotation", times)) * self.at(node, "scale", times)[:, None, :]
            m[:, :3, 3] = self.at(node, "translation", times)
        if node in self.parent:
            m = self.place(self.parent[node], times, memo) @ m
        memo[node] = m
        return m


def between(t, v, times, step=False, turn=False):
    if len(t) == 1:
        return np.repeat(v[:1], len(times), 0)
    hi = np.clip(np.searchsorted(t, times, side="right"), 1, len(t) - 1)
    lo = hi - 1
    f = np.clip((times - t[lo]) / np.maximum(t[hi] - t[lo], 1e-9), 0, 1)[:, None]
    if step:
        return np.where(f >= 1, v[hi], v[lo])
    a, b = v[lo], v[hi]
    if turn:
        b = np.where((a * b).sum(1, keepdims=True) < 0, -b, b)
    out = a * (1 - f) + b * f
    return out / np.linalg.norm(out, axis=1, keepdims=True) if turn else out


def matrix(q):
    x, y, z, w = (q / np.maximum(np.linalg.norm(q, axis=1, keepdims=True), 1e-12)).T
    return np.stack([1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w), 2 * (x * y + z * w), 1 - 2 * (x * x + z * z),
                     2 * (y * z - x * w), 2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)], 1).reshape(-1, 3, 3)


def turns(a, order):
    """Angles (frames x 3: x, y, z) as the game turns them: YZX a person or a thing, YXZ the camera."""
    (cx, cy, cz), (sx, sy, sz), o, i = np.cos(a).T, np.sin(a).T, np.zeros(len(a)), np.ones(len(a))
    X = np.stack([i, o, o, o, cx, -sx, o, sx, cx], 1).reshape(-1, 3, 3)
    Y = np.stack([cy, o, sy, o, i, o, -sy, o, cy], 1).reshape(-1, 3, 3)
    Z = np.stack([cz, -sz, o, sz, cz, o, o, o, i], 1).reshape(-1, 3, 3)
    return Y @ Z @ X if order == "YZX" else Y @ X @ Z


def angles(m, order, near):
    if order == "YZX":
        out = np.stack([np.arctan2(-m[:, 1, 2], m[:, 1, 1]), np.arctan2(-m[:, 2, 0], m[:, 0, 0]), np.arcsin(np.clip(m[:, 1, 0], -1, 1))], 1)
    else:
        out = np.stack([np.arcsin(np.clip(-m[:, 1, 2], -1, 1)), np.arctan2(m[:, 0, 2], m[:, 2, 2]), np.arctan2(m[:, 1, 0], m[:, 1, 1])], 1)
    return out + 2 * np.pi * np.round((near - out) / (2 * np.pi))


def unscaled(m):
    """The turn of matrices that may carry a size (an armature scaled in Blender)."""
    u, _s, vt = np.linalg.svd(m)
    r = u @ vt
    r[np.linalg.det(r) < 0] *= -1
    return r


def vector(m):
    """Turns as axis times angle: what is between two keys of an edit is between these."""
    c = np.clip((np.trace(m, axis1=1, axis2=2) - 1) / 2, -1, 1)
    a = np.arccos(c)
    v = np.stack([m[:, 2, 1] - m[:, 1, 2], m[:, 0, 2] - m[:, 2, 0], m[:, 1, 0] - m[:, 0, 1]], 1)
    n = np.linalg.norm(v, axis=1)
    out = np.where(n[:, None] > 1e-9, v / np.maximum(n, 1e-9)[:, None] * a[:, None], 0)
    flip = (a > 3.1) & (n < 1e-3)                            # half a turn: its axis is on the diagonal
    for k in np.where(flip)[0]:
        d = np.sqrt(np.maximum(0, (np.diag(m[k]) + 1) / 2))
        out[k] = d / max(1e-9, np.linalg.norm(d)) * a[k]
    return out


def unvector(v):
    a = np.linalg.norm(v, axis=1)
    k = v / np.maximum(a, 1e-12)[:, None]
    h = a / 2
    return matrix(np.concatenate([k * np.sin(h)[:, None], np.cos(h)[:, None]], 1))


def _own(grid, rows):
    """The cutscene's own rows at the file's keys, as Blender had them: between two pictures, in between."""
    return between(np.arange(len(rows)) / 30.0, rows, grid)


def _own_turn(grid, m):
    f = np.clip(grid * 30.0, 0, len(m) - 1)
    lo = np.floor(f).astype(int)
    hi = np.minimum(lo + 1, len(m) - 1)
    return m[lo] @ unvector(vector(np.swapaxes(m[lo], 1, 2) @ m[hi]) * (f - lo)[:, None])


def _least(grid):
    d = np.diff(grid)
    return (MOVED, TURNED, FACED) if not len(d) or np.abs(d * 30 - np.round(d * 30)).max() < 0.02 else (MOVED_OFF, TURNED_OFF, FACED_OFF)


def _grid(sc, nodes, frames):
    best = max((v[0] for n in nodes for p, v in sc.keys.get(n, {}).items()), key=len, default=np.zeros(1))
    g = best[best <= frames / 30.0 + 0.2]
    return g if len(g) else np.zeros(1)


def changes(data, tracks, motion, skeletons):
    """data: the .glb; tracks: [{name, kind, floats, offset, of}] of the show; motion: f32 frames x stride, as exported;
    skeletons: {track: [(name, parent or -1, offset)]} -> ([(track, new f32 rows)], [what to say])."""
    sc = Scene(data)
    frames = len(motion)
    when, out, notes, seen = np.arange(frames) / 30.0, [], [], 0

    def taken(own, delta, grid, turn=False):
        """An edit measured on the file's keys, put on every picture of the cutscene."""
        d = between(grid, delta, when)
        return own + d if not turn else unvector(d) @ own
    for t in tracks:
        o, name = t["offset"], t["name"]
        if t["kind"] == "character" and t["floats"] and name in skeletons:
            bones = skeletons[name]
            skin = next((s for i, s in enumerate(sc.j.get("skins", [])) if _of(sc, s, name)), None)
            if skin is None:
                continue
            seen += 1
            own = motion[:, o:o + t["floats"]].astype(float)
            joint = {sc.nodes[j].get("name", "").lower(): (j, k) for k, j in enumerate(skin["joints"])}
            inv = sc.read(skin["inverseBindMatrices"]).reshape(-1, 4, 4).transpose(0, 2, 1).astype(float)
            grid, memo, skinned = _grid(sc, skin["joints"], frames), {}, []
            for n, _p, _o in bones:
                at = joint.get(n.lower())
                skinned.append(None if at is None else sc.place(at[0], grid, memo) @ inv[at[1]])
            if skinned[0] is None:
                notes.append("%s came back without the bone %s: left as it was" % (name, bones[0][0]))
                continue
            turned = [None if m is None else unscaled(m[:, :3, :3]) for m in skinned]
            new, changed, least = own.copy(), 0, _least(grid)
            # the joint itself: the pose at rest is Blender's to choose (it takes the first picture's)
            move = memo[joint[bones[0][0].lower()][0]][:, :3, 3] - _own(grid, own[:, :3])
            if np.abs(move).max() > least[0]:
                new[:, :3] = taken(own[:, :3], move, grid)
                changed += 1
            for i, (_n, p, _off) in enumerate(bones):
                c = 3 + 3 * i
                if c + 3 > t["floats"] or turned[i] is None or (p >= 0 and turned[p] is None):
                    continue
                local = turned[i] if p < 0 else np.swapaxes(turned[p], 1, 2) @ turned[i]
                was = turns(own[:, c:c + 3], "YZX")
                d = vector(local @ np.swapaxes(_own_turn(grid, was), 1, 2))
                if np.linalg.norm(d, axis=1).max() > least[1]:
                    new[:, c:c + 3] = angles(taken(was, d, grid, True), "YZX", own[:, c:c + 3])
                    changed += 1
            if changed:
                out.append((name, new.astype("<f4")))
        elif t["kind"] in ("prop", "camera") and t["floats"] >= 6:
            cam = t["kind"] == "camera"
            n = sc.named("camera", lambda i, x: "camera" in x) if cam else sc.named(name, lambda i, x: "mesh" in x or x.get("children"))
            if n is None and cam:                          # an older exporter hangs the camera on a node of its own
                n = next((i for i, x in enumerate(sc.nodes) if "camera" in x), None)
            if n is None:
                if cam:
                    notes.append("No camera in the file: the scene's camera stays (in Blender's export, tick Include > Cameras)")
                continue
            seen += 1
            own, order = motion[:, o:o + t["floats"]].astype(float), "YXZ" if cam else "YZX"
            line = [n]
            while line[-1] in sc.parent:
                line.append(sc.parent[line[-1]])
            grid = _grid(sc, line, frames)
            m = sc.place(n, grid, {})
            move = m[:, :3, 3] - _own(grid, own[:, :3])
            was = turns(own[:, 3:6], order)
            d = vector(unscaled(m[:, :3, :3]) @ np.swapaxes(_own_turn(grid, was), 1, 2))
            new, least = own.copy(), _least(grid)
            if np.abs(move).max() > least[0]:
                new[:, :3] = taken(own[:, :3], move, grid)
            if np.linalg.norm(d, axis=1).max() > least[1]:
                new[:, 3:6] = angles(taken(was, d, grid, True), order, own[:, 3:6])
            if (new != own).any():
                out.append((name, new.astype("<f4")))
        elif t["kind"] == "facial" and t.get("of"):
            n = next((i for i, x in enumerate(sc.nodes) if "weights" in sc.keys.get(i, {}) and "skin" in x
                      and _of(sc, sc.j["skins"][x["skin"]], t["of"])), None)
            if n is None:
                continue
            own, grid = motion[:, o:o + t["floats"]].astype(float), sc.keys[n]["weights"][0]
            w = sc.at(n, "weights", grid)
            many = min(w.shape[1], own.shape[1])
            was = _own(grid, own[:, :many])
            if w.max() <= 1.0001 and w.min() >= -0.0001:   # a shape key goes from 0 to 1 in Blender, the game's a little over
                was = np.clip(was, 0, 1)
            d = w[:, :many] - was
            if np.abs(d).max() > _least(grid)[2]:
                new = own.copy()
                new[:, :many] = taken(own[:, :many], d, grid)
                out.append((name, new.astype("<f4")))
    if not seen:
        raise ValueError("nobody and nothing of this cutscene is in that file (its parts are found by their names)")
    return out, notes


def _of(sc, skin, name):
    """A skin is of the character whose armature it hangs under."""
    n = skin["joints"][0]
    names = [skin.get("name", "")]
    while n in sc.parent:
        n = sc.parent[n]
        names.append(sc.nodes[n].get("name", ""))
    return any(x == name or x.rsplit(".", 1)[0] == name for x in names)
