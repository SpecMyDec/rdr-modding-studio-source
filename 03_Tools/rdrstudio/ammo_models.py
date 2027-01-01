"""The Ammomatic (2026-12-29, the user, of the boss's body by the ending: "make it that he's lying on a perk machine that becomes available
once he's spawned in and stays available after beating him ... called, Ammomatic"): a vending machine for cartridges knocked over on its
back, its front up, Pig Josh's body lying on it. Its sign is dark till he gets up. The game draws it (survival_boss.inl AmmoDraw) at the
boss's place, lying the way he does; what it is as wide, high and long as is the game's too (kAmmoSize)."""
from .box_models import _metal, _one, _slab

OFF, ON = "sv_ammomatic", "sv_ammomatic_on"
W, H, L = 1.00, .60, 2.00                                       # across him, up from the ground, along him
PAINT, BRASS, SIGN, SHELLS, DARK = 0, 1, 2, 3, 4


def _font(size):
    from PIL import ImageFont
    for n in ("georgiab.ttf", "timesbd.ttf", "arialbd.ttf", "DejaVuSerif-Bold.ttf"):
        try:
            return ImageFont.truetype(n, size)
        except OSError:
            pass
    return ImageFont.load_default()


def _paint():
    """Dark red enamel, chipped to the iron and rusty at the edges."""
    import numpy as np
    from PIL import Image, ImageFilter
    r = np.random.default_rng(21)
    def cloud(k, blur):
        a = np.asarray(Image.fromarray((r.random((k, k)) * 255).astype(np.uint8), "L").resize((256, 256), Image.BICUBIC).filter(ImageFilter.GaussianBlur(blur)), float) / 255
        return (a - a.min()) / (a.max() - a.min())
    big, small = cloud(9, 3), cloud(70, .6)
    out = np.zeros((256, 256, 4), np.uint8)
    c = np.array((128, 30, 24), float) * (.72 + .42 * big + .12 * small)[..., None]
    rust = np.clip((small * .6 + big * .4 - .63) * 14, 0, 1)[..., None]
    c = c * (1 - rust) + np.array((74, 50, 38), float) * (.7 + .5 * small)[..., None] * rust
    out[..., :3] = c.clip(0, 255)
    out[..., 3] = 255
    return out


def _sign(lit):
    import numpy as np
    from PIL import Image, ImageDraw, ImageFilter
    im = Image.new("RGB", (512, 128), (238, 196, 92) if lit else (92, 76, 48))
    g = ImageDraw.Draw(im)
    ink = (120, 14, 8) if lit else (40, 16, 12)
    g.rectangle((6, 6, 505, 121), outline=ink, width=5)
    size = 80
    while size > 20 and g.textlength("AMMOMATIC", font=_font(size)) > 440:
        size -= 2
    g.text((256, 64), "AMMOMATIC", font=_font(size), fill=ink, anchor="mm")
    a = np.asarray(im.filter(ImageFilter.GaussianBlur(.6)), float)
    if lit:                                                     # (a lamp behind it: its middle brighter)
        y, x = np.mgrid[0:128, 0:512]
        a = a * (.86 + .34 * np.exp(-((x - 256) / 210.0) ** 2 - ((y - 64) / 60.0) ** 2))[..., None]
    out = np.zeros((128, 512, 4), np.uint8)
    out[..., :3] = a.clip(0, 255)
    out[..., 3] = 255
    return out


def _shells():
    """Two rows of rifle cartridges behind the window."""
    import numpy as np
    out = np.zeros((128, 256, 4), np.uint8)
    out[..., :3] = (22, 17, 13)
    out[..., 3] = 255
    for row in (0, 1):
        for k in range(10):
            cx = 12.8 + 25.6 * k
            for y in range(6, 58):
                half = 8.5 if y >= 28 else 6.6 if y >= 22 else 6.4 * ((y - 5) / 17.0) ** .55
                base = np.array((214, 160, 62) if y >= 22 else (176, 104, 74), float)
                if y > 53:
                    half, base = 9.6, base * .8
                xs = np.arange(int(cx - half), int(cx + half) + 1)
                shade = 1.12 - .75 * np.abs((xs - cx + 2) / (half + 1)) ** 1.6
                out[row * 64 + y, xs.clip(0, 255), :3] = (base[None] * shade[:, None]).clip(0, 255)
    return out


