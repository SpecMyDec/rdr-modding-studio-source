"""Doors from one sub area straight to another (Xbox).

The game's own doors (.sub SubLevel entries) only go between a level's main area and one sub area: inside a sub area
its only door is the way back to the main area. The recomp adds doors from one sub area straight to another: a
"subdoor <from level> <x> <y> <z> <to level>" line in its rdrstudio_hooks.cfg (src/game/subarea_loadout.cpp) -- Square
within 2 m of the spot, while the player is in <from>, makes <to> the game's destination (0x7B890 / 0x7B770) and asks for
its sub-level change (with the game's own fade). <to> needs a SubLevel entry in the .sub (the game's list of sub-levels):
one is added when it has none, its way in far off (-900) so no door of the main area leads there, its Leave Pos the
spot given as where the player arrives.

Kept in data_editor/subarea_subdoors.json {archive: [{"from": lvl, "to": lvl, "pos": [x, y, z]}, ...]}; hookmods writes
the lines on every Build (Xbox) and on every change here. PS2: not possible (a sub area's files all load with the level;
three levels do not fit the PS2's memory) -- the Xbox only.
"""
from __future__ import annotations

import json
import os
import re

FILE = 'subarea_subdoors.json'
FAR = (-900.0, -900.0, -900.0)


class SubDoorError(Exception):
    pass


def _path(home):
    return os.path.join(home, FILE)


def all_doors(home):
    try:
        with open(_path(home), encoding='utf-8') as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(home, d):
    d = {k: v for k, v in d.items() if v}
    with open(_path(home), 'w', encoding='utf-8') as f:
        json.dump(d, f, indent=1)


def _home(s):
    from .studio import _data_editor_for
    de = _data_editor_for(s)
    if de is None:
        raise SubDoorError('the Data Editor folder is not set up')
    return de


def levels(s, archive):
    """The archive's main level and the sub-levels its .sub lists -> (master, [levels])."""
    from . import doorwork as DW, links as L
    subname = DW.sub_file(s, archive)
    master = subname.rsplit('.', 1)[0]
    doors = L.parse(DW._read(s, archive, subname) or b'')
    out = []
    for d in doors:
        lv = (d.values.get('level') or '').strip()
        if lv and lv != master and lv not in out:
            out.append(lv)
    return master, out


def read(s, archive):
    de = _home(s)
    master, subs = levels(s, archive)
    return {'ok': True, 'master': master, 'levels': subs, 'doors': all_doors(de.home).get(archive.upper(), [])}


def _sub_entry(level, display, arrive, nl):
    p = '%f\t%f\t%f' % tuple(arrive)
    far = '%f\t%f\t%f' % FAR
    return nl.join([
        'SubLevel {', '  LevelName %s\t' % level, '  DisplayName %s\t' % display,
        '  LeavePos %s ' % far, '  LeaveHeading 0.000000 ',
        '  Enter {', '    Angle 16.249996 ', '    Dist 2.000000 ', '    Pos %s ' % far,
        '    Euler 0.000000\t0.000000\t0.000000 ', '  }',
        '  Leave {', '    Angle 45.000000 ', '    Dist 2.000000 ', '    Pos %s ' % p,
        '    Euler 0.000000\t0.000000\t0.000000 ', '  }',
        '  StartLevel 0 ', '  DoorModName <none>\t', '  DoorAnimName <none>\t', '  DoorType 1 ', '  Lock -1 ',
        '  CameraOffset -0.449993\t1.149998\t2.449991 ', '  HOffset 1.049998 ',
        '  ZoomInStartTime -1.000000 ', '  ZoomInDuration -1.000000 ', '  ZoomInSpeed -1.000000 ',
        '  SubstitutionType <none>\t', '  SubstitutionModel <none>\t',
        '  DoorOpenSoundReqCode 95 ', '  DoorCloseSoundReqCode 96 ', '}', ''])


