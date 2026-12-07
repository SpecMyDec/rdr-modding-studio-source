"""The .actb format (action tables), as the game reads it (2026-12-06; loader 0x2DC970 in SLUS_205.00 unpacked at
0x00100000). The older rdrstudio/actb.py reads these files by guesswork; this module is the game's own grammar.

  file      "version\0"  f32 1.0 (the game refuses anything else)  u32 nactions  action*
  action    up to two header words (0x2D7D50):
              2: cstr name -- then the next header word
              0: u32 0, cond, u32 ncmds, command*                       (0x2D7E70: run the commands when cond holds)
              1: u32 n (0..10)                                          (0x2DC3B0)
              anything else: nothing (it counts as a header word)
  command   u32 opcode (1001..1571), then its arguments as its handler in the dispatcher 0x2D81C0 reads them (jump table
            0x524490). 296 opcodes have a handler; any other number reads nothing more (the default is a plain return).
  arguments int / float / str (NUL-terminated) / vec3 (3 floats) / SUBJECT / OPERAND / COND (rdrstudio/stateb.py).

13,353 of the disc's 13,403 .actb files decode exactly with this; the other 50 are test files and leftovers in an
older layout (crap.actb, crash.actb, ghost_test, talk_some_smack_*, ...). Every decoded file writes back byte for byte.
"""
import struct

from . import stateb as S

