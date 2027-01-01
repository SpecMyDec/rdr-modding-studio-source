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

# Names for the opcodes whose job is known (the disc names none of them). "traced" = read from the game's code
# (handler in dispatcher 0x2D81C0 -> the AI command it queues -> where that command is used); "seen" = from how the
# shipped files use it (argument values, the action and file names it appears in: research_stateb/opevidence.txt).
# Handler table: research_stateb/opsum.json. Duel manager *0x4F7E48 (+0x81 paused; its update 0x266488 skips then).
# 2026-12-08 CORRECTION: 1520/1521 are NOT the duel pause/resume (they queue AI command 1, "action type", values
# 58/59); the duel pause/resume opcodes are 1564/1565 (commands 0x99/0x9A).
OP_NAMES = {
    1518: ('Duel timing table', "traced: looks the name up in the level's .duel tables (command 0x87); stock \"enemyA\""),
    1519: ('Start duel', 'traced: starts the duel (command 0x89 -> 0x266350); needs two characters already in the '
                         'duel, so it does nothing in Showdown'),
    1527: ('Track: on to the next set', 'traced: the track manager lays the set\'s exit piece and goes to the next set (3D editor > View settings > Track...); seen: start_next_tile, traingood_secondsection, traingood_tilecycle'),
    1564: ('Pause duel', 'traced: pauses the duel (command 0x99 -> duel manager +0x81 = 1): its timers stop and '
                         'everyone in it freezes; seen in the duel camera / fire-out actions'),
    1565: ('Resume duel', 'traced: resumes a paused duel (command 0x9A -> +0x81 = 0); seen in the duel lose-health '
                          'and fire-out actions'),
    1520: ('Action type 58', 'traced: sets the AI action type (command 1) to 58; only stock use: bucking_horse.actb'),
    1521: ('Action type 59', 'traced: sets the AI action type (command 1) to 59; stock: the coffin gun gatling and '
                             'Mr. Black special moves'),
    1538: ('Duel value', 'traced: a number for the duel (command 0x96); its meaning is not known yet'),
    1539: ('Duel damage table', "traced: the duel's damage table by name (command 0x97); stock \"dmg1\""),
    1540: ('Duel target', 'traced: who the character duels (command 0x98)'),
    1560: ('HUD command', 'traced: the number picks a HUD command (shown beside it)'),
    1015: ('Go to action', 'traced: command 9; seen: jumps to the action of this name in the same file (Done_Talk, '
                           'StartBlock ...)'),
    1019: ('Target', 'traced: command 3 (who); seen: who the character aims at / attacks -- the duel setup and the '
                     'kill actions give it alone; most actions give who2(3,1), the character\'s target'),
    1018: ('Face toward', 'traced: command 4 (who); seen: who the character faces or moves relative to -- the cover '
                          'and walk actions give it alone; when it differs from Target it is often who1(0), itself'),
    1003: ('Fire table', 'traced: command 7 (a table by name); seen: FireTbl_med, FireTbl_sneak_hard, SeeNothing ...'),
    1050: ('Text line', 'seen: a text line by name and how long it shows (CLEAR, BLANK, Who_The_Hell_Are_You ...)'),
    1555: ('HUD text box', 'traced: commands 166/167; seen: a number and a message name (PreDuel_Prompt, BLANK = hide); '
                           'the showhudtextbox_* actions'),
    1442: ('Screen effect', 'seen: a screen effect or prompt by name and a number (JetBlack, PressButtonToAdvance, '
                            'PressButtonToSkip, jcEffect)'),
    1311: ('Camera shot', 'seen: the cutscene / death camera actions; a kind (0-9) then who or a named shot '
                          '(lvl_bomb_shot_BombFlight)'),
    1315: ('Camera setting', 'seen: the cutscene / death camera actions, always beside Camera shot'),
    1381: ('Camera on', 'seen: who the camera looks at, in the cutscene and boss-death camera actions'),
    1387: ('Set local value', 'seen: a value name (as a number) set to a value; the setlocal_* actions'),
    1386: ('Set global value', 'seen: a value name (as a number) set to a value; the setglobal_* actions'),
    1508: ('Timer', 'traced: commands 126/127; seen: a timer name (as a number) and seconds; the maketimer_* / '
                    'resettimer_* actions'),
    1061: ('Play puppet show', 'traced: commands 131/23/22; seen: the playpuppetshow_* actions (scripted scenes)'),
    1343: ('Speak', 'traced: commands 40/41; seen: two numbers picking a spoken line; the startstream_* / '
                    'saysomething_* actions'),
    1326: ('Teleport', 'traced: action type 35; seen: the Teleport_* and skipteleport actions'),
    1032: ('Position', 'traced: command 20; seen: a point (x, y, z) -- spawn and teleport marks, appear actions'),
    1170: ('Go to', 'traced: action type 19, speed (command 5); seen: the goto_* / find_* actions (GetThere, Hunt, Lurk)'),
    1172: ('Go to cover', 'traced: action type 23, speed (command 5); seen: the cover actions (CoverNearMeBlock, '
                          'NamedCoverBlock, FallBackToCoverBlock)'),
    1080: ('Hide in cover', 'traced: action type 14, speed (command 5); seen: the sneak / peek cover actions '
                            '(Peek_A_Boo, SneakNShoot, Keep_Hiding)'),
    1007: ('Move', 'seen: a speed (0-1) and a direction in degrees (0, 90, 180, 270); Go_Left, Go_Right, Git_Away'),
    1005: ('Move', 'seen: a speed (0-1) and a direction in degrees; Run_To_Left, Go_Left, stay_away'),
    1004: ('Move', 'seen: a speed (0-1) and a direction in degrees; search / roll / idle actions'),
    1006: ('Move', 'seen: a speed (0-1) and a direction in degrees; patrol / side-step actions'),
    1245: ('Throw', 'seen: the throw_* actions (ThrowHostage, throw at enemy / player)'),
    1122: ('Kick', 'traced: action type 17; seen: Trying_To_Kick, TipTable, the kick actions'),
    1407: ('Change health', 'traced: commands 74/76; seen: who and an amount (a number stored as a float: '
                            '1128792064 = 200.0); the givehealth / losehealth actions'),
    1375: ('Tutorial prompt', 'seen: a number picking a controller prompt (PLAYERSHOOT1, PLAYERSNEAK); the tutorial '
                              'and showhudtextbox_* actions'),
    1556: ('Jump', 'seen: the jump-pattern actions (JumpFromHere)'),
    1206: ('Face animation', 'traced: command 26; seen: plays a face animation by name'),
    1523: ('Effect', 'seen: the name is a particle effect (.fxcr)'),
    1524: ('Effect', 'seen: the name is a particle effect (.fxcr)'),
}