def ensure_entry(s, archive, level, arrive):
    """`level` brought into the archive and listed in its .sub (an entry with its way in far off). -> notes"""
    from . import doorwork as DW
    notes = []
    master, subs = levels(s, archive)
    if level == master or level in subs:
        return notes
    names = DW._names(s, archive)
    if (level.lower() + '.lvl') not in names:
        r = DW.bring_level(s, archive, level)
        notes.append('%s brought in (%s files)' % (level, r.get('files')))
        if r.get('warn'):
            notes.append(r['warn'])
    subname = DW.sub_file(s, archive)
    text = (DW._read(s, archive, subname) or b'').decode('latin-1')
    nl = '\r\n' if '\r\n' in text else '\n'
    display = level.replace('lvl_', '').capitalize()
    text = text.rstrip('\r\n') + nl + _sub_entry(level, display, arrive, nl)
    text = re.sub(r'NumSubLevels\s+(\d+)', lambda m: 'NumSubLevels\t%d' % (int(m.group(1)) + 1), text, count=1)
    group = s.journal.new_group()
    DW._put(s, archive, subname, text.encode('latin-1'), '%s: %s listed as a sub area' % (archive.split('/')[-1], level), group)
    notes.append('%s listed in %s (arrives at %.2f %.2f %.2f)' % ((level, subname) + tuple(arrive)))
    return notes + keepers(s, archive)


def keepers(s, archive):
    """The people the game's own doors change, written into the areas brought into `archive` -> notes. Every Tombstone
    shop lists the gun shop's owner (own01) and its door draws somebody else on him (its .sub: SubstitutionType own01,
    SubstitutionModel own06 at the tailor's). In a chain that cannot be used (left by another door, the changed model is
    freed while drawn), so whoever stood behind any counter was the gun shop's owner (2026-12-19): there the area's own
    roster gets the right person instead, files and all."""
    from . import charbring as CB, doorwork as DW, links as L
    notes = []
    try:
        _master, subs = levels(s, archive)
    except Exception:                                           # noqa: BLE001
        return notes
    names = DW._names(s, archive)
    swaps = {}
    for level in subs:
        home = DW.find_level(s, level)
        if not home or home.upper() == archive.upper():
            continue
        if home not in swaps:
            swaps[home] = {}
            try:
                g = s.vanilla.archive(home)
                for e in g:
                    if e.name.lower().endswith('.sub'):
                        for d in L.parse(g.read(e.name)):
                            t, m = (str(d.values.get(k) or '').strip().lower() for k in ('sub_type', 'sub_model'))
                            if t and m and '<' not in t + m and t != m:
                                swaps[home][str(d.values.get('level') or '').lower()] = (t, m)
            except Exception:                                   # noqa: BLE001
                pass
        if level.lower() not in swaps[home]:
            continue
        old, new = swaps[home][level.lower()]
        for low, real in sorted(names.items()):
            if not re.fullmatch(re.escape(level.lower()) + r'_var_\d+\.enm', low):
                continue
            data = DW._read(s, archive, real) or b''
            out = re.sub((r'(?mi)^([ \t]*Type[ \t]+)%s(?=\s)' % re.escape(old)).encode(), lambda m: m.group(1) + new.encode(), data)
            if out == data:
                continue
            label = '%s: %s in %s' % (archive.split('/')[-1], new, level)
            group = s.journal.new_group()
            CB.bring(s, archive, new, label, group)
            # only the look is his, as the game's door does it: he moves and speaks as the one he stands in for (the
            # general store's own04 has a stand of his own without a .gait, and the level stopped loading, 2026-12-19)
            for ext in ('.rep', '.msd', '.swt'):
                moves = DW._read(s, archive, old + ext)
                if moves is not None and DW._read(s, archive, new + ext) != moves:
                    DW._put(s, archive, new + ext, moves, label, group)
            DW._put(s, archive, real, out, label, group)
            notes.append('%s: %s behind the counter, as its own door has it' % (real, new))
    return notes


def parse_weapons(text):
    """"Scorpion:150, Knife:20" (or one per line) -> [[name, ammo], ...]; a name alone gets 60 rounds."""
    out = []
    for part in re.split(r'[,\n;]+', text or ''):
        part = part.strip()
        if not part:
            continue
        name, _sep, n = part.partition(':')
        name = name.strip().replace(' ', '_')
        try:
            ammo = int(float(n.strip())) if n.strip() else 60
        except ValueError:
            raise SubDoorError('"%s": the ammo after the colon must be a number' % part)
        if not re.match(r'^[A-Za-z0-9_]+$', name):
            raise SubDoorError('"%s" is not a weapon name' % name)
        out.append([name, max(0, ammo)])
    return out


