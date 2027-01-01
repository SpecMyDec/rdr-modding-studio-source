"""The .stateb format, as the game's reader (SLUS_205.00, unpacked at 0x00100000) parses it.

Every field is a little-endian u32 / f32, or a NUL-terminated string -- no alignment, no lengths.

  file      "version\0"  f32 version (1.0)  u32 nstates  state*            loader 0x2F7B98
  state     cstr name  u32 nitems  item*                                    0x2F6F40
  item      u32 tag:
              1002 EVENT       u32 type (0..9)  u32 nparams  (u32 key  value)*   0x2E0708 + class reader
              1004 TRANSITION  cstr target  cond  u32 priority                  0x2F8B40
              1005 HANDLER     cstr name  cond  u32 value                       0x2D6DE0
              anything else: the game loops forever (a frozen load)
  cond      u32 kind: 0 = operand u32 cmp operand | 1 = cond u32 op cond      0x307C90
  operand   u32 type: 0 f32 | 1 cstr (hashed) | 2 cstr (constant keyword) |
                      3 subject cstr (property, the AI vocabulary) |
                      4 u32 subject u32 f32 u32 subject                       0x2FA038
  subject   u32 kind, then per kind (0x2E9900)

Meanings settled from the game's code (evaluators 0x3079F0 / 0x3081A8):
  cmp   0 <   1 >   2 ==   3 !=   4 <=   5 >=          (A cmp B, as floats)
  op    1 AND   2 OR
From the corpus: 1005's name is an action table (.actb: "kickaxn", "EscapeBomb"); 1004's priority is 5 in 98%;
event 1 = combat setup (key 0 fire table, 2 accuracy table, 6 body-region table); event 7 = talk menu (key 7:
talkmenu / menupage / doormenu). 6,918 of 7,092 shipped files decode exactly and are rebuilt byte for byte by
write(); the other 174 use item tags 1001 / 1003, which no code in the game reads (dead leftovers).

Event parameter values by event type (the class each type builds):
  0,4,5,9  basic   no value for any key (keys 0, 2 and 6 hang the game)      0x2E49A8
  2        E2      key 0: cstr | key 11: u32 cstr cond | else none            0x2DFD80
  1,8      E1      key 0, 2, 6: cstr | else as E2                             0x2F5918
  6        E6      key 9: cstr cond | key 10: u32 cstr cond | else as E1      0x2F3380
  7        E7      key 7: cstr | key 8, 9: cstr cond | key 10: u32 cstr cond | else as E1   0x2EE820
  3        none (nothing more is read)
"""
import json
import math
import struct


class Bad(Exception):
    pass


class R:
    def __init__(self, data, at=0):
        self.d, self.i = data, at

    def u32(self):
        if self.i + 4 > len(self.d):
            raise Bad('past the end at %#x' % self.i)
        v = struct.unpack_from('<I', self.d, self.i)[0]
        self.i += 4
        return v

    def i32(self):
        v = self.u32()
        return v - (1 << 32) if v >= 1 << 31 else v

    def f32(self):
        if self.i + 4 > len(self.d):
            raise Bad('past the end at %#x' % self.i)
        v = struct.unpack_from('<f', self.d, self.i)[0]
        self.i += 4
        return v

    def cstr(self):
        e = self.d.find(b'\0', self.i)
        if e < 0:
            raise Bad('unterminated string at %#x' % self.i)
        s = self.d[self.i:e].decode('latin-1')
        self.i = e + 1
        return s


# ---- subjects (0x2E9900)
def subject(r):
    k = r.u32()
    out = {'kind': k}
    if k == 0:
        sub = r.u32()
        out['sub'] = sub
        if sub in (0x13, 0x19, 0x1A, 0x1B, 0x24, 0x1D, 0x25, 0x20):
            out['arg'] = r.u32()
        elif sub == 0x1C:
            out['args'] = [r.u32(), r.u32()]
    elif k == 1:
        sub = r.u32()
        out['sub'] = sub
        if sub == 4:
            out['name'] = r.cstr()
    elif k in (2, 7, 10):
        out['args'] = [r.u32(), r.u32()]
    elif k == 3:
        sub = r.u32()
        out['sub'] = sub
        if sub in (4, 5):
            out['arg'] = r.u32()
    elif k in (4, 9):
        out['sub'] = r.u32()
        out['of'] = subject(r)
    elif k in (5, 6, 11, 12, 13, 15):
        out['arg'] = r.u32()
    elif k == 8:
        sub = r.u32()
        out['sub'] = sub
        if sub in (0, 1):
            out['arg'] = r.u32()
    elif k == 14:
        out['arg'] = r.u32()
        out['name'] = r.cstr()
    else:
        raise Bad('subject kind %d at %#x' % (k, r.i - 4))
    return out


