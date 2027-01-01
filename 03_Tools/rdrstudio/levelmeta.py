"""A level's events and its module layout.

`scene.py` reads the things that have a matrix -- buildings, volumes, splines,
spawns, enemies. This reads the files that describe what HAPPENS in a level and
how a level is assembled, which is everything the editor needed in order to
show more than geometry:

    .sub      area transitions -- the doors that load another map
    .cam      named camera shots, including the TGS_* cutscene sequences
    .glows    lens flares, positioned and scaled
    .shadows  the level's own sun direction
    .flags    named level events -- deliberately WITHOUT coordinates
    .aisp     AI spawn points in named groups, each naming its owner module
    .trn      train consist: which cars, in what order, with what spacing
    .til      terrain tile sequence for a moving-origin level
    .znv      train speed

All of these are plain text. `props.py` already handles the general
`Key value` / `Name { }` grammar, but three of them (`.trn`, `.til`, `.aisp`)
carry bare-value blocks and repeated keys that a key/value parser flattens and
loses, so they get purpose-built readers here.

Honesty rules that the callers depend on:

  * A flag has NO position. Nothing on this disc binds a flag name to a
    coordinate -- searching every one of TRAINGOO's 1,242 files for
    `Inst_Jump` returns exactly one hit, its own `.flags`. So flags are
    returned as a list and never as a marker.
  * A `.cam` shot is positioned, but WHERE IT FIRES is not in the data. The
    trigger is a flag.
  * The train layout below is DERIVED (tile order x rail length), not stated
    anywhere on the disc. `derived=True` says so, and callers must show it.
"""

import re
from typing import Any


# --------------------------------------------------------------- small tools

