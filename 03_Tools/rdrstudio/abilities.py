"""Abilities (2026-12-23, the user: "an spmove editor ... its own tab next to Weapons & Creatures and Logic, named
"Abilities". I want the ability to edit existing abilities and add new ones").

What an ability is in the game (read from the files, 2026-12-23):
  * the KIND of move is the game's code: a character's .swt names it -- NormalSpecialMove / MeleeSpecialMove
    spmove_lockblast, spmove_tackle ... (the 40 names the executable knows, both consoles);
  * its NUMBERS are the character's own, in the same .swt: the tackle's STTime / STSpeed, the thrown knives'
    EKnifeSpeed / EKnifeDamage, the fire barrier's FireBarrierRadius / Duration, the cannon's CannonDamage ... (one
    character's tackle can be faster than another's);
  * the timed upgrades (spmove_timeupgrade_cr_*: Pistol Ignite, Burning Rage ...) have their own small files,
    cr_<name>_<level>.arfx: how long they last (DurationTime, seconds), how many shots (DurationShots) and the HUD's
    glow colour.
A NEW ability is one of the game's kinds with numbers of the user's own, under a name of theirs, given to the
characters they pick (their .swt's move and numbers written): data_editor/abilities.json keeps them.
Both consoles: the .swt / .arfx files are text, the Xbox build merges them over the Xbox's own.
"""
from __future__ import annotations

import json
import os
import re

# the game's kinds: (name, label, what it does, the .swt fields that belong to it -- names or "Prefix*")
KINDS = [
    ("spmove_none", "None", "No special move.", []),
    ("spmove_deadeye", "Dead Eye", "Time slows; mark targets and fire at them all.", []),
    ("spmove_lockblast", "Lock Blast", "Lock on to several targets and fire at each.", []),
    ("spmove_ricochet", "Ricochet", "Shots bounce off to other targets.", ["RicochetLockTime"]),
    ("spmove_countershoot", "Counter Shoot", "Shoot back at whoever fires.", ["NumCounterShots"]),
    ("spmove_dynamitebarrier", "Dynamite Barrier", "A wall of dynamite thrown in front.",
     ["BarrierDelay", "BarrierRange", "DynVanishPhase", "BarrierHolToHanPhase"]),
    ("spmove_firebarrier", "Fire Barrier", "A wall of fire thrown in front.", ["FireBarrier*", "MolVanishPhase"]),
    ("spmove_ringoffire", "Ring of Fire", "A ring of fire around the character.", ["RingOfFire*"]),
    ("spmove_ghosteffect", "Ghost", "Ghostly dash that burns what it passes.",
     ["Ghost*", "HorseGhostSpeed", "ManGhostSpeed", "BoostTime", "FireTime", "FireDamage", "FireRadius"]),
    ("spmove_armor", "Armor", "Super armour: soaks hits.", ["SAPoints", "SADamage"]),
    ("spmove_tackle", "Super Tackle", "A charging tackle that knocks people down.",
     ["ST*", "SuperTackleDamage", "SuperTacklePushMagnitude", "TackleDuration", "TackleDelay"]),
    ("spmove_glide", "Glide", "Glides through the air.", []),
    ("spmove_glideattack", "Glide Attack", "Glides in and strikes.", []),
    ("spmove_crazyhorse", "Crazy Horse", "A wild run on horseback.", []),
    ("spmove_grab", "Grab", "Grabs and throws the target.", ["GrabRadius", "GrabTime"]),
    ("spmove_crazyshoot", "Crazy Shoot", "Spins and fires all around.", ["CShoot*"]),
    ("spmove_gunsmoke", "Gun Smoke", "A cloud of smoke to hide in.", ["GunSmokeRadius"]),
    ("spmove_firebreath", "Fire Breath", "Breathes fire.", []),
    ("spmove_poisonbreath", "Poison Breath", "Breathes poison; slows who it touches.", ["PoisonRunSpeed"]),
    ("spmove_cannon", "Cannon", "Fires a cannon ball that homes in.", ["Cannon*"]),
    ("spmove_rocktoss", "Rock Toss", "Throws a boulder.", ["Rock*"]),
    ("spmove_whip", "Whip", "A whip lash.", []),
    ("spmove_lasso", "Lasso", "Ropes the target.", []),
    ("spmove_firearrow", "Fire Arrow", "A burning arrow.", []),
    ("spmove_poisonarrow", "Poison Arrow", "A poisoned arrow.", []),
    ("spmove_flarerifle", "Flare Rifle", "Fires a flare.", []),
    ("spmove_explosiveround", "Explosive Round", "A shot that blows up.", []),
    ("spmove_clawattack", "Claw Attack", "Left, right, then both claws.", ["Claw*"]),
    ("spmove_clawthrow", "Claw Throw", "Grabs with claws and throws.", []),
    ("spmove_8knives", "Eight Knives", "Throws a fan of knives (and cards) that home in.", ["EKnife*", "ECard*"]),
    ("spmove_bucketdodge", "Bucket Dodge", "Ducks under a bucket.", ["Bkt*"]),
    ("spmove_crouchshoot", "Crouch Shoot", "Drops low and fires.", []),
    ("spmove_rollshoot", "Roll Shoot", "Rolls and fires from the ground.", ["RShoot*"]),
    ("spmove_setcharge", "Set Charge", "Plants an explosive charge.", ["Charge*"]),
    ("spmove_coffingun", "Coffin Gun", "The coffin's gatling gun.", ["NumCoffinShots", "CoffinIdleTime"]),
    ("spmove_coffinswing", "Coffin Swing", "Swings the coffin round.", ["CoffinSwing*"]),
    ("spmove_dropprojectile", "Drop Projectile", "Drops something behind.", ["ProjectileDropPhase"]),
    ("spmove_molotovlong", "Long Molotov", "A long Molotov throw.", ["MolVanishPhase"]),
    ("spmove_duel", "Duel", "Starts a duel.", []),
]
# settings every move shares (the trail behind a special shot, ...): shown with each kind
SHARED = ["Color1", "Color2", "Converge", "MinAlpha", "TrailTimeFrame*", "RF*", "DRadius", "DTime", "DSpeed",
          "DInvTime"]