def operand(r):
    t = r.u32()
    if t == 0:
        return {'num': r.f32()}
    if t == 1:
        return {'name': r.cstr()}
    if t == 2:
        return {'const': r.cstr()}
    if t == 3:
        s = subject(r)
        return {'of': s, 'prop': r.cstr()}
    if t == 4:
        return {'call': r.u32(), 'a': subject(r), 'x': r.u32(), 'f': r.f32(), 'y': r.u32(), 'b': subject(r)}
    raise Bad('operand type %d at %#x' % (t, r.i - 4))


def cond(r):
    k = r.u32()
    if k == 0:
        a = operand(r)
        c = r.u32()
        b = operand(r)
        return {'cmp': c, 'a': a, 'b': b}
    if k == 1:
        a = cond(r)
        op = r.u32()
        b = cond(r)
        return {'op': op, 'a': a, 'b': b}
    raise Bad('condition kind %d at %#x' % (k, r.i - 4))


BASIC, E2, E1, E6, E7 = 'basic', 'E2', 'E1', 'E6', 'E7'
EVENT_CLASS = {0: BASIC, 4: BASIC, 5: BASIC, 9: BASIC, 2: E2, 1: E1, 8: E1, 6: E6, 7: E7, 3: None}


def param(r, cls, key):
    """The value of one event parameter (None: the key has none)."""
    if cls == BASIC:
        if key in (0, 2, 6):
            raise Bad('basic event key %d (the game hangs) at %#x' % (key, r.i))
        return None
    if cls == E7:
        if key == 7:
            return {'str': r.cstr()}
        if key in (8, 9):
            return {'str': r.cstr(), 'cond': cond(r)}
        if key == 10:
            return {'n': r.u32(), 'str': r.cstr(), 'cond': cond(r)}
        cls = E1
    if cls == E6:
        if key == 9:
            return {'str': r.cstr(), 'cond': cond(r)}
        if key == 10:
            return {'n': r.u32(), 'str': r.cstr(), 'cond': cond(r)}
        cls = E1
    if cls == E1:
        if key in (0, 2, 6):
            return {'str': r.cstr()}
        cls = E2
    if cls == E2:
        if key == 0:
            return {'str': r.cstr()}
        if key == 11:
            return {'n': r.u32(), 'str': r.cstr(), 'cond': cond(r)}
        return None
    raise Bad('event class %r' % cls)


def item(r):
    tag = r.u32()
    if tag == 1002:
        t = r.u32()
        if t >= 10:
            raise Bad('event type %d at %#x' % (t, r.i - 4))
        cls = EVENT_CLASS[t]
        ev = {'event': t, 'params': []}
        if cls is None:
            return ev
        n = r.i32()
        for _ in range(max(n, 0)):
            key = r.u32()
            ev['params'].append((key, param(r, cls, key)))
        return ev
    if tag == 1004:
        return {'goto': r.cstr(), 'when': cond(r), 'priority': r.u32()}
    if tag == 1005:
        return {'handler': r.cstr(), 'when': cond(r), 'value': r.u32()}
    raise Bad('item tag %d at %#x (the game would hang)' % (tag, r.i - 4))


def parse(data):
    if data[:8] != b'version\0':
        raise Bad('no version header')
    r = R(data, 8)
    ver = r.f32()
    n = r.i32()
    states = []
    for _ in range(max(n, 0)):
        name = r.cstr()
        k = r.i32()
        states.append({'name': name, 'items': [item(r) for _ in range(max(k, 0))]})
    return {'version': ver, 'states': states, 'end': r.i, 'size': len(data)}


# ---------------------------------------------------------------- writing (the reader's exact inverse)
class W:
    def __init__(self):
        self.b = bytearray()

    def u32(self, v):
        self.b += struct.pack('<I', v & 0xFFFFFFFF)

    def f32(self, v):
        self.b += struct.pack('<f', v)

    def cstr(self, s):
        self.b += s.encode('latin-1') + b'\0'


