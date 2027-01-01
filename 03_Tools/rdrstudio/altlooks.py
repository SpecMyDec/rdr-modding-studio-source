"""Alternate looks for Showdown players 2-4 (swat.dat <code>02.tex .. <code>04.tex; per texture <code>02_<k>.tex).

NOTE (corrected 2026-11-16): the game draws the WHOLE model with <code>0N.tex (see codemods_alttex), not just its first
texture. A model with one texture uses <code>0N.tex as the game does; a model with several uses the per-texture
alternates <code>0N_<k>.tex the alttex code mod loads, k = the texture's place in the order the model's parts first use
them (`part_order`), all of 0..K-1 present (the mod stops at the first missing one).
The notes below were written before that was known.

How the game does it (read from the PS2 ELF and the disc, 2026-11-16):
  * when a Showdown creature is made for player slot n > 0 (0x354920 -> 0x185340), the game formats
    "%s%02d" % (creature name, n + 1) -- "gbw02", "dad03" -- and loads that texture (0x3B0728), which is drawn in
    place of the model's FIRST texture (the first TEX0 in the <code>_lods.rsc bundle, in chunk order). Player 1 keeps
    the bundle's own texture.
  * proof it is the first texture, not one matched by name: mgwk's only texture is named "gwk01" and its alternates
    are mgwk02..04; msev's bundle holds msev01, sev01, gta01 and its alternates replace msev01. (The .rnt manifest is
    a hash table -- msev's first entry is gta01 -- so its order is not the one that counts.)
  * the game's alternates: loose 256-colour .tex (format 1, one level), the size of the texture they stand in for,
    rows in the same order as the bundle's.
A character with several textures (a custom one exported from Blender: Vest, Shoes, Head ...) can only vary one of
them; `make_first` moves the chosen one into the first slot. With no <code>0N.tex the game draws the bundle's.
"""
import struct

from . import rsc as R, texture as TX

PLAYERS = (2, 3, 4)


def alt_name(code, n):
    return '%s%02d.tex' % (code, n)


def textures(bundle):
    """[{name, w, h, tex, mip, pal}] in chunk order (the first is the one the alternates replace)."""
    r = R.Rsc(bundle)
    out = []
    for ti, info, mip, pal in r.texture_table():
        out.append({'name': info.get('name') or ('texture %d' % ti), 'w': info.get('width'), 'h': info.get('height'),
                    'tex': ti, 'mip': mip.index, 'pal': pal.index})
    return out


def texture_rgba(bundle, t):
    """(w, h, RGBA bytes) of a bundle texture, rows as the game's alternates store them."""
    r = R.Rsc(bundle)
    got = TX.decode(r.raw(t['mip']), TX.parse_palette(r.raw(t['pal'])))
    if not got:
        raise ValueError('%s could not be read' % t['name'])
    return got                                    # parse_palette has already made the alpha full range


