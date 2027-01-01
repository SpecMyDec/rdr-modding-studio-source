"""The body lying by the buyable ending (2026-12-28, the user: "add a dead Pig Josh model by the train"): a character's own model put
into the first moment of its own get-up clip and written as a still .xmod -- made at Build from the user's game files."""
import math
import re


def bones_of(skel):
    """[(name, parent or -1, (x, y, z) from its parent)] in the file's order, which is the clips' order."""
    out, stack = [], []
    text = skel.decode("latin-1") if isinstance(skel, (bytes, bytearray)) else skel
    for ln in text.splitlines():
        w = ln.split()
        if not w:
            continue
        if w[0] == "bone" and len(w) > 1:
            out.append([w[1], stack[-1] if stack else -1, (0.0, 0.0, 0.0)])
            stack.append(len(out) - 1)
        elif w[0] == "offset" and stack:
            out[stack[-1]][2] = tuple(float(v) for v in w[1:4])
        elif w[0] == "}" and stack:
            stack.pop()
    return [tuple(b) for b in out]


def _turn(x, y, z):
    """The game's own order (survival_coop.inl FromEuler), for row vectors."""
    import numpy as np
    cx, sx, cy, sy, cz, sz = math.cos(x), math.sin(x), math.cos(y), math.sin(y), math.cos(z), math.sin(z)
    ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    rz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    return (ry @ rz @ rx).T


def pose(bones, row):
    """[(3x3, place)] of each bone in model space, the clip's row: the root's place, then three turns a bone."""
    import numpy as np
    out = []
    for i, (_n, up, off) in enumerate(bones):
        a = row[3 + 3 * i:6 + 3 * i]
        r = _turn(*a) if len(a) == 3 else np.eye(3)
        if up < 0:
            out.append((r, np.array(row[:3], float)))
        else:
            R, p = out[up]
            out.append((r @ R, np.array(off) @ R + p))
    return out


def _facing(t):
    """A triangle the way round its corners' normals say (2026-12-28, the user: "missing geometry, including ... part of his stomach":
    one strip of Pig Josh's own file runs the other way, the game's own drawing of a character shows both sides)."""
    import numpy as np
    p = [np.array(c.position) for c in t.corners]
    f = np.cross(p[1] - p[0], p[2] - p[0])
    return t if float(f @ sum(np.array(c.normal) for c in t.corners)) >= 0 else type(t)(t.material, (t.corners[0], t.corners[2], t.corners[1]))


