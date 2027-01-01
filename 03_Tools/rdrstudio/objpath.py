"""An .obj read from a path on this PC (2026-12-22, for perk machine models): the objects it holds, and one or more of
them as a plain mesh (the browser's ccReadObj format) with the pictures its .mtl names read from their own paths --
TIFF / TGA / DDS included, which a browser can not read. The user's Black Ops 3 perk export was the whole Blender
scene (717 objects, 1.28 million triangles) with .tif pictures all over a downloads folder."""
from __future__ import annotations

import base64
import os

MAX_TRIANGLES = 100000           # a machine's own model: a level could not hold more (the PS2 far less)


class ObjError(Exception):
    pass


def _scan(path):
    if not os.path.isfile(path):
        raise ObjError("no file %s" % path)
    if not path.lower().endswith(".obj"):
        raise ObjError("pick an .obj file")
    return open(path, "r", encoding="utf-8", errors="replace")


def _has_o(path):
    with _scan(path) as f:
        return any(line.startswith("o ") for line in f)


def objects(path):
    """[(name, triangles)] each object of the .obj ("o"; a file with none: its "g" groups), in its order."""
    out, cur, n = [], "(no name)", 0
    mark = "o " if _has_o(path) else "g "
    with _scan(path) as f:
        for line in f:
            if line.startswith(mark):
                if n:
                    out.append((cur, n))
                cur, n = line[2:].strip() or "(no name)", 0
            elif line.startswith("f "):
                n += max(0, len(line.split()) - 3)
    if n:
        out.append((cur, n))
    return out


