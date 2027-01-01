"""Level > Load screen: how long a single player level's load screen plays at least.

A level's load screen is its load show: the level archive's one .lsh (loadshow.lsh, or lvl_<level>.lsh for eight of
them), LoadShowData -- the character, the camera shots (HoldTime[0-4] seconds each), the fades. The game ends it the
moment the level has loaded, so a quick load cuts the animation short (or skips it). The Studio writes
"MinLoadTime <seconds>" into that .lsh; the PS2 game reads it with the "loadhold" code mod (codemods_loadhold.py), the
Xbox recomp gets the same seconds in rdrstudio_hooks.cfg ("loadhold <archive> <seconds>", src/game/load_hold.cpp).
0 or no key: the game's own behaviour. The level always waits for its own loading as well: the time is a minimum.
"""
from __future__ import annotations

import os
import re
import struct

KEY = 'MinLoadTime'
MAX_SECONDS = 120.0
_KEY_RE = re.compile(r'^[ \t]*%s[ \t]+(\S+)[^\n]*\n?' % KEY, re.M)
# the level's own load screen character, when another is shown (codemods_loadhold loads its model too: the level's
# player gets its face morphs only through the load screen loading it); PS2 only -- the recomp reads "loadorig"
KEEP_KEY = 'KeepCharacter'
_KEEP_RE = re.compile(r'^[ \t]*%s[ \t]+(\S+)[^\n]*\n?' % KEEP_KEY, re.M)


def set_keep(text, code):
    """The .lsh text with KeepCharacter set (next to MinLoadTime's place), or taken out for ''."""
    text = _KEEP_RE.sub('', text)
    if not code:
        return text
    nl = '\r\n' if '\r\n' in text else '\n'
    line = '  %s %s%s' % (KEEP_KEY, code, nl)
    m = re.search(r'^[ \t]*PostLoadFadeTime[^\n]*\n', text, re.M) or re.search(r'^[ \t]*LoadShowData[^\n]*\n', text, re.M)
    if not m:
        raise ValueError('not a load show file')
    return text[:m.end()] + line + text[m.end():]
_HOLD_RE = re.compile(r'^\s*HoldTime\[(\d+)\]\s+(\S+)', re.M)


def is_single_player(archive):
    return (archive or '').upper().replace('\\', '/').startswith('LVLS_SNG/')


def lsh_name(s, archive):
    """The level's load show file (its archive has one .lsh) -> name, or None."""
    from .studio import _data_editor_for
    names = []
    de = _data_editor_for(s)
    if de is not None:
        folder = os.path.join(de.mods, *archive.lower().split('/'))
        if os.path.isdir(folder):
            names += [f for f in os.listdir(folder) if f.lower().endswith('.lsh')]
    if not names:
        try:
            names = [e.name for e in s.disc.archive(archive) if e.name.lower().endswith('.lsh')]
        except Exception:                                       # noqa: BLE001
            names = []
    if not names:
        return None
    names.sort(key=lambda n: (n.lower() != 'loadshow.lsh', n.lower()))
    return names[0]


def read(s, archive):
    """-> (name, text) of the level's load show as the mod has it, or (None, None)."""
    from .studio import _level_file_any
    name = lsh_name(s, archive)
    if not name:
        return None, None
    data = None
    try:
        if s._xbox_side():                                      # the Xbox's own view first (its layer)
            data = s._xbox_now(archive, name)
    except Exception:                                           # noqa: BLE001
        data = None
    if data is None:
        data = _level_file_any(s, archive, name)
    if data is None:
        return name, None
    return name, data.decode('latin-1')


def min_time(text):
    m = _KEY_RE.search(text or '')
    if not m:
        return 0.0
    try:
        return max(0.0, float(m.group(1)))
    except ValueError:
        return 0.0


def show_length(text):
    """One round of the show's camera shots: the sum of its HoldTime[n] (the game loops them), seconds."""
    return round(sum(float(v) for _i, v in _HOLD_RE.findall(text or '') if _num(v)), 2)


def _num(v):
    try:
        float(v)
        return True
    except ValueError:
        return False


def set_min_time(text, seconds):
    """The .lsh text with MinLoadTime set (after PostLoadFadeTime, as the game's own keys are laid out), or taken out
    for 0."""
    seconds = float(seconds)
    if not (0.0 <= seconds <= MAX_SECONDS):
        raise ValueError('the load screen time is 0 to %d seconds' % MAX_SECONDS)
    text = _KEY_RE.sub('', text)
    if seconds <= 0:
        return text
    nl = '\r\n' if '\r\n' in text else '\n'
    line = '  %s %s%s' % (KEY, ('%.2f' % seconds).rstrip('0').rstrip('.'), nl)   # short: the file's slot has little room
    m = re.search(r'^[ \t]*PostLoadFadeTime[^\n]*\n', text, re.M) or re.search(r'^[ \t]*LoadShowData[^\n]*\n', text, re.M)
    if m:
        return text[:m.end()] + line + text[m.end():]
    i = text.rfind('}')
    if i < 0:
        raise ValueError('not a load show file')
    return text[:i] + line + text[i:]


def stock_char(s, archive):
    """The level's own load screen character, as the game ships it (its player in that level), or ''."""
    try:
        van = getattr(s, 'vanilla', None)
        ar = van.archive(archive)
        nm = next((e.name for e in ar if e.name.lower().endswith('.lsh')), None)
        return char_code(ar.read(nm).decode('latin-1')) if nm else ''
    except Exception:                                           # noqa: BLE001
        return ''


def xbox_own(s, archive, name):
    """The unedited Xbox game's file of that name in the level's archive, else in SWAT.DAT -> bytes or None."""
    from .studio import _data_editor_for
    de = _data_editor_for(s)
    if de is None:
        return None
    key = ('xbox_own', id(de))
    if key not in _cache:
        from .dataeditor_more import more
        _cache[key] = more(de)._xbox_game()
    g = _cache[key]
    if g is None:
        return None
    for a in (archive.lower(), 'swat.dat'):
        data = g.get(a, name.lower())
        if data is not None:
            return data
    return None


def as_side(s, archive, name, text):
    """A PS2-format text file of the mod (.lsh, .film) as the game picked reads it. The two games' load screens have
    their own sky, sun and horizon colours, place for the name and film colours (2026-12-19: 30 of 35 levels), so with
    Game: Xbox this is the Xbox's own file with the mod's changes laid over it, as the Xbox build makes it."""
    try:
        if text is None or not s._xbox_side():
            return text
        import modconvert as MC
        stem, ext = name.rsplit('.', 1)
        own = xbox_own(s, archive, stem + MC.EXT['.' + ext.lower()])
        if own is None:
            return text
        clean = None
        for a in (archive, 'SWAT.DAT'):
            try:
                clean = s.vanilla.archive(a).read(name)
                break
            except Exception:                                   # noqa: BLE001
                continue
        mine = text.encode('latin-1')
        if clean is None or clean == mine:
            return (own if clean is not None else mine).decode('latin-1')
        return MC.merge_keys(clean, mine, own)[0].decode('latin-1')
    except Exception:                                           # noqa: BLE001
        return text


def info(s, archive):
    name, text = read(s, archive)
    if not is_single_player(archive):
        return {'archive': archive, 'single': False,
                'note': 'Only single player levels: a Showdown map keeps the game\'s own load screen.'}
    if text is None:
        return {'archive': archive, 'single': True, 'file': name, 'note': 'This level has no load screen file (.lsh).'}
    shown = as_side(s, archive, name, text)        # the scene's numbers as the game picked has them
    char = re.search(r'^\s*CharacterDisplayName\s+(.+?)\s*$', text, re.M)
    return dict({'archive': archive, 'single': True, 'file': name, 'seconds': min_time(text),
                 'show_length': show_length(shown), 'max': MAX_SECONDS,
                 'character': char.group(1) if char else '', 'char_code': char_code(text),
                 'stock_char': stock_char(s, archive),
                 'presets': [{'code': c, 'name': p['name'], 'used': p['used']} for c, p in presets(s).items()],
                 'lines': get_lines(text), 'max_lines': MAX_LINES, 'extras': get_extras(text)},
                **dict(anim_info(s, text), scene=scene_fields(shown)))


def set_time(s, archive, seconds):
    """Write the level's load screen time. -> info."""
    if not is_single_player(archive):
        raise ValueError('only single player levels have a load screen time')
    name, text = read(s, archive)
    if text is None:
        raise ValueError('%s has no load show file (.lsh)' % archive)
    out = set_min_time(text, seconds)
    if out != text:
        s.write(archive, name, out.encode('latin-1'), 'Load screen time: %s' % archive)
    return info(s, archive)