def w_subject(w, s):
    k = s['kind']
    w.u32(k)
    if k == 0:
        w.u32(s['sub'])
        if 'arg' in s:
            w.u32(s['arg'])
        elif 'args' in s:
            for a in s['args']:
                w.u32(a)
    elif k == 1:
        w.u32(s['sub'])
        if s['sub'] == 4:
            w.cstr(s['name'])
    elif k in (2, 7, 10):
        for a in s['args']:
            w.u32(a)
    elif k in (3, 8):
        w.u32(s['sub'])
        if 'arg' in s:
            w.u32(s['arg'])
    elif k in (4, 9):
        w.u32(s['sub'])
        w_subject(w, s['of'])
    elif k in (5, 6, 11, 12, 13, 15):
        w.u32(s['arg'])
    elif k == 14:
        w.u32(s['arg'])
        w.cstr(s['name'])


def w_operand(w, o):
    if 'num' in o:
        w.u32(0); w.f32(o['num'])
    elif 'name' in o:
        w.u32(1); w.cstr(o['name'])
    elif 'const' in o:
        w.u32(2); w.cstr(o['const'])
    elif 'prop' in o:
        w.u32(3); w_subject(w, o['of']); w.cstr(o['prop'])
    else:
        w.u32(4); w.u32(o['call']); w_subject(w, o['a']); w.u32(o['x']); w.f32(o['f']); w.u32(o['y'])
        w_subject(w, o['b'])


def w_cond(w, c):
    if 'cmp' in c:
        w.u32(0); w_operand(w, c['a']); w.u32(c['cmp']); w_operand(w, c['b'])
    else:
        w.u32(1); w_cond(w, c['a']); w.u32(c['op']); w_cond(w, c['b'])


def w_param(w, v):
    if v is None:
        return
    if 'n' in v:
        w.u32(v['n'])
    w.cstr(v['str'])
    if 'cond' in v:
        w_cond(w, v['cond'])


def w_item(w, it):
    if 'event' in it:
        w.u32(1002); w.u32(it['event'])
        if EVENT_CLASS.get(it['event']) is None:
            return
        w.u32(len(it['params']))
        for key, v in it['params']:
            w.u32(key); w_param(w, v)
    elif 'goto' in it:
        w.u32(1004); w.cstr(it['goto']); w_cond(w, it['when']); w.u32(it['priority'])
    else:
        w.u32(1005); w.cstr(it['handler']); w_cond(w, it['when']); w.u32(it['value'])


def write(doc):
    w = W()
    w.b += b'version\0'
    w.f32(doc.get('version', 1.0))
    w.u32(len(doc['states']))
    for st in doc['states']:
        w.cstr(st['name'])
        w.u32(len(st['items']))
        for it in st['items']:
            w_item(w, it)
    return bytes(w.b)


# ---------------------------------------------------------------- a readable listing
CMP = {0: '<', 1: '>', 2: '==', 3: '!=', 4: '<=', 5: '>='}
OP = {1: 'and', 2: 'or'}


def t_subject(s):
    k = s['kind']
    bits = [str(s[x]) for x in ('sub', 'arg') if x in s] + [str(a) for a in s.get('args', [])]
    if 'name' in s:
        bits.append(json.dumps(s['name']))
    inner = ' of ' + t_subject(s['of']) if 'of' in s else ''
    return 'who%d(%s)%s' % (k, ','.join(bits), inner)


def t_operand(o):
    if 'num' in o:
        return fnum(o['num'])
    if 'name' in o:
        return 'name(%s)' % json.dumps(o['name'])
    if 'const' in o:
        return o['const']
    if 'prop' in o:
        return '%s.%s' % (t_subject(o['of']), o['prop'])
    return 'call%d(%s, %d, %s, %d, %s)' % (o['call'], t_subject(o['a']), o['x'], fnum(o['f']), o['y'], t_subject(o['b']))


def t_cond(c):
    if 'cmp' in c:
        return '%s %s %s' % (t_operand(c['a']), CMP.get(c['cmp'], '?%d' % c['cmp']), t_operand(c['b']))
    return '(%s) %s (%s)' % (t_cond(c['a']), OP.get(c['op'], '?%d' % c['op']), t_cond(c['b']))