KIND_IDS = [k[0] for k in KINDS]
FIELD_LABELS = {
    "STTime": "tackle time (s)", "STSpeed": "tackle speed", "STAcceleration": "tackle acceleration",
    "STStopTime": "stop time (s)", "STDustDelay": "dust delay", "STCamShakeTime": "camera shake (s)",
    "STFriendDmgScl": "damage to friends ×", "SuperTackleDamage": "damage", "SuperTacklePushMagnitude": "push",
    "EKnifeSpeed": "knife speed", "EKnifeDamage": "knife damage", "EKnifeReleasePhase": "knife release",
    "EKnifeHomingTimer": "knife homing time", "EKnifeHomingAngle": "knife homing angle", "ECardSpeed": "card speed",
    "ECardDamage": "card damage", "FireBarrierDuration": "lasts (s)", "FireBarrierRadius": "radius (m)",
    "FireBarrierRange": "range (m)", "RingOfFireRadius": "radius (m)", "RingOfFireDuration": "lasts (s)",
    "CannonDamage": "damage", "CannonBlastRadius": "blast radius (m)", "RockDamage": "damage",
    "RockMaxRange": "range (m)", "CShootDamage": "damage", "CShootRadius": "radius (m)", "CShootDuration": "lasts (s)",
    "CoffinSwingDamage": "damage", "ClawAttackDamage": "damage", "GhostTime": "lasts (s)", "FireDamage": "fire damage",
    "GunSmokeRadius": "smoke radius (m)", "NumCounterShots": "shots back", "NumCoffinShots": "shots",
    "RShootMaxRolls": "rolls", "SAPoints": "armour points", "SADamage": "damage", "RicochetLockTime": "lock time (s)",
}
_LINE = re.compile(r'(?m)^\t(\w[\w.]*)[ \t]+(.+?)[ \t]*\r?$')


def _match(field, pats):
    return any(field == p or (p.endswith("*") and field.startswith(p[:-1])) for p in pats)


def kind_fields(kind, have):
    """The .swt fields of `kind` among the names `have` (a character's), in file order."""
    pats = next((k[3] for k in KINDS if k[0] == kind), [])
    return [f for f in have if _match(f, pats)]


def _de(s):
    from .studio import _data_editor_for
    de = _data_editor_for(s)
    if de is None:
        raise ValueError("the Data Editor folder is not set up")
    return de


