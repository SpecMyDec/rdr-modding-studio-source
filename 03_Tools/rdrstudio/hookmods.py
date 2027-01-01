"""Script Hooks: the code the Studio puts into the game by itself, each one switched on or off per game (the Script
Hooks tab), and the trainer's controller mapping. The second lineup, its background, own textures and Coliseum are
always on (FORCED: not listed, and an "off" left from an older Studio is ignored).

PS2: the Data Editor's build adds a hook script to the working disc's executable when it is on (the second lineup and
its background, own textures, Coliseum when the mod needs them: dataeditor.lineup_wanted; the trainer whenever it is
on, with the combos mapped here: codemods.controls).
Xbox: the recomp has them built in (RDR-XBERecomp src/game/lineup.cpp, alttex.cpp, trainer.cpp, src/app/trainer.cpp);
rdrstudio_hooks.cfg in the recomp's mods\\RDR Modding Studio folder names the ones switched off ("disabled <id>") and
the trainer's controls ("control <action> <buttons>"), which those hooks read.

Settings: data_editor/hook_mods.json {"off": {"ps2": [ids], "xbox": [ids]}, "controls": {action: "R3+TRIANGLE"}}.
"""
from __future__ import annotations

import json
import os

PLATFORMS = ('ps2', 'xbox')

# id, title, what it does, on the PS2, on the Xbox
HOOKS = [
    ('trainer', 'Trainer',
     'Noclip, Freeze World, Camera Lock, Slow-Mo and Turbo (PS2) / Free Cam (Xbox), switched on and off in play with the '
     'controller combos below. Flying: the left stick moves, Up / Down rise and sink, Fast / Slow change the speed. '
     'PS2 level select: in the story book every chapter can be opened and started (left / right turn the pages).',
     True, True),
    ('lineup2', 'Second Showdown lineup',
     'A second page on the Showdown character select for the characters on lineup 2; L1 / R1 (Xbox: the bumpers or '
     'triggers, 1 / 2, Q / E) pan between the two.', True, True),
    ('lineup2bg', 'Second lineup background',
     'Lineup 2 uses its own background (ui_characterlineup2l24b / r24b) instead of lineup 1\'s.', True, True),
    ('alttex', 'Own textures for players 2-4',
     'Players 2, 3 and 4 who pick a character with several textures wear their own version of each one (the Showdown '
     'editor\'s alternate looks); one with none keeps the character\'s own textures instead of being drawn wrong.',
     True, True),
    ('colseum', 'Coliseum on the PS2',
     'The Xbox-only Showdown stage The Coliseum is offered on the PS2 (the game turns it down by name). The Xbox game '
     'has it already.', True, False),
    ('loadhold', 'Load screen time',
     'A single player level\'s load screen plays for at least the time set in Level > Load screen, so its animation '
     'can be seen through (the level still waits for its own loading).', True, True),
    ('unlocknew', 'Unlock added maps and characters',
     'Showdown maps and characters mods add are unlocked on every profile (a save made before them has no unlock '
     'for them, so they would stay hidden).', True, True),
]
HOOK_IDS = [h[0] for h in HOOKS]
# the trainer on the PS2: these code mods (codemods.py) on the working disc's executable
TRAINER_KEYS = ('noclip', 'freeze', 'camlock', 'slowmo', 'turbo', 'levelsel')

# action, label, on the PS2, on the Xbox, default (the PS2 trainer's own)
CONTROLS = [
    ('noclip', 'Noclip on / off', True, True, 'L3+R3'),
    ('freeze', 'Freeze World on / off', True, True, 'R3+TRIANGLE'),
    ('camlock', 'Camera Lock on / off', True, True, 'R3+CIRCLE'),
    ('slowmo', 'Slow-Mo on / off', True, False, 'R3+SQUARE'),
    ('turbo', 'Turbo on / off', True, False, 'R3+CROSS'),
    ('freecam', 'Free Cam on / off', False, True, 'R3+SQUARE'),
    ('up', 'Fly up', True, True, 'CROSS'),
    ('down', 'Fly down', True, True, 'SQUARE'),
    ('fast', 'Fly fast (4x)', True, True, 'R2'),
    ('slow', 'Fly slow (1/4x)', True, True, 'L2'),
]
CONTROL_IDS = [c[0] for c in CONTROLS]
# PS2 name -> Xbox name, for the tab
BUTTONS = [('CROSS', 'A'), ('CIRCLE', 'B'), ('SQUARE', 'X'), ('TRIANGLE', 'Y'), ('L1', 'LB'), ('R1', 'RB'),
           ('L2', 'LT'), ('R2', 'RT'), ('L3', 'LS click'), ('R3', 'RS click'), ('SELECT', 'Back'), ('START', 'Start'),
           ('UP', 'D-pad up'), ('DOWN', 'D-pad down'), ('LEFT', 'D-pad left'), ('RIGHT', 'D-pad right')]
