"""Sets the game itself has, in another level than the one a cutscene plays in (2026-12-16): Brimstone's sheriff's office
(Tombstone's archive) for the scenes after the Saloon and the Bridge, and the Governor's office (the mansion) for Hell
Pass's last scene. Copied into the playing level's Xbox bundle as they are -- models, textures, the artists' light in the
vertices -- under its map, and the show moved as far (realtime.put_in), like the prototype's sets (protoset.py).

A model's vertices and bounding sphere are moved in place; an "anim" zone (a chair, a cell door: the show moves them by
name) also takes the two chunks after its model along, SAN0 and SKE0, with their rest place moved. The level's own light
files go along as the show's (see RtShowTick in the recomp)."""
import math
import re
import struct

# under the level's ground, out of everyone's sight, and near: 760 m off, as the sets were first put, the game's arithmetic was
# 7 mm out and Red's hair came through his hat (the user saw it)
BELOW = (0.0, -60.0, 0.0)
# movie: (archive, level, zones left out, how far away)
# the ranch of Red's childhood, for the eight seconds of it in Battle Royale's ending. Its hills and sky reach 400 m: what is
# past 40 m of the camera is drawn nearer, each point on its own line of sight (NEAR: the camera's place, from where, how
# much of the rest), the same picture in 90 m -- which fits under the town
NEAR = {"royfi01": ((4.6, 1.2, -12.2), 40.0, 0.12), "stgmid01": ((-6.5, 2.2, 2.5), 40.0, 0.12),
        "stgend01": ((25.5, 8.0, 15.0), 30.0, 0.1), "mans07": ((0.0, 1.0, 14.0), 110.0, 0.15), "station": ((-31.0, 2.2, 12.5), 45.0, 0.12)}
# a tiling level's pieces: only these, each put where the level has it at its start (the others' files are passed over)
TILES = {"stgmid01": {"cch21": (-60.0, 0.0, 0.0), "cch20": (0.0, 0.0, 0.0), "cch22": (60.0, 0.0, 0.0), "skydome": (0.0, 0.0, 0.0)}}
# a piece turned about a line straight up: the office's door to the garden stands open in the movie {zone: (x, z, degrees)}
TURN = {"stgend01": {"zone_officeDr_01": (26.76, 19.66, 135.0)}}
# ground that rises where the actors stand on flat land (their level had its own): level within the first distance of (x, z),
# as it is from the second on
# more of the same place from another of the mansion's levels, built on the same map: the porch outside the office's door, its
# lattice and ivy (the office's own level has a white card there)
MORE = {"stgend01": ("lvls_sng/mans.dat", "lvl_mans",
                     r"^(?!zone_(alpha_01_(fenceLattice|vineBack)|fenceEndsNS|ent2_platformsNS))", (0.0, -100.0, 0.0))}
ONLY = {"station": ("station", "ground", "skydome", "wall", "hotel")}     # the files taken of a whole town
FLAT = {"stgmid01": (-4.0, 2.0, 14.0, 26.0)}
# triangles left out of one piece, by where their middle is {movie: {zone: ((x, x), (y, y), (z, z))}}: the station's platform
# doors, painted shut, and the boards behind them
CUT = {"station": {"zone_zoneset_station_01_01": ((-31.2, -30.9), (0.85, 2.95), (10.5, 12.5))},
       "stgend01": {"zone_exteriorPlanes_01": ((15.0, 36.0), (-5.0, 12.0), (22.0, 23.0)),
                    "zone_fenceEndsNS_01": ((15.0, 36.0), (-1.0, 12.0), (5.0, 19.6))}}
# a piece put a little lower {movie: {zone: by}}: the porch's floor runs on under the office, as high as the carpet
DROP = {"stgend01": {"zone_ent2_platformsNS_01": 0.04}}
# a moving part the show does not move (the Governor's red chair), made a plain piece of the room: {zone: its light}. As a moving
# part its leather came out in the sofa's wood
STILL = {"zone_manschair_anim_01": (0.58, 0.58, 0.58, 1.0)}
# the station's floor is there twice, the prototype's room and Tombstone's: Tombstone's left out
CUT2 = {"station": {"zone_zoneset_station_01_01": ((-31.3, -25.0), (0.75, 0.85), (6.9, 16.1))}}
# a set's fog made thinner: its sky stands nearer than in its level, in the fog (the most of it, of 255)
THIN = {"station": 25, "mans07": 40}
LOW = ("royfi01",)                      # only a part of the show is there: lit its own way while the camera is low
MANS07 = (0.0, -170.0, 0.0)
SETS = {
    # Diego's car is the train's third, which the level has, built round its own middle as the show is
    "diegocar": ("lvls_sng/train.dat", "lvl_train", r"^(?!zone_(armouryC_01|crack01armouryCwin))", (0.0, -100.0, 0.0)),
    "station": ("lvls_sng/tomb.dat", "lvl_tomb", r"stinside|stationEntry|crack|anim|zoneset_station_02", (0.0, -100.0, 0.0)),
    "stgmid01": ("lvls_sng/msn.dat", "lvl_msn", r"railveh|crack|tbar|colorBar|TILEMGR", (0.0, -170.0, 0.0)),
    "royfi01": ("lvls_sng/perfnew.dat", "lvl_perfnew", r"crack0[2-9]|anim|bird|target|targt|bullseye|clouds|scarecrow|scareA|scareL|scareH|scareT",
                (0.0, -100.0, 0.0)),
    "tosher05": ("lvls_sng/tomb.dat", "lvl_tombsher", r"envelope", BELOW),
    "tosher06": ("lvls_sng/tomb.dat", "lvl_tombsher", r"envelope", BELOW),
    "stgend01": ("lvls_sng/mansintb.dat", "lvl_mansintb",
                 r"skydome_alpha|reflect|REF_|crack0[2-9]|(?<!manschair_)anim|parl|lib|secret|serv|stoge|barrel|bags|camufl|cement"
                 r"|tables_|pRug|knock|lantern|cornerLamp", (0.0, -100.0, 0.0)),
    # the mansion's garden: the roof's level has it four fifths as large, its hedges where the camera goes
    "mans07": ("lvls_sng/mans.dat", "lvl_mans", r"anim|crack0[2-9]", MANS07),
}


def _lib():
    from .modeladd import _lib as ml
    return ml()