# the arguments each opcode's handler reads, in order (traced from the handlers' code)
OPS = {
    1001: [],
    1002: ['int'],
    1003: ['str'],
    1004: ['float', 'int'],
    1005: ['float', 'int'],
    1006: ['float', 'int'],
    1007: ['float', 'int'],
    1008: ['float'],
    1009: ['float', 'int'],
    1010: [],
    1011: ['int'],
    1012: ['int'],
    1013: ['int'],
    1014: ['int'],
    1015: ['str'],
    1016: [],
    1017: [],
    1018: ['SUBJECT'],
    1019: ['SUBJECT'],
    1020: ['int', 'int', 'int', 'int'],
    1030: ['int', 'int', 'int', 'int'],
    1031: ['float', 'int', 'int'],
    1032: ['float', 'float', 'float'],
    1033: [],
    1035: ['SUBJECT'],
    1050: ['str', 'float'],
    1060: ['SUBJECT', 'int'],
    1061: ['OPERAND', 'int'],
    1065: ['SUBJECT', 'int', 'str'],
    1066: ['OPERAND', 'int', 'str'],
    1067: ['int', 'int'],
    1068: ['int', 'int'],
    1070: ['float', 'int', 'float'],
    1080: ['float', 'int'],
    1088: ['int'],
    1090: [],
    1100: [],
    1110: [],
    1120: [],
    1121: [],
    1122: [],
    1130: ['int'],
    1140: ['int'],
    1152: ['int'],
    1153: ['int'],
    1160: [],
    1161: [],
    1170: ['float', 'int'],
    1172: ['float', 'int'],
    1173: ['SUBJECT', 'float', 'int'],
    1174: ['float', 'int', 'str'],
    1175: ['float', 'int', 'float'],
    1176: ['float', 'int'],
    1180: [],
    1191: [],
    1193: [],
    1195: [],
    1200: ['float', 'int'],
    1205: [],
    1206: ['str'],
    1209: ['float'],
    1210: ['int'],
    1215: ['float', 'float'],
    1220: ['int'],
    1230: ['float', 'int'],
    1232: ['float', 'int'],
    1233: ['int', 'float', 'float', 'float'],
    1238: ['int'],
    1239: [],
    1241: [],
    1245: [],
    1246: ['str'],
    1260: ['int'],
    1265: [],
    1270: ['float'],
    1272: ['float'],
    1280: ['float', 'int', 'float'],
    1282: ['float', 'int', 'float'],
    1284: ['float', 'int', 'float'],
    1286: [],
    1290: ['float'],
    1292: [],
    1294: [],
    1296: ['int'],
    1298: ['int'],
    1300: [],
    1302: ['int'],
    1303: ['int'],
    1305: [],
    1306: [],
    1308: [],
    1309: ['float'],
    1310: ['int'],
    1311: ['int'],
    1313: ['int'],
    1315: ['int', 'int'],
    1317: [],
    1319: [],
    1320: ['float'],
    1322: ['float', 'int', 'int', 'float', 'float'],
    1324: ['float', 'int', 'int'],
    1325: [],
    1326: [],
    1328: ['int', 'int'],
    1331: ['float', 'float', 'float', 'float'],
    1333: ['float'],
    1335: ['float'],
    1337: [],
    1339: ['int'],
    1341: [],
    1343: ['int', 'int'],
    1344: ['int', 'float'],
    1345: ['int', 'float'],
    1346: ['int', 'int', 'float'],
    1347: ['float'],
    1348: ['float'],
    1349: ['float'],
    1351: ['float'],
    1352: ['str', 'int'],
    1353: ['float', 'float'],
    1355: ['float', 'float'],
    1357: ['int'],
    1359: ['int'],
    1360: [],
    1361: [],
    1362: [],
    1363: [],
    1364: [],
    1365: [],
    1367: [],
    1369: ['int', 'float'],
    1371: ['int', 'float'],
    1373: ['int'],
    1375: ['int'],
    1377: ['int', 'int', 'float', 'float'],
    1379: ['int', 'float'],
    1381: ['SUBJECT'],
    1385: [],
    1386: ['int', 'OPERAND'],
    1387: ['int', 'OPERAND'],
    1388: [],
    1389: [],
    1390: [],
    1391: [],
    1393: ['int'],
    1395: ['float', 'float'],
    1396: ['float', 'float', 'float'],
    1397: [],
    1399: [],
    1401: [],
    1403: [],
    1405: [],
    1406: ['SUBJECT', 'int'],
    1407: ['SUBJECT', 'int'],
    1408: ['float', 'float', 'float', 'float'],
    1410: [],
    1412: [],
    1414: ['int'],
    1416: ['int'],
    1418: ['int', 'str', 'str', 'float', 'float', 'float'],
    1419: ['int', 'float'],
    1421: [],
    1423: ['SUBJECT'],
    1424: [],
    1426: [],
    1428: [],
    1430: [],
    1432: [],
    1433: [],
    1434: [],
    1436: ['int'],
    1438: ['int'],
    1439: ['int', 'int'],
    1440: [],
    1442: ['str'],
    1444: ['str'],
    1446: ['str'],
    1448: [],
    1449: [],
    1450: ['int', 'str'],
    1451: [],
    1452: [],
    1453: ['int'],
    1454: ['int', 'float'],
    1455: ['int', 'float'],
    1456: ['float', 'int'],
    1457: [],
    1458: ['str'],
    1459: ['str'],
    1460: [],
    1461: [],
    1462: ['str', 'vec3'],
    1463: ['str'],
    1464: ['str'],
    1465: ['str'],
    1466: ['str'],
    1467: ['str'],
    1468: ['int', 'SUBJECT'],
    1469: ['int', 'SUBJECT'],
    1470: [],
    1471: [],
    1472: [],
    1473: [],
    1474: ['int'],
    1475: ['SUBJECT', 'float'],
    1476: [],
    1477: [],
    1478: [],
    1481: ['int', 'str', 'str'],
    1482: ['int', 'float'],
    1483: [],
    1484: [],
    1485: [],
    1486: [],
    1487: ['str'],
    1488: [],
    1489: [],
    1490: ['str'],
    1491: [],
    1492: [],
    1493: [],
    1494: [],
    1495: [],
    1496: [],
    1497: [],
    1498: [],
    1499: [],
    1500: ['float', 'int'],
    1501: ['int', 'str'],
    1502: [],
    1503: ['float'],
    1504: ['float'],
    1505: ['int'],
    1506: ['int', 'int'],
    1507: ['str'],
    1508: ['int', 'float'],
    1509: ['int'],
    1510: ['int'],
    1511: [],
    1512: [],
    1513: ['SUBJECT'],
    1514: ['SUBJECT'],
    1515: ['str'],
    1516: [],
    1517: [],
    1518: ['str'],
    1519: [],
    1520: [],
    1521: [],
    1522: ['str'],
    1523: ['str'],
    1524: ['str'],
    1525: ['str', 'vec3'],
    1526: ['str', 'vec3'],
    1527: [],
    1528: [],
    1529: [],
    1530: [],
    1531: [],
    1532: [],
    1533: ['float'],
    1534: ['str'],
    1535: [],
    1536: [],
    1537: [],
    1538: ['float'],
    1539: ['str'],
    1540: ['SUBJECT'],
    1541: ['str'],
    1542: ['int'],
    1543: ['str'],
    1544: ['str', 'int'],
    1546: [],
    1547: [],
    1548: ['str', 'vec3'],
    1549: [],
    1550: [],
    1551: ['int', 'int'],
    1552: [],
    1553: ['int'],
    1554: ['int'],
    1555: ['int', 'str'],
    1556: [],
    1557: ['int', 'float'],
    1558: ['SUBJECT', 'str', 'float'],
    1559: ['int', 'int'],
    1560: ['int'],
    1561: ['int', 'float'],
    1563: ['float', 'float'],
    1564: [],
    1565: [],
    1566: ['str'],
    1567: ['str'],
    1568: ['SUBJECT', 'int'],
    1569: [],
    1571: ['int', 'SUBJECT', 'int', 'float', 'int', 'SUBJECT'],
}