# opcodes that set the AI action type (command 1) to a fixed number (traced from each handler, 2026-12-08); one with
# no better name is shown as "Action type N"
ACTION_TYPE_OPS = {1011: 7, 1012: 8, 1013: 9, 1014: 10, 1035: 69, 1080: 14, 1121: 16, 1122: 17, 1130: 15, 1140: 18, 1152: 20, 1153: 21, 1170: 19, 1172: 23, 1173: 22, 1174: 55, 1175: 63, 1176: 67, 1239: 70, 1290: 29, 1296: 27, 1298: 28, 1305: 68, 1306: 30, 1308: 31, 1309: 60, 1310: 32, 1317: 33, 1326: 35, 1331: 37, 1414: 39, 1416: 40, 1438: 41, 1452: 44, 1456: 42, 1477: 43, 1483: 45, 1484: 46, 1486: 47, 1490: 48, 1494: 49, 1495: 50, 1496: 51, 1497: 52, 1499: 53, 1516: 56, 1517: 57, 1520: 58, 1521: 59, 1528: 61, 1529: 62, 1546: 64, 1547: 65, 1552: 66, 1569: 71, 1571: 72}


def op_name(op):
    """(name, about) of an opcode, or (None, None)."""
    if op in OP_NAMES:
        return OP_NAMES[op]
    if op in ACTION_TYPE_OPS:
        return ('Action type %d' % ACTION_TYPE_OPS[op],
                'traced: sets the AI action type (command 1) to %d; what that action type does is not known yet'
                % ACTION_TYPE_OPS[op])
    return (None, None)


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
