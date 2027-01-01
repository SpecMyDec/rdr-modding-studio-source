"""Collision generated from a level's models: a start to edit (Collision editor: Auto-generate collision).

2026-11-18. A level whose models came in without collision (a blank slate with imported models, a map whose export
had the add-on's generator off) gets collision from what it draws:

1. every model's triangles where it stands (its zone node's matrix applied, as the viewport places it: x' = r0 x +
   r3 y + r6 z + px ...);
2. simplified by clustering: corners within `cell` metres of each other made one (small details fold away, a wall
   stays a wall), triangles left with no size dropped, the same triangle twice kept once;
3. cut into shells by place (`tile` metres square), each within what one shell takes, written with
   collcreate.add as bound_auto_NN -- replaced on the next run when asked.
"""
import math

MAX_SHELL = 6000          # faces a generated shell holds at most (a tile with more is split again)


def _shell_boxes(lvl, ignore=lambda name: False):
    """[(lo, hi)] world boxes of the level's collision shells (bounds' vertices; their matrices are identity)."""
    from . import scene, geomedit
    rs = lvl._load_rsc()
    out = []
    if rs is None:
        return out
    for n in lvl.nodes:
        if n.kind != "bound" or ignore(n.name):
            continue
        ci = scene.chunk_of(n)
        try:
            vs = geomedit.bound_verts(rs.raw(ci))["verts"]
        except Exception:                                   # noqa: BLE001
            continue
        if vs:
            off = list(n.xyz()) if n.pos else [0.0, 0.0, 0.0]
            out.append(([min(v[k] for v in vs) + off[k] for k in range(3)],
                        [max(v[k] for v in vs) + off[k] for k in range(3)]))
    return out


def level_triangles(lvl, skip_existing=True, ignore=lambda name: False, unclaimed=True):
    """[(a, b, c)] of the level's models in world space. skip_existing: not the models that have collision already
    -- their own shell (bound_X of zone_X), or standing wholly inside a shell's box (a level's merged collision)
    -- 2026-11-18. ignore(name): shells not to count (the generated ones about to be replaced)."""
    rg = lvl.render_geometry()
    by_chunk = {m["chunk"]: m for m in rg.get("meshes", [])}
    from . import scene
    placed = {}
    skip = set()
    boxes = []
    if skip_existing:
        links = lvl.links()
        for n in lvl.nodes:
            if n.kind == "zone" and links.get(n.uid) is not None and not ignore(lvl.by_uid(links[n.uid]).name):
                skip.add(n.uid)
        boxes = _shell_boxes(lvl, ignore)
    lvl._autogen_skipped = 0
    lvl._autogen_skip_ci = set()
    try:
        from .modeladd import is_sky_zone as _sky
    except Exception:                                           # noqa: BLE001
        _sky = lambda name: False                               # noqa: E731
    for n in lvl.nodes:
        if n.kind != "zone":
            continue
        if _sky(n.name or ""):   # (the sky dome: never solid -- 2026-12-25, a sphere round the whole map)
            c0 = scene.chunk_of(n)
            if c0 is not None:
                lvl._autogen_skip_ci.add(c0)
            continue
        if n.uid in skip:
            lvl._autogen_skipped += 1
            c0 = scene.chunk_of(n)
            if c0 is not None:
                lvl._autogen_skip_ci.add(c0)
            continue
        ci = scene.chunk_of(n)
        if ci is None or ci not in by_chunk:
            continue
        rot = [x.value for x in n.rot] if len(getattr(n, "rot", []) or []) == 9 else None
        pos = [x.value if hasattr(x, "value") else float(x) for x in n.pos] if n.pos else [0.0, 0.0, 0.0]
        placed.setdefault(ci, []).append((rot, pos))
    tris = []
    lvl._autogen_groups = []   # (local corners, indices, rot, pos) a placed model each: simple_triangles' input
    for ci, m in by_chunk.items():
        if ci not in placed and (ci in getattr(lvl, "_autogen_skip_ci", ()) or not unclaimed):
            continue                                        # drawn only by models skipped above, or by no node
        P, I = m["positions"], m["indices"]
        vs = [tuple(P[k:k + 3]) for k in range(0, len(P), 3)]
        for rot, pos in placed.get(ci, [(None, (0.0, 0.0, 0.0))]):
            if rot:
                r = rot
                w = [(r[0] * x + r[3] * y + r[6] * z + pos[0], r[1] * x + r[4] * y + r[7] * z + pos[1],
                      r[2] * x + r[5] * y + r[8] * z + pos[2]) for x, y, z in vs]
            else:
                w = [(x + pos[0], y + pos[1], z + pos[2]) for x, y, z in vs]
            if boxes and w:
                lo = [min(p[k] for p in w) for k in range(3)]
                hi = [max(p[k] for p in w) for k in range(3)]
                if any(all(b[0][k] - 0.25 <= lo[k] and hi[k] <= b[1][k] + 0.25 for k in range(3)) for b in boxes):
                    lvl._autogen_skipped += 1
                    continue                                # inside collision there already
            lvl._autogen_groups.append((vs, I, rot, pos))
            for k in range(0, len(I) - 2, 3):
                tris.append((w[I[k]], w[I[k + 1]], w[I[k + 2]]))
    return tris


