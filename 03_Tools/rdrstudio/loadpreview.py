"""Level > Load screen preview: what the browser needs to draw a level's load screen the way the game does.

Decoded 2026-12-09 from the PS2 load show (SLUS_205.00 unpacked; the show object is the parsed .lsh at +0x6B0):

  * 0x2223E8 draws the 2D sky, in 640 x 448 screen units, in this order:
      - the whole screen in BackgroundColor;
      - the sun: a fan of Complexity triangles, Radius units round (x radius x 0.75 in widescreen), centred on
        (640 x SunStartLocation.x, 448 x y), y going from SunStartLocation.y to SunEndY as the level LOADS (it follows
        the loading progress, SunApproachSpeed a frame); each vertex is coloured SunColor -> SunColorEnd by its own
        height on the screen (0 at the top, 1 at the bottom);
      - the horizon (HorizonOnTop 0: here, under the clouds; 1: after them): a rectangle in HorizonColor from
        448 x HorizonHeight down to the bottom;
      - three "clouds" (the dark mountains of most levels), each a fixed outline scaled by CloudScale x
        CloudScaleVector, moved by CloudLocation, from (sun x + 640 x drift, 448 x CloudY); drift += CloudVel a second:
            cloud 0: (0,0) (9,-.75) (40,-.75) (16,-.375) (28,0), triangles 013 123 034
            cloud 1: (0,0) (40,0) (9,.75)
            cloud 2: (0,0) (40,0) (14,.75) (26,.75), triangles 012 123
  * The character (0x223DE4): world = rotY(RotateY) x euler(-Incline, Azimuth, 0) moved Distance along its z, then
    OffsetY up; the camera stays at the origin looking down -z with FieldOfView[shot] degrees (vertical). The five
    shots follow each other, HoldTime[n] seconds each (index +0x6A8, timer +0x6AC), and loop.
  * The film effect: the level's .film fxFilmPresetNames LoadshowName (woods: "night") names the .film whose
    ColorizerData colours the screen (0x3281E0): PreBrightness, Contrast2 (brightness 0), Contrast with Brightness,
    then T (grey, tinted by Color), then SoloBrightness. CharacterDisplayNameAfterFilmFxToggle 1 = the name is drawn
    after it (its own colour).
  * The name: RegulatorCondensed (0x21E4E0 loads the font by that name into the show, +0xD4). A .fonttex is a float,
    6 ints (line height, ..., baseline, space width), the glyph count at 0x2C, 10-byte glyphs from 0x30 (u32 code,
    u8 x, y, w, h, s8 y offset from the baseline, s8 advance adjust), then the page count and each page's last glyph;
    its pages are <font>_00.tex ... (128 x 128).
"""
import re
import struct

from . import loadhold as LH

FILM_KEYS = ('SoloBrightness', 'T', 'Color', 'Contrast', 'Brightness', 'Contrast2', 'PreBrightness')


def _file(s, archive, name):
    """A file as the load show sees it: the level's own copy (the mod's), else SWAT.DAT's (the mod's, else the game's).
    None: neither has it."""
    from .studio import _level_file_any
    data = _level_file_any(s, archive, name)
    if data is not None:
        return data
    try:
        return LH._swat(s, name)
    except Exception:                                           # noqa: BLE001
        return None


def values(text):
    """{key: [token, ...]} of the LoadShowData block."""
    out = {}
    for line in (text or '').splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[0] not in ('type:', 'LoadShowData'):
            out[parts[0]] = parts[1:]
    return out


