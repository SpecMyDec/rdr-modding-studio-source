"""What is left where a limb came off (2026-12-28, the user: "All dismembered arms and legs should have a bloodied effect around it and
the bone sticking out"): torn flesh round the joint with the broken bone out of it, drawn on the body by the game's own code
(survival_stump.inl), sized to the limb. Made here, nothing of the game's files in it."""
import math

LIMB, NECK = "sv_stump_limb", "sv_stump_neck"
PICTURE = "sv_stump"


def picture():
    """Four swatches, 2 by 2: wet flesh, dark blood, bone, blood-smeared skin."""
    import numpy as np
    from PIL import Image, ImageFilter
    r, out = np.random.default_rng(5), np.zeros((128, 128, 4), np.uint8)

    def noise(size, soft):
        n = np.asarray(Image.fromarray((r.random((size, size)) * 255).astype(np.uint8), "L").resize((64, 64), Image.BICUBIC)
                       .filter(ImageFilter.GaussianBlur(soft)), float)
        return (n - n.min()) / (n.max() - n.min())
    a, b, f = noise(8, 1.0), noise(22, .6), noise(60, .4)
    mix = lambda c0, c1, t: np.array(c0, float) + (np.array(c1, float) - np.array(c0, float)) * t[..., None]   # noqa: E731
    y = np.linspace(0, 1, 64)[:, None] * np.ones((1, 64))
    flesh = mix((58, 5, 6), (168, 34, 26), np.clip(.55 * a + .45 * b, 0, 1)) + (np.clip(b * f * 2 - 1.05, 0, 1) * 170)[..., None]   # (wet glints)
    blood = mix((38, 2, 3), (104, 9, 8), np.clip(.6 * a + .4 * f, 0, 1))
    bone = mix((226, 212, 178), (176, 152, 112), np.clip(.7 * a + .3 * f, 0, 1))
    bone = bone * (1 - .75 * np.clip(1.5 - 3.2 * y + .5 * (b - .5), 0, 1))[..., None] + np.array((96, 8, 6)) * (.75 * np.clip(1.5 - 3.2 * y + .5 * (b - .5), 0, 1))[..., None]
    smear = mix((66, 6, 5), (120, 20, 14), b)
    for i, c in enumerate((flesh, blood, bone, smear)):
        yy, xx = (i // 2) * 64, (i % 2) * 64
        out[yy:yy + 64, xx:xx + 64, :3] = c.clip(0, 255)
    out[..., 3] = 255
    return out


def tris(kind=LIMB, seed=3):
    """[(material 0, points, normals, uvs)] with the limb 1 thick, the joint at 0 and +y the way it went on from there."""
    import numpy as np
    r, t = np.random.default_rng(seed), []
    at = [(.02, .02), (.52, .02), (.02, .52), (.52, .52)]

    def put(P, stuff, uv, two=False):
        n = np.cross(P[1] - P[0], P[2] - P[0])
        n = n / (np.linalg.norm(n) or 1)
        U = [(at[stuff][0] + .46 * u, at[stuff][1] + .46 * v) for u, v in uv]
        t.append((0, list(P), [n] * 3, U))
        if two:
            t.append((0, [P[0], P[2], P[1]], [-n] * 3, [U[0], U[2], U[1]]))

    def smooth(rows, stuff, vs, close_top=None):
        """Rings of points one over the other, normals from the shape."""
        n = len(rows[0])
        N = []
        for j, ring in enumerate(rows):
            up = rows[min(j + 1, len(rows) - 1)] - rows[max(j - 1, 0)]
            round_ = np.roll(ring, -1, 0) - np.roll(ring, 1, 0)
            q = np.cross(up, round_)
            N.append(q / np.maximum(np.linalg.norm(q, axis=1, keepdims=True), 1e-6))
        for j in range(len(rows) - 1):
            for i in range(n):
                k = (i + 1) % n
                A, B, C, D = rows[j][i], rows[j][k], rows[j + 1][k], rows[j + 1][i]
                nA, nB, nC, nD = N[j][i], N[j][k], N[j + 1][k], N[j + 1][i]
                u0, u1 = abs(2 * i / n - 1), abs(2 * (i + 1) / n - 1)
                f = lambda u, v: (at[stuff][0] + .46 * u, at[stuff][1] + .46 * v)     # noqa: E731
                for tri, nn, uv in (((A, D, C), (nA, nD, nC), (f(u0, vs[j]), f(u0, vs[j + 1]), f(u1, vs[j + 1]))),
                                    ((A, C, B), (nA, nC, nB), (f(u0, vs[j]), f(u1, vs[j + 1]), f(u1, vs[j])))):
                    g = np.cross(tri[1] - tri[0], tri[2] - tri[0])
                    if np.linalg.norm(g) < 1e-7:
                        continue
                    if g @ sum(nn) < 0:
                        tri, nn, uv = (tri[0], tri[2], tri[1]), (nn[0], nn[2], nn[1]), (uv[0], uv[2], uv[1])
                    t.append((0, list(tri), list(nn), list(uv)))

    def ring(y, rad, n, rough=0.0, cx=0.0, cz=0.0, tall=0.0):
        a = np.arange(n) * 2 * math.pi / n
        q = rad * (1 + rough * (r.random(n) - .5) * 2)
        return np.stack([cx + q * np.cos(a), y + tall * (r.random(n) - .5) * 2, cz + q * np.sin(a)], 1)
    # the flesh: a collar over the limb's end, its rim torn up, falling in to the middle
    n = 14
    smooth([ring(-1.05, .80, n, .10, tall=.18), ring(-.55, 1.04, n, .06, tall=.08), ring(0, 1.10, n, .09, tall=.10), ring(.34, .98, n, .20, tall=.26),
            ring(.20, .66, n, .15, tall=.10), ring(.12, .02, n)], 0, (0, .25, .5, .72, .9, 1))
    # rags of it hanging off the rim, blood run back down the limb
    for k in range(9):
        a, w = 2 * math.pi * (k + r.random() * .6) / 9, .16 + .12 * r.random()
        d, s = np.array((math.cos(a), 0, math.sin(a))), np.array((-math.sin(a), 0, math.cos(a)))
        up, out_ = .45 + .75 * r.random(), .98 + .30 * r.random()
        P = [d * .96 + s * w + (0, .12, 0), d * .96 - s * w + (0, .12, 0), d * out_ + s * .04 * r.random() + (0, up, 0)]
        put([np.array(p) for p in P], 0, ((0, 0), (1, 0), (.5, 1)), True)
    for k in range(8):
        a, w = 2 * math.pi * (k + r.random() * .7) / 8, .17 + .13 * r.random()
        d, s, low = np.array((math.cos(a), 0, math.sin(a))), np.array((-math.sin(a), 0, math.cos(a))), 1.5 + 1.5 * r.random()
        A, B = d * 1.06 + s * w + (0, -.35, 0), d * 1.06 - s * w + (0, -.35, 0)
        C, D = d * 1.09 + s * w * .55 + (0, -low * .7, 0), d * 1.09 - s * w * .55 + (0, -low * .7, 0)
        E = d * 1.03 + (0, -low, 0)
        for P, uv in (((A, B, D), ((0, 0), (1, 0), (.8, .7))), ((A, D, C), ((0, 0), (.8, .7), (.2, .7))), ((C, D, E), ((.2, .7), (.8, .7), (.5, 1)))):
            put([np.array(p) for p in P], 1, uv, True)
    # the bone: a shaft broken off slantwise, its marrow dark; for a neck a short knob
    if kind == LIMB:
        cx, cz, long_, thick = .10, -.06, 2.35, .30
        m = 9
        a = np.arange(m) * 2 * math.pi / m
        rows = [ring(-.2, thick * 1.12, m, .04, cx, cz), ring(long_ * .45, thick * .92, m, .05, cx, cz), ring(long_ * .8, thick, m, .06, cx, cz)]
        top = ring(long_, thick * .82, m, .14, cx, cz)
        top[:, 1] += .42 * np.cos(a - .7) + .30 * (r.random(m) - .5)
        rows.append(top)
        smooth(rows, 2, (0, .35, .7, 1))
        mid = top.mean(0) - (0, .30, 0)
        for i in range(m):
            put([top[i], mid, top[(i + 1) % m]], 1, ((0, 0), (.5, 1), (1, 0)), True)
        for s0, ang in ((.62, 2.2), (.50, 4.4)):                 # (splinters beside it)
            d = np.array((math.cos(ang), 0, math.sin(ang)))
            b = np.array((cx, .15, cz)) + d * .42
            put([b + (.09, 0, 0), b + (-.05, 0, .08), b + d * .22 + (0, 1.5 * s0, 0)], 2, ((0, .4), (1, .4), (.5, 1)), True)
    else:
        m = 9
        smooth([ring(-.1, .46, m, .05), ring(.42, .40, m, .08), ring(.60, .46, m, .10), ring(.78, .34, m, .14, tall=.05), ring(.74, .02, m)], 2, (0, .4, .6, .85, 1))
    return t


# how thick each limb is where it comes off, in metres. (A model for each: one model drawn smaller comes out white, the game's light
# grows as the model shrinks -- seen 2026-12-28)
SIZES = {"elbow": .052, "knee": .062, "hip": .100, "shoulder": .085, "neck": .070, "boss": .128}


def files():
    from .power_models import _write
    from . import shield_models as SH
    out = {PICTURE + ".tex": SH._own_tex(picture())}
    for k, r in SIZES.items():
        t = tris(NECK, 8) if k == "neck" else tris(LIMB)
        out["sv_stump_%s.xmod" % k] = _write([(m, [p * r for p in P], N, U) for m, P, N, U in t], [PICTURE], 1.1)
    return out


# the limb itself, lying where it fell (2026-12-29, the user: "add gibs for the arms and legs coming off and have them lay on the
# ground"): a zombie's own forearm and hand, lower leg and foot, out of its model at rest (it hangs straight down), its zombie skin on it,
# the torn end over the joint -- the joint at 0, the limb down -y, in metres
GIBS = {"arm": ("elbow_l", .052), "leg": ("knee_l", .062)}


def gib(read, code, kind, look=None):
    """{sv_gib_<kind>.xmod, sv_gib_<kind>.tex} cut out of the character `code`, or raises. look: the one it wears (0 its own, 1-3
    <code>02..04, 4-7 the zombified ones): sv_gib_<kind>_<code><look + 1> then (2026-12-29, the user: "Gibbed arms don't look like
    the model they come from. Make sure they match the arm of the zombie it came from")."""
    import numpy as np
    from . import shield_models as SH
    from .boss_models import _facing, bones_of
    from .modeladd import _lib
    from .power_models import _write
    from .survival import ZOMBIE_LOOK, _tex_rgba, zombified_tex
    builder, mod = _lib()[:2]
    joint, thick = GIBS[kind]
    raw, skel = read("SWAT.DAT", code + "_lod_01.xmod"), read("SWAT.DAT", code + ".skel")
    if not raw or not skel:
        raise ValueError("%s has no model or skeleton in SWAT.DAT" % code)
    bones, rest, limb = bones_of(skel), [], set()
    for i, (n, up, off) in enumerate(bones):
        rest.append(np.array(off, float) + (rest[up] if up >= 0 else 0))
        if n == joint or up in limb:
            limb.add(i)
    if not limb:
        raise ValueError("%s has no %s" % (code, joint))
    tris_, mats = builder.triangles_of(mod.read(raw))
    at = rest[min(limb)]
    mine = lambda c: sum(w for b, w in builder.blend_to_weights(c.bone, c.blend).items() if b in limb)     # noqa: E731
    # (2026-12-29, the user: "arms missing some geometry": the faces round the joint, held by the upper arm too, were left out, and the
    # sleeve had a hole up to the torn end: all that hang on the limb at all now, what is above the joint drawn down to it)
    keep = [t for t in map(_facing, tris_) if max(mine(c) for c in t.corners) >= .3]
    first = (code + "01").lower()
    keep = [t for t in keep if (mats[t.material].textures or [first])[0].lower() == first] or keep
    if len(keep) < 12:
        raise ValueError("%s: only %d faces past its %s" % (code, len(keep), joint))
    worn = ZOMBIE_LOOK if look is None else look
    z = zombified_tex(read, code, worn) if worn >= ZOMBIE_LOOK else read("SWAT.DAT", "%s%02d.tex" % (code, worn + 1)) if worn else None
    pic = _tex_rgba(z) if z else SH.game_picture(read, first)
    if pic is None:
        raise ValueError("%s has no picture" % code)
    # (only the part of its picture the limb uses)
    U = np.array([[c.uv1 or (0, 0) for c in t.corners] for t in keep], float)
    U -= np.floor(U.min((0, 1)))
    lo, hi = U.min((0, 1)), U.max((0, 1))
    h, w = pic.shape[:2]
    if hi.max() <= 1.0 + 1e-6:
        x0, y0 = max(0, int(lo[0] * w) - 1), max(0, int(lo[1] * h) - 1)
        x1, y1 = min(w, int(math.ceil(hi[0] * w)) + 1), min(h, int(math.ceil(hi[1] * h)) + 1)
        pic = pic[y0:y1, x0:x1]
        U = (U * (w, h) - (x0, y0)) / (x1 - x0, y1 - y0)
    name = "sv_gib_" + kind + ("" if look is None else "_%s%02d" % (code, look + 1))
    def spot(c):
        p = np.array(c.position, float) - at
        return np.array([p[0], min(p[1], .012), p[2]])
    out = [(0, [spot(c) for c in t.corners], [np.array(c.normal) for c in t.corners], u) for t, u in zip(keep, U)]
    # the torn end as thick as this limb is there
    P = np.array([p for _m, q, _n, _u in out for p in q])
    top = P[P[:, 1] > -.09]
    mid = np.array([0.0, 0.0, 0.0])
    if len(top) > 5:
        mid = np.array([(top[:, 0].max() + top[:, 0].min()) / 2, 0.0, (top[:, 2].max() + top[:, 2].min()) / 2])
        thick = float(np.clip(np.median(np.hypot(top[:, 0] - mid[0], top[:, 2] - mid[2])) * 1.05, .035, .085))
    # (its bone shorter than the one left on the body: the same break)
    out += [(1, [p * (thick, thick * (.62 if p[1] > 0 else 1), thick) + mid for p in q], n, u) for _m, q, n, u in tris(LIMB, 7)]
    return {name + ".xmod": _write(out, [name, PICTURE], 1.1), name + ".tex": SH._own_tex(pic)}


def gibs_of(read, looks):
    """{file: bytes}, [what could not be made]: both limbs of each {character: looks it comes in}."""
    out, bad = {}, []
    for code, worn in sorted(looks.items()):
        for look in sorted(worn):
            try:
                pair = {}
                for kind in GIBS:
                    pair.update(gib(read, code, kind, look))
                out.update(pair)
            except Exception as ex:                             # noqa: BLE001
                bad.append("%s%02d: %s" % (code, look + 1, ex))
    return out, bad


def gibs(read, codes=()):
    """Both of them, out of the first of the mode's zombies that has them (else the game's): rhd first, bare arms and hands (gwk has
    gloves on)."""
    out, bad = {}, []
    codes = sorted((c for c in codes if c), key=lambda c: c != "rhd")
    for kind in GIBS:
        for code in list(dict.fromkeys(codes)) + ["rhd", "gwk"]:
            try:
                out.update(gib(read, code, kind))
                break
            except Exception as ex:                             # noqa: BLE001
                bad.append(str(ex))
    if len(out) < 2 * len(GIBS):
        raise ValueError("no zombie's limb to cut: " + "; ".join(bad[:3]))
    return out