def _move(p, by, near=None, place=(0.0, 0.0, 0.0), turn=None, flat=None, ground=False):
    """One point of a set where it goes (the Xbox's models and the PS2's decoded triangles alike)."""
    p = [p[k] + place[k] for k in range(3)]
    if turn:
        hx, hz, c, s = turn[0], turn[1], math.cos(math.radians(turn[2])), math.sin(math.radians(turn[2]))
        p = [hx + (p[0] - hx) * c - (p[2] - hz) * s, p[1], hz + (p[0] - hx) * s + (p[2] - hz) * c]
    if flat and p[1] > 0.0:
        b = (math.hypot(p[0] - flat[0], p[2] - flat[1]) - flat[2]) / (flat[3] - flat[2])
        b = max(0.0, min(1.0, b))
        p[1] = p[1] * b if ground else p[1] - (1.0 - b) * 0.5      # what grows there goes down about as much
    if near:
        eye, start, part = near
        far = sum((p[k] - eye[k]) ** 2 for k in range(3)) ** 0.5
        if far > start:
            f = (start + (far - start) * part) / far
            p = [eye[k] + (p[k] - eye[k]) * f for k in range(3)]
    return tuple(p[k] + by[k] for k in range(3))


def _shift_mod(data, by, near=None, place=(0.0, 0.0, 0.0), turn=None, flat=None, ground=False):
    """A level model moved: its vertices (position first, whatever the format) and its bounding sphere's centre."""
    _b, _m, _w, _p, R = _lib()
    mesh = R.read_mod0(data)
    out = bytearray(data)
    vb, stride = struct.unpack_from("<I", data, 0x0C)[0], mesh.stride
    at = struct.unpack_from("<I", data, vb + 4)[0]
    for v in range(len(mesh.vertices)):
        p = struct.unpack_from("<3f", data, at + v * stride)
        struct.pack_into("<3f", out, at + v * stride, *_move(p, by, near, place, turn, flat, ground))
    if near or turn:                                      # its ball: round the new points
        pts = [struct.unpack_from("<3f", out, at + v * stride) for v in range(len(mesh.vertices))]
        c = [(min(p[k] for p in pts) + max(p[k] for p in pts)) / 2 for k in range(3)]
        struct.pack_into("<4f", out, 0x1C, *c, max(sum((p[k] - c[k]) ** 2 for k in range(3)) for p in pts) ** 0.5)
    else:
        c = struct.unpack_from("<3f", data, 0x1C)
        struct.pack_into("<3f", out, 0x1C, *(c[k] + by[k] + place[k] for k in range(3)))
    return bytes(out)


def in_box(corners, box):
    """The middle of a triangle is in a box ((x, x), (y, y), (z, z))."""
    return all(box[k][0] <= sum(c.position[k] for c in corners) / 3 <= box[k][1] for k in range(3))


def _without(data, box):
    """A level model without the triangles in a box; its textures' numbers as they were."""
    builder, _m, rscwrite, _p2, R = _lib()
    mesh = R.read_mod0(data)
    names = {ref & 0x3FFF: "t%d" % (ref & 0x3FFF) for m in mesh.materials for ref in m[:2] if ref}
    tris, mats = builder.triangles_of(R.mod0_to_model(mesh, names))
    tris = [t for t in tris if not in_box(t.corners, box)]
    return rscwrite.mod0(builder.build(tris, mats), lambda t: int(t[1:]) if t in names.values() else 0, level=True,
                         keep_uv2=any(len(m.textures) > 1 for m in mats))


def _shift_ske(data, by):
    """A zone's skeleton with its root bone moved (the root's place is in it twice, the other bones are relative)."""
    out, p = bytearray(data), data[0x5C:0x68]
    new = struct.pack("<3f", *(struct.unpack("<3f", p)[k] + by[k] for k in range(3)))
    i = data.find(p)
    while i >= 0:
        out[i:i + 12] = new
        i = data.find(p, i + 12)
    return bytes(out)


def _shift_san(data, by):
    out = bytearray(data)
    tb = struct.unpack_from("<I", data, 0x14)[0]
    bases = struct.unpack_from("<I", data, tb + 8)[0]
    p = struct.unpack_from("<3f", data, bases)
    struct.pack_into("<3f", out, bases, *(p[k] + by[k] for k in range(3)))
    return bytes(out)


def still(data, light):
    """A moving part's model as a level's plain one, its textures' numbers as they were."""
    builder, _m, rscwrite, _p2, R = _lib()
    mesh = R.read_mod0(data)
    names = {ref & 0x3FFF: "t%d" % (ref & 0x3FFF) for m in mesh.materials for ref in m[:2] if ref}
    tris, mats = builder.triangles_of(R.mod0_to_model(mesh, names))
    tris = [builder.Triangle(t.material, tuple(builder.Corner(c.position, c.normal, light, c.uv1, None) for c in t.corners)) for t in tris]
    return rscwrite.mod0(builder.build(tris, mats), lambda t: int(t[1:]) if t else 0, level=True, keep_uv2=False)


CAR_WALL = "zone_Cback_anim_01"           # the show's name for the car's end with the door: down while it films from out there


def armoury_car(chunks, text):
    """Diego's car as the movie has it: -> (the car without the end at the door, that end with its door). Its ceiling was
    painted black (it is never seen in the level), the far hatch of the roof is open to the sky, the walls are browner."""
    import copy
    builder, _m, rscwrite, _p2, R = _lib()
    tris, mats, names = [], [], {}
    for zone in ("zone_armouryC_01", "zone_crack01armouryCDr_01"):
        num = int(re.search(r"(?s)node %s \{.*?resourceIndexXbox\s+(\d+)" % zone, text).group(1))
        mesh = R.read_mod0(chunks[num - 1][1])
        names.update({ref & 0x3FFF: "t%d" % (ref & 0x3FFF) for m in mesh.materials for ref in m[:2] if ref})
        t2, m2 = builder.triangles_of(R.mod0_to_model(mesh, names))
        tris += [builder.Triangle(t.material + len(mats), t.corners) for t in t2]
        mats += list(m2)
    sky = copy.deepcopy(mats[0])
    sky.textures = []
    mats.append(sky)
    car, wall = [], []
    for t in tris:
        p = [c.position for c in t.corners]
        top = min(q[1] for q in p) > 3.44 and max(q[1] for q in p) < 3.56 and max(abs(q[2]) for q in p) < 2.2
        hatch = top and all(2.1 < q[0] < 3.15 and abs(q[2]) < 0.65 for q in p)
        tint = (0.30, 0.28, 0.21) if top else (0.80, 0.76, 0.60)
        cs = tuple(builder.Corner(c.position, c.normal, (0.80, 0.84, 0.80, 1.0) if hatch else tint + (1.0,) if top else
                                  tuple(c.color[k] * tint[k] for k in range(3)) + (c.color[3],), c.uv1, None) for c in t.corners)
        (wall if max(q[0] for q in p) < -4.6 else car).append(builder.Triangle(len(mats) - 1 if hatch else t.material, cs))
    return [rscwrite.mod0(builder.build(part, mats), lambda t: int(t[1:]) if t else 0, level=True, keep_uv2=False)
            for part in (car, wall)]


