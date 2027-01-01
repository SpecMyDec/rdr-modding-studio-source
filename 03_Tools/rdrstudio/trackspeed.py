"""The speeds a train level's scripts set (3D editor > View settings > Track...; 2026-12-19).

A track level's .znv holds the speed its trains start with, but the level's scripts set it again: action command 1454
(train, metres a second) gives a train a speed it eases to, 1557 one it has at once (read from the game: 0x45EE58
writes the target [0x7927D8] + 4 x train, 1557 also the speed it has now [0x7927D0]). Railroaded's traingood_startthetrain
sets 4.5 as the level starts, so its .znv never shows (checked in PCSX2). Many of these scripts are in SWAT.DAT as well as
in the level, and the game looks there first: a change goes into every copy.
"""
import struct

from . import actbfile as A

OPS = {1454: 'eases to', 1557: 'at once'}


def _cmds(x):
    """Every command of a parsed script, in the file's order (blocks in blocks too)."""
    if isinstance(x, dict):
        if 'op' in x and 'args' in x:
            yield x
        for v in x.values():
            yield from _cmds(v)
    elif isinstance(x, list):
        for v in x:
            yield from _cmds(v)


def _speeds(raw):
    if not any(struct.pack('<I', o) in raw for o in OPS):
        return None, []
    doc = A.parse(raw)
    return doc, [c for c in _cmds(doc) if c.get('op') in OPS and len(c['args']) > 1]


def _copies(s, archive, name):
    """[(archive, bytes)] of a script: the level's copy and SWAT.DAT's, as the mod has them."""
    from . import doorwork as DW
    out = []
    for a in (archive, 'SWAT.DAT'):
        if name.lower() in DW._names(s, a):
            try:
                out.append((a, s._xbox_now(a, name) if s._xbox_side() else s.disc.archive(a).read(name)))
            except Exception:                                   # noqa: BLE001
                continue
    return [(a, d) for a, d in out if d]


def listing(s, archive):
    """[{file, n, op, train, speed, how}] -- n: which of the file's speed commands it is."""
    from . import doorwork as DW
    out = []
    for name in sorted(n for n in DW._names(s, archive) if n.lower().endswith('.actb')):
        raw = DW._read(s, archive, name)
        try:
            _doc, cmds = _speeds(raw or b'')
        except Exception:                                       # noqa: BLE001
            continue
        for n, c in enumerate(cmds):
            out.append({'file': name, 'n': n, 'op': c['op'], 'how': OPS[c['op']], 'train': c['args'][0][1],
                        'speed': round(float(c['args'][1][1]), 3)})
    return out


def change(s, archive, changes, group, label='track speed'):
    """changes: [{file, n, speed}] -> the files written, 'archive/name' each."""
    from . import doorwork as DW
    by = {}
    for c in changes:
        v = float(c['speed'])
        if not 0 <= v <= 120:
            raise ValueError('a speed is 0 to 120 metres a second')
        by.setdefault(str(c['file']).lower(), {})[int(c['n'])] = v
    out = []
    for name, vals in sorted(by.items()):
        for a, raw in _copies(s, archive, name):
            doc, cmds = _speeds(raw)
            hit = False
            for n, v in vals.items():
                if n < len(cmds) and abs(float(cmds[n]['args'][1][1]) - v) > 1e-6:
                    arg = cmds[n]['args'][1]
                    cmds[n]['args'][1] = type(arg)((arg[0], v)) if isinstance(arg, tuple) else [arg[0], v]
                    hit = True
            if hit:
                DW._put(s, a, name, A.write(doc), label, group)
                out.append('%s/%s' % (a, name))
    return out
