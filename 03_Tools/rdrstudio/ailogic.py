"""Logic > AI Logic: read, edit and add .stateb files (the AI state machines), both games (2026-12-06).

The format is rdrstudio/stateb.py (read from the game's own loader). PS2 and Xbox use the very same files, so one
editor serves both: an edit goes through Studio.write (the working disc + the mod with Game: PS2 picked, the mod /
the Xbox's own layer with Game: Xbox picked, undo, Sync edits). A NEW file: with Game: PS2 picked it is added to the
working disc's archive when there is room (dave.add -- an added entry cannot be taken out again, only Reset to stock
does) and put in the mod; with no room, into the mod only (the next Build adds it). With Game: Xbox picked it goes
into the mod (the Xbox build copies it as it is).
"""
from __future__ import annotations

import os
import re

from . import stateb as S

# what each event type is, from how the shipped files use it (the game's classes: stateb.EVENT_CLASS)
EVENT_LABELS = {
    0: 'Plain (no settings)',
    1: 'Combat setup (fire / accuracy / body-region tables)',
    2: 'Simple setup (fire table)',
    3: 'Empty',
    4: 'Plain (no settings)',
    5: 'Plain (often in dying states)',
    6: 'Detect setup (detect-only tables)',
    7: 'Talk / menu setup',
    8: 'Combat setup (fire table)',
    9: 'Plain (no settings)',
}
# what a parameter key means where the corpus makes it plain
KEY_LABELS = {
    (1, 0): 'Fire table', (1, 2): 'Accuracy table', (1, 6): 'Body-region table',
    (2, 0): 'Fire table', (8, 0): 'Fire table',
    (6, 0): 'Fire table', (6, 2): 'Accuracy table', (6, 6): 'Body-region table',
    (7, 0): 'Fire table', (7, 7): 'Menu', (7, 2): 'Accuracy table', (7, 6): 'Body-region table',
}


def meta():
    shapes = {}
    for ev in S.EVENT_CLASS:
        for key in range(0, 16):
            sh = S.param_shape(ev, key)
            shapes['%d:%d' % (ev, key)] = sh
    from . import actbfile as AF
    try:
        from .actbhints import HINTS
    except Exception:                                       # noqa: BLE001
        HINTS = {}
    try:
        from .aivocab import HUD_COMMANDS
    except Exception:                                       # noqa: BLE001
        HUD_COMMANDS = ()
    ops = []
    for op in sorted(set(AF.OPS) | set(AF.SPECIAL)):
        h = HINTS.get(str(op), {})
        ops.append({'op': op, 'layout': AF.layout(op), 'special': AF.SPECIAL_HELP.get(op, 'depends on its values')
                    if op in AF.SPECIAL else None, 'uses': h.get('uses', 0), 'files': h.get('files', 0),
                    'examples': h.get('examples', []), 'args': h.get('args', []),
                    'name': AF.op_name(op)[0], 'about': AF.op_name(op)[1]})
    return {'ops': ops, 'kinds': list(AF.KINDS), 'hud_commands': list(HUD_COMMANDS),
            'events': [{'type': t, 'label': EVENT_LABELS[t]} for t in sorted(EVENT_LABELS)],
            'key_labels': {'%d:%d' % k: v for k, v in KEY_LABELS.items()},
            'shapes': shapes,
            'cmp': [S.CMP[i] for i in sorted(S.CMP)]}


def _names(arc):
    return {e.name.lower(): e.name for e in arc}