def into_xbox(read, names, bundle, zones, movie, stem, spec=None):
    """read(archive, file) over the game; names: the source archive's files. -> (.xrsc, .xznes text, {file: bytes},
    how many models). Textures already copied into this bundle (same name, same source chunk) are used again."""
    _b, _m, rscwrite, _p2, R = _lib()
    from .collcreate import _bump
    arch, level, leave, by = spec or SETS[movie]
    src = [(c.tag, c.data) for c in R.read_chunks(read(arch, level + ".xrsc"))]
    chunks = [(c.tag, c.data) for c in R.read_chunks(bundle)]
    refs, extra, n, taken, wall = {}, {}, 0, {}, None
    nl = "\r\n" if "\r\n" in zones else "\n"

    def textured(mod):
        mats = struct.unpack_from("<I", mod, 4)[0]
        for i in range(mod[0]):
            m = struct.unpack_from("<I", mod, mats + 4 * i)[0]
            a, b = struct.unpack_from("<II", mod, m)
            struct.pack_into("<II", mod, m, texture(a), texture(b))
        return bytes(mod)

    def texture(ref):
        if not ref or ref & 0xFFFF0000 or not 0 < (ref & 0x3FFF) <= len(src) or src[(ref & 0x3FFF) - 1][0] != "TEX0":
            return 0
        k = ref & 0x3FFF
        if k not in refs:
            t = bytearray(src[k - 1][1])
            pal, mip = struct.unpack_from("<II", t, 0x14)
            for at, num in ((0x18, mip), (0x14, pal)):
                if 0 < num <= len(src):
                    chunks.append(src[num - 1])
                    struct.pack_into("<I", t, at, len(chunks))
            chunks.append(("TEX0", bytes(t)))
            refs[k] = len(chunks)
        return refs[k]

    for f in sorted(x for x in names if re.fullmatch(re.escape(level) + r"_\w+\.xznes", x)):
        place = (0.0, 0.0, 0.0)
        if movie in ONLY and not f.endswith(tuple("_%s.xznes" % k for k in ONLY[movie])):
            continue
        if movie in TILES:
            place = next((v for k, v in TILES[movie].items() if f.endswith("_%s.xznes" % k)), None)
            if place is None:
                continue
        text = read(arch, f).decode("latin-1").replace("\r", "")
        for node, body in re.findall(r"(?s)node (\S+) \{(.*?)\n\}", text):
            if re.search("(?i)" + leave, node):
                continue
            num = int(re.search(r"resourceIndexXbox\s+(\d+)", body).group(1))
            if not 0 < num <= len(src) or src[num - 1][0] != "MOD0":
                continue
            data = src[num - 1][1]
            if movie == "diegocar" and node == "zone_armouryC_01":
                data, wall = armoury_car(src, text)
            if node in STILL:
                data, node = still(data, STILL[node]), node.replace("_anim", "")
            if node in CUT.get(movie, {}):
                data = _without(data, CUT[movie][node])
            if node in CUT2.get(movie, {}):
                data = _without(data, CUT2[movie][node])
            down = DROP.get(movie, {}).get(node, 0.0)
            mod = bytearray(_shift_mod(data, (by[0], by[1] - down, by[2]), NEAR.get(movie), place, TURN.get(movie, {}).get(node), FLAT.get(movie), "grnd" in node.lower()))
            chunks.append(("MOD0", textured(mod)))
            at, anim = len(chunks), "anim" in node.lower() 
            if anim:
                if [t for t, _d in src[num:num + 2]] != ["SAN0", "SKE0"]:
                    chunks.pop()
                    continue
                chunks += [("SAN0", _shift_san(src[num][1], by)), ("SKE0", _shift_ske(src[num + 1][1], by))]
            # the show moves its "anim" zones by name; the others get names of their own, so none is there twice
            alpha = re.match(r"(?i)zone_(alpha_\d+_*)", node)
            z = node if anim else "zone_%s%s" % ((alpha.group(1) if alpha else ""), "gs" + re.sub(
                r"(?i)^zone_(alpha_\d+_*)?(skydome)?_?", "", node))
            if not anim:
                taken[z.lower()] = taken.get(z.lower(), 0) + 1
                z = re.sub(r"_\d\d$", "", z) + "_%02d" % taken[z.lower()]
            body = re.sub(r"(resourceIndexXbox\s+)\d+", r"\g<1>%d" % at, body)
            zones = _bump(zones.rstrip("\r\n \t") + nl + ("node %s {%s\n}" % (z, body)).replace("\n", nl) + nl, +1)
            own = "%s_%s.xalpha" % (level, node.lower())
            if own in names:
                extra["%s_%s.xalpha" % (stem, z.lower())] = read(arch, own)
            n += 1
    if wall:
        from .modeladd import _zone_block
        from .movingpart import _za
        za = _za()
        chunks.append(("MOD0", textured(bytearray(_shift_mod(wall, by)))))
        at = len(chunks)
        chunks += [("SAN0", za.san0(za.anim_name(stem, CAR_WALL), [tuple(by) + (0.0, 0.0, 0.0)] * 2)), ("SKE0", za.ske0(by))]
        zones = _bump(zones.rstrip("\r\n \t") + nl + _zone_block(CAR_WALL, 0, at, nl, moving=True) + nl, +1)
        n += 1
    return rscwrite.write_bundle(chunks, rscwrite.ALIGN), zones, extra, n



# the PS2 too (2026-12-18): a set is copied by decoding each PS2 model of its level, moving its points as into_xbox does and
# writing it again (a PS2 model is packed for the vector unit: its places cannot be moved where they lie, as the Xbox's are), cut
# to what the show's camera sees: the sheriff's office, and Hell Pass's two (the track tiles, the Governor's office and its
# porch). Pieces the show moves by name (the cell door) go along with their motion and rest place, as on the
# Xbox (2026-12-19: without the door a black strip stood between the bars), where the set is only moved, not bent or turned.


