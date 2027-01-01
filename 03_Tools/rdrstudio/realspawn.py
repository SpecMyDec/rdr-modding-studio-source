"""Where a level's characters really appear (the 3D editor's "Real spawns", 2026-12-17).

The user: "enemy spawns can show at 0,0 alot of times but get called to their actual spawnpoints, which are
controlled by .stateb files. Make it so we can see those spawns and actually change them in the level editor."

An enemy's .enm `Spawn { Point ... }` is where it is created -- often 0,0,0 or one point shared by a whole cast. Its
behaviour table (.enm Table -> <table>.tbl, one .stateb per slot) then puts it somewhere else, two ways (found on the
disc 2026-12-17):

* a state condition `callN(who, a, b, c, who7(0, H))`: the actor is put on a point of the level's .aisp spawn group
  whose name hashes to H (doorwork.name_hash; 2,500+ such conditions across the levels, e.g. Tombstone's
  brim_bankmanager_start: who7(0, hash("Bank_Manager")));
* an action (.actb, run by a state's `do "<name>"`) with command 1032 Position x y z, mostly beside 1326 Teleport
  (Sheriff 1870's horserobber_*_teleport, Bomb, Bridge, Ghost Town ...).

real_spawns() follows that chain for every behaviour table the level's .enm files name. The points are the .aisp's
own (moved with eventedit.aisp_move) and the actions' own (set_position below).
"""
import re

from . import actbfile as AF
from . import stateb as SB
from . import tblfile as TB
from . import levelmeta as LM

SHARED = "SWAT.DAT"
_WHO7 = re.compile(r"who7\(0,(\d+)\)")
_CALL = re.compile(r"call(\d+)\(")
_DO = re.compile(r'^\s*do "([^"]+)"')


def _hash(name):
    from .doorwork import name_hash
    return name_hash(name) & 0xffffffff


def _names(game, archive):
    try:
        return {e.name.lower(): e.name for e in game.archive(archive)}
    except Exception:                                   # noqa: BLE001
        try:
            return {e.name.lower(): e.name for e in game.toc(archive)}
        except Exception:                               # noqa: BLE001
            return {}


class _Files:
    """The level's files first, then the game's shared ones (SWAT.DAT), by lower-case name."""

    def __init__(self, game, archive):
        self.game, self.archive = game, archive
        self.own = _names(game, archive)
        self._shared = None

    def shared(self):
        if self._shared is None:
            self._shared = _names(self.game, SHARED) if self.archive.upper() != SHARED else {}
        return self._shared

    def find(self, name):
        low = name.lower()
        if low in self.own:
            return self.archive, self.own[low]
        if low in self.shared():
            return SHARED, self.shared()[low]
        return None, None

    def read(self, name):
        arc, real = self.find(name)
        if not real:
            return None, None, None
        try:
            data = self.game.archive(arc).read(real)
        except Exception:                               # noqa: BLE001
            try:
                data = self.game.read(arc, real)
            except Exception:                           # noqa: BLE001
                return None, None, None
        return arc, real, data


def _enm_tables(game, archive, files):
    """{table lower: {table, enemies: [(enm file, name, type)]}} from every .enm of the level."""
    out = {}
    for low, real in files.own.items():
        if not low.endswith(".enm"):
            continue
        text = LM._text(game, archive, real) or ""
        for blk in re.finditer(r"(?s)Enemy\s*\{(.*?)\n\}", text):
            body = blk.group(1)
            t = re.search(r"(?m)^\s*Table\s+(\S+)", body)
            if not t:
                continue
            nm = re.search(r"(?m)^\s*Name\s+(\S+)", body)
            ty = re.search(r"(?m)^\s*Type\s+(\S+)", body)
            e = out.setdefault(t.group(1).lower(), dict(table=t.group(1), enemies=[]))
            e["enemies"].append([real, nm.group(1) if nm else "?", ty.group(1) if ty else "?"])
        # the player's own brain (`playerbrain <tbl>` at the top of each lvl_<level>_var_<n>.enm): its states put the
        # player somewhere else than the level's spawn too (2026-12-18, asked: "show the players spawns")
        for pb in re.finditer(r"(?im)^\s*playerbrain\s+(\S+)", text):
            e = out.setdefault(pb.group(1).lower(), dict(table=pb.group(1), enemies=[], player=True))
            e["player"] = True
            if not any(x[1] == "Player" for x in e["enemies"]):
                e["enemies"].append([real, "Player", "player"])
    return out


def _state_files(files, table):
    """The .stateb names a behaviour table's slots point at (lower case, no extension), and where the table is."""
    arc, real, data = files.read(table + ".tbl")
    if data is None:
        return None, []
    try:
        slots = TB.slots(TB.parse(data))
    except Exception:                                   # noqa: BLE001
        return arc, []
    vals = slots.values() if isinstance(slots, dict) else [v for _k, v in slots]
    seen = []
    for v in vals:
        v = str(v).strip().lower()
        if v and v not in seen:
            seen.append(v)
    return arc, seen


