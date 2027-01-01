"""The Zombies power-up cards and the gatling trap as .xmod models (and the cards' HUD pictures), put into SWAT.DAT by the Xbox
build when a mode has them on; drawn by the game's own code (survival_power.inl). 2026-12-28, the user: "I want to add a powerup
system using the cards ..." / "place a gatling gun on the balcony ...". The cards are Showdown's own ("I want the same cards
Showdown uses for the model and texture"), made at the build from the user's own files; the gun is the game's own gatling (gatling_body / _crank / _shaft), taken from the user's own files at the
build, on a tripod made here."""
import math

CARDS = ("insta", "double", "nuke", "hammer", "ammo")
INK = {"insta": (178, 28, 22), "double": (40, 62, 150), "nuke": (206, 92, 14), "hammer": (150, 104, 10), "ammo": (44, 116, 34)}
CARD_W, CARD_H = 1.30, 1.50             # metres: Showdown's own (swat.pow CardLeft / CardRight / CardBottom / CardTop)
# the game's own card each is made of: (its front, its back, the front as it is -- else our sign in place of the game's)
CARD_FROM = {"insta": ("hud_backofcard_face", "hud_backofcard", False), "double": ("hud_backofcard_g_face", "hud_backofcard_g", False),
             "nuke": ("hud_backofcard_face", "hud_backofcard", False), "hammer": ("hud_backofcard_y_face", "hud_backofcard_y", True),
             "ammo": ("hud_backofcard_b_face", "hud_backofcard_b", True)}
CARD_INK = {"insta": (226, 34, 12), "double": (62, 138, 24), "nuke": (222, 104, 8)}     # (its sign and its frame)
GUN = (("gatling_body", "gatling_crank"), ("gatling_shaft",))
GUN_SCALE, GUN_AXIS, GUN_AHEAD = 2.0, 0.0915, 0.064    # the barrels turn about the line x 0, y GUN_AXIS of the file; muzzle at -z
PIVOT = 1.30                            # the gun's turning point over its foot (survival_power.inl kTrapPivot)


