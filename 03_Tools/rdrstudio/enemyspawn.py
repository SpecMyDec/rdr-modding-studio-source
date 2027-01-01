"""A placed enemy's wave, and when it comes (2026-12-17).

Every enemy's behaviour starts in a state `reset` that waits for `who1(0).command == CUE` (0xF60D52E4 read as a float)
before it does anything: the level's scripts send that to a whole group with op1061(group, CUE) -- Sheriff 1870's
start_phase2 / start_phase3 call their waves so -- and a group nobody cues never comes. The level editor's first
"Place a new enemy" cloned the smallest roster entry, which in a level with real-time cutscenes is one of the
performers (group ActorsA, cued only by the opening scene): the new enemy never appeared (the user, 2026-12-17: "add
enemies to the level as it doesn't currently work").

So a placed enemy either joins a wave the level already calls (its Group), or gets a group of its own and a rule in the
player AI's UniversalState machine (doorwork.player_ais, where the door hints go) that cues it once:
    start        as the level begins (half a second in)
    after N      N seconds after the level began
    flag NAME    once a game-wide flag (swat.flags, who0(26, ..)) is 1: a checkpoint's, the end of a wave

Some behaviours do not wait (2026-12-19, in game): the Cemetery's gravediggers begin with event 1, standing there, where a
waiting one begins with event 0 (or 5: not there). Each who stands there has one of the game's 15 bodies from the moment the
level loads, Red one of them; the 16th has none and the PS2 stops at the load screen (no shipped level has more than 14). So
an enemy given a moment of its own gets a waiting copy of such a behaviour (waiting_copy), and nobody is called in before a
body is free (numleftinactivepool, as 161 of the game's own scripts do).

The rule runs studio_spawn_<group>.actb: the group cued and a timer set (op1508; who0(36, ..) is below 0.001 until it is set,
so the rule fires once, with nothing to declare -- doorwork's hint timers work the same way).
"""
from __future__ import annotations

import re

from . import actbfile as AF
from . import stateb as SB
from .doorwork import _ftext, _put, _read, _names, name_hash, player_ais

CUE = -166898972                    # 0xF60D52E4, the command a wave is called in with
PREFIX = "studio_spawn_"
WHEN = ("wave", "start", "after", "flag")


class SpawnError(ValueError):
    pass


def _s32(v):
    v &= 0xFFFFFFFF
    return v - 0x100000000 if v & 0x80000000 else v


def groups(enm_text):
    """{group: how many enemies} of a roster, in its order."""
    out = {}
    for g in re.findall(r"(?mi)^\s*Group\s+(\S+)", enm_text):
        out[g] = out.get(g, 0) + 1
    return out


def performer(block_text):
    """A real-time cutscene's performer (named RT.. / RC.. by realtime.cast, or the brain Actor): never a template."""
    name = re.search(r"(?mi)^\s*Name\s+(\S+)", block_text)
    table = re.search(r"(?mi)^\s*Table\s+(\S+)", block_text)
    return bool(name and re.match(r"R[TC][A-Z]", name.group(1))) or bool(table and table.group(1).lower() == "actor")


BODIES = 15                         # the story's pool of bodies (0x23D57C on the PS2; Showdown's 6), Red's among them
GO = "studio_go"                    # the state a waiting copy goes on to: the behaviour's own first one


def _start_file(s, archive, table):
    """(the table's text, its start state file) or (None, None)."""
    text = _read(s, archive, table.lower() + ".tbl")
    if text is None:
        return None, None
    text = text.decode("latin-1")
    m = re.search(r"(?mi)^\s*StartState\s*:\s*(\S+)", text)
    return text, (m.group(1).lower() + ".stateb") if m else None


def stands(s, archive, table):
    """True when the behaviour is there from the start instead of waiting to be called (its first state's event)."""
    text, f = _start_file(s, archive, table)
    data = _read(s, archive, f) if f else None
    if data is None:
        return False
    try:
        items = SB.to_edit(SB.parse(data))["states"][0]["items"]
    except Exception:                                        # noqa: BLE001
        return False
    ev = [it.get("event") for it in items if it.get("kind") == "event"]
    return bool(ev) and ev[0] not in (0, 5)


def standing(s, archive, enm_text):
    """How many of a roster are there from the start."""
    memo = {}
    n = 0
    for t in re.findall(r"(?mi)^\s*Table\s+(\S+)", enm_text):
        k = t.lower()
        if k not in memo:
            memo[k] = stands(s, archive, t)
        n += memo[k]
    return n