BUTTON_NAMES = [b[0] for b in BUTTONS]
XBOX_FILE = 'rdrstudio_hooks.cfg'


def _path(de):
    return os.path.join(de.home, 'hook_mods.json')


def _load(de):
    try:
        d = json.load(open(_path(de), encoding='utf-8'))
    except (OSError, ValueError):
        d = {}
    off = d.get('off')
    if not isinstance(off, dict):                               # the first version: one list for both games
        old = list(d.get('disabled', []))
        off = {'ps2': old, 'xbox': list(old)}
    controls = d.get('controls') if isinstance(d.get('controls'), dict) else {}
    return {'off': {p: list(off.get(p, [])) for p in PLATFORMS}, 'controls': controls,
            'seamless': bool(d.get('seamless'))}


def _save(de, d):
    os.makedirs(de.home, exist_ok=True)
    with open(_path(de), 'w', encoding='utf-8') as f:
        json.dump({'off': {p: sorted(set(d['off'][p])) for p in PLATFORMS}, 'controls': d['controls'],
                   'seamless': bool(d.get('seamless'))}, f, indent=1)


# always on, not shown in the tab (the user's call, 2026-11-17): what a mod needs to show its characters and maps
FORCED = ('lineup2', 'lineup2bg', 'alttex', 'colseum')


def disabled(de, platform='ps2'):
    return set(_load(de)['off'][platform]) - set(FORCED)


def norm_combo(spec):
    """'r3 + triangle' -> 'R3+TRIANGLE'; ValueError for a name that is not a button."""
    names = [n.strip().upper() for n in str(spec).split('+') if n.strip()]
    if not names:
        raise ValueError('pick at least one button')
    bad = [n for n in names if n not in BUTTON_NAMES]
    if bad:
        raise ValueError('not a button: %s' % ', '.join(bad))
    seen = []
    for n in names:
        if n not in seen:
            seen.append(n)
    return '+'.join(seen)


def controls(de):
    """{action: 'R3+TRIANGLE'}: the mapping, the defaults where none is set."""
    mine = _load(de)['controls']
    out = {}
    for a, _l, _p, _x, default in CONTROLS:
        try:
            out[a] = norm_combo(mine.get(a, default))
        except ValueError:
            out[a] = default
    return out


def listing(de):
    d = _load(de)
    try:
        wanted = de.lineup_wanted(raw=True)
    except Exception:                                           # noqa: BLE001
        wanted = set()
    hooks = [{'id': i, 'title': t, 'text': x, 'ps2': p, 'xbox': b,
              'on': {'ps2': p and i not in disabled(de, 'ps2'), 'xbox': b and i not in disabled(de, 'xbox')},
              'wanted': i == 'trainer' or i in wanted or (i == 'unlocknew' and _adds(de))}
             for i, t, x, p, b in HOOKS if i not in FORCED]
    ctl = controls(de)
    return {'hooks': hooks,
            'controls': [{'id': a, 'label': l, 'ps2': p, 'xbox': x, 'combo': ctl[a], 'default': dflt}
                         for a, l, p, x, dflt in CONTROLS],
            'buttons': [{'ps2': a, 'xbox': b} for a, b in BUTTONS]}


def _adds(de):
    try:
        return bool(de.unlock_added_names())
    except Exception:                                           # noqa: BLE001
        return False


def set_enabled(de, hook, platform, on):
    if hook not in HOOK_IDS or hook in FORCED:
        raise ValueError('no script hook %r to switch' % hook)
    if platform not in PLATFORMS:
        raise ValueError('no game %r' % platform)
    d = _load(de)
    off = set(d['off'][platform])
    (off.discard if on else off.add)(hook)
    d['off'][platform] = sorted(off)
    _save(de, d)
    write_xbox(de)
    return listing(de)


# Remove load screens (Xbox) (2026-12-09): a single player level's end goes straight on to the next chapter (the
# recomp's src/game/seamless.cpp, "seamless" in rdrstudio_hooks.cfg: no results, save or shop screen) and the Xbox
# build makes every single player level's load show black (xboxmode: loadhold.blank_text), so what is left between
# two chapters is a short black screen while the next one loads.
def seamless(de):
    return _load(de)['seamless']