def _face(t, m, c, w, h, flip=False):
    """A picture lying on its front (which is up): its middle, across, along; its top towards the crown (-z)."""
    import numpy as np
    x, y, z = c
    P = [np.array(p, float) for p in ((x - w / 2, y, z + h / 2), (x + w / 2, y, z + h / 2), (x + w / 2, y, z - h / 2), (x - w / 2, y, z - h / 2))]
    uv = ((0, 1), (1, 1), (1, 0), (0, 0))
    n = np.array((0.0, 1.0, 0.0))
    for o in ((0, 1, 2), (0, 2, 3)):
        t.append((m, [P[i] for i in o], [n] * 3, [uv[i] for i in o]))


def machine():
    t = []
    top, foot = -L / 2, L / 2
    _slab(t, PAINT, (0, H / 2 - .02, .10), (W - .06, H - .05, L - .26), tile=1.0, uv="rows")      # the cabinet
    _slab(t, PAINT, (0, H / 2 - .02, top + .13), (W - .30, H - .10, .22), tile=1.0, uv="rows")    # its crown, stepped
    _slab(t, BRASS, (0, H / 2 - .02, top + .03), (W - .52, H - .20, .06), tile=.4)
    for z in (top + .25, foot - .06):                                                             # brass round it
        for x in (-1, 1):
            _slab(t, BRASS, (x * (W / 2 - .02), H / 2 - .02, z), (.03, H - .02, .06), tile=.4)
        _slab(t, BRASS, (0, H - .03, z), (W - .01, .03, .06), tile=.4)
    for x in (-1, 1):
        _slab(t, BRASS, (x * (W / 2 - .045), H - .03, .10), (.05, .035, L - .30), tile=.4)
        for y in (.09, H - .13):                                                                  # its feet, in the air
            _slab(t, DARK, (x * (W / 2 - .14), y, foot + .02), (.09, .09, .10), tile=.4)
    y = H - .018
    # the sign, the window with the cartridges in its frame, the coin plate, the drawer they fall into
    _slab(t, DARK, (0, y - .012, -.55), (.86, .03, .30), tile=.6)
    _face(t, SIGN, (0, y + .008, -.55), .82, .26)
    _slab(t, DARK, (0, y - .012, -.03), (.80, .03, .60), tile=.6)
    for z in (-.17, .11):
        _face(t, SHELLS, (0, y + .008, z), .72, .26)
    for x in (-.385, .385):
        _slab(t, BRASS, (x, y + .006, -.03), (.03, .03, .62), tile=.4)
    for z in (-.33, -.03, .27):
        _slab(t, BRASS, (0, y + .006, z), (.79, .03, .025), tile=.4)
    _slab(t, BRASS, (.27, y, .43), (.16, .03, .20), tile=.4)
    _slab(t, DARK, (.27, y + .018, .41), (.012, .006, .07), tile=.4)
    _slab(t, BRASS, (.27, y + .03, .49), (.07, .03, .03), tile=.4)
    _slab(t, DARK, (-.11, y - .008, .60), (.50, .03, .28), tile=.6)
    _slab(t, BRASS, (-.11, y + .012, .74), (.52, .04, .03), tile=.4)
    _slab(t, BRASS, (-.11, y + .012, .46), (.52, .03, .02), tile=.4)
    # cartridges spilled out of it on the ground beside it
    for k, (x, z, a) in enumerate(((.62, .52, 20), (.70, .38, 75), (.60, .22, 130), (.77, .60, 160), (-.63, .66, 40), (-.70, .48, 105), (.66, .74, 95))):
        _slab(t, BRASS, (x, .012, z), (.022, .022, .085), (0, a, 0), tile=.4)
    return t


def files():
    from . import shield_models as SH
    import numpy as np
    dark = np.zeros((16, 16, 4), np.uint8)
    dark[..., :3], dark[..., 3] = (34, 30, 28), 255
    t = machine()
    pics = lambda s: ["sv_ammo_paint", "sv_ammo_brass", s, "sv_ammo_shells", "sv_ammo_dark"]
    return {"sv_ammo_paint.tex": SH._own_tex(_paint()), "sv_ammo_brass.tex": SH._own_tex(_metal()), "sv_ammo_dark.tex": SH._own_tex(dark),
            "sv_ammo_shells.tex": SH._own_tex(_shells()), "sv_ammo_sign.tex": SH._own_tex(_sign(False)), "sv_ammo_lit.tex": SH._own_tex(_sign(True)),
            OFF + ".xmod": _one(t, pics("sv_ammo_sign"), 1.15), ON + ".xmod": _one(t, pics("sv_ammo_lit"), 1.35)}