# Hell Pass slides its world along with the coach (and its last stretch zeroes the slide without moving what slid, which a
# set put in the level keeps): codemods_rtshow puts it all back before a show is made -- seen 2026-12-18, the Governor's
# office shot for shot as on the Xbox, in the mansion's own light (PS2_LIGHT)
PS2_SETS = {"tosher05", "tosher06", "stgmid01", "stgend01"}
# its textures at most this a side: at 128 the office over the Bridge's own filled the PS2's video memory (the top of the
# picture came out as coloured noise, 2026-12-18)
PS2_TEX = 64


# its light on the PS2: (archive, the level whose lights, the level whose fog) -- the office's own level (lvl_mansintb) has
# no lights of its own, the mansion's first floor (lvl_mansinta, in the same archive) is lit as the house is. Written as
# <show>_lvl/_cre/_shb.lgt and <show>.fog into the playing level's archive; codemods_rtshow puts them in while it plays.
PS2_LIGHT = {"stgend01": ("lvls_sng/mansintb.dat", "lvl_mansinta", "lvl_mansintb")}


def ps2_light_files(read, names, movie, show):
    """{file: bytes}: the light a PS2 show takes along (PS2_LIGHT), under the show's name."""
    if movie not in PS2_LIGHT:
        return {}
    arch, lights, fog = PS2_LIGHT[movie]
    out = {}
    for kind in ("lvl", "cre", "shb"):
        f = "%s_%s_01.lgt" % (lights, kind)
        if f in names:
            out["%s_%s.lgt" % (show, kind)] = read(arch, f)
    if fog + ".fog" in names:
        out[show + ".fog"] = read(arch, fog + ".fog")
    return out


def into_ps2(read, names, bundle, zones, movie, stem, cams=None, spec=None, name="gs"):
    """read(archive, file) over the PS2 game; names: the source archive's files. -> (.rsc, .znes text, models, triangles).
    Each point goes where into_xbox puts it (TILES, TURN, FLAT, NEAR, CUT, DROP; a STILL moving part as a plain piece,
    its light its own); spec: another level of the same place (MORE), name: its pieces' names, apart from the first's."""
    from .modeladd import from_bundle_chunk
    from . import protoset as PT
    arch, level, leave, by = spec or SETS[movie]
    rsc = read(arch, level + ".rsc")
    builder, _m, _rw, _p2, R = _lib()
    src = [(c.tag, c.data) for c in R.read_chunks(rsc)]
    moves = movie not in NEAR and movie not in TILES and movie not in TURN and movie not in FLAT
    pieces, textures = [], {}
    for f in sorted(x for x in names if re.fullmatch(re.escape(level) + r"_\w+\.znes", x)):
        place = (0.0, 0.0, 0.0)
        if movie in ONLY and not f.endswith(tuple("_%s.znes" % k for k in ONLY[movie])):
            continue
        if movie in TILES:
            place = next((v for k, v in TILES[movie].items() if f.endswith("_%s.znes" % k)), None)
            if place is None:
                continue
        text = read(arch, f).decode("latin-1").replace("\r", "")
        for node, body in re.findall(r"(?s)node (\S+) \{(.*?)\n\}", text):
            anim = "anim" in node.lower() and node not in STILL
            if re.search("(?i)" + leave, node) or (anim and not moves):
                continue
            m = re.search(r"resourceIndex\s+(\d+)", body)
            if not m:
                continue
            more, num = {}, int(m.group(1))
            if anim:
                if [t for t, _d in src[num:num + 2]] != ["SAN0", "SKE0"]:
                    continue
                # a part of several bones (the jail's chair) would be written on one: it stands where it is, a plain piece
                if src[num - 1][1][1] < 2:
                    more = {"zone": node, "clip": (_shift_san(src[num][1], by), _shift_ske(src[num + 1][1], by))}
            try:
                tris, mats, tex = from_bundle_chunk(rsc, int(m.group(1)), xbox=False)
            except Exception:                              # noqa: BLE001
                continue
            for box in (CUT.get(movie, {}).get(node), CUT2.get(movie, {}).get(node)):
                if box:
                    tris = [t for t in tris if not in_box(t.corners, box)]
            down = DROP.get(movie, {}).get(node, 0.0)
            at = (by[0], by[1] - down, by[2])
            args = (NEAR.get(movie), place, TURN.get(movie, {}).get(node), FLAT.get(movie), "grnd" in node.lower())
            light = STILL.get(node)
            for t in tris:
                t.corners = tuple(builder.Corner(position=_move(c.position, at, *args), normal=c.normal, uv1=c.uv1,
                                                 color=light or c.color) for c in t.corners)
            alpha = re.match(r"(?i)zone_alpha_\d+_*", node)
            # named as into_xbox names them: "skydome" left out -- a piece called so is drawn as the playing level's sky
            pname = re.sub(r"[^a-z0-9]", "", re.sub(r"_\d\d$", "", re.sub(r"(?i)^zone_(alpha_\d+_*)?(skydome)?_?", "", node.replace("_anim", ""))).lower())[:20]
            if tris:
                pieces.append((pname or "piece", tris, mats, bool(alpha), more))
                textures.update({k.lower(): v for k, v in tex.items()})
    if cams:
        pieces = PT.seen_only(pieces, cams, by)
    out, zones = PT.into_ps2(bundle, zones, stem, pieces, textures, name=name, side=PS2_TEX)
    return out, zones, len(pieces), sum(len(pc[1]) for pc in pieces)

# a place whose level has another light than the one it was filmed in, read off the movie: the train's is the open air's, the
# car is dim, its far end lost in a grey haze
LIGHT = {"diegocar": dict(sun=(0.60, -0.35, 0.72), ambient=(0.23, 0.25, 0.20), colour=(0.62, 0.66, 0.50), power=1.25,
                          second=((-0.62, -0.25, 0.74), (0.80, 0.74, 0.56), 1.5),
                          fog_start=(0.10, 0.105, 0.08), fog_end=(0.10, 0.105, 0.08), fog_clamp=215, fog_from=-1.0, fog_to=13.0)}


def glows(data, by):
    """A level's sun and lamp glows, moved as far as its set is."""
    def moved(m):
        return m.group(1) + b"\t".join(b"%f" % (float(v) + by[k]) for k, v in enumerate(m.group(2).split()[:3]))
    return re.sub(rb"(Position\s+)([-\d.]+\s+[-\d.]+\s+[-\d.]+)", moved, data)


