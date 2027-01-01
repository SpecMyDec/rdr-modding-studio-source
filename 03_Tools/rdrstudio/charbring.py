"""Any character for a level's enemies: its files brought into the level's archive (2026-12-17).

The user: "for the .enm in Logic > Missions, you currently can only select enemies already in the level. Make it so
any character is available to select. When adding a new character, all of their files need to be added to the .dat
file for that level, so make sure it automatically does this too."

The game reads a character from the level's own archive (cast.py: the disc never relies on a lookup escaping its
archive). What one is made of, measured on SWAT.DAT (which has every character):
    <code>.cr .dam .hot .msd .rep .skel .sphs .swt (.ars .acc .tail)   the creature
    <code>_lods.rsc / .rnt, <code>_nolods.rnt, <code>_lod_NN.mod        its model (the Xbox's .xrsc .. by the same names)
    <code>_*.anim .gait .animsnd, <code>_jaw.rep                        its own moves
    <render>NN.tex                                                       its skins
the .cr's FileNameRender / FileNameSkel (another's model or skeleton, when borrowed) the same way, and its animation
set (FileNameAnim) when it is not Red's ("red", in every level): the dog's is the wolf's ("wlf_*"). A character's
behaviour scripts (<code>.tbl, <code>_*.stateb / .actb) are a level's, not the character's: not brought.

On the PS2 an animal brings its own sound bank (realtime.ANIMAL_BANKS): into a level that never loads it, the main
menu could not load after the level (Sheriff 1870 with a dog, 2026-12-17) -- refused there.
"""
from __future__ import annotations

import re

from . import cast as cast_mod
from .doorwork import _names, _put

SCRIPTS = (".tbl", ".stateb", ".actb", ".csv", ".txt")
SHARED_ANIM = ("red",)


class BringError(ValueError):
    pass


def _source(s):
    """The game the files come from: the current side's (PS2 working disc, or the Xbox game) SWAT.DAT."""
    g = s.game if s.game is not None else s.disc
    return g, "SWAT.DAT"


def game_characters(s):
    """[code] of every character the game has (a .cr in SWAT.DAT)."""
    g, arc = _source(s)
    return sorted({e.name[:-3].lower() for e in g.archive(arc) if e.name.lower().endswith(".cr")})


def files_of(s, code, level_names=()):
    """The file names a character is made of, as SWAT.DAT has them."""
    g, arc = _source(s)
    code = code.lower()
    names = {e.name.lower(): e.name for e in g.archive(arc)}
    if code + ".cr" not in names:
        raise BringError("The game has no character %s." % code)
    info = cast_mod.read_creature(g.archive(arc).read(names[code + ".cr"]))
    render = (info.get("render") or code).lower()
    skel = (info.get("skel") or code).lower()
    anim = (info.get("anim") or "").lower()
    have = {n.lower() for n in level_names}
    out = []

    def take(low):
        if low in names and names[low] not in out:
            out.append(names[low])

    for stem in {code, render}:
        for low in names:
            if (low.startswith(stem + ".") or low.startswith(stem + "_")) and not low.endswith(SCRIPTS):
                take(low)
            elif re.fullmatch(re.escape(stem) + r"\d\d\.\w+", low):
                take(low)
    take(skel + ".skel")
    if anim and anim not in SHARED_ANIM and not any(n.startswith(anim + "_") for n in have):
        for low in names:
            if low.startswith(anim + "_") and low.rsplit(".", 1)[-1] in ("anim", "gait", "animsnd"):
                take(low)
    return out


DEFAULT_WEAPONS = 9                          # a character without an .ars: the longest WeaponList one of those has


def weapon_count(s, archive, code):
    """How many weapons the character knows (its .ars' NumTypes: the level's, else SWAT.DAT's): the most a WeaponList
    of an enemy of that kind may hold."""
    want = str(code or "").lower() + ".ars"
    g, arc = _source(s)
    for a in (archive, arc):
        try:
            real = {e.name.lower(): e.name for e in g.archive(a)}.get(want)
            m = real and re.search(rb"NumTypes\s+(\d+)", g.archive(a).read(real))
        except Exception:                                   # noqa: BLE001
            continue
        if m:
            return int(m.group(1))
    return DEFAULT_WEAPONS


def _data(g, arc, name):
    """A character's file as a level takes it: a stand without its .gait is the usual one (own04, the general store's
    man, stands on own04_brim_idl_01, which has none: the game stopped loading the level; he is only ever drawn on
    another in the shipped game -- the only one of its 181 characters so, 2026-12-19)."""
    data = g.archive(arc).read(name)
    if not name.lower().endswith(".rep"):
        return data
    have = {e.name.lower() for e in g.archive(arc)}

    def stand(m):
        return m.group(0) if m.group(2).decode("latin-1").lower() + ".gait" in have else m.group(1) + b"red_lft_stn"
    return re.sub(rb"(?mi)^(_lft_st(?:n|2)[ \t]+)(\S+)", stand, data)


def missing(s, archive, code):
    """[(name, bytes)] of a character's files the level's archive does not have yet."""
    g, arc = _source(s)
    have = _names(s, archive)
    out = []
    for n in files_of(s, code, have.keys()):
        if n.lower() not in have:
            out.append((n, len(_data(g, arc, n))))
    return out


def ps2_refusal(s, archive, code):
    """Why the character cannot go into this level on the PS2, or None."""
    from . import realtime as R
    try:
        xbox = s._xbox_side()
    except Exception:                                       # noqa: BLE001
        xbox = False
    if xbox or code.lower() not in R.ANIMAL_BANKS:
        return None
    if code.lower() in R.unheard(n for n in _names(s, archive)):
        return ("On the PS2 %s brings its own sounds (bank %d), which this level never loads: after the level the main "
                "menu could not load (it waits for ever). Pick a level that has that animal already, or another "
                "character." % (code, R.ANIMAL_BANKS[code.lower()]))
    return None


def bring(s, archive, code, label="", group=None):
    """Copy a character's missing files into the level's archive -> [names brought]."""
    why = ps2_refusal(s, archive, code)
    if why:
        raise BringError(why)
    g, arc = _source(s)
    done = []
    for n, _size in missing(s, archive, code):
        _put(s, archive, n, _data(g, arc, n), label or "%s brought into %s" % (code, archive), group)
        done.append(n)
    return done


def palette_entry(s, code):
    """A cast.characters-style row for a character from another level (validation; the pickers)."""
    g, arc = _source(s)
    try:
        info = cast_mod.read_creature(g.archive(arc).read(code + ".cr"))
    except Exception:                                       # noqa: BLE001
        info = {}
    render = (info.get("render") or code)
    return dict(id=code, file=code + ".cr", label=code, render=render, skel=info.get("skel") or code,
                anim=info.get("anim"), has_model=True, has_skel=True, borrowed=render.lower() != code.lower(),
                used=0, elsewhere=True, rung="measured")