def _int_list(r):
    n = r.u32()
    return [('int', n)] + [('int', r.u32()) for _ in range(n if 0 < n < 10000 else 0)]


def _op1311(r):
    sub = r.u32()
    out = [('int', sub)]
    if sub in (0, 1, 5, 6, 8, 9):
        out.append(('SUBJECT', S.subject(r)))
    elif sub in (2, 3):
        out += [('SUBJECT', S.subject(r)), ('SUBJECT', S.subject(r))]
    elif sub == 4:
        out.append(('int', r.u32()))
    elif sub == 7:
        out.append(('str', r.cstr()))
    return out


def _op1315(r):
    a = r.u32()
    return [('int', a), ('int', r.u32())] if 1 <= a <= 4 else [('int', a)]


# opcodes whose handler reads by a value (worked out from the code by hand)
SPECIAL = {
    1311: _op1311,
    1315: _op1315,
    1328: _int_list, 1067: _int_list, 1068: _int_list,
    1442: lambda r: [('str', r.cstr()), ('int', r.u32())],
    1468: lambda r: [('int', r.u32()), ('SUBJECT', S.subject(r))],
    1469: lambda r: [('int', r.u32())],
}
SPECIAL_HELP = {
    1311: 'a kind (0-9), then: 0 1 5 6 8 9 one who, 2 3 two whos, 4 a number, 7 a name',
    1315: 'a number; 1-4 take one number more',
    1328: 'a count, then that many numbers', 1067: 'a count, then that many numbers',
    1068: 'a count, then that many numbers',
}


def _arg(r, kind):
    if kind == 'int':
        return r.u32()
    if kind == 'float':
        return r.f32()
    if kind == 'str':
        return r.cstr()
    if kind == 'vec3':
        return [r.f32(), r.f32(), r.f32()]
    if kind == 'SUBJECT':
        return S.subject(r)
    if kind == 'OPERAND':
        return S.operand(r)
    if kind == 'COND':
        return S.cond(r)
    raise S.Bad('argument kind %r' % kind)


def command(r):
    op = r.u32()
    if op in SPECIAL:
        return {'op': op, 'args': SPECIAL[op](r)}
    return {'op': op, 'args': [(k, _arg(r, k)) for k in OPS.get(op, ())]}


