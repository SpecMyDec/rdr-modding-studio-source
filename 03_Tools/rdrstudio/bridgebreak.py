"""The Bridge's collapse (2026-12-16). The game still has the show of the bridge blowing up (lvl_bridgend_pupshow_01) and
its effects: ExplosionA .. D go off along the bridge, each with a [Crack] line for zone_crack01bridgeA .. D_01 -- the
game's way to swap a whole thing (zone_crack01x) for a broken one (zone_crack02x). The level it was made in is not on the
disc, and the Bridge's own zones have other names, so nothing broke. Here the bridge's parts become those four whole
pieces, and the broken ones are made from the same planks and posts: the spans between the stone piers hang down from
them, the posts under them lie over, what stood on the fallen spans is gone. Gameplay sees the same bridge as before.

The movie was the explosion filmed from three sides, one take after another, so its blasts start anew at a cut and the bridge
gives way in the last: timeline() writes that. The dynamite on the posts is there from the show's start (a part of three
states: unseen, there, gone) -- what Diego plants in the level is not what the movie shows.

The whole pieces are two zones a section (the planks are drawn with a shadow pass of their own), so each effect gets one
more [Crack] line (crack_lines)."""
import math
import random
import re
import struct

LEVEL = "lvl_bridge"
# each section: the blast that breaks it, from z to z
SECTIONS = {"A": (18.5, 99.0), "B": (7.0, 18.5), "C": (-5.5, 7.0), "D": (-99.0, -5.5)}
# the spans that fall: from z, to z, the end that stays up, how far it hangs (degrees), roll, twist
FALL = [(-12.5, -7.2, -12.5, 50, 5, -4), (-3.8, 0.6, -3.8, 58, -7, 5), (0.6, 5.0, 5.0, 52, 8, 3), (9.0, 13.0, 9.0, 47, -9, -5),
        (13.0, 17.0, 17.0, 60, 6, 4), (20.0, 24.5, 20.0, 49, -6, 6), (24.5, 27.5, None, 9, 12, 16)]
CUTS = sorted({z for f in FALL for z in f[:2]} | {-5.5, 7.0, 18.5})
DECK_Y = 4.3
PART = r"(?i)^zone_(bridgeMidPosts|brundr|railPosts|crossWoods|sideRail|bridgeDiagPosts|bridgeMainPosts|brsidelog|planks)"
THING = r"(?i)^zone_(sandbags|coverObj[3-7]|pile(S|NS)_|bridgeDebris|debris_)"
POST = r"(?i)posts|crosswoods"
SHADOWED = r"(?i)^zone_planksS_"


def _mix(a, b, t, builder):
    def m(p, q):
        return None if p is None or q is None else tuple(x + (y - x) * t for x, y in zip(p, q))
    return builder.Corner(m(a.position, b.position), m(a.normal, b.normal), m(a.color, b.color), m(a.uv1, b.uv1),
                          m(a.uv2, b.uv2))


# where the game's fuses burn (lvl_bridgend_fusesA .. D.fx): the dynamite hangs under each
FUSES = {"A": [(3.34, 2.597, 25.178), (-1.732, 3.167, 25.197), (3.17, 2.247, 21.795), (-1.875, 2.687, 21.723)],
         "B": [(3.287, 2.292, 14.83), (-1.68, 2.93, 14.82), (3.447, 2.572, 11.165), (-1.472, 2.647, 11.162)],
         "C": [(3.245, 2.53, 2.75), (-1.847, 2.82, 2.757), (3.127, 2.055, -0.857), (-1.957, 2.865, -0.852)],
         "D": [(3.267, 2.142, -7.818), (-1.652, 2.2, -7.807), (3.46, 2.732, -11.168), (-1.505, 3.132, -11.175)]}


