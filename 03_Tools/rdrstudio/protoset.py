"""Sets only the prototype has (2026-12-16, the user's find): the January 2002 prototype's SWAT.ZIP is a DAVE archive whose
levels are loose files -- lvl_<x>.lvl names the .znes zone lists, each node zone_<y>_NN drawing lvl_<x>_<y>.mod -- and
holds places the final game dropped: lvl_tng, the camp Bear Mountain's opening was filmed in, and lvl_station.

A set is put in a level far from its map (OFFSET), and the show filmed on it moved as far (realtime.put_in), so neither
is seen in the other. The models are read by rdrformats.mod, the textures (.tex) by rdrformats.tex, and written as the
Data Editor's "import a model" writes them into an Xbox bundle."""
import os
import re

OFFSET = (700.0, 0.0, 0.0)
OFFSETS = {"station": (0.0, -100.0, 0.0)}      # or under it, where the rest of the place is copied to (gameset.py)
# movie: (the prototype's level, zones left out: its own sky, doubles for two players, water the scene never sees)
SETS = {
    # ... and the big river's sheet, which belongs to the road behind: it lay over the camp's own river, fish and all (the
    # user saw it); the river's shadow is a sheet of no texture
    "tng01": ("tng", r"^(skydome_alpha|tngms|tngmisswater|rivershadow|.*_2p_)"),
    # Railroaded's station: the room; its yard and roof are Tombstone's, in the very same place there (gameset.SETS)
    "station": ("station", r"^(ground|stationoutside|stationdoor|.*_2p(_|$))"),
}
# the PS2 too (2026-12-18, the user: "bear mountain cutscenes for PS2"): the PS2 has no room for a whole second level
# (the camp is ~14,900 triangles, a stock PS2 level ~10,600), so only what the show's camera sees goes in (~3,800), its
# textures at most PS2_TEX a side, nothing that swims (the PS2 build writes no clips into a level)
PS2_SETS = {"tng01"}
PS2_TEX = 128
# water: drawn as the final game's rivers are (no .xalpha of its own: with ours all of it was cut away), its texture sliding
SLIDE = {"riversurf": 0.2}
# what swims, and the water wheel: the prototype's clip of the piece (its root's way; the bend of the tail is put in the whole fish's turn)
SWIM = r"^(fish[a-z]?|wwheel)_anim"
XALPHA = b"type: a\nXBOXAlpha {\n  AlphaRef 170 \n  AlphaBlend 1 \n  OneBitAlphaRef 205 \n}\n"


# the light a set was filmed in, read off the movie (the set itself has its own light, baked into its vertices by the
# artists: kept), given to the cast by the .lgt / .xfog files the recomp puts in place of the level's while the show plays
# (RtShowTick: <show>_lvl.lgt, _cre.lgt the people, _shb.lgt their shadows, <show>.xfog)
GAIN = 1.25        # the artists' baked light, a little up: the prototype drew it brighter than the Xbox game does
LIGHT = {"tng01": dict(sun=(-0.638455, -0.431306, 0.637454), ambient=(0.50, 0.50, 0.44), colour=(0.62, 0.58, 0.46),
                       fog_start=(0.32, 0.30, 0.24), fog_end=(0.62, 0.64, 0.52), fog_clamp=150, fog_from=6.0, fog_to=75.0)}

_LGT = """Ambient\t%f\t%f\t%f \r
AmbientScale\t1.000000 \r
FlickerPercentage\t0.000000 \r
DrawGlows\t0 \r
DrawFlares\t1 \r
DrawLights\t1 \r
SlowLights\t1 \r
FogColor\t%f\t%f\t%f \r
FogMode\t1 \r
FogEnable\t1 \r
FogRange\t0 \r
FogStart\t%f \r
FogEnd\t%f \r
FogDensity\t0.005000 \r
FogClamp\t0.700000 \r
NumLights\t1 \r
{\r
Type\tDIRECTIONAL\r
Position\t66.058944\t61.085968\t-66.313980 \r
Direction\t%f\t%f\t%f \r
Color\t%f\t%f\t%f \r
Intensity\t%f \r
Range\t999996.437500 \r
}\r
"""
_FOG = ("type: a\nFog {\n  ClampAlpha %d \n  ClampDist 254 \n  ColorStart %f\t%f\t%f \n  ColorEnd %f\t%f\t%f \n  Enable 1 \n"
        "  EnableConstantLayer 0 \n  Multiplier 1.000000 \n  Start %f \n  End %f \n}\n")


