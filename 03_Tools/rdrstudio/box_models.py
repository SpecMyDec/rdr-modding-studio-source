"""The mystery box's looks (2026-12-28, the user: "Add mystery box models for all boxes, have a different model for when the box isn't
in that location"): a chest with its lid where the box is, the broken-up empty crate everywhere it is not. The game draws them
(survival_power.inl BoxesDraw), so a box that moves changes both places at once; the level keeps only the box's collision."""
import math

BODY, LID, OFF = "sv_box", "sv_box_lid", "sv_box_off"
W, H, D = 1.30, .62, .64                                        # (the level's own box: 1.3 x 0.66 x 0.6, its front +z)
HINGE = (0.0, H, -D / 2)                                        # (the game's kBoxHinge: the lid's own 0)
WOOD, METAL, MARK, OLD = 0, 1, 2, 3
PICTURES = ["sv_box_wood", "sv_box_metal", "sv_box_mark", "sv_box_old"]


def _planks(seed, base, w=256, h=128, rows=4, worn=0.0):
    """Boards lying across: grain, knots, dark seams, nails."""
    import numpy as np
    r = np.random.default_rng(seed)
    y, x = np.mgrid[0:h, 0:w]
    out = np.zeros((h, w, 4), np.uint8)
    out[..., 3] = 255
    rh = h // rows
    for k in range(rows):
        tone, ph, f = .82 + .3 * r.random(), r.random() * 9, .5 + .5 * r.random()
        yy = (y - k * rh)[k * rh:(k + 1) * rh]
        xx = x[k * rh:(k + 1) * rh]
        kx, ky = r.uniform(20, w - 20), r.uniform(6, rh - 6)
        d = np.hypot((xx - kx) / 3.2, yy - ky)
        g = np.sin(yy * 1.5 * f + 2.2 * np.sin(xx / 47.0 + ph) + 5 * np.exp(-(d / 7) ** 2) + ph)
        fine = r.random((1, w)).repeat(rh, 0) * .10 + r.random((rh, w)) * .10
        v = tone * (.86 + .11 * g + fine - .10) * (1 - .45 * np.exp(-(d / 2.6) ** 2))
        v *= np.clip(np.minimum(yy, rh - 1 - yy) / 2.0, .22, 1)   # (the seams)
        if worn:
            v *= 1 - worn * (r.random((rh, w)) ** 6)
        c = np.array(base, float)[None, None] * v[..., None]
        out[k * rh:(k + 1) * rh, :, :3] = c.clip(0, 255)
        for nx in (7, w - 8):
            for ny in (rh // 4, 3 * rh // 4):
                m = np.hypot(xx - nx, yy - ny) < 1.9
                out[k * rh:(k + 1) * rh][m, :3] = (52, 50, 50)
    return out


def _metal():
    import numpy as np
    from PIL import Image, ImageFilter
    r = np.random.default_rng(4)
    n = np.asarray(Image.fromarray((r.random((64, 64)) * 255).astype(np.uint8), "L").filter(ImageFilter.GaussianBlur(1.3)), float) / 255 - .5
    y = np.arange(64)[:, None]
    v = (1 + 1.5 * n) * np.clip(.62 + .6 * np.sin(np.pi * (y + .5) / 64), .5, 1.2)
    out = np.zeros((64, 64, 4), np.uint8)
    out[..., :3] = (np.array((196, 146, 58), float) * v[..., None]).clip(0, 255)
    out[..., 3] = 255
    return out


def _mark():
    """The glowing question mark, on see-through."""
    import numpy as np
    from PIL import Image, ImageDraw, ImageFilter
    im = Image.new("L", (256, 256), 0)
    g = ImageDraw.Draw(im)
    # a fat serif question mark drawn as strokes: hook, stem, dot
    pts = []
    for i in range(41):
        a = math.radians(200 + 250 * i / 40)
        pts.append((128 + 54 * math.cos(a), 88 + 48 * math.sin(a)))
    pts += [(141, 143), (130, 158), (127, 182)]
    for i, (x, y) in enumerate(pts):
        w = 13 + 7 * math.sin(math.pi * min(1, i / 40))
        g.ellipse((x - w, y - w, x + w, y + w), fill=255)
    for p, q in zip(pts, pts[1:]):
        g.line((p, q), fill=255, width=24)
    g.ellipse((pts[0][0] - 19, pts[0][1] - 12, pts[0][0] + 19, pts[0][1] + 26), fill=255)
    g.ellipse((109, 199, 147, 237), fill=255)
    core = np.asarray(im.filter(ImageFilter.GaussianBlur(1.2)), float) / 255
    halo = np.asarray(im.filter(ImageFilter.GaussianBlur(13)), float) / 255
    out = np.zeros((256, 256, 4), np.uint8)
    k = core[..., None]
    out[..., :3] = (np.array((255, 250, 205)) * k + np.array((255, 190, 60)) * (1 - k)).clip(0, 255)
    out[..., 3] = (np.maximum(core, .75 * np.clip(halo * 1.5, 0, 1)) * 255).clip(0, 255)
    return out


def _slab(t, m, c, s, turn=(0, 0, 0), uv=None, tile=1.3):
    """A plank or bar: its middle, size and turns (x, y, z degrees). The picture runs along its longest side."""
    import numpy as np
    R = np.eye(3)
    for ax, a in enumerate(turn):
        a = math.radians(a)
        u, v = (ax + 1) % 3, (ax + 2) % 3
        q = np.eye(3)
        q[u, u] = q[v, v] = math.cos(a)
        q[u, v], q[v, u] = -math.sin(a), math.sin(a)
        R = q @ R
    c, s = np.array(c, float), np.array(s, float)
    r0 = (abs(c[0] * 7.3 + c[1] * 3.1 + c[2] * 5.7)) % 1.0        # (each its own piece of the picture)
    for ax in range(3):
        u, v = (ax + 1) % 3, (ax + 2) % 3
        if s[u] < s[v]:
            u, v = v, u
        for sg in (1, -1):
            n = np.zeros(3); n[ax] = sg
            P = []
            for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                p = np.zeros(3); p[ax] = sg * s[ax] / 2; p[u] = a * s[u] / 2; p[v] = b * s[v] / 2
                P.append(p)
            if uv == "rows":                                     # (a wall of boards: the whole picture's height on it)
                q = [(r0 + (p[u] / s[u] + .5) * s[u] / tile, .5 - p[v] / s[v] if s[v] > .2 else .1 + p[v]) for p in P]
            else:                                                # (one board: a quarter of the picture)
                q = [(r0 + (p[u] / s[u] + .5) * s[u] / tile, (int(r0 * 4) + .5 - .46 * p[v] / (s[v] / 2)) / 4) for p in P]
            f = np.cross(P[1] - P[0], P[2] - P[0])
            o = (0, 1, 2, 0, 2, 3) if f @ n > 0 else (0, 2, 1, 0, 3, 2)
            wp, wn = [c + R @ p for p in P], R @ n
            for i in (0, 3):
                t.append((m, [wp[j] for j in o[i:i + 3]], [wn] * 3, [q[j] for j in o[i:i + 3]]))


def _sign(t, c, size, n, up=(0, 1, 0)):
    """A question mark lying on a face: its middle, size, the way it faces."""
    import numpy as np
    c, n, up = (np.array(v, float) for v in (c, n, up))
    r = np.cross(up, n)
    q = [c - r * size / 2 - up * size / 2, c + r * size / 2 - up * size / 2, c + r * size / 2 + up * size / 2, c - r * size / 2 + up * size / 2]
    uv = ((0, 1), (1, 1), (1, 0), (0, 0))
    t.extend((MARK, [q[i] for i in o], [n] * 3, [uv[i] for i in o]) for o in ((0, 1, 2), (0, 2, 3)))


def _shell(t, m, skip=()):
    k = .045
    _slab(t, m, (0, .035, 0), (W - .03, .05, D - .03), uv="rows")
    for name, c, s in (("front", (0, H / 2, D / 2 - k / 2), (W, H, k)), ("back", (0, H / 2, -D / 2 + k / 2), (W, H, k)),
                       ("left", (-W / 2 + k / 2, H / 2, 0), (k, H, D - 2 * k)), ("right", (W / 2 - k / 2, H / 2, 0), (k, H, D - 2 * k))):
        if name not in skip:
            _slab(t, m, c, s, uv="rows")


def body():
    t = []
    _shell(t, WOOD)
    b, o = .055, .012
    for x in (-1, 1):                                            # brass: corner posts, two bands, feet
        for z in (-1, 1):
            _slab(t, METAL, (x * (W / 2 - b / 2 + o), H / 2, z * (D / 2 - b / 2 + o)), (b, H + .01, b), tile=.4)
            _slab(t, METAL, (x * (W / 2 - .06), .0, z * (D / 2 - .06)), (.11, .05, .11), tile=.4)
        for y in (.05, H - .03):
            _slab(t, METAL, (x * (W / 2 + o / 2), y, 0), (.02, .05, D), tile=.4)
    for z in (-1, 1):
        for y in (.05, H - .03):
            _slab(t, METAL, (0, y, z * (D / 2 + o / 2)), (W, .05, .02), tile=.4)
    _slab(t, METAL, (0, H - .10, D / 2 + .012), (.13, .15, .03), tile=.4)   # the lock's plate
    for x in (-.36, .36):
        _sign(t, (x, H / 2, D / 2 + .012), .47, (0, 0, 1))
        _sign(t, (x, H / 2, -D / 2 - .012), .47, (0, 0, -1))
        _sign(t, (math.copysign(W / 2 + .012, x), H / 2, 0), .46, (math.copysign(1, x), 0, 0))
    return t


def lid():
    """Its hinge at 0, shut: forward over the box (+z)."""
    t, h, b = [], .09, .05
    _slab(t, WOOD, (0, h / 2 + .005, D / 2), (W, h, D), uv="rows")
    for x in (-W / 2 + b / 2 - .008, -.0, W / 2 - b / 2 + .008):
        if x:
            _slab(t, METAL, (x, h / 2 + .005, D / 2), (b, h + .024, D + .03), tile=.4)
    for z in (-.004, D + .004):
        _slab(t, METAL, (0, h / 2 + .005, z), (W + .01, h + .02, .022), tile=.4)
    for x in (-.32, .32):
        _sign(t, (x, h + .012, D / 2), .46, (0, 1, 0), (0, 0, -1))
    _slab(t, METAL, (0, .0, D + .016), (.09, .13, .022), tile=.4)
    return t


def off():
    """Where the box is not: the same crate gone to pieces -- grey boards, the front stove in, the lid lying against it."""
    t = []
    _shell(t, OLD, ("front", "right"))
    k = .035
    for y, w, x, a in ((.09, 1.24, 0, 0), (.30, .62, -.31, 0)):   # what is left of the front, of the right end
        _slab(t, OLD, (x, y, D / 2 - k / 2), (w, .145, k), (0, 0, a))
    _slab(t, OLD, (.22, .235, D / 2 + .05), (.74, .14, k), (0, -9, -17))
    _slab(t, OLD, (W / 2 - k / 2, .09, 0), (k, .145, D - .06))
    _slab(t, OLD, (W / 2 + .02, .27, -.02), (k, .14, D - .05), (24, 0, 0))
    for z in (-1, 1):
        _slab(t, OLD, (W / 2 - .045, .22 if z > 0 else H / 2, z * (D / 2 - .06)), (.06, .42 if z > 0 else H, .06))
    _slab(t, OLD, (-W / 2 + .045, H / 2, D / 2 - .07), (.06, H, .06))
    # the lid's boards leaning on the front, slid down; two loose ones on the ground
    for i, (x, w) in enumerate(((-.42, .15), (-.25, .15), (-.08, .14))):
        _slab(t, OLD, (x + .02 * i, .235 - .02 * i, D / 2 + .20), (w, .68, .03), (-33 - 2 * i, 0, 3 * i - 2))
    _slab(t, OLD, (-.25, .33, D / 2 + .17), (.58, .07, .03), (-33, 0, 2))
    _slab(t, OLD, (.40, .025, D / 2 + .34), (.80, .035, .14), (0, 28, 0))
    _slab(t, OLD, (.16, .05, D / 2 + .30), (.55, .03, .12), (0, -52, 5))
    _slab(t, OLD, (W / 2 + .26, .02, .12), (.62, .03, .13), (0, 74, 0))
    _slab(t, OLD, (.05, .09, -.03), (.95, .03, .13), (0, 24, 3))
    return t


def _one(tris, pictures, bright):
    """Only the pictures it uses, numbered again."""
    from .power_models import _write
    used = sorted({q[0] for q in tris})
    return _write([(used.index(q[0]),) + tuple(q[1:]) for q in tris], [pictures[i] for i in used], bright)


def files():
    from . import shield_models as SH
    return {"sv_box_wood.tex": SH._own_tex(_planks(3, (150, 98, 58))), "sv_box_metal.tex": SH._own_tex(_metal()),
            "sv_box_mark.tex": SH._own_tex(_mark()), "sv_box_old.tex": SH._own_tex(_planks(8, (128, 116, 102), worn=.7)),
            BODY + ".xmod": _one(body(), PICTURES, 1.25), LID + ".xmod": _one(lid(), PICTURES, 1.25), OFF + ".xmod": _one(off(), PICTURES, 1.0)}