def own_light(movie, show):
    from .protoset import _FOG, _LGT
    L = LIGHT[movie]
    lgt = (_LGT % (L["ambient"] + L["fog_end"] + (L["fog_from"], L["fog_to"]) + L["sun"] + L["colour"] + (L["power"],)))
    one = lgt[lgt.index("{"):]                            # the second light: from the other end, on Diego's face
    two = re.sub(r"(Direction|Color)\t.*", lambda m: "%s\t%f\t%f\t%f \r" % ((m.group(1),) + L["second"][m.group(1) == "Color"]), one)
    two = re.sub(r"Intensity\t.*", "Intensity\t%f \r" % L["second"][2], two)
    lgt = (lgt.replace("NumLights\t1", "NumLights\t2") + two).encode()
    out = {"%s_%s.lgt" % (show, k): lgt for k in ("lvl", "cre", "shb")}
    out[show + ".xfog"] = (_FOG % ((L["fog_clamp"],) + L["fog_start"] + L["fog_end"] + (L["fog_from"], L["fog_to"]))).encode()
    return out


def light_files(read, names, movie, show):
    """{file: bytes}: the set's own light for the cast (the level's .lgt files and fog, under the show's name)."""
    arch, level = SETS[movie][:2]
    show += "_low" if movie in LOW else ""
    if movie in LIGHT:
        return own_light(movie, show)
    out = {}
    if level + ".glows" in names:
        out[show + ".glows"] = glows(read(arch, level + ".glows"), SETS[movie][3])
    for kind in ("lvl", "cre", "shb"):
        f = "%s_%s_01.lgt" % (level, kind)
        if f in names:
            out["%s_%s.lgt" % (show, kind)] = read(arch, f)
    for f in (level + ".xfog", level + ".fog"):
        if f in names:
            out[show + ".xfog"] = read(arch, f)
            if movie in THIN:
                out[show + ".xfog"] = re.sub(rb"(ClampAlpha\s+)\d+", b"\\g<1>%d" % THIN[movie], out[show + ".xfog"])
            break
    return out


# ---------------------------------------------------------------- the burning coach of Sunset Canyon's ending
# The movie has the shot-up stagecoach burning behind the actors; the level's own is wherever it was stopped (and is not
# drawn during a movie's show). The scene's fire is still in the game, coachfire.fx, with its place; the coach's broken body
# and wheels are the level's. A part of two states: a speck, then the wreck, when WRECK_FX starts.
# Where it stands is fitted to three of the movie's views (its wheels, its turret): turned a little, 15 degrees. The armour
# plate at its end and the gun turret over it are the whole coach's own parts, the turret at its place in the wagon's file.
WRECK_AT = (-2.944, 2.287, 3.103)
WRECK_TURN = 0.268
WRECK_PARTS = ("zone_crack02frontCoach_dynalite_01", "zone_crack01backCoach_dynalite_01", "zone_crackTGT01stageCoachTurret00_dynalite_01")
WRECK_FX = "lvl_coachend_wreck"          # op1526's name for it: kFX_Sequence + this
WHEELS = (("lvl_train_stagecoachbackwheels.xmod", -1.0, 0.99), ("lvl_train_stagecoachfrontwheels.xmod", 1.6, 0.72))


def burning_coach(read, bundle, zones):
    """-> (.xrsc, the wagon's .xznes text, the effect's text)"""
    from .collcreate import _bump
    from .modeladd import _zone_block
    builder, modfmt, rscwrite, _p2, R = _lib()
    raw = R.read_chunks(bundle)
    names = {i: c.data[0x24:c.data.index(b"\0", 0x24)].decode("latin-1") for i, c in enumerate(raw, 1)
             if c.tag == "TEX0" and b"\0" in c.data[0x24:]}
    number = {v.lower(): k for k, v in names.items()}
    tris, mats = [], []
    for part in WRECK_PARTS:
        block = re.search(r"(?s)node %s \{(.*?)\n\}" % part, zones.replace("\r\n", "\n")).group(1)
        num = int(re.search(r"resourceIndexXbox\s+(\d+)", block).group(1))
        place = [float(v) for v in re.search(r"(?s)matrix\s*\{([^}]*)\}", block).group(1).split()][9:12]
        t2, m2 = builder.triangles_of(R.mod0_to_model(R.read_mod0(raw[num - 1].data), names))
        tris += [builder.Triangle(t.material + len(mats), tuple(
            builder.Corner(tuple(c.position[k] + place[k] for k in range(3)), c.normal, c.color, c.uv1, None) for c in t.corners)) for t in t2]
        mats += list(m2)
    co, si = math.cos(WRECK_TURN), math.sin(WRECK_TURN)

    def turned(v):
        return co * v[0] + si * v[2], v[1], -si * v[0] + co * v[2]
    for f, x, up in WHEELS:
        t2, m2 = builder.triangles_of(modfmt.read(read(f)))
        for m in m2:
            if m.textures and m.textures[0].lower() not in number:
                m.textures = ["c_armor2"]
        for t in t2:
            cs = tuple(builder.Corner((c.position[0] + x, c.position[1] + up, c.position[2]), c.normal, (1, 1, 1, 1), c.uv1, None)
                       for c in t.corners)
            tris.append(builder.Triangle(t.material + len(mats), cs))
        mats = list(mats) + list(m2)
    out = []
    for t in tris:                                        # lit here: the dusk from the west, the fire from above
        cs = []
        for c in t.corners:
            n, p = turned(c.normal or (0.0, 1.0, 0.0)), turned(c.position)
            west, up = max(0.0, -0.8 * n[0] - 0.5 * n[2]), max(0.0, n[1])
            col = tuple(min(1.0, a + west * b + up * d) for a, b, d in ((0.24, 0.34, 0.24), (0.20, 0.22, 0.13), (0.20, 0.17, 0.08)))
            cs.append(builder.Corner(tuple(p[k] + WRECK_AT[k] for k in range(3)), n, col + (1.0,), c.uv1, None))
        out.append(builder.Triangle(t.material, tuple(cs)))
    speck = [builder.Triangle(0, tuple(builder.Corner((0.1 * i, -9.5, 0.1 * (i % 2)), (0.0, 1.0, 0.0), (0, 0, 0, 1), (0.0, 0.0), None)
                                       for i in range(3)))]
    chunks = [(c.tag, c.data) for c in raw]
    nl = "\r\n" if "\r\n" in zones else "\n"
    for k, mine in ((1, speck), (2, out)):
        chunks.append(("MOD0", rscwrite.mod0(builder.build(mine, mats if k == 2 else mats[:1]), lambda t: number.get((t or "").lower(), 0),
                                             level=True, keep_uv2=False)))
        zones = _bump(zones.rstrip("\r\n \t") + nl + _zone_block("zone_crack%02dwreck_01" % k, 0, len(chunks), nl) + nl, +1)
    fire = read("coachfire.fx").decode("latin-1")
    count = int(re.search(r"Count\s+(\d+)", fire).group(1))
    head, rest = fire.split("[Update]", 1)
    n2 = "\r\n" if "\r\n" in fire else "\n"
    fire = head.replace("Count %d" % count, "Count %d" % (count + 1)) + "[Crack]" + n2 + "Name zone_crack01wreck_01" + n2 * 2 + "[Update]" + rest
    return rscwrite.write_bundle(chunks, rscwrite.ALIGN), zones, fire