def _actions(files, name, via, cache):
    """Position commands (1032) of the action file a state runs."""
    key = name.lower()
    if key in cache:
        return cache[key]
    cache[key] = []
    arc, real, data = files.read(name + ".actb")
    if data is None:
        return cache[key]
    try:
        doc = AF.parse(data)
    except Exception:                                   # noqa: BLE001
        return cache[key]
    for ai, a in enumerate(doc["actions"]):
        cmds = a.get("cmds") or []
        tele = any(c["op"] == 1326 for c in cmds)
        label = dict((k, v) for k, v in a.get("head", []) if k == "name").get("name")
        for ci, c in enumerate(cmds):
            if c["op"] != 1032:
                continue
            try:
                pos = [float(v) for _k, v in c["args"]][:3]
            except Exception:                           # noqa: BLE001
                continue
            if len(pos) < 3:
                continue
            cache[key].append(dict(archive=arc, file=real, action=ai, cmd=ci, name=label, pos=pos, teleport=tele,
                                   shared=arc != files.archive, via=via))
    return cache[key]


def real_spawns(game, archive):
    files = _Files(game, archive)
    groups = {}
    for g in LM.spawn_points(game, archive):
        groups.setdefault(_hash(g["group"]), []).append(g)
    tables = _enm_tables(game, archive, files)
    act_cache, state_cache = {}, {}
    unknown = set()
    for key, t in tables.items():
        tarc, states = _state_files(files, t["table"])
        t["tbl_from"] = tarc
        t["spawns"], t["moves"] = [], []
        have = set()
        for st in states:
            if st not in state_cache:
                arc, real, data = files.read(st + ".stateb")
                lines = []
                if data is not None:
                    try:
                        lines = SB.text(SB.parse(data)).splitlines()
                    except Exception:                   # noqa: BLE001
                        lines = []
                state_cache[st] = (real, lines, arc)
            real, lines, sarc = state_cache[st]
            state = None
            for line in lines:
                if line.startswith("state "):
                    state = line[6:].strip()
                    continue
                for m in _WHO7.finditer(line):
                    h = int(m.group(1)) & 0xffffffff
                    calls = _CALL.findall(line[:m.start()])
                    if h not in groups:
                        unknown.add(h)
                        continue
                    for g in groups[h]:
                        k = (g["source"], g["group"], line)
                        if k in have:
                            continue
                        have.add(k)
                        t["spawns"].append(dict(group=g["group"], source=g["source"], points=g["points"],
                                                only=_who_named(line, t["enemies"]),
                                                via=dict(file=real, archive=sarc, state=state,
                                                         call=int(calls[-1]) if calls else None)))
                d = _DO.match(line)
                if d:
                    for mv in _actions(files, d.group(1), dict(file=real, archive=sarc, state=state), act_cache):
                        k = (mv["file"], mv["action"], mv["cmd"])
                        if k not in have:
                            have.add(k)
                            t["moves"].append(mv)
    return dict(tables=tables, unknown_groups=len(unknown), duels=_duels(game, files, groups))


def _duels(game, files, groups):
    """The level's duels (2026-12-18, asked: Governor Griffon's duel spot): a duel set-up action -- 1518 the duel's
    timing table ("player11"), 1540 its target ("Griffon"), 1519 start -- puts the target on the .aisp group D<number>
    and the player on PlayerDuel. -> [{number, opponent, group, source, points, setup: {archive, file, action}, player}]"""
    out, seen = [], set()
    for low, real in sorted(files.own.items()):
        if not low.endswith(".actb"):
            continue
        try:
            doc = AF.parse(game.archive(files.archive).read(real))
        except Exception:                               # noqa: BLE001
            continue
        for ai, a in enumerate(doc["actions"]):
            cmds = a.get("cmds") or []
            table = next((str(v).strip('"') for c in cmds if c["op"] == 1518 for _k, v in c["args"]), None)
            target = next((str(v.get("name", "")).strip('"') for c in cmds if c["op"] == 1540
                           for _k, v in c["args"] if isinstance(v, dict)), None)
            if not table or not any(c["op"] == 1519 for c in cmds):
                continue
            m = re.search(r"(\d+)$", table)
            if not m:
                continue
            num = int(m.group(1))
            for grp, who in (("D%d" % num, target or "?"), ("PlayerDuel", "Player")):
                for g in groups.get(_hash(grp), []):
                    k = (g["source"], g["group"], who)
                    if k in seen:
                        continue
                    seen.add(k)
                    out.append(dict(number=num, opponent=who, group=g["group"], source=g["source"], points=g["points"],
                                    player=who == "Player", setup=dict(archive=files.archive, file=real, action=ai)))
    return out


_NAMED = re.compile(r"who1\(0\)\.name\s*==\s*(-?[\d.]+(?:e[-+]?\d+)?)")


def _as_float(h):
    import struct
    return struct.unpack("<f", struct.pack("<I", h & 0xffffffff))[0]


def _who_named(line, enemies):
    """The enemies of a shared table a condition picks by name (`who1(0).name == <its name's hash as a float>`, as
    Fort's Gunfodder01..05 each go to their own room), or None: all of them."""
    vals = [float(v) for v in _NAMED.findall(line)]
    if not vals:
        return None
    out = []
    for _f, name, _t in enemies:
        h = _as_float(_hash(name))
        if any(v == h or (h and abs(v - h) <= abs(h) * 1e-6) for v in vals):
            out.append(name)
    return out or None


def set_position(data, action, cmd, pos):
    """An action file's bytes with command `cmd` of action `action` (a 1032 Position) set to pos."""
    doc = AF.parse(data)
    c = doc["actions"][action]["cmds"][cmd]
    if c["op"] != 1032:
        raise ValueError("command %d of action %d is not a Position (it is %d)" % (cmd, action, c["op"]))
    c["args"] = [(k, float(v)) for (k, _old), v in zip(c["args"], pos)]
    return AF.write(doc)