def _dynamite(at, material, builder):
    """A bundle of seven sticks, its top at the fuse."""
    out = []
    for k in range(7):
        a = k * math.pi / 3
        sx, sz = (0.0, 0.0) if k == 6 else (0.062 * math.cos(a), 0.062 * math.sin(a))
        top, low = at[1] - 0.02 + (0.02 if k == 6 else 0.0), at[1] - 0.40
        ring = [(0.031 * math.cos(q * math.pi / 3), 0.031 * math.sin(q * math.pi / 3)) for q in range(6)]

        def c(q, y, v):
            x, z = ring[q % 6]
            n = (x / 0.031, 0.0, z / 0.031)
            g = 0.55 + 0.3 * n[0]
            return builder.Corner((at[0] + sx + x, y, at[2] + sz + z), n, (g, g, g, 1.0), (q / 6.0, v), None)
        for q in range(6):
            p = c(q, low, 0.98), c(q + 1, low, 0.98), c(q + 1, top, 0.02), c(q, top, 0.02)
            out += [builder.Triangle(material, (p[0], p[2], p[1])), builder.Triangle(material, (p[0], p[3], p[2]))]
        for q in range(1, 5):
            for y, v, turn in ((top, 0.01, 0), (low, 0.99, 1)):
                t = c(0, y, v), c(q, y, v), c(q + 1, y, v)
                out.append(builder.Triangle(material, (t[0], t[2], t[1]) if not turn else t))
    return out


def _paper():
    """The sticks' picture: red paper, a dark band round the middle."""
    import numpy as np
    im = np.zeros((32, 32, 4), np.uint8)
    im[:] = (150, 42, 34, 255)
    im[:, ::6, :3] = (120, 30, 26)
    im[13:19, :, :3] = (28, 24, 22)
    im[:1, :, :3] = (205, 180, 140)
    return im


def _cut(poly, z, builder):
    """A polygon cut at z -> (the part below, the part above)."""
    lo, hi = [], []
    for i, c in enumerate(poly):
        d = poly[(i + 1) % len(poly)]
        s, e = c.position[2] - z, d.position[2] - z
        if s <= 0:
            lo.append(c)
        if s >= 0:
            hi.append(c)
        if s * e < 0:
            x = _mix(c, d, s / (s - e), builder)
            lo.append(x)
            hi.append(x)
    return (lo if len(lo) > 2 else []), (hi if len(hi) > 2 else [])


def _pieces(tris, builder):
    """The triangles cut at every place the bridge comes apart."""
    out = []
    for t in tris:
        polys = [list(t.corners)]
        for z in CUTS:
            polys = [p for q in polys for p in _cut(q, z, builder) if p]
        for p in polys:
            out += [builder.Triangle(t.material, (p[0], p[i], p[i + 1])) for i in range(1, len(p) - 1)]
    return out


def _mid(t):
    return sum(c.position[2] for c in t.corners) / 3


def _turn(p, about, rx, ry, rz):
    x, y, z = (p[k] - about[k] for k in range(3))
    for a, (i, j) in ((rx, (1, 2)), (ry, (2, 0)), (rz, (0, 1))):
        v = [x, y, z]
        c, s = math.cos(a), math.sin(a)
        v[i], v[j] = v[i] * c - v[j] * s, v[i] * s + v[j] * c
        x, y, z = v
    return x + about[0], y + about[1], z + about[2]


def _parts(tris):
    """Triangles grouped by what they hang together with (a plank, a post)."""
    parent = {}

    def find(a):
        while parent.setdefault(a, a) != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    def key(c):
        return tuple(round(v, 2) for v in c.position)
    for t in tris:
        a = find(key(t.corners[0]))
        for c in t.corners[1:]:
            parent[find(key(c))] = a
    out = {}
    for t in tris:
        out.setdefault(find(key(t.corners[0])), []).append(t)
    return list(out.values())