def posed(model, skel, row, cut=(), parts=(), stump=None):
    """The model's triangles in that pose, as builder corners with no bones. cut: bones it has lost, all past them with them, as the
    game folds them away; parts: [(model, bone)] pieces the game hangs on a bone (a face, a plate); stump: (tris, bone, size) of
    stump_models, at the joint."""
    import numpy as np
    from .modeladd import _lib
    builder, mod = _lib()[:2]
    bones = bones_of(skel)
    rest = []
    for _n, up, off in bones:
        rest.append(np.array(off, float) + (rest[up] if up >= 0 else 0))
    now = pose(bones, row)
    names = [b[0] for b in bones]
    gone = {}
    for i, (n, up, _off) in enumerate(bones):
        if n in cut:
            gone[i] = now[i][1]
        elif up in gone:
            gone[i] = gone[up]
    for i, at in gone.items():
        now[i] = (np.eye(3) * 0.001, at)
    tris, mats = builder.triangles_of(mod.read(model))
    tris = [_facing(t) for t in tris]
    mats = list(mats)
    for piece, bone in parts:
        b = names.index(bone) if bone in names else -1
        if b < 0 or b in gone or not piece:
            continue
        more, mm = builder.triangles_of(mod.read(piece))
        put_at = lambda c: builder.Corner(tuple(float(p + q) for p, q in zip(c.position, rest[b])), c.normal, uv1=c.uv1, bone=b)   # noqa: E731
        tris += [_facing(builder.Triangle(t.material + len(mats), tuple(put_at(c) for c in t.corners))) for t in more]
        mats += list(mm)
    done = {}

    def put(c):
        key = (c.position, c.normal, c.uv1, c.bone, c.blend)
        if key not in done:
            p, n = np.zeros(3), np.zeros(3)
            for b, w in builder.blend_to_weights(c.bone, c.blend).items():
                if b >= len(bones):
                    b = 0
                R, at = now[b]
                p += w * ((np.array(c.position) - rest[b]) @ R + at)
                n += w * (np.array(c.normal) @ R)
            n /= np.linalg.norm(n) or 1.0
            done[key] = builder.Corner(tuple(float(v) for v in p), tuple(float(v) for v in n), uv1=c.uv1)
        return done[key]
    out = [builder.Triangle(t.material, tuple(put(c) for c in t.corners)) for t in tris]
    if gone:   # (what is folded into the joint is no picture)
        out = [t for t in out if np.linalg.norm(np.cross(np.subtract(t.corners[1].position, t.corners[0].position),
                                                         np.subtract(t.corners[2].position, t.corners[0].position))) > 1e-7]
    if stump and stump[1] in names:
        shape, bone, size = stump
        b = names.index(bone)
        at, up = now[b][1], now[bones[b][1]]
        y = at - up[1]
        y /= np.linalg.norm(y) or 1.0
        x = up[0][0] - y * float(up[0][0] @ y)
        x /= np.linalg.norm(x) or 1.0
        R = np.array([x, y, np.cross(x, y)])
        f = lambda v: tuple(float(q) for q in v)                # noqa: E731
        for _m, P, N, U in shape:
            out.append(builder.Triangle(len(mats), tuple(builder.Corner(f(np.array(p) * size @ R + at), f(np.array(n) @ R), uv1=f(u)) for p, n, u in zip(P, N, U))))
        mats.append(mod.Material(name="stump", illum=1, ambient=(1.0,) * 4, diffuse=(1.0,) * 4, specular=(0.0, 0.0, 0.0, 1.0), textures=["sv_stump"], params=[], packets=[]))
    return out, mats


# what he has lost (2026-12-28, the user: "have his left arm be missing, with his bone sticking out"), what the game hangs on him
LOST, STUMP_SIZE = "shoulder_l", 0.145
PARTS = (("_face", "head"), ("_arm_shield_r_01", "elbow_r"))


