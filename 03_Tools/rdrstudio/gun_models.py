"""Weapons of a Zombies mode drawn with a model of the user's own, and a Pack-a-Punched weapon held another way (2026-12-28, the
user: "I just meant to make it able to turn a single pistol to dual wield or into a rifle. It's "Look like" should just be an
option to upload a model or use existing models"). The Xbox only.

A model of the user's own is kept with the machines' (survival.perk_models) as gun_<weapon>, the Pack-a-Punched one's as
pgun_<weapon>, and goes into SWAT.DAT as a one-bone model the way the game's shotgun01 is: held by the one-bone skeleton "ptl"
at the shotgun's / pistol's grip, its barrel toward -Z, the hand at the file's 0, 0, 0."""
import base64
import math
import re

OWN = "own"             # a weapon's "model" setting: its own uploaded one
_KIND = re.compile(r"^(p?gun)_(\w{1,40})$")
# how a gun is held and fired: swat.guns WeaponType -> its DisplayWeaponType and where it hangs, as the game's own guns of it
# (ShowStopper / ShowStoppers are one gun, 0 and 1)
HELD = {0: (0, "hip_r"), 1: (1, "hip_r"), 2: (2, "hip_r"), 3: (3, "spine_02")}
# the game's model a new one is made as big as, by how it is held
FIT = {0: "ptl_lod_01", 1: "ptl_lod_01", 2: "sawedoff", 3: "shotgun01", 5: "bucknife", 6: "dynamite", 7: "molotov"}


def is_kind(kind):
    return bool(_KIND.match(str(kind or "")))


def weapon_of(kind):
    return _KIND.match(kind).group(2)


def _guns(read):
    from . import guns
    return guns.parse(read("SWAT.DAT", "swat.guns"))


def _field(w, k):
    return (w.fields.get(k) or {}).get("value")


def stem(kind, read):
    """The model's file name: short, as the game's are (sv_g7, sv_p7: the weapon's number)."""
    m = _KIND.match(kind)
    i = next((i for i, w in enumerate(_guns(read)) if w.name.lower() == m.group(2)), None)
    if i is None:
        raise ValueError("no weapon %r" % m.group(2))
    return "sv_%s%d" % ("p" if m.group(1) == "pgun" else "g", i)


def own_type(read, weapon):
    w = next((w for w in _guns(read) if w.name.lower() == weapon), None)
    t = _field(w, "WeaponType") if w else None
    return int(t) if isinstance(t, (int, float)) else -1


def can(read, weapon):
    """Whether this weapon can have an uploaded model (not the bow: its string moves; not the gatling guns)."""
    return own_type(read, weapon) in FIT


def held(options, own):
    """The WeaponType a Pack-a-Punched weapon has: the one picked, else its own. Only the guns held in the hands change."""
    k = str((options or {}).get("kind") or "")
    return int(k) if k in ("0", "1", "2", "3") and own in HELD else own


def held_fields(w, options):
    """{field: value} for swat.guns that make the weapon `w` one of the kind picked."""
    own = _field(w, "WeaponType")
    if not isinstance(own, (int, float)) or held(options, int(own)) == int(own):
        return {}
    t = held(options, int(own))
    shown, bone = HELD[t]
    if t == 3 and _field(w, "DisplayWeaponType") == 2:          # (a shotgun in two hands stays a shotgun)
        shown = 2
    ch = {"WeaponType": t, "DisplayWeaponType": shown, "HolsterBoneName": bone}
    return {k: v for k, v in ch.items() if k in w.fields}


def look_fields(by, w, name):
    """{field: value} for swat.guns that draw the weapon `w` with the uploaded model `name` (by: {name: Weapon} the game's)."""
    ch = {"ModelName": name, "AlternateTextureName": "<none>"}
    if _field(w, "SkelData") != "ptl":
        ref = by["twelve_guage"]
        ch["SkelData"] = "ptl"
        ch.update({k: str(_field(ref, k)) for k in ("GripOffset", "GripEulers")})
    return {k: v for k, v in ch.items() if k in w.fields}