def archives(s):
    """Every single player level: the working disc's LVLS_SNG archives and the mods folder's lvls_sng .dat folders."""
    from .studio import _data_editor_for
    out = set()
    try:
        out |= {a.upper() for a in s.disc.archives() if is_single_player(a)}
    except Exception:                                           # noqa: BLE001
        pass
    de = _data_editor_for(s)
    if de is not None:
        top = os.path.join(de.mods, 'lvls_sng')
        if os.path.isdir(top):
            out |= {('LVLS_SNG/' + f).upper() for f in os.listdir(top) if f.lower().endswith('.dat')
                    and os.path.isdir(os.path.join(top, f))}
    return sorted(out)


def changed_characters(s):
    """The single player levels whose load screen character is not the game's own (the face guard of the loadhold
    code mod is wanted for them: a character the level does not otherwise have left a face without its morph set)."""
    out = []
    van = getattr(s, 'vanilla', None)
    for a in archives(s):
        try:
            _n, text = read(s, a)
            code = char_code(text)
            if not code:
                continue
            stock = None
            if van is not None:
                ar = van.archive(a)
                nm = next((e.name for e in ar if e.name.lower().endswith('.lsh')), None)
                stock = char_code(ar.read(nm).decode('latin-1')) if nm else None
            if code != stock:
                out.append(a)
        except Exception:                                       # noqa: BLE001
            continue
    return out


def holds(s):
    """{archive base name ('tomb2'): seconds} for every single player level with a load screen time."""
    out = {}
    for a in archives(s):
        try:
            _n, text = read(s, a)
        except Exception:                                       # noqa: BLE001
            continue
        t = min_time(text)
        if t > 0:
            out[a.split('/')[-1][:-4].lower()] = t
    return out


# ------------------------------------------------------------------------------------------------ the character
# A load show's character is one run of 22 lines in every .lsh the game ships, CharacterDisplayName through
# HolsterEulersLH (before MotionBlur): the name and where it is drawn, the model (CharacterType: srd, ttk ...), its
# loop and end animations, its weapon and holsters with their animations and offsets, the hat bone. The game ships
# seven (Red twice: srd, and mrd in perfnew), each with its own animations; every one of their models, animations
# and weapons is in SWAT.DAT, which the game searches first, so any of them plays in any level. A pick swaps the
# whole run for the one the game ships with that character; the level's camera shots, sky and colours stay.

_TYPE_RE = re.compile(r'^\s*CharacterType\s+(\S+)', re.M)
_presets = {}


def char_code(text):
    m = _TYPE_RE.search(text or '')
    return m.group(1).lower() if m else ''


def _block(text):
    """-> (start, end) character offsets of the character run in text, or None."""
    lines = text.splitlines(True)
    pos, start, end = 0, None, None
    for line in lines:
        k = line.split()[0] if line.split() else ''
        if start is None and k == 'CharacterDisplayName':
            start = pos
        if start is not None:
            if k.startswith(('Character', 'Weapon', 'Holster', 'HatBone')):
                end = pos + len(line)
            elif k:
                break
        pos += len(line)
    return (start, end) if start is not None and end else None


def presets(s):
    """{code: {name, block, used: [archive bases]}}: the load show characters the game ships, read from the
    unedited disc (the working disc when there is none)."""
    disc = getattr(s, 'vanilla', None) or s.disc
    key = id(disc)
    if key in _presets:
        return _presets[key]
    out = {}
    try:
        arcs = [a for a in disc.archives() if is_single_player(a)]
    except Exception:                                           # noqa: BLE001
        arcs = []
    for a in sorted(arcs):
        try:
            ar = disc.archive(a)
            nm = next((e.name for e in ar if e.name.lower().endswith('.lsh')), None)
            text = ar.read(nm).decode('latin-1') if nm else None
        except Exception:                                       # noqa: BLE001
            continue
        span = _block(text or '')
        code = char_code(text)
        if not span or not code:
            continue
        base = a.split('/')[-1][:-4].lower()
        if code not in out:
            m = re.search(r'^\s*CharacterDisplayName\s+(.+?)\s*$', text, re.M)
            out[code] = {'name': (m.group(1) if m else code).replace('_', ' '),
                         'block': text[span[0]:span[1]], 'used': []}
        out[code]['used'].append(base)
    _presets[key] = out
    return out


def set_character_text(text, block):
    span = _block(text)
    if not span:
        raise ValueError('this load show file has no character lines')
    nl = '\r\n' if '\r\n' in text else '\n'
    block = block.replace('\r\n', '\n').replace('\n', nl)
    return text[:span[0]] + block + text[span[1]:]


def set_character(s, archive, code):
    """The level's load screen character: the game's own lines for that character (presets). -> info."""
    if not is_single_player(archive):
        raise ValueError('only single player levels have a load screen character')
    p = presets(s).get((code or '').lower())
    if p is None:
        raise ValueError("%r is not one of the game's load screen characters" % code)
    name, text = read(s, archive)
    if text is None:
        raise ValueError('%s has no load show file (.lsh)' % archive)
    out = set_character_text(text, p['block'])
    if out != text:
        s.write(archive, name, out.encode('latin-1'), 'Load screen character: %s -> %s' % (archive, p['name']))
    return info(s, archive)


# ------------------------------------------------------------------------------------------------ the animations
# A pose is the game's own set: the character's loop and end animation (CharacterAnimLoop / CharacterAnimLoopEnd)
# with the weapon that goes with them -- its model, holsters, its own loop and end animations (WeaponAnimLoop* /
# WeaponAnimLoopEnd*), the holster offsets. The seven characters' poses, plus Red's second pistol pose (srd_load_a /
# ptl_srd_load_a, on the disc but in no level). The loop takes its pose's weapon with it, so the weapon in hand always
# has the animation made for it; an end is offered only from a pose with the same weapons (a pistol loop ends with a
# pistol holster, the knife loop with the throw).

LOOP_KEYS = ('CharacterAnimLoop', 'WeaponType', 'WeaponTypeHolsterRH', 'WeaponTypeHolsterLH', 'WeaponAnimLoopRH',
             'WeaponAnimLoopLH', 'HolsterOffsetRH', 'HolsterEulersRH', 'HolsterOffsetLH', 'HolsterEulersLH')
END_KEYS = ('CharacterAnimLoopEnd', 'WeaponAnimLoopEndRH', 'WeaponAnimLoopEndLH')
_NONE = ('', '""', '<none>')


def _values(text):
    out = {}
    for line in (text or '').splitlines():
        parts = line.split(None, 1)
        if parts:
            out.setdefault(parts[0], parts[1].strip() if len(parts) > 1 else '')
    return out


def _weapons(v):
    """The weapons a pose holds: (model, a left hand one too)."""
    return (v.get('WeaponType', '').lower(), v.get('WeaponAnimLoopLH', '<none>') not in _NONE)


def poses(s):
    """{loop animation: {loop, end, name, weapons, values}} -- the game's own poses."""
    out = {}
    for code, p in presets(s).items():
        v = _values(p['block'])
        loop = v.get('CharacterAnimLoop', '')
        if loop and loop not in out:
            out[loop] = {'loop': loop, 'end': v.get('CharacterAnimLoopEnd', ''), 'name': p['name'], 'values': v,
                         'code': code}
    chr_ = out.get('chr_load_a')
    if chr_ and 'srd_load_a' not in out:            # Red's second pistol pose: the disc has it, no level uses it
        v = dict(chr_['values'], CharacterAnimLoop='srd_load_a', CharacterAnimLoopEnd='srd_load_hls',
                 WeaponAnimLoopRH='ptl_srd_load_a', WeaponAnimLoopEndRH='ptl_srd_load_hls')
        out['srd_load_a'] = {'loop': 'srd_load_a', 'end': 'srd_load_hls', 'name': 'Red (second pose)', 'values': v}
    for p in out.values():
        p['weapons'] = _weapons(p['values'])
    return out


def set_keys(text, values):
    """text with the value of each key's line replaced (the key's first line; its layout kept)."""
    lines = text.splitlines(True)
    done = set()
    for i, line in enumerate(lines):
        parts = line.split(None, 1)
        if parts and parts[0] in values and parts[0] not in done:
            indent = line[:len(line) - len(line.lstrip())]
            nl = '\r\n' if line.endswith('\r\n') else ('\n' if line.endswith('\n') else '')
            lines[i] = '%s%s %s %s' % (indent, parts[0], values[parts[0]], nl)
            done.add(parts[0])
    missing = [k for k in values if k not in done]
    if missing:
        raise ValueError('this load show file has no %s line' % ', '.join(missing))
    return ''.join(lines)