def _read(s, name):
    from . import doorwork as DW
    try:
        return DW._read(s, "SWAT.DAT", name)
    except Exception:                                           # noqa: BLE001
        return None


def _swt_names(s):
    try:
        return sorted(e.name.lower() for e in s.game.archive("SWAT.DAT") if e.name.lower().endswith(".swt")
                      and not e.name.startswith("_"))
    except Exception:                                           # noqa: BLE001
        return []


def _arfx_names(s):
    try:
        return sorted(e.name.lower() for e in s.game.archive("SWAT.DAT")
                      if e.name.lower().startswith("cr_") and e.name.lower().endswith(".arfx"))
    except Exception:                                           # noqa: BLE001
        return []


def _parse_swt(data):
    t = data.decode("latin-1")
    return {k: v for k, v in _LINE.findall(t)}


def characters(s):
    """[{code, file, name, normal, melee, fields: {field: value} (the ability ones)}] every character with a .swt."""
    out = []
    pats = [p for k in KINDS for p in k[3]] + SHARED
    for f in _swt_names(s):
        data = _read(s, f)
        if not data or b"SwatCreatureType" not in data[:200]:
            continue
        fl = _parse_swt(data)
        out.append(dict(code=f[:-4], file=f, name=fl.get("DefaultName", "").strip('"') or f[:-4],
                        normal=fl.get("NormalSpecialMove", ""), melee=fl.get("MeleeSpecialMove", ""),
                        fields={k: v for k, v in fl.items() if _match(k, pats)}))
    return out


def timed(s):
    """[{file, name, level, fields: {DurationTime, DurationShots, NewHudGlowColor, HudGlowMode}}] the timed upgrades."""
    out = []
    for f in _arfx_names(s):
        data = _read(s, f)
        if not data:
            continue
        m = re.match(r"cr_(.+)_(-?\d+)\.arfx$", f)
        fl = {k: v.strip() for k, v in re.findall(r"(?m)^\s+(\w+)[ \t]+(.+?)[ \t]*\r?$", data.decode("latin-1"))}
        out.append(dict(file=f, name=m.group(1) if m else f[:-5], level=int(m.group(2)) if m else 0, fields=fl))
    return out


def _path(de):
    return os.path.join(de.home, "abilities.json")


def load_own(de):
    try:
        with open(_path(de), encoding="utf-8") as fh:
            d = json.load(fh)
        return d if isinstance(d, list) else []
    except (OSError, ValueError):
        return []


def _clean_use(u):
    """What a new ability does when used, on top of its move (2026-12-23, the user: "I want the option of making brand
    new abilities"): a timed upgrade started, health back, faster running for a while, money (Survival). Xbox."""
    u = u if isinstance(u, dict) else {}

    def num(k, lo, hi, dv):
        try:
            return max(lo, min(hi, float(u.get(k, dv))))
        except (TypeError, ValueError):
            return dv
    up = str(u.get("upgrade") or "")
    return dict(upgrade=up if re.fullmatch(r"spmove_timeupgrade_[\w\-]+", up) else "",
                heal=num("heal", 0, 1000, 0), speed=num("speed", 0.2, 5, 1), secs=num("secs", 0, 120, 0),
                money=int(num("money", -100000, 100000, 0)))


def _use_on(u):
    return bool(u and (u.get("upgrade") or u.get("heal") or u.get("money")
                       or (abs(u.get("speed", 1) - 1) > 0.01 and u.get("secs"))))


def save_own(de, items):
    clean = []
    for a in items or []:
        if not isinstance(a, dict) or not (a.get("base") in KIND_IDS or str(a.get("base")).startswith("spmove_timeupgrade_cr_")):
            continue
        clean.append(dict(name=str(a.get("name") or "New ability")[:40], base=a["base"],
                          slot="melee" if a.get("slot") == "melee" else "normal",
                          values={str(k): str(v) for k, v in (a.get("values") or {}).items()
                                  if re.fullmatch(r"\w[\w.]*", str(k)) and str(v).strip()},
                          chars=[str(c).lower() for c in a.get("chars") or [] if re.fullmatch(r"[\w\-]+", str(c))],
                          use=_clean_use(a.get("use"))))
    tmp = _path(de) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(clean, fh, indent=1)
    os.replace(tmp, _path(de))
    return clean