def make_first(bundle, rnt, name):
    """The bundle (and its .rnt) with the texture called `name` in the first texture slot: the pixels, palette and name
    of the two textures exchanged, every model part that drew either pointed at its new slot, the manifest's two
    entries swapped. -> (bundle, rnt); the same when it is already first."""
    ts = textures(bundle)
    if not ts:
        raise ValueError('the bundle has no textures')
    want = next((t for t in ts if t['name'].lower() == (name or '').lower()), None)
    if want is None:
        raise ValueError('the bundle has no texture called %s' % name)
    a, b = ts[0], want
    if a['tex'] == b['tex']:
        return bundle, rnt
    r = R.Rsc(bundle)
    for k in ('mip', 'pal'):
        if r.chunks[a[k]].size != r.chunks[b[k]].size:
            raise ValueError('%s and %s are not the same size (%dx%d, %dx%d): make them the same size in Blender '
                             'and export again' % (a['name'], b['name'], a['w'], a['h'], b['w'], b['h']))
    d = bytearray(bundle)

    def span(i):
        c = r.chunks[i]
        return c.offset, c.offset + c.size

    for k in ('mip', 'pal'):
        (s1, e1), (s2, e2) = span(a[k]), span(b[k])
        d[s1:e1], d[s2:e2] = bytes(bundle[s2:e2]), bytes(bundle[s1:e1])
    # the names (0xA0..0xC0 of each TEX0; everything else in the two blocks but their own slot numbers is alike)
    (s1, e1), (s2, e2) = span(a['tex']), span(b['tex'])
    if e1 - s1 >= 0xC0 and e2 - s2 >= 0xC0:
        n1, n2 = bytes(bundle[s1 + 0xA0:s1 + 0xC0]), bytes(bundle[s2 + 0xA0:s2 + 0xC0])
        d[s1 + 0xA0:s1 + 0xC0], d[s2 + 0xA0:s2 + 0xC0] = n2, n1
    # the model parts: one-based TEX0 references
    ra, rb = a['tex'] + 1, b['tex'] + 1
    for c in r.chunks:
        if c.tag != 'MOD0':
            continue
        offs, refs = R._mod0_refs(r.raw(c.index))
        if not offs:
            continue
        for off, ref in zip(offs, refs):
            if ref in (ra, rb):
                struct.pack_into('<I', d, c.offset + off, rb if ref == ra else ra)
    out_rnt = rnt
    if rnt and rnt[:4] == b'RNT0':
        m = bytearray(rnt)
        i = 0
        while True:
            i = rnt.find(b'TEX0', i)
            if i < 0 or i + 8 > len(rnt):
                break
            v = struct.unpack_from('<I', rnt, i + 4)[0]
            if v in (ra, rb):
                struct.pack_into('<I', m, i + 4, rb if v == ra else ra)
            i += 4
        out_rnt = bytes(m)
    new = bytes(d)
    problems = R.check_bundle(new, 'alternate looks')
    if problems:
        raise AssertionError('; '.join(problems))
    return new, out_rnt


def encode_alt(rgba, w, h, tw, th):
    """An alternate .tex (the game's form: 256 colours, one level; with see-through pixels 256 colours + alpha) from
    an RGBA picture, made the size of the texture it stands in for."""
    import numpy as np
    from PIL import Image
    import rdrtex
    im = Image.frombytes('RGBA', (w, h), bytes(rgba))
    if (w, h) != (tw, th):
        im = im.resize((tw, th), Image.LANCZOS)
    a = np.asarray(im)
    kind = rdrtex.PA8 if (a[..., 3] < 250).any() else rdrtex.P8
    return rdrtex.encode(np.ascontiguousarray(a), kind, mips=False, flags=rdrtex.DEFAULT_FLAGS, platform='ps2')


def tinted(rgba, w, h, hue, sat=1.0, light=1.0):
    """The picture with its hue turned by `hue` degrees (and saturation / lightness scaled): a quick alternate."""
    import numpy as np
    from PIL import Image
    im = Image.frombytes('RGBA', (w, h), bytes(rgba))
    alpha = im.getchannel('A')
    hsv = np.asarray(im.convert('RGB').convert('HSV')).astype(np.float32)
    hsv[..., 0] = (hsv[..., 0] + hue * 255.0 / 360.0) % 256
    hsv[..., 1] = np.clip(hsv[..., 1] * sat, 0, 255)
    hsv[..., 2] = np.clip(hsv[..., 2] * light, 0, 255)
    out = Image.fromarray(hsv.astype(np.uint8), 'HSV').convert('RGB')
    out.putalpha(alpha)
    return out.tobytes()