def _fallen(tris, post, builder):
    """The broken state of a zone's (cut) triangles."""
    rnd = random.Random(7)
    by, out = {}, []
    for t in tris:
        f = next((f for f in FALL if f[0] <= _mid(t) <= f[1]), None)
        if f is None:
            out.append(t)
        else:
            by.setdefault(f, []).append(t)
    for (z0, z1, hinge, deg, roll, twist), mine in by.items():
        for part in _parts(mine):
            pts = [c.position for t in part for c in t.corners]
            cx, cz = (sum(p[k] for p in pts) / len(pts) for k in (0, 2))
            low = min(p[1] for p in pts)
            dark = rnd.uniform(0.45, 0.8)
            if post:                                          # a post: over, about its foot, away from the pier
                side = 1 if rnd.random() < 0.5 else -1
                a = (side * math.radians(rnd.uniform(35, 78)), math.radians(rnd.uniform(-35, 35)), math.radians(rnd.uniform(-25, 25)))
                about, down = (cx, max(low, 0.0), cz), -max(0.0, low) * 0.9
            elif hinge is None:                               # a span that lies on the ground
                a = (math.radians(deg + rnd.uniform(-4, 4)), math.radians(twist), math.radians(roll))
                about, down = (0.8, DECK_Y, (z0 + z1) / 2), -(DECK_Y - 0.75)
            elif rnd.random() < 0.12 and len(part) < 40:      # a loose plank, down by itself
                a = tuple(math.radians(rnd.uniform(-25, 25)) for _ in range(3))
                about, down = (cx, low, cz), -(low - 0.15)
            else:
                s = 1 if hinge == z0 else -1
                a = (s * math.radians(deg + rnd.uniform(-5, 5)), math.radians(twist + rnd.uniform(-3, 3)),
                     math.radians(roll + rnd.uniform(-3, 3)))
                about, down = (0.8, DECK_Y, hinge), 0.0
            for t in part:
                cs = []
                for c in t.corners:
                    p = _turn(c.position, about, *a)
                    cs.append(builder.Corner((p[0], max(p[1] + down, -0.25), p[2]), c.normal,
                                             tuple(v * dark for v in c.color[:3]) + tuple(c.color[3:]), c.uv1, None))
                out.append(builder.Triangle(t.material, tuple(cs)))
    return out


def _block(name, num, attrs, nl):
    at = ["\tattributes %d {" % len(attrs)] + ["\t\tBOOL\t%s\t%s" % a for a in attrs] + ["\t}", "}"]
    return nl.join(["node %s {" % name, "\tnumLods 1 ", "\tresourceIndex 0 ", "\tresourceIndexXbox %d " % num, "\tmatrix", "\t{",
                    "\t\t1.000000 \t0.000000 \t0.000000 ", "\t\t0.000000 \t1.000000 \t0.000000 ",
                    "\t\t0.000000 \t0.000000 \t1.000000 ", "\t\t0.000000 \t0.000000 \t0.000000 ", "\t}"] + at)