def _place(rot, pos, p):
    x, y, z = p
    if rot:
        r = rot
        return (r[0] * x + r[3] * y + r[6] * z + pos[0], r[1] * x + r[4] * y + r[7] * z + pos[1],
                r[2] * x + r[5] * y + r[8] * z + pos[2])
    return (x + pos[0], y + pos[1], z + pos[2])


def _box_tris(lo, hi, rot, pos):
    """The 12 triangles of a box (lo..hi in the model's own space) where the model stands, faces outward."""
    c = [(lo[0] if i & 1 else hi[0], lo[1] if i & 2 else hi[1], lo[2] if i & 4 else hi[2]) for i in range(8)]
    quads = [(0, 2, 6, 4), (1, 5, 7, 3), (0, 4, 5, 1), (2, 3, 7, 6), (0, 1, 3, 2), (4, 6, 7, 5)]
    w = [_place(rot, pos, q) for q in c]
    mid = [sum(p[k] for p in w) / 8.0 for k in range(3)]
    out = []
    for a, b, cc, d in quads:
        for t in ((w[a], w[b], w[cc]), (w[a], w[cc], w[d])):
            ux, uy, uz = (t[1][k] - t[0][k] for k in range(3))
            vx, vy, vz = (t[2][k] - t[0][k] for k in range(3))
            n = (uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx)
            f = [sum(t[j][k] for j in range(3)) / 3.0 - mid[k] for k in range(3)]
            out.append(t if n[0] * f[0] + n[1] * f[1] + n[2] * f[2] >= 0 else (t[0], t[2], t[1]))
    return out


def _area2(t):
    ux, uy, uz = (t[1][k] - t[0][k] for k in range(3))
    vx, vy, vz = (t[2][k] - t[0][k] for k in range(3))
    cx, cy, cz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
    return cx * cx + cy * cy + cz * cz


def simple_triangles(lvl, box_max=6.0, slab=0.35, min_area=0.15):
    """Collision kept simple, as the game's own levels have it (2026-12-25, the user: "the auto collision generator
    needs some improving. I've noticed, the simpler the collision models, the better from looking at other levels"):
    a model no bigger than `box_max` metres (barrels, crates, fences, rocks, furniture) is one box turned with it; a
    thin flat one (a floor, a wall panel, a roof sheet: thinner than `slab`) a slab; a bigger one keeps its own faces,
    less the slivers smaller than `min_area` square metres (simplify() then merges its corners). -> [(a, b, c)]"""
    out = []
    boxes = slabs = kept = 0
    for vs, I, rot, pos in getattr(lvl, "_autogen_groups", []):
        if not vs or len(I) < 3:
            continue
        lo = [min(v[k] for v in vs) for k in range(3)]
        hi = [max(v[k] for v in vs) for k in range(3)]
        ext = sorted(hi[k] - lo[k] for k in range(3))
        if len(I) // 3 <= 12:
            pass                                             # already as simple as a box
        elif ext[2] <= box_max:
            out.extend(_box_tris(lo, hi, rot, pos)); boxes += 1
            continue
        elif ext[0] <= slab:
            out.extend(_box_tris(lo, hi, rot, pos)); slabs += 1
            continue
        kept += 1
        w = [_place(rot, pos, v) for v in vs]
        for k in range(0, len(I) - 2, 3):
            t = (w[I[k]], w[I[k + 1]], w[I[k + 2]])
            if _area2(t) >= 4.0 * min_area * min_area:
                out.append(t)
    lvl._autogen_simple = (boxes, slabs, kept)
    return out


