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

KEY = 'MinLoadTime'
MAX_SECONDS = 120.0
_KEY_RE = re.compile(r'^[ \t]*%s[ \t]+(\S+)[^\n]*\n?' % KEY, re.M)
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


def info(s, archive):
    name, text = read(s, archive)
    if not is_single_player(archive):
        return {'archive': archive, 'single': False,
                'note': 'Only single player levels: a Showdown map keeps the game\'s own load screen.'}
    if text is None:
        return {'archive': archive, 'single': True, 'file': name, 'note': 'This level has no load screen file (.lsh).'}
    char = re.search(r'^\s*CharacterDisplayName\s+(.+?)\s*$', text, re.M)
    return {'archive': archive, 'single': True, 'file': name, 'seconds': min_time(text),
            'show_length': show_length(text), 'max': MAX_SECONDS,
            'character': char.group(1) if char else ''}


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