def archives(s):
    """[{archive, count}] of the archives with .stateb files, on the side picked (cached per side)."""
    key = ('ailogic_arcs', s._xbox_side())
    cache = getattr(s, '_ailogic_cache', None)
    if cache is None:
        cache = s._ailogic_cache = {}
    if key in cache:
        return cache[key]
    out = []
    disc = s.disc
    for name in disc.archives():
        try:
            a = disc.archive(name)
            cnt = {'stateb': 0, 'actb': 0, 'acttbl': 0, 'tbl': 0, 'csv': 0}
            for e in a:
                x = e.name.lower().rsplit('.', 1)[-1]
                if x in cnt and x != 'csv':
                    cnt[x] += 1
            cnt['csv'] = len(_csv_tables(s, a, name))
        except Exception:                                   # noqa: BLE001
            continue
        if any(cnt.values()):
            out.append(dict(cnt, archive=name, count=cnt['stateb']))
    out.sort(key=lambda r: (r['archive'].upper() != 'SWAT.DAT', r['archive']))
    cache[key] = out
    return out


def _csv_tables(s, a, archive):
    """The .csv files of an archive that are action choice tables (16 x 32 names), lower-case names (cached)."""
    from . import csvtable as C
    cache = getattr(s, '_ailogic_cache', None)
    if cache is None:
        cache = s._ailogic_cache = {}
    key = ('csv', s._xbox_side(), archive.upper())
    if key not in cache:
        out = set()
        for e in a:
            if e.name.lower().endswith('.csv'):
                try:
                    if C.is_table(a.read(e)):
                        out.add(e.name.lower())
                except Exception:                           # noqa: BLE001
                    pass
        cache[key] = out
    return cache[key]


def files(s, archive, q='', ext='stateb'):
    a = s.disc.archive(archive)
    q = (q or '').lower()
    # each sub-tab its own kind: State Files / Logic Tables (AI Logic), Action Files / Action Tables (AI Action);
    # Action Tables lists both .acttbl and the .csv choice tables
    if ext == 'acttbl':
        exts = ('.acttbl', '.csv')
    else:
        exts = ('.' + (ext if ext in ('stateb', 'actb', 'tbl') else 'stateb'),)
    tables = _csv_tables(s, a, archive) if '.csv' in exts else set()
    rows = [{'name': e.name, 'size': getattr(e, 'size', 0)} for e in a
            if e.name.lower().endswith(exts) and q in e.name.lower()
            and (not e.name.lower().endswith('.csv') or e.name.lower() in tables)]
    rows.sort(key=lambda r: r['name'].lower())
    return rows


def _used_by(a, stem):
    """The behaviour tables (.tbl) of the archive that name this state file."""
    out = []
    pat = re.compile(r'^\s*(\w*State)\s*:\s*' + re.escape(stem) + r'\s*$', re.I | re.M)
    for e in a:
        if not e.name.lower().endswith('.tbl'):
            continue
        try:
            text = a.read(e).decode('latin-1')
        except Exception:                                   # noqa: BLE001
            continue
        for m in pat.finditer(text):
            out.append({'table': e.name, 'slot': m.group(1)})
    return out


def _is_actb(name):
    return name.lower().endswith('.actb')


def _is_acttbl(name):
    return name.lower().endswith('.acttbl')


def _is_tbl(name):
    return name.lower().endswith('.tbl')


def _is_csv(name):
    return name.lower().endswith('.csv')


def _state_names(s, archive):
    out = set()
    for arc in {archive, 'SWAT.DAT'}:
        try:
            out |= {e.name.lower()[:-7] for e in s.disc.archive(arc) if e.name.lower().endswith('.stateb')}
        except Exception:                                   # noqa: BLE001
            pass
    return out


def read_tbl(s, archive, name):
    from . import tblfile as T
    a = s.disc.archive(archive)
    data = a.read(name)
    try:
        doc = T.parse(data)
    except T.Bad as ex:
        return {'ok': False, 'error_text': 'This file does not read as a behaviour table: %s' % ex, 'size': len(data)}
    stem = name.rsplit('.', 1)[0].lower()
    users = []                                          # the level enemy lists (.enm) that give an enemy this table
    pat = re.compile(r'\bTable\s+' + re.escape(stem) + r'\b', re.I)
    for e in a:
        if e.name.lower().endswith('.enm'):
            try:
                if pat.search(a.read(e).decode('latin-1')):
                    users.append(e.name)
            except Exception:                               # noqa: BLE001
                pass
    known = _state_names(s, archive)
    ed = T.to_edit(doc)
    _d, _p, warns = T.from_edit(ed, known)
    return {'ok': True, 'kind': 'tbl', 'archive': archive, 'name': name, 'size': len(data), 'doc': ed,
            'text': T.text(doc), 'used_by_enemies': users, 'warnings': warns, 'states': sorted(known),
            'slots': list(T.SLOTS)}