def _box(read, name):
    import numpy as np
    from . import modeladd as MA
    builder, mod = MA._lib()[:2]
    tris = builder.triangles_of(mod.read(read("SWAT.DAT", name + ".xmod") or read("SWAT.DAT", name + ".mod")))[0]
    p = np.array([c.position for t in tris for c in t.corners], float)
    return p.min(0), p.max(0)


def _points(payload):
    import numpy as np
    from . import modeladd as MA
    if payload.get("mesh"):
        return np.array(payload["mesh"].get("positions") or [], float).reshape(-1, 3)
    nat = payload.get("native") or {}
    tris = MA.from_native(nat.get("filename", "model.mod"), base64.b64decode(nat.get("data", "")))[0]
    return np.array([c.position for t in tris for c in t.corners], float).reshape(-1, 3)


def start(payload, read, fit):
    """(scale, turn, lean) a new model starts with: as long as the game's of its kind, its barrel toward -Z. The end that hangs
    lower is the grip / the stock."""
    p = _points(payload)
    if not len(p):
        raise ValueError("it has no faces")
    if not payload.get("mesh"):                                 # (one of the game's own files: its size and way round are right)
        return 1.0, 0.0, 0.0
    size = p.max(0) - p.min(0)
    turn = lean = 0.0
    ax = int(size.argmax())
    if ax == 1:                                                 # (it stands on end: laid down)
        lean = -90.0
    else:
        lo, hi = p[:, ax].min(), p[:, ax].max()
        third = (hi - lo) / 3 or 1.0
        low = p[p[:, ax] <= lo + third][:, 1].min()
        high = p[p[:, ax] >= hi - third][:, 1].min()
        ahead = 1 if low < high else -1                         # (the barrel's end: the one that does not hang)
        if abs(low - high) < 0.02 * size[ax]:
            ahead = -1
        turn = (90.0 if ahead > 0 else -90.0) if ax == 0 else (180.0 if ahead > 0 else 0.0)
    a, b = _box(read, FIT.get(fit, "ptl_lod_01"))
    want, big = float((b - a).max()), float(size.max()) or 1.0
    return (1.0 if 0.6 <= big / want <= 1.7 else round(want / big, 6)), turn, lean


def spot(read, model, lo, hi):
    """The point of a model (from lo to hi, turned and sized) that goes in the hand: where the game's model of its kind has it."""
    import numpy as np
    a, b = _box(read, FIT.get(model.get("fit"), "ptl_lod_01"))
    part = -a / np.where(b - a == 0, 1.0, b - a)
    cm = lambda k: float(model.get(k) or 0.0) / 100.0           # noqa: E731
    return lo + part * (hi - lo) - np.array([0.0, cm("up"), -cm("ahead")])


def wanted(modes):
    """{kind} the uploaded models the Zombies modes' settings use."""
    from . import survival as SV
    out = set()
    for m in modes:
        sv = m.get("survival") if m.get("base") == "survival" else None
        if not isinstance(sv, dict):
            continue
        out |= {"gun_" + n.lower() for n, e in SV.mode_weapon_extras(sv).items() if e.get("model") == OWN}
        if SV.has_pap(sv):
            w = (sv.get("pap") or {}).get("weapons")
            out |= {"pgun_" + b.lower() for b in (w if isinstance(w, dict) else {}) if SV.pap_options(sv, b).get("model") == OWN}
    return out


def files(modes, read, own, notes):
    """({file: bytes} for SWAT.DAT, {kind: model name}) of the uploaded weapon models in use; one that is gone or can't be used is
    said in notes and its weapon keeps the look it has."""
    from . import shield_models as SH
    out, names = {}, {}
    for kind in sorted(wanted(modes)):
        try:
            if kind not in own:
                raise ValueError("no model uploaded")
            out.update(SH.own_files(kind, own[kind], read))
            names[kind] = stem(kind, read)
        except Exception as ex:                                 # noqa: BLE001
            notes.append("%s: your own model was left out, it looks as it did (%s)" % (weapon_of(kind).replace("_", " "), ex))
    return out, names