def text(doc):
    out = []
    for st in doc['states']:
        out.append('state %s' % st['name'])
        for it in st['items']:
            if 'event' in it:
                ps = []
                for k, v in it['params']:
                    if v is None:
                        ps.append('k%d' % k)
                    else:
                        s = 'k%d=%s%s' % (k, ('%d ' % v['n']) if 'n' in v else '', v['str'])
                        if 'cond' in v:
                            s += ' when ' + t_cond(v['cond'])
                        ps.append(s)
                out.append('  event %d  %s' % (it['event'], '  '.join(ps)))
            elif 'goto' in it:
                out.append('  goto %s  when %s  (priority %d)' % (it['goto'], t_cond(it['when']), it['priority']))
            else:
                out.append('  do %s  when %s  (%d)' % (it['handler'], t_cond(it['when']), it['value']))
    return '\n'.join(out)


# ---------------------------------------------------------------- the editor's text form (Studio: Logic > AI Logic)
def fnum(v):
    """A float32 as the shortest text that reads back to the very same bits (some numbers in these files are name
    hashes stored as floats: rounding them would change what they name); #xxxxxxxx for NaN / infinity."""
    if math.isnan(v) or math.isinf(v):
        return '#%08x' % struct.unpack('<I', struct.pack('<f', v))[0]
    want = struct.pack('<f', v)
    for p in range(1, 10):
        s = '%.*g' % (p, v)
        if struct.pack('<f', float(s)) == want:
            return '%d' % v if 'e+' in s and abs(v) < 1e7 else s      # 60, not 6e+01
    return repr(v)


class TextError(ValueError):
    pass


def _tokens(text):
    import re
    out = []
    pat = re.compile(r'\s*(?:(<=|>=|==|!=|<|>|\(|\)|,|\.)|("(?:[^"\\]|\\.)*")|(#[0-9a-fA-F]{8})|'
                     r'(-?(?:\d+\.?\d*(?:[eE][-+]?\d+)?|\.\d+(?:[eE][-+]?\d+)?))|([A-Za-z_][A-Za-z0-9_]*))')
    i = 0
    text = text.strip()
    while i < len(text):
        m = pat.match(text, i)
        if not m or m.end() == i:
            raise TextError('cannot read %r' % text[i:i + 20])
        i = m.end()
        if m.group(1):
            out.append(('p', m.group(1)))
        elif m.group(2):
            out.append(('s', json.loads(m.group(2))))
        elif m.group(3):
            out.append(('n', struct.unpack('<f', struct.pack('<I', int(m.group(3)[1:], 16)))[0]))
        elif m.group(4):
            out.append(('n', float(m.group(4))))
        else:
            out.append(('w', m.group(5)))
    return out