def machine(s, archive, name):
    """A behaviour table's whole machine for the Logic Bricks view: its slots and every state file they name (in the
    table's archive, else SWAT.DAT, as the game looks them up), each with its states in the edit form."""
    from . import tblfile as T
    a = s.disc.archive(archive)
    try:
        doc = T.parse(a.read(name))
    except Exception as ex:                                 # noqa: BLE001
        return {'ok': False, 'error_text': 'This table does not read: %s' % ex}
    slots = [{'key': x['key'], 'value': x['value']} for x in doc['lines'] if x['kind'] == 'slot']
    files, seen = [], set()
    for sl in slots:
        stem = sl['value'].strip()
        if not stem or stem.lower() in seen:
            continue
        seen.add(stem.lower())
        fname = stem.lower() + '.stateb'
        for arc in (archive, 'SWAT.DAT'):
            try:
                arch = s.disc.archive(arc)
                names = _names(arch)
                if fname in names:
                    d = S.parse(arch.read(names[fname]))
                    files.append({'stem': stem, 'name': names[fname], 'archive': arc,
                                  'states': S.to_edit(d)['states']})
                    break
            except Exception:                               # noqa: BLE001
                continue
    return {'ok': True, 'slots': slots, 'files': files}


def _action_names(s, archive):
    """The .actb names (lower case, no extension) a table in `archive` can pick: its own and SWAT.DAT's."""
    out = set()
    for arc in {archive, 'SWAT.DAT'}:
        try:
            out |= {e.name.lower()[:-5] for e in s.disc.archive(arc) if e.name.lower().endswith('.actb')}
        except Exception:                                   # noqa: BLE001
            pass
    return out


def action_files(s, archive):
    """[[name, kind]] of every action a name can reach from `archive`, the way the game looks one up (its own archive,
    then SWAT.DAT; <name>.csv first, then .acttbl, then .actb): for the editors' action drop-downs (2026-12-08)."""
    rank = {'csv': 0, 'acttbl': 1, 'actb': 2}
    best = {}
    for arc in dict.fromkeys([archive, 'SWAT.DAT']):
        try:
            a = s.disc.archive(arc)
        except Exception:                                   # noqa: BLE001
            continue
        tables = None
        for e in a:
            low = e.name.lower()
            stem, _, ext = e.name.rpartition('.')
            ext = ext.lower()
            if ext not in rank:
                continue
            if ext == 'csv':
                if tables is None:
                    tables = _csv_tables(s, a, arc)
                if low not in tables:
                    continue
            k = stem.lower()
            if k not in best or rank[ext] < rank[best[k][1]]:   # same kind in both: the level's own (seen first)
                best[k] = (stem, ext, arc)
    return sorted([[v[0], v[1]] for v in best.values()], key=lambda x: x[0].lower())


def _pick_names(s, archive):
    """Every name a choice table can give: .actb, .acttbl and .csv tables (the game looks them up the same way)."""
    out = set()
    for arc in {archive, 'SWAT.DAT'}:
        try:
            out |= {e.name.lower().rsplit('.', 1)[0] for e in s.disc.archive(arc)
                    if e.name.lower().endswith(('.actb', '.acttbl', '.csv'))}
        except Exception:                                   # noqa: BLE001
            pass
    return out