def _set_swt(text, changes):
    """The .swt text with each field's value replaced (a field the file lacks is added before the closing brace)."""
    for k, v in changes.items():
        v = str(v).strip()
        if not v or "\n" in v:
            raise ValueError("%s: give a value" % k)
        new, n = re.subn(r"(?m)^(\t%s[ \t]+).+?([ \t]*\r?)$" % re.escape(k), lambda m, v=v: m.group(1) + v + m.group(2),
                         text, count=1)
        if not n:
            nl = "\r\n" if "\r\n" in text else "\n"
            i = text.rstrip().rfind("}")
            new = text[:i] + "\t%s  %s%s" % (k, v, nl) + text[i:]
        text = new
    return text


def _every(s, filename, setter, changes):
    """A file changed in EVERY copy on the disc (SWAT.DAT and each level's: the level's copy is the one the game
    reads -- a .swt, data.plyr, an .arfx), one undo step; a copy that outgrows its slot moves to free room."""
    r = s.edit_creature(filename, changes, everywhere=True, setter=setter, kind="abilities", grow=True)
    if r.get("failed") and not r.get("applied"):
        raise ValueError("%s: %s" % (filename, r["failed"][0].get("error")))
    return bool(r.get("applied"))


def _text_setter(fn):
    return lambda data, changes: fn(data.decode("latin-1"), changes).encode("latin-1")


def write_swt(s, code, changes, label=None):
    name = "%s.swt" % code.lower()
    if not _read(s, name):
        raise ValueError("%s is not in swat.dat" % name)
    return _every(s, name, _text_setter(_set_swt), {k: str(v).strip() for k, v in changes.items()})


def _set_arfx(text, changes):
    new = text
    for k, v in changes.items():
        if not re.fullmatch(r"\w+", k):
            continue
        v = str(v).strip()
        new2, n = re.subn(r"(?m)^(\s+%s[ \t]+).+?([ \t]*\r?)$" % re.escape(k),
                          lambda m, v=v: m.group(1) + v + " " + m.group(2).lstrip(" \t"), new, count=1)
        if not n:
            nl = "\r\n" if "\r\n" in new else "\n"
            i = new.rstrip().rfind("}")
            new2 = new[:i] + "  %s %s %s" % (k, v, nl) + new[i:]
        new = new2
    return new


def write_arfx(s, file, changes, label=None):
    if not _read(s, file):
        raise ValueError("%s is not in swat.dat" % file)
    return _every(s, file, _text_setter(_set_arfx), {k: str(v) for k, v in changes.items()})