def into_xbox(bundle, zone_files):
    """(the .xrsc, {zone file: text}) with the bridge in four whole and four broken pieces."""
    from .collcreate import _bump
    from .modeladd import _lib
    builder, _mod, rscwrite, _p2, R = _lib()
    raw = R.read_chunks(bundle)
    chunks = [(c.tag, c.data) for c in raw]
    names = {i: "t%d" % i for i, c in enumerate(raw, 1) if c.tag == "TEX0"}
    number = {v: k for k, v in names.items()}
    mats, whole, broken, done = [], {}, {}, dict(zone_files)
    for f, text in zone_files.items():
        for m in re.finditer(r"(?s)node (\S+) \{(.*?)\r?\n\}\r?\n?", text):
            name = m.group(1)
            if not (re.match(PART, name) or re.match(THING, name)):
                continue
            num = int(re.search(r"resourceIndexXbox\s+(\d+)", m.group(2)).group(1))
            tris, ms = builder.triangles_of(R.mod0_to_model(R.read_mod0(raw[num - 1].data), names))
            tris = [builder.Triangle(t.material + len(mats), t.corners) for t in tris]
            mats += ms
            part, post = bool(re.match(PART, name)), re.search(POST, name) and not re.search("(?i)rail", name)
            if part:
                tris = _pieces(tris, builder)
            stood = sum(_mid(t) for t in tris) / len(tris)        # crates, sandbags: there while what they stand on is
            for s, (a, b) in SECTIONS.items():
                mine = [t for t in tris if a <= (_mid(t) if part else stood) < b]
                if not mine:
                    continue
                whole.setdefault(s + ("s" if re.match(SHADOWED, name) else ""), []).extend(mine)
                if part:
                    broken.setdefault(s, []).extend(_fallen(mine, post, builder))
                elif not any(z0 <= stood <= z1 for z0, z1, *_ in FALL):
                    broken.setdefault(s, []).extend(mine)
            done[f] = _bump(done[f].replace(m.group(0), ""), -1)
    if not whole:
        raise ValueError("the level has no bridge of the game's")
    home = next(f for f in zone_files if f.startswith(LEVEL + "_bridge."))
    nl = "\r\n" if "\r\n" in zone_files[home] else "\n"

    def model(tris):
        used = sorted({t.material for t in tris})
        at = {m: i for i, m in enumerate(used)}
        return rscwrite.mod0(builder.build([builder.Triangle(at[t.material], t.corners) for t in tris], [mats[m] for m in used]),
                             lambda t: number.get(t or "", 0), level=True, keep_uv2=any(len(mats[m].textures) > 1 for m in used))
    speck = None
    for kind in sorted(whole):
        chunks.append(("MOD0", model(whole[kind])))
        attrs = [("NoShadows", "false")] + ([("Shadows2ndPass", "true")] if kind.endswith("s") else [])
        done[home] = _bump(done[home].rstrip("\r\n \t") + nl + _block("zone_crack01bridge%s_01" % kind, len(chunks), attrs, nl) + nl, +1)
        if not kind.endswith("s"):
            chunks.append(("MOD0", model(broken[kind])))
        else:                                                 # drawn with the section's other broken piece: a speck
            if speck is None:                                 # far under the ground, as the game does it
                t = whole[kind][0]
                speck = [builder.Triangle(t.material, tuple(builder.Corner((0.1 * i, -9.5, 0.1 * (i % 2)), c.normal, c.color, c.uv1, None)
                                                            for i, c in enumerate(t.corners)))]
            chunks.append(("MOD0", model(speck)))
        done[home] = _bump(done[home].rstrip("\r\n \t") + nl + _block("zone_crack02bridge%s_01" % kind, len(chunks),
                                                                      [("NoShadows", "false")], nl) + nl, +1)
    # the dynamite
    n = len(chunks)
    chunks += rscwrite.texture_chunks("bridge_dynamite", _paper(), pal_num=n + 2, mip_num=n + 1)
    number["bridge_dynamite"], names[n + 3] = n + 3, "bridge_dynamite"
    mats.append(type(mats[0])(name="bridge_dynamite", textures=["bridge_dynamite"]))
    for s, places in FUSES.items():
        tris = [t for p in places for t in _dynamite(p, len(mats) - 1, builder)]
        for k, mine in ((1, speck), (2, tris), (3, speck)):
            chunks.append(("MOD0", model(mine)))
            done[home] = _bump(done[home].rstrip("\r\n \t") + nl + _block("zone_crack%02dbridgetnt%s_01" % (k, s), len(chunks),
                                                                          [("NoShadows", "true")], nl) + nl, +1)
    return rscwrite.write_bundle(chunks, rscwrite.ALIGN), {f: t for f, t in done.items() if t != zone_files[f]}


# the four blasts of the game's own ExplosionA .. D.fx: (seconds in, where)
BLASTS = {"A": [(0.0, (3.0975, 2.4375, 25.235)), (0.365, (-1.5525, 3.9575, 25.265)), (0.49, (3.0, 2.0725, 21.8025)), (0.5025, (-1.675, 3.1075, 21.765))],
          "B": [(0.0, (3.0975, 3.6125, 14.8925)), (0.0, (-1.5525, 2.8125, 14.915)), (0.2725, (3.4625, 2.0725, 11.295)), (0.5225, (-1.675, 3.8625, 11.2725))],
          "C": [(0.0, (3.0975, 3.0525, 2.6775)), (0.1, (-1.5525, 3.71, 2.6675)), (0.25, (3.0, 3.025, -0.9)), (0.35, (-1.675, 3.66, -0.6875))],
          "D": [(0.0, (3.0975, 2.0225, -7.7975)), (0.185, (-1.5525, 3.22, -7.6525)), (0.245, (3.0, 3.365, -11.2825)), (0.505, (-1.675, 2.9875, -11.145))]}