def clean_conds(conds):
    """A door's conditions checked: [{"kind": "state", "who": "Engineer", "state": "Ready"}, {"kind": "flag", "flag": ..}]"""
    out = []
    for c in conds or []:
        kind = str(c.get('kind') or '')
        if kind == 'state':
            who, st = str(c.get('who') or '').strip(), str(c.get('state') or '').strip()
            if not who or not st:
                raise SubDoorError('pick who and which state')
            if ':' in who:
                raise SubDoorError('"%s": a name with a colon cannot be used' % who)
            e = {'kind': 'state', 'who': who, 'state': st}
        elif kind == 'flag':
            fl = str(c.get('flag') or '').strip()
            if not re.match(r'^[A-Za-z0-9_]+$', fl):
                raise SubDoorError('"%s" is not a flag name' % fl)
            e = {'kind': 'flag', 'flag': fl}
        else:
            raise SubDoorError('unknown condition "%s"' % kind)
        if e not in out:
            out.append(e)
    return out


def cond_choices(s, archive, level):
    """What a door in `level` can wait for -> {ok, who: [{"name", "label", "states": [...]}], flags: [...]}: the player and
    every character named in the level's enemy lists (lvl_<level>_var_<n>.enm), with the states of their AI (the state
    files their AI table lists), and the flags the level and the game declare."""
    from . import doorwork as DW, stateb as SB
    names = DW._names(s, archive)

    def read_any(name):                                         # the level's own copy, else SWAT.DAT's
        return DW._read(s, archive, name)

    cache = {}

    def states_of(tbl):
        tbl = tbl.lower()
        if tbl not in cache:
            found = []
            txt = (read_any(tbl + '.tbl') or b'').decode('latin-1')
            files = []
            for m in re.finditer(r'^\s*(\w*State)\s*:\s*(\S+)', txt, re.I | re.M):
                if m.group(2).lower() not in files:
                    files.append(m.group(2).lower())
            for f in files:
                data = read_any(f + '.stateb')
                if not data:
                    continue
                try:
                    for st in SB.to_edit(SB.parse(data))['states']:
                        n = str(st.get('name') or '').strip('"')
                        if n and n not in found and n.lower() != 'always':
                            found.append(n)
                except Exception:                               # noqa: BLE001
                    continue
            cache[tbl] = found
        return cache[tbl]

    who, pre = {}, level.lower() + '_var_'
    for low, real in sorted(names.items()):
        if not (low.startswith(pre) and low.endswith('.enm')):
            continue
        txt = (DW._read(s, archive, real) or b'').decode('latin-1')
        m = re.search(r'^\s*playerbrain\s+(\S+)', txt, re.I | re.M)
        if m:
            who.setdefault('player', []).append(m.group(1))
        for b in re.findall(r'^\s*Enemy\s*\{(.*?)^\}', txt, re.S | re.M):
            t = re.search(r'^\s*Table\s+(\S+)', b, re.M)
            n = re.search(r'^\s*Name\s+([^\r\n]+?)\s*$', b, re.M)
            if t and n and n.group(1).lower() not in ('null', '---'):
                who.setdefault(n.group(1).strip(), []).append(t.group(1))
    out = []
    for n, tbls in who.items():
        sts = []
        for t in dict.fromkeys(tbls):
            sts += [x for x in states_of(t) if x not in sts]
        if sts:
            out.append({'name': n, 'label': 'The player' if n == 'player' else n, 'states': sts})
    out.sort(key=lambda e: (e['name'] != 'player', e['name'].lower()))
    flags = []
    for f in (level.lower() + '.flags', 'swat.flags'):
        for ln in (read_any(f) or b'').decode('latin-1').splitlines():
            w = ln.split()
            if w and re.match(r'^[A-Za-z]\w*$', w[0]) and w[0] not in flags:
                flags.append(w[0])
    return {'ok': True, 'level': level, 'who': out, 'flags': flags}


def clean_say(text):
    """A prompt's words: one line of what the game's font has, at most 80 letters (the recomp reads no more)."""
    t = ' '.join(str(text or '').replace('_', ' ').split())
    bad = sorted({c for c in t if not 32 <= ord(c) < 127})
    if bad:
        raise SubDoorError('The prompt can only use plain letters, figures and signs (not %s).' % ' '.join(bad))
    if len(t) > 80:
        raise SubDoorError('The prompt is %d letters long; 80 fit.' % len(t))
    return t


