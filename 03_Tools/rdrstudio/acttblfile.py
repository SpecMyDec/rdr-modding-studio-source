"""The .acttbl format (weighted action tables), as the game reads it (2026-12-07; loader 0x3059B8, picker 0x305B30 in
SLUS_205.00 unpacked at 0x00100000).

A plain text file, read word by word (any spaces, tabs or line breaks between words):

    columns N                       the word "columns", then how many choices each row has
    w1 w2 ... wN                    each choice's weight (its chance: they should add up to 1)
    name name ... name              16 rows of N action names (.actb files, by name, any case)
    ... (16 rows)

When a state runs an action by name, the game looks for <name>.csv (a plain 16 x 32 table of names), then
<name>.acttbl, then <name>.actb. An .acttbl picks a column by weight (a random number, less each weight in turn) from
one of its 16 rows. The row is the game's difficulty level 0-15 (0x2E27C8 -> 0x181898: Showdown always level 7,
Bounty Hunter mode 5 (flag 0x79E21C, set by the BHUNTER menu choice), else the global level at 0x7424F4; traced 2026-12-08). 796 of the disc's 832 .acttbl files repeat one row 16 times. A 17th row (22 shipped files have one) is never
read. A name the game cannot find gives no action.
"""
from __future__ import annotations

ROWS = 16


class Bad(ValueError):
    pass


def parse(data):
    """-> {'weights': [float], 'rows': [[name] * N] * 16, 'extra': words past the 16th row}"""
    text = data.decode('latin-1') if isinstance(data, (bytes, bytearray)) else data
    words = text.split()
    if not words or words[0].lower() != 'columns':
        raise Bad('it does not start with "columns"')
    try:
        n = int(words[1])
    except (IndexError, ValueError):
        raise Bad('"columns" is not followed by a number')
    if not 1 <= n <= 1000:
        raise Bad('%d columns' % n)
    wtext = words[2:2 + n]
    try:
        weights = [float(x) for x in wtext]
    except ValueError as ex:
        raise Bad('a weight is not a number: %s' % ex)
    if len(weights) < n:
        raise Bad('only %d of the %d weights' % (len(weights), n))
    cells = words[2 + n:]
    if len(cells) < ROWS * n:
        raise Bad('only %d of the %d action names (16 rows of %d)' % (len(cells), ROWS * n, n))
    rows = [cells[i * n:(i + 1) * n] for i in range(ROWS)]
    return {'weights': weights, 'wtext': wtext, 'rows': rows, 'extra': cells[ROWS * n:]}


def _fnum(v):
    s = ('%.6f' % v).rstrip('0').rstrip('.')
    return s if s not in ('', '-0') else '0'


def write(doc):
    """The text the game reads (tabs between words, CRLF line ends, as the shipped files)."""
    w = doc['weights']
    n = len(w)
    wt = doc.get('wtext')
    lines = ['columns %d\t' % n, '\t'.join(wt if wt and len(wt) == n else [_fnum(x) for x in w])]
    for r in doc['rows'][:ROWS]:
        if len(r) != n:
            raise Bad('a row has %d names, not %d' % (len(r), n))
        lines.append('\t'.join(r))
    return ('\r\n'.join(lines) + '\r\n').encode('latin-1')


def to_edit(doc):
    rows = [list(r) for r in doc['rows']]
    same = all(r == rows[0] for r in rows)
    return {'weights': list(doc.get('wtext') or [_fnum(x) for x in doc['weights']]), 'rows': rows, 'same': same,
            'extra_rows': len(doc.get('extra') or []) // max(1, len(doc['weights']))}


def from_edit(ed, known=None):
    """-> (doc, problems, warnings). known: the action names that exist (lower case), for warnings."""
    probs, warns = [], []
    ws = ed.get('weights') or []
    weights = []
    for i, x in enumerate(ws):
        try:
            weights.append(float(str(x).strip()))
        except ValueError:
            probs.append('column %d: the weight %r is not a number' % (i + 1, x))
    n = len(ws)
    if n == 0:
        probs.append('the table has no columns')
    rows = [list(r) for r in (ed.get('rows') or [])]
    if ed.get('same') and rows:
        rows = [list(rows[0]) for _ in range(ROWS)]
    if len(rows) < ROWS:
        probs.append('%d rows: the game reads 16' % len(rows))
    rows = rows[:ROWS]
    for ri, r in enumerate(rows):
        if len(r) != n:
            probs.append('level %d row has %d names, not %d' % (ri, len(r), n))
        for ci, name in enumerate(r):
            name = str(name).strip()
            if not name or any(c.isspace() for c in name):
                probs.append('level %d row, choice %d: a name is one word (no spaces)' % (ri, ci + 1))
            r[ci] = name
    if weights and not probs:
        tot = sum(weights)
        if abs(tot - 1.0) > 0.01:
            warns.append('the weights add up to %s, not 1: a random pick past the total takes the last column'
                         % _fnum(tot))
    if known is not None and not probs:
        missing = sorted({x for r in rows for x in r if x.lower() not in known})
        if missing:
            warns.append('no .actb of these names: %s (that choice gives no action)' % ', '.join(missing[:10]))
    return {'weights': weights, 'wtext': [str(x).strip() for x in ws], 'rows': rows}, probs, warns


def text(doc):
    out = ['%d choices, weights %s' % (len(doc['weights']), ', '.join(_fnum(x) for x in doc['weights']))]
    rows = doc['rows']
    if all([x.lower() for x in r] == [x.lower() for x in rows[0]] for r in rows):
        out.append('every level: ' + ', '.join(rows[0]))
    else:
        for i, r in enumerate(rows):
            out.append('level %2d: %s' % (i, ', '.join(r)))
    return '\n'.join(out)