# ---- smooth outlines and stairs as ramps (2026-12-25, the user: "the rounded bushes aren't the best though, they're all
# rough and catch the player when you bump into it, so do most walls. We need it more smooth and rounded transitions so
# the player doesn't get caught on random geometry ... Auto collision also doesn't get stairs right, It needs to make
# slopes on them"): the small models standing next to each other (a hedge of bush pieces, a wall of panels) become one
# piece -- their outline seen from above, traced on a 0.25 m grid, gaps closed, simplified, its corners rounded, raised
# from its lowest to its highest point (one wall all round and a lid): no seams, no corners sticking out between pieces.
# A model whose flat faces climb in steps (3 or more, 0.08-0.4 m apart) becomes one ramp over its footprint.

def _tri_cells(t, cell, cells):
    """The grid cells (x, z) a triangle covers seen from above -- its inside and its edges (a wall is a line)."""
    (ax, _ay, az), (bx, _by, bz), (cx, _cy, cz) = t
    for (px, pz), (qx, qz) in (((ax, az), (bx, bz)), ((bx, bz), (cx, cz)), ((cx, cz), (ax, az))):
        n = max(1, int(max(abs(qx - px), abs(qz - pz)) / (cell * 0.5)) + 1)
        for i in range(n + 1):
            f = i / n
            cells.add((int(math.floor((px + (qx - px) * f) / cell)), int(math.floor((pz + (qz - pz) * f) / cell))))
    d = (bz - cz) * (ax - cx) + (cx - bx) * (az - cz)
    if abs(d) < 1e-9:
        return
    x0, x1 = int(math.floor(min(ax, bx, cx) / cell)), int(math.floor(max(ax, bx, cx) / cell))
    z0, z1 = int(math.floor(min(az, bz, cz) / cell)), int(math.floor(max(az, bz, cz) / cell))
    if (x1 - x0 + 1) * (z1 - z0 + 1) > 40000:
        return
    for gx in range(x0, x1 + 1):
        for gz in range(z0, z1 + 1):
            px, pz = (gx + 0.5) * cell, (gz + 0.5) * cell
            l1 = ((bz - cz) * (px - cx) + (cx - bx) * (pz - cz)) / d
            l2 = ((cz - az) * (px - cx) + (ax - cx) * (pz - cz)) / d
            if l1 >= -0.01 and l2 >= -0.01 and l1 + l2 <= 1.01:
                cells.add((gx, gz))


def _solid(cells):
    """The cells with gaps of one cell closed and the holes filled -> set."""
    grown = set()
    for gx, gz in cells:
        for dx in (-1, 0, 1):
            for dz in (-1, 0, 1):
                grown.add((gx + dx, gz + dz))
    shrunk = {c for c in grown if all((c[0] + dx, c[1] + dz) in grown for dx in (-1, 0, 1) for dz in (-1, 0, 1))}
    shrunk |= cells
    xs = [c[0] for c in shrunk]; zs = [c[1] for c in shrunk]
    x0, x1, z0, z1 = min(xs) - 1, max(xs) + 1, min(zs) - 1, max(zs) + 1
    outside, todo = set(), [(x0, z0)]
    while todo:                                  # the outside, flooded in from a corner: the rest is solid
        c = todo.pop()
        if c in outside or c in shrunk or not (x0 <= c[0] <= x1 and z0 <= c[1] <= z1):
            continue
        outside.add(c)
        todo.extend(((c[0] + 1, c[1]), (c[0] - 1, c[1]), (c[0], c[1] + 1), (c[0], c[1] - 1)))
    return {(gx, gz) for gx in range(x0, x1 + 1) for gz in range(z0, z1 + 1) if (gx, gz) not in outside}