def set_options(s, archive, index, after_done=None, set_var=None, if_var=None, character=None, weapons=None,
                keep_bank=None, conds=None, ck_restart=None, ck_retry=None, stack_ammo=None, say=None, say_shut=None):
    """A door's options: after_done (it opens once its area's own ending has run), set_var (the area it leads to runs
    that chapter, Brimstone's 1-7), if_var (the door is there only in that chapter of its own area), character (the
    player rebuilt as it on the way through; "" = as they are), weapons ("Scorpion:150, Knife:20"; "" = keep what they
    carry), keep_bank (the money goes with the player; off: the character's own), conds (the door is there only once each
    has been so, clean_conds), stack_ammo (the door's cartridges on top of what the player has; off: exactly the door's),
    say / say_shut (the prompt's words while the door is open / while it is not; "" = the usual ones), ck_restart / ck_retry (a checkpoint: Restart Level / Retry after dying come back to where
    it leads). -> {ok, doors}"""
    de = _home(s)
    d = all_doors(de.home)
    lst = d.get(archive.upper(), [])
    if not 0 <= int(index) < len(lst):
        raise SubDoorError('no such door')
    e = lst[int(index)]
    if character is not None:
        c = str(character).strip().lower()
        if c and not re.match(r'^[a-z0-9]{2,4}$', c):
            raise SubDoorError('"%s" is not a character code (3 letters, like srd)' % character)
        if c:
            e['character'] = c
        else:
            e.pop('character', None)
    if weapons is not None:
        w = parse_weapons(weapons) if isinstance(weapons, str) else [[str(a), int(b)] for a, b in weapons]
        if w:
            e['weapons'] = w
        else:
            e.pop('weapons', None)
    if keep_bank is not None:
        if keep_bank:
            e.pop('keep_bank', None)
        else:
            e['keep_bank'] = False
    if stack_ammo is not None:
        if stack_ammo:
            e['stack_ammo'] = True
        else:
            e.pop('stack_ammo', None)
    for key, v in (('say', say), ('say_shut', say_shut)):
        if v is None:
            continue
        v = clean_say(v)
        if v:
            e[key] = v
        else:
            e.pop(key, None)
    if conds is not None:
        c = clean_conds(conds)
        if c:
            e['conds'] = c
        else:
            e.pop('conds', None)
    for key, v in (('after_done', after_done), ('ck_restart', ck_restart), ('ck_retry', ck_retry), ('set_var', set_var),
                   ('if_var', if_var)):
        if v is None:
            continue
        if key in ('after_done', 'ck_restart', 'ck_retry'):
            if v:
                e[key] = True
            else:
                e.pop(key, None)
        else:
            n = int(v or 0)
            if n > 0:
                e[key] = n
            else:
                e.pop(key, None)
    _save(de.home, d)
    _write_hooks(de)
    write_chain_duels(s, archive)
    return {'ok': True, 'doors': lst, 'notes': _resync_prompts(s, archive)}


def add(s, archive, frm, to, pos, arrive=None, character=None, after_done=False, set_var=0, if_var=0):
    """A door in sub area `frm` at `pos` straight to sub area `to` (`arrive`: where the player comes out in `to`,
    for a new entry; default its own start is not known, so `pos` of the way back is wanted). -> {ok, notes}"""
    de = _home(s)
    frm, to = (frm or '').strip(), (to or '').strip()
    if not frm or not to or frm == to:
        raise SubDoorError('pick two different areas')
    pos = [float(x) for x in pos]
    notes = ensure_entry(s, archive, to, [float(x) for x in (arrive or pos)])
    d = all_doors(de.home)
    lst = d.setdefault(archive.upper(), [])
    e = {'from': frm, 'to': to, 'pos': pos}
    if (character or '').strip():
        e['character'] = character.strip()          # the player rebuilt as that character on the way through
    if after_done:
        e['after_done'] = True
    if int(set_var or 0) > 0:
        e['set_var'] = int(set_var)
    if int(if_var or 0) > 0:
        e['if_var'] = int(if_var)
    lst.append(e)
    _save(de.home, d)
    _write_hooks(de)
    write_chain_duels(s, archive)
    return {'ok': True, 'notes': notes + _resync_prompts(s, archive), 'doors': lst}


def remove(s, archive, index):
    de = _home(s)
    d = all_doors(de.home)
    lst = d.get(archive.upper(), [])
    if not 0 <= int(index) < len(lst):
        raise SubDoorError('no such door')
    lst.pop(int(index))
    _save(de.home, d)
    _write_hooks(de)
    write_chain_duels(s, archive)
    return {'ok': True, 'doors': lst, 'notes': _resync_prompts(s, archive)}