# A black load show (the chain of levels with no load screens, 2026-12-09): the sky, sun, clouds and background black,
# the character's name at size 0 and the character out of the shots (OffsetY far down), the fades kept short. The
# game still loads the level behind it: what is left is a black screen for the loading time.
BLANK = {
    'BackgroundColor': '0.000000\t0.000000\t0.000000', 'HorizonColor': '0.000000\t0.000000\t0.000000',
    'SunColor': '0.000000\t0.000000\t0.000000', 'SunColorEnd': '0.000000\t0.000000\t0.000000',
    'CloudColor': '0.000000\t0.000000\t0.000000', 'FadeOutColor': '0.000000\t0.000000\t0.000000',
    'CharacterDisplayNameScale': '0.000000', 'CharacterDisplayNameColor': '0.000000\t0.000000\t0.000000',
    'MotionBlur': '0.000000', 'PreLoadFadeTime': '1.000000', 'PostLoadFadeTime': '1.000000',
}
BLANK.update({'OffsetY[%d]' % i: '-1000.000000' for i in range(5)})


def blank_text(text):
    """The load show text made black (only the keys it has)."""
    have = {ln.split(None, 1)[0] for ln in text.splitlines() if ln.split()}
    return set_keys(text, {k: v for k, v in BLANK.items() if k in have})


def is_blank(text):
    return bool(text) and blank_text(text) == text


def set_blank(s, archive, on=True, label=None, group=None):
    """The level's load show black (on) or the game's own back. -> changed?"""
    name, text = read(s, archive)
    if text is None:
        raise ValueError('%s has no load show file (.lsh)' % archive)
    if on:
        out = blank_text(text)
    else:
        try:
            out = s.vanilla.archive(archive).read(name).decode('latin-1')
        except Exception:                                       # noqa: BLE001
            return False
        # the Studio's own keys stay (load screen time, kept character)
        for rx in (_KEY_RE, _KEEP_RE):
            m = rx.search(text)
            if m and not rx.search(out):
                k = re.search(r'^[ \t]*PostLoadFadeTime[^\n]*\n', out, re.M)
                if k:
                    out = out[:k.end()] + m.group(0) + out[k.end():]
    if out == text:
        return False
    s.write(archive, name, out.encode('latin-1'), label or 'Black load screen: %s' % archive, group)
    return True


def set_anims_text(text, pose_list, loop, end):
    lp = pose_list.get(loop)
    if lp is None:
        raise ValueError('%r is not one of the game\'s load screen loop animations' % loop)
    ep = next((p for p in pose_list.values() if p['end'] == end), None)
    if ep is None:
        raise ValueError('%r is not one of the game\'s load screen end animations' % end)
    if ep['weapons'] != lp['weapons']:
        raise ValueError('%s ends with a different weapon from %s\'s loop: pick an end made for the same weapon'
                         % (end, loop))
    vals = {k: lp['values'][k] for k in LOOP_KEYS if k in lp['values']}
    vals.update({k: ep['values'][k] for k in END_KEYS if k in ep['values']})
    return set_keys(text, vals)


# ------------------------------------------------------------------------------- any character, any animation
# A clip's channels are positional (animretarget): which skeleton a clip is made for follows from its channel count
# (3 + 3 per bone) and its name -- 2,601 of SWAT.DAT's clips are for the 53-bone male order (red), 1,071 for the
# 52-bone one (the same order, one bone short); a clip named after a character ("ani_", "ttk_") is for that
# character's skeleton. A character's skeleton is its .cr's FileNameSkel. Animals (no fingers) are left out. A clip
# whose bones sit where the character's are (at most two out of place: Red's own 53-bone clips on his 59-bone
# skeleton, as the game ships them) is used as it is; any other is rebuilt by bone name for the character.

_MALE53, _MALE52 = 'red', 'jck'
_cache = {}


def _discs(s):
    return getattr(s, 'vanilla', None) or s.disc


def _working(s):
    """The working disc, read only: the Studio's own when it has it open, else opened here by its path (with Game: Xbox
    picked the Studio reads the stock disc and the .dat folders, not the working disc -- a character an earlier build
    put there, gbw, was missing from the character list, 2026-12-02)."""
    g = getattr(s, 'game', None)
    if g is not None:
        return g
    path = getattr(s, 'modded_path', None)
    if not path or not os.path.isfile(path):
        return None
    key = ('working', path, os.path.getmtime(path))
    if key not in _cache:
        for k in [k for k in _cache if isinstance(k, tuple) and k and k[0] == 'working']:   # an older state of it
            old = _cache.pop(k)
            try:
                old.close()
            except Exception:                                   # noqa: BLE001
                pass
        try:
            from .game import Game
            _cache[key] = Game(path, writable=False)
        except Exception:                                       # noqa: BLE001
            _cache[key] = None
    return _cache[key]


def _swat(s, name):
    """A SWAT.DAT file as the mod has it: the mods folder's swat.dat (an added character), else the working disc's
    (a character an earlier build put there), else the game's own."""
    from .studio import _data_editor_for
    de = _data_editor_for(s)
    lay = _layer(s)
    if lay is not None:                                         # Game: Xbox, Sync edits off: the Xbox's own (a new clip)
        has, data = lay.read('SWAT.DAT', name)
        if has and data is not None:
            return data
    if de is not None:
        top = os.path.join(de.mods, 'swat.dat')
        if os.path.isdir(top):
            for r, _d, fs in os.walk(top):
                hit = next((f for f in fs if f.lower() == name.lower()), None)
                if hit:
                    with open(os.path.join(r, hit), 'rb') as fh:
                        return fh.read()
    for disc in (_working(s), getattr(s, 'disc', None), getattr(s, 'vanilla', None)):
        if disc is None:
            continue
        try:
            return disc.archive('SWAT.DAT').read(name)
        except Exception:                                       # noqa: BLE001
            continue
    raise KeyError(name)


def _layer(s):
    """The Xbox's own layer (sideonly.XboxLayer) when Game: Xbox is picked, else None."""
    try:
        return s._xbox_layer() if s._xbox_side() else None
    except Exception:                                           # noqa: BLE001
        return None


def _layer_swat_names(s):
    """SWAT.DAT files only the Xbox's layer has (a new animation made with Game: Xbox and Sync edits off, 2026-12-18:
    it never showed in the load screen's lists, not even after a build and a restart)."""
    lay = _layer(s)
    if lay is None:
        return []
    return [e['name'] for e in lay.entries().values()
            if str(e.get('archive', '')).upper() == 'SWAT.DAT' and not e.get('gone') and e.get('name')]


def _fresh(s):
    """What the lists depend on that can change while the Studio runs: the working disc, the Xbox layer, new clips."""
    from .studio import _data_editor_for
    out = []
    for p in (getattr(s, 'modded_path', None),):
        try:
            out.append(os.path.getmtime(p))
        except (OSError, TypeError):
            out.append(0)
    lay = _layer(s)
    out.append(lay.stamp() if lay is not None else '')
    de = _data_editor_for(s)
    try:
        out.append(os.path.getmtime(os.path.join(de.home, 'new_anims.json')) if de is not None else 0)
    except OSError:
        out.append(0)
    return tuple(out)


def _mod_swat_names(s):
    from .studio import _data_editor_for
    de = _data_editor_for(s)
    out = []
    if de is not None:
        top = os.path.join(de.mods, 'swat.dat')
        if os.path.isdir(top):
            for _r, _d, fs in os.walk(top):
                out += fs
    return out


def _disc_names(disc, fresh=None):
    if disc is None:
        return []
    key = ('names', id(disc), fresh)
    if key not in _cache:
        try:
            _cache[key] = [e.name for e in disc.archive('SWAT.DAT')]
        except Exception:                                       # noqa: BLE001
            _cache[key] = []
    return _cache[key]


def _swat_names(s):
    """Every SWAT.DAT name the mod has: the game's, the working disc's, the mods folder's."""
    out, seen = [], set()
    # the working disc itself too (s.game): with Game: Xbox picked s.disc is the stock disc and the .dat folders, and a
    # character an earlier build put on the working disc (gbw) was missing from the list (2026-12-02)
    for n in (_disc_names(getattr(s, 'vanilla', None)) + _disc_names(_working(s), _fresh(s))
              + _mod_swat_names(s) + _layer_swat_names(s)):
        if n.lower() not in seen:
            seen.add(n.lower())
            out.append(n)
    return out