def waiting_copy(s, archive, table, group):
    """(new table's name, {file: bytes}): the behaviour made to wait, out of sight, till its group is called."""
    text, f = _start_file(s, archive, table)
    ed = SB.to_edit(SB.parse(_read(s, archive, f)))
    first = ed["states"][0]["name"]
    for st in ed["states"]:
        for it in st["items"]:
            if it.get("kind") == "goto" and str(it.get("target", "")).strip('"').lower() == first.lower():
                it["target"] = '"%s"' % GO
    ed["states"][0]["name"] = GO
    called = "who1(0).command == %s" % _ftext(CUE & 0xFFFFFFFF)      # (a timer of the player's reads -666 here)
    ed["states"].insert(0, {"name": first, "items": [
        {"kind": "event", "event": 0, "params": []},
        {"kind": "goto", "target": '"%s"' % GO, "when": called, "priority": 5}]})
    doc, probs = SB.from_edit(ed)
    if probs:
        raise SpawnError("%s could not be made to wait: %s" % (table, probs[0]))
    name = "Studio_%s" % group
    start = name + "_start"
    new = re.sub(r"(?mi)^(\s*StartState\s*:\s*)\S+", lambda m: m.group(1) + start, text, count=1)
    return name, {name.lower() + ".tbl": new.encode("latin-1"), start.lower() + ".stateb": SB.write(doc)}


def own_group(enm_texts):
    """A group name no roster of the level uses yet: Placed1, Placed2 ..."""
    have = {g.lower() for t in enm_texts for g in groups(t)}
    n = 1
    while "placed%d" % n in have:
        n += 1
    return "Placed%d" % n


def timer_name(group):
    return "Studio_Spawned_%s" % group


def action_name(group):
    return (PREFIX + group).lower()


def spawn_actb(group):
    """The group called in, and its timer started (so the rule does not fire again)."""
    ed = {"actions": [
        {"name": None, "head": [], "kind": "cmds", "when": "acttime < 0.001", "cmds": [
            {"op": 1508, "args": [{"k": "int", "v": str(_s32(name_hash(timer_name(group))))}, {"k": "float", "v": "1"}]},
            {"op": 1061, "args": [{"k": "OPERAND", "v": _ftext(name_hash(group))}, {"k": "int", "v": str(CUE)}]}]},
        {"name": None, "head": [], "kind": "one", "one": 7}]}
    r = AF.from_edit(ed)
    doc = r[0] if isinstance(r, tuple) else r
    return AF.write(doc)


def rule_cond(group, when, seconds=0.0, flag=None):
    """The rule's condition: not yet fired, and its moment."""
    tm = _s32(name_hash(timer_name(group)))
    once = "who0(36,%d).value < 0.001" % tm       # as the game's scripts ask: a timer nobody made reads -666
    if when == "start":
        moment = "time > 1"
    elif when == "after":
        moment = "time > %g" % max(0.5, float(seconds or 0))
    elif when == "flag":
        if not flag:
            raise SpawnError("Pick the flag the enemy waits for.")
        moment = "who0(26,%d).value != 0" % _s32(name_hash(flag))
    else:
        raise SpawnError("Unknown spawn moment %r." % when)
    # and no cutscene playing: the level's opening holds everyone, and a group cued then never came (Buffalo Soldier put
    # in Sheriff 1870 "at the start", 2026-12-17 -- the one cued 20 s in did)
    # and a body free for it, one over (two called in the same moment)
    return "(%s) and ((%s) and ((puppetshow_isplaying == 0) and (numleftinactivepool > 1)))" % (once, moment)


def level_of(enm_name):
    """lvl_sher70_var_1.enm -> lvl_sher70 (whose player AI runs the rule)."""
    m = re.match(r"(?i)(lvl_\w+?)_var_\d+\.enm$", enm_name)
    return m.group(1).lower() if m else None