def action(r):
    out = {'head': []}
    tokens = 0
    while tokens < 2:
        k = r.u32()
        if k == 2:
            out['head'].append(('name', r.cstr()))
            tokens += 1
            continue
        if k == 0:
            out['when'] = S.cond(r)
            n = r.u32()
            if n > 20000:
                raise S.Bad('command count %d at %#x' % (n, r.i - 4))
            out['cmds'] = [command(r) for _ in range(n)]
            return out
        if k == 1:
            out['one'] = r.u32()
            return out
        out['head'].append(('word', k))
        tokens += 1
    return out


def parse(data):
    if data[:8] != b'version\0':
        raise S.Bad('no version header')
    r = S.R(data, 8)
    ver = r.f32()
    if ver != 1.0:
        raise S.Bad('version %g: the game reads 1.0 only' % ver)
    n = r.u32()
    return {'actions': [action(r) for _ in range(n)], 'end': r.i, 'size': len(data)}


def _w_arg(w, kind, v):
    if kind == 'int':
        w.u32(int(v))
    elif kind == 'float':
        w.f32(float(v))
    elif kind == 'str':
        w.cstr(v)
    elif kind == 'vec3':
        for x in v:
            w.f32(float(x))
    elif kind == 'SUBJECT':
        S.w_subject(w, v)
    elif kind == 'OPERAND':
        S.w_operand(w, v)
    elif kind == 'COND':
        S.w_cond(w, v)


def write(doc):
    w = S.W()
    w.b += b'version\0'
    w.f32(1.0)
    w.u32(len(doc['actions']))
    for a in doc['actions']:
        for k, v in a.get('head', []):
            if k == 'name':
                w.u32(2)
                w.cstr(v)
            else:
                w.u32(v)
        if 'cmds' in a:
            w.u32(0)
            S.w_cond(w, a['when'])
            w.u32(len(a['cmds']))
            for c in a['cmds']:
                w.u32(c['op'])
                for k, v in c['args']:
                    _w_arg(w, k, v)
        elif 'one' in a:
            w.u32(1)
            w.u32(a['one'])
    return bytes(w.b)


# ---------------------------------------------------------------- the editor's text form (Logic > AI Logic)
KINDS = ('int', 'float', 'str', 'vec3', 'SUBJECT', 'OPERAND', 'COND')


def arg_text(kind, v):
    if kind == 'int':
        return str(v - (1 << 32) if v >= 1 << 31 else v)
    if kind == 'float':
        return S.fnum(v)
    if kind == 'str':
        return v
    if kind == 'vec3':
        return ', '.join(S.fnum(x) for x in v)
    if kind == 'SUBJECT':
        return S.t_subject(v)
    if kind == 'OPERAND':
        return S.t_operand(v)
    if kind == 'COND':
        return S.t_cond(v)
    return str(v)


def arg_value(kind, text):
    t = str(text if text is not None else '').strip()
    if kind == 'int':
        n = int(float(t)) if t else 0
        return n & 0xFFFFFFFF
    if kind == 'float':
        if t.startswith('#'):
            return struct.unpack('<f', struct.pack('<I', int(t[1:], 16)))[0]
        return float(t) if t else 0.0
    if kind == 'str':
        return str(text if text is not None else '')
    if kind == 'vec3':
        parts = [x.strip() for x in t.split(',')]
        if len(parts) != 3:
            raise S.TextError('three numbers, x, y, z')
        return [float(x) for x in parts]
    if kind == 'SUBJECT':
        return S.parse_subject(t)
    if kind == 'OPERAND':
        return S.parse_operand(t)
    if kind == 'COND':
        return S.parse_cond(t)
    raise S.TextError('unknown kind %r' % kind)


def layout(op):
    """The argument kinds an opcode takes (None: it depends on its values -- SPECIAL_HELP says how)."""
    if op in SPECIAL:
        return None
    return list(OPS.get(op, ()))