def _stock_names(s):
    return {n.lower() for n in _disc_names(getattr(s, 'vanilla', None) or getattr(s, 'disc', None))}


def skel_bones(s, skel):
    from . import animretarget as R
    key = ('skel', id(_discs(s)), skel)
    if key not in _cache:
        try:
            _cache[key] = R.bone_names(_swat(s, skel + '.skel'))
        except Exception:                                       # noqa: BLE001
            _cache[key] = None
    return _cache[key]


def _human(bones):
    return bool(bones) and 'head' in bones and 'thumb_01_r' in bones


def _cr_field(text, key):
    m = re.search(r'^\s*%s\s+(\S+)' % key, text or '', re.M)
    return m.group(1).lower() if m else None


def char_skel(s, code):
    try:
        return _cr_field(_swat(s, code + '.cr').decode('latin-1'), 'FileNameSkel')
    except Exception:                                           # noqa: BLE001
        return None


def char_face(s, code):
    """The .cr's Face (1: a face model with its morphs; 0: none -- custom characters, 41 of the game's)."""
    try:
        f = _cr_field(_swat(s, code + '.cr').decode('latin-1'), 'Face')
        return int(f) if f is not None else None
    except Exception:                                           # noqa: BLE001
        return None


def characters(s):
    """Every human character the mod's SWAT.DAT has (.cr with a human skeleton and its model): [{code, name, skel}]."""
    names = {}
    try:
        from .studio import _data_editor_for
        from .dataeditor_more import more as _more
        import strtbl_tool as ST                                # noqa: F401  (dataeditor_lib on the path via more)
        t = _more(_data_editor_for(s))._names_table()
        if t and t['blocks']:
            names = {e[0]: e[3] for e in t['blocks'][0]}
    except Exception:                                           # noqa: BLE001
        names, ST = {}, None
    files = {n.lower() for n in _swat_names(s)}
    stock = _stock_names(s)
    pre = presets(s)
    out = []
    for n in sorted(files):
        if not n.endswith('.cr'):
            continue
        code = n[:-3]
        try:
            text = _swat(s, n).decode('latin-1')
        except Exception:                                       # noqa: BLE001
            continue
        skel, render = _cr_field(text, 'FileNameSkel'), _cr_field(text, 'FileNameRender')
        if not skel or not _human(skel_bones(s, skel)) or (render or code) + '_lods.rsc' not in files:
            continue
        label = pre[code]['name'] if code in pre else None
        if not label and ST is not None:
            try:
                label = names.get(ST.elf(code[1:] if code.startswith('m') and len(code) == 4 else code))
            except Exception:                                   # noqa: BLE001
                label = None
        label = re.sub(r'\s+', ' ', (label or '').replace('�', '"')).strip()   # names are laid out in lines
        out.append({'code': code, 'name': label, 'skel': skel, 'own_pose': code in pre,
                    'custom': n not in stock, 'face': _cr_field(text, 'Face')})
    # the mod's own characters first, then the game's load screen characters, then the rest
    out.sort(key=lambda c: (not c['custom'], not c['own_pose'], c['code']))
    return out


def anim_skel(s, clip, channels=None):
    """The skeleton a clip is made for, or None (not a human body clip)."""
    if channels is None:
        try:
            d = _swat(s, clip + '.anim')
            channels = struct.unpack_from('<I', d, 8)[0] & 0xFFFF
        except Exception:                                       # noqa: BLE001
            return None
    if channels < 6 or (channels - 3) % 3:
        return None
    n = (channels - 3) // 3
    head = clip.split('_')[0].lower()
    for cand in (head, char_skel(s, head) if len(head) <= 5 else None):
        if cand:
            b = skel_bones(s, cand)
            if b and len(b) == n and _human(b):
                return cand
    if n == 53:
        return _MALE53
    if n == 52:
        return _MALE52
    return None


def anim_list(s):
    """Every human body clip in SWAT.DAT (and the mods folder's): [{name, skel, pose}] -- poses first."""
    key = ('anims', id(_discs(s)), id(_working(s)), tuple(sorted(_mod_swat_names(s))), _fresh(s))
    if key in _cache:
        return _cache[key]
    pl = poses(s)
    loops = set(pl)
    ends = {p['end'] for p in pl.values()}
    out = []
    for n in sorted({x for x in _swat_names(s) if x.lower().endswith('.anim')}, key=str.lower):
        clip = n[:-5]
        try:
            d = _swat(s, n)
        except Exception:                                       # noqa: BLE001
            continue
        if len(d) < 12:
            continue
        sk = anim_skel(s, clip, struct.unpack_from('<I', d, 8)[0] & 0xFFFF)
        if sk:
            out.append({'name': clip, 'skel': sk, 'pose': 'loop' if clip in loops else ('end' if clip in ends else '')})
    out.sort(key=lambda a: (a['pose'] == '', a['name'].lower()))
    _cache[key] = out
    return out


def _fits(src, dst):
    n = min(len(src), len(dst))
    return sum(1 for i in range(n) if src[i] != dst[i]) <= 2


def _own_clip(s, code, skel):
    """A clip of the character's own skeleton (its bones a rebuilt clip lacks are taken from its first key)."""
    p = presets(s).get(code)
    if p:
        c = _values(p['block']).get('CharacterAnimLoop', '')
        if anim_skel(s, c) == skel:
            return c
    for a in anim_list(s):
        if a['skel'] == skel and a['name'].lower().startswith(skel + '_'):
            return a['name']
    return next((a['name'] for a in anim_list(s) if a['skel'] == skel), None)


def fitted(s, clip, dst_code):
    """-> (the clip's name to use on the character, {file: bytes} to add)."""
    from . import animretarget as R
    ss, ds = anim_skel(s, clip), char_skel(s, dst_code)
    if not ss:
        raise ValueError('%s is not a body animation the Studio can fit to a character' % clip)
    if not ds or ss == ds:
        return clip, {}
    sn, dn = skel_bones(s, ss), skel_bones(s, ds)
    if not sn or not dn or _fits(sn, dn):
        return clip, {}
    if sum(1 for b in dn if b in set(sn)) < 20:
        raise ValueError('%s is made for a skeleton too unlike %s\'s' % (clip, dst_code))
    ref_clip = _own_clip(s, dst_code, ds)
    ref = None
    if ref_clip:
        try:
            ref = _swat(s, ref_clip + '.anim')
        except Exception:                                       # noqa: BLE001
            ref = None
    src_skel, dst_skel = _swat(s, ss + '.skel'), _swat(s, ds + '.skel')
    data = R.retarget(_swat(s, clip + '.anim'), sn, dn, ref, R.root_height(dst_skel) - R.root_height(src_skel))
    new = '%s_%s' % (clip, ds)
    files = {new + '.anim': data}
    try:                                                        # its sound cues (footsteps, the holster's click)
        files[new + '.animsnd'] = _swat(s, clip + '.animsnd')
    except Exception:                                           # noqa: BLE001
        pass
    return new, files


def base_clip(s, clip):
    """A rebuilt clip ("chr_load_a_ani") -> the clip it was made from."""
    stem, _, tail = clip.rpartition('_')
    if stem and skel_bones(s, tail) and any(a['name'] == stem for a in anim_list(s)):
        return stem
    return clip


NAME_RE = re.compile(r"^[A-Za-z0-9 .,'!?&-]{1,40}$")

# ------------------------------------------------------------------------------- more lines under the name
# (2026-12-09) CharacterDisplayLine1..8 (text, 31 characters, "_" for spaces), CharacterDisplayLineGap (the distance
# from one line to the next, in the name's position units; 0 = 16 x the name's scale) and CharacterDisplayLineScale
# (a line's size against the name's; 0 = the same). The PS2 reads them with the "loadhold" code mod
# (codemods_loadlines.py); the Xbox's .xlsh is left without them and the recomp gets them from rdrstudio_hooks.cfg
# ("loadline <archive> <text>", "loadlinegap", "loadlinescale": src/game/load_hold.cpp LoadShowLines).
MAX_LINES = 8
LINE_RE = re.compile(r'^[ \t]*CharacterDisplayLine(\d+|Gap|Scale)[ \t]+(\S*)[^\n]*\n?', re.M)
LINE_TEXT_RE = re.compile(r"^[A-Za-z0-9 .,'!?&:()/+-]{1,31}$")