def _outlines(solid):
    """[[(gx, gz) corner points]] each separate piece's outline, counter-clockwise (x right, z up)."""
    nxt = {}
    for gx, gz in solid:                         # each cell side with the outside: an edge, the solid on its left
        if (gx, gz - 1) not in solid: nxt[(gx, gz)] = (gx + 1, gz)
        if (gx + 1, gz) not in solid: nxt[(gx + 1, gz)] = (gx + 1, gz + 1)
        if (gx, gz + 1) not in solid: nxt[(gx + 1, gz + 1)] = (gx, gz + 1)
        if (gx - 1, gz) not in solid: nxt[(gx, gz + 1)] = (gx, gz)
    loops, seen = [], set()
    for start in list(nxt):
        if start in seen:
            continue
        loop, p = [], start
        while p not in seen and p in nxt:
            seen.add(p); loop.append(p); p = nxt[p]
        if len(loop) >= 4 and p == start:   # (closed only: two pieces touching at a corner can break a run)
            loops.append(loop)
    return loops


def _dp(pts, tol):
    """Douglas-Peucker on an open run of points."""
    if len(pts) < 3:
        return list(pts)
    (ax, az), (bx, bz) = pts[0], pts[-1]
    dx, dz = bx - ax, bz - az
    n = math.hypot(dx, dz) or 1e-9
    worst, at = -1.0, 0
    for i in range(1, len(pts) - 1):
        d = abs(dx * (pts[i][1] - az) - dz * (pts[i][0] - ax)) / n
        if d > worst:
            worst, at = d, i
    if worst <= tol:
        return [pts[0], pts[-1]]
    return _dp(pts[:at + 1], tol)[:-1] + _dp(pts[at:], tol)


def _smooth_loop(loop, cell, tol=0.2, most=20):
    """A traced outline (cell corners) as a few metres-points with rounded corners."""
    pts = [(x * cell, z * cell) for x, z in loop]
    far = max(range(len(pts)), key=lambda i: (pts[i][0] - pts[0][0]) ** 2 + (pts[i][1] - pts[0][1]) ** 2)
    pts = _dp(pts[:far + 1], tol)[:-1] + _dp(pts[far:] + [pts[0]], tol)[:-1]
    for _ in range(1 if len(pts) > 6 else 2):     # Chaikin: each corner cut, rounded
        if len(pts) < 3:
            break
        out = []
        for i, (x, z) in enumerate(pts):
            qx, qz = pts[(i + 1) % len(pts)]
            out.append((0.75 * x + 0.25 * qx, 0.75 * z + 0.25 * qz))
            out.append((0.25 * x + 0.75 * qx, 0.25 * z + 0.75 * qz))
        pts = out
    t = tol * 0.5
    while len(pts) > most and t < 2.0:
        far = max(range(len(pts)), key=lambda i: (pts[i][0] - pts[0][0]) ** 2 + (pts[i][1] - pts[0][1]) ** 2)
        pts = _dp(pts[:far + 1], t)[:-1] + _dp(pts[far:] + [pts[0]], t)[:-1]
        t *= 1.5
    return pts


def _ear_clip(poly):
    """Triangles [(i, j, k)] of a simple counter-clockwise polygon."""
    idx = list(range(len(poly)))
    out, guard = [], 0

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    while len(idx) > 3 and guard < 5000:
        guard += 1
        cut = False
        for k in range(len(idx)):
            i, j, m = idx[k - 1], idx[k], idx[(k + 1) % len(idx)]
            a, b, c = poly[i], poly[j], poly[m]
            if cross(a, b, c) <= 1e-9:
                continue
            if any(cross(a, b, poly[q]) > 0 and cross(b, c, poly[q]) > 0 and cross(c, a, poly[q]) > 0
                   for q in idx if q not in (i, j, m)):
                continue
            out.append((i, j, m)); idx.pop(k); cut = True
            break
        if not cut:
            break
    if len(idx) == 3:
        out.append(tuple(idx))
    return out