def _resync_prompts(s, archive):
    """The door prompts made again after a change (each door's "Press [] to go to ..."). -> notes"""
    try:
        r = sync_prompts(s, archive)
        return ['prompts at %d doors' % r.get('doors', 0)]
    except Exception as ex:                                     # noqa: BLE001
        return ['the door prompts were not updated: %s' % ex]


def _write_hooks(de):
    try:
        from . import hookmods as HM
        HM.write_xbox(de)
    except Exception:                                           # noqa: BLE001
        pass


# lvl_coach: its brain (PlayerAi_Coach_SP) on a player rebuilt in the chain crashed in the AI's path finding the moment
# the area began (2026-12-13, the chain test)
NO_BRAIN_AREAS = {'lvl_ranch', 'lvl_coach'}


def lines(home):
    """The recomp's subdoor lines, every archive's."""
    out = []
    for _arc, lst in sorted(all_doors(home).items()):
        for e in lst:
            p = e.get('pos') or [0, 0, 0]
            line = 'subdoor %s %.3f %.3f %.3f %s' % (e['from'], p[0], p[1], p[2], e['to'])
            if e.get('character'):
                line += ' ' + e['character']
            if e.get('after_done'):
                line += ' +done'       # opens once its area is finished (the recomp tracks it, game/subarea_loadout.cpp)
            if e.get('set_var'):
                line += ' setvar=%d' % int(e['set_var'])
            if e.get('if_var'):
                line += ' ifvar=%d' % int(e['if_var'])
            if e.get('weapons'):
                # what the character arrives carrying (its chapter's levelflow weapons, each with its starting ammo)
                line += ' w=' + ','.join('%s:%d' % (w, int(n)) for w, n in e['weapons'])
            if e.get('arrive_at'):
                # where the player is put in <to> (a shop's way out: back outside that shop, not at the area's start)
                line += ' at=%.3f,%.3f,%.3f' % tuple(float(v) for v in e['arrive_at'])
            if e.get('keep_bank') is False:
                line += ' newbank'     # the character keeps its own money there (default: the money goes with the player)
            if e.get('stack_ammo'):
                line += ' stackammo'   # its cartridges are added to what the player has (default: exactly the door's)
            for key, word in (('say', 'say'), ('say_shut', 'shut')):
                if e.get(key):
                    line += ' %s=%s' % (word, e[key].replace(' ', '_'))
            if e.get('conds'):
                # the door is there only once each of these has been so (the recomp watches them, game/subarea_loadout.cpp
                # DoorCondTick): a character in an AI state, a flag set -- both by the game's name hash
                from .doorwork import name_hash as _nh
                for c in e['conds']:
                    if c.get('kind') == 'state':
                        line += ' cond=state:%s:%d' % (c['who'].replace(' ', '_'), _nh(c['state']) & 0xffffffff)
                    elif c.get('kind') == 'flag':
                        line += ' cond=flag:%d' % (_nh(c['flag']) & 0xffffffff)
            if e.get('ck_restart'):
                line += ' ckrestart'   # a checkpoint: the pause menu's Restart Level comes back to where it leads
            if e.get('ck_retry'):
                line += ' ckretry'     # ... and Retry after dying
            if e.get('full_load'):
                # a level of its own (a moving one: train, scrolling tiles -- they work only as the loaded level): loaded
                # in full; when it ends the chain comes back through its own door (the recomp's chain trip, 2026-12-13)
                line += ' load'
            out.append(line)
        if lst:
            # the flag the level endings set where a level of this archive would have ended (doorwork.hint_flag): the
            # recomp marks the sub area in use finished when it is set
            stem = _arc.split('/')[-1].split('.')[0].lower()
            from .doorwork import name_hash
            fname = 'Studio_Hint_lvl_%s' % stem
            out.append('chaindone %s %d' % (fname, name_hash(fname) & 0xffffffff))
            # each area's own sound base (its snd_cfg_<level>.csv SndBegin): the recomp switches to it in that area, so
            # the area's music (bank base+99) and streams (base+98) play, not the main level's (2026-12-11)
            import os as _os, re as _re
            d = _os.path.join(home, 'mods', *_arc.lower().split('/'))
            try:
                for f in sorted(_os.listdir(d)):
                    m = _re.match(r'snd_cfg_(lvl_[a-z0-9_]+)\.csv$', f.lower())
                    if not m:
                        continue
                    b = _re.search(rb'SndBegin\s*,\s*(\d+)', open(_os.path.join(d, f), 'rb').read())
                    if b:
                        out.append('sndbase %s %d' % (m.group(1), int(b.group(1))))
            except OSError:
                pass
            # each area's name as the game shows it (its .sub DisplayName): the recomp's door prompt "Press [] to go to
            # Sheriff 1870" (2026-12-13: the script prompts never showed in a chain area)
            names_done = set()
            for dd in (d, _os.path.join(home, 'xbox_only', *_arc.lower().split('/'))):
                try:
                    subs = [f for f in _os.listdir(dd) if f.lower().endswith('.sub')]
                except OSError:
                    continue
                for f in subs:
                    t = open(_os.path.join(dd, f), 'rb').read().decode('latin-1')
                    for blk in _re.split(r'(?=SubLevel\s*\{)', t):
                        ln = _re.search(r'LevelName\s+(\S+)', blk)
                        dn = _re.search(r'DisplayName\s+([^\t\r\n]+)', blk)
                        if ln and dn and ln.group(1).lower() not in names_done:
                            names_done.add(ln.group(1).lower())
                            out.append('areaname %s %s' % (ln.group(1), dn.group(1).strip().replace(' ', '_')))
            # each area's own start spot (its lvl_<area>.spwn first spawn point): a player who drops on entering the
            # area in a chain is put there (the train car's door arrival was past the end of its floor, 2026-12-13)
            for a in sorted({x for e in lst for x in (e['from'], e['to'])}):
                try:
                    t = open(_os.path.join(d, '%s.spwn' % a), 'rb').read().decode('latin-1')
                except OSError:
                    continue
                sp = _re.search(r'NumSpawnPoints1\s+(\d+)\s+Position\s+(\S+)\s+(\S+)\s+(\S+)', t)
                if sp and int(sp.group(1)) > 0:
                    out.append('areastart %s %.3f %.3f %.3f' % (a, float(sp.group(2)), float(sp.group(3)), float(sp.group(4))))
            # each waiting door's area: the flag its prompt reads, set by the recomp when the area is finished
            # areas whose own player brain hangs the game when the recomp gives it after arrival (the Ranch: its
            # spawn-set AI never returns, 2026-12-11): the player keeps the brain it came with there
            for a in sorted({x for e in lst for x in (e['from'], e['to'])} & NO_BRAIN_AREAS):
                out.append('nobrain %s' % a)
            seen = set()
            for e in lst:
                if e.get('after_done') and e['from'] not in seen:
                    seen.add(e['from'])
                    fl = done_flag(e['from'], 0)
                    out.append('areaflag %s %d' % (area_key(e['from'], 0), name_hash(fl) & 0xffffffff))
    return out