# the movie's cuts, in frames of the show (30 a second): (from, to, the camera). It was cut from six takes, each a show of
# its own in the game (lvl_bridgend_pupshow_04, 06, 05, 07, 08, 09): theirs, not pupshow_01's, whose cuts are elsewhere
CAMERA = [(0, 44, (15.9788, 9.961, 24.5003, -0.356, 0.7261, 0.0, 1.0472)), (45, 74, (12.0545, 3.5229, -3.9647, -0.0826, 2.38, 0.0, 1.0472)),
          (75, 112, (4.756, 2.5325, 25.9909, -0.0826, 1.0116, 0.0, 1.0472)), (113, 176, (1.5623, 8.1555, -16.8731, -0.3339, -3.1416, 0.0, 1.0472)),
          (177, 213, (-27.398, 9.8803, 6.6691, -0.2476, -1.5883, 0.0, 1.0472)), (214, 9999, (-21.2268, 15.0907, 36.1788, -0.3549, -0.8454, 0.0, 1.0472))]
# the show holds its effect 52 m off the bridge (the game's own steps are sub-effects, placed by themselves; ours are not)
EFFECT = {"track": "ptx_bridge_bang", "move": [-5.081544, 0.0, -52.42222]}
_BLAST = "lvl_bridgend_explosion_bridge"
_SEQ = "kFX_Sequencelvl_bridgend_"


def _entry(kind, name, at=None):
    t = ["[%s]" % kind, "Name " + name]
    if at:
        t += ["Offset %f\t%f\t%f " % at] + (["Rotation 0.000000\t0.000000\t0.000000 "] if kind == "Emitter" else [])
    return t


def _fx(entries):
    return "\r\n".join(["", "Count %d" % (len(entries) + 1), "[Position]", 'ZoneName ""', "Offset 0.000000\t0.000000\t0.000000 ", ""]
                       + [x for e in entries for x in e + [""]])


def timeline():
    """The main effect's text: fuses and dynamite from the start, the close shot's blast, the four blasts for each of the three
    angles, the sections breaking in the last."""
    nought = (0.0, 0.0, 0.0)
    ev = [(0.0, _entry("Controller", _SEQ + "fuses" + s, nought)) for s in "ABCD"]
    ev += [(0.0, _entry("Crack", "zone_crack01bridgetnt%s_01" % s)) for s in "ABCD"]
    ev += [(106 / 30, _entry("Emitter", _BLAST, (3.0, 2.0725, 21.8025))), (107 / 30, _entry("Emitter", _BLAST, (-1.5525, 3.9575, 25.265)))]
    # every blast a step of its own: an effect starts eleven others at most, and one of them not again while it still plays
    for frames in ({"A": 122, "B": 136, "C": 149, "D": 160}, {"A": 178, "B": 188, "C": 199}, {"B": 213, "C": 225, "D": 239}):
        ev += [(f / 30 + wait, _entry("Emitter", _BLAST, at)) for s, f in frames.items() for wait, at in BLASTS[s]]
    for s, f in (("A", 194), ("B", 216), ("C", 229), ("D", 244)):
        ev += [(f / 30, _entry("Crack", "zone_crack01bridge%s_01" % k)) for k in (s, s + "s", "tnt" + s)]
        ev.append((f / 30, _entry("StopController", _SEQ + "fuses" + s)))
    ev.append((247 / 30, _entry("Controller", _SEQ + "bridgeburning", nought)))
    out, now = [], 0.0
    for t, e in sorted(ev, key=lambda x: x[0]):
        if t - now > 0.001:
            out.append(["[Wait]", "Duration %f " % (t - now)])
            now = t
        out.append(e)
    return _fx(out)


def crack_lines(fx_text):
    """An effect with a second [Crack] for every one of the bridge's (its planks)."""
    nl = "\r\n" if "\r\n" in fx_text else "\n"
    found = re.findall(r"zone_crack01bridge([A-D])_01", fx_text)
    if not found:
        return fx_text
    text = re.sub(r"(?m)^(\[Crack\]\s*?\r?\nName zone_crack01bridge)([A-D])(_01[^\r\n]*)",
                  lambda m: m.group(0) + nl + nl + m.group(1) + m.group(2) + "s" + m.group(3), fx_text)
    return re.sub(r"(Count\s+)(\d+)", lambda m: m.group(1) + str(int(m.group(2)) + len(found)), text, count=1)