# ---- the abilities' own rules (2026-12-23, the user: "I want to actually change the functionality of the abilities"):
# data.plyr, the player's settings -- one file for every character (in SWAT.DAT and every level)
PLYR = "data.plyr"
PLYR_GROUPS = [
    ("deadeye", "Dead Eye (bullet time)", [
        ("BulletTimeLength", "how long it lasts (s)"), ("BulletTimeRate", "game speed while on (0.2 = a fifth)"),
        ("BulletTimeLockDelay", "time between marks (s)"), ("BulletTimeResultRate", "game speed while the marks are shot"),
        ("BulletTimeResultLength", "slow motion of the shots (s)"), ("BulletTimeCameraSpeedup", "camera speed-up"),
        ("BulletTimeSecondsPerTank", "seconds of Dead Eye one meter tank holds"),
        ("BulletTimeDistortScale", "screen warp"), ("BulletTimeDistortDarken", "screen darkening")]),
    ("locks", "Locks and targeting (Lock Blast, Dead Eye marks)", [
        ("LockLifetime", "a lock lasts (s)"), ("LockSameTargetDelay", "before the same target can be locked again (s)"),
        ("TargetTimer", "target kept (s)"), ("InitialLockRange", "first lock's range"),
        ("SweepTargetDelay", "Sweep Target: wait before it can be used again (s)"),
        ("AutoMultiSystem.NormalTuning.SubtargetDelay", "between automatic follow-up targets (s)"),
        ("AutoMultiSystem.NormalTuning.FirstSubtargetDelay", "before the first follow-up target (s)"),
        ("AutoMultiSystem.FastTuning.SubtargetDelay", "fast: between follow-up targets (s)")]),
    ("ricochet", "Ricochet: its stick combo", [
        ("ComboBuffer.Ricochet.MaxTime", "time to enter the combo (s)"),
        ("ComboBuffer.Ricochet.Var0.Symbol0", "combo 1: 1st direction (0-7)"),
        ("ComboBuffer.Ricochet.Var0.Symbol1", "combo 1: 2nd direction"), ("ComboBuffer.Ricochet.Var0.Symbol2", "combo 1: 3rd direction"),
        ("ComboBuffer.Ricochet.Var1.Symbol0", "combo 2: 1st direction"), ("ComboBuffer.Ricochet.Var1.Symbol1", "combo 2: 2nd direction"),
        ("ComboBuffer.Ricochet.Var1.Symbol2", "combo 2: 3rd direction")]),
    ("crazyshoot", "Crazy Shoot: its stick combo", [
        ("ComboBuffer.CrazyShoot.MaxTime", "time to enter the combo (s)"),
        ("ComboBuffer.CrazyShoot.Var0.Symbol0", "combo 1: 1st direction (0-7)"),
        ("ComboBuffer.CrazyShoot.Var0.Symbol1", "combo 1: 2nd direction"), ("ComboBuffer.CrazyShoot.Var0.Symbol2", "combo 1: 3rd direction")]),
    ("sweep", "Sweep Target", [
        ("ComboBuffer.SweepTarget.MaxTime", "time to sweep (s)"),
        ("ComboBuffer.SweepTarget.CircleEighths", "how much of a circle to sweep (eighths)")]),
    ("upgrade", "Timed upgrades (all)", [("UpgradeSpecialMoveDuration", "an upgrade's special move lasts (s)")]),
    ("other", "Other", [("AllSpecialsUseButton", "every special on the special button (1) or its own (0)"),
                        ("JumpAndFireSpecialTime", "jump-and-fire window (s)"), ("NumPoisonShakes", "shakes to throw off poison"),
                        ("ComboBuffer.StickThreshold", "stick push that counts for a combo")]),
]
KIND_RULES = {"spmove_deadeye": ["deadeye", "locks"], "spmove_lockblast": ["locks", "deadeye"],
              "spmove_ricochet": ["ricochet"], "spmove_crazyshoot": ["crazyshoot"], "spmove_timeupgrade": ["upgrade"]}


def plyr_values(text):
    """{dotted path: value} of data.plyr (blocks nested: ComboBuffer.Ricochet.MaxTime; the outer PlayerData left out)."""
    out, stack = {}, []
    for line in text.splitlines():
        t = line.strip()
        if t.endswith("{"):
            stack.append(t[:-1].strip())
        elif t == "}":
            if stack:
                stack.pop()
        elif t and stack and not t.startswith("type:"):
            parts = t.split(None, 1)
            if len(parts) == 2:
                out[".".join(stack[1:] + [parts[0]])] = parts[1].strip()
    return out


def plyr_set(text, changes):
    lines = text.split("\n")
    stack = []
    left = dict(changes)
    for i, line in enumerate(lines):
        t = line.strip()
        if t.endswith("{"):
            stack.append(t[:-1].strip())
        elif t == "}":
            if stack:
                stack.pop()
        elif t and stack:
            parts = t.split(None, 1)
            if len(parts) == 2:
                key = ".".join(stack[1:] + [parts[0]])
                if key in left:
                    v = str(left.pop(key)).strip()
                    if not v or "\n" in v:
                        raise ValueError("%s: give a value" % key)
                    lead = line[:len(line) - len(line.lstrip())]
                    cr = "\r" if line.endswith("\r") else ""
                    lines[i] = "%s%s %s %s" % (lead, parts[0], v, cr)
    if left:
        raise ValueError("not in data.plyr: %s" % ", ".join(left))
    return "\n".join(lines)


# what the game's code decides (the recomp's hooks; Xbox): Lock Blast's most marks
def _code_path(de):
    return os.path.join(de.home, "abilities_code.json")