def _num(v, default=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def _film_names(s, archive):
    """The level's fxFilmPresetNames (LoadshowName ...), from whichever .film in its archive has them."""
    from .studio import _data_editor_for
    names = set()
    try:
        names |= {e.name for e in s.disc.archive(archive) if e.name.lower().endswith('.film')}
    except Exception:                                           # noqa: BLE001
        pass
    de = _data_editor_for(s)
    if de is not None:
        import os
        folder = os.path.join(de.mods, *archive.lower().split('/'))
        if os.path.isdir(folder):
            names |= {f for f in os.listdir(folder) if f.lower().endswith('.film')}
    stem = archive.split('/')[-1].split('.')[0].lower()
    for n in sorted(names, key=lambda n: (n.lower() != 'lvl_%s.film' % stem, n.lower())):
        data = _file(s, archive, n)
        if data and b'fxFilmPresetNames' in data:
            return dict(re.findall(r'^\s*(\w+)\s+"([^"]*)"', data.decode('latin-1'), re.M)), n
    return {}, None


def film(s, archive):
    """The colour filter the load screen is drawn through: {name, file, colorizer: {...}} (empty colorizer: none)."""
    names, preset_file = _film_names(s, archive)
    name = names.get('LoadshowName') or 'loadshow'
    data = _file(s, archive, name + '.film')
    out = {'name': name, 'presets': preset_file, 'colorizer': {}}
    if not data:
        return out
    text = LH.as_side(s, archive, name + '.film', data.decode('latin-1'))     # (the Xbox has its own colours)
    m = re.search(r'ColorizerData\s*\{([^}]*)\}', text)
    if m:
        for line in m.group(1).splitlines():
            p = line.split()
            if len(p) >= 2 and p[0] in FILM_KEYS:
                out['colorizer'][p[0]] = [_num(v) for v in p[1:]] if p[0] == 'Color' else _num(p[1])
    t = re.search(r'^\s*UseTintmap\s+(\d+)', text, re.M)
    out['tintmap'] = bool(t and t.group(1) != '0')
    return out


def font(s, archive, name='regulatorcondensed'):
    """The name's font: {pages, height, glyphs: {code: [page, x, y, w, h, yoff, adv]}}."""
    data = _file(s, archive, name + '.fonttex')
    if not data or len(data) < 0x30:
        return None
    count = struct.unpack_from('<I', data, 0x2C)[0]
    end = 0x30 + count * 10
    if end + 4 > len(data):
        return None
    npages = struct.unpack_from('<I', data, end)[0]
    lasts = list(struct.unpack_from('<%dI' % npages, data, end + 4)) if end + 4 + 4 * npages <= len(data) else []
    glyphs, page = {}, 0
    for i in range(count):
        code, x, y, w, h, yoff, adv = struct.unpack_from('<IBBBBbb', data, 0x30 + i * 10)
        while lasts and page < len(lasts) and i >= lasts[page]:
            page += 1
        glyphs[code] = [page, x, y, w, h, yoff, adv]
    head = struct.unpack_from('<f6I', data, 0)
    return {'name': name, 'pages': npages, 'height': head[1], 'base': head[5], 'space': head[6], 'glyphs': glyphs}


def font_png(s, archive, page, name='regulatorcondensed'):
    """One font page as PNG bytes (white glyphs, their coverage in alpha), or None."""
    return tex_png(s, archive, '%s_%02d.tex' % (name, int(page)))


def tex_png(s, archive, name):
    """A loose .tex the load show uses (a font page, filmtintmap.tex) as PNG bytes, or None."""
    from . import texture as T
    if not name.lower().endswith('.tex'):
        return None
    data = _file(s, archive, name)
    if not data:
        return None
    res = T.decode_tex_file(data)
    if not res:
        return None
    w, h, rgba = res
    return T.encode_png(w, h, rgba)


def character(s, text, code=None, clip=None, clip_end=None):
    """What the 3D view needs: the character, its skeleton and model, the loop clip (code / clip: the page's picks
    before they are saved)."""
    v = values(text)
    code = code or (v.get('CharacterType') or [''])[0]
    skel = LH.char_skel(s, code) if code else None
    clip = clip or (v.get('CharacterAnimLoop') or [''])[0].strip('"')
    clip_end = clip_end or (v.get('CharacterAnimLoopEnd') or [''])[0].strip('"')
    return {'code': code, 'skel': (skel + '.skel') if skel else '', 'model': code + '_lods.rsc' if code else '',
            'clip': clip + '.anim' if clip and clip != '<none>' else '',
            'clip_end': clip_end + '.anim' if clip_end and clip_end != '<none>' else ''}


def preview(s, archive, code=None, clip=None, clip_end=None):
    name, text = LH.read(s, archive)
    if text is None:
        return {'error': 'This level has no load screen file (.lsh).'}
    text = LH.as_side(s, archive, name, text)
    return {'archive': archive, 'file': name, 'values': values(text), 'film': film(s, archive),
            'font': font(s, archive), 'character': character(s, text, code, clip, clip_end), 'lines': LH.get_lines(text)}