def zombified(rgba, w, h, seed=7, style=0, soft=False):
    """A rotted look of a character's texture (2026-12-22, the user: "custom zombified textures of the characters we're
    using"): skin turned a cold grey-green, clothes faded and grimy, darker creases, blood spattered and dried brown at
    the edges. Pixels only -- the model's own UV layout is kept, so it fits the model as its own texture does."""
    import numpy as np
    from PIL import Image, ImageFilter
    im = Image.frombytes('RGBA', (w, h), bytes(rgba))      # (soft: blood with smooth edges, for a big one seen from near)
    a = np.asarray(im).astype(np.float32) / 255.0
    rgb, alpha = a[..., :3], a[..., 3:]
    hsv = np.asarray(im.convert('RGB').convert('HSV')).astype(np.float32) / 255.0
    hue, sat, val = hsv[..., 0] * 360.0, hsv[..., 1], hsv[..., 2]
    # skin: light warm hues with some colour (leather and wood are darker) -- the most rotted
    skin = (hue > 4) & (hue < 38) & (sat > 0.18) & (sat < 0.62) & (val > 0.45)
    skin = np.asarray(Image.fromarray((skin * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.5))) / 255.0
    lum = (rgb @ np.array([0.30, 0.59, 0.11], np.float32))[..., None]
    # the styles (2026-12-23, the user: "more alternate textures"): 0 rotting (grey-green), 1 pale (cold blue-grey,
    # little blood), 2 bloody (soaked), 3 charred (burnt black and brown)
    skin_tint = {0: (0.80, 0.86, 0.74), 1: (0.82, 0.86, 0.92), 2: (0.84, 0.82, 0.76), 3: (0.70, 0.62, 0.55)}[style % 4]
    corpse = np.concatenate([lum * skin_tint[0] + 0.05, lum * skin_tint[1] + 0.07, lum * skin_tint[2] + 0.05], axis=-1)
    corpse = corpse * (0.75 + 0.25 * np.clip(lum * 1.6, 0, 1))                                       # bruised hollows
    faded = rgb * 0.55 + lum * 0.45                                                                 # cloth: washed out
    faded = faded * np.array({0: [0.86, 0.82, 0.72], 1: [0.84, 0.86, 0.88], 2: [0.86, 0.80, 0.74],
                              3: [0.62, 0.56, 0.50]}[style % 4], np.float32)                     # dusty, grimy / sooty
    k = skin[..., None]
    out = corpse * k + faded * (1 - k)
    rng = np.random.default_rng(seed + 101 * style)
    # grime: low-frequency dark mottling
    n = rng.random((max(2, h // 20), max(2, w // 20))).astype(np.float32)
    n = np.asarray(Image.fromarray((n * 255).astype(np.uint8)).resize((w, h), Image.BICUBIC)).astype(np.float32) / 255.0
    out = out * (0.72 + 0.34 * n[..., None])
    # blood: splotches and runs, wet red in the middle, dried brown at the rims; mostly on skin
    mask = np.zeros((h, w), np.float32)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    for _ in range(int(max(14, w * h // 2600) * {0: 1.0, 1: 0.4, 2: 2.4, 3: 0.5}[style % 4])):
        cx, cy = rng.random() * w, rng.random() * h
        r = (0.02 + rng.random() ** 2 * 0.06) * max(w, h)
        stretch = 0.35 + rng.random() * 0.9                                  # some long (runs), some round
        d = ((xx - cx) ** 2 + ((yy - cy) * stretch) ** 2) ** 0.5 / r
        wob = np.sin(xx * (0.3 + rng.random() * 0.4) + rng.random() * 6) * np.cos(yy * (0.3 + rng.random() * 0.4)) * 0.25
        if soft:
            wob = (np.sin((xx + yy * .4) * 9 / w + cx) * np.cos((yy - xx * .5) * 14 / h + cy) + .6 * np.sin(xx * 37 / w + cy) * np.cos(yy * 31 / h + cx)) * .22
        mask = np.maximum(mask, np.clip(1.0 - d + wob, 0, 1) * (0.7 + 0.3 * rng.random()))
    mask = np.asarray(Image.fromarray((mask * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.8))) / 255.0
    mask = np.clip(mask * (0.45 + 0.75 * skin) * (1.25 if style % 4 == 2 else 1.0), 0, 1)[..., None]
    wet, dried = np.array([0.30, 0.025, 0.02], np.float32), np.array([0.21, 0.075, 0.04], np.float32)
    core = np.clip((mask - 0.35) * 2.5, 0, 1)
    blood = dried * (1 - core) + wet * core
    shade = 0.55 + 0.45 * np.clip(lum * 1.5, 0, 1)                           # the texture's own folds show through
    out = out * (1 - np.clip(mask * 1.3, 0, 0.92)) + blood * shade * np.clip(mask * 1.3, 0, 0.92)
    if style % 4 == 3:   # burnt: black scorch patches with brown edges
        burn = rng.random((max(2, h // 24), max(2, w // 24))).astype(np.float32)
        burn = np.asarray(Image.fromarray((burn * 255).astype(np.uint8)).resize((w, h), Image.BICUBIC)).astype(np.float32) / 255.0
        b = np.clip((burn - 0.68) * 3.5, 0, 1)[..., None]
        edge2 = np.clip(1 - np.abs(burn - 0.62) * 10, 0, 1)[..., None]
        out = out * (1 - b * 0.85) + np.array([0.03, 0.025, 0.02], np.float32) * b * 0.85
        out = out * (1 - edge2 * 0.4) + np.array([0.30, 0.14, 0.05], np.float32) * edge2 * 0.4
    res = np.concatenate([np.clip(out, 0, 1), alpha], axis=-1)
    return (res * 255 + 0.5).astype(np.uint8).tobytes()


ZOMBIE_LOOK = 4   # the look a zombified texture is worn as: <model>05 (after the game's 02..04)


ALT_MAX = 128     # per-texture alternates at most 128 x 128: video memory is 4 MB (three players' worth of 256 x 256
                  # ones ran past it, 2026-11-16)


def alt_size(w, h):
    """The size a per-texture alternate is written at: the texture's, halved until both sides are <= ALT_MAX."""
    while w > ALT_MAX or h > ALT_MAX:
        w, h = max(1, w // 2), max(1, h // 2)
    return w, h


def alt_name_k(code, n, k):
    return '%s%02d_%d.tex' % (code, n, k)


def part_order(bundle):
    """The textures (as `textures` gives them) in the order the model's parts first use them -- the order the alttex
    code mod numbers them in -- then any no part uses."""
    r = R.Rsc(bundle)
    ts = textures(bundle)
    by_tex = {t['tex']: t for t in ts}
    order = []
    for c in r.chunks:
        if c.tag != 'MOD0':
            continue
        offs, refs = R._mod0_refs(r.raw(c.index))
        if not offs:
            continue
        for ref in refs:
            t = by_tex.get(ref - 1)
            if t is not None and t not in order:
                order.append(t)
        if order:
            break                      # the first model (lod 01): the one drawn
    return order + [t for t in ts if t not in order]


def shrink_bundle(bundle, max_side=ALT_MAX):
    """The bundle with every texture bigger than max_side halved until it fits (pixels, palette and the TEX0's size
    rewritten in place: chunk numbers, the model's references and the .rnt stay as they are). -> bytes (the same when
    none is bigger). Video memory is 4 MB; a custom Showdown character's 256 x 256 textures are 64 KB each."""
    import numpy as np
    from PIL import Image
    # (top-level, as everywhere else: a relative import packed a second, partial rdrformats into the app, and the
    #  installed Studio then found that one -- every cutscene weapon a placeholder cube, 2026-12-21)
    from .collcreate import _lib
    _lib()
    from rdrformats import ps2rsc
    out = bundle
    for t in textures(bundle):
        w, h = t['w'] or 0, t['h'] or 0
        tw, th = w, h
        while tw > max_side or th > max_side:
            tw, th = max(16, tw // 2), max(16, th // 2)
        if (tw, th) == (w, h):
            continue
        cw, ch, px = texture_rgba(out, t)
        im = Image.frombytes('RGBA', (cw, ch), bytes(px)).resize((tw, th), Image.LANCZOS)
        chunks = ps2rsc.texture_chunks(t['name'], np.asarray(im), t['pal'] + 1, t['mip'] + 1)
        new = dict(chunks)
        out = R.replace_chunk(out, t['mip'], new['MIP0'], 'shrink')
        out = R.replace_chunk(out, t['pal'], new['PAL0'], 'shrink')
        out = R.replace_chunk(out, t['tex'], new['TEX0'], 'shrink')
    return out
