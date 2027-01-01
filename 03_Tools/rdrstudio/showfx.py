"""A cutscene's effects for the viewer (2026-12-17): the mansion roof's blast and burning fuses were not drawn at all
("mansroof 02 the explosion never shows").

A show's cast names them: FxCntl rows play a sequence (kFX_Sequence<name> -> <name>.fx), FxChr rows one carried by a
character (<name>.fxcr). Their tracks sit at 0 0 0 until the effect starts, then where it plays.
    <name>.fx           steps in order: [Emitter] Name / Offset / Rotation, [Wait] Duration (what follows is later),
                        [Controller] another effect (kFX_Sequence<name>), placed by itself: its offsets are the level's
                        own places, not from the show's track; [StopController] / [StopEmitter] end one ([Crack], ...)
    <name>.fxcr         NumEmitters= n, then the emitters' names (a bone and an offset follow)
    <emitter>.swptxemitter   InvLife (1 / its seconds), Loop, OneFrame (one burst), NumSystems= n:
                             <system> Keyframes= .. Time= / BlastRate= (a burst's count, else so many a second)
    <system>.swptx      swptx { Life LifeVar PositionVar Velocity VelocityVar TextureName NumTextureTilesX/Y
                        StartTextureTile EndTextureTile BlendSet .. } then Keyframes= n: Time= Size= Color= Accel=
A system of models (..._PTX-MOD: bricks) is left out: a model's particles are not drawn here.
"""
from __future__ import annotations

import re

SEQ = "kfx_sequence"


def _floats(s):
    out = []
    for w in s.split():
        try:
            out.append(float(w))
        except ValueError:
            break
    return out


def parse_fx(text, sub=None, deep=0, now=0.0, at=(0, 0, 0), by="", out=None):
    """[{name, offset, start, stop (None: its own length), world}] of an .fx's emitters. sub(name) -> the text of an effect
    it starts (the Bridge's explosion is nothing but a list of those: it drew nothing, 2026-12-19); deep .. out: that one's own
    steps, put in the same list, so that its Stop steps end what others started (each blast puts out its fuses)."""
    out = [] if out is None else out
    for block in re.split(r"(?m)^\s*\[", text)[1:]:
        head, _, body = block.partition("]")
        head = head.strip().lower()
        if head == "wait":
            m = re.search(r"(?mi)^\s*Duration\s+([-\d.]+)", body)
            now += max(0.0, float(m.group(1))) if m else 0.0
            continue
        name = re.search(r"(?mi)^\s*Name\s+(\S+)", body)
        if not name:
            continue
        name = name.group(1).strip('"')
        off = re.search(r"(?mi)^\s*Offset\s+([^\r\n]+)", body)
        off = (_floats(off.group(1)) + [0, 0, 0])[:3] if off else [0, 0, 0]
        if head == "emitter":
            out.append(dict(name=name, offset=[a + b for a, b in zip(off, at)], start=now, stop=None, world=deep > 0, by=by))
        elif head == "controller" and sub and deep < 4 and name.lower().startswith(SEQ):
            parse_fx(sub(name[len(SEQ):]) or "", sub, deep + 1, now, [a + b for a, b in zip(off, at)], name.lower(), out)
        elif head in ("stopcontroller", "stopemitter"):
            for e in out:
                if e["stop"] is None and name.lower() == (e["by"] if head == "stopcontroller" else e["name"].lower()):
                    e["stop"] = now
    return out


def parse_fxcr(text):
    """[{name, offset}] of a character's effect (.fxcr)."""
    m = re.search(r"NumEmitters=\s*(\d+)\s*(.*)", text, re.S)
    if not m:
        return []
    names = [w for w in m.group(2).split() if re.match(r"[A-Za-z_][\w\-]*$", w)][:int(m.group(1))]
    return [dict(name=n, offset=[0, 0, 0]) for n in names]