def _users(a, stem):
    users = []
    pat = ('"%s"' % stem.lower()).encode()
    for e in a:
        if e.name.lower().endswith('.stateb'):
            try:
                if pat in a.read(e).lower():
                    users.append(e.name)
            except Exception:                               # noqa: BLE001
                pass
        if len(users) > 40:
            break
    return users


def read_csv(s, archive, name):
    from . import csvtable as C
    a = s.disc.archive(archive)
    data = a.read(name)
    try:
        doc = C.parse(data)
    except C.Bad as ex:
        return {'ok': False, 'error_text': 'This .csv is not an action choice table (16 lines of 32 names): %s' % ex,
                'size': len(data)}
    known = _pick_names(s, archive)
    ed = C.to_edit(doc)
    _d, _p, warns = C.from_edit(ed, known)
    return {'ok': True, 'kind': 'csv', 'archive': archive, 'name': name, 'size': len(data), 'doc': ed,
            'text': C.text(doc), 'used_by_states': _users(a, name.rsplit('.', 1)[0]), 'warnings': warns,
            'actions': sorted(known), 'action_files': action_files(s, archive)}


def read_acttbl(s, archive, name):
    from . import acttblfile as T
    a = s.disc.archive(archive)
    data = a.read(name)
    try:
        doc = T.parse(data)
    except T.Bad as ex:
        return {'ok': False, 'error_text': 'This file does not read as a weighted action table: %s' % ex,
                'size': len(data)}
    stem = name.rsplit('.', 1)[0]
    users = []
    pat = '"%s"' % stem.lower()
    for e in a:
        if e.name.lower().endswith('.stateb'):
            try:
                if pat.encode() in a.read(e).lower():
                    users.append(e.name)
            except Exception:                               # noqa: BLE001
                pass
        if len(users) > 40:
            break
    known = _action_names(s, archive)
    ed = T.to_edit(doc)
    _d, _p, warns = T.from_edit(ed, known)
    return {'ok': True, 'kind': 'acttbl', 'archive': archive, 'name': name, 'size': len(data), 'doc': ed,
            'text': T.text(doc), 'used_by_states': users, 'warnings': warns,
            'actions': sorted(known), 'action_files': action_files(s, archive)}


def read_actb(s, archive, name):
    from . import actbfile as AF
    a = s.disc.archive(archive)
    data = a.read(name)
    try:
        doc = AF.parse(data)
    except S.Bad as ex:
        return {'ok': False, 'error_text': 'This file does not read as an action table: %s' % ex, 'size': len(data)}
    if doc['end'] != doc['size']:
        return {'ok': False, 'error_text': 'This file has %d bytes past its end the game never reads: a test file or '
                'an older layout, not one of the game\'s working files' % (doc['size'] - doc['end']),
                'size': len(data)}
    stem = name.rsplit('.', 1)[0]
    users = []
    pat = '"%s"' % stem.lower()
    for e in a:
        if e.name.lower().endswith('.stateb'):
            try:
                if pat.encode() in a.read(e).lower():
                    users.append(e.name)
            except Exception:                               # noqa: BLE001
                pass
        if len(users) > 40:
            break
    return {'ok': True, 'kind': 'actb', 'archive': archive, 'name': name, 'size': len(data),
            'doc': AF.to_edit(doc), 'text': AF.text(doc), 'used_by_states': users}