class _P:
    def __init__(self, text):
        self.t = _tokens(text)
        self.i = 0

    def peek(self, k=0):
        return self.t[self.i + k] if self.i + k < len(self.t) else (None, None)

    def take(self, kind=None, val=None):
        k, v = self.peek()
        if k is None or (kind and k != kind) or (val is not None and v != val):
            raise TextError('expected %s, found %s' % (val or kind, v if v is not None else 'the end'))
        self.i += 1
        return v

    def args(self):
        self.take('p', '(')
        out = []
        while self.peek() != ('p', ')'):
            k, v = self.peek()
            if k == 'w' and v.startswith('who'):
                out.append(self.subject())
            elif k == 'n':
                self.take(); out.append(v)
            elif k == 's':
                self.take(); out.append(v)
            else:
                raise TextError('unexpected %r in ( )' % v)
            if self.peek() == ('p', ','):
                self.take()
        self.take('p', ')')
        return out

    def subject(self):
        w = self.take('w')
        if not w.startswith('who') or not w[3:].isdigit():
            raise TextError('%r is not a who<kind>(...)' % w)
        k = int(w[3:])
        a = self.args()
        ints = [int(x) for x in a if isinstance(x, float)]
        strs = [x for x in a if isinstance(x, str)]
        s = {'kind': k}
        try:
            if k == 0:
                s['sub'] = ints[0]
                if s['sub'] == 0x1C:
                    s['args'] = ints[1:3]
                elif s['sub'] in (0x13, 0x19, 0x1A, 0x1B, 0x24, 0x1D, 0x25, 0x20):
                    s['arg'] = ints[1]
            elif k == 1:
                s['sub'] = ints[0]
                if s['sub'] == 4:
                    s['name'] = strs[0]
            elif k in (2, 7, 10):
                s['args'] = ints[0:2]
            elif k in (3, 8):
                s['sub'] = ints[0]
                if (k == 3 and s['sub'] in (4, 5)) or (k == 8 and s['sub'] in (0, 1)):
                    s['arg'] = ints[1]
            elif k in (4, 9):
                s['sub'] = ints[0]
            elif k in (5, 6, 11, 12, 13, 15):
                s['arg'] = ints[0]
            elif k == 14:
                s['arg'] = ints[0]
                s['name'] = strs[0]
            else:
                raise TextError('who%d is not a kind the game reads (0-15)' % k)
        except IndexError:
            raise TextError('who%d(...) is missing a value' % k)
        if k in (4, 9):
            if self.peek() != ('w', 'of'):
                raise TextError('who%d(...) needs "of who..." after it' % k)
            self.take()
            s['of'] = self.subject()
        return s

    def operand(self):
        k, v = self.peek()
        if k == 'n':
            self.take()
            return {'num': v}
        if k == 'w' and v == 'name':
            self.take()
            self.take('p', '(')
            s = self.take('s')
            self.take('p', ')')
            return {'name': s}
        if k == 'w' and v.startswith('who'):
            s = self.subject()
            self.take('p', '.')
            return {'of': s, 'prop': self.take('w')}
        if k == 'w' and v.startswith('call') and v[4:].isdigit() and self.peek(1) == ('p', '('):
            self.take()
            a = self.args()
            if len(a) != 5 or not isinstance(a[0], dict) or not isinstance(a[4], dict):
                raise TextError('%s(who, n, number, n, who) takes five values' % v)
            return {'call': int(v[4:]), 'a': a[0], 'x': int(a[1]), 'f': a[2], 'y': int(a[3]), 'b': a[4]}
        if k == 'w':
            self.take()
            return {'const': v}
        raise TextError('expected a value, found %s' % (v if v is not None else 'the end'))

    def compare(self):
        if self.peek() == ('p', '('):
            # a parenthesised condition, or an operand? conditions only: operands are never wrapped
            self.take()
            c = self.expr()
            self.take('p', ')')
            return c
        a = self.operand()
        k, v = self.peek()
        cmps = {sym: n for n, sym in CMP.items()}
        if k != 'p' or v not in cmps:
            raise TextError('expected one of < > == != <= >= after the first value')
        self.take()
        b = self.operand()
        return {'cmp': cmps[v], 'a': a, 'b': b}

    def expr(self):
        left = self.compare()
        while self.peek()[0] == 'w' and self.peek()[1] in ('and', 'or'):
            op = 1 if self.take() == 'and' else 2
            right = self.compare()
            left = {'op': op, 'a': left, 'b': right}
        return left


def parse_cond(text):
    """A condition in the editor's text form (as t_cond writes it) -> the tree write() takes."""
    p = _P(text)
    c = p.expr()
    if p.i != len(p.t):
        raise TextError('unexpected %r after the condition' % (p.t[p.i][1],))
    return c


def param_shape(event, key):
    """What an event parameter carries: None (no value), 'str', 'str_cond' or 'n_str_cond' -- as param() reads it;
    'bad' for a key that hangs the game."""
    cls = EVENT_CLASS.get(event)
    if cls is None:
        return None
    if cls == BASIC:
        return 'bad' if key in (0, 2, 6) else None
    if cls == E7:
        if key == 7:
            return 'str'
        if key in (8, 9):
            return 'str_cond'
        if key == 10:
            return 'n_str_cond'
        cls = E1
    if cls == E6:
        if key == 9:
            return 'str_cond'
        if key == 10:
            return 'n_str_cond'
        cls = E1
    if cls == E1:
        if key in (0, 2, 6):
            return 'str'
        cls = E2
    if key == 0:
        return 'str'
    if key == 11:
        return 'n_str_cond'
    return None


