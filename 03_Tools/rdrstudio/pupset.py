"""The places of two cutscenes that no level of the final game has (Bear Mountain's camp, Railroaded's station with its
train), for the cutscene viewers: the very pieces the Xbox build puts in the game for them (realtime.put_in), read back as
meshes at the place the show has them. Needs the unedited Xbox game files and the 2002 prototype's SWAT.ZIP.
"""
import base64
import gzip
import io
import json
import os
import re

MOVIES = ("tng01", "station")
VERSION = 7


def ready(de, st):
    from . import protoset as PT
    from .xboxmode import xbox
    return bool(de and PT.looks_right(st["proto"]) and _assets(xbox(de)))


def _assets(x):
    s = x.state()
    return next((p for p in (s["backup"], s["reference"]) if p and os.path.exists(p)), "")


def place(de, movie):
    """-> the gzipped JSON {meshes: [...], pictures: {name: data url}} of a movie's own place."""
    from . import realtime as RT
    from .xboxmode import xbox
    if movie not in MOVIES:
        raise ValueError("that cutscene's place is in the game's own levels")
    st = RT.state(de)
    path = os.path.join(de.cache, "pup_place_%s_%d.json.gz" % (movie, VERSION))
    if os.path.isfile(path):
        return open(path, "rb").read()
    if not ready(de, st):
        raise ValueError("this place needs the Xbox game's files and the 2002 prototype (Level > Cutscenes)")
    import sys
    lib = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dataeditor_lib")
    if lib not in sys.path:
        sys.path.insert(0, lib)
    import modconvert as MC
    tgt = MC.Game(_assets(xbox(de)), os.path.join(de.cache, "xbox_build_xbox"), True)
    per, said = {}, []
    RT.put_in(per, tgt, dict(on=[movie], edits={}, proto=st["proto"]), {}, said.append)
    out = gzip.compress(json.dumps(_read(per, tgt, movie)).encode("utf-8"), 6)
    with open(path + ".tmp", "wb") as f:
        f.write(out)
    os.replace(path + ".tmp", path)
    return out


def _read(per, tgt, movie):
    from . import gameset as GS
    from . import protoset as PT
    from . import realtime as RT
    from rdrformats import rsc as R
    area = RT.MOVIES[movie][0]
    arch = next((a for a in sorted(per) if area + ".xrsc" in per[a]), None)
    if arch is None:
        raise ValueError("the place could not be made")
    off = GS.SETS[movie][3] if movie in GS.SETS else PT.OFFSETS.get(movie, PT.OFFSET)
    raw = R.read_chunks(per[arch][area + ".xrsc"])
    names = {i: c.data[0x24:c.data.index(b"\0", 0x24)].decode("latin-1") for i, c in enumerate(raw, 1)
             if c.tag == "TEX0" and b"\0" in c.data[0x24:]}
    number = {v: k for k, v in names.items()}
    builder = GS._lib()[0]
    meshes, pictures = [], {}

    def nodes(text):
        return {m.group(1): m.group(2) for m in re.finditer(r"(?s)node (\S+) \{(.*?)\n\}", text.replace("\r\n", "\n"))}
    for f in sorted(n for n in per[arch] if n.endswith(".xznes")):
        was = nodes((tgt.get(arch, f) or b"").decode("latin-1"))
        for zone, block in nodes(per[arch][f].decode("latin-1")).items():
            if zone in was or re.search(r"crack0[2-9]|foglight", zone):
                continue
            tris, mats = builder.triangles_of(R.mod0_to_model(R.read_mod0(
                raw[int(re.search(r"resourceIndexXbox\s+(\d+)", block).group(1)) - 1].data), names))
            at = [float(v) for v in re.search(r"(?s)matrix\s*\{([^}]*)\}", block).group(1).split()][9:12]
            pos, uv, col, idx, groups, seen = [], [], [], [], [], {}
            for k, m in enumerate(mats):
                if zone.startswith("zone_alpha") and (m.textures or [""])[0] == "set_doorstation":
                    continue                              # the glass of doors that are Tombstone's here, not the prototype's
                start = len(idx)
                for t in tris:
                    # light in the air and glass, hardly there in the game: drawn solid here they were white walls
                    if t.material != k or sum((c.color or (1, 1, 1, 1))[3] for c in t.corners) < 1.5:
                        continue
                    for c in t.corners:
                        u = c.uv1 or (0.0, 0.0)
                        shade = tuple(round(min(1.0, v), 3) for v in (c.color or (1, 1, 1))[:3])
                        key = (c.position, u, shade)
                        if key not in seen:
                            seen[key] = len(seen)
                            pos.extend(round(c.position[i] + at[i] - off[i], 4) for i in range(3))
                            uv.extend(round(v, 4) for v in u)
                            col.extend(shade)
                        idx.append(seen[key])
                if len(idx) > start:
                    tex = (mats[k].textures or [None])[0]
                    groups.append(dict(start=start, count=len(idx) - start, texture=tex, faint="frosty" in (tex or "")))
                    if tex and tex not in pictures:
                        pictures[tex] = _picture(R, raw, number.get(tex))
            if not idx:
                continue
            mesh = dict(name=zone, positions=pos, uvs=uv, colors=col, lit=True, indices=idx, groups=groups)
            if zone == GS.TRAIN_ZONE:                     # under the name the show moves, turning round its own point
                mesh.update(name="zone_tombTrain_anim_01", anim=dict(pivot=list(GS.TRAIN_AT)))
            meshes.append(mesh)
    if not meshes:
        raise ValueError("the place could not be read back")
    return dict(meshes=meshes, pictures={k: v for k, v in pictures.items() if v})


def _picture(R, raw, n):
    if not n:
        return None
    try:
        from PIL import Image
        rgba = R.read_texture(raw, n)[1]
        if rgba is None:
            return None
        buf = io.BytesIO()
        Image.fromarray(rgba, "RGBA").save(buf, "PNG")
        return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
    except Exception:                                      # noqa: BLE001
        return None