# ---------------------------------------------------------------- the mansion's fountain, in the final scene
# The last shot is filmed from where the fountain stands, its camera inside the stone. The movie was made without the stone
# and kept the water, which the roof's level does not have (the Mansion's does). Two states of each piece: itself, then a
# speck, when FOUNTAIN_FX starts.
FOUNTAIN_FX = "lvl_rtmans07_fountain"
FOUNTAIN_ZONES = (("zone_alpha_01_water_01", "fountainWater"), ("zone_fountain_01", "fountainStone"), ("zone_fountainGels_01", "fountainGels"))
FOUNTAIN_AT = (-0.02, 1.45, 21.6)
FOUNTAIN_WATER = "lvl_mans_waterfountain"
FOUNTAIN_REAL = (0.0, 1.45, 27.0)         # the water's place in the Mansion's own garden
FOUNTAIN_PARTICLES = ("lvl_mans_water_fountain", "water_splash_02")


# the PS2 has no room for a second garden: its own pieces stand there as large as the Mansion's, 1.25 times as wide and as
# deep, from when the scene starts (the file that places a level's pieces can also stretch one)
GARDEN = ("fountain", "vegetation", "gazeebos", "fence", "ground")
GARDEN_STAYS = r"desert|mountains|shadowGel|_2p_"
GARDEN_WIDE = 1.25


def wide_garden(files):
    """files: {name: text} of the roof level's .znes of GARDEN -> ({name: text}, the effect's text)"""
    out, cracks = {}, []
    for name, text in files.items():
        text, more = text.replace("\r\n", "\n"), []
        for node, body in re.findall(r"(?s)node (\S+) \{(.*?)\n\}", text):
            if re.search("(?i)" + GARDEN_STAYS, node):
                continue
            new = "rt" + re.sub(r"(?i)^zone_(alpha_\d+_)?|_\d\d$", "", node)
            text = text.replace("node %s {" % node, "node zone_crack01%s_01 {" % new)
            big = re.sub(r"(matrix\s*\{\s*)[-\d.]+(\s+(?:[-\d.]+\s+){7})[-\d.]+", lambda m: "%s%f%s%f" % (
                m.group(1), GARDEN_WIDE, m.group(2), GARDEN_WIDE), body, count=1)
            more.append("node zone_crack02%s_01 {%s\n}\n" % (new, big))
            cracks.append("zone_crack01%s_01" % new)
        text = re.sub(r"(NumInstNodes\s+)(\d+)", lambda m: m.group(1) + str(int(m.group(2)) + len(more)), text, count=1)
        out[name] = (text.rstrip("\n") + "\n" + "".join(more)).replace("\n", "\r\n")
    fx = fountain_water(FOUNTAIN_REAL).replace("Count 3 ", "Count %d " % (3 + len(cracks)))
    fx = fx.replace("[Emitter]", "".join("[Crack]\r\nName %s\r\n\r\n" % c for c in cracks) + "[Emitter]")
    return out, fx


def fountain_water(at):
    """The effect's text: the water alone, for the garden as the Mansion has it (nothing is in the camera's way there)."""
    return "\r\n".join(["", "Count 3 ", "[Position]", 'ZoneName ""', "Offset 0.000000\t0.000000\t0.000000 ", "",
                        "[Emitter]", "Name %s" % FOUNTAIN_WATER, "Offset %.6f\t%.6f\t%.6f " % tuple(at),
                        "Rotation 0.000000\t0.000000\t0.000000 ", "", "[Wait]", "Duration -1.000000 ", ""])


def fountain(bundle, zones):
    """-> (.xrsc, the fountain's .xznes text, the effect's text)"""
    from .collcreate import _bump
    from .modeladd import _zone_block
    builder, _modfmt, rscwrite, _p2, R = _lib()
    raw = R.read_chunks(bundle)
    names = {i: c.data[0x24:c.data.index(b"\0", 0x24)].decode("latin-1") for i, c in enumerate(raw, 1)
             if c.tag == "TEX0" and b"\0" in c.data[0x24:]}
    number = {v.lower(): k for k, v in names.items()}
    num = int(re.search(r"(?s)node zone_fountain_01 \{.*?resourceIndexXbox\s+(\d+)", zones).group(1))
    _t, mats = builder.triangles_of(R.mod0_to_model(R.read_mod0(raw[num - 1].data), names))
    chunks = [(c.tag, c.data) for c in raw]
    nl = "\r\n" if "\r\n" in zones else "\n"
    out = ["", "Count %d " % (len(FOUNTAIN_ZONES) + 3), "[Position]", 'ZoneName ""', "Offset 0.000000\t0.000000\t0.000000 ", ""]
    for zone, name in FOUNTAIN_ZONES:
        if "node %s " % zone not in zones:
            raise ValueError("no " + zone)
        zones = zones.replace("node %s " % zone, "node zone_crack01%s_01 " % name)
        speck = [builder.Triangle(0, tuple(builder.Corner((0.1 * i, -9.5, 21.0 + 0.1 * (i % 2)), (0.0, 1.0, 0.0), (0, 0, 0, 1), (0.0, 0.0), None)
                                           for i in range(3)))]
        chunks.append(("MOD0", rscwrite.mod0(builder.build(speck, mats[:1]), lambda t: number.get((t or "").lower(), 0), level=True, keep_uv2=False)))
        zones = _bump(zones.rstrip("\r\n \t") + nl + _zone_block("zone_crack02%s_01" % name, 0, len(chunks), nl) + nl, +1)
        out += ["[Crack]", "Name zone_crack01%s_01" % name, ""]
    out += ["[Emitter]", "Name %s" % FOUNTAIN_WATER, "Offset %.6f\t%.6f\t%.6f " % FOUNTAIN_AT, "Rotation 0.000000\t0.000000\t0.000000 ", "",
            "[Wait]", "Duration -1.000000 ", ""]
    return rscwrite.write_bundle(chunks, rscwrite.ALIGN), zones, "\r\n".join(out)