def set_seamless(de, on):
    d = _load(de)
    d['seamless'] = bool(on)
    _save(de, d)
    write_xbox(de)
    return bool(on)


def set_control(de, action, combo):
    if action not in CONTROL_IDS:
        raise ValueError('no trainer control %r' % action)
    d = _load(de)
    if combo in (None, '', 'default'):
        d['controls'].pop(action, None)
    else:
        d['controls'][action] = norm_combo(combo)
    _save(de, d)
    write_xbox(de)
    return listing(de)


def _room_spot(de, arc, room):
    """(x, y, z, reach) of the AI sub room box whose name hashes to `room`, in the archive's mods folder (or its .dat
    folder of the Xbox side), or None. A box_AISUBROOM_<type>_<name>_01 hashes <name>."""
    import re
    from .doorwork import name_hash
    try:
        room = int(room)
    except (TypeError, ValueError):
        return None
    parts = arc.lower().split('/')
    for base in (de.mods, os.path.join(de.home, 'xbox_only')):
        folder = os.path.join(base, *parts)
        if not os.path.isdir(folder):
            continue
        for fn in os.listdir(folder):
            if not fn.lower().endswith('.bxes'):
                continue
            try:
                text = open(os.path.join(folder, fn), encoding='latin-1').read()
            except OSError:
                continue
            for m in re.finditer(r'Box\s+box_AISUBROOM_[^_\s]+_(\S+?)_\d+\s*\{(.*?)\n\}', text, re.S):
                if name_hash(m.group(1)) != room:
                    continue
                body = m.group(2)
                w = re.search(r'width\s+(\S+)', body)
                d = re.search(r'depth\s+(\S+)', body)
                rows = re.findall(r'^\s*(-?[\d.]+)\s+(-?[\d.]+)\s+(-?[\d.]+)\s*$', body, re.M)
                if len(rows) < 4:
                    continue
                x, y, z = (float(v) for v in rows[3])
                hw = (float(w.group(1)) if w else 2.0) / 2 + 1.0
                hd = (float(d.group(1)) if d else 2.0) / 2 + 1.0
                # the game's own door there (a .sub SubLevel's Enter: its point and Dist) -- the swap reaches exactly as
                # far as the door does (2026-12-13: a 2.9 m reach around the room swapped the player 2.5 m out, where
                # the door itself did not run: the user had to press a second time)
                return _sub_enter_near([os.path.join(b, *parts) for b in (de.mods, os.path.join(de.home, 'xbox_only'))],
                                       x, z, hw, hd)
    return None


def _sub_enter_near(folders, x, z, hw, hd):
    """(x, y, z, dist) of a .sub SubLevel Enter point inside the box around (x, z) (the mod's .sub first), or None."""
    import re
    best = None
    for folder in folders:
        if best is not None or not os.path.isdir(folder):
            continue
        best = _sub_enter_in(folder, x, z, hw, hd)
    return best


def _sub_enter_in(folder, x, z, hw, hd):
    import re
    best = None
    for fn in os.listdir(folder):
        if not fn.lower().endswith('.sub'):
            continue
        try:
            text = open(os.path.join(folder, fn), encoding='latin-1').read()
        except OSError:
            continue
        for m in re.finditer(r'Enter\s*\{(.*?)\}', text, re.S):
            body = m.group(1)
            p = re.search(r'Pos\s+(\S+)\s+(\S+)\s+(\S+)', body)
            dd = re.search(r'Dist\s+(\S+)', body)
            if not p:
                continue
            ex, ey, ez = (float(v) for v in p.groups())
            if abs(ex - x) <= hw and abs(ez - z) <= hd:
                cand = (ex, ey, ez, float(dd.group(1)) if dd else 2.0)
                if best is None or (ex - x) ** 2 + (ez - z) ** 2 < (best[0] - x) ** 2 + (best[2] - z) ** 2:
                    best = cand
    return best


