"""Player loadout per level (2026-12-09): the character, the weapons and each weapon's ammo a single player chapter
starts with.

  * character and weapons: the chapter's levelflow.csv row ("Player Character", "Weapons": names joined by ';',
    empty = what the player carries already) -- one row per chapter that loads this archive (the game's own rule,
    modes.mission_archive_key: Tombstone's four chapters are TOMB, TOMB2, ...)
  * ammo: the level's own copy of swat.guns (every single player level has one): each weapon's StartTotalCartridges
    in its "Weapon { TypeName <name> ... }" block -- so a weapon starts with that many cartridges in this level only

With the Xbox's Remove load screens, chapters linked by exits play as one: each with its own player.
Reads and writes go through doorwork's _read / _put (the Xbox's own copies on the Xbox side).
"""
from __future__ import annotations

import re

from . import doorwork as DW

CHAR_COL = 'Player Character'
WEAP_COL = 'Weapons'
AMMO_KEY = 'StartTotalCartridges'
_BLOCK = re.compile(r'Weapon\s*\{\s*TypeName\s+(\S+)(.*?)\n\}', re.S)


def _guns_text(s, archive):
    data = DW._read(s, archive, 'swat.guns')
    return data.decode('latin-1') if data else ''


def weapons(text):
    """{name: start cartridges} of a swat.guns text, in its order."""
    out = {}
    for m in _BLOCK.finditer(text):
        a = re.search(r'%s\s+(-?\d+)' % AMMO_KEY, m.group(2))
        out[m.group(1)] = int(a.group(1)) if a else None
    return out


def set_ammo(text, name, count):
    """swat.guns with one weapon's StartTotalCartridges changed (KeyError: no such weapon or no such line)."""
    for m in _BLOCK.finditer(text):
        if m.group(1).lower() != name.lower():
            continue
        body = m.group(2)
        a = re.search(r'(%s\s+)(-?\d+)' % AMMO_KEY, body)
        if not a:
            raise KeyError('%s has no %s line' % (name, AMMO_KEY))
        start = m.start(2) + a.start(2)
        return text[:start] + str(int(count)) + text[m.start(2) + a.end(2):]
    raise KeyError('no weapon %s in swat.guns' % name)


def _flow(s):
    text, lines, nl = DW._flow(s)
    head = [h.strip() for h in lines[0].split(',')]
    return lines, nl, head


def read(s, archive):
    """-> {chapters: [{row, level, variation, character, weapons, ammo: {weapon: n}}], all_weapons: {name: n},
    characters: [{code, name}]}"""
    plan = DW.chain_plan(s, archive)
    lines, _nl, head = _flow(s)
    ci, wi = head.index(CHAR_COL), head.index(WEAP_COL)
    guns = weapons(_guns_text(s, archive))
    chapters = []
    for i in plan['rows']:
        c = lines[i].split(',')
        ws = [w.strip() for w in (c[wi] if len(c) > wi else '').split(';') if w.strip()]
        chapters.append({'row': i, 'level': c[0], 'variation': c[1] if len(c) > 1 else '',
                         'character': c[ci].strip() if len(c) > ci else '', 'weapons': ws,
                         'ammo': {w: guns.get(w) for w in ws}})
    try:
        from . import loadhold as LH
        full = LH.characters(s)
        chars = [{'code': x['code'], 'name': x['name'], 'render': render_name(s, x['code'])} for x in full]
        player = chapters[0]['character'] if chapters else ''
        fits = skeleton_fits(s, player, full) if player else {}
        for c in chars:
            c['fit'] = fits.get(c['code'], 'unknown') if fits else 'unknown'
    except Exception:                                           # noqa: BLE001
        chars = []
    return {'chapters': chapters, 'all_weapons': guns, 'characters': chars}