def read(s, archive, name):
    if _is_actb(name):
        return read_actb(s, archive, name)
    if _is_acttbl(name):
        return read_acttbl(s, archive, name)
    if _is_tbl(name):
        return read_tbl(s, archive, name)
    if _is_csv(name):
        return read_csv(s, archive, name)
    a = s.disc.archive(archive)
    data = a.read(name)
    try:
        doc = S.parse(data)
    except S.Bad as ex:
        return {'ok': False, 'error_text': 'This file does not read as a state machine: %s' % ex,
                'size': len(data)}
    if doc['end'] != doc['size']:
        return {'ok': False, 'error_text': 'This file has %d bytes past its end the game never reads: it is not one '
                'of the game\'s working files' % (doc['size'] - doc['end']), 'size': len(data)}
    stem = name.rsplit('.', 1)[0]
    actions = sorted({e.name.rsplit('.', 1)[0] for e in a if e.name.lower().endswith(('.actb', '.acttbl'))},
                     key=str.lower)
    if archive.upper() != 'SWAT.DAT':
        try:
            actions = sorted(set(actions) | {e.name.rsplit('.', 1)[0] for e in s.disc.archive('SWAT.DAT')
                                             if e.name.lower().endswith(('.actb', '.acttbl'))}, key=str.lower)
        except Exception:                                   # noqa: BLE001
            pass
    return {'ok': True, 'kind': 'stateb', 'archive': archive, 'name': name, 'size': len(data), 'doc': S.to_edit(doc),
            'text': S.text(doc), 'used_by': _used_by(a, stem), 'actions': actions,
            'action_files': action_files(s, archive)}


def _fmt(name):
    """(from_edit, write, parse, text) of the file's kind."""
    if _is_actb(name or ''):
        from . import actbfile as AF
        return AF.from_edit, AF.write, AF.parse, AF.text
    if _is_acttbl(name or ''):
        from . import acttblfile as T
        return (lambda ed: T.from_edit(ed)[:2], T.write,
                lambda d: dict(T.parse(d), end=len(d), size=len(d)), T.text)
    if _is_tbl(name or ''):
        from . import tblfile as TB
        return (lambda ed: TB.from_edit(ed)[:2], TB.write,
                lambda d: dict(TB.parse(d), end=len(d), size=len(d)), TB.text)
    if _is_csv(name or ''):
        from . import csvtable as C
        return (lambda ed: C.from_edit(ed)[:2], C.write,
                lambda d: dict(C.parse(d), end=len(d), size=len(d)), C.text)
    return S.from_edit, S.write, S.parse, S.text


def _warns(s, archive, name, ed):
    if _is_acttbl(name):
        from . import acttblfile as T
        return T.from_edit(ed, _action_names(s, archive))[2]
    if _is_tbl(name):
        from . import tblfile as TB
        return TB.from_edit(ed, _state_names(s, archive))[2]
    if _is_csv(name):
        from . import csvtable as C
        return C.from_edit(ed, _pick_names(s, archive))[2]
    return None


def check(ed, name='', s=None, archive='SWAT.DAT'):
    fe, wr, pa, tx = _fmt(name)
    doc, probs = fe(ed)
    out = {'ok': not probs, 'problems': probs}
    if s is not None and not probs:
        w = _warns(s, archive, name, ed)
        if w is not None:
            out['warnings'] = w
    if not probs:
        data = wr(doc)
        out['size'] = len(data)
        out['text'] = tx(pa(data))
    return out


def save(s, archive, name, ed):
    fe, wr, pa, _tx = _fmt(name)
    doc, probs = fe(ed)
    if probs:
        return {'ok': False, 'problems': probs, 'error_text': 'Not saved: ' + probs[0]}
    data = wr(doc)
    back = pa(data)                                         # what the game will read
    if back['end'] != len(data):
        return {'ok': False, 'error_text': 'Not saved: the file did not read back whole'}
    s.write(archive, name, data, label='AI Logic: %s' % name)
    out = {'ok': True, 'size': len(data), 'side': 'xbox' if s._xbox_side() else 'ps2'}
    w = _warns(s, archive, name, ed)
    if w is not None:
        out['warnings'] = w
    return out