def light_files(movie, show):
    """{file: bytes}: the set's light and fog for the cast."""
    L = LIGHT.get(movie)
    if not L:
        return {}

    def lgt(ambient, power):
        return (_LGT % (tuple(ambient) + L["fog_end"] + (L["fog_from"], L["fog_to"]) + L["sun"] + L["colour"]
                        + (power,))).encode()
    return {show + "_lvl.lgt": lgt(L["ambient"], 1.1), show + "_cre.lgt": lgt([a * 1.5 for a in L["ambient"]], 2.0),
            show + "_shb.lgt": lgt(L["ambient"], 1.1),
            show + ".xfog": (_FOG % ((L["fog_clamp"],) + L["fog_start"] + L["fog_end"]
                                     + (L["fog_from"], L["fog_to"]))).encode()}


class SetError(Exception):
    pass


def looks_right(path):
    """The file is there, is a DAVE archive and has the sets."""
    if not path:
        return False
    try:
        d = open_proto(path)
        try:
            names = {e.name.lower() for e in d}
        finally:
            d.backing.close()
        return all("lvl_%s.lvl" % lv in names for lv, _x in SETS.values())
    except Exception:                                      # noqa: BLE001
        return False


def open_proto(path):
    from .dave import Dave, FileBacking
    if not path or not os.path.isfile(path):
        raise SetError("the prototype's SWAT.ZIP is not there: %s" % path)
    with open(path, "rb") as f:
        if f.read(4) != b"DAVE":
            raise SetError("this is not the prototype's SWAT.ZIP (no DAVE archive)")
    return Dave(FileBacking(path), label="prototype")


def nodes(d, names, level):
    """[(zone node, 4x3 matrix rows, model file, see-through)] of a prototype level."""
    out = []
    text = d.read("lvl_%s.lvl" % level).decode("latin-1")
    for z in re.findall(r"(\S+\.znes)", text):
        if z.lower() not in names:
            continue
        for m in re.finditer(r"node (\S+) \{(.*?)\n\}", d.read(z.lower()).decode("latin-1"), re.S):
            mat = re.search(r"matrix\s*\{(.*?)\}", m.group(2), re.S)
            f = [float(x) for x in mat.group(1).split()] if mat else [1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0]
            low = m.group(1).lower()[5:]
            model = next((n for n in ("lvl_%s_%s.mod" % (level, re.sub(r"_\d\d$", "", low)), "lvl_%s_%s.mod" % (level, low))
                          if n in names), None)
            if model:
                out.append((low, [f[i * 3:i * 3 + 3] for i in range(4)], model,
                            "AlphaBucket" in m.group(2) or "alpha" in low))
    return out


def _swim(d, level, low, off):
    """(the place it is built round, [(x, y, z, rx, ry, rz)] a frame) of a fish, moved by the set's offset."""
    from .animretarget import decode
    stem = "lvl_%s_%s" % (level, re.sub(r"_\d\d$", "", low))
    rest = re.search(r"offset\s+(\S+)\s+(\S+)\s+(\S+)", d.read(stem + ".skel").decode("latin-1"))
    rows = decode(d.read(stem + ".anim"))[4]
    return (tuple(float(rest.group(k + 1)) + off[k] for k in range(3)),
            [(r[0] + off[0], r[1] + off[1], r[2] + off[2], r[3], r[4] + 0.6 * (r[7] if len(r) > 7 else 0.0), r[5]) for r in rows])


def open_doors(tris, mats, off, builder):
    """The station's two platform doors, one flat picture there, as two leaves standing open outward (the movie's)."""
    import math
    door = [t for t in tris if (mats[t.material].textures or [""])[0].lower() == "doorstation"
            and max(c.position[0] - off[0] for c in t.corners) < -30.5]
    if not door:
        return tris
    cs = [c for t in door for c in t.corners]
    lo = [min(c.position[k] for c in cs) for k in range(3)]
    hi = [max(c.position[k] for c in cs) for k in range(3)]

    def near(z, y):
        return min(cs, key=lambda c: abs(c.position[2] - z) + abs(c.position[1] - y))
    corner = {(i, j): near((lo[2], hi[2])[i], (lo[1], hi[1])[j]) for i in (0, 1) for j in (0, 1)}
    out, mid, turn = [t for t in tris if t not in door], (lo[2] + hi[2]) / 2, math.radians(96)
    for hinge, way in ((lo[2], 1), (hi[2], -1)):
        def at(d, v):
            z = hinge + way * d
            u = (z - lo[2]) / (hi[2] - lo[2])
            uv = tuple(sum(corner[i, j].uv1[k] * (u if i else 1 - u) * (v if j else 1 - v) for i in (0, 1) for j in (0, 1))
                       for k in (0, 1))
            p = (lo[0] - d * math.sin(turn), lo[1] + v * (hi[1] - lo[1]), hinge + way * d * math.cos(turn))
            return builder.Corner(p, (0.0, 0.0, 1.0), (0.62, 0.6, 0.6, 1.0), uv, None)
        w, top = abs(mid - hinge), 0.86
        a, b, c, d = at(0, 0), at(w, 0), at(w, top), at(0, top)
        for q in ((a, b, c), (a, c, d), (a, c, b), (a, d, c)):
            out.append(builder.Triangle(door[0].material, q))
    return out