def get_lines(text):
    """{'lines': [text with spaces], 'gap': float, 'scale': float} of a load show file."""
    lines, gap, scale = {}, 0.0, 0.0
    for m in LINE_RE.finditer(text or ''):
        k, v = m.group(1), m.group(2)
        if k == 'Gap':
            gap = float(v) if _num(v) else 0.0
        elif k == 'Scale':
            scale = float(v) if _num(v) else 0.0
        elif v:
            lines[int(k)] = v.replace('_', ' ')
    return {'lines': [lines[k] for k in sorted(lines) if 1 <= k <= MAX_LINES], 'gap': gap, 'scale': scale}


def set_lines_text(text, lines, gap=0.0, scale=0.0):
    """The load show text with its extra lines set (the old ones taken out first; none = no extra lines)."""
    lines = [str(x).strip() for x in (lines or []) if str(x).strip()]
    if len(lines) > MAX_LINES:
        raise ValueError('at most %d lines under the name' % MAX_LINES)
    for x in lines:
        if not LINE_TEXT_RE.match(x):
            raise ValueError('a line of 1-31 letters, digits, spaces and . , \' ! ? & : ( ) / + -: %r' % x)
    out = LINE_RE.sub('', text)
    m = re.search(r'^([ \t]*)CharacterDisplayNameColor[^\n]*\n', out, re.M) or \
        re.search(r'^([ \t]*)CharacterDisplayName[ \t][^\n]*\n', out, re.M)
    if not m:
        raise ValueError('this load show file has no character name line')
    nl = '\r\n' if '\r\n' in out else '\n'
    ind = m.group(1)
    add = ''.join('%sCharacterDisplayLine%d %s %s' % (ind, k + 1, x.replace(' ', '_'), nl) for k, x in enumerate(lines))
    if lines and gap:
        add += '%sCharacterDisplayLineGap %f %s' % (ind, float(gap), nl)
    if lines and scale:
        add += '%sCharacterDisplayLineScale %f %s' % (ind, float(scale), nl)
    return out[:m.end()] + add + out[m.end():]


def lines_by_archive(s):
    """{archive base name ('woods'): get_lines(...)} of every single player level whose load screen has lines."""
    out = {}
    for a in archives(s):
        try:
            _n, text = read(s, a)
        except Exception:                                       # noqa: BLE001
            continue
        ll = get_lines(text or '')
        if ll['lines']:
            out[a.split('/')[-1][:-4].lower()] = ll
    return out


# ----------------------------------------------------------------------------------- the weapon's animations
# A weapon has a skeleton of its own: the pistol and the knife one bone (6 channels), the rifles and the blunderbuss
# two (a trigger, the spinning barrel: 9). Any clip of 6 or 9 channels can drive one; a clip made for the other bone
# count is made into a NEW clip ("<clip>_<weapon>": the second bone added at rest, or dropped), the game's own left as
# it is. The weapon's motion is its own (made with one body pose), so with another body animation it keeps to it.

WEAPON_SLOTS = {'loop_rh': 'WeaponAnimLoopRH', 'end_rh': 'WeaponAnimLoopEndRH',
                'loop_lh': 'WeaponAnimLoopLH', 'end_lh': 'WeaponAnimLoopEndLH'}


def _channels(s, clip):
    try:
        return struct.unpack_from('<I', _swat(s, clip + '.anim'), 8)[0] & 0xFFFF
    except Exception:                                           # noqa: BLE001
        return None