def _mtl(path, mtl_name):
    """{material: (picture path or None, (r, g, b))} of the .mtl."""
    out = {}
    if not mtl_name:
        return out
    p = mtl_name if os.path.isabs(mtl_name) else os.path.join(os.path.dirname(path), mtl_name)
    if not os.path.isfile(p):
        return out
    cur = None
    with open(p, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            t = line.strip().split(None, 1)
            if not t:
                continue
            if t[0] == "newmtl":
                cur = t[1].strip() if len(t) > 1 else ""
                out[cur] = [None, (0.7, 0.7, 0.7)]
            elif cur is not None and t[0] == "Kd" and len(t) > 1:
                try:
                    out[cur][1] = tuple(float(x) for x in t[1].split()[:3])
                except ValueError:
                    pass
            elif cur is not None and t[0] == "map_Kd" and len(t) > 1:
                pic = t[1].split()[-1] if not os.path.exists(t[1].strip()) else t[1].strip()
                if not os.path.isabs(pic):
                    pic = os.path.join(os.path.dirname(p), pic)
                if not os.path.isfile(pic):   # (a picture packed in the .blend is written as a path to nowhere --
                    for d in (os.path.dirname(p), os.path.dirname(path)):   # 2026-12-22 "C:/t_revolver_jug.png":
                        near = os.path.join(d, os.path.basename(pic.replace("\\", "/")))   # the same name beside it
                        if os.path.isfile(near):
                            pic = near
                            break
                out[cur][0] = pic
    return out


def _gdt_fill(mats):
    """Materials with no picture in the .mtl, from a Call of Duty export's .gdt (the hb21 perk pack: layered materials
    whose colour is a layer's picture times its tint, which Blender's .obj export writes as a plain grey): the first
    colour layer (colorMap / colorMapNN ending _c) and its tint (colorTint / colorTintN), the picture found in the
    pack's model_export/*/_images. -> how many were filled."""
    import glob
    import re
    roots = set()
    for pic, _c in mats.values():
        if pic:
            parts = os.path.normpath(pic).split(os.sep)
            low = [x.lower() for x in parts]
            if "model_export" in low:
                roots.add(os.sep.join(parts[:low.index("model_export")]))
    if not roots:
        return 0
    filled = 0
    images = {}
    blocks = {}
    for root in roots:
        for f in glob.glob(os.path.join(root, "model_export", "*", "*", "_images", "*")):
            stem = os.path.splitext(os.path.basename(f))[0].lower()
            images.setdefault(stem, f)
        for g in glob.glob(os.path.join(root, "source_data", "*.gdt")):
            try:
                text = open(g, "r", encoding="utf-8", errors="replace").read()
            except OSError:
                continue
            for m in re.finditer(r'"([^"]+)"\s*\(\s*"material\.gdf"\s*\)\s*\{(.*?)\n\s*\}', text, re.S):
                blocks.setdefault(m.group(1).lower(), m.group(2))
    for name, entry in mats.items():
        if entry[0]:
            continue
        body = blocks.get(name.lower()) or blocks.get(re.sub(r"^mtl_perk_", "", name.lower()))
        if not body:
            continue
        kv = dict((k, v) for k, v in re.findall(r'"(\w+)"\s+"([^"]*)"', body))
        for suffix in [""] + ["%02d" % i for i in range(8)]:
            img = kv.get("colorMap" + suffix, "")
            n = suffix.lstrip("0") if suffix else ""
            tint = kv.get("colorTint" + n) or kv.get("colorTint") or "1 1 1 1"
            try:
                t = tuple(float(x) for x in tint.split()[:3])
            except ValueError:
                t = (1.0, 1.0, 1.0)
            if suffix == "" and img.startswith("$"):   # a built-in colour ($black_color, $white_...): its tint
                entry[1] = (0.02, 0.02, 0.02) if "black" in img.lower() else t
                filled += 1
                break
            low = img.lower()
            # (2026-12-22: the pack writes its image names with its own "mtl_perk_" inside them --
            # i_mtl_perk_mtl_p8_..._c is the file i_mtl_p8_..._c, mtl_perk_ximage_c9f4... is ximage_c9f4...)
            bare = re.sub(r"^(i_)?mtl_perk_", r"\1", low)
            if not img or img.startswith("$") or not (re.search(r"_(c|col|color|albedo)$", low) or "ximage_" in low):
                continue
            f = next((images[k] for k in (low, bare, "i_" + low, "i_" + bare) if k in images), None)
            if not f:
                continue
            entry[0], entry[1] = f, t
            entry.append("tint")
            filled += 1
            break
    return filled


def _picture(pic, colour, tint=False):
    """{w, h, rgba} the picture at most 256 px a side (powers of two, as the browser makes them); a plain square of
    the material's colour when there is none or it can not be read."""
    from PIL import Image
    img = None
    if pic and os.path.isfile(pic):
        try:
            img = Image.open(pic)
            img.load()
        except Exception:                                       # noqa: BLE001
            img = None
    if img is None:
        img = Image.new("RGBA", (16, 16), tuple(int(max(0, min(1, c)) * 255) for c in colour) + (255,))

    def p2(n):
        k = 16
        while k < n and k < 256:
            k *= 2
        return k
    img = img.convert("RGBA").resize((p2(img.width), p2(img.height)))
    if tint and tuple(colour) != (1.0, 1.0, 1.0):   # a .gdt layer's tint over its picture
        r, g, b, a = img.split()
        r, g, b = (ch.point(lambda v, k=k: int(v * max(0.0, min(1.0, k)))) for ch, k in zip((r, g, b), colour))
        from PIL import Image as _I
        img = _I.merge("RGBA", (r, g, b, a))
    return dict(w=img.width, h=img.height, rgba=base64.b64encode(img.tobytes()).decode("ascii"))


def read(path, names):
    """(mesh, report) the objects named (a set) as one mesh; report: triangles, size, pictures found / missing."""
    names = set(names or [])
    if not names:
        raise ObjError("pick the object(s) to use")
    v, vt, vn = [], [], []
    by_mat = {}
    mtl_name, cur_obj, cur_mat, tris = None, "(no name)", "", 0
    mark = "o " if _has_o(path) else "g "
    with _scan(path) as f:
        for line in f:
            c = line[:2]
            if c == "v ":
                p = line.split()
                v.append((float(p[1]), float(p[2]), float(p[3])))
            elif c == "vt":
                p = line.split()
                vt.append((float(p[1]), float(p[2]) if len(p) > 2 else 0.0))
            elif c == "vn":
                p = line.split()
                vn.append((float(p[1]), float(p[2]), float(p[3])))
            elif c == mark:
                cur_obj = line[2:].strip() or "(no name)"
            elif line.startswith("usemtl"):
                cur_mat = line[6:].strip()
            elif line.startswith("mtllib"):
                mtl_name = line[6:].strip()
            elif c == "f " and cur_obj in names:
                corners = []
                for tok in line.split()[1:]:
                    a = tok.split("/")
                    vi = int(a[0])
                    ti = int(a[1]) if len(a) > 1 and a[1] else 0
                    ni = int(a[2]) if len(a) > 2 and a[2] else 0
                    corners.append((vi - 1 if vi > 0 else len(v) + vi, (ti - 1 if ti > 0 else len(vt) + ti) if ti else -1,
                                    (ni - 1 if ni > 0 else len(vn) + ni) if ni else -1))
                for k in range(1, len(corners) - 1):
                    by_mat.setdefault(cur_mat, []).extend((corners[0], corners[k], corners[k + 1]))
                    tris += 1
    if not tris:
        raise ObjError("the object(s) picked have no faces")
    if tris > MAX_TRIANGLES:
        raise ObjError("%d triangles: too many for the game (at most %d for a machine) -- pick only the machine's own "
                       "object, or lower its detail in Blender (Decimate)" % (tris, MAX_TRIANGLES))
    mats = _mtl(path, mtl_name)
    from_gdt = _gdt_fill(mats)
    positions, uvs, normals, groups, materials = [], [], [], [], []
    found, missing = 0, []
    for name, corners in by_mat.items():
        start = len(positions) // 3
        for a, b, cn in corners:
            positions.extend(v[a])
            t = vt[b] if b >= 0 else (0.0, 0.0)
            uvs.extend((t[0], 1 - t[1]))                      # an .obj counts v from the bottom, the game from the top
            normals.extend(vn[cn] if cn >= 0 else (0.0, 1.0, 0.0))
        entry = mats.get(name) or [None, (0.7, 0.7, 0.7)]
        pic, colour = entry[0], entry[1]
        if pic and os.path.isfile(pic):
            found += 1
        elif pic:
            missing.append(os.path.basename(pic))
        groups.append(dict(start=start, count=len(corners), material=len(materials)))
        materials.append(dict(name=name, tex=_picture(pic, colour, tint=len(entry) > 2)))
    xs, ys, zs = positions[0::3], positions[1::3], positions[2::3]
    size = (max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs))
    mesh = dict(positions=positions, uvs=uvs, normals=normals, indices=list(range(len(positions) // 3)), groups=groups,
                materials=materials)
    return mesh, dict(triangles=tris, size=[round(x, 3) for x in size], pictures=found, missing=missing[:12],
                      materials=len(materials), from_gdt=from_gdt)


def centre_base(mesh):
    """The mesh moved so its base's middle is at 0 0 0 (the machine stands on its spot)."""
    p = mesh["positions"]
    xs, ys, zs = p[0::3], p[1::3], p[2::3]
    cx, cz, y0 = (max(xs) + min(xs)) / 2, (max(zs) + min(zs)) / 2, min(ys)
    for i in range(0, len(p), 3):
        p[i] -= cx
        p[i + 1] -= y0
        p[i + 2] -= cz
    return mesh