def to_edit(doc):
    acts = []
    for a in doc['actions']:
        e = {'name': next((v for k, v in a.get('head', []) if k == 'name'), None),
             'head': [[k, v] for k, v in a.get('head', [])]}
        if 'cmds' in a:
            e['kind'] = 'cmds'
            e['when'] = S.t_cond(a['when'])
            e['cmds'] = [{'op': c['op'], 'args': [{'k': k, 'v': arg_text(k, v)} for k, v in c['args']]}
                         for c in a['cmds']]
        elif 'one' in a:
            e['kind'] = 'one'
            e['one'] = a['one']
        else:
            e['kind'] = 'none'
        acts.append(e)
    return {'actions': acts}


def from_edit(ed):
    probs = []
    acts = []
    for ai, e in enumerate(ed.get('actions') or []):
        where = 'action %d%s' % (ai + 1, (' (%s)' % e.get('name')) if e.get('name') else '')
        head = []
        name = e.get('name')
        olds = [h for h in (e.get('head') or []) if h[0] == 'word']
        if name:
            head.append(('name', str(name)))
        for h in olds:
            head.append(('word', int(h[1])))
        a = {'head': head[:2]}
        kind = e.get('kind', 'cmds')
        if kind == 'cmds':
            try:
                a['when'] = S.parse_cond(str(e.get('when') or ''))
            except S.TextError as ex:
                probs.append('%s: condition: %s' % (where, ex))
                a['when'] = {'cmp': 3, 'a': {'num': 1.0}, 'b': {'num': 0.0}}
            cmds = []
            for ci, c in enumerate(e.get('cmds') or []):
                at = '%s / command %d (op %s)' % (where, ci + 1, c.get('op'))
                try:
                    op = int(c.get('op'))
                except (TypeError, ValueError):
                    probs.append(at + ': not an opcode number')
                    continue
                args = []
                for gi, g in enumerate(c.get('args') or []):
                    k = g.get('k')
                    try:
                        args.append((k, arg_value(k, g.get('v'))))
                    except (S.TextError, ValueError) as ex:
                        probs.append('%s, argument %d (%s): %s' % (at, gi + 1, k, ex))
                want = layout(op)
                if want is not None and [k for k, _v in args] != want:
                    probs.append('%s: takes %s' % (at, ', '.join(want) or 'nothing'))
                cmds.append({'op': op, 'args': args})
            a['cmds'] = cmds
        elif kind == 'one':
            a['one'] = int(e.get('one') or 0)
        acts.append(a)
    doc = {'actions': acts}
    if not probs:
        # the game's reading of what would be written must be the same commands (the value-dependent opcodes)
        data = write(doc)
        try:
            back = parse(data)
            if back['end'] != len(data):
                probs.append('the file would not read back whole: check the commands with a value-dependent layout')
            else:
                for ai, (x, y) in enumerate(zip(back['actions'], acts)):
                    for ci, (cx, cy) in enumerate(zip(x.get('cmds', []), y.get('cmds', []))):
                        if [k for k, _v in cx['args']] != [k for k, _v in cy['args']]:
                            probs.append('action %d / command %d (op %d): the game reads %s here' % (
                                ai + 1, ci + 1, cy['op'], ', '.join(k for k, _v in cx['args']) or 'nothing'))
        except S.Bad as ex:
            probs.append('the file would not read back: %s' % ex)
    return doc, probs


def text(doc):
    out = []
    for i, a in enumerate(doc['actions']):
        name = next((v for k, v in a.get('head', []) if k == 'name'), None)
        if 'cmds' in a:
            out.append('action %d%s  when %s' % (i + 1, (' ' + json_q(name)) if name else '', S.t_cond(a['when'])))
            for c in a['cmds']:
                out.append('  op%d(%s)' % (c['op'], ', '.join(arg_text(k, v) if k != 'str' else json_q(v)
                                                         for k, v in c['args'])))
        elif 'one' in a:
            out.append('action %d%s  one %d' % (i + 1, (' ' + json_q(name)) if name else '', a['one']))
        else:
            out.append('action %d%s  (empty)' % (i + 1, (' ' + json_q(name)) if name else ''))
    return '\n'.join(out)


def json_q(s):
    import json
    return json.dumps(s)