# ---------------------------------------------------------------- the pictures
def _paper(w, h, seed):
    """Old card paper, streaked along its width."""
    import numpy as np
    from PIL import Image, ImageFilter
    r = np.random.default_rng(seed)
    n = Image.fromarray((r.random((h, max(4, w // 10))) * 255).astype(np.uint8), "L").resize((w, h), Image.BICUBIC)
    f = Image.fromarray((r.random((h, w)) * 255).astype(np.uint8), "L").filter(ImageFilter.GaussianBlur(1.2))
    k = (np.asarray(n, float) / 255 - .5) * .10 + (np.asarray(f, float) / 255 - .5) * .16
    base = np.array([246, 234, 206], float)
    return Image.fromarray((base * (1 + k[..., None] * np.array([.7, 1.0, 1.7]))).clip(0, 255).astype(np.uint8), "RGB").convert("RGBA")


def _mark(d, kind, cx, cy, r, ink, paper=(246, 234, 206)):
    """A card's sign, about r out from (cx, cy)."""
    ink, paper = tuple(ink) + (255,), tuple(paper) + (255,)
    P = lambda *q: [(cx + x * r, cy + y * r) for x, y in q]      # noqa: E731
    def disc(x, y, a, b=None, fill=ink):
        b = a if b is None else b
        d.ellipse((cx + (x - a) * r, cy + (y - b) * r, cx + (x + a) * r, cy + (y + b) * r), fill=fill)
    def bar(x0, y0, x1, y1, w, fill=ink):
        n = math.hypot(x1 - x0, y1 - y0) or 1
        a, b = (y1 - y0) / n * w / 2, -(x1 - x0) / n * w / 2
        d.polygon(P((x0 + a, y0 + b), (x1 + a, y1 + b), (x1 - a, y1 - b), (x0 - a, y0 - b)), fill=fill)
    if kind == "insta":                 # a skull over crossed bones
        for s in (1, -1):
            bar(-.86 * s, .42, .86 * s, .98, .17)
            for x, y in ((-.86 * s, .42), (.86 * s, .98)):
                disc(x, y - .09, .12), disc(x, y + .09, .12)
        disc(0, -.28, .70, .64)
        d.polygon(P((-.44, .1), (.44, .1), (.36, .56), (-.36, .56)), fill=ink)
        disc(-.28, -.18, .19, .21, paper), disc(.28, -.18, .19, .21, paper)
        d.polygon(P((0, .02), (.10, .22), (-.10, .22)), fill=paper)
        for x in (-.18, 0, .18):
            bar(x, .34, x, .56, .045, paper)
    elif kind == "double":              # 2 X
        w = .24
        for a in range(-190, 41, 3):
            t = math.radians(a)
            disc(-.50 + .30 * math.cos(t), -.36 + .30 * math.sin(t), w / 2)
        bar(-.27, -.17, -.80, .62, w), bar(-.90, .60, -.10, .60, w)
        bar(.12, -.64, .90, .70, w), bar(.90, -.64, .12, .70, w)
    elif kind == "nuke":                # the cloud of a great blast
        disc(0, -.52, .52, .40), disc(-.44, -.40, .34, .30), disc(.44, -.40, .34, .30)
        d.polygon(P((-.20, -.2), (.20, -.2), (.15, .2), (.30, .66), (-.30, .66), (-.15, .2)), fill=ink)
        disc(0, .06, .46, .11), disc(0, .06, .30, .045, paper), bar(0, -.1, 0, .2, .24)
        disc(0, .72, .84, .17), disc(-.52, .62, .24, .18), disc(.52, .62, .24, .18)
        for x, y, a in ((-.20, -.56, .15), (.22, -.52, .13), (0, -.74, .11)):
            d.arc((cx + (x - a) * r, cy + (y - a) * r, cx + (x + a) * r, cy + (y + a) * r), 150, 350, fill=paper, width=max(1, int(.06 * r)))
    elif kind == "hammer":
        def T(*q):                      # (leaning)
            c, s = math.cos(.62), math.sin(.62)
            return P(*[(x * c - y * s, x * s + y * c) for x, y in q])
        d.polygon(T((-.10, -.36), (.10, -.36), (.13, 1.02), (-.13, 1.02)), fill=ink)
        d.polygon(T((-.34, -.80), (.40, -.80), (.40, -.36), (-.34, -.36)), fill=ink)
        d.polygon(T((.40, -.72), (.52, -.86), (.70, -.86), (.70, -.30), (.52, -.30), (.40, -.44)), fill=ink)
        d.polygon(T((-.34, -.78), (-.62, -.72), (-.94, -.42), (-.60, -.50), (-.34, -.40)), fill=ink)
        d.line(T((-.10, -.30), (.10, -.30)), fill=paper, width=max(1, int(.06 * r)))
    else:                               # three cartridges
        for x, y in ((-.58, .10), (.58, .10), (0, -.06)):
            bar(x, y - .22, x, y + .74, .36)
            d.pieslice((cx + (x - .16) * r, cy + (y - .84) * r, cx + (x + .16) * r, cy + (y + .30) * r), 180, 360, fill=ink)
            bar(x - .21, y + .80, x + .21, y + .80, .12)
            bar(x - .19, y - .24, x + .19, y - .24, .05, paper), bar(x - .19, y + .69, x + .19, y + .69, .05, paper)


def drawn_face(kind, w=256, h=256):
    """A card's front drawn from nothing (RGBA picture): the game's pictures were not found."""
    from PIL import ImageDraw, Image
    k = 4
    W, H, ink = w * k, h * k, INK[kind]
    im = _paper(W, H, 7 + CARDS.index(kind))
    d = ImageDraw.Draw(im)
    e, f = int(W * .055), int(W * .125)
    d.rounded_rectangle((e, e, W - e, H - e), int(W * .10), outline=ink + (255,), width=int(W * .040))
    d.rounded_rectangle((f, f, W - f, H - f), int(W * .06), outline=ink + (255,), width=int(W * .012))
    _mark(d, kind, W / 2, H / 2, W * .30, ink)
    small = Image.new("RGBA", (W, H), ink + (0,))                # (its two corners' little signs, the lower one upside down)
    _mark(ImageDraw.Draw(small), kind, W * .25, W * .27, W * .085, ink)
    im.alpha_composite(small), im.alpha_composite(small.rotate(180))
    return im.resize((w, h), Image.LANCZOS)


def _game_card(read, name):
    """One of the game's card pictures, right way up, 256 a side, its see-through corners' colour the card's own; or None."""
    import numpy as np
    from PIL import Image
    from . import shield_models as SH
    p = SH.game_picture(read, name)
    if p is None or p.shape[0] < 32:
        return None
    p = np.ascontiguousarray(p[::-1], np.uint8).copy()          # (its rows are kept bottom first)
    p[p[..., 3] < 128, :3] = p[8:-8, 1, :3].mean(0).astype(np.uint8) if (p[8:-8, 1, 3] > 128).all() else (244, 232, 204)
    p[..., 3] = 255
    return Image.fromarray(p, "RGBA").resize((256, 256), Image.BICUBIC)


def face(kind, read=None):
    """A card's front: the game's own Showdown card (its gun for Max Ammo, its wrench for the Hammer); the others the same card
    with their own sign, so the five can be told apart."""
    import numpy as np
    from PIL import Image, ImageDraw, ImageFilter
    name, _back, as_is = CARD_FROM[kind]
    im = _game_card(read, name)
    if im is None:
        return drawn_face(kind)
    if as_is:
        return im
    a = np.asarray(im.convert("RGB"), float)
    ink = a.min(2) < 150                                        # (what is drawn on it: the frame and the sign)
    ink = np.asarray(Image.fromarray((ink * 255).astype(np.uint8), "L").filter(ImageFilter.MaxFilter(9))) > 0
    r = np.random.default_rng(40 + CARDS.index(kind))
    inside, high = slice(34, 222), slice(30, 226)
    out = a.copy()
    bare = a[high, inside][~ink[high, inside]]                  # (bits of its bare paper, laid where the game's sign was)
    for y in range(high.start, high.stop):
        bad = np.flatnonzero(ink[y, inside])
        if len(bad):
            k = np.repeat(r.integers(0, len(bare) - 20, 1 + len(bad) // 16), 16)[:len(bad)] + np.tile(np.arange(16), 1 + len(bad) // 16)[:len(bad)]
            out[y, inside.start + bad] = bare[k]
    soft = np.asarray(Image.fromarray(out.clip(0, 255).astype(np.uint8), "RGB").filter(ImageFilter.GaussianBlur(1.6)), float)
    m = np.zeros((256, 256), bool)
    m[high, inside] = ink[high, inside]
    out[m] = soft[m]
    want = np.array(CARD_INK[kind], float)                      # (its frame in the sign's colour)
    lum = a.min(2) / 255.0
    t = np.clip((190 - a.min(2)) / 110.0, 0, 1)[..., None]
    t[high, inside] = 0
    out = out * (1 - t) + (want * (.82 + .35 * lum[..., None])).clip(0, 255) * t
    im = Image.fromarray(out.clip(0, 255).astype(np.uint8), "RGB").convert("RGBA")
    k = 3
    sign = Image.new("RGBA", (256 * k, 256 * k), CARD_INK[kind] + (0,))
    _mark(ImageDraw.Draw(sign), kind, 128 * k, 126 * k, 74 * k, CARD_INK[kind], tuple(int(v) for v in np.median(a[~ink], 0)))
    sign = sign.resize((256, 256), Image.LANCZOS)
    g = np.asarray(sign).copy()                                 # (printed: worn as the game's own)
    n = np.asarray(Image.fromarray((r.random((256, 40)) * 255).astype(np.uint8), "L").resize((256, 256), Image.BICUBIC), float)
    g[..., 3] = (g[..., 3] * np.where(n > 205, .72, 1.0)).astype(np.uint8)
    im.alpha_composite(Image.fromarray(g, "RGBA"))
    return im


def back(kind, read=None):
    """A card's back: the game's own Showdown card's."""
    from PIL import Image, ImageDraw
    im = _game_card(read, CARD_FROM[kind][1])
    if im is not None:
        return im
    im = _paper(256, 256, 3)
    d = ImageDraw.Draw(im)
    d.rectangle((14, 14, 241, 241), outline=(164, 30, 24, 255), width=8)
    for a in range(-256, 512, 26):
        d.line((a, 22, a + 212, 234), fill=(164, 30, 24, 255), width=3), d.line((a + 212, 22, a, 234), fill=(164, 30, 24, 255), width=3)
    d.rectangle((0, 0, 255, 13), fill=(246, 234, 206, 255)), d.rectangle((0, 242, 255, 255), fill=(246, 234, 206, 255))
    return im


def own_card(path):
    """A picture of the user's own as a card's: (picture, its shape: width over height)."""
    import numpy as np
    from PIL import Image
    with Image.open(path) as f:
        im = f.convert("RGBA")
    p = np.asarray(im).copy()
    see = p[..., 3] < 8
    if see.any() and not see.all():                             # (see-through parts: the colour beside them, not black)
        p[see, :3] = np.median(p[~see][:, :3], 0).astype(np.uint8)
    return Image.fromarray(p, "RGBA"), min(4.0, max(0.25, im.width / float(im.height or 1)))


def icon(front, shape=CARD_W / CARD_H):
    """The HUD's little card (hud_card_<kind>.tex, 64 x 64): the card's front, its corners round."""
    import numpy as np
    from PIL import Image, ImageDraw
    k, hi = 4, 62
    w, h = (hi, int(round(hi / shape))) if shape > 1 else (int(round(hi * shape)), hi)
    m = Image.new("L", (w * k, h * k), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, w * k - 1, h * k - 1), 6 * k, fill=255)
    p = np.asarray(front.convert("RGBA").resize((w, h), Image.LANCZOS)).copy()
    p[..., 3] = np.minimum(p[..., 3], np.asarray(m.resize((w, h), Image.LANCZOS)))
    im = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    im.paste(Image.fromarray(p, "RGBA"), ((64 - w) // 2, (64 - h) // 2))
    return im


# ---------------------------------------------------------------- the models
def _write(tris, names, bright=1.0):
    """tris: [(material, points 3x3, normals 3x3, uvs 3x2)], names: each material's picture -> .xmod bytes."""
    from .modeladd import _lib
    builder, mod = _lib()[:2]
    one = (bright, bright, bright, 1.0)
    mats = [mod.Material(name="sv%d" % i, illum=1, ambient=one, diffuse=one, specular=(0.0, 0.0, 0.0, 1.0), textures=[n], params=[], packets=[])
            for i, n in enumerate(names)]
    f = lambda a: tuple(float(v) for v in a)                    # noqa: E731
    return mod.write(builder.build([builder.Triangle(m, tuple(builder.Corner(f(p[i]), f(n[i]), uv1=f(u[i])) for i in range(3)))
                                    for m, p, n, u in tris], mats))


def _quad(m, a, b, c, d, uv, n):
    P, U, N = (a, b, c, d), uv, (n,) * 4
    return [(m, [P[i] for i in t], [N[i] for i in t], [U[i] for i in t]) for t in ((0, 1, 2), (0, 2, 3))]


def card_model(kind, back_name, size=1.0, shape=CARD_W / CARD_H):
    """The card standing up as Showdown's stands (as wide and as high: swat.pow), its middle at 0, its front +z. shape: a
    picture of the user's own keeps its width to height, no wider and no higher than the game's card."""
    w = min(CARD_W, CARD_H * shape)
    x, y, z = w * size / 2, w / shape * size / 2, 0.004
    t = _quad(0, (-x, -y, z), (x, -y, z), (x, y, z), (-x, y, z), ((0, 1), (1, 1), (1, 0), (0, 0)), (0, 0, 1))
    t += _quad(1, (x, -y, -z), (-x, -y, -z), (-x, y, -z), (x, y, -z), ((0, 1), (1, 1), (1, 0), (0, 0)), (0, 0, -1))
    return _write(t, ["sv_card_" + kind, back_name])


def _rod(m, a, b, r0, r1, n=8, caps=True, v=1.0):
    """A round rod from a to b, r0 thick there, r1 here."""
    import numpy as np
    a, b = np.array(a, float), np.array(b, float)
    w = (b - a) / np.linalg.norm(b - a)
    u = np.cross(w, (0, 0, 1.0) if abs(w[2]) < .9 else (1.0, 0, 0))
    u /= np.linalg.norm(u)
    s = np.cross(w, u)
    out = []
    q = [(u * math.cos(2 * math.pi * i / n) + s * math.sin(2 * math.pi * i / n)) for i in range(n + 1)]
    for i in range(n):
        A, B, C, D = a + q[i] * r0, a + q[i + 1] * r0, b + q[i + 1] * r1, b + q[i] * r1
        t0, t1 = i / n, (i + 1) / n
        out += [(m, [A, B, C], [q[i], q[i + 1], q[i + 1]], [(t0, 0), (t1, 0), (t1, v)]), (m, [A, C, D], [q[i], q[i + 1], q[i]], [(t0, 0), (t1, v), (t0, v)])]
        if caps:
            out += [(m, [a, B, A], [-w] * 3, [(.5, .5), (.6, .5), (.5, .6)]), (m, [b, D, C], [w] * 3, [(.5, .5), (.6, .5), (.5, .6)])]
    return out


def tripod():
    """The gun's stand, its foot at 0: three legs, a post, a turntable, the yoke's two arms under the gun."""
    t = _rod(0, (0, .52, 0), (0, .90, 0), .055, .055) + _rod(0, (0, .86, 0), (0, .905, 0), .17, .17, 14)
    for k in range(3):
        a = 2 * math.pi * k / 3 + math.pi                       # (one leg behind, two in front under the barrels)
        x, z = math.sin(a), -math.cos(a)
        t += _rod(0, (x * .03, .84, z * .03), (x * .58, .03, z * .58), .036, .028) + _rod(0, (x * .58, 0, z * .58), (x * .58, .035, z * .58), .07, .055)
        t += _rod(0, (0, .56, 0), (x * .33, .40, z * .33), .017, .017, 6)
    return _write(t, ["sv_iron"])


def gun_files(read):
    """{sv_trap_gun.xmod, sv_trap_barrel.xmod} out of the game's own gatling, its turning point at 0, looking down -z."""
    from .modeladd import _lib
    builder, mod = _lib()[:2]
    out = {}
    for stem, parts in zip(("sv_trap_gun", "sv_trap_barrel"), GUN):
        tris, names = [], []
        for p in parts:
            raw = read("SWAT.DAT", p + ".xmod") or read("SWAT.DAT", p + ".mod")
            if not raw:
                raise ValueError("the game's own %s was not found" % p)
            got, mats = builder.triangles_of(mod.read(raw))
            for t in got:
                n = next((x for x in mats[t.material].textures or [] if x), "sv_iron")
                if n not in names:
                    names.append(n)
                tris.append((names.index(n), [(c.position[0] * GUN_SCALE, (c.position[1] - GUN_AXIS) * GUN_SCALE, c.position[2] * GUN_SCALE - GUN_AHEAD)
                                              for c in t.corners], [c.normal for c in t.corners], [c.uv1 or (0, 0) for c in t.corners]))
        out[stem + ".xmod"] = _write(tris, names)
    return out


# ---------------------------------------------------------------- the mystery box's light, and its teddy bear
# (2026-12-28, the user: "The lightning effect is too much on mystery box. I want something more subtle like Black ops does")
BEAM_HIGH = 200.0


FOGS, ZAPS = 2, 5                                               # (the game's kFogs, kZaps)


def _alpha_tex(a, colour, most):
    """a: rows x columns of 0..1 -> a loose .tex of one colour, its palette 256 steps of alpha (so soft edges stay smooth)."""
    import struct
    import numpy as np
    n = (255 * a).round().clip(0, 255).astype(np.uint8)
    pal = b"".join(bytes(tuple(colour) + (int(round(i * most)),)) for i in range(256))   # (B G R A)
    return struct.pack("<7H", n.shape[1], n.shape[0], 14, 1, 1, 0, 0) + pal + n.tobytes()


def _cloud(r, h, w, stretch=1.0):
    """Soft cloudy noise, 0..1, the same at its left and right edge."""
    import numpy as np
    out = np.zeros((h, w))
    y, x = np.mgrid[0:h, 0:w]
    for k, amp in ((3, 1.0), (6, .6), (12, .34), (24, .18)):
        rows, cols = max(2, int(round(k * h / w / stretch))) + 1, k
        g = r.random((rows, cols))
        fy, fx = y / h * (rows - 1), x / w * cols
        iy, ix = fy.astype(int), fx.astype(int)
        ty, tx = fy - iy, fx - ix
        ty, tx = ty * ty * (3 - 2 * ty), tx * tx * (3 - 2 * tx)
        q = lambda b, a: g[np.minimum(b, rows - 1), a % cols]    # noqa: E731
        out += amp * ((q(iy, ix) * (1 - tx) + q(iy, ix + 1) * tx) * (1 - ty) + (q(iy + 1, ix) * (1 - tx) + q(iy + 1, ix + 1) * tx) * ty)
    return (out - out.min()) / (out.max() - out.min())


def beam_tex():
    """The fog of the light over the box (2026-12-28, the user: "I'd like the beam to be a fog with occasional subtle lightning
    streaks"; "Make the fog extend all the way up in the sky"): pale blue mist, thinning out to the sides, as thick far up as near the box
    but for its last stretch overhead (two of it, 256 x 256, the first row its top end)."""
    import numpy as np
    x = np.abs(np.linspace(-1, 1, 128))[None, :]
    up = np.linspace(1, 0, 256)[:, None]
    side = np.clip(1 - x ** 2, 0, 1) ** 1.6                     # (no hard edge anywhere)
    c = .6 * np.exp(-(x / .2) ** 2)                             # (the middle is the same column in both ways round: near even)
    two = []
    for seed in (5, 17):                                        # (two different clouds side by side, a strip shows one)
        n = _cloud(np.random.default_rng(seed), 256, 128, .4)   # (flat clouds: the picture is drawn out upward on the model)
        n = n * (1 - c) + .55 * c
        a = side * np.clip(.5 + 1.5 * (n - .5), .06, 1) * (.62 + .38 * (1 - up) ** 2) * np.clip((1 - up) / .16, 0, 1) * np.clip(up / .05, .35, 1)
        a[:, 0] = a[:, -1] = 0
        a[0] = 0
        two.append(a)
    a = np.concatenate(two, 1)
    return _alpha_tex(a, (255, 226, 200), .40)


def beam_height(f):
    """How high up a share of the picture is: most of it is spent near the ground, where it is seen."""
    return BEAM_HIGH * f ** 2.2


def beam_model(k=0):
    """One layer of the fog: crossed strips from the ground up into the sky. The game turns the layers against each other, so the
    mist drifts."""
    t = []
    n = 3 + k
    lo, hi = (.75, 2.6) if k == 0 else (1.05, 3.4)              # (half as wide as this, at the ground and at the top)
    for i in range(n):
        a = math.pi * i / n
        d, nn = (math.cos(a), math.sin(a)), (-math.sin(a), 0.0, math.cos(a))
        steps = [j / 12 for j in range(13)]
        for f0, f1 in zip(steps, steps[1:]):
            y0, y1 = beam_height(f0), beam_height(f1)
            w0, w1 = lo + (hi - lo) * f0, lo + (hi - lo) * f1
            q = [(-d[0] * w0, y0, -d[1] * w0), (d[0] * w0, y0, d[1] * w0), (d[0] * w1, y1, d[1] * w1), (-d[0] * w1, y1, -d[1] * w1)]
            u0, u1 = ((.002, .498), (.998, .502), (.498, .002), (.502, .998))[(i + 2 * k) % 4]   # (which cloud, which way round)
            uv = ((u0, 1 - f0), (u1, 1 - f0), (u1, 1 - f1), (u0, 1 - f1))
            t += _quad(0, *q, uv, nn) + _quad(0, q[1], q[0], q[3], q[2], (uv[1], uv[0], uv[3], uv[2]), tuple(-v for v in nn))
    return _write(t, ["sv_bolt"], 3.0)                          # (3: seen at night too)


def zap_tex():
    """Three thin electric arcs side by side, each a jagged line with a faint glow and a little branch (128 x 256); they begin and
    end in the middle, so one goes on into the next up the light."""
    import numpy as np
    r, out = np.random.default_rng(23), np.zeros((256, 128))
    yy, xx = np.mgrid[0:256, 0:40]

    def line(pts, k):
        best = np.full((256, 40), 1e9)
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            dx, dy = x1 - x0, y1 - y0
            f = np.clip(((xx - x0) * dx + (yy - y0) * dy) / (dx * dx + dy * dy + 1e-9), 0, 1)
            best = np.minimum(best, np.hypot(xx - x0 - f * dx, yy - y0 - f * dy))
        return k * (np.exp(-(best / .85) ** 2) + .20 * np.exp(-(best / 4.0) ** 2))
    for z in range(3):
        ys = np.sort(np.concatenate([[0, 255], r.uniform(8, 247, 13)]))
        xs = np.clip(20 + np.cumsum(r.normal(0, 3.2, len(ys))), 8, 32)
        xs += np.linspace(20 - xs[0], 20 - xs[-1], len(ys))
        p = list(zip(np.clip(xs, 6, 34), ys))
        a = line(p, 1.0)
        j = int(r.integers(4, 9))
        bx, by = p[j]
        s = 1 if r.random() < .5 else -1
        a = np.maximum(a, line([(bx, by), (bx + s * 4, by + 13), (bx + s * 5, by + 24), (np.clip(bx + s * 11, 4, 36), by + 40)], .55))
        edge = np.clip(np.minimum(xx, 39 - xx) / 3.0, 0, 1)
        out[:, 1 + z * 42:41 + z * 42] = np.clip(a * edge, 0, 1)
    return _alpha_tex(out, (255, 236, 206), .66)


def zap_model(k):
    """One arc: from the box up through the whole light, winding about its middle (2026-12-28, the user: "Make the lightning effect
    from the mystery box, look more like Black Ops box Lightning"; "Make the fog extend all the way up in the sky and the subtle
    lightning too"). Pieces of the picture end to end, each longer and wider than the one under it; crossed strips, seen from
    any side."""
    import numpy as np
    r = np.random.default_rng(70 + k)
    ys, y, step = [.35], .35, 3.2
    while ys[-1] < BEAM_HIGH * .8:
        y += step
        ys.append(y)
        step *= 1.22
    a, way, pts = r.random() * 6.28, 1 if k % 2 else -1, []
    for i, y in enumerate(ys):                                  # (round the middle, never far out of the fog)
        a += way * r.uniform(.9, 1.9)
        q = 0.0 if not i else min(.16 + .012 * y, 1.3) * r.uniform(.5, 1.1)
        pts.append(np.array((math.cos(a) * q, y, math.sin(a) * q)))
    t = []
    for i, (p, q) in enumerate(zip(pts, pts[1:])):
        c, w = int(r.integers(3)), .20 + .045 * (q[1] - p[1])
        u0, u1 = (1 + c * 42) / 128, (41 + c * 42) / 128
        if r.random() < .5:
            u0, u1 = u1, u0
        v0, v1 = (1, 0) if r.random() < .5 else (0, 1)
        for b in (0.0, math.pi / 2):
            d, n = np.array((math.cos(b), 0, math.sin(b))), (-math.sin(b), 0.0, math.cos(b))
            z = [p - d * w, p + d * w, q + d * w, q - d * w]
            uv = ((u0, v0), (u1, v0), (u1, v1), (u0, v1))
            t += _quad(0, *z, uv, n) + _quad(0, z[1], z[0], z[3], z[2], (uv[1], uv[0], uv[3], uv[2]), tuple(-v for v in n))
    return _write(t, ["sv_zap"], 3.0)


BEAR = {"fur": (112, 68, 34), "pale": (198, 158, 108), "dark": (22, 16, 14), "bow": (168, 24, 22)}


def bear_picture():
    """The bear's stuff: four swatches, 2 by 2 -- brown plush, pale plush, black glass, a red ribbon."""
    import numpy as np
    from PIL import Image, ImageFilter
    r, out = np.random.default_rng(11), np.zeros((128, 128, 4), np.uint8)
    for i, c in enumerate(BEAR.values()):
        n = np.asarray(Image.fromarray((r.random((64, 64)) * 255).astype(np.uint8), "L").filter(ImageFilter.GaussianBlur(.8)), float) / 255 - .5
        k = 1 + n * ((1.3, 1.0, .3, .35)[i])
        y, x = (i // 2) * 64, (i % 2) * 64
        out[y:y + 64, x:x + 64, :3] = (np.array(c, float) * k[..., None]).clip(0, 255)
    out[..., 3] = 255
    return out


def bear_model():
    """A teddy bear sitting, its seat at 0, half a metre high, its face +z (2026-12-28, the user: "when a box moves it should show
    a teddy bear and give back your money without giving a weapon")."""
    import numpy as np
    t, at = [], {k: (.02 + .5 * (i % 2), .02 + .5 * (i // 2)) for i, k in enumerate(BEAR)}

    def ball(c, r, stuff, turn=(0, 0, 0), n=12, m=8):
        R = np.eye(3)
        for ax, a in enumerate(turn):
            a = math.radians(a)
            u, v = (ax + 1) % 3, (ax + 2) % 3
            q = np.eye(3)
            q[u, u] = q[v, v] = math.cos(a)
            q[u, v], q[v, u] = -math.sin(a), math.sin(a)
            R = q @ R
        c, r, (U, V) = np.array(c, float), np.array(r, float), at[stuff]
        P = lambda i, j: np.array([math.sin(math.pi * j / m) * math.cos(2 * math.pi * i / n), math.cos(math.pi * j / m),    # noqa: E731
                                   math.sin(math.pi * j / m) * math.sin(2 * math.pi * i / n)])
        f = lambda i, j: (c + R @ (P(i, j) * r), R @ (P(i, j) / r) / np.linalg.norm(P(i, j) / r), (U + .46 * abs(2 * i / n - 1), V + .46 * j / m))   # noqa: E731
        for i in range(n):
            for j in range(m):
                A, B, C, D = f(i, j), f(i + 1, j), f(i + 1, j + 1), f(i, j + 1)
                for tri in ((A, B, C), (A, C, D)) if 0 < j < m - 1 else ((A, B, C),) if j else ((A, C, D),):
                    t.append((0, [q[0] for q in tri], [q[1] for q in tri], [q[2] for q in tri]))
    ball((0, .15, 0), (.115, .15, .10), "fur", n=16, m=10)                                  # body, belly
    ball((0, .145, .035), (.082, .108, .078), "pale", n=14)
    ball((0, .365, .01), (.112, .102, .098), "fur", n=16, m=10)                             # head, muzzle, nose, eyes
    ball((0, .338, .092), (.05, .038, .036), "pale")
    ball((0, .354, .126), (.017, .012, .010), "dark", n=10, m=6)
    for s in (-1, 1):
        ball((s * .040, .388, .094), (.0125, .0135, .008), "dark", n=10, m=6)
        ball((s * .086, .452, -.002), (.043, .043, .020), "fur")                            # ears, their insides
        ball((s * .086, .451, .012), (.028, .028, .012), "pale", n=10, m=6)
        ball((s * .125, .205, .035), (.036, .088, .036), "fur", (-38, 0, s * 38))           # arms, paws
        ball((s * .158, .150, .088), (.034, .032, .030), "pale", n=10, m=6)
        ball((s * .078, .050, .105), (.050, .048, .115), "fur", (0, s * 16, 0))             # legs, soles
        ball((s * .107, .054, .208), (.042, .044, .018), "pale", (0, s * 16, 0), n=12, m=6)
        ball((s * .036, .262, .092), (.036, .022, .012), "bow", (0, 0, s * 16), n=10, m=6)  # its bow tie
    ball((0, .262, .096), (.013, .014, .014), "bow", n=10, m=6)
    return _write(t, ["sv_bear"], 1.15)


def files(read=None, own=None, notes=None, cards=True, trap=True, bolt=True, bear=True, pictures=None, size=1.0, box=False):
    """{file: bytes} for SWAT.DAT: the cards (models, pictures, HUD pictures), the trap, the mystery box, its light and its bear.
    own: survival.perk_models(); pictures: survival.card_pictures() -- the user's own fronts and back; size: 1 = Showdown's."""
    import numpy as np
    from . import shield_models as SH
    from .survival import _PERK_TEX_HEAD, _icon_pixels, _loose_tex
    out, pictures = {}, dict(pictures or {})
    if cards:
        def mine(k):
            if pictures.get(k):
                try:
                    return own_card(pictures[k])
                except Exception as ex:                         # noqa: BLE001
                    if notes is not None:
                        notes.append("The %s picture was not used: %s" % (k.replace("_", " "), ex))
            return None
        rear = mine("card_back")
        for k in CARDS:
            front = mine("card_" + k)
            pic, shape = front or (face(k, read), CARD_W / CARD_H)
            name = "sv_card_back" + ("" if rear else {"_g": "_g", "_y": "_y", "_b": "_b"}.get(CARD_FROM[k][1][-2:], ""))
            if name + ".tex" not in out:
                out[name + ".tex"] = SH._own_tex(np.asarray(rear[0] if rear else back(k, read)))
            out["sv_card_%s.tex" % k] = SH._own_tex(np.asarray(pic))
            out["hud_card_%s.tex" % k] = _loose_tex(_PERK_TEX_HEAD + bytes(1024 + 64 * 64), _icon_pixels(icon(pic, shape)))
            out["sv_card_%s.xmod" % k] = card_model(k, name, size, shape)
    if trap:
        out["sv_iron.tex"] = SH.built_in("sv_iron.tex")
        out["sv_trap.xmod"] = tripod()
        try:
            out.update(gun_files(read or (lambda a, n: None)))
        except Exception as ex:                                 # noqa: BLE001  (no gatling in the files: plain barrels)
            if notes is not None:
                notes.append("The trap's gun is a plain one: %s" % ex)
            out["sv_trap_gun.xmod"] = _write(_rod(0, (0, 0, -.1), (0, 0, .7), .13, .13, 12), ["sv_iron"])
            out["sv_trap_barrel.xmod"] = _write([t for i in range(6) for t in _rod(0, (.07 * math.cos(i * math.pi / 3), .07 * math.sin(i * math.pi / 3), -.6),
                                                 (.07 * math.cos(i * math.pi / 3), .07 * math.sin(i * math.pi / 3), -.1), .022, .022, 6)], ["sv_iron"])
    if bolt:
        out["sv_bolt.tex"] = beam_tex()
        for k in range(FOGS):
            out["sv_bolt_%d.xmod" % k] = beam_model(k)
        out["sv_zap.tex"] = zap_tex()
        for k in range(ZAPS):
            out["sv_zap_%d.xmod" % k] = zap_model(k)
    if bear:
        out["sv_bear.tex"] = SH._own_tex(bear_picture())
        out["sv_bear.xmod"] = bear_model()
    if box:
        from . import box_models
        out.update(box_models.files())
        if (own or {}).get("box") and not own.get("box_lid"):   # (a whole box of the user's own: the built-in lid is not put on it)
            out["sv_box_lid.xmod"] = _write(_rod(0, (0, -.02, .3), (0, -.021, .3), .001, .001, 3), ["sv_box_wood"])
    SH.put_own(out, [k for k in SH.OWN if (cards and k.startswith("card_")) or (trap and k.startswith("trap")) or (box and k.startswith("box"))],
               read, own, notes)
    return out