def weapon_anim_list(s):
    """Every clip a weapon can play (6 or 9 channels): [{name, bones}] -- the load screen ones first."""
    key = ('wanims', id(_discs(s)), id(_working(s)), tuple(sorted(_mod_swat_names(s))), _fresh(s))
    if key in _cache:
        return _cache[key]
    used = set()
    for p in poses(s).values():
        used |= {p['values'].get(k, '') for k in WEAPON_SLOTS.values()}
    out = []
    for n in sorted({x for x in _swat_names(s) if x.lower().endswith('.anim')}, key=str.lower):
        ch = _channels(s, n[:-5])
        if ch in (6, 9):
            out.append({'name': n[:-5], 'bones': (ch - 3) // 3, 'pose': n[:-5] in used})
    out.sort(key=lambda a: (not a['pose'], a['name'].lower()))
    _cache[key] = out
    return out


def fitted_weapon(s, clip, wtype):
    """-> (the clip's name for the weapon, {file: bytes} to add)."""
    from . import animretarget as R
    bones = skel_bones(s, wtype)
    if not bones:
        raise ValueError('the load screen has no weapon (%r) to animate' % wtype)
    want = 3 + 3 * len(bones)
    have = _channels(s, clip)
    if have not in (6, 9):
        raise ValueError('%s is not a weapon animation (a weapon clip has 6 or 9 channels)' % clip)
    if have == want:
        return clip, {}
    frames, _k, flags, w0c, rows = R.decode(_swat(s, clip + '.anim'))
    rows = [(r + [0.0] * (want - len(r)))[:want] for r in rows]
    new = '%s_%s' % (clip, wtype)
    return new, {new + '.anim': R.encode_cm2(frames, flags, w0c, rows)}


def apply(s, archive, code=None, loop=None, end=None, name=None, own_pose=False, weapon=None, wanims=None,
          pose_weapon=True, scene=None, lines=None, line_gap=0.0, line_scale=0.0, extras=None):
    """The level's load screen: any human character (code; own_pose: one of the game's seven with its own pose and
    weapon), any body animation as the loop / end, any name. A clip made for another skeleton is rebuilt for the
    character's and added to the level's .dat folder with the .lsh (Sync puts them in the game). extras: {'chars':
    [...], 'props': [...]} (get_extras' form): more characters and props (each character's clip fitted the same way).
    -> info."""
    if not is_single_player(archive):
        raise ValueError('only single player levels have a load screen character')
    fname, text = read(s, archive)
    if text is None:
        raise ValueError('%s has no load show file (.lsh)' % archive)
    out = text
    vals = {}
    pl = poses(s)
    cur = _values(text)
    dst = (code or cur.get('CharacterType') or '').lower()
    if code:
        # (2026-12-02: any character again. The crash and garbage after perfnew's load screen were not the load screen
        # character's: the working disc's perfnew mrd_lods.rsc had five other characters' textures added -- the PS2's
        # video memory overflowed -- and its Xbox conversion dropped the face morphs, MPH0 -- the game closed at the
        # first talking scene. The conversion keeps them now: modconvert.carry_morphs.)
        if not _human(skel_bones(s, char_skel(s, dst) or '')):
            raise ValueError('%s is not a character the load screen can show' % code)
        if own_pose and dst in presets(s):
            out = set_character_text(out, presets(s)[dst]['block'])
            cur = _values(out)
        else:
            vals['CharacterType'] = dst
    new_loop, new_end = loop, end
    loop = loop or base_clip(s, cur.get('CharacterAnimLoop', ''))
    end = end or base_clip(s, cur.get('CharacterAnimLoopEnd', ''))
    # The weapon: the game needs one, with animations (checked in PCSX2 2026-12-02: "<none>" weapon animations
    # crashed the load screen, no weapon at all froze it). A load screen pose brings its own; any other clip keeps
    # the weapon the screen has (or the one picked: `weapon`, a pose's loop name), playing that pose's motion.
    wp = pl.get(weapon) if weapon else None
    if weapon and wp is None:
        raise ValueError('%r is not one of the load screen weapons' % weapon)
    if wp is not None:
        vals.update({k: wp['values'][k] for k in LOOP_KEYS + END_KEYS
                     if k in wp['values'] and k not in ('CharacterAnimLoop', 'CharacterAnimLoopEnd')})
    else:
        if new_loop in pl and pose_weapon:
            vals.update({k: pl[new_loop]['values'][k] for k in LOOP_KEYS if k in pl[new_loop]['values']})
        ep = next((p for p in pl.values() if p['end'] == new_end), None) if new_end else None
        lp = pl.get(loop)
        if pose_weapon and ep is not None and (lp is None or ep['weapons'] == lp['weapons']):
            vals.update({k: ep['values'][k] for k in END_KEYS if k in ep['values']})
    add = {}
    for key, clip in (('CharacterAnimLoop', loop), ('CharacterAnimLoopEnd', end)):
        use, files = fitted(s, clip, dst)
        vals[key] = use
        add.update(files)
    # the weapon's own animations, picked by themselves (after the pose / weapon above set the weapon)
    wtype = (vals.get('WeaponType') or cur.get('WeaponType') or '').lower()
    dual = (vals.get('WeaponAnimLoopLH', cur.get('WeaponAnimLoopLH', '<none>')) not in _NONE)
    for slot, clip in (wanims or {}).items():
        key = WEAPON_SLOTS.get(slot)
        if not key or not clip:
            continue
        if key.endswith('LH') and not dual:
            raise ValueError('the left hand has no weapon: pick a two-pistol weapon first')
        use, files = fitted_weapon(s, clip, wtype)
        vals[key] = use
        add.update(files)
    if scene:
        vals.update(scene_values(_values(out), scene))
    if name is not None:
        name = name.strip()
        if not NAME_RE.match(name):
            raise ValueError('a name of 1-40 letters, digits, spaces and . , \' ! ? & -')
        vals['CharacterDisplayName'] = name.replace(' ', '_')
    out = set_keys(out, vals)
    if lines is not None:                                     # the extra lines under the name (2026-12-09)
        out = set_lines_text(out, lines, line_gap or 0.0, line_scale or 0.0)
    if extras is not None:                                    # more characters and props (2026-12-18)
        chars = []
        for k, c in enumerate(extras.get('chars') or []):
            ccode = str(c.get('code') or '').lower()
            if not _human(skel_bones(s, char_skel(s, ccode) or '')):
                raise ValueError('character %d: %s is not a character the load screen can show' % (k + 1, ccode))
            use, files = fitted(s, base_clip(s, str(c.get('anim') or '')), ccode)
            add.update(files)
            chars.append(dict(c, code=ccode, anim=use))
        who = [(vals.get('CharacterType') or _values(out).get('CharacterType') or '').lower()] + [c['code'] for c in chars]
        for k, p in enumerate(extras.get('props') or []):      # a bone its owner has (the hand is wrist_r, not hand_r)
            bone, owner = str(p.get('bone') or '').lower(), int(_f(p.get('owner')))
            if bone and 0 <= owner < len(who):
                have = [b.lower() for b in skel_bones(s, char_skel(s, who[owner]) or '') or []]
                if have and bone not in have:
                    raise ValueError('prop %d: %s has no bone %s (its hands are wrist_r and wrist_l, its head is head)'
                                     % (k + 1, who[owner], bone))
        out = set_extras_text(out, chars, extras.get('props') or [])
    # another character than the level's own: the level's own one's model loaded too (its player's face morphs)
    shown = (vals.get('CharacterType') or _values(out).get('CharacterType') or '').lower()
    own = stock_char(s, archive)
    # 2026-12-02: loading the level's own character's model as well made the PS2 worse (video memory overflowed:
    # garbage blocks all over the level) and did not give the Xbox's player its face morphs -- switched off; a save
    # takes the key out again
    out = set_keep(out, '')
    label = 'Load screen: %s' % archive
    if add:
        # 2026-12-19: through the side that is picked (doorwork._put: new files too). This always wrote the Xbox's way,
        # so with Game: PS2 and Sync edits off a clip rebuilt for another skeleton, and the .lsh naming it, went into
        # the Xbox's own files only and the PS2 kept the old load screen
        from .doorwork import _put
        grp = s.journal.new_group()
        for fn, data in add.items():
            _put(s, archive, fn, data, label, grp)
        _put(s, archive, fname, out.encode('latin-1'), label, grp)
    elif out != text:
        s.write(archive, fname, out.encode('latin-1'), label)
    return dict(info(s, archive), rebuilt=sorted(f for f in add if f.endswith('.anim')))


def base_weapon_clip(clip):
    """A converted weapon clip ("ptl_chr_load_a_rfl") -> the clip it was made from."""
    stem, _, tail = (clip or '').rpartition('_')
    return stem if stem and tail in ('ptl', 'rfl', 'knf', 'bsh', 'bay') else (clip or '')


def set_anims(s, archive, loop, end):
    return apply(s, archive, loop=loop, end=end)


def anim_info(s, text):
    v = _values(text)
    pl = poses(s)
    cur_w = next((k for k, p in pl.items() if p['values'].get('WeaponAnimLoopRH') == v.get('WeaponAnimLoopRH')), '')
    return {'anim_loop': base_clip(s, v.get('CharacterAnimLoop', '')),
            'anim_end': base_clip(s, v.get('CharacterAnimLoopEnd', '')),
            'display_name': v.get('CharacterDisplayName', '').replace('_', ' '),
            'weapon': cur_w,
            'scene': scene_fields(text),
            'face': char_face(s, v.get('CharacterType', '')),
            'weapon_type': v.get('WeaponType', ''),
            'dual': v.get('WeaponAnimLoopLH', '<none>') not in _NONE,
            'wanims': {slot: base_weapon_clip(v.get(key, '')) for slot, key in WEAPON_SLOTS.items()},
            'weapons': [{'pose': k, 'name': p['name'], 'type': p['values'].get('WeaponType', ''),
                         'dual': p['weapons'][1]} for k, p in sorted(pl.items(), key=lambda kv: kv[1]['weapons'])]}


# ------------------------------------------------------------------------------------------------ the scene
# Every other LoadShowData key, for Level > Load screen's scene editor: the camera shots (five, each a field of view,
# distance, azimuth, incline, turn of the character, height offset and how long it holds), the light, the sky (sun,
# horizon, clouds), how the name is drawn, the fades and the effects. Numbers only (a key's values as the file has
# them: one, or several on the line); the character, its animations and weapon have their own sections above.

SCENE_GROUPS = (
    ('Camera shots', ('FieldOfView[', 'Distance[', 'Azimuth[', 'Incline[', 'RotateY[', 'OffsetY[', 'HoldTime[')),
    ('Light', ('LightDiffuse', 'LightDirection', 'BackgroundColor', 'MotionBlur')),
    ('Sun and horizon', ('SunStartLocation', 'SunEndY', 'SunColor', 'SunColorEnd', 'SunApproachSpeed',
                         'HorizonHeight', 'HorizonColor', 'HorizonOnTop', 'Complexity', 'Radius')),
    ('Clouds', ('CloudColor', 'CloudY', 'CloudVel[', 'CloudScale[', 'CloudLocation[', 'CloudScaleVector[')),
    ('Name', ('CharacterDisplayNamePos', 'CharacterDisplayNameScale', 'CharacterDisplayNameShowTime',
              'CharacterDisplayNameFadeTime', 'CharacterDisplayNameColor', 'CharacterDisplayNameAfterFilmFxToggle')),
    ('Holsters', ('HolsterOffsetRH', 'HolsterEulersRH', 'HolsterOffsetLH', 'HolsterEulersLH')),
    ('Fades', ('PreLoadFadeTime', 'PostLoadFadeTime', 'ReplayFadeOutTime', 'FadeOutColor', 'ThreeTwoPulldown')),
    ('Bullets', ('CoolScreenTime', 'BulletWidth', 'BulletHeight', 'CylinderX', 'CylinderY', 'bulletPosX',
                 'bulletPosY')),
)
_NUM_RE = re.compile(r'^-?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?$')


def _group_of(key):
    for g, prefixes in SCENE_GROUPS:
        if any(key == p or (p.endswith('[') and key.startswith(p)) or (not p.endswith('[') and key.startswith(p)
               and key[len(p):].isdigit()) for p in prefixes):
            return g
    return None


def scene_fields(text):
    """[{key, group, values}] of the load show's scene keys, in the file's order."""
    out = []
    for line in (text or '').splitlines():
        parts = line.split()
        if len(parts) < 2 or parts[0] == KEY:
            continue
        g = _group_of(parts[0])
        if g and all(_NUM_RE.match(v) for v in parts[1:]):
            out.append({'key': parts[0], 'group': g, 'values': parts[1:]})
    return out


def scene_values(cur, scene):
    """{key: 'v1\tv2'} for set_keys from {key: [numbers]} -- only keys the file has, as many numbers as it has."""
    out = {}
    for key, vals in (scene or {}).items():
        if key not in cur or not _group_of(key):
            raise ValueError('%s is not a scene setting of this load screen' % key)
        have = cur[key].split()
        vals = [str(v).strip() for v in (vals if isinstance(vals, (list, tuple)) else [vals])]
        if len(vals) != len(have):
            raise ValueError('%s takes %d number(s)' % (key, len(have)))
        for v in vals:
            if not _NUM_RE.match(v):
                raise ValueError('%s: %r is not a number' % (key, v))
        # whole numbers stay whole (Complexity, the toggles), the rest as the game writes them
        out[key] = ' \t'.join(v if '.' not in h else '%f' % float(v) for v, h in zip(vals, have))
    return out


# ------------------------------------------------------------------------------- the load screen's sounds
# (2026-12-18, asked: "change the sounds of load screens") A load screen sounds by its animations: each clip's .animsnd
# is a list of keyframes, the frame and the sound -- Value the sound list (snd_<n>.csv: 0 the game's own, 100 the
# level's reserved ones ...), Value2 its Code there (chr_load_a: list 0, 33/34 gun movement, 35 gun catch). Edited, a
# load screen's clip is copied as "<clip>_snd" into the level's .dat folder with its own sounds (other levels keep theirs),
# as a clip rebuilt for another skeleton is; one that is already the level's own copy gets its sounds changed in place.
SOUND_SLOTS = (('CharacterAnimLoop', 'Character loop'), ('CharacterAnimLoopEnd', 'Character end'),
               ('WeaponAnimLoopRH', 'Weapon loop'), ('WeaponAnimLoopEndRH', 'Weapon end'),
               ('WeaponAnimLoopLH', 'Left weapon loop'), ('WeaponAnimLoopEndLH', 'Left weapon end'))
SOUND_LISTS = (0, 1, 2, 3, 4, 5, 6, 7, 8, 100)      # offered first; any other list can be typed


def parse_animsnd(data):
    """[{frame, list, code}] of an .animsnd."""
    text = (data or b'').decode('latin-1') if isinstance(data, (bytes, bytearray)) else (data or '')

    def row(key):
        m = re.search(r'^\s*%s\s+([^\n]*)$' % key, text, re.M)
        return [float(v) for v in m.group(1).split()] if m else []
    fr, va, v2 = row('Frame'), row('Value'), row('Value2')
    n = min(len(fr), len(va), len(v2))
    return [{'frame': int(round(fr[i])), 'list': int(round(va[i])), 'code': int(round(v2[i]))} for i in range(n)]


def write_animsnd(events):
    """An .animsnd as the game's own are written."""
    ev = sorted(({'frame': int(e['frame']), 'list': int(e['list']), 'code': int(e['code'])} for e in events),
                key=lambda e: e['frame'])
    if not ev:
        return b'NumKeyframes 0\nanimsnd {\n  Frame \n  Value \n  Value2 \n}\n'
    j = lambda vals: ' '.join(vals) + ' '
    return ('NumKeyframes %d\nanimsnd {\n  Frame %s\n  Value %s\n  Value2 %s\n}\n' % (
        len(ev), j(str(e['frame']) for e in ev), j('%f' % e['list'] for e in ev), j('%f' % e['code'] for e in ev))).encode()


def sound_list(s, num):
    """[{code, name, note, bd, index}] of one sound list (snd_<num>.csv, its PS2 rows; a code once, its first sound)."""
    import csv
    import io
    try:
        raw = _swat(s, 'snd_%02d.csv' % num if num < 10 else 'snd_%d.csv' % num)
    except KeyError:
        return []
    idx = {}
    try:
        from .studio import _data_editor_for
        de = _data_editor_for(s)
        from .dataeditor_more import more as _more
        idx = _more(de)._sound_index()['by_name'] if de is not None else {}
    except Exception:                                           # noqa: BLE001
        idx = {}
    out, seen = [], set()
    for f in csv.reader(io.StringIO(raw.decode('latin-1'))):
        if len(f) < 2 or not f[0] or f[0].startswith('#') or f[0] in ('SAMPLES', 'MaxCode'):
            continue
        try:
            code = int(f[1])
        except ValueError:
            continue
        plat = f[16].strip().upper() if len(f) > 16 else ''
        if plat == 'XBOX' or code in seen:
            continue
        seen.add(code)
        note = (f[15] if len(f) > 15 and f[15] not in ('0', '') else (f[17] if len(f) > 17 else '')).strip()
        hit = (idx.get(f[0].lower()) or [None])[0]
        out.append({'code': code, 'name': f[0], 'note': note, 'bd': hit['bd'] if hit else '', 'index': hit['index'] if hit else -1})
    return sorted(out, key=lambda r: r['code'])


def _clip_file(s, archive, name):
    """A clip's file: the level's own copy first, then SWAT.DAT's -> (bytes, 'level' | 'swat') or (None, None)."""
    from .studio import _level_file_any
    try:
        data = _level_file_any(s, archive, name)
    except Exception:                                           # noqa: BLE001
        data = None
    if data is not None:
        try:
            if data != _swat(s, name):
                return data, 'level'
        except KeyError:
            return data, 'level'
    try:
        return _swat(s, name), 'swat'
    except KeyError:
        return data, ('level' if data is not None else None)


def sounds_info(s, archive):
    """{slots: [{key, title, clip, events: [{frame, list, code, name, note, bd, index}]}], lists: {num: [...]}}."""
    _fname, text = read(s, archive)
    if text is None:
        raise ValueError('%s has no load show file (.lsh)' % archive)
    v = _values(text)
    lists, slots = {}, []
    for key, title in SOUND_SLOTS:
        clip = (v.get(key) or '').strip('"')
        if clip.lower() in _NONE:
            continue
        data, _where = _clip_file(s, archive, clip + '.animsnd')
        evs = parse_animsnd(data) if data else []
        for e in evs:
            if e['list'] not in lists:
                lists[e['list']] = sound_list(s, e['list'])
            hit = next((r for r in lists[e['list']] if r['code'] == e['code']), None)
            e.update(name=hit['name'] if hit else '?', note=hit['note'] if hit else '', bd=hit['bd'] if hit else '',
                     index=hit['index'] if hit else -1)
        slots.append({'key': key, 'title': title, 'clip': clip, 'events': evs, 'has_file': data is not None})
    for n in SOUND_LISTS:
        if n not in lists:
            lists[n] = sound_list(s, n)
    return {'archive': archive, 'slots': slots, 'lists': {str(k): r for k, r in sorted(lists.items())}}


def set_sounds(s, archive, key, events):
    """The sounds of one of the load screen's clips (SOUND_SLOTS key): a level copy "<clip>_snd" with them, or the
    level's own copy changed. -> sounds_info."""
    if key not in dict(SOUND_SLOTS):
        raise ValueError('%r is not one of the load screen animations' % key)
    for e in events:
        f, l, c = int(e['frame']), int(e['list']), int(e['code'])
        if f < 0 or l < 0 or c < 0:
            raise ValueError('a frame, a sound list and a sound number are 0 or more')
    fname, text = read(s, archive)
    if text is None:
        raise ValueError('%s has no load show file (.lsh)' % archive)
    clip = (_values(text).get(key) or '').strip('"')
    if clip.lower() in _NONE:
        raise ValueError('that animation is not on this load screen')
    from .doorwork import _put                                 # new or not, either console (the mod / the disc)
    label, grp = 'Load screen sounds: %s' % archive, s.journal.new_group()
    if clip.lower().endswith('_snd') or _is_level_copy(s, clip):
        _put(s, archive, clip + '.animsnd', write_animsnd(events), label, grp)
        return sounds_info(s, archive)
    new = clip + '_snd'
    anim, _w = _clip_file(s, archive, clip + '.anim')
    if anim is None:
        raise ValueError('%s.anim is not in the game' % clip)
    _put(s, archive, new + '.anim', anim, label, grp)
    _put(s, archive, new + '.animsnd', write_animsnd(events), label, grp)
    # the load show's change in a group of its own, after the new files': one undo puts the level's own clip back on
    # its load screen (a new file has no earlier copy to go back to, and a group with one could not be undone at all)
    _put(s, archive, fname, set_keys(text, {key: new}).encode('latin-1'), label, s.journal.new_group())
    return sounds_info(s, archive)


def _is_level_copy(s, clip):
    """A clip the Studio made for one level's load screen (rebuilt for another skeleton or weapon): not in SWAT.DAT."""
    try:
        _swat(s, clip + '.anim')
        return False
    except KeyError:
        return True


# ------------------------------------------------------------------------------------------------ more characters, props
# (2026-12-18) Extra1..4 (more characters) and Prop1..8 (models), one text value each, in the main character's own
# space (metres, y up):  ExtraN "<code>,<loop animation>,<x>,<y>,<z>,<turn degrees>[,<phase 0..1>[,<scale>]]"
#                        PropN  "<model>,<x>,<y>,<z>,<pitch>,<turn>,<roll>[,<scale>[,<owner 0 main / 1-4>[,<bone>]]]"
# The PS2 reads them with the "loadhold" code mod (codemods_loadextras.py, C in 03_Tools/ps2code/loadextras); the
# Xbox's .xlsh is left without them.
EXTRA_RE = re.compile(r'^[ \t]*(Extra|Prop)(\d+)[ \t]+(\S*)[^\n]*\n?', re.M)
NAME_OK = re.compile(r'^[A-Za-z0-9_]{1,39}$')


def _f(v, default=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def get_extras(text):
    """{'chars': [{code, anim, pos [x,y,z], turn, phase, scale}], 'props': [{model, pos, rot [pitch, turn, roll], scale,
    owner, bone}]} of a load show file (in their slot order; empty slots left out)."""
    chars, props = {}, {}
    for m in EXTRA_RE.finditer(text or ''):
        kind, k, v = m.group(1), int(m.group(2)), m.group(3).split(',')
        if kind == 'Extra' and len(v) >= 2 and v[0] and v[1]:
            g = lambda i, d=0.0: _f(v[i], d) if len(v) > i else d       # noqa: E731
            chars[k] = {'code': v[0], 'anim': v[1], 'pos': [g(2), g(3), g(4)], 'turn': g(5), 'phase': g(6),
                        'scale': g(7, 1.0)}
        elif kind == 'Prop' and v and v[0]:
            g = lambda i, d=0.0: _f(v[i], d) if len(v) > i else d       # noqa: E731
            props[k] = {'model': v[0], 'pos': [g(1), g(2), g(3)], 'rot': [g(4), g(5), g(6)], 'scale': g(7, 1.0),
                        'owner': int(g(8)), 'bone': v[9] if len(v) > 9 else ''}
    return {'chars': [chars[k] for k in sorted(chars) if 1 <= k <= 4],
            'props': [props[k] for k in sorted(props) if 1 <= k <= 8]}


def set_extras_text(text, chars, props):
    """The load show text with its extra characters and props set (the old ones taken out first)."""
    from . import codemods_loadextras as LX
    chars, props = list(chars or []), list(props or [])
    if len(chars) > LX.NX:
        raise ValueError('at most %d more characters on a load screen' % LX.NX)
    if len(props) > LX.NP:
        raise ValueError('at most %d props on a load screen' % LX.NP)
    lines = []
    for k, c in enumerate(chars):
        for key in ('code', 'anim'):
            if not NAME_OK.match(str(c.get(key) or '')):
                raise ValueError('character %d: a %s of letters, digits and _ (got %r)' % (k + 1, key, c.get(key)))
        lines.append('Extra%d %s' % (k + 1, LX.extra_text(c['code'], c['anim'], c.get('pos') or (0, 0, 0),
                                                         _f(c.get('turn')), _f(c.get('phase')),
                                                         _f(c.get('scale'), 1.0) or 1.0)))
    for k, p in enumerate(props):
        if not NAME_OK.match(str(p.get('model') or '')):
            raise ValueError('prop %d: a model name of letters, digits and _ (got %r)' % (k + 1, p.get('model')))
        bone = str(p.get('bone') or '')
        if bone and not NAME_OK.match(bone):
            raise ValueError('prop %d: a bone name of letters, digits and _ (got %r)' % (k + 1, bone))
        owner = int(_f(p.get('owner')))
        if not 0 <= owner <= len(chars):
            raise ValueError('prop %d: carried by character %d, which is not there' % (k + 1, owner))
        lines.append('Prop%d %s' % (k + 1, LX.prop_text(p['model'], p.get('pos') or (0, 0, 0),
                                                       p.get('rot') or (0, 0, 0), _f(p.get('scale'), 1.0) or 1.0,
                                                       owner, bone)))
    out = EXTRA_RE.sub('', text)
    if not lines:
        return out
    m = re.search(r'^([ \t]*)CharacterType[ \t][^\n]*\n', out, re.M) or \
        re.search(r'^([ \t]*)CharacterDisplayName[ \t][^\n]*\n', out, re.M)
    if not m:
        raise ValueError('this load show file has no character lines')
    nl = '\r\n' if '\r\n' in out else '\n'
    return out[:m.end()] + ''.join('%s%s %s' % (m.group(1), x, nl) for x in lines) + out[m.end():]


def extras_by_archive(s):
    """{archive base name: get_extras(...)} of every single player level whose load screen has more characters or
    props."""
    out = {}
    for a in archives(s):
        try:
            _n, text = read(s, a)
        except Exception:                                       # noqa: BLE001
            continue
        ex = get_extras(text or '')
        if ex['chars'] or ex['props']:
            out[a.split('/')[-1][:-4].lower()] = ex
    return out


def actor_files(s, code, clip):
    """What the preview needs to draw an extra character: {code, model, skel, clip, clip_skel} (file names)."""
    code = (code or '').lower()
    skel = char_skel(s, code) if code else None
    clip = base_clip(s, clip or '') if clip else ''
    cs = anim_skel(s, clip) if clip else None
    return {'code': code, 'model': code + '_lods.rsc' if code else '', 'skel': skel + '.skel' if skel else '',
            'clip': clip + '.anim' if clip else '', 'clip_skel': cs + '.skel' if cs else ''}


def prop_models(s):
    """Models a load screen prop can be: every <stem>_lods.rsc in SWAT.DAT that is not a character's
    [{model: '<stem>_lod_01', file, skel ('' : one bone, no skeleton file)}]."""
    key = ('props', id(_discs(s)), id(_working(s)), tuple(sorted(_mod_swat_names(s))), _fresh(s))
    if key in _cache:
        return _cache[key]
    names = {n.lower() for n in _swat_names(s)}
    chars = {n[:-3] for n in names if n.endswith('.cr')}
    out = []
    for n in sorted(names):
        if not n.endswith('_lods.rsc'):
            continue
        stem = n[:-9]
        if stem in chars:
            continue
        out.append({'model': stem + '_lod_01', 'file': stem + '_lods.rsc',
                    'skel': stem + '.skel' if stem + '.skel' in names else ''})
    _cache[key] = out
    return out


# ------------------------------------------------------------------------------------------------ the PS2's memory
# (2026-12-19) The extras are loaded into the PS2 game's one 19,153 KB heap before the level and stay there until the
# level is left (then the whole heap is emptied: nothing piles up). A level that runs the heap out never finishes
# loading. PS2_PEAK: the most each chapter used while loading, measured in PCSX2 from the story book (the archive's
# chapter: used KB at the peak); PS2_COST: what a thing takes beside its bundle, measured with lx_cost.
PS2_HEAP = 19153
PS2_KEEP = 250                                                   # left free, for what a level makes while it plays
PS2_PEAK = {'traingoo': 16663, 'perfnew': 16438, 'hng': 16810, 'sher70': 17705, 'traincar': 14959, 'tomb': 16952,
            'ghost': 13890, 'shernite': 17335, 'tomb2': 16647, 'bomb': 17168, 'tomb3': 16721, 'gunsmoke': 16488,
            'cemetery': 14406, 'tomb4': 16789, 'ranch': 18318, 'barfight': 18745, 'bridge': 17946, 'coach': 14366,
            'woods': 16889, 'core': 16486, 'corenew': 10677, 'msn': 14164, 'msncyn': 16563, 'fort': 16679, 'train':
            15756, 'trainend': 12213, 'tomb5': 17229, 'roydusk6': 16944, 'royfina7': 17836, 'mans': 15237,
            'mansintb': 17164}
PS2_COST = {'char': 130, 'prop': 320}
PS2_LOADED = {'rfl', 'ptl', 'bow', 'bsh', 'bay', 'knf', 'book'}  # in memory already: they took nothing


def ps2_room(s, archive, extras):
    """{need, spare (KB), over, level} of a level's extras on the PS2, or None when the level was not measured."""
    base = archive.split('/')[-1][:-4].lower()
    peak = PS2_PEAK.get(base)
    if not peak:
        return None

    def size(name):
        try:
            return len(_swat(s, name)) / 1024.0
        except Exception:                                       # noqa: BLE001
            return 0.0
    need, seen = 0.0, set()
    for c in (extras or {}).get('chars') or []:
        need += size(str(c.get('code') or '').lower() + '_lods.rsc') + PS2_COST['char']
    for p in (extras or {}).get('props') or []:
        stem = re.sub(r'_lod_\d\d$', '', str(p.get('model') or '').lower())
        if stem not in PS2_LOADED and stem not in seen:             # (one model is loaded once)
            seen.add(stem)
            need += size(stem + '_lods.rsc') + PS2_COST['prop']
    # a level whose own model bundle the mod made bigger has that much less
    grown = 0.0
    try:
        stem = 'lvl_' + base + '.rsc'
        from .studio import _level_file_any
        now = _level_file_any(s, archive, stem)
        was = s.vanilla.archive(archive).read(stem)
        if now and was:
            grown = max(0.0, (len(now) - len(was)) / 1024.0)
    except Exception:                                           # noqa: BLE001
        pass
    spare = PS2_HEAP - peak - grown - PS2_KEEP
    return {'need': int(round(need)), 'spare': int(round(spare)), 'over': need > spare, 'level': base}