def template(kind):
    """A new file's starting point."""
    if kind == 'actb':
        return {'actions': [{'name': None, 'head': [], 'kind': 'cmds', 'when': '1 != 0', 'cmds': []}]}
    if kind == 'acttbl':
        return {'weights': ['1.0'], 'rows': [['DoNothing'] for _ in range(16)], 'same': True}
    if kind == 'csv':
        return {'levels': [[{'name': 'DoNothing', 'count': 32}] for _ in range(16)], 'same': True, 'cells': [],
                'nl': '\r\n', 'tail': '', 'trail': True}
    if kind == 'tbl':
        return {'nl': '\r\n', 'lines': [{'kind': 'slot', 'pre': '', 'key': k, 'sep': ':' + ' ' * (19 - len(k)),
                                          'value': 'completely_inactive_start', 'rest': ''}
                                         for k in ('StartState', 'AttackState', 'DodgeState', 'SearchState')]}
    if kind == 'blank':
        return {'version': 1.0, 'states': [{'name': 'reset', 'items': [
            {'kind': 'event', 'event': 0, 'params': []}]}]}
    return None


def new(s, archive, name, ed=None, copy_of=None):
    """A new .stateb in `archive` -> {ok, where, note}."""
    from .studio import _data_editor_for
    name = (name or '').strip().lower()
    if not name.endswith(('.stateb', '.actb', '.acttbl', '.tbl', '.csv')):
        name += '.stateb'
    if not re.fullmatch(r'[a-z0-9_][a-z0-9_.\-]*\.(stateb|actb|acttbl|tbl|csv)', name):
        return {'ok': False, 'error_text': 'A file name is letters, digits and _ . - (it ends .stateb, .actb, '
                                           '.acttbl, .csv or .tbl)'}
    a = s.disc.archive(archive)
    if name in _names(a):
        return {'ok': False, 'error_text': '%s already has %s: open it instead' % (archive, name)}
    if copy_of:
        data = a.read(copy_of) if copy_of.lower() in _names(a) else s.disc.archive('SWAT.DAT').read(copy_of)
    else:
        fe, wr, _pa, _tx = _fmt(name)
        doc, probs = fe(ed or template('actb' if _is_actb(name) else 'acttbl' if _is_acttbl(name)
                                       else 'tbl' if _is_tbl(name) else 'csv' if _is_csv(name) else 'blank'))
        if probs:
            return {'ok': False, 'error_text': 'Not made: ' + probs[0], 'problems': probs}
        data = wr(doc)
    _fmt(name)[2](data)
    de = _data_editor_for(s)
    getattr(s, '_ailogic_cache', {}).clear()
    if s._xbox_side():
        s.write(archive, name, data, label='AI Logic: new %s' % name)
        return {'ok': True, 'name': name, 'where': 'mod',
                'note': 'Added to your mod (Game: Xbox): the next Xbox build puts it in the game.'}
    # PS2: onto the working disc's archive when there is room, and into the mod
    try:
        w = s.game.archive(archive)
        import zlib
        z = zlib.compressobj(9, zlib.DEFLATED, -15)
        packed = z.compress(data) + z.flush()
        chk = w.can_add(name, min(len(packed), len(data)))
    except Exception as ex:                                 # noqa: BLE001
        chk = {'ok': False, 'reasons': [str(ex)]}
    if chk.get('ok'):
        w.add(name, data, compress=True)
        s._mirror([(archive, name, data)])
        s._drop_level(archive)
        try:
            s._side_cache_clear()
        except Exception:                                   # noqa: BLE001
            pass
        return {'ok': True, 'name': name, 'where': 'disc',
                'note': 'Added to %s on the working disc and to your mod. A new file cannot be taken out of the '
                        'archive again (Reset to stock can); Ctrl+Z does not remove it.' % archive}
    if de is None:
        return {'ok': False, 'error_text': '%s has no room for a new file: %s' % (archive, '; '.join(chk['reasons']))}
    s._xbox_layer_ps2([(archive, name, data)])              # the Xbox does not get it until a Sync (Sync edits off)
    p = os.path.join(de.mods, *archive.lower().split('/'), name)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'wb') as fh:
        fh.write(data)
    return {'ok': True, 'name': name, 'where': 'mod',
            'note': '%s has no room for a new file right now, so it is in your mod: Build puts it in the archive '
                    '(the archive is made again with room).' % archive}