def load(path, movie):
    """The set's pieces, moved by its offset: ([(name, triangles, materials, see-through)], {texture: rgba})."""
    from .modeladd import _lib
    builder, mod, _rw, _p2, _r = _lib()
    from rdrformats import tex
    level, leave = SETS[movie]
    off = OFFSETS.get(movie, OFFSET)
    d = open_proto(path)
    try:
        names = {e.name.lower() for e in d}
        pieces, textures = [], {}
        for low, m, model, clear in nodes(d, names, level):
            if re.search(leave, low):
                continue
            tris, mats = builder.triangles_of(mod.read(d.read(model)))
            if not tris:
                continue
            for t in tris:
                t.corners = tuple(builder.Corner(
                    position=tuple(sum(c.position[i] * m[i][k] for i in range(3)) + m[3][k] + off[k] for k in range(3)),
                    normal=tuple(sum(c.normal[i] * m[i][k] for i in range(3)) for k in range(3)),
                    uv1=c.uv1, color=tuple(min(1.0, x * GAIN) for x in c.color[:3]) + (1.0,)) for c in t.corners)
            if movie == "station":
                from .gameset import CUT, in_box
                box = tuple((a + off[k], b + off[k]) for k, (a, b) in enumerate(CUT[movie]["zone_zoneset_station_01_01"]))
                tris = [t for t in tris if not in_box(t.corners, box) or "door" in (mats[t.material].textures or [""])[0].lower()]
                tris = open_doors(tris, mats, off, builder)
            low = low.replace("skydome", "sky")      # zone_skydome is the level's own sky, drawn by a way of its own
            # a zone with "anim" in its name plays the motion after its model (there is none here: the load hung)
            pname = re.sub(r"[^a-z0-9]|anim", "", re.sub(r"_\d\d$", "", low))[:20]
            more = {}
            if re.sub(r"_\d\d$", "", low) in SLIDE:
                more["slide"] = SLIDE[re.sub(r"_\d\d$", "", low)]
            if re.match(SWIM, low) and "lvl_%s_%s.anim" % (level, re.sub(r"_\d\d$", "", low)) in names:
                more["swim"] = _swim(d, level, low, off)
            pieces.append((pname, tris, mats, clear, more))
            for mt in mats:
                for t in mt.textures or []:
                    f = t.lower() if t.lower().endswith(".tex") else t.lower() + ".tex"
                    if t.lower() not in textures and f in names:
                        textures[t.lower()] = tex.read(d.read(f)).image
        return pieces, textures
    finally:
        d.backing.close()


def into_xbox(bundle, zones, stem, pieces, textures, name="set"):
    """(the .xrsc, the .xznes text, {file: bytes}) with the pieces in them."""
    from .collcreate import _bump
    from .modeladd import _lib, _pow2, _zone_block
    builder, _mod, rscwrite, _p2, R = _lib()
    chunks = [(c.tag, c.data) for c in R.read_chunks(bundle)]
    refs = {}
    for t, rgba in sorted(textures.items()):
        n = len(chunks)
        chunks += rscwrite.texture_chunks(("%s_%s" % (name, t))[:30], _pow2(rgba), pal_num=n + 2, mip_num=n + 1)
        refs[t] = n + 3
    nl = "\r\n" if "\r\n" in zones else "\n"
    extra, seen = {}, {}
    for pname, tris, mats, clear, more in pieces:
        chunks.append(("MOD0", rscwrite.mod0(builder.build(tris, mats), lambda t: refs.get((t or "").lower(), 0),
                                             level=True, keep_uv2=False)))
        seen[pname] = seen.get(pname, 0) + 1
        swim, at = more.get("swim"), len(chunks)
        z = "zone_%s%s%s%s_%02d" % ("alpha_01_" if clear else "", name, pname, "_anim" if swim else "", seen[pname])
        if swim:
            from .movingpart import _za
            za = _za()
            chunks += [("SAN0", za.san0(za.anim_name(stem, z), swim[1])), ("SKE0", za.ske0(swim[0]))]
        block = _zone_block(z, 0, at, nl, moving=bool(swim))
        if more.get("slide"):
            block = block.replace("attributes 0 {", "attributes 1 {%s\t\tFLOAT\tTextureSlideRateX\t%f " % (nl, more["slide"]))
        zones = _bump(zones.rstrip("\r\n \t") + nl + block + nl, +1)
        if clear and not more.get("slide"):
            extra["%s_%s.xalpha" % (stem, z.lower())] = XALPHA
    return rscwrite.write_bundle(chunks, rscwrite.ALIGN), zones, extra