def _prism(poly, ylo, yhi):
    """The wall all round a counter-clockwise outline (x, z) from ylo to yhi, faces out, and its lid."""
    out = []
    n = len(poly)
    for i in range(n):
        (px, pz), (qx, qz) = poly[i], poly[(i + 1) % n]
        a, b, c, d = (px, ylo, pz), (qx, ylo, qz), (qx, yhi, qz), (px, yhi, pz)
        # outward of a counter-clockwise edge (dx, dz): (dz, -dx)
        for t in ((a, b, c), (a, c, d)):
            ux, uy, uz = (t[1][k] - t[0][k] for k in range(3))
            vx, vy, vz = (t[2][k] - t[0][k] for k in range(3))
            nx, nz = uy * vz - uz * vy, ux * vy - uy * vx
            out.append(t if nx * (qz - pz) + nz * -(qx - px) >= 0 else (t[0], t[2], t[1]))
    for i, j, k in _ear_clip(poly):
        t = ((poly[i][0], yhi, poly[i][1]), (poly[j][0], yhi, poly[j][1]), (poly[k][0], yhi, poly[k][1]))
        ux, uy, uz = (t[1][q] - t[0][q] for q in range(3))
        vx, vy, vz = (t[2][q] - t[0][q] for q in range(3))
        out.append(t if uz * vx - ux * vz >= 0 else (t[0], t[2], t[1]))
    return out


def _stair_ramp(w):
    """A model of steps (its world triangles) as one ramp over its footprint -> triangles, or None."""
    flats = []
    for t in w:
        ux, uy, uz = (t[1][k] - t[0][k] for k in range(3))
        vx, vy, vz = (t[2][k] - t[0][k] for k in range(3))
        nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
        ln = math.sqrt(nx * nx + ny * ny + nz * nz)
        if ln > 1e-6 and ny / ln > 0.95:
            flats.append(tuple(sum(t[j][k] for j in range(3)) / 3.0 for k in range(3)))
    if len(flats) < 3:
        return None
    levels = sorted({round(f[1] / 0.04) * 0.04 for f in flats})
    if len(levels) < 3:
        return None
    gaps = [b - a for a, b in zip(levels, levels[1:])]
    if not all(0.08 <= g <= 0.4 for g in gaps):
        return None
    # the climb's way: from the lowest step's middle to the highest's (x, z)
    def mid(y):
        on = [f for f in flats if abs(f[1] - y) < 0.03]
        return sum(f[0] for f in on) / len(on), sum(f[2] for f in on) / len(on)
    (lx, lz), (hx, hz) = mid(levels[0]), mid(levels[-1])
    dx, dz = hx - lx, hz - lz
    run = math.hypot(dx, dz)
    if run < 0.5:
        return None
    dx, dz = dx / run, dz / run
    px, pz = -dz, dx
    xs = [p for t in w for p in t]
    along = [(p[0] - lx) * dx + (p[2] - lz) * dz for p in xs]
    side = [(p[0] - lx) * px + (p[2] - lz) * pz for p in xs]
    a0, a1, s0, s1 = min(along), max(along), min(side), max(side)
    ybot = min(p[1] for p in xs)
    ytop = levels[-1]
    # the ramp's surface: the bottom step's height at its front edge, the top step's at the far edge
    y0 = levels[0]
    corner = lambda a, sd: (lx + dx * a + px * sd, lz + dz * a + pz * sd)  # noqa: E731
    f0, f1, b1, b0 = corner(a0, s0), corner(a0, s1), corner(a1, s1), corner(a1, s0)
    top = [(f0[0], y0, f0[1]), (f1[0], y0, f1[1]), (b1[0], ytop, b1[1]), (b0[0], ytop, b0[1])]
    bot = [(f0[0], ybot, f0[1]), (f1[0], ybot, f1[1]), (b1[0], ybot, b1[1]), (b0[0], ybot, b0[1])]
    out = []
    quads = [(top[0], top[1], top[2], top[3])] + [(bot[i], bot[(i + 1) % 4], top[(i + 1) % 4], top[i]) for i in range(4)]
    cx = sum(p[0] for p in top) / 4.0; cz = sum(p[2] for p in top) / 4.0; cy = (ybot + ytop) / 2.0
    for a, b, c, d in quads:
        for t in ((a, b, c), (a, c, d)):
            ux, uy, uz = (t[1][k] - t[0][k] for k in range(3))
            vx, vy, vz = (t[2][k] - t[0][k] for k in range(3))
            n = (uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx)
            f = [sum(t[j][k] for j in range(3)) / 3.0 - m for k, m in enumerate((cx, cy, cz))]
            if n[0] * n[0] + n[1] * n[1] + n[2] * n[2] < 1e-12:
                continue
            out.append(t if n[0] * f[0] + n[1] * f[1] + n[2] * f[2] >= 0 else (t[0], t[2], t[1]))
    return out