def set_rule(s, archive, level, group, when, seconds=0.0, flag=None, label="", undo_group=None):
    """Write (or, when == "wave", take out) the spawn rule of `group` -> [files changed]."""
    changed = []
    files = player_ais(s, archive, level)
    if when != "wave" and not files:
        raise SpawnError("This level has no player AI with a UniversalState to start the enemy from.")
    act = action_name(group)
    if when != "wave":
        data = spawn_actb(group)
        name = act + ".actb"
        if (_read(s, archive, name) or b"") != data:
            _put(s, archive, name, data, label, undo_group)
            changed.append(name)
    for mfile in files:
        mdata = _read(s, archive, mfile)
        if mdata is None:
            continue
        ed = SB.to_edit(SB.parse(mdata))
        items = ed["states"][0]["items"]
        mine = [i for i, it in enumerate(items) if it.get("kind") == "do"
                and str(it.get("action", "")).strip('"').lower() == act]
        at = mine[0] if mine else len(items)
        for i in reversed(mine):
            del items[i]
        if when != "wave":
            items.insert(at, {"kind": "do", "action": '"%s"' % act, "when": rule_cond(group, when, seconds, flag), "value": 5})
        doc, probs = SB.from_edit(ed)
        if probs:
            raise SpawnError("%s could not take the spawn rule: %s" % (mfile, probs[0]))
        out = SB.write(doc)
        if out != mdata:
            _put(s, archive, mfile, out, label, undo_group)
            changed.append(mfile)
    return changed


def mend(s, archive):
    """The arrival rules of an earlier Studio made to work -> [what was mended]. They asked for their timer to be exactly
    0, which one nobody has made yet never is (-666): the enemy was never called in (2026-12-19)."""
    out = []
    names = _names(s, archive)
    if not any(n.startswith(PREFIX) for n in names):
        return out
    for low, real in sorted(names.items()):
        if not low.endswith(".stateb"):
            continue
        data = _read(s, archive, real) or b""
        if PREFIX.encode() not in data.lower():
            continue
        ed = SB.to_edit(SB.parse(data))
        hit = 0
        for st in ed["states"]:
            for it in st["items"]:
                act = str(it.get("action", "")).strip('"').lower()
                w = str(it.get("when", ""))
                if it.get("kind") != "do" or not act.startswith(PREFIX):
                    continue
                new = re.sub(r"(who0\(36,-?\d+\)\.value) == 0\b", r"\1 < 0.001", w)
                if "numleftinactivepool" not in new:
                    new = new.replace("(puppetshow_isplaying == 0)", "((puppetshow_isplaying == 0) and (numleftinactivepool > 1))", 1)
                if new != w:
                    it["when"] = new
                    hit += 1
        if hit:
            doc, probs = SB.from_edit(ed)
            if not probs:
                _put(s, archive, real, SB.write(doc), "%s: placed enemies' arrival mended" % archive.split("/")[-1], s.journal.new_group())
                out.append("%s: %d placed enem%s called in at last (an older Studio's rule never did)" % (real, hit, "y is" if hit == 1 else "ies are"))
    return out


def mend_all(s):
    """mend over every single player level -> [notes] (each build runs it)."""
    out = []
    for a in s.disc.archives():
        if str(a).upper().startswith("LVLS_SNG/"):
            out += mend(s, str(a))
    return out


def rule_of(s, archive, level, group):
    """How `group` is started now: {when, seconds, flag} (when "wave" when no rule of the Studio's starts it)."""
    act = action_name(group)
    for mfile in player_ais(s, archive, level):
        mdata = _read(s, archive, mfile)
        if mdata is None:
            continue
        for st in SB.to_edit(SB.parse(mdata))["states"][:1]:
            for it in st["items"]:
                if it.get("kind") == "do" and str(it.get("action", "")).strip('"').lower() == act:
                    c = str(it.get("when", ""))
                    m = re.search(r"time > ([0-9.]+)", c)
                    if "who0(26," in c:
                        h = int(re.search(r"who0\(26,(-?\d+)\)", c).group(1))
                        return {"when": "flag", "seconds": 0, "flag_hash": h}
                    secs = float(m.group(1)) if m else 1.0
                    return {"when": "start" if secs <= 1.0 else "after", "seconds": secs}
    return {"when": "wave", "seconds": 0}


def game_flags(s, archive):
    """The game-wide flags a level can read: SWAT.DAT's swat.flags (and the level's own copy) names."""
    out = []
    for arc, name in [("SWAT.DAT", "swat.flags")] + ([(archive, _names(s, archive)["swat.flags"])]
                                                     if "swat.flags" in _names(s, archive) else []):
        try:
            data = (s.game.archive(arc).read(name) if arc == "SWAT.DAT" else _read(s, arc, name)) or b""
        except Exception:                                    # noqa: BLE001
            continue
        for ln in data.decode("latin-1").splitlines():
            w = ln.split()
            if w and w[0] == "String":                     # a text value (String PartnerMode Follow), not a flag
                continue
            if w and not w[0].startswith(("#", "//")) and w[0] not in out:
                out.append(w[0])
    return out