def camera_poses(pup, iani):
    """Every place and turn the show's camera takes: [(x, y, z, rx, ry, rz, fov)], the show's own coordinates."""
    from . import pupshow as P
    tracks = P.parse_pup(pup)
    name = next((t for t, _c in tracks if t.lower() == "camera"), None)
    if name is None:
        return []
    count, frames, _fps, flat = P.values_of(tracks, iani, name)
    return sorted({tuple(round(flat[k * count + i], 2) for i in range(min(count, 7))) for k in range(frames)})


def seen_only(pieces, cams, offset, half=60.0, far=90.0, near=6.0):
    """The pieces cut down to the triangles a camera of the show can see: a corner within `far` metres across the
    ground and `half` degrees of where it looks (it looks down -z turned by its ry), or within `near` of it."""
    import math
    looks = [(c[0], c[2], math.degrees(c[4]) + 180.0) for c in cams if len(c) >= 5]

    def seen(p):
        x, z = p[0] - offset[0], p[2] - offset[2]
        for cx, cz, yaw in looks:
            dx, dz = x - cx, z - cz
            d = math.hypot(dx, dz)
            if d > far:
                continue
            if d < near:
                return True
            a = (math.degrees(math.atan2(dx, dz)) - yaw + 180.0) % 360.0 - 180.0
            if abs(a) <= half:
                return True
        return False
    out = []
    for pname, tris, mats, clear, more in pieces:
        # the sky and its clouds whole: far off, round the camera (cut by distance they were gone, the sky black)
        # a piece the show moves whole too: it is seen where it goes
        keep = tris if re.match(r"^(sky|tngclds)", pname) or more.get("clip") else [t for t in tris if any(seen(c.position) for c in t.corners)]
        if keep:
            out.append((pname, keep, mats, clear, {k: v for k, v in more.items() if k != "swim"}))
    return out


def _smaller(rgba, side):
    while rgba.shape[0] > side or rgba.shape[1] > side:
        rgba = rgba[::2, ::2] if rgba.shape[0] > 1 and rgba.shape[1] > 1 else rgba[:side, :side]
    return rgba


def into_ps2(bundle, zones, stem, pieces, textures, name="set", side=None):
    """(the PS2 .rsc, the .znes text) with the pieces in them: the level's vertex-colour light (the prototype's baked
    light) and its textures at most PS2_TEX a side, as the Data Editor's model import writes a PS2 model."""
    from .collcreate import _bump
    from .modeladd import _lib, _pow2, _zone_block
    from . import rsc as SR
    builder, _mod, _rw, ps2rsc, R = _lib()
    used = {t.lower() for pc in pieces for m in pc[2] for t in (m.textures or [])[:1]}
    out, refs = bundle, {}
    for t, rgba in sorted(textures.items()):
        if t not in used:
            continue
        n = len(R.read_chunks(out))
        mip, pal, tex0 = ps2rsc.texture_chunks(("%s_%s" % (name, t))[:30], _pow2(_smaller(rgba, side or PS2_TEX)),
                                               pal_num=n + 2, mip_num=n + 1, level=True)
        for tag, payload in (mip, pal, tex0):
            out, _i = SR.append_chunk(out, tag, payload, "cutscene set")
        refs[t] = n + 3
    nl = "\r\n" if "\r\n" in zones else "\n"
    seen = {}
    for pname, tris, mats, clear, more in pieces:
        mats_in, bones = ps2rsc.model_input(builder.build(tris, mats), refs, level=True)
        out, idx = SR.append_chunk(out, "MOD0", ps2rsc.mod0(mats_in, bones, level=True), "cutscene set")
        seen[pname] = seen.get(pname, 0) + 1
        z = more.get("zone") or "zone_%s%s%s_%02d" % ("alpha_01_" if clear else "", name, pname, seen[pname])
        if more.get("clip"):                                # moved by name: its motion and bones right after its model
            for tag, payload in zip(("SAN0", "SKE0"), more["clip"]):
                out, _i = SR.append_chunk(out, tag, payload, "cutscene set")
        block = _zone_block(z, idx + 1, idx + 1, nl, moving=bool(more.get("clip")))
        if more.get("slide"):
            block = block.replace("attributes 0 {", "attributes 1 {%s\t\tFLOAT\tTextureSlideRateX\t%f " % (nl, more["slide"]))
        zones = _bump(zones.rstrip("\r\n \t") + nl + block + nl, +1)
    return out, zones