def _text(game, archive, name):
    """A level file as text, or None if it is absent or not text."""
    # through archive() first: with Game: Xbox picked the Studio's disc shows the Xbox-only edits there and not in
    # read() -- a door added on the Xbox side was in Sub Area Links but not in the level editor (2026-12-10)
    try:
        data = game.archive(archive).read(name)
    except Exception:
        try:
            data = game.read(archive, name)
        except Exception:
            return None
    for enc in ("ascii", "utf-8", "utf-16-le"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return None


def _find(game, archive, suffix):
    """Every file in the archive with this extension, lowercase names."""
    try:
        return [e.name for e in game.archive(archive)
                if e.name.lower().endswith(suffix)]
    except Exception:
        try:
            return [e.name for e in game.toc(archive)
                    if e.name.lower().endswith(suffix)]
        except Exception:
            return []


def _nums(s):
    return [float(x) for x in re.findall(r"-?\d+\.?\d*(?:[eE][-+]?\d+)?", s)]


def _blocks(text):
    """Split `Name { ... }` into (name, body) pairs, one nesting level deep.

    Written by hand rather than reused from props.py because these files nest
    anonymous blocks -- `Train { } { }` -- which a key/value grammar drops.
    """
    out = []
    i = 0
    n = len(text)
    while i < n:
        j = text.find("{", i)
        if j < 0:
            break
        head = text[i:j].strip().splitlines()
        label = head[-1].strip() if head else ""
        depth = 1
        k = j + 1
        while k < n and depth:
            if text[k] == "{":
                depth += 1
            elif text[k] == "}":
                depth -= 1
            k += 1
        out.append((label, text[j + 1:k - 1]))
        i = k
    return out


# ------------------------------------------------------------- area transitions

def transitions(game, archive):
    """The doors out of this level, from the `.sub` file.

    This is the strongest positioned event on the disc: each sub-level names
    the map it loads, the name the game shows the player, the exact position
    and heading the player enters at, where they come back to, and the door
    model plus the animation it plays.
    """
    out = []
    for fn in _find(game, archive, ".sub"):
        txt = _text(game, archive, fn)
        if not txt:
            continue
        master = re.search(r"MasterNameDisplay\s+(\S+)", txt)
        sub_index = -1
        for label, body in _blocks(txt):
            if label != "SubLevel":
                continue
            sub_index += 1
            def one(key):
                m = re.search(key + r"\s+(\S+)", body)
                return m.group(1) if m else None

            enter = leave = None
            for sub, sbody in _blocks(body):
                if sub == "Enter":
                    p = re.search(r"Pos\s+([-\d.\s]+)", sbody)
                    enter = _nums(p.group(1))[:3] if p else None
                elif sub == "Leave":
                    p = re.search(r"Pos\s+([-\d.\s]+)", sbody)
                    leave = _nums(p.group(1))[:3] if p else None
            lp = re.search(r"LeavePos\s+([-\d.\s]+)", body)
            lh = re.search(r"LeaveHeading\s+(-?[\d.]+)", body)
            lock = one("Lock")
            out.append(dict(
                source=fn, index=sub_index,
                level=one("LevelName"),
                # The game's own player-facing name, underscores and all.
                display=(one("DisplayName") or "").replace("_", " ").strip(),
                master=(master.group(1).replace("_", " ") if master else None),
                enter=enter,
                leave=leave or (_nums(lp.group(1))[:3] if lp else None),
                leave_heading=(float(lh.group(1)) if lh else None),
                door_model=one("DoorModName"),
                door_anim=one("DoorAnimName"),
                door_type=one("DoorType"),
                # -1 means unlocked; anything else names a key/condition index.
                lock=(int(lock) if lock and re.fullmatch(r"-?\d+", lock) else lock),
                start=one("StartLevel"),
            ))
    return out


# --------------------------------------------------------------------- cameras

def cameras(game, archive):
    """Named camera shots from every `.cam`.

    Format is one shot per line: `Name  ex ey ez  tx ty tz  lens [extra]`.
    `TGS_` names are cutscene shots -- the whole `TGS_train_puppet1..4`
    sequence is here, positioned. Where each fires is a flag, and flags carry
    no coordinate, so this reports the shot and says nothing about timing.
    """
    out = []
    for fn in _find(game, archive, ".cam"):
        txt = _text(game, archive, fn)
        if not txt:
            continue
        cam_index = -1
        for line in txt.splitlines():
            line = line.strip()
            if not line or line.startswith(("Version", "NumCams")):
                continue
            parts = line.split()
            if len(parts) < 8:
                continue
            name = parts[0]
            vals = _nums(" ".join(parts[1:]))
            if len(vals) < 7:
                continue
            eye, target, lens = vals[0:3], vals[3:6], vals[6]
            cam_index += 1
            # PrincessCam and friends are parked at y=10000 rather than deleted.
            parked = abs(eye[1]) > 5000 or abs(target[1]) > 5000
            out.append(dict(
                source=fn, index=cam_index, name=name, eye=eye, target=target, lens=lens,
                cutscene=name.startswith("TGS_"),
                duel=fn.lower().startswith("duelview"),
                parked=parked,
            ))
    return out


# ----------------------------------------------------------- glows and the sun

def glows(game, archive):
    """Lens flares: a texture, a position, a scale, fade angles."""
    out = []
    for fn in _find(game, archive, ".glows"):
        txt = _text(game, archive, fn)
        if not txt:
            continue
        glow_index = -1
        for label, body in _blocks(txt):
            if label != "Glow":
                continue
            glow_index += 1
            def one(key, cast=str):
                m = re.search(key + r"\s+(\S+)", body)
                if not m:
                    return None
                try:
                    return cast(m.group(1))
                except ValueError:
                    return None
            p = re.search(r"Position\s+([-\d.\s]+)", body)
            out.append(dict(
                source=fn, index=glow_index,
                texture=one("TextureName"),
                name=one("Name") or one("TextureName"),
                pos=(_nums(p.group(1))[:3] if p else None),
                scale=one("Scale", float),
                fade_angle=one("FadeoutAngle", float),
            ))
    return out


def sun(game, archive):
    """The level's own shadow settings.

    Two different shapes exist on this disc and both must be handled: outdoor
    levels carry `DirLight= x y z` (TRAIN: 0.689 -0.543 0.480), while small
    interiors carry `SimpleShadows` with a radius and alpha and no direction at
    all. The viewport hardcodes one sun for all 61 levels today.
    """
    for fn in _find(game, archive, ".shadows"):
        txt = _text(game, archive, fn)
        if not txt:
            continue
        m = re.search(r"DirLight=?\s+([-\d.\s]+)", txt)
        if m:
            v = _nums(m.group(1))[:3]
            col = re.search(r"Color=?\s+([-\d.\s]+)", txt)
            return dict(source=fn, kind="directional", dir=v,
                        color=(_nums(col.group(1))[:4] if col else None))
        if "SimpleShadows" in txt:
            return dict(source=fn, kind="simple",
                        note="Blob shadows only -- this file states no sun "
                             "direction, so the viewport's default is used.")
    return None


# ----------------------------------------------------------------- level flags

def flags(game, archive):
    """Named level events. NO positions -- see the module docstring."""
    out = []
    for fn in _find(game, archive, ".flags"):
        txt = _text(game, archive, fn)
        if not txt:
            continue
        for line in txt.splitlines():
            parts = line.split()
            if len(parts) == 2 and re.fullmatch(r"-?\d+", parts[1]):
                out.append(dict(source=fn, name=parts[0], value=int(parts[1])))
    return out


# ------------------------------------------------------------- AI spawn points

def spawn_points(game, archive):
    """`.aisp` groups: where the game actually puts characters.

    Each line is `<owner> x y z heading`, where owner is `World` for a
    level-space point, `Tile <name>` for one that belongs to a terrain module,
    or a bare module name for one that rides a train car. That owner field is
    what lets a train level show its cast in the right place.
    """
    out = []
    for fn in _find(game, archive, ".aisp"):
        txt = _text(game, archive, fn)
        if not txt:
            continue
        for label, body in _blocks(txt):
            if label != "SpawnPoints":
                continue
            for group, gbody in _blocks(body):
                pts = []
                for line in gbody.splitlines():
                    line = line.strip()
                    if not line:
                        continue
                    parts = line.split()
                    if parts[0].lower() == "tile" and len(parts) >= 6:
                        owner, vals = parts[1], _nums(" ".join(parts[2:]))
                        kind = "tile"
                    elif len(parts) >= 5 and not re.match(r"-?\d", parts[0]):
                        # A number STARTS with a digit or minus. The old test
                        # asked whether the name CONTAINED digits, which threw
                        # away every module owner with a digit in its name --
                        # 20 real spawn points on 3 owners, disc-wide
                        # (crack01frontCoach_dynalite and friends), silently.
                        owner, vals = parts[0], _nums(" ".join(parts[1:]))
                        kind = "world" if owner.lower() == "world" else "module"
                    else:
                        continue
                    if len(vals) < 4:
                        continue
                    pts.append(dict(owner=owner, kind=kind, index=len(pts),
                                    pos=vals[:3], heading=vals[3]))
                if pts:
                    out.append(dict(source=fn, group=group, points=pts))
    return out


# ---------------------------------------------- moving-origin level structure

def consist(game, archive):
    """`.trn`: the trains, their cars in order, and the gap before each car.

    Shape is `Train { size N  <name / ResourceIndex / ResourceIndexXbox> xN }`
    followed by an anonymous `{ }` holding N bare floats -- the spacing. The
    generic props parser drops that second block entirely, which is why this
    is hand-written.

    ResourceIndex is ONE-BASED like every other resource reference in this
    engine, and is returned raw; subtract 1 to index a chunk.
    """
    out = []
    for fn in _find(game, archive, ".trn"):
        txt = _text(game, archive, fn)
        if not txt:
            continue
        blocks = _blocks(txt)
        i = 0
        while i < len(blocks):
            label, body = blocks[i]
            if label != "Train":
                i += 1
                continue
            cars = []
            cur = None
            for line in body.splitlines():
                line = line.strip()
                if not line or line.startswith("size"):
                    continue
                m = re.match(r"ResourceIndex\s+(\d+)", line)
                if m and cur:
                    cur["resource"] = int(m.group(1))
                    continue
                if line.startswith("ResourceIndexXbox"):
                    continue
                cur = dict(name=line.split()[0], resource=None)
                cars.append(cur)
            gaps = []
            if i + 1 < len(blocks) and not blocks[i + 1][0]:
                gaps = _nums(blocks[i + 1][1])
                i += 1
            # Cumulative x along the train: car k sits gaps[0..k] behind the
            # front. The gap list is per-car, so it accumulates.
            x, offs = 0.0, []
            for k in range(len(cars)):
                x += gaps[k] if k < len(gaps) else 0.0
                offs.append(x)
            for car, gap, off in zip(cars, gaps + [0.0] * len(cars), offs):
                car["gap"] = gap
                car["offset"] = off
            out.append(dict(source=fn, cars=cars, length=offs[-1] if offs else 0.0))
            i += 1
    return out


def tiles(game, archive):
    """`.til`: the terrain modules and the order they are laid down in.

    `Tiles { }` is the palette; `Map { sets N  size M  Random R  <names> }` is
    the AUTHORED sequence, sets*size entries long -- the layout the game lays
    down. MSN and MSNCYN are fully fixed (Random 0); TRAIN and TRAINGOO carry
    Random 2. Which R slots the Random governs is a HYPOTHESIS (last-of-set,
    below); the ELF proves only that the keyword is parsed. Callers present
    the sequence as authored and the random slots as uncertain.
    """
    out = []
    for fn in _find(game, archive, ".til"):
        txt = _text(game, archive, fn)
        if not txt:
            continue
        palette, seq, sets, size, rand = [], [], 0, 0, 0
        for label, body in _blocks(txt):
            names = [l.strip().split()[0] for l in body.splitlines()
                     if l.strip() and not re.match(
                         r"(sets|size|Random)\b", l.strip())]
            if label == "Tiles":
                palette = names
            elif label == "Map":
                m = re.search(r"sets\s+(\d+)", body)
                sets = int(m.group(1)) if m else 0
                m = re.search(r"size\s+(\d+)", body)
                size = int(m.group(1)) if m else 0
                m = re.search(r"Random\s+(\d+)", body)
                rand = int(m.group(1)) if m else 0
                seq = names
        if palette or seq:
            out.append(dict(source=fn, palette=palette, sequence=seq,
                            sets=sets, per_set=size, random_tail=rand))
    return out


def parse_track(raw):
    """A track level's .til (`Tiles { palette }  Map { sets N, then per set: size M, Random R, M names }`) ->
    {tiles: [names], sets: [{random, pieces}]}, or None when it is not one (a piece's own .til lists attached zones)."""
    t = raw.decode("latin-1")
    blocks = {label: body for label, body in _blocks(t)}
    if "Map" not in blocks:
        return None
    tiles_ = [l.split()[0] for l in blocks.get("Tiles", "").splitlines() if l.strip()]
    sets, cur = [], None
    for line in blocks["Map"].splitlines():
        p = line.split()
        if not p or p[0] == "sets":
            continue
        if p[0] == "size":
            cur = dict(random=0, pieces=[])
            sets.append(cur)
        elif p[0] == "Random" and cur is not None:
            cur["random"] = int(p[1])
        elif cur is not None:
            cur["pieces"].append(p[0])
    return dict(tiles=tiles_, sets=sets)


def track_text(raw, sets):
    """The .til with its Map's sets replaced, everything before and after the block kept as it was. The game's own
    files come back byte for byte."""
    t = raw.decode("latin-1")
    m = re.search(r"(?m)^[ \t]*Map[^\n]*\n[ \t]*\{[^\n]*\n", t)
    end = t.index("}", m.end())
    end = t.rfind("\n", 0, end) + 1
    nl = "\r\n" if "\r\n" in t else "\n"
    body = t[m.end():end]
    f = re.search(r"(?m)^([ \t]*)sets[ \t]+\d+([ \t]*)\r?$", body)
    ind, tail = (f.group(1), f.group(2)) if f else ("", "")
    n = re.search(r"(?m)^([ \t]*)(?!sets\b|size\b|Random\b)\S+([ \t]*)\r?$", body)
    nind, ntail = (n.group(1), n.group(2)) if n else (ind, tail)
    out = "%ssets %d%s%s" % (ind, len(sets), tail, nl)
    for st in sets:
        out += "%ssize %d%s%s%sRandom %d%s%s" % (ind, len(st["pieces"]), tail, nl, ind, st["random"], tail, nl)
        out += "".join(nind + p + ntail + nl for p in st["pieces"])
    return (t[:m.end()] + out + t[end:]).encode("latin-1")


def check_track(sets, tiles_):
    """-> what is wrong with these sets (the game would stop or leave a hole), or None. A set's first piece is laid
    once on the way in and its last once on the way out (it is the next set's first: the same piece); the ones between
    loop, so each set needs at least one between."""
    have = {x.lower() for x in tiles_}
    if not sets:
        return "a track needs at least one set"
    for k, st in enumerate(sets):
        if st["random"] not in (0, 1, 2):
            return "set %d: the order is 0 (as listed), 1 (random) or 2 (random, no repeats close together)" % (k + 1)
        if len(st["pieces"]) < 3:
            return "set %d: an entry piece, at least one between and an exit piece (3 or more)" % (k + 1)
        for p in st["pieces"]:
            if p.lower() not in have:
                return "set %d: %s is not one of this level's pieces" % (k + 1, p)
        if st["random"] == 2 and len({p.lower() for p in st["pieces"][1:-1]}) < 5:
            return ("set %d: with no repeats the game picks a piece that is not laid out now, and five are at a time: "
                    "it needs at least 5 different pieces between its first and last" % (k + 1))
        if k and st["pieces"][0].lower() != sets[k - 1]["pieces"][-1].lower():
            return "set %d starts with %s, but set %d ends with %s: they are the same piece in the track (the seam)" % (
                k + 1, st["pieces"][0], k, sets[k - 1]["pieces"][-1])
    return None


def speeds_text(raw, values):
    """The .znv with the given numbers ({key: number}) -- keys the file has only; its layout kept."""
    t = raw.decode("latin-1")
    for key, v in values.items():
        t, n = re.subn(r"(?m)^([ \t]*%s[ \t]+)-?[\d.]+" % re.escape(key), lambda m: m.group(1) + "%f" % float(v), t, count=1)
        if not n:
            raise ValueError("%s is not in this level's speed file" % key)
    return t.encode("latin-1")


SPEED_KEYS = ("Velocity0", "Velocity1", "VelApproachRate")


def track(game, archive):
    """What the Track window edits: {file, tiles, sets, speed_file, speeds: {key: number}}, or None (no track)."""
    for fn in _find(game, archive, ".til"):
        raw = _raw(game, archive, fn)
        d = parse_track(raw) if raw else None
        if not d:
            continue
        out = dict(file=fn, speed_file=None, speeds={}, **d)
        for zn in _find(game, archive, ".znv"):
            txt = _text(game, archive, zn) or ""
            got = {k: float(m.group(1)) for k in SPEED_KEYS for m in [re.search(r"(?m)^\s*%s\s+(-?[\d.]+)" % k, txt)] if m}
            if got:
                out.update(speed_file=zn, speeds=got)
                break
        return out
    return None


def piece_copy(files, piece, new):
    """A track piece's own files ({name: bytes}, every <piece>.* / <piece>_*) under another name: `lvl_x_tile_tgh12` ->
    `lvl_x_tile_mine1`, its short name (tgh12) changed in the file names and in every zone, bound, line and box name
    in them, so the copy has seams, rails and collision of its own. Its attached zones stay with the original (a zone
    rides one piece). -> {new name: bytes}."""
    short, nshort = piece.split("_tile_")[-1], new.split("_tile_")[-1]
    out = {}
    for name, data in files.items():
        low = name.lower()
        if not (low.startswith(piece.lower() + ".") or low.startswith(piece.lower() + "_")) or low.endswith(".til"):
            continue
        nm = new.lower() + low[len(piece):]
        if low.endswith((".rsc", ".xrsc")):
            out[nm] = data
            continue
        t = data.decode("latin-1")
        out[nm] = re.sub(r"(?<![a-zA-Z0-9])%s(?![0-9])" % re.escape(short), nshort, t, flags=re.I).encode("latin-1")
    return out


def tile_attachments(game, archive):
    """{tile module (lowercase): {file, zones}} -- a track piece's own `<tile>.til`: `NumAttachedZones N { names }`,
    zones from other files the track manager carries with that piece (read from the game 2026-12-18: its loader
    0x193388 reads it after the piece's .znes/.bnds/.lnes). Railroaded: the breakable fence posts of tgh10..16."""
    out = {}
    for fn in _find(game, archive, ".til"):
        txt = _text(game, archive, fn)
        if not txt or not re.match(r"\s*NumAttachedZones\b", txt):
            continue
        names = [l.strip() for l in txt.split("{", 1)[-1].split("}", 1)[0].splitlines() if l.strip()]
        out[fn.lower()[:-4]] = dict(file=fn, zones=names)
    return out


def attachments_text(names):
    """A track piece's .til from its attached zone names (the game's own layout: tab-indented, CRLF)."""
    body = "".join("\t%s\r\n" % n for n in names)
    return ("NumAttachedZones %d\r\n{\r\n%s}\r\n" % (len(names), body)).encode("ascii")


CAR_LISTS = ("NumDamageZones", "NumWindows", "NumZoneGuns")


def train_cars(game, archive):
    """{car module (lowercase): {file, driver, lists{NumDamageZones/NumWindows/NumZoneGuns: [short names]}, count}} --
    each TrainCar .veh (read from the PS2 game 2026-12-18: reader 0x45D950 takes TrainCar, Driver?, NumBounds,
    NumDamageZones?, NumWindows?, NumZoneGuns? IN THAT ORDER, a missing optional one skipped). At level start the
    train manager (0x45DF40) looks every listed name up as zone_<name>_<NN>, NN = which copy of this car in the
    train (01 for the first), and links that zone to the car; a name with no such zone makes the game LOOP FOREVER
    (0x45E0A8). count = how many copies of the car the .trn has."""
    counts = {}
    for t in consist(game, archive):
        for c in t["cars"]:
            counts[c["name"].lower()] = counts.get(c["name"].lower(), 0) + 1
    out = {}
    for fn in _find(game, archive, ".veh"):
        raw = _raw(game, archive, fn)
        car = parse_car(raw) if raw else None
        if car is None:
            continue
        mod = fn.lower()[:-4]
        out[mod] = dict(file=fn, driver=car["driver"], lists=car["lists"], count=counts.get(mod, 0))
    return out


def _raw(game, archive, name):
    t = _text(game, archive, name)
    return t.encode("latin-1") if isinstance(t, str) else t


def parse_car(raw):
    """A TrainCar .veh's Driver and three zone lists (None for any other .veh, e.g. the stagecoach's RailVehicle)."""
    t = raw.decode("latin-1") if isinstance(raw, (bytes, bytearray)) else raw
    if not t.lstrip().startswith("TrainCar"):
        return None
    m = re.search(r"^Driver[ \t]+(\S+)", t, re.M)
    lists = {}
    for k in CAR_LISTS:
        mk = re.search(k + r"[ \t]+(\d+)[^\n]*\n\{(.*?)\}", t, re.S)
        lists[k] = [l.strip() for l in mk.group(2).split("\n") if l.strip()] if mk else []
    return dict(driver=m.group(1) if m else None, lists=lists)


def car_text(raw, lists):
    """raw .veh with the given zone lists ({key: [names]}, a key left out = unchanged) rewritten in the game's own
    layout; every other byte kept (writing a car's lists back unchanged gives all 51 of the game's TrainCar .veh
    files byte for byte). A list the file lacks is added after the ones the game reads before it."""
    t = raw.decode("latin-1") if isinstance(raw, (bytes, bytearray)) else raw
    nl = "\r\n" if "\r\n" in t else "\n"
    for k in CAR_LISTS:
        names = lists.get(k)
        if names is None:
            continue
        mk = re.search(k + r"[ \t]+(\d+)([^\n]*\n)\{(.*?)\}", t, re.S)
        if mk:
            lines = [l for l in mk.group(3).split("\n") if l.strip()]
            ind = re.match(r"[ \t]*", lines[0]).group(0) if lines else ""
            new = "%s %d%s{%s%s}" % (k, len(names), mk.group(2), nl, "".join(ind + n + nl for n in names))
            t = t[:mk.start()] + new + t[mk.end():]
        elif names:
            block = "%s %d%s{%s%s}%s" % (k, len(names), nl, nl, "".join(n + nl for n in names), nl)
            pos = None
            for a in reversed(CAR_LISTS[:CAR_LISTS.index(k)]):
                ma = re.search(a + r"[ \t]+\d+[^\n]*\n\{.*?\}[^\n]*\n?", t, re.S)
                if ma:
                    pos = ma.end()
                    break
            if pos is None:
                mb = re.search(r"NumBounds[^\n]*\n\{.*?\n\}[^\n]*\n?", t, re.S)
                pos = mb.end() if mb else len(t)
            if pos > 0 and not t[:pos].endswith("\n"):
                block = nl + block
            t = t[:pos] + block + t[pos:]
    return t.encode("latin-1")


def train_speed(game, archive):
    """`.znv`: how fast the world moves past a train level."""
    for fn in _find(game, archive, ".znv"):
        txt = _text(game, archive, fn)
        if not txt:
            continue
        m = re.search(r"Velocity0\s+([\d.]+)", txt)
        if m:
            return dict(source=fn, velocity=float(m.group(1)))
    return None


# ------------------------------------------------------------------- assembly

def module_key(name):
    """The module a rail spline belongs to, from its name.

    Two naming styles ship on this disc and both have to work:

        line_armouryC_rail     -> armouryc     (a train car)
        line_trn30rail_01      -> trn30        (a terrain tile)
        line_trn50railBad_01   -> trn50        (same tile, the OTHER track)

    `railBad` is not a typo or a variant module: TRAIN lays two parallel
    tracks, the player's at z=2 and the bandit train's at z=54, and every tile
    carries both. They are the same length, so either measures the tile.
    """
    s = name.lower()
    s = re.sub(r"^line_", "", s)
    s = re.sub(r"_\d+$", "", s)            # trailing instance number
    s = re.sub(r"_?rail(bad)?$", "", s)    # ..._rail, ...rail, ...railBad
    return s.strip("_")


def seam_deltas(level):
    """Each tile's seam-to-seam step, from its own `_bot`/`_top` anchors.

    Every tiled module carries a pair of splines named
    `line_tile_<module>_bot` and `line_tile_<module>_top` -- the tile's entry
    and exit seams. The vector between their midpoints is exactly where the
    next tile begins, in ALL THREE axes.

    This replaces measuring a rail spline's x-extent, which failed twice:

    * `module_key` strips a TRAILING rail token (`line_trn30rail_01` ->
      `trn30`), but MSN names its splines `line_RAIL_cch20_01`, token
      leading, and keeps them in `*_rails.lnes` -- which the manifest does not
      list. So MSN and MSNCYN measured nothing and laid out to 0 m.
    * x-extent alone discards the climb. MEASURED here: TRAINGOO's `tgostr`
      steps (90.00, -11.00, -18.53) and MSNCYN's `cynstr` steps
      (120.00, +18.21, +4.50). Laying those out on x alone puts TRAINGOO's
      entire third tile set 11 m high and 18.5 m sideways -- which is what the
      tool did, while reporting the level as correctly unfolded.

    The anchors exist for every tile on all four tiled archives (MSN 7,
    MSNCYN 11, TRAIN 14, TRAINGOO 22 pairs) and are already loaded with the
    level, so this costs no extra file reads.
    """
    bot: dict[Any, Any] = {}
    top: dict[Any, Any] = {}
    for n in level.nodes:
        name = (n.name if hasattr(n, "name") else n.get("name", "")) or ""
        kind = n.kind if hasattr(n, "kind") else n.get("kind")
        if kind != "line":
            continue
        m = re.match(r"line_tile_(.+?)_(bot|top)$", name.lower())
        if not m:
            continue
        verts = n.verts if hasattr(n, "verts") else n.get("verts") or []
        pts = [[x.value if hasattr(x, "value") else float(x) for x in v]
               for v in verts]
        if not pts:
            continue
        mid = [sum(p[i] for p in pts) / float(len(pts)) for i in range(3)]
        (bot if m.group(2) == "bot" else top)[m.group(1)] = mid

    out = {}
    for key in sorted(set(bot) & set(top)):
        b, t = bot[key], top[key]
        out[key] = dict(delta=[t[0] - b[0], t[1] - b[1], t[2] - b[2]],
                        length=t[0] - b[0], source="seam")
    return out


def module_lengths(level):
    """Each module's length along the track, from its own rail spline.

    A rail spline is the module's track spine, so its extent in x IS how much
    world the module occupies. The whole derived train layout rests on this one
    measurement, so it is computed here rather than assumed anywhere.

    Measured on this disc: every TRAIN tile rail is exactly 60.00 m and every
    TRAINGOO tile rail exactly 90.00 m, except `trn50` -- 120.00 m, and the
    only rail that changes z (2.00 -> 15.07). That is the seam tile between the
    two tile sets, so the geometry and the `.til` structure agree independently.
    """
    out = {}
    for n in level.nodes:
        name = n.name if hasattr(n, "name") else n.get("name", "")
        kind = n.kind if hasattr(n, "kind") else n.get("kind")
        if kind != "line" or "rail" not in name.lower():
            continue
        verts = n.verts if hasattr(n, "verts") else n.get("verts") or []
        pts = []
        for v in verts:
            pts.append([x.value if hasattr(x, "value") else float(x) for x in v])
        if len(pts) < 2:
            continue
        xs = [p[0] for p in pts]
        zs = [p[2] for p in pts]
        key = module_key(name)
        rec = dict(length=max(xs) - min(xs), verts=len(pts),
                   z_start=zs[0], z_end=zs[-1], z_shift=zs[-1] - zs[0],
                   rail=name)
        # Prefer the player's own track when a module carries two.
        if key in out and "bad" in name.lower():
            continue
        out[key] = rec
    return out


def frames(game, archive, level):
    """The modules a level is built from, laid out end to end.

    Returns [] for an ordinary level: a normal map has one frame, itself, and
    inventing a hierarchy for it would just add a layer to click through.

    For a train level this is the answer to "the map is bigger than it looks":
    TRAIN's 14 terrain tiles and 10 cars are all authored at the origin, and
    the game moves them. Laying them out by `.til` order times each tile's own
    rail length turns that pile into a corridor.

    DERIVED, and flagged as such. Nothing on the disc states "tile trn33 sits
    at x=180"; the layout is the tile sequence times the measured rail length.
    """
    tl = tiles(game, archive)
    tr = consist(game, archive)
    veh = _rail_vehicles(level, game, archive)
    if not tl and not tr and not veh:
        return []

    lens = module_lengths(level)
    seams = seam_deltas(level)          # preferred: exact, and in three axes
    attach = tile_attachments(game, archive)
    out = []

    for ti, t in enumerate(tl):
        # The running seam position. Chaining only x drew TRAINGOO's third
        # tile set 11 m high and 18.5 m sideways, because `tgostr` is a ramp.
        # Measured across all four tiled archives, seams never ROTATE -- the
        # yaw is identical at both ends of every tile -- so a plain vector sum
        # is the whole of it; no matrix stack is needed.
        px = py = pz = 0.0
        for slot, name in enumerate(t["sequence"]):
            # `lvl_train_tile_trn30` -> `trn30`, which is how its rail is named.
            key = re.sub(r"^lvl_[a-z0-9]+_tile_", "", name.lower())
            seam = seams.get(key) or seams.get(name.lower().split("_")[-1])
            info = lens.get(key) or lens.get(name.lower().split("_")[-1]) or {}
            if seam:
                step = seam["delta"]
                length = seam["length"]
                derived_from = "its own bot/top seam anchors"
            else:
                length = info.get("length", 0.0)
                step = [length, 0.0, 0.0]
                derived_from = "its rail-spline length"
            set_i = slot // t["per_set"] if t["per_set"] else 0
            in_set = slot % t["per_set"] if t["per_set"] else slot
            # Random (read from the game, 2026-12-18; the track manager's picker 0x198348): 0 = in order; 1 = a random
            # middle entry of the set each time; 2 = a random middle entry not laid out now (no repeats). A set's
            # first and last entries are its fixed entry and exit pieces (the last is the next set's first, the seam).
            maybe = bool(t["random_tail"]) and t["per_set"] and 0 < in_set < t["per_set"] - 1
            attached = (attach or {}).get(name.lower(), {}).get("zones", [])
            out.append(dict(
                id="tile:%d:%d" % (ti, slot),
                kind="tile", label="%s · slot %d of %d" % (name, slot + 1,
                                                           len(t["sequence"])),
                module=name, slot=slot, set_index=set_i,
                offset=[px, py, pz], length=length, step=step,
                z_shift=info.get("z_shift", 0.0),
                runtime_random=bool(maybe),
                # A tile used twice is ONE mesh in two places: reshaping it
                # changes both, and the caller must warn before writing.
                repeats=t["sequence"].count(name),
                gloss=("Terrain module. Position comes from the .til order and "
                       "%s (%.1f m%s)%s."
                       % (derived_from, length,
                          ", climbing %.1f m" % step[1] if abs(step[1]) > 0.5
                          else "",
                          " — the set is Random: the game picks a middle piece of the set at random here"
                          if maybe else "")),
                # zones from other files that ride this piece (its own <tile>.til, NumAttachedZones)
                attached=list(attached),
            ))
            px += step[0]
            py += step[1]
            pz += step[2]

    for tri, train in enumerate(tr):
        for ci, car in enumerate(train["cars"]):
            out.append(dict(
                id="car:%d:%d" % (tri, ci),
                kind="train_car",
                label="Train %d · car %d of %d · %s"
                      % (tri + 1, ci + 1, len(train["cars"]),
                         car["name"].split("_")[-1]),
                module=car["name"], slot=ci, resource=car["resource"],
                # its own lane beside the track (2026-12-13, the user: the train drawn over the first tiles made
                # Railroaded "nonsense" -- the train apart from the level's chunks)
                offset=[car["offset"], 0.0, -TRAIN_LANE],
                length=lens.get(
                    re.sub(r"^lvl_[a-z0-9]+_", "", car["name"].lower()), {}
                ).get("length", 0.0),
                gap=car["gap"],
                gloss=("Train car. Offset %.1f m behind the front, from the "
                       ".trn spacing list. ResourceIndex %s is one-based."
                       % (car["offset"], car["resource"])),
            ))
    for vi, v in enumerate(veh):
        # a rail vehicle (the stagecoach): with tiles streaming past it, on the train's lane; with fixed ground
        # (Coach), at the start of its rail, where the game sets it off
        off = [0.0, 0.0, -TRAIN_LANE] if tl else list(v["start"] or [0.0, 0.0, 0.0])
        for k, extra in enumerate(v.get("with") or []):
            # files the .veh names that ride on it (its FireLines: where the guards shoot from)
            out.append(dict(id="veh:%d:%d" % (vi, k + 1), kind="vehicle", label="Rail vehicle · %s" % extra,
                            module=extra, slot=vi, offset=off, length=0.0,
                            gloss="Part of the rail vehicle (%s): moves with it." % v["module"]))
        out.append(dict(
            id="veh:%d" % vi, kind="vehicle", wheels=v.get("wheels") or [],
            label="Rail vehicle · %s" % v["module"], module=v["module"], slot=vi,
            offset=off, length=0.0,
            gloss=("Rail vehicle (%s). Authored at the origin; the game moves it along its rail. Shown %s."
                   % (v["zone"], "beside the track, with the train" if tl else
                      "at the start of %s" % (v["rail"] or "its rail"))),
        ))
    return out


TRAIN_LANE = 60.0   # m beside the track where the layout draws the train and rail vehicles


def _rail_vehicles(level, game=None, archive=None):
    """[{module, zone, start, rail, with, axles, wheels}] for each file holding a zone_railveh_* (the stagecoach), with the
    first point of the level's first rail line (line_RAIL*, else one with "rail" in its name), the files its .veh says
    ride on it (FireLines) and its wheel models on their axle points (Models in NumAxles, AxleLocLineName)."""
    if level is None:
        return []
    veh_txt = ""
    if game is not None:
        for fn in _find(game, archive, ".veh"):
            t = _text(game, archive, fn) or ""
            if t.lstrip().startswith("RailVehicle"):
                veh_txt = t
                break
    fire = re.search(r"FireLines\s+(\S+)", veh_txt)
    axle_line = re.search(r"AxleLocLineName\s+(\S+)", veh_txt)
    wheel_models = re.findall(r"Model\s+(\S+)", re.search(r"NumAxles\s+\d+\s*\{(.*?)\}", veh_txt, re.S).group(1)) \
        if re.search(r"NumAxles\s+\d+\s*\{(.*?)\}", veh_txt, re.S) else []
    axles = []
    if axle_line:
        for n in level.nodes:
            if n.kind == "line" and n.name.lower() == axle_line.group(1).lower():
                axles = _line_points(n)
                break
    out, seen = [], set()
    rails = sorted((n for n in level.nodes if n.kind == "line" and "rail" in n.name.lower()
                    and "track" not in n.name.lower()),
                   key=lambda n: (not n.name.lower().startswith("line_rail"), n.name.lower()))
    start, rail = None, None
    for n in rails:
        pts = _line_points(n)
        if pts:
            start, rail = pts[0], n.name
            break
    for n in level.nodes:
        if n.kind == "zone" and "railveh" in n.name.lower():
            mod = re.sub(r"\.[a-z]+$", "", (n.source or "").lower())
            if mod and mod not in seen:
                seen.add(mod)
                out.append(dict(module=mod, zone=n.name, start=start, rail=rail,
                                **{"with": [fire.group(1).lower()] if fire else []},
                                wheels=[dict(model=w, at=axles[i]) for i, w in enumerate(wheel_models) if i < len(axles)]))
    return out


def ropes(game, archive):
    """Wires the game draws itself (a .plat with DoWeDrawRope 1: Ghost Town's gondola cage hangs on one): its two ends,
    sag, segment count, radius and texture repeat. Not geometry in the level -- the editor drew no rope (2026-12-13)."""
    out = []
    for fn in _find(game, archive, ".plat"):
        txt = _text(game, archive, fn)
        if not txt or not re.search(r"DoWeDrawRope\s+1", txt):
            continue
        def vec(key):
            m = re.search(key + r"\s+(-?[\d.]+)\s+(-?[\d.]+)\s+(-?[\d.]+)", txt)
            return [float(m.group(i)) for i in (1, 2, 3)] if m else None
        def num(key, d):
            m = re.search(key + r"\s+(-?[\d.]+)", txt)
            return float(m.group(1)) if m else d
        a, b = vec("PointA"), vec("PointB")
        if not a or not b:
            continue
        out.append(dict(file=fn, a=a, b=b, sag=num("SagScale", 0.2), lines=int(num("NumLines", 10)),
                        radius=num("WireRadius", 0.03), rep=num("TexRepScale", 1.0)))
    return out


_PTX_KEYS = ("TextureName", "PositionVar", "RadiusBirth", "RadiusDeathPercent", "Life", "LifeVar", "Velocity",
             "VelocityVar", "VelocityDamping", "Gravity", "NumTextureTilesX", "NumTextureTilesY", "StartTextureTile",
             "EndTextureTile", "ColorBirth", "ColorDeath", "Rate", "BlendSet", "NumInitialParticles")


def _line_points(n):
    """A line node's vertices in world space: [[x, y, z], ...] (verts is a list of [x, y, z] Num triples, or flat)."""
    raw = getattr(n, "verts", None) or getattr(n, "points", None) or []
    val = lambda x: float(getattr(x, "value", x))
    if raw and isinstance(raw[0], (list, tuple)):
        pts = [[val(c) for c in v[:3]] for v in raw]
    else:
        f = [val(x) for x in raw]
        pts = [f[i:i + 3] for i in range(0, len(f) - 2, 3)]
    base = [val(x) for x in (n.pos or [0, 0, 0])][:3] or [0, 0, 0]
    return [[p[0] + base[0], p[1] + base[1], p[2] + base[2]] for p in pts if len(p) == 3]


def particles(game, archive, level):
    """The level's particle lines played as the game does (line_ptx_line_<name> plays <name>.ptx along the line):
    texture, tiles, life, velocity, gravity, colours, sizes, rate, and the line's points. Sheriff at night's torches
    were drawn as purple boxes (2026-12-13)."""
    if level is None:
        return []
    have = {n.lower(): n for n in _find(game, archive, ".ptx")}
    out = []
    for n in level.nodes:
        if n.kind != "line":
            continue
        m = re.match(r"line_ptx_line_(\w+)$", n.name, re.I)
        if not m:
            continue
        fn = have.get(m.group(1).lower() + ".ptx")
        txt = _text(game, archive, fn) if fn else None
        if not txt:
            continue
        prm = {}
        for k in _PTX_KEYS:
            mm = re.search(r"^\s*" + k + r"\s+([^\r\n]+)", txt, re.M)
            if not mm:
                continue
            vals = mm.group(1).split()
            if k == "TextureName":
                prm[k] = vals[0]
            else:
                try:
                    nums = [float(v) for v in vals]
                except ValueError:
                    continue
                prm[k] = nums if len(nums) > 1 else nums[0]
        world = _line_points(n)
        if world:
            out.append(dict(name=n.name, file=fn, points=world, **{"params": prm}))
    return out


def everything(game, archive, level=None):
    """One call for the whole per-level picture, for /api/level_events."""
    out = dict(
        transitions=transitions(game, archive),
        cameras=cameras(game, archive),
        glows=glows(game, archive),
        sun=sun(game, archive),
        flags=flags(game, archive),
        spawn_groups=spawn_points(game, archive),
        consist=consist(game, archive),
        tiles=tiles(game, archive),
        tile_attached=tile_attachments(game, archive),
        train_cars=train_cars(game, archive),
        track=track(game, archive),
        speed=train_speed(game, archive),
        frames=(frames(game, archive, level) if level is not None else []),
        ropes=ropes(game, archive),
        particles=(particles(game, archive, level) if level is not None else []),
        # models the game draws for a zone in place of the zone's own chunk (a placeholder): the gatling gun
        stand_ins=([dict(match="^zone_gun", file=f) for f in _find(game, archive, "gat_lod_01.mod")][:1]),
        derived=True,
    )
    out["notes"] = [
        "Flags have no coordinates. Nothing on this disc binds a flag name to "
        "a position, so they are listed, never placed.",
        "Camera shots are positioned, but what makes one fire is a flag, so "
        "the tool shows the shot and not the trigger.",
        "Train and tile layout is DERIVED from the .til order times each "
        "module's own rail length. It is not stated anywhere on the disc.",
    ]
    return out
