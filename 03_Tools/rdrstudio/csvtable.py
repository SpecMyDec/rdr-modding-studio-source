"""Action choice tables (.csv): 16 rows of 32 action names, comma separated (2026-12-08).

Read from the game's own code: when a state runs an action by name, the game looks for <name>.csv first, then
<name>.acttbl, then <name>.actb (0x2E0360). The .csv class (0x3054F0, loader 0x305640) reads 16 rows x 32 names
with the "," tokenizer; it never reads past the 512th name, so extra lines (9 shipped files have 11) are ignored.
Each pick (0x305718) takes the row of the difficulty level (0-15, the same row rule as .acttbl: Showdown always 7)
and a random column out of 32, every column the same chance: a name's chance is how many of the 32 cells it fills.

Other .csv files (sound lists, fire / accuracy tables with a header line) are NOT this kind: is_table() tells them
apart. The edit form groups each row into {name, count}; a row whose counts did not change keeps its exact cell
order, so an untouched file writes back byte for byte.
"""
from __future__ import annotations

import collections
import re

ROWS, COLS = 16, 32
_NAME = re.compile(r'^[A-Za-z0-9_.\-]+$')


class Bad(Exception):
    pass


def _lines(data):
    text = data.decode('latin-1')
    nl = '\r\n' if '\r\n' in text else '\n'
    return text, nl, text.split(nl)


def parse(data):
    """-> {'rows': [[name] * 32] * 16, 'nl', 'tail': text after the 16th row line, 'trail': True if the 16th row ends
    with a line break}"""
    text, nl, lines = _lines(data)
    rows = []
    i = 0
    while len(rows) < ROWS and i < len(lines):
        ln = lines[i]
        i += 1
        if not ln.strip():
            raise Bad('line %d is empty (the game reads 16 lines of 32 names)' % i)
        cells = [c.strip() for c in ln.split(',')]
        if len(cells) != COLS:
            raise Bad('line %d has %d names, not %d' % (i, len(cells), COLS))
        rows.append(cells)
    if len(rows) < ROWS:
        raise Bad('only %d lines of names (the game reads 16)' % len(rows))
    rest = lines[i:]
    trail = bool(rest)
    tail = nl.join(rest) if rest else ''
    return {'rows': rows, 'nl': nl, 'tail': tail, 'trail': trail}


def is_table(data):
    try:
        parse(data)
        return True
    except (Bad, UnicodeDecodeError):
        return False


def write(doc):
    nl = doc.get('nl') or '\r\n'
    out = nl.join(','.join(r) for r in doc['rows'])
    if doc.get('trail', True):
        out += nl + (doc.get('tail') or '')
    return out.encode('latin-1')


def _group(row):
    c = collections.Counter(row)
    order = list(dict.fromkeys(row))
    return [{'name': n, 'count': c[n]} for n in order]


def to_edit(doc):
    rows = doc['rows']
    same = all(r == rows[0] for r in rows)
    return {'levels': [_group(r) for r in rows], 'same': same, 'cells': rows, 'nl': doc['nl'],
            'tail': doc['tail'], 'trail': doc['trail'], 'extra_lines': len([x for x in doc['tail'].splitlines()
                                                                           if x.strip()])}


def from_edit(ed, known=None):
    """-> (doc, problems, warnings)"""
    probs, warns = [], []
    levels = ed.get('levels') or []
    if ed.get('same') and levels:
        levels = [levels[0]] * ROWS
    if len(levels) != ROWS:
        probs.append('%d levels: the game reads 16' % len(levels))
        return None, probs, warns
    cells = ed.get('cells') or []
    rows = []
    def where(li):
        return 'every level' if ed.get('same') else 'level %d' % li
    for li, lv in enumerate(levels):
        tot = 0
        row = []
        for ent in lv:
            name = str(ent.get('name') or '').strip()
            try:
                n = int(ent.get('count') or 0)
            except (TypeError, ValueError):
                n = -1
            if n < 0:
                probs.append('%s: a count is not a whole number' % where(li))
                continue
            if n == 0:
                continue
            if not _NAME.match(name):
                probs.append('%s: "%s" is not an action name (one word, no commas)' % (where(li), name))
                continue
            tot += n
            row += [name] * n
        if tot != COLS and not probs:
            probs.append('%s: the counts add up to %d, not 32' % (where(li), tot))
        old = cells[li] if li < len(cells) else None
        if old and collections.Counter(old) == collections.Counter(row):
            row = list(old)                                 # unchanged: keep the file's own cell order
        rows.append(row)
    if probs:
        return None, probs, warns
    if known is not None:
        missing = sorted({x for r in rows for x in r if x.lower() not in known})
        if missing:
            warns.append('no action of these names: %s (that pick gives no action)' % ', '.join(missing[:10]))
    doc = {'rows': rows, 'nl': ed.get('nl') or '\r\n', 'tail': ed.get('tail') or '', 'trail': ed.get('trail', True)}
    return doc, probs, warns


def text(doc):
    rows = doc['rows']
    def one(r):
        return ', '.join('%s %d/32' % (g['name'], g['count']) for g in _group(r))
    if all(r == rows[0] for r in rows):
        return 'every level: ' + one(rows[0])
    return '\n'.join('level %2d: %s' % (i, one(r)) for i, r in enumerate(rows))