def write_xbox(de, folder=None):
    """The Xbox side: rdrstudio_hooks.cfg in the recomp's mods\\RDR Modding Studio folder (or `folder`)."""
    if folder is None:
        try:
            from .xboxmode import xbox as _xbox
            st = _xbox(de).state()
            folder = _xbox(de).out_dir(st['exe']) if st['exe_ok'] else None
        except Exception:                                       # noqa: BLE001
            folder = None
    if not folder:
        return
    os.makedirs(folder, exist_ok=True)
    off = disabled(de, 'xbox')
    ctl = controls(de)
    with open(os.path.join(folder, XBOX_FILE), 'w', encoding='utf-8') as f:
        f.write('# the RDR Modding Studio\'s Script Hooks (its Script Hooks tab); the recomp reads this\n')
        for i, _t, _x, _p, xb in HOOKS:
            if xb and i in off:
                f.write('disabled %s\n' % i)
        for a, _l, _p, xb, _d in CONTROLS:
            if xb:
                f.write('control %s %s\n' % (a, ctl[a]))
        if seamless(de):
            f.write('seamless\n')
        try:                                                    # Abilities: what the game's code decides
            from .abilities import xbox_lines as _ab_lines
            for line in _ab_lines(de):
                f.write(line + '\n')
        except Exception:                                       # noqa: BLE001
            pass
        try:                                                    # Weapons tab extras: fire rate, dismember, pierce
            from .weaponx import xbox_lines as _wx_lines
            from .survival import _xbox_game as _xg
            for line in _wx_lines(de, _xg(de)):
                f.write(line + '\n')
        except Exception:                                       # noqa: BLE001
            pass
        try:                                                    # Sub Area Links: a door's character proportions
            from .loadout import skel_all
            for _arc, rooms in sorted(skel_all(de.home).items()):
                for room, entry in sorted(rooms.items()):
                    typ, skel = entry[0], entry[1]
                    f.write('skelswap %s %s %s\n' % (room, typ, skel))
                    # the player rebuilt as that character (the recomp's charswap; it takes over from skelswap)
                    f.write('charswap %s %s\n' % (room, entry[2] if len(entry) > 2 and entry[2] else skel))
                    # where the door's room is (its AISUBROOM box): a press of the door's button near it counts as in
                    # it -- the game's own door prompt reaches past the small box (2026-12-13: the user pressed just
                    # outside Bounty Hunter's 1.8 m box, the door ran and no swap happened)
                    spot = _room_spot(de, _arc, room)
                    if spot:
                        f.write('doorspot %s %.3f %.3f %.3f %.2f\n' % ((room,) + spot))
        except Exception:                                       # noqa: BLE001
            pass
        try:                                                    # Showdown > Gamemodes: the modes' files (survival.py)
            from .survival import write_xbox as _sv_write
            _sv_write(de, folder)
        except Exception:                                       # noqa: BLE001
            pass
        try:                                                    # Sub Area Links: doors between sub areas (subdoors.py)
            from .subdoors import lines as _sd_lines
            for line in _sd_lines(de.home):
                f.write(line + '\n')
        except Exception:                                       # noqa: BLE001
            pass
        try:                                                    # Sub Area Links: a door's weapons (loadout.py)
            from .loadout import subarea_all
            for _arc, rooms in sorted(subarea_all(de.home).items()):
                for room, items in sorted(rooms.items()):
                    if items:
                        f.write('loadout %s %s\n' % (room, ';'.join('%s=%d' % (w, n) for w, n in items)))
        except Exception:                                       # noqa: BLE001
            pass
        try:                                                    # Level > Load screen: seconds per level archive
            from . import loadhold as _lh
            for arc, sec in sorted(_lh.holds(de.s).items()):
                f.write('loadhold %s %g\n' % (arc, sec))
            for arc, ll in sorted(_lh.lines_by_archive(de.s).items()):  # the lines under the name (LoadShowLines)
                for line in ll['lines']:
                    f.write('loadline %s %s\n' % (arc, line.replace(' ', '_')))
                if ll['gap']:
                    f.write('loadlinegap %s %g\n' % (arc, ll['gap']))
                if ll['scale']:
                    f.write('loadlinescale %s %g\n' % (arc, ll['scale']))
            from . import codemods_loadextras as _lx       # more characters and props (game/load_extras.cpp)
            for arc, ex in sorted(_lh.extras_by_archive(de.s).items()):
                for c in ex['chars']:
                    f.write('loadextra %s %s\n' % (arc, _lx.extra_text(c['code'], c['anim'], c['pos'], c['turn'],
                                                                      c['phase'], c['scale'] or 1.0)))
                for p in ex['props']:
                    f.write('loadprop %s %s\n' % (arc, _lx.prop_text(p['model'], p['pos'], p['rot'], p['scale'] or 1.0,
                                                                    p['owner'], p['bone'])))
            # "loadorig <archive> <code>" (the level's own character's model loaded as well) is not written: it did not
            # give the Xbox's player its face morphs (2026-12-02)
        except Exception:                                       # noqa: BLE001
            pass