def parse_emitter(text):
    """{life, loop, burst, systems: [{name, rate}]} of a .swptxemitter."""
    inv = re.search(r"InvLife\s+([-\d.]+)", text)
    life = 1.0 / float(inv.group(1)) if inv and float(inv.group(1)) > 1e-6 else 2.0
    loop = bool(re.search(r"(?m)^\s*Loop\s+1", text))
    burst = bool(re.search(r"(?m)^\s*OneFrame\s+1", text))
    systems = []
    body = text.split("NumSystems=", 1)[1] if "NumSystems=" in text else ""
    for m in re.finditer(r"(?m)^\s*([A-Za-z_][\w\-]*)\s*\r?\n\s*Keyframes=\s*\d+(.*?)(?=TuneFrames=)", body, re.S):
        rates = [float(x) for x in re.findall(r"BlastRate=\s*([-\d.]+)", m.group(2))]
        systems.append(dict(name=m.group(1), rate=max(rates) if rates else 0.0))
    return dict(life=life, loop=loop, burst=burst, systems=systems)


KEYS = ("Life", "LifeVar", "PositionVar", "Velocity", "VelocityVar", "TextureName", "NumTextureTilesX",
        "NumTextureTilesY", "StartTextureTile", "EndTextureTile", "BlendSet", "NumPoints", "Rate")


def parse_swptx(text):
    """{params, keys: [{t, size, color, accel}]} of a .swptx."""
    head = text.split("}", 1)[0]
    prm = {}
    for k in KEYS:
        m = re.search(r"(?m)^\s*" + k + r"\s+([^\r\n]+)", head)
        if not m:
            continue
        if k == "TextureName":
            prm[k] = m.group(1).split()[0]
        else:
            v = _floats(m.group(1))
            if v:
                prm[k] = v if len(v) > 1 else v[0]
    keys = []
    for m in re.finditer(r"Time=\s*([-\d.]+)\s*Size=\s*([^\r\n]+)\s*Color=\s*([^\r\n]+)\s*Accel=\s*([^\r\n]+)", text):
        size = _floats(m.group(2)) or [0.1]
        keys.append(dict(t=float(m.group(1)), size=sum(size[:2]) / len(size[:2]), color=(_floats(m.group(3)) + [1, 1, 1, 1])[:4],
                         accel=(_floats(m.group(4)) + [0, 0, 0])[:3]))
    return dict(params=prm, keys=keys)


def effects(read, cast_rows):
    """[{track, kind, emitters: [{offset, life, loop, burst, systems: [{name, rate, params, keys}]}]}] of a show.
    read(name) -> bytes or None (the level's archive first, then SWAT.DAT); cast_rows: [(track, who, kind)]."""
    out = []
    text = lambda n: (read(n) or b"").decode("latin-1")
    for track, who, kind in cast_rows:
        kind = (kind or "").lower()
        if kind not in ("fxcntl", "fxchr"):
            continue
        name = (who or "").strip('"')
        sub = lambda n: text(n + ".fx")
        if kind == "fxcntl" and name.lower().startswith(SEQ):
            ems = parse_fx(sub(name[len(SEQ):]), sub)
        elif kind == "fxchr":
            ems = parse_fxcr(text(name + ".fxcr")) or parse_fx(sub(name), sub)
        else:
            ems = parse_fx(sub(name), sub)
        got = []
        for e in ems:
            et = text(e["name"] + ".swptxemitter")
            if not et:
                continue
            em = parse_emitter(et)
            systems = []
            for sy in em["systems"]:
                if "ptx-mod" in sy["name"].lower():
                    continue
                st = text(sy["name"] + ".swptx")
                if st:
                    systems.append(dict(sy, **parse_swptx(st)))
            if systems:
                got.append(dict(offset=e["offset"], life=em["life"], loop=em["loop"], burst=em["burst"], systems=systems,
                                start=e.get("start") or 0.0, stop=e.get("stop"), world=bool(e.get("world"))))
        if got:
            out.append(dict(track=track, kind=kind, name=name, emitters=got))
    return out