def body(read, code, clip, picture=None, frame=0, lie=True):
    """The still model's bytes: `code`'s own model lying as the clip's frame has it, its lowest point on the ground (lie), drawn
    with `picture` (a .tex by name) when given."""
    from . import animbatch as AB
    from .modeladd import _lib
    builder, mod = _lib()[:2]
    code = code.lower()
    raw = read("SWAT.DAT", code + "_lod_01.xmod")
    skel, anim = read("SWAT.DAT", code + ".skel"), read("SWAT.DAT", clip + ".anim")
    if not raw or not skel or not anim:
        raise ValueError("%s: its model, skeleton or the clip %s is not in SWAT.DAT" % (code, clip))
    a = AB.decode_clip(anim, clip)
    row = list(a.at_key(min(frame, a.keys - 1)))
    row[0] = row[2] = 0.0
    from . import stump_models as SM
    kept = code + "01"
    parts = [(read("SWAT.DAT", code + x + ".xmod"), bone) for x, bone in PARTS]
    tris, mats = posed(raw, skel, row, (LOST,), [p for p in parts if p[0]], (SM.tris(SM.LIMB), LOST, STUMP_SIZE))
    low = sorted(c.position[1] for t in tris for c in t.corners)
    low = low[len(low) // 200] if lie else 0.0
    tris = [builder.Triangle(t.material, tuple(builder.Corner((c.position[0], c.position[1] - low, c.position[2]), c.normal, uv1=c.uv1)
                                               for c in t.corners)) for t in tris]
    one = (1.0, 1.0, 1.0, 1.0)
    new = [mod.Material(name="sv%d" % i, illum=1, ambient=one, diffuse=one, specular=(0.0, 0.0, 0.0, 1.0),
                        textures=[(picture if picture and (m.textures or [kept])[0].lower() == kept else None) or (m.textures or [re.sub(r"\W", "", code)])[0]],
                        params=[], packets=[]) for i, m in enumerate(mats)]
    return mod.write(builder.build(tris, new))


# ---- the boss fight a buyable ending starts (2026-12-28, the user: "when you buy the ending I want it to trigger a bossfight where Pig
# Josh stands up and we have a camera pan in shot showing him standing up and then yelling")
MODEL = "sv_boss_body"
RISE, BARRIER = "boss_rise", "boss_barrier"          # beside the mode's rules, as zspawn_<name>.anim
RISE_CLIPS = ("pgj_for_gup", "pgj_stn_idl_11")       # on his belly -> up, then the yell
CRAWL_PACE, CRAWL_SECS, CRAWL_WAY = 0.85, 2.7, 2.4   # (2026-12-28, the user: "Change his getting up animation to him crawling forward
#                                                      then getting up, facing the camera and have him shout")
BARRIER_CLIP = "pgj_dyn_sp1_fir"                     # his own dynamite barrier's move


def _rows(raw, name):
    """A clip's frames, 30 a second, as lists of 162 numbers."""
    import struct
    from .survival import clip_plain
    b = clip_plain(raw, name)
    n = struct.unpack_from("<I", b, 4)[0]
    return [list(struct.unpack_from("<162f", b, 17 + 648 * k)) for k in range(n)]


def _plain(rows):
    import struct
    return b"\0\0\0\0" + struct.pack("<II", len(rows), 162) + b"\0" * 5 + b"".join(struct.pack("<162f", *r) for r in rows)


def _mix(a, b, t):
    out = [x + (y - x) * t for x, y in zip(a[:3], b[:3])]
    return out + [x + ((y - x + math.pi) % (2 * math.pi) - math.pi) * t for x, y in zip(a[3:], b[3:])]


def _crawl(read, code, lying):
    """His crawl's frames: the crawling zombie's (personal builds, where that clip is; [] else), on his own belly's height."""
    try:
        from . import zombieclips as Z
        raw = Z.clips()["zmb_crawl.anim"]
    except (ImportError, KeyError, AttributeError):
        return []
    rows = _rows(raw, "zmb_crawl")
    n = int(CRAWL_SECS * 30)
    out = []
    for k in range(n):
        f = k * CRAWL_PACE % len(rows)
        i = int(f)
        r = _mix(rows[i], rows[(i + 1) % len(rows)], f - i)
        r[0] = r[2] = 0.0
        r[1] = lying + .06 * math.sin(4 * math.pi * f / len(rows))   # (his belly is what he lies on: heaved along)
        out.append(r)
    return out


def clips(read):
    """({file: bytes}, {name: seconds}): from lying on his belly a crawl, the get-up, the yell -- in place, the game's code moves him
    along while he crawls -- and his barrier's move; the seconds: "up" when the yell begins, "rise" and "barrier" whole, "crawl" and
    "crawled" when he sets off and is there, "way" how far (metres)."""
    def get(n):
        raw = read("SWAT.DAT", n + ".anim")
        if not raw:
            raise ValueError("the clip %s is not in SWAT.DAT" % n)
        return _rows(raw, n)
    up, yell = get(RISE_CLIPS[0]), get(RISE_CLIPS[1])
    n = len(up) - 1
    x0, z0 = up[0][0], up[0][2]
    for k, r in enumerate(up):                       # (the body lies over the spot: the clip's own way from there taken out evenly)
        r[0] -= x0 * (1 - k / n)
        r[2] -= z0 * (1 - k / n)
    blend = 8                                        # (from the last of the one into the first of the other)
    mid = [_mix(up[-1], yell[0], (k + 1) / (blend + 1)) for k in range(blend)]
    low = up[0][1]
    crawl, at = _crawl(read, "pgj", low), (0.0, 0.0)
    first = []
    if crawl:
        lie = [list(up[0]) for _ in range(12)]                  # (a moment still, then into it, and out of it onto his belly again)
        a = [_mix(up[0], crawl[0], (k + 1) / 11) for k in range(10)]
        b = [_mix(crawl[-1], up[0], (k + 1) / 11) for k in range(10)]
        first = lie + a + crawl + b
        at = ((len(lie) + 6) / 30.0, (len(lie) + len(a) + len(crawl)) / 30.0)
    rise = first + up + mid + yell
    bar = get(BARRIER_CLIP)
    return ({"zspawn_%s.anim" % RISE: _plain(rise), "zspawn_%s.anim" % BARRIER: _plain(bar)},
            dict(crawl=at[0], crawled=at[1], way=CRAWL_WAY if crawl else 0.0, up=(len(first) + len(up) + blend) / 30.0, rise=(len(rise) - 1) / 30.0, barrier=(len(bar) - 1) / 30.0))


# ---- the train they leave on: its engine and coal car as they stand in the level, which way it goes, where the players stand on it
ENGINE, COAL = r"steamer|locomotive|_engine|_loco", r"coal|tender"


def _tris(rsc, data):
    import struct
    import numpy as np
    pts = np.array([v.position for v in rsc.read_mod0(data).vertices], float)
    lists, batches = struct.unpack_from("<I", data, 24)[0], struct.unpack_from("<I", data, 8)[0]
    out = []
    for i in range(data[0]):
        c, _t, rec = struct.unpack_from("<HHI", data, struct.unpack_from("<I", data, batches + 4 * i)[0])
        for k in range(c):
            _nv, ni, v0, i0 = struct.unpack_from("<4H", data, rec + 20 * k + 8)
            for t in rsc.strip_triangles(struct.unpack_from("<%dH" % ni, data, lists + 2 * i0)):
                if max(t[:3]) + v0 < len(pts):
                    out.append(pts[[v0 + q for q in t[:3]]])
    return np.array(out) if out else np.zeros((0, 3, 3))


def _fires(folder):
    """[((x, z), (x, z))]: the lines a fire burns along in the level's own files."""
    import os
    out = []
    for f in sorted(os.listdir(folder)):
        if not f.lower().endswith(".lnes"):
            continue
        text = open(os.path.join(folder, f), encoding="latin-1").read()
        for m in re.finditer(r"node\s+(line_ptx\w*fire\w*)\s*\{.*?Vertices\s+(\d+)\s*\{([^}]*)\}", text, re.S):
            v = [float(q) for q in m.group(3).split()]
            pts = [(v[i], v[i + 2]) for i in range(0, len(v) - 2, 3)]
            out += list(zip(pts, pts[1:])) or [(q, q) for q in pts]
    return out


def _off_line(x, z, a, b):
    dx, dz = b[0] - a[0], b[1] - a[1]
    u = max(0.0, min(1.0, ((x - a[0]) * dx + (z - a[1]) * dz) / ((dx * dx + dz * dz) or 1)))
    return math.hypot(x - a[0] - u * dx, z - a[1] - u * dz)


def _seats(tris, most=4, apart=1.25, fires=(), clear=1.35):
    """Places to stand on top of a car: the flattest, highest ones, `apart` metres from each other and `clear` from a fire."""
    import numpy as np
    lo, hi = tris.reshape(-1, 3).min(0), tris.reshape(-1, 3).max(0)
    step, grid = 0.25, {}
    nx, nz = int((hi[0] - lo[0]) / step) + 1, int((hi[2] - lo[2]) / step) + 1
    top = np.full((nx, nz), -1e9)
    a, b, c = tris[:, 0], tris[:, 1], tris[:, 2]
    d = (b[:, 2] - c[:, 2]) * (a[:, 0] - c[:, 0]) + (c[:, 0] - b[:, 0]) * (a[:, 2] - c[:, 2])
    ok = np.abs(d) > 1e-6
    a, b, c, d = a[ok], b[ok], c[ok], d[ok]
    for i in range(nx):
        for j in range(nz):
            x, z = lo[0] + (i + .5) * step, lo[2] + (j + .5) * step
            u = ((b[:, 2] - c[:, 2]) * (x - c[:, 0]) + (c[:, 0] - b[:, 0]) * (z - c[:, 2])) / d
            v = ((c[:, 2] - a[:, 2]) * (x - c[:, 0]) + (a[:, 0] - c[:, 0]) * (z - c[:, 2])) / d
            q = (u >= -1e-6) & (v >= -1e-6) & (u + v <= 1 + 1e-6)
            if q.any():
                top[i, j] = (u * a[:, 1] + v * b[:, 1] + (1 - u - v) * c[:, 1])[q].max()
    cand = []
    for i in range(2, nx - 2):
        for j in range(2, nz - 2):
            box = top[i - 2:i + 3, j - 2:j + 3]
            if box.min() < -1e8:
                continue
            cand.append((float(box.max() - box.min()) - 0.35 * float(top[i, j] - lo[1]), i, j))
    out = []
    for _s, i, j in sorted(cand):
        at = (float(lo[0] + (i + .5) * step), float(top[i, j]), float(lo[2] + (j + .5) * step))
        if all(math.hypot(at[0] - q[0], at[2] - q[2]) >= apart for q in out) and all(_off_line(at[0], at[2], *q) >= clear for q in fires):
            out.append(at)
        if len(out) >= most:
            break
    return out


def _drawn(rsc, data):
    """A model's triangles by the reader the models are shown with. (_tris gives a piece of more than one part some wrong ones: the
    ground under a shield part came out 13 cm too high, 2026-12-30; and the riders stood in the coal up to their hats, 12-31. The flat
    car's places stay on _tris: the game stands the players on its collision there.)"""
    import numpy as np
    me = rsc.read_mod0(data)
    pts = np.array([v.position for v in me.vertices], float)
    out = [pts[list(t[:3])] for b in me.batches for q in b
           for t in rsc.strip_triangles(me.indices[q.first_index:q.first_index + q.indices]) if max(t[:3]) < len(pts)]
    return np.array(out) if out else np.zeros((0, 3, 3))


def floors(folder, level, points):
    """[[height, ...]] of what the map in `folder` draws straight over or under each point (x, y, z), None when it can't be read."""
    import os
    import numpy as np
    from .modeladd import _lib
    rsc = _lib()[4]
    big = os.path.join(folder, level + ".xrsc")
    if not os.path.isfile(big):
        return None
    chunks = rsc.read_chunks(open(big, "rb").read())
    out = [[] for _ in points]
    for f in sorted(os.listdir(folder)):
        if not f.lower().endswith(".xznes"):
            continue
        text = open(os.path.join(folder, f), encoding="latin-1").read()
        for m in re.finditer(r"zone_\w+\s*\{(.*?resourceIndexXbox\s+(\d+).*?matrix\s*\{([^}]*)\})", text, re.S):
            i, mt = int(m.group(2)), [float(v) for v in m.group(3).split()]
            if "{" in m.group(1)[:m.group(1).index("matrix")] or not 0 < i <= len(chunks) or len(mt) < 12:
                continue
            try:
                t = _drawn(rsc, chunks[i - 1].data)
            except Exception:                                   # noqa: BLE001  (no mesh there)
                continue
            if not len(t):
                continue
            mt = np.array(mt[:12]).reshape(4, 3)
            t = t @ mt[:3] + mt[3]
            t = t[np.isfinite(t).all((1, 2))]
            for k, (x, _y, z) in enumerate(points):
                q = t[(t[:, :, 0].min(1) <= x) & (t[:, :, 0].max(1) >= x) & (t[:, :, 2].min(1) <= z) & (t[:, :, 2].max(1) >= z)]
                if not len(q):
                    continue
                a, b, c = q[:, 0], q[:, 1], q[:, 2]
                d = (b[:, 2] - c[:, 2]) * (a[:, 0] - c[:, 0]) + (c[:, 0] - b[:, 0]) * (a[:, 2] - c[:, 2])
                ok = np.abs(d) > 1e-6
                a, b, c, d = a[ok], b[ok], c[ok], d[ok]
                u = ((b[:, 2] - c[:, 2]) * (x - c[:, 0]) + (c[:, 0] - b[:, 0]) * (z - c[:, 2])) / d
                v = ((c[:, 2] - a[:, 2]) * (x - c[:, 0]) + (a[:, 0] - c[:, 0]) * (z - c[:, 2])) / d
                hit = (u >= 0) & (v >= 0) & (u + v <= 1)
                out[k] += [float(w) for w in (u * a[:, 1] + v * b[:, 1] + (1 - u - v) * c[:, 1])[hit]]
    return out


def train_in(folder, level):
    """{zones: [names, the engine first], way: (x, z), seats: [(x, y, z)]} of the map in `folder` (its .xznes / .xrsc), or None."""
    import os
    import numpy as np
    from .modeladd import _lib
    rsc = _lib()[4]
    big = os.path.join(folder, level + ".xrsc")
    if not os.path.isfile(big):
        return None
    found, wreck = {}, []
    for f in sorted(os.listdir(folder)):
        if not f.lower().endswith(".xznes"):
            continue
        text = open(os.path.join(folder, f), encoding="latin-1").read()
        for m in re.finditer(r"(zone_\w+)\s*\{(.*?resourceIndexXbox\s+(\d+).*?matrix\s*\{([^}]*)\})", text, re.S):
            name = m.group(1)
            kind = "engine" if re.search(ENGINE, name, re.I) else "coal" if re.search(COAL, name, re.I) else None
            if kind and "{" not in m.group(2)[:m.group(2).index("matrix")]:
                found.setdefault(kind, []).append((name, int(m.group(3)), [float(v) for v in m.group(4).split()]))
            if "wreck" in name.lower() and "{" not in m.group(2)[:m.group(2).index("matrix")]:
                wreck.append((name, int(m.group(3)), [float(v) for v in m.group(4).split()]))
    if not found.get("engine"):
        return None
    chunks = rsc.read_chunks(open(big, "rb").read())

    def geometry(z, read=_tris):
        t, mt = read(rsc, chunks[z[1] - 1].data), np.array(z[2][:12]).reshape(4, 3)
        return t @ mt[:3] + mt[3]
    engine = found["engine"][0]
    eg = geometry(engine)
    if not len(eg):
        return None
    mid = lambda t: (t.reshape(-1, 3).min(0) + t.reshape(-1, 3).max(0)) / 2          # noqa: E731
    cars = sorted(((float(np.linalg.norm(mid(g) - mid(eg))), z, g) for z, g in ((z, geometry(z)) for z in found.get("coal", [])) if len(g)),
                  key=lambda q: q[0])
    cars = [q for q in cars if q[0] < 16][:1]
    span = eg.reshape(-1, 3).max(0) - eg.reshape(-1, 3).min(0)
    way = (mid(eg) - mid(cars[0][2])) if cars else np.array([span[0] if span[0] >= span[2] else 0, 0, span[2] if span[2] > span[0] else 0])
    way = np.array([way[0], way[2]])
    way = way / (np.linalg.norm(way) or 1)
    # the riders on top of the coal as it is drawn, out of its fire
    # (the rearmost first: the camera follows from behind, and a player alone stood hidden behind the fire, 2026-12-31)
    seats = sorted(_seats(geometry(cars[0][1] if cars else engine, _drawn), fires=_fires(folder)), key=lambda q: q[0] * way[0] + q[2] * way[1])
    # the yard the wreck shuts in, and the flat car in it (2026-12-28, the user: "teleport the player onto the flat train car in the middle
    # of the train yard. Lock the player in the train yard")
    shapes = [(z[0], geometry(z)) for z in wreck]
    shapes = [(n, g.reshape(-1, 3)) for n, g in shapes if len(g)]
    yard, stand = None, []
    if len(shapes) >= 3:
        lo, hi = np.min([g.min(0) for _n, g in shapes], 0), np.max([g.max(0) for _n, g in shapes], 0)
        yard = [round(float(v), 2) for v in (lo[0], lo[2], hi[0], hi[2])]
        flat = [g.reshape(-1, 3, 3) for n, g in shapes if re.search(r"flat", n, re.I)]
        stand = _seats(flat[0]) if flat else []
    return dict(zones=[engine[0]] + [q[1][0] for q in cars], way=(float(way[0]), float(way[1])), seats=seats, yard=yard, stand=stand)