# ---------------------------------------------------------------- the train that pulls in at the station
# The show moves a zone of the missing level, the train in one piece (zone_tombTrain_anim_01). Made of Railroaded's own cars,
# which it is seen to be in the movie: engine, coal, three passenger cars, along the way it goes (down z). Where the engine is
# off the zone's point is read off the movie: its front is at the door 45 frames in.
TRAIN_ZONE = "zone_rtTrain_anim_01"
TRAIN_AT = (-37.99, 0.12, 32.89)
CARS = (("zone_steamer_01", -11.9), ("zone_coalWagon_01", -2.1), ("zone_passenger_01", 10.6), ("zone_passengerB_01", 28.6),
        ("zone_passenger_01", 46.6))
WHEELSETS = {"steamer": (("zone_WHEELS_steamerC_01", -2.6, 0.72), ("zone_WHEELS_steamerD_01", -0.9, 0.72),
                         ("zone_WHEELS_steamerA_01", 2.0, 0.42), ("zone_WHEELS_steamerB_01", 3.1, 0.42)),
             "coalWagon": tuple(("zone_WHEELS_coalWagonA_01", x, 0.42) for x in (-2.6, -1.6, 1.6, 2.6)),
             "passenger": tuple(("zone_WHEELS_passengerA_01", x, 0.42) for x in (-7.0, -5.7, 5.7, 7.0))}


# its track, of one of Railroaded's own tiles (the rails and the ties), and the planks outside the station's door, which
# Tombstone does not have (its posts stand there): {zone: which texture}, how far down, from where along the way
TRACK = (("zone_tgo10_01", "tg_rrties"), ("zone_tile_tgo10_rail_01", "tg_rust"))
TRACK_DOWN, TRACK_FROM, TRACK_SIDE, TRACK_LIT = 0.47, -32.0, 2.0, 2.3
PLANKS = ((-33.45, 0.0, 6.8), (-31.1, 0.8, 16.2))
STATION_ZONE = "zone_gsstationplatform_01"


def platform(builder, offset):
    """The planks' triangles (material 0), textured as the station's floor is."""
    (x0, y0, z0), (x1, y1, z1) = PLANKS
    faces = [((0, 1, 0), (x0, y1, z0), (x0, y1, z1), (x1, y1, z1), (x1, y1, z0), 0.62),
             ((-1, 0, 0), (x0, y0, z1), (x0, y1, z1), (x0, y1, z0), (x0, y0, z0), 0.45),
             ((0, 0, -1), (x0, y0, z0), (x0, y1, z0), (x1, y1, z0), (x1, y0, z0), 0.38),
             ((0, 0, 1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1), (x0, y0, z1), 0.38)]
    out = []
    for n, a, b, c, d, lit in faces:
        q = [builder.Corner(tuple(p[k] + offset[k] for k in range(3)), tuple(float(v) for v in n), (lit, lit, lit * 0.97, 1.0),
                            (p[2] * -0.5, (p[0] - (0.8 - p[1])) * 0.5), None) for p in (a, b, c, d)]
        out += [builder.Triangle(0, (q[0], q[1], q[2])), builder.Triangle(0, (q[0], q[2], q[3])),
                builder.Triangle(0, (q[0], q[2], q[1])), builder.Triangle(0, (q[0], q[3], q[2]))]
    return out


# its smoke and steam, riding along with the zone: from the smokestack, and from the cylinders on the platform's side, where
# it fills the doorway. (emitter, where on the engine: its own x along it, y, side; turn). An effect's place on a zone counts
# from the middle of the zone's box. Railroaded's own for its engine are soot; the movie's are white and a pale green, so the
# particles are its, with other colours, slower, and without the wind of a running train.
STEAM_FX = "lvl_rtstation_steam"
STEAM = (("lvl_rtstation_stack", (-2.75, 4.3, 0.0), (0.0, 0.0, 0.0)),
         ("lvl_rtstation_steam_01", (-2.3, 0.7, -1.1), (0.0, 0.0, -1.2)), ("lvl_rtstation_steam_01", (-2.3, 0.7, 1.1), (0.0, 0.0, 1.2)),
         ("lvl_rtstation_steam_01", (-0.4, 0.5, -1.1), (0.0, 0.0, -1.2)), ("lvl_rtstation_steam_01", (1.6, 0.5, -1.1), (0.0, 0.0, -1.2)))
# {new particle: (made from, {line: value}, its life's keys (time, size, colour and alpha, rise))}
PUFFS = {"lvl_rtstation_steama": ("lvl_traingood_steama", {"Life": "2.000000", "LifeVar": "0.700000", "Velocity": "0.000000\t1.700000\t0.000000",
                                                          "VelocityVar": "0.500000\t0.900000\t1.000000", "PositionVar": "0.300000\t0.100000\t0.600000"},
                                  ((0.0, 0.35, (0.90, 0.87, 0.92, 0.0), 0.0), (0.25, 0.9, (0.92, 0.89, 0.94, 0.24), 0.05), (1.0, 2.1, (0.95, 0.93, 0.96, 0.0), 0.1))),
         "lvl_rtstation_smoke": ("trainsmoke", {"Life": "3.600000", "LifeVar": "0.800000", "Velocity": "0.000000\t3.200000\t0.000000",
                                               "VelocityVar": "0.900000\t0.500000\t0.900000", "PositionVar": "0.150000\t0.200000\t0.150000", "UseShadowBox": "0"},
                                 ((0.0, 0.5, (0.72, 0.80, 0.66, 0.60), 0.0), (0.3, 1.5, (0.73, 0.82, 0.68, 0.50), 0.0), (1.0, 4.6, (0.76, 0.85, 0.72, 0.0), 0.0)))}
# {new emitter: (made from, its particle, puffs a second)}
PUFFERS = {"lvl_rtstation_steam_01": ("lvl_traingood_steam_01", "lvl_rtstation_steama", 24), "lvl_rtstation_stack": ("lvl_traingood_steam_01", "lvl_rtstation_smoke", 26)}