def _pieces(vs, I):
    """A model's connected pieces (corners welded at 1 cm: a UV seam does not cut one) -> [(vs, I)] each with its own
    corners. A level exported from Blender is a few big models (every bush of the map one model): its pieces are the
    bush clumps, the wall sections."""
    key = [(round(v[0] * 100), round(v[1] * 100), round(v[2] * 100)) for v in vs]
    weld = {}
    rep = [weld.setdefault(k, i) for i, k in enumerate(key)]
    parent = list(range(len(vs)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]; i = parent[i]
        return i
    for k in range(0, len(I) - 2, 3):
        a, b, c = find(rep[I[k]]), find(rep[I[k + 1]]), find(rep[I[k + 2]])
        parent[b] = a; parent[find(c)] = a
    by = {}
    for k in range(0, len(I) - 2, 3):
        by.setdefault(find(rep[I[k]]), []).append(k)
    if len(by) <= 1:
        return [(vs, I)]
    out = []
    for ks in by.values():
        remap, nv, ni = {}, [], []
        for k in ks:
            for q in (I[k], I[k + 1], I[k + 2]):
                if q not in remap:
                    remap[q] = len(nv); nv.append(vs[q])
                ni.append(remap[q])
        out.append((nv, ni))
    return out


def smooth_triangles(lvl, box_max=6.0, slab=0.35, min_area=0.15, cell=0.25, ramps=True):
    """simple_triangles with the small standing models merged into smooth outlines and stairs as ramps."""
    out = []
    cand = []                                     # (world tris, ylo, yhi) of the pieces to merge
    boxes = slabs = kept = ramped = 0
    groups = []
    for vs, I, rot, pos in getattr(lvl, "_autogen_groups", []):
        if not vs or len(I) < 3:
            continue
        lo = [min(v[k] for v in vs) for k in range(3)]
        hi = [max(v[k] for v in vs) for k in range(3)]
        if max(hi[k] - lo[k] for k in range(3)) > box_max and len(I) // 3 > 12:
            groups.extend((pv, pi, rot, pos) for pv, pi in _pieces(vs, I))   # (a big model: by its pieces)
        else:
            groups.append((vs, I, rot, pos))
    for vs, I, rot, pos in groups:
        if not vs or len(I) < 3:
            continue
        w = [_place(rot, pos, v) for v in vs]
        wt = [(w[I[k]], w[I[k + 1]], w[I[k + 2]]) for k in range(0, len(I) - 2, 3)]
        lo = [min(v[k] for v in vs) for k in range(3)]
        hi = [max(v[k] for v in vs) for k in range(3)]
        ext = sorted(hi[k] - lo[k] for k in range(3))
        wy0, wy1 = min(p[1] for p in w), max(p[1] for p in w)
        if ramps:
            r = _stair_ramp(wt)
            if r:
                out.extend(r); ramped += 1
                continue
        tall = wy1 - wy0 >= 0.35
        flat_floor = ext[0] <= slab and (wy1 - wy0) <= slab   # (a floor / roof sheet: kept a slab)
        if ext[2] <= box_max and tall and not flat_floor:
            cand.append((wt, wy0, wy1))
            continue
        if len(I) // 3 <= 12:
            out.extend(wt); kept += 1
            continue
        if ext[2] <= box_max or ext[0] <= slab:
            out.extend(_box_tris(lo, hi, rot, pos))
            if ext[0] <= slab: slabs += 1
            else: boxes += 1
            continue
        kept += 1
        out.extend(t for t in wt if _area2(t) >= 4.0 * min_area * min_area)
    # the pieces next to each other (sharing a cell, their heights overlapping) as one
    owner = {}
    piece_cells = []
    parent = list(range(len(cand)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]; i = parent[i]
        return i
    for i, (wt, y0, y1) in enumerate(cand):
        cs = set()
        for t in wt:
            _tri_cells(t, cell, cs)
        piece_cells.append(cs)
        for c in cs:
            for j in owner.get(c, ()):
                if find(j) != find(i) and cand[j][1] < y1 - 0.1 and y0 < cand[j][2] - 0.1:
                    parent[find(j)] = find(i)
            owner.setdefault(c, []).append(i)
    clusters = {}
    for i in range(len(cand)):
        clusters.setdefault(find(i), []).append(i)
    merged = 0
    for members in clusters.values():
        cells = set().union(*(piece_cells[i] for i in members))
        if not cells:
            continue
        y0 = min(cand[i][1] for i in members); y1 = max(cand[i][2] for i in members)
        for loop in _outlines(_solid(cells)):
            # (a small piece -- a post, a pot, a bush clump: 8 points round it; a long hedge or wall up to 20)
            poly = _smooth_loop(loop, cell, tol=0.25, most=8 if len(loop) * cell < 5.0 else 20)
            if len(poly) < 3:
                continue
            area = sum(poly[i][0] * poly[(i + 1) % len(poly)][1] - poly[(i + 1) % len(poly)][0] * poly[i][1]
                       for i in range(len(poly))) / 2.0
            if area < 0:
                poly.reverse()
            if abs(area) < 0.02:
                continue
            out.extend(_prism(poly, y0, y1))
        merged += 1
    lvl._autogen_simple = (boxes, slabs, kept)
    lvl._autogen_smooth = (len(cand), merged, ramped)
    return out


def simplify(tris, cell=0.3):
    """(verts, faces) of triangles with corners clustered on a `cell` metre grid."""
    index, sums, verts, faces, seen = {}, [], [], [], set()

    def corner(p):
        key = (int(math.floor(p[0] / cell)), int(math.floor(p[1] / cell)), int(math.floor(p[2] / cell)))
        i = index.get(key)
        if i is None:
            i = index[key] = len(sums)
            sums.append([0.0, 0.0, 0.0, 0])
        s = sums[i]
        s[0] += p[0]; s[1] += p[1]; s[2] += p[2]; s[3] += 1
        return i
    for a, b, c in tris:
        f = (corner(a), corner(b), corner(c))
        if f[0] == f[1] or f[1] == f[2] or f[0] == f[2]:
            continue
        k = tuple(sorted(f))
        if k in seen:
            continue
        seen.add(k)
        faces.append(list(f))
    verts = [(s[0] / s[3], s[1] / s[3], s[2] / s[3]) for s in sums]
    # faces that clustering left with no area (corners on a line)
    good = []
    for f in faces:
        a, b, c = (verts[i] for i in f)
        ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
        vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
        cx, cy, cz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
        if cx * cx + cy * cy + cz * cz > 4e-8:
            good.append(f)
    return verts, good


def shells(verts, faces, tile=40.0):
    """[(verts, faces)] the faces cut by place into tiles of `tile` metres (x, z), each at most MAX_SHELL faces."""
    groups = {}
    for f in faces:
        cx = sum(verts[i][0] for i in f) / 3.0
        cz = sum(verts[i][2] for i in f) / 3.0
        groups.setdefault((int(math.floor(cx / tile)), int(math.floor(cz / tile))), []).append(f)
    out = []
    for key in sorted(groups):
        fs = groups[key]
        for k in range(0, len(fs), MAX_SHELL):
            part = fs[k:k + MAX_SHELL]
            remap, vs = {}, []
            nf = []
            for f in part:
                g = []
                for i in f:
                    if i not in remap:
                        remap[i] = len(vs)
                        vs.append(list(verts[i]))
                    g.append(remap[i])
                nf.append(g)
            out.append((vs, nf))
    return out