# ------------------------------------------------------------------ prompts at the doors (2026-12-11)
# A door between sub areas was only a spot the recomp watched: nothing in the game showed it ("I couldn't find the door
# to Sheriff 1870 from Bounty Hunter"). Each gets a room box at its spot in its own area's box file and a rule in the
# main level's player AI showing "Press [] to go to <area>" there, as a level exit's prompt is shown (doorwork). A
# door that waits for its area's ending shows it only once the area's flag Studio_Done_<area>[_<chapter>] is set (the
# recomp sets it when the area is finished: "areaflag" lines); a door of one chapter only in that chapter (levelvar).

def room_name(e):
    """The door's room: box_AISUBROOM_exit_<this>_01, its hash name_hash(this) -- unique per door."""
    import re as _re
    strip = lambda s: _re.sub(r'[^a-z0-9]', '', (s or '').lower().replace('lvl_', ''))
    return 'sc%s%s%s' % (strip(e.get('from')), strip(e.get('to')), str(int(e['if_var'])) if e.get('if_var') else '')


def area_key(level, var=0):
    """The recomp's name for a sub area in a chapter (lvl_tomb#2), and the flag that says it is finished."""
    var = int(var or 0)
    return ('%s#%d' % (level, var)) if var > 1 else level


def done_flag(level, var=0):
    var = int(var or 0)
    return 'Studio_Done_%s%s' % (level, ('_%d' % var) if var > 1 else '')