def code_settings(de):
    try:
        with open(_code_path(de), encoding="utf-8") as fh:
            d = json.load(fh)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def xbox_lines(de):
    """The rdrstudio_hooks.cfg lines (hookmods.write_xbox): "lockmax <n>", and each new ability's "ability <character>
    <timed upgrade|-> <heal> <speed x> <seconds> <money>" for every character it was given to."""
    cs = code_settings(de)
    n = int(cs.get("lockmax") or 0)
    out = ["lockmax %d" % n] if 0 < n <= 12 else []
    r = cs.get("rico") or {}
    if isinstance(r, dict) and any(r.get(k) not in (None, "") for k in ("chance", "count", "range", "speed")):
        def _n(k, dv, lo, hi):
            try:
                return max(lo, min(hi, float(r.get(k))))
            except (TypeError, ValueError):
                return dv
        out.append("rico %d %d %g %g" % (int(_n("chance", 100, 0, 100)), int(_n("count", 2, 0, 12)), _n("range", 12, 1, 200),
                                         _n("speed", 0, 0, 4000)))
    try:
        own = json.load(open(_path(de), encoding="utf-8"))
    except (OSError, ValueError):
        own = []
    for a in own if isinstance(own, list) else []:
        u = _clean_use(a.get("use"))
        if not _use_on(u):
            continue
        for c in a.get("chars") or []:
            out.append("ability %s %s %g %g %g %d" % (str(c).lower(), u["upgrade"] or "-", u["heal"], u["speed"], u["secs"],
                                                       u["money"]))
    return out


def upgrades_used(de):
    """The timed upgrades the Abilities tab's rows give (their "use" upgrade names), for the PS2 table's names."""
    try:
        own = json.load(open(_path(de), encoding="utf-8"))
    except (OSError, ValueError):
        own = []
    out = []
    for a in own if isinstance(own, list) else []:
        u = _clean_use(a.get("use"))
        if _use_on(u) and u.get("upgrade"):
            out.append(u["upgrade"])
    return out


def ps2_table(de):
    """The PS2 Survival code's Config tail (ps2code/survival/survival.h): nabil, abil[16] {code[8], upgrade, pad[3], heal,
    speed, secs (floats), money}, lockmax -- 456 bytes. The upgrade is a number in its special moves' names
    (survival.PS2_SPECIALS + 1; 0 none -- one not in that list is left out on the PS2)."""
    import struct
    from . import survival as _sv
    rows = []
    try:
        own = json.load(open(_path(de), encoding="utf-8"))
    except (OSError, ValueError):
        own = []
    for a in own if isinstance(own, list) else []:
        u = _clean_use(a.get("use"))
        if not _use_on(u):
            continue
        up = u["upgrade"] or ""
        ui = _sv.PS2_SPECIALS.index(up) + 1 if up in _sv.PS2_SPECIALS else 0
        for c in a.get("chars") or []:
            code = str(c).lower().encode("latin-1", "replace")[:8]
            rows.append(code + bytes(8 - len(code)) + struct.pack("<B3xfffi", ui, float(u["heal"]), float(u["speed"]),
                                                                  float(u["secs"]), int(u["money"])))
    rows = rows[:16]
    n = int(code_settings(de).get("lockmax") or 0)
    return (struct.pack("<I", len(rows)) + b"".join(rows) + bytes(28 * (16 - len(rows)))
            + struct.pack("<I", n if 0 < n <= 12 else 0))


def ps2_wanted(de):
    """The PS2 Survival code carries the abilities: wanted when one of the user's own does something when used, or Lock
    Blast's most marks is set."""
    n = int(code_settings(de).get("lockmax") or 0)
    return bool(0 < n <= 12) or any(_use_on(_clean_use(a.get("use"))) for a in load_own(de))


def post_ab_code_set(handler, s, body):
    de = _de(s)
    d = code_settings(de)
    if "lockmax" in body:
        try:
            n = int(body.get("lockmax") or 0)
        except (TypeError, ValueError):
            n = 0
        d["lockmax"] = max(0, min(12, n))
    if isinstance(body.get("rico"), dict):   # Ricochet always on: chance %, bounces, range, bullet speed (2026-12-25)
        r = dict(d.get("rico") or {})
        for k, v in body["rico"].items():
            if k not in ("chance", "count", "range", "speed"):
                continue
            if v in (None, ""):
                r.pop(k, None)
                continue
            try:
                r[k] = float(v)
            except (TypeError, ValueError):
                raise ValueError("%s: a number" % k)
        d["rico"] = r
    with open(_code_path(de), "w", encoding="utf-8") as fh:
        json.dump(d, fh)
    try:                                                        # the Xbox game reads it at once (its next lock)
        from .hookmods import write_xbox
        write_xbox(de)
    except Exception:                                           # noqa: BLE001
        pass
    return dict(ok=True, code=d)