def to_edit(doc):
    """parse()'s result with each condition as text -- what the editor shows."""
    states = []
    for st in doc['states']:
        items = []
        for it in st['items']:
            if 'event' in it:
                ps = []
                for k, v in it['params']:
                    p = {'key': k}
                    if v:
                        if 'n' in v:
                            p['n'] = v['n']
                        p['str'] = v['str']
                        if 'cond' in v:
                            p['cond'] = t_cond(v['cond'])
                    ps.append(p)
                items.append({'kind': 'event', 'event': it['event'], 'params': ps})
            elif 'goto' in it:
                items.append({'kind': 'goto', 'target': it['goto'], 'when': t_cond(it['when']),
                              'priority': it['priority']})
            else:
                items.append({'kind': 'do', 'action': it['handler'], 'when': t_cond(it['when']),
                              'value': it['value']})
        states.append({'name': st['name'], 'items': items})
    return {'version': doc.get('version', 1.0), 'states': states}


def from_edit(ed):
    """The editor's document back to write()'s -> (doc, [problems as 'state / item n: text'])."""
    probs = []
    states = []
    for si, st in enumerate(ed.get('states') or []):
        name = str(st.get('name') or '').strip()
        where = 'state %s' % (name or '#%d' % (si + 1))
        if not name:
            probs.append(where + ': has no name')
        items = []
        src = st.get('items') or []
        # the event line comes first in every state the game ships (1,315 checked), and a state with lines above it
        # HUNG the level's load in PCSX2 (2026-12-10: two rules put above "event 5" in woods_playerai_always)
        if any(it.get('kind') == 'event' for it in src) and src[0].get('kind') != 'event':
            probs.append(where + ': its event line has to be its first line (the game hangs on the level otherwise)')
        for ii, it in enumerate(src):
            at = '%s / line %d' % (where, ii + 1)

            def cond_of(text, label):
                try:
                    return parse_cond(str(text or ''))
                except TextError as ex:
                    probs.append('%s: %s: %s' % (at, label, ex))
                    return {'cmp': 3, 'a': {'num': 1.0}, 'b': {'num': 0.0}}
            k = it.get('kind')
            if k == 'event':
                ev = int(it.get('event', 0))
                if ev not in EVENT_CLASS:
                    probs.append('%s: event type %d is not one the game reads (0-9)' % (at, ev))
                    continue
                ps = []
                for p in it.get('params') or []:
                    key = int(p.get('key', 0))
                    shape = param_shape(ev, key)
                    if shape == 'bad':
                        probs.append('%s: key %d on event type %d hangs the game' % (at, key, ev))
                        continue
                    v = None
                    if shape:
                        v = {'str': str(p.get('str') or '')}
                        if shape == 'n_str_cond':
                            v = {'n': int(p.get('n') or 0), 'str': v['str']}
                        if shape in ('str_cond', 'n_str_cond'):
                            v['cond'] = cond_of(p.get('cond'), 'key %d condition' % key)
                    ps.append((key, v))
                items.append({'event': ev, 'params': ps})
            elif k == 'goto':
                tgt = str(it.get('target') or '').strip()
                if not tgt:
                    probs.append(at + ': "go to" has no state')
                items.append({'goto': tgt, 'when': cond_of(it.get('when'), 'condition'),
                              'priority': int(it.get('priority') or 0)})
            elif k == 'do':
                act = str(it.get('action') or '').strip()
                if not act:
                    probs.append(at + ': "run action" has no action')
                items.append({'handler': act, 'when': cond_of(it.get('when'), 'condition'),
                              'value': int(it.get('value') or 0)})
            else:
                probs.append('%s: unknown line kind %r' % (at, k))
        states.append({'name': name, 'items': items})
    if not states:
        probs.append('the file has no states')
    return {'version': float(ed.get('version') or 1.0), 'states': states}, probs


def parse_subject(text):
    """One who<kind>(...) in the editor's text form."""
    p = _P(text)
    s = p.subject()
    if p.i != len(p.t):
        raise TextError('unexpected %r after the who' % (p.t[p.i][1],))
    return s


def parse_operand(text):
    """One value (a number, a game value, who...prop, name("..."), call...) in the editor's text form."""
    p = _P(text)
    o = p.operand()
    if p.i != len(p.t):
        raise TextError('unexpected %r after the value' % (p.t[p.i][1],))
    return o