def puffs(read):
    """{file: bytes}: the particles and emitters of the station's steam."""
    out = {}
    for name, (source, lines, keys) in PUFFS.items():
        text = read(source + ".swptx").decode("latin-1").replace("\r\n", "\n")
        for key, value in lines.items():
            text = re.sub(r"(?m)^(\s*%s) .*$" % key, lambda m: m.group(1) + " " + value + " ", text)
        text = text[:text.index("Keyframes=")] + "Keyframes= %d \n" % len(keys)
        for at, size, colour, rise in keys:
            text += ("Time= %.6f \nSize= %.6f %.6f \nColor= %.6f\t%.6f\t%.6f\t%.6f \nAccel= 0.000000\t%.6f\t0.000000 \n"
                     "Damping= 0.000000\t0.000000\t0.000000 \nTheta= %.6f \n" % ((at, size, size) + colour + (rise, at * 0.8)))
        ends = " ".join("%.6f" % k[0] for k in keys)
        text += "TuneFrames= 2 0.000000 1.000000 %d %s 2 0.000000 1.000000 2 0.000000 1.000000 2 0.000000 1.000000 \n" % (len(keys), ends)
        out[name + ".swptx"] = text.replace("\n", "\r\n").encode("latin-1")
    for name, (source, particle, rate) in PUFFERS.items():
        text = read(source + ".swptxemitter").decode("latin-1")
        text = re.sub(r"(NumSystems= 1\s+)\S+", lambda m: m.group(1) + particle, text)
        out[name + ".swptxemitter"] = re.sub(r"BlastRate= \S+", "BlastRate= %.6f" % rate, text).encode("latin-1")
    return out


def steam(tris, at):
    """The effect file of the train made of these triangles (its zone at `at`)."""
    lo = [min(c.position[k] for t in tris for c in t.corners) for k in range(3)]
    hi = [max(c.position[k] for t in tris for c in t.corners) for k in range(3)]
    mid = [(a + b) / 2 - p for a, b, p in zip(lo, hi, at)]
    along = dict(CARS)["zone_steamer_01"]
    out = ["", "Count %d " % (len(STEAM) + 2), "[Position]", "ZoneName %s" % TRAIN_ZONE, "Offset 0.000000\t0.000000\t0.000000 ", ""]
    for name, (x, y, side), turn in STEAM:
        p = (-side - mid[0], y - mid[1], along + x - mid[2])
        out += ["[Emitter]", "Name %s" % name, "Offset %.6f\t%.6f\t%.6f " % p, "Rotation %.6f\t%.6f\t%.6f " % turn, ""]
    return "\r\n".join(out + ["[Wait]", "Duration -1.000000 ", ""])


def train(bundle, zones_of, home, offset):
    """-> (.xrsc, the zone file's text, its steam's effect file) of Railroaded with the train in it. zones_of: {zone file: text} of the level;
    home: the file the new zone goes in; offset: how far under the map the station is."""
    from .collcreate import _bump
    from .modeladd import _zone_block
    from .movingpart import _za
    builder, _m, rscwrite, _p2, R = _lib()
    za = _za()
    raw = R.read_chunks(bundle)
    names = {i: c.data[0x24:c.data.index(b"\0", 0x24)].decode("latin-1") for i, c in enumerate(raw, 1)
             if c.tag == "TEX0" and b"\0" in c.data[0x24:]}
    number = {v: k for k, v in names.items()}
    num = {m.group(1): int(m.group(2)) for t in zones_of.values()
           for m in re.finditer(r"node (\S+) \{[^}]*?resourceIndexXbox\s+(\d+)", t)}
    at = tuple(TRAIN_AT[k] + offset[k] for k in range(3))
    tris, mats = [], []

    def put(zone, along, up=0.0, z0=0.0, back=1):          # back -1: the engine, whose front is its other end
        t2, m2 = builder.triangles_of(R.mod0_to_model(R.read_mod0(raw[num[zone] - 1].data), names))
        for t in t2:
            cs = tuple(builder.Corner((at[0] + back * c.position[2], at[1] + c.position[1] + up,
                                       at[2] + along - back * (c.position[0] + z0)),
                                      (back * c.normal[2], c.normal[1], -back * c.normal[0]) if c.normal else (0.0, 1.0, 0.0), c.color, c.uv1, None)
                       for c in t.corners)
            tris.append(builder.Triangle(t.material + len(mats), cs))
        mats.extend(m2)
    for zone, along in CARS:
        back = -1 if zone == "zone_steamer_01" else 1
        put(zone, along, back=back)
        kind = next((k for k in WHEELSETS if zone.startswith("zone_" + k)), None)
        for w, x, up in WHEELSETS.get(kind, ()):
            put(w, along, up, x, back)
    chunks = [(c.tag, c.data) for c in raw]
    chunks.append(("MOD0", rscwrite.mod0(builder.build(tris, mats), lambda t: number.get(t or "", 0), level=True, keep_uv2=False)))
    n = len(chunks)
    chunks += [("SAN0", za.san0(za.anim_name("lvl_traingood", TRAIN_ZONE), [tuple(at) + (0.0, 0.0, 0.0)] * 2)), ("SKE0", za.ske0(at))]
    # the ground it runs on
    boards = next((v for v in number if v.lower() == "tsboards"), None)
    still_t = platform(builder, offset) if boards else []
    still_m = []
    for k, (zone, tex) in enumerate(TRACK):
        t2, m2 = builder.triangles_of(R.mod0_to_model(R.read_mod0(raw[num[zone] - 1].data), names))
        if not still_m:
            import copy
            still_m = [copy.deepcopy(m2[0])]
            still_m[0].textures = [boards] if boards else []
        for t in t2:
            if (m2[t.material].textures or [""])[0].lower() != tex:
                continue
            for far in (0.0, 90.0):
                cs = tuple(builder.Corner((TRAIN_AT[0] + offset[0] + c.position[2] - TRACK_SIDE, c.position[1] - TRACK_DOWN + offset[1],
                                           TRACK_FROM + far + offset[2] - c.position[0] + 45.0), (0.0, 1.0, 0.0),
                                          tuple(min(1.0, v * TRACK_LIT) for v in c.color[:3]) + (1.0,), c.uv1, None) for c in t.corners)
                still_t.append(builder.Triangle(t.material + len(still_m), cs))
        still_m += list(m2)
    chunks.append(("MOD0", rscwrite.mod0(builder.build(still_t, still_m), lambda t: number.get(t or "", 0), level=True, keep_uv2=False)))
    n2 = len(chunks)
    text = zones_of[home]
    nl = "\r\n" if "\r\n" in text else "\n"
    text = _bump(text.rstrip("\r\n \t") + nl + _zone_block(TRAIN_ZONE, 0, n, nl, moving=True) + nl, +1)
    text = _bump(text.rstrip("\r\n \t") + nl + _zone_block(STATION_ZONE, 0, n2, nl) + nl, +1)
    return rscwrite.write_bundle(chunks, rscwrite.ALIGN), text, steam(tris, at)