def rules(s):
    data = _read(s, PLYR)
    vals = plyr_values(data.decode("latin-1")) if data else {}
    return [dict(id=g, label=lab, fields=[dict(key=k, label=fl, value=vals.get(k)) for k, fl in fs if k in vals])
            for g, lab, fs in PLYR_GROUPS]


def apply_own(s, a):
    """A new ability given to its characters: the move in its slot and its numbers in each one's .swt."""
    slot = "MeleeSpecialMove" if a.get("slot") == "melee" else "NormalSpecialMove"
    done = []
    for c in a.get("chars") or []:
        ch = dict(a.get("values") or {})
        ch[slot] = a["base"]
        if write_swt(s, c, ch, "Ability %s: %s" % (a.get("name"), c)):
            done.append(c)
    return done


# ---- routes
def post_ab_list(handler, s, body):
    de = _de(s)
    chars = characters(s)
    kinds = [dict(id=k[0], label=k[1], what=k[2], fields=k[3]) for k in KINDS]
    for f in timed(s):   # the timed upgrades as moves a character can have (spmove_timeupgrade_cr_<name>)
        mid = "spmove_timeupgrade_cr_" + f["name"]
        if not any(k["id"] == mid for k in kinds):
            kinds.append(dict(id=mid, label="Timed: " + f["name"].replace("_", " "),
                              what="A timed upgrade (its time, shots and glow: Timed upgrades).", fields=[]))
    return dict(ok=True, kinds=kinds, shared=SHARED, labels=FIELD_LABELS, characters=chars, timed=timed(s),
                own=load_own(de), rules=rules(s), kind_rules=KIND_RULES, code=code_settings(de))


def post_ab_rules_set(handler, s, body):
    """{changes: {dotted path: value}}: the abilities' own rules (data.plyr, every copy)."""
    ch = {str(k): str(v).strip() for k, v in (body.get("changes") or {}).items()
          if re.fullmatch(r"[\w.\[\]]+", str(k))}
    try:
        changed = _every(s, PLYR, _text_setter(plyr_set), ch)
    except (ValueError, KeyError) as ex:
        return dict(ok=False, error_text=str(ex))
    return dict(ok=True, changed=changed, rules=rules(s))


def post_ab_set(handler, s, body):
    """{code, changes: {field: value}}: one character's ability fields (or its NormalSpecialMove / MeleeSpecialMove)."""
    code = str(body.get("code") or "").lower()
    if not re.fullmatch(r"[\w\-]+", code):
        return dict(ok=False, error_text="no character given")
    ch = {str(k): v for k, v in (body.get("changes") or {}).items() if re.fullmatch(r"\w[\w.]*", str(k))}
    for k in ("NormalSpecialMove", "MeleeSpecialMove"):
        if k in ch and ch[k] not in KIND_IDS and not str(ch[k]).startswith("spmove_timeupgrade_cr_"):
            return dict(ok=False, error_text="%s: no such move" % ch[k])
    try:
        changed = write_swt(s, code, ch, "Abilities: %s" % code)
    except ValueError as ex:
        return dict(ok=False, error_text=str(ex))
    return dict(ok=True, changed=changed)


def post_ab_timed_set(handler, s, body):
    f = str(body.get("file") or "").lower()
    if not re.fullmatch(r"cr_[\w\-]+\.arfx", f):
        return dict(ok=False, error_text="no upgrade given")
    try:
        changed = write_arfx(s, f, body.get("changes") or {}, "Timed upgrade: %s" % f)
    except ValueError as ex:
        return dict(ok=False, error_text=str(ex))
    return dict(ok=True, changed=changed)


def post_ab_own_save(handler, s, body):
    """{own: [...], apply: index or None}: the new abilities kept; one given to its characters."""
    de = _de(s)
    items = save_own(de, body.get("own") or [])
    done = []
    i = body.get("apply")
    if isinstance(i, int) and 0 <= i < len(items):
        try:
            done = apply_own(s, items[i])
        except ValueError as ex:
            return dict(ok=False, error_text=str(ex), own=items)
    return dict(ok=True, own=items, applied=done)