def write(s, archive, row, character=None, weapons_list=None, ammo=None):
    """One chapter's loadout: its levelflow row's character / weapons, and the level's swat.guns ammo.
    -> {ok, changed: [files]}"""
    plan = DW.chain_plan(s, archive)
    row = int(row)
    if row not in plan['rows']:
        raise ValueError('row %d of levelflow.csv is not a chapter of %s' % (row, archive))
    group = s.journal.new_group()
    label = '%s: player loadout' % archive.split('/')[-1]
    changed = []
    lines, nl, head = _flow(s)
    ci, wi = head.index(CHAR_COL), head.index(WEAP_COL)
    c = lines[row].split(',')
    while len(c) <= max(ci, wi):
        c.append('')
    before = list(c)
    if character is not None:
        c[ci] = character.strip()
    if weapons_list is not None:
        for w in weapons_list:
            if ',' in w or ';' in w:
                raise ValueError('a weapon name cannot hold , or ;')
        c[wi] = ';'.join(w.strip() for w in weapons_list if w.strip())
    if c != before:
        lines[row] = ','.join(c)
        DW._put(s, 'SWAT.DAT', 'levelflow.csv', nl.join(lines).encode('latin-1'), label, group)
        changed.append('levelflow.csv')
    if ammo:
        text = _guns_text(s, archive)
        if not text:
            raise ValueError('%s has no swat.guns' % archive)
        new = text
        for w, n in ammo.items():
            if n is None or n == '':
                continue
            n = int(n)
            if not 0 <= n <= 9999:
                raise ValueError('ammo for %s must be 0 to 9999' % w)
            new = set_ammo(new, w, n)
        if new != text:
            DW._put(s, archive, 'swat.guns', new.encode('latin-1'), label, group)
            changed.append('swat.guns')
    s.note('%s: player loadout of row %d (%s)' % (archive, row, ', '.join(changed) or 'no change'))
    return {'ok': True, 'changed': changed}


# ------------------------------------------------------------------ weapons per sub area (Xbox, 2026-12-09)
# A door's weapons and ammo, given as the player goes through it (the recomp's src/game/subarea_loadout.cpp: the
# player's room set changes -- each sub area has its own -- and the last room they stood in is the door's way-in room).
# Kept in data_editor/subarea_loadouts.json {archive: {way-in room hash: [[weapon, cartridges], ...]}}; hookmods
# writes them into rdrstudio_hooks.cfg as "loadout <hash> <weapon>=<cartridges>;...".
import json as _json
import os as _os

SUBAREA_FILE = 'subarea_loadouts.json'


def _store_path(s):
    from .studio import _data_editor_for
    de = _data_editor_for(s)
    if de is None:
        raise ValueError('the Data Editor folder is not set up')
    return _os.path.join(de.home, SUBAREA_FILE)