def sync_prompts(s, archive, label=None):
    """Every door between sub areas of the archive gets its room and prompt (made again from the door list: old ones
    out first). -> {ok, doors, rooms_added}"""
    from . import doorwork as DW, stateb as SB, strtbl as STB
    de = _home(s)
    doors = all_doors(de.home).get(archive.upper(), [])
    # a door out of a level loaded in full (a chain trip: lvl_msn, lvl_traingood ...) is taken by itself when that level
    # ends: no room or prompt (its level is not in this archive)
    names0 = DW._names(s, archive)
    # (nor for one that waits for its conditions: the scripts do not know them, the recomp's own prompt does)
    doors = [e for e in doors if (e['from'].lower() + '.lvl') in names0 and not e.get('conds')]
    master = DW.master_of(s, archive)
    group = s.journal.new_group()
    label = label or '%s: prompts at the doors between sub areas' % archive.split('/')[-1]
    changed = []
    # display names of the areas (their .sub entries)
    disp = {}
    try:
        from . import links as L
        for x in L.parse(DW._read(s, archive, DW.sub_file(s, archive)) or b''):
            lv = (x.values.get('level') or '').strip()
            if lv:
                disp[lv.lower()] = (x.values.get('display') or lv).replace('_', ' ').strip()
    except Exception:                                           # noqa: BLE001
        pass
    # rooms
    added = 0
    by_file = {}
    for e in doors:
        bf = DW._lvl_boxes_file(s, archive, e['from'])
        if bf not in by_file:
            by_file[bf] = (DW._read(s, archive, bf) or b'').decode('latin-1')
        nm = room_name(e)
        if ('box_AISUBROOM_exit_%s_01' % nm) not in by_file[bf]:
            by_file[bf] = DW._add_box(by_file[bf], 'exit_' + nm, e['pos'])
            added += 1
    for bf, text in by_file.items():
        if text.encode('latin-1') != (DW._read(s, archive, bf) or b''):
            DW._put(s, archive, bf, text.encode('latin-1'), label, group)
            changed.append(bf)
    # texts and prompt actions
    stname = DW._strtbl_name(s, archive, master)
    if not stname:
        raise SubDoorError('%s has no text table (.strtbl) for the prompts' % archive)
    sw = STB.parse(s.disc.archive('SWAT.DAT').read('swat.strtbl'))
    _i, ref = sw.find(DW.GLYPH_SRC)
    glyph = ref.text[6] if ref is not None and len(ref.text) > 6 else '\u00bd'
    stdata = DW._read(s, archive, stname)
    names = DW._names(s, archive)
    rules = []
    flags = set()
    for e in doors:
        nm = room_name(e)
        h = DW.name_hash(nm) & 0xFFFFFFFF
        key = 'Studio_Chain_%d' % h
        where = disp.get(e['to'].lower(), e['to'].replace('lvl_', ''))
        stdata = DW._add_text(stdata, key, 'Press %s to go to %s' % (glyph, where), ref)
        act = 'studio_chain_prompt_%d' % h
        data = DW._prompt_actb(h, key)
        if (DW._read(s, archive, act + '.actb') or b'') != data:
            DW._put(s, archive, act + '.actb', data, label, group)
            changed.append(act + '.actb')
        cond = '(who1(0).subroomname == %s) and (time > 2)' % DW._ftext(h)
        if e.get('if_var'):
            cond = '(levelvar == %d) and (%s)' % (int(e['if_var']), cond)
        if e.get('after_done'):
            fl = done_flag(e['from'], 0)
            flags.add(fl)
            cond = '(who0(26,%d).value == 1) and (%s)' % (DW.name_hash(fl), cond)
        rules.append({'kind': 'do', 'action': '"%s"' % act, 'when': '(who8(1,%d).exists != 0) and (%s)' % (h, cond),
                      'value': 2})
    if stdata != DW._read(s, archive, stname):
        DW._put(s, archive, stname, stdata, label, group)
        changed.append(stname)
    for fl in sorted(flags):
        DW._add_level_flag(s, archive, master, fl, label, group, changed)
    # the rules: the old chain prompts out, the new in (after the event line)
    # every area's own player AI too: in a chain the player is rebuilt with the area's brain, and a prompt only in the
    # main level's never showed in hng (2026-12-13, the user: "no door to sher70 anywhere")
    ais = []
    for lv in [master] + sorted({x for e in doors for x in (e['from'], e['to'])}):
        try:
            for f in DW.player_ais(s, archive, lv):
                if f not in ais:
                    ais.append(f)
        except Exception:                                       # noqa: BLE001
            pass
    for mfile in ais:
        mdata = DW._read(s, archive, mfile)
        if not mdata:
            continue
        ed = SB.to_edit(SB.parse(mdata))
        items = ed['states'][0]['items']
        items[:] = [it for it in items if not str(it.get('action', '')).strip('"').lower().startswith('studio_chain_prompt_')]
        at = 1 if items and items[0].get('kind') == 'event' else 0
        for r in reversed(rules):
            items.insert(at, dict(r))
        doc, probs = SB.from_edit(ed)
        if probs:
            raise SubDoorError('%s could not take the prompt rules: %s' % (mfile, probs[0]))
        out = SB.write(doc)
        if out != mdata:
            DW._put(s, archive, mfile, out, label, group)
            changed.append(mfile)
    s.note('%s: prompts at %d doors between sub areas (%d rooms added)' % (archive, len(doors), added))
    return {'ok': True, 'doors': len(doors), 'rooms_added': added, 'changed': changed}


