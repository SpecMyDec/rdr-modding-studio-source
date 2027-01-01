"""Weapons tab extras (2026-12-23, the user: "Upgraded fire rate works now, add this setting to the weapons tab to be able
to change per weapon settings", a "dismemberment" checkbox "for if they can dismember bodies", a "Pierce shot" checkbox
"for making the bullets able to hit multiple enemies in a shot").

None of the three is a swat.guns field: the game's code does them (the Xbox recomp's game/survival.cpp, the PS2 code's
ps2code/survival/survival.c). Kept in data_editor/weapon_extras.json as {weapon name (lower case): {rate, dismember,
pierce}}; a weapon left as it was is not in it.

  rate       the firing clip's speed while a character holds it (1 = the game's own), any mode
  dismember  its shots can take limbs off (Zombies / Survival modes with Dismemberment on); on by default
  chance     its own chance (%) of a limb off a shot (-1: the mode's Dismemberment chance)
  pierce     its shots go on through to the horde enemies behind (Zombies / Survival modes); off by default
"""
import json
import os
import struct

FILE = "weapon_extras.json"
# chance: its limb-off % (-1: the mode's); arm / leg / head (2026-12-23, the user: "the dismemberment % option for each
# limb"): each limb's own (-1: its chance; a head comes off on a headshot kill, 100 % by default)
# (2026-12-23, the user's defaults: "What I have here for % chance of dismemberment is what I want as default values" --
# arm 15, leg 5, head 50 for every weapon; the game code has the same when a weapon has no line)
DEFAULT = dict(rate=1.0, dismember=True, pierce=False, chance=-1, arm=15, leg=5, head=50,
               stun_head=-1, stun_body=-1, stun_arms=-1, stun_legs=-1, max_ammo=0)
# max_ammo (2026-12-24, the user: a "Max ammo" amount setting): the most cartridges it holds in all in a Survival /
# Zombies match (0: no limit) -- the game's code keeps it there (survival.cpp AmmoCapTick)
LIMBS = ("chance", "arm", "leg", "head")
# a hit's stun chance by body part (2026-12-24, the user: "a stun percent per body part ... that will override the flinch
# percent if used, in the pack a punch and weapons tabs"): -1 the zombie kind's flinch %; Zombies / Survival on the Xbox
STUNS = ("stun_head", "stun_body", "stun_arms", "stun_legs")
RATE_MIN, RATE_MAX = 0.25, 10.0
PS2_WEAPONS = 64          # the PS2 table's rows (swat.guns has 59 weapons)


def _path(de):
    return os.path.join(de.home, FILE)


def clean(v):
    """One weapon's extras, every key there and in range."""
    v = v if isinstance(v, dict) else {}
    out = dict(DEFAULT)
    try:
        out["rate"] = max(RATE_MIN, min(RATE_MAX, float(v.get("rate", 1.0))))
    except (TypeError, ValueError):
        out["rate"] = 1.0
    out["dismember"] = bool(v.get("dismember", True))
    out["pierce"] = bool(v.get("pierce", False))
    try:
        out["max_ammo"] = max(0, min(9999, int(float(v.get("max_ammo", 0) or 0))))
    except (TypeError, ValueError):
        out["max_ammo"] = 0
    for k in LIMBS + STUNS:
        try:
            c = v.get(k, DEFAULT[k])
            out[k] = -1 if c in (None, "") or int(float(c)) < 0 else min(100, int(float(c)))
        except (TypeError, ValueError):
            out[k] = -1
    return out


def is_default(v):
    return abs(v["rate"] - 1.0) < 1e-6 and v["dismember"] and not v["pierce"] and all(v[k] == DEFAULT[k] for k in LIMBS + STUNS) and not v.get("max_ammo")


def load(de):
    """{weapon name (lower case): extras} -- only the weapons changed."""
    try:
        with open(_path(de), encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return {}
    if not isinstance(d, dict):
        return {}
    out = {}
    for k, v in d.items():
        c = clean(v)
        if not is_default(c):
            out[str(k).lower()] = c
    return out


def get(de, name):
    return load(de).get(str(name).lower(), dict(DEFAULT))


def set_one(de, name, values):
    """A weapon's extras saved (back to the game's own: left out of the file). -> its extras."""
    d = load(de)
    c = clean(values)
    key = str(name).lower()
    if is_default(c):
        d.pop(key, None)
    else:
        d[key] = c
    tmp = _path(de) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1, sort_keys=True)
    os.replace(tmp, _path(de))
    return c


def _flags(v):
    return (0 if v["dismember"] else 1) | (2 if v["pierce"] else 0)


def _index(read):
    from . import survival as _sv
    return _sv.gun_index(read)


def xbox_lines(de, read):
    """rdrstudio_hooks.cfg lines: "wextra <swat.guns index> <rate> <flags>" (flags 1 never dismembers, 2 pierce)."""
    d = load(de)
    if not d:
        return []
    idx = _index(read)
    out = []
    for name, v in sorted(d.items()):
        if name in idx:
            out.append("wextra %d %.3f %d %d %d %d %d" % (idx[name], v["rate"], _flags(v), v["chance"], v["arm"], v["leg"],
                                                          v["head"]))
    return out


def ps2_table(de, read):
    """The PS2 code's Config tail (survival.h wx[64][4]): per swat.guns index its fire rate in tenths (0: the game's
    own), its flags, its limb-off chance + 1 (0: the mode's), a spare byte -- 256 bytes."""
    rows = [(0, 0, 0)] * PS2_WEAPONS
    d = load(de)
    if d:
        idx = _index(read)
        for name, v in d.items():
            i = idx.get(name)
            if i is not None and 0 <= i < PS2_WEAPONS:
                r10 = 0 if abs(v["rate"] - 1.0) < 1e-6 else max(1, min(255, int(round(v["rate"] * 10))))
                rows[i] = (r10, _flags(v), v["chance"] + 1 if v["chance"] >= 0 else 0)
    return b"".join(struct.pack("<BBBB", r, f, c, 0) for r, f, c in rows)


def ps2_wanted(de):
    return bool(load(de))


# ---------------------------------------------------------------- routes (routes2)
def _de(s):
    from .studio import _data_editor_for
    de = _data_editor_for(s)
    if de is None:
        raise ValueError("the Data Editor folder is not set up")
    return de


def post_weapon_extras(handler, s, body):
    de = _de(s)
    return dict(ok=True, extras=load(de), default=DEFAULT, rate_min=RATE_MIN, rate_max=RATE_MAX)


def post_weapon_extras_set(handler, s, body):
    de = _de(s)
    name = str(body.get("name") or "").strip()
    if not name:
        return dict(ok=False, error="no weapon named")
    v = set_one(de, name, body.get("extras") or {})
    try:                                                      # the Xbox game's hooks file at once (no build needed)
        from .hookmods import write_xbox
        write_xbox(de)
    except Exception:                                         # noqa: BLE001
        pass
    return dict(ok=True, name=name.lower(), extras=v)