def subarea_all(home):
    """{archive: {hash: [[weapon, n], ...]}} (by the Data Editor folder)."""
    try:
        return _json.load(open(_os.path.join(home, SUBAREA_FILE), encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def _door_room(s, archive, index):
    """The hash of the room a door is taken from, in the level the door stands in: the main level's boxes for a door
    into a sub area, the sub area's for a door back to the main level (2026-12-10: the way back out of Bounty Hunter
    stands in lvl_hng, its room there is closed_whoredoor01; looked up in perfnew's boxes it gave exit_CloShop, which
    never registers inside and the recomp never swapped back)."""
    subname = DW.sub_file(s, archive)
    master = subname.rsplit('.', 1)[0]
    door = DW.L.parse(DW._read(s, archive, subname))[int(index)]
    pos = door.values.get('enter_pos')
    dest = (door.values.get('level') or '').lower()
    levels = [master]
    if dest == master.lower():
        levels = [n[:-4] for n in DW._names(s, archive) if n.endswith('.lvl') and n[:-4] != master.lower()]
    best = None
    for lvl in levels:
        try:
            text = (DW._read(s, archive, DW._lvl_boxes_file(s, archive, lvl)) or b'').decode('latin-1')
        except Exception:                                       # noqa: BLE001  (a level with no box file)
            continue
        room = DW._room_at(text, pos)
        if room:
            best = room
            break
    return best[1] if best else None


def door_read(s, archive, index):
    """-> {room (None: the door does not work in game yet), weapons: [[w, n]], all_weapons: {w: n}}"""
    room = _door_room(s, archive, index)
    home = _os.path.dirname(_store_path(s))
    have = subarea_all(home).get(archive.upper(), {}).get(str(room), []) if room else []
    return {'room': room, 'weapons': [x for x in have if x[0] != REPLACE],
            'replace': any(x[0] == REPLACE for x in have), 'all_weapons': weapons(_guns_text(s, archive))}


REPLACE = '*replace'      # "take the player's other weapons away first" (the recomp reads it as a weapon name)


def door_write(s, archive, index, items, replace=False):
    room = _door_room(s, archive, index)
    if not room:
        raise ValueError('this door does not work in game yet: tick Works in game and Apply first')
    guns = weapons(_guns_text(s, archive))
    clean = []
    for w, n in items or []:
        if w not in guns:
            raise ValueError('no weapon %s in this level\'s swat.guns' % w)
        n = -1 if n in (None, '') else int(n)
        if not -1 <= n <= 9999:
            raise ValueError('ammo for %s must be 0 to 9999 (-1: the weapon\'s own)' % w)
        clean.append([w, n])
    if replace:
        clean.insert(0, [REPLACE, 0])
    path = _store_path(s)
    d = subarea_all(_os.path.dirname(path))
    arc = d.setdefault(archive.upper(), {})
    if clean:
        arc[str(room)] = clean
    else:
        arc.pop(str(room), None)
    if not arc:
        d.pop(archive.upper(), None)
    with open(path, 'w', encoding='utf-8') as f:
        _json.dump(d, f, indent=1, sort_keys=True)
    from .studio import _data_editor_for
    from . import hookmods as _hm
    _hm.write_xbox(_data_editor_for(s))
    s.note('%s: door %s weapons (Xbox): %s' % (archive, index, ', '.join('%s %d' % (w, n) for w, n in clean) or 'none'))
    return {'ok': True, 'room': room, 'weapons': [x for x in clean if x[0] != REPLACE], 'replace': bool(replace)}


# ------------------------------------------------------------------ how well a model fits the player's skeleton
# The door's model swap keeps the player's skeleton: another character's model is bent by the player's bones, so it
# only looks right when its own skeleton has the same bones in about the same places (2026-12-09: an adult model on
# young Red stretched its hands; the weapons hang off the same bones). -> {code: average bone distance, or None when
# the bones are not the same}
def skeleton_fits(s, player, chars):
    import math
    from . import loadhold as LH, skeleton as SK
    def pos(skel):
        name = skel if skel.endswith('.skel') else skel + '.skel'
        return SK.world_positions(SK.parse(LH._swat(s, name))[2])
    by = {c['code']: c for c in chars}
    try:
        p = pos(by[player]['skel'])
    except Exception:                                           # noqa: BLE001
        return {}
    out = {}
    for code, c in by.items():
        try:
            q = pos(c['skel'])
        except Exception:                                       # noqa: BLE001
            continue
        if set(q) != set(p):
            out[code] = None
            continue
        out[code] = round(sum(math.dist(p[n], q[n]) for n in p) / len(p), 3)
    return out


# ------------------------------------------------------------------ the door's character with its own proportions
# (Xbox, 2026-12-09) The game's door swap draws the other model on the player's bones; the recomp (subarea_loadout.cpp)
# also gives the player's character type that character's bone offsets while inside ("skelswap <way-in room hash>
# <type> <skeleton>" in rdrstudio_hooks.cfg), and its own back on the way out.
SKEL_FILE = 'subarea_skels.json'


def skel_all(home):
    try:
        return _json.load(open(_os.path.join(home, SKEL_FILE), encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def render_name(s, code):
    """The model file a character is drawn with (its .cr FileNameRender: mpgj is drawn with pgj_lods) -- the door's
    SubstitutionModel is loaded as <name>_lods (2026-12-09: mpgj itself crashed the game)."""
    from . import loadhold as LH
    try:
        return LH._cr_field(LH._swat(s, code + '.cr').decode('latin-1'), 'FileNameRender') or code
    except Exception:                                           # noqa: BLE001
        return code


def door_skel_write(s, archive, index, type_code, model):
    """The door's skeleton swap set (model a character code) or taken out (model '' / '<none>')."""
    from . import loadhold as LH
    room = _door_room(s, archive, index)
    path = _os.path.join(_os.path.dirname(_store_path(s)), SKEL_FILE)
    d = skel_all(_os.path.dirname(path))
    arc = d.setdefault(archive.upper(), {})
    skel = ''
    if room and model and model != '<none>':
        try:
            skel = LH._cr_field(LH._swat(s, model + '.cr').decode('latin-1'), 'FileNameSkel') or model
        except Exception:                                       # noqa: BLE001
            skel = model
        skel = skel.rsplit('.', 1)[0] if skel.lower().endswith('.skel') else skel
        arc[str(room)] = [type_code, skel, model]
    elif room:
        arc.pop(str(room), None)
    if not arc:
        d.pop(archive.upper(), None)
    with open(path, 'w', encoding='utf-8') as f:
        _json.dump(d, f, indent=1, sort_keys=True)
    from .studio import _data_editor_for
    from . import hookmods as _hm
    _hm.write_xbox(_data_editor_for(s))
    return {'ok': True, 'room': room, 'skeleton': skel}