# ------------------------------------------------------------------ every area's duels at once (2026-12-12)
# A level chain's world makes its duel manager once, while its areas load, and reads "<the area loading then>.duel"
# (sher70's) with its _pattern and _dmg. A script's duel type is looked up when its action file is read, so every other
# area's duelist found nothing: Roy at dusk's duel never began and its intro waited for good. The recomp reads
# lvl_chainduels.duel, _pattern, _dmg in a chain's world instead (game/subarea_loadout.cpp DuelLoadChain): every area's
# types, the main level's default first, then each area's own in door order (a name already there is kept).

CHAIN_DUELS = 'lvl_chainduels'


def _duel_blocks(text):
    lines = text.split('\n')
    out, cur, name = [], None, None
    for ln in lines[1:]:
        if cur is None:
            m = re.match(r'^(?:Type\s+)?(\S+)\s*\{', ln)
            if m:
                cur, name = [ln], m.group(1)
            continue
        cur.append(ln)
        if ln.rstrip('\r') == '}':
            out.append((name, '\n'.join(cur)))
            cur = None
    return lines[0], out


def chain_duels(s, archive):
    """{file name: bytes} of the three merged duel files for the archive's chain ({} with no doors)."""
    from . import doorwork as DW
    lst = all_doors(_home(s).home).get(archive.upper(), [])
    if not lst:
        return {}
    areas = []
    for e in lst:
        for a in (e['from'], e['to']):
            if a not in areas:
                areas.append(a)

    def text(name):
        b = DW._read(s, archive, name)
        return b.decode('latin-1').replace('\r\n', '\n') if b else None

    out = {}
    for suffix, first, key in (('.duel', 'default.duel', 'NumDuelData'), ('_dmg.duel', 'default_dmg.duel', 'NumDuelDmgData')):
        seen, keep = set(), []
        for f in [first] + [a + suffix for a in areas]:
            t = text(f)
            if t is None:
                continue
            for name, b in _duel_blocks(t)[1]:
                if name not in seen:
                    seen.add(name)
                    keep.append(b)
        out[CHAIN_DUELS + suffix] = ('%s %d\n' % (key, len(keep)) + '\n'.join(keep) + '\n').replace('\n', '\r\n')
    seen, heads, tgts = set(), [], []
    for a in areas:
        t = text(a + '_pattern.duel')
        if t is None:
            continue
        h, bl = _duel_blocks(t)
        try:
            n = int(h.split()[1])
        except (IndexError, ValueError):
            continue
        rest, i = bl[n:], 0
        for name, b in bl[:n]:
            m = re.search(r'NumData\s+(\d+)', b)
            k = int(m.group(1)) if m else 0
            mine, i = rest[i:i + k], i + k
            if name in seen:
                continue
            seen.add(name)
            heads.append(b)
            tgts.extend(x[1] for x in mine)
    out[CHAIN_DUELS + '_pattern.duel'] = ('NumPatterns %d\n' % len(heads) + '\n'.join(heads + tgts) + '\n').replace('\n', '\r\n')
    return {k: v.encode('latin-1') for k, v in out.items()}


def write_chain_duels(s, archive):
    """The merged duel files into the recomp's mods\\RDR Modding Studio\\chain_duels (the Xbox side; PS2 later)."""
    try:
        from .xboxmode import xbox as _xbox
        de = _home(s)
        st = _xbox(de).state()
        folder = _xbox(de).out_dir(st['exe']) if st['exe_ok'] else None
        if not folder:
            return
        files = chain_duels(s, archive)
        d = os.path.join(folder, 'chain_duels')
        if not files:
            return
        os.makedirs(d, exist_ok=True)
        for name, data in files.items():
            with open(os.path.join(d, name), 'wb') as f:
                f.write(data)
    except Exception:                                           # noqa: BLE001
        pass
