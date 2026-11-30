"""An Xbox level made light enough for the PS2 (2026-11-29). The user's mansion, exported for the Xbox only at full
detail and converted by Sync to PS2 (11.5 MB: 135k triangles, 20.6k collision faces), hung the PS2 game loading; the
Blender add-on's PS2 export of the same scene (8.8 MB: 78.7k triangles, 9.8k collision faces) loads. The difference:

  back copies     56k of the 135k triangles were back-to-back copies (walls seen from both sides: the Xbox culls
                  back faces). The PS2's GS culls nothing -- every triangle is drawn both sides -- so on the PS2 a back
                  copy only costs memory: drop_back_copies takes them out (nothing on screen changes).
  collision       thin_bounds keeps a level's biggest collision faces (floors count 4x, as the add-on's
                  biggest_faces) up to COLLISION_PS2, the add-on's PS2 budget.
"""
from __future__ import annotations

COLLISION_PS2 = 9000     # collision faces in a PS2 level (the Blender add-on's PS2 export: COLLISION_BUDGET)
WALKABLE_WEIGHT = 4.0    # a floor face (normal up) counts as this much bigger
POS_ROUND = 4            # corners this near (0.1 mm) are one point


def drop_back_copies(verts, tris):
    """(vertices [(position, ...)], triangles) -> the triangles with each back-to-back copy (the same three corners,
    turned the other way) taken out, and how many were."""
    pid = [tuple(round(x, POS_ROUND) for x in v[0]) for v in verts]
    seen, out, gone = set(), [], 0
    for t in tris:
        a, b, c = pid[t[0]], pid[t[1]], pid[t[2]]
        if a == b or b == c or a == c:
            out.append(t)
            continue
        r = min((a, b, c), (b, c, a), (c, a, b))        # the same turn from any corner
        back = min((a, c, b), (c, b, a), (b, a, c))     # the other way round
        if back in seen:
            gone += 1
            continue
        seen.add(r)
        out.append(t)
    return out, gone


def _face_area(vs, cs):
    a = vs[cs[0]]
    s = [0.0, 0.0, 0.0]
    for k in range(1, len(cs) - 1):
        b, c = vs[cs[k]], vs[cs[k + 1]]
        ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
        vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
        s = [s[0] + uy * vz - uz * vy, s[1] + uz * vx - ux * vz, s[2] + ux * vy - uy * vx]
    ln = (s[0] ** 2 + s[1] ** 2 + s[2] ** 2) ** 0.5
    return ln / 2, (s[1] / ln if ln > 1e-12 else 0.0)


def thin_bounds(bounds, budget=COLLISION_PS2):
    """bounds: [BND0 bytes] -> the same bounds (none taken out: the .bnds places each by its chunk number) keeping
    together their `budget` biggest faces (floors weighted WALKABLE_WEIGHT), each at least its biggest one. Returns
    (bounds, faces before, faces after)."""
    from rdrformats import bnd, bnd_write
    read = [bnd.read(d) for d in bounds]
    before = sum(len(b.faces) for b in read)
    if before <= budget:
        return list(bounds), before, before
    rows, keep = [], []
    for bi, b in enumerate(read):
        best = (-1.0, 0)
        for fi, (cs, _m) in enumerate(b.faces):
            area, ny = _face_area(b.vertices, cs)
            rows.append((area * (WALKABLE_WEIGHT if ny > 0.7 else 1.0), bi, fi))
            best = max(best, (area, fi))
        keep.append({best[1]} if b.faces else set())
    rows.sort(reverse=True)
    left = budget - sum(len(k) for k in keep)
    for _w, bi, fi in rows:
        if left <= 0:
            break
        if fi not in keep[bi]:
            keep[bi].add(fi)
            left -= 1
    out, after = [], 0
    for bi, b in enumerate(read):
        if len(keep[bi]) == len(b.faces):
            out.append(bounds[bi])
            after += len(b.faces)
            continue
        used, vs, fs = {}, [], []
        for fi in sorted(keep[bi]):
            cs, mat = b.faces[fi]
            r = []
            for c in cs:
                if c not in used:
                    used[c] = len(vs)
                    vs.append(b.vertices[c])
                r.append(used[c])
            fs.append((r, mat))
        out.append(bnd_write.write(vs, fs, b.materials, *bnd_write.LIGHT_LEAF))
        after += len(fs)
    return out, before, after


def back_copies_in(pdata):
    """How many back-to-back triangle copies a PS2 level bundle's meshes hold (0 for one made light for the PS2)."""
    from rdrformats import rsc, ps2rsc
    n = 0
    for c in rsc.read_chunks(pdata):
        if c.tag != 'MOD0' or (len(c.data) > 1 and c.data[1]):
            continue
        try:
            m = ps2rsc.read_mod0(c.data)
            for b in m.batches:
                n += drop_back_copies([(v.position,) for v in b.vertices], ps2rsc.triangles(b))[1]
        except Exception:                               # noqa: BLE001
            pass
        if n:
            return n                                    # one is enough to say so
    return n
