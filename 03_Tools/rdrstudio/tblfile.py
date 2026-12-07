"""Behaviour tables (.tbl): which state file (.stateb) a character uses for each of its state slots (2026-12-07).

A text file of `Slot:  state_file_name   // comment` lines (3,275 on the disc, every one of this kind):

    StartState:        ghost_tutor_start
    AttackState:       ghost_tutor_start  //old_attack
    ...

The slot names are read without regard to case (the shipped files mix StartState / startstate); the value is the first
word after the colon, a .stateb by name without its extension; `//` starts a comment. A level's .enm names the table an
enemy uses (Enemy { Table ghost_tutor }), Showdown bots get theirs from multichar.swui. The files of one table's slots
make ONE state machine, joined by state names ("go to" lines).

The editor keeps every line as it is written (spacing, comments, line ends) and changes only the values edited.
"""
from __future__ import annotations

import re

SLOTS = ('StartState', 'AttackState', 'DodgeState', 'SearchState', 'PartnerState', 'EndState', 'SpecialState',
         'DontMoveState', 'UniversalState', 'DeadState', 'AlwaysState')
_LINE = re.compile(r'^(\s*)([A-Za-z_]\w*)(\s*:[ \t]*)([^\s/]*)(.*)$')


class Bad(ValueError):
    pass


def parse(data):
    """-> {'lines': [{'kind': 'slot', 'pre', 'key', 'sep', 'value', 'rest'} | {'kind': 'raw', 'text'}], 'nl': '\\r\\n'}"""
    text = data.decode('latin-1') if isinstance(data, (bytes, bytearray)) else data
    nl = '\r\n' if '\r\n' in text else '\n'
    parts = text.split(nl)
    lines = []
    for ln in parts:
        m = _LINE.match(ln)
        if m and not ln.lstrip().startswith('//'):
            lines.append({'kind': 'slot', 'pre': m.group(1), 'key': m.group(2), 'sep': m.group(3),
                          'value': m.group(4), 'rest': m.group(5)})
        else:
            lines.append({'kind': 'raw', 'text': ln})
    if not any(x['kind'] == 'slot' for x in lines):
        raise Bad('no "Slot: state_file" lines')
    return {'lines': lines, 'nl': nl}


def write(doc):
    out = []
    for x in doc['lines']:
        if x['kind'] == 'slot':
            out.append('%s%s%s%s%s' % (x.get('pre', ''), x['key'], x.get('sep') or ':        ', x['value'],
                                       x.get('rest', '')))
        else:
            out.append(x['text'])
    return doc.get('nl', '\r\n').join(out).encode('latin-1')


def slots(doc):
    return {x['key'].lower(): x['value'] for x in doc['lines'] if x['kind'] == 'slot'}


def to_edit(doc):
    return {'lines': [dict(x) for x in doc['lines']], 'nl': doc['nl']}


def from_edit(ed, known=None):
    """-> (doc, problems, warnings). known: the .stateb names (lower case, no extension) there are."""
    probs, warns = [], []
    lines = []
    seen = {}
    for i, x in enumerate(ed.get('lines') or []):
        if x.get('kind') == 'slot':
            key = str(x.get('key') or '').strip()
            val = str(x.get('value') or '').strip()
            if not re.fullmatch(r'[A-Za-z_]\w*', key):
                probs.append('line %d: %r is not a slot name' % (i + 1, key))
                continue
            if not val or any(c.isspace() for c in val) or '/' in val:
                probs.append('line %d (%s): the state file is one word (no spaces)' % (i + 1, key))
            if key.lower() in seen:
                warns.append('%s is given twice (lines %d and %d)' % (key, seen[key.lower()], i + 1))
            seen[key.lower()] = i + 1
            if known is not None and val and val.lower() not in known:
                warns.append('%s: there is no %s.stateb' % (key, val))
            y = dict(x)
            y['key'], y['value'] = key, val
            lines.append(y)
        else:
            lines.append({'kind': 'raw', 'text': str(x.get('text', ''))})
    if 'startstate' not in seen:
        warns.append('no StartState: the character has no state to start in')
    return {'lines': lines, 'nl': ed.get('nl') or '\r\n'}, probs, warns


def text(doc):
    return '\n'.join(('%s: %s%s' % (x['key'], x['value'], ('   ' + x['rest'].strip()) if x['rest'].strip() else ''))
                     if x['kind'] == 'slot' else x['text'] for x in doc['lines']).strip()
