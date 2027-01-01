"""Who and what is in a cutscene, changed: characters and things swapped for others, people, weapons and things added with
animations of the game's, and cutscenes made from nothing.

A show is three files (pupshow.py): the .pup (its tracks and shots), the .csv (who each track is) and the .iani (every
track's values, 30 pictures a second). Everything here makes those three anew from the ones the game has and the user's
changes, kept in cutscenes.json under the show:

  cast    {track: character code}      that character plays it; bones are matched by name, so any of the game's fits
  models  {track: model name}          a weapon or thing drawn as another
  removed [track]                      not in it any more
  added   [{track, kind: "character", code, name, at: [x, y, z], turn, clips: [{clip, from, speed, loop, blend}]}
           {track, kind: "prop", model, hold: {who, hand, at, turn}} or {..., at, turn}]
  new     {level, frames, title}       a cutscene of its own: an empty one these are put in
  sound   stream of streams.dat        what is heard with it
  replaces a show or movie of the game whose place it takes there

Used by the viewer (studio.py pup_scene) and by both builds (realtime.py), so what is seen is what is built.
"""
import math
import re
import struct

import numpy as np

from . import pupshow as P

SWAT = "SWAT.DAT"
# a gun in the right hand, as the game's own shows have it (the same in hundreds of pictures): from the wrist, in its turn
GRIP = {"pistol": ((-0.026, -0.155, -0.043), ((0.99, 0.06, 0.09), (-0.1, 0.0, 0.99), (0.06, -1.0, 0.0))),
        "long": ((-0.03, -0.145, -0.132), ((0.985, 0.118, 0.123), (-0.16, 0.887, 0.433), (-0.058, -0.446, 0.893)))}
# models of people and things the game has no skeleton for (left over, unfinished): as a thing in a show they stop it
BONELESS = frozenset("""
ag1_lod_01 ag2_lod_01 ag3_lod_01 akm_lod_01 ass_lod_01 bby_lod_01 bfssdw_lod_01 bil_lod_01 bk2_lod_01
bookpage_normal_lod_01 chn_lod_01 chr_lod_01 cl2_lod_01 clo_lod_01 cob_lod_01 coc_lod_01 cod_lod_01 cot_lod_01
dc2_lod_01 dc3_lod_01 dgosdw_lod_01 dub_lod_01 duc_lod_01 dud_lod_01 dum_lod_01 fac_lod_01 fchk_lod_01 fggl_lod_01
fhdh_lod_01 fugl_lod_01 gma_lod_01 gtm_lod_01 jin_lod_01 lasso_lod_01 max_lod_01 nrd_lod_01 ns2_lod_01 own_lod_01
psn_lod_01 ptlblr_lod_01 rdc_lod_01 rdh_lod_01 ring_lod_01 sdl_lod_01 shd_lod_01 shit2 shit_crap tal_lod_01 tdj_lod_01
ted_lod_01 trd_lod_01 wag_lod_01 wiz_lod_01 xx2_lod_01 xx3_lod_01 xx4_lod_01 xx5_lod_01 xx6_lod_01 xx7_lod_01
ydg_lod_01 zz2_lod_01
""".split())
BY_BONES = {52: "mrd", 53: "red", 56: "ttk", 59: "srd", 60: "ani"}    # whose clips have so many bones


def changed(edit):
    """Does this edit alter who or what is in the show (its files are made anew), not only how they move."""
    return bool(edit and any(edit.get(k) for k in ("cast", "models", "removed", "added", "new")))


def is_new(edit):
    return bool(edit and edit.get("new"))


# the Studio's project folder (dataeditor sets it): animnew's book of which clip a new animation was made on
TEMPLATES_HOME = None


class Maker:
    """read(name) -> the bytes of a file of swat.dat, or None."""

    def __init__(self, read):
        self.read = read
        self._skel, self._clip = {}, {}

    # ------------------------------------------------------------ bones
    def bones(self, code):
        """[(name, parent or -1, offset)] of a character's skeleton."""
        if code not in self._skel:
            from . import skeleton as SK
            data = self.read(code + ".skel")
            if not data:
                raise ValueError("%s has no skeleton" % code)
            b = SK.parse(data)[2]
            at = {x.name: i for i, x in enumerate(b)}
            self._skel[code] = [(x.name.lower(), at[x.parent] if x.parent in at else -1, tuple(x.offset or (0, 0, 0))) for x in b]
        return self._skel[code]

    def rows_for(self, rows, src, dst):
        """Rows of channels of one skeleton for another, bone by bone of the same name; the root as high as that one is."""
        a, b = self.bones(src), self.bones(dst)
        out = np.zeros((len(rows), 3 + 3 * len(b)), np.float32)
        out[:, :3] = rows[:, :3]
        at = {n: i for i, (n, _p, _o) in enumerate(a)}
        for j, (n, _p, _o) in enumerate(b):
            i = at.get(n)
            if i is not None and 6 + 3 * i <= rows.shape[1]:
                out[:, 3 + 3 * j:6 + 3 * j] = rows[:, 3 + 3 * i:6 + 3 * i]
        return out

    def thing(self, model):
        """(skeleton, how many values its track has) of a weapon or thing: its own (a rifle has a trigger), or the pistol's
        one bone. The list must name one: the game stops without it."""
        if model.lower() in BONELESS:
            raise ValueError("%s has no bones in the game, it cannot be shown" % model)
        name = re.sub(r"_lod_\d+$", "", model.lower())
        for s in (name, re.sub(r"\d+$", "", name)):
            try:
                return s, 3 + 3 * len(self.bones(s))
            except ValueError:
                continue
        return "ptl", 6

    def height(self, code):
        return self.bones(code)[0][2][1]

    # ------------------------------------------------------------ clips
    def clip(self, name, code):
        """One of the game's animations for a character: (rows at 30 a second, the root as a step from its rest)."""
        key = (name, code)
        if key not in self._clip:
            from . import animretarget as AR
            data = self.read(name if name.endswith(".anim") else name + ".anim")
            if not data:
                raise ValueError("no animation named %s" % name)
            _frames, _keys, flags, _w, rows = AR.decode(data)
            rows = np.array(rows, np.float32)
            n = (rows.shape[1] - 3) // 3
            if flags & 8 and len(rows) > 1:                # kept at 15 a second: one in between each two
                rows = _slow(rows, 0.5)
            src = self.owner(name, n, code)
            # the root's height in a clip is the hips' own (about a metre); the show's track is the ground plus the
            # skeleton's rest height plus a step from it -- so the clip's height counts as a step from ITS skeleton's
            # rest (2026-12-18: a standing clip added to a cutscene stood a hip height up in the air)
            rows[:, 1] -= self.bones(src)[0][2][1]
            if src != code:
                rows = self.rows_for(rows, src, code)      # a step from the rest is the same step on longer legs
            self._clip[key] = rows
        return self._clip[key]

    def owner(self, clip, bones, code):
        """Whose skeleton a clip with so many bones was made on."""
        if len(self.bones(code)) == bones:
            return code
        made_on = None
        if TEMPLATES_HOME:                                 # a new animation: its template says whose it is (2026-12-18)
            from . import animnew as _AN
            made_on = _AN.template_of(TEMPLATES_HOME, SWAT, clip if clip.endswith(".anim") else clip + ".anim")
        for c in ([made_on.split("_")[0].lower()] if made_on else []) + [clip.split("_")[0].lower(), BY_BONES.get(bones)]:
            try:
                if c and len(self.bones(c)) == bones:
                    return c
            except ValueError:
                continue
        raise ValueError("%s is made for %d bones, %s has %d" % (clip, bones, code, len(self.bones(code))))

    # ------------------------------------------------------------ a character added
    def acted(self, e, frames):
        """A character's track from the animations it is given: [frames x values]."""
        code, bones = e["code"], self.bones(e["code"])
        n = 3 + 3 * len(bones)
        out = np.zeros((frames, n), np.float32)
        rest = bones[0][2]
        place, turn = np.array(e.get("at") or (0, 0, 0), float), math.radians(float(e.get("turn") or 0))
        clips = sorted(e.get("clips") or [], key=lambda c: c.get("from") or 0)
        spot, facing = place.copy(), turn                  # where the next clip begins: the place, then where the last ended
        for i, c in enumerate(clips):
            lo = max(0, int(c.get("from") or 0)) if i else 0
            hi = min(frames, int(clips[i + 1].get("from") or 0)) if i + 1 < len(clips) else frames
            if hi <= lo:
                continue
            rows, speed = self.clip(c["clip"], code), float(c.get("speed") or 1)
            if speed != 1:
                rows = _slow(rows, speed)
            if c.get("at"):
                spot = np.array(c["at"], float)
            if c.get("turn") is not None:
                facing = math.radians(float(c["turn"]))
            size, loop = len(rows), c.get("loop", True) and len(rows) > 1
            step = rows[-1, :3] - rows[0, :3]
            step = np.array((step[0], 0.0, step[2])) if loop and c.get("travel", True) else np.zeros(3)
            cs, sn = math.cos(facing), math.sin(facing)
            for k in range(lo, hi):
                j, around = k - lo, 0
                if j >= size:
                    j, around = (j % (size - 1), j // (size - 1)) if loop else (size - 1, 0)
                r = rows[j]
                p = np.array(rest) + r[:3] - np.array((rows[0, 0], 0.0, rows[0, 2])) + step * around
                if not c.get("travel", True):              # played on the spot
                    p[0], p[2] = rest[0], rest[2]
                out[k, :3] = (spot[0] + p[0] * cs + p[2] * sn, spot[1] + p[1], spot[2] - p[0] * sn + p[2] * cs)
                out[k, 3:] = r[3:]
                out[k, 4] += facing
            blend = min(int(c.get("blend", 6) or 0), hi - lo) if i else 0
            for k in range(blend):                         # out of the pose before
                w = (k + 1) / float(blend + 1)
                w = w * w * (3 - 2 * w)
                was = out[lo - 1]
                d = out[lo + k, 3:] - was[3:]
                out[lo + k, 3:] = was[3:] + (d - 2 * np.pi * np.round(d / (2 * np.pi))) * w
                out[lo + k, 1] = was[1] + (out[lo + k, 1] - was[1]) * w
            end = out[hi - 1]
            spot = np.array((end[0], spot[1], end[2]), float)
        if not clips:                                      # stands in the bones' own rest
            out[:, :3] = place + np.array(rest)
            out[:, 4] = turn
        return out

    # ------------------------------------------------------------ where a bone is
    def bone_at(self, rows, code, name):
        """(places, turns) of a bone of a character over rows of its track."""
        bones = self.bones(code)
        at = {n: i for i, (n, _p, _o) in enumerate(bones)}
        i = at.get(name.lower())
        if i is None:
            i = 0
        line = [i]
        while bones[line[-1]][1] >= 0:
            line.append(bones[line[-1]][1])
        p = rows[:, :3].astype(float)
        m = None
        for j in reversed(line):
            r = _turn(rows[:, 3 + 3 * j:6 + 3 * j].astype(float)) if 6 + 3 * j <= rows.shape[1] else np.repeat(np.eye(3)[None], len(rows), 0)
            if m is None:
                m = r
            else:
                p = p + np.einsum("nij,j->ni", m, np.array(bones[j][2], float))
                m = m @ r
        return p, m

    def carried(self, e, frames, tracks, codes):
        """A thing's track: in someone's hand, or where it was put."""
        out = np.zeros((frames, self.thing(e["model"])[1]), np.float32)
        h = e.get("hold") or {}
        who = h.get("who")
        if who in tracks and codes.get(who):
            p, m = self.bone_at(tracks[who], codes[who], h.get("bone") or ("wrist_l" if h.get("hand") == "left" else "wrist_r"))
            off, turn = grip(e["model"])
            if h.get("hand") == "left":
                off = (-off[0], off[1], off[2])
                turn = np.diag((-1.0, 1, 1)) @ turn @ np.diag((-1.0, 1, 1))
            if h.get("bone"):
                off, turn = (0, 0, 0), np.eye(3)
            off = np.array(off) + np.array(h.get("at") or (0, 0, 0), float)
            turn = turn @ _turn(np.radians(np.array([h.get("turn") or (0, 0, 0)], float)))[0]
            out[:, :3] = p + np.einsum("nij,j->ni", m, off)
            out[:, 3:6] = _angles(m @ turn)
        else:
            out[:, :3] = e.get("at") or (0, 0, 0)
            t = e.get("turn") or 0
            out[:, 3:6] = np.radians(np.array(t if isinstance(t, (list, tuple)) else (0, t, 0), float))
        return out


def grip(model):
    """How a model sits in the hand: long guns as rifles, all else as revolvers."""
    off, turn = GRIP["long" if re.match(r"(?i)(rfl|sho|bay|bow|rifle|spr|win)", model) else "pistol"]
    u, _s, v = np.linalg.svd(np.array(turn, float))
    return off, u @ v


def _turn(a):
    cx, cy, cz, sx, sy, sz, o, i = *np.cos(a).T, *np.sin(a).T, np.zeros(len(a)), np.ones(len(a))
    X = np.stack([i, o, o, o, cx, -sx, o, sx, cx], 1).reshape(-1, 3, 3)
    Y = np.stack([cy, o, sy, o, i, o, -sy, o, cy], 1).reshape(-1, 3, 3)
    Z = np.stack([cz, -sz, o, sz, cz, o, o, o, i], 1).reshape(-1, 3, 3)
    return Y @ Z @ X


def _angles(m):
    a = np.stack([np.arctan2(-m[:, 1, 2], m[:, 1, 1]), np.arctan2(-m[:, 2, 0], m[:, 0, 0]), np.arcsin(np.clip(m[:, 1, 0], -1, 1))], 1)
    return np.unwrap(a, axis=0)


def _slow(rows, speed):
    """Rows at another speed: in between two, the short way round."""
    n = max(2, int(round((len(rows) - 1) / speed)) + 1)
    t = np.linspace(0, len(rows) - 1, n)
    lo = np.minimum(t.astype(int), len(rows) - 2)
    f = (t - lo)[:, None]
    d = rows[lo + 1] - rows[lo]
    d[:, 3:] -= 2 * np.pi * np.round(d[:, 3:] / (2 * np.pi))
    return (rows[lo] + d * f).astype(np.float32)


def write_pup(tracks, shots):
    return struct.pack("<I", len(tracks)) + b"".join(n.encode("latin-1") + b"\0" + struct.pack("<I", c) for n, c in tracks) \
        + struct.pack("<I", len(shots)) + b"".join(struct.pack("<I", n) + bytes(int(bool(v)) for v in s) for n, s in shots)


def empty(frames, start=None):
    """A cutscene of nothing but a camera: (.pup, .csv, .iani). start: [x, y, z, heading] of the level's player: the camera
    stands 4 m ahead of there and looks back at it."""
    cam = np.zeros((frames, 7), np.float32)
    x, y, z, h = start or (0.0, 0.0, 0.0, 0.0)
    cam[:] = (x + 4 * math.sin(h), y + 1.5, z + 4 * math.cos(h), 0.0, h, 0.0, 0.95)
    return (write_pup([("camera", 7)], [(frames, [True])]), "Actor,Name,Type,Skeleton\r\n",
            struct.pack("<4sIfI", P.MAGIC, 1, 30.0, frames) + cam.tobytes())


def make(read, show, edit, base, codes_of):
    """The show's files with its cast as changed. read(name): a file of swat.dat; base: () -> its own (pup, csv text,
    iani); codes_of(track): the character a track of the game's is of. -> (pup, csv text, iani, {track: code}, [what was
    left out])."""
    mk, left = Maker(read), []
    if is_new(edit):
        pup, csv, iani = empty(max(1, int(edit["new"].get("frames") or 150)), edit["new"].get("start"))
    else:
        pup, csv, iani = base()
    tracks, shots = P.parse_pup(pup), P.parse_shots(pup)
    _n, fps, _f = P.header(iani)
    per = sum(c for _t, c in tracks)
    a = np.frombuffer(iani, "<f4", (len(iani) - P.HEADER) // (4 * per) * per, P.HEADER).reshape(-1, per)
    frames, got, o = len(a), {}, 0
    for t, c in tracks:
        got[t] = a[:, o:o + c]
        o += c
    codes = {}
    rows = [[c.strip() for c in line.split(",")] for line in csv.splitlines() if line.strip()]
    head, rows = rows[0], rows[1:]
    gone = set(edit.get("removed") or ())
    for t, c in tracks:
        if c > 60 and "facial" not in t.lower():
            codes[t] = codes_of(t)
    for t, code in (edit.get("cast") or {}).items():
        if t not in got or t in gone:
            continue
        try:
            was = codes.get(t)
            new = mk.rows_for(got[t], was, code) if was else got[t]
            if was:                                        # the feet stay on the ground on longer or shorter legs
                new = new.copy()
                new[:, 1] += mk.height(code) - mk.height(was)
            got[t] = new
            codes[t] = code
        except ValueError as ex:
            left.append(str(ex))
    for t, model in (edit.get("models") or {}).items():
        if t not in got:
            continue
        try:
            skel, wide = mk.thing(model)
        except ValueError as ex:
            left.append(str(ex))
            continue
        rows = [r for r in rows if r[0] != t] + [[t, model, "model", skel]]
        if got[t].shape[1] != wide:                        # its place and turn are the first six
            was, got[t] = got[t], np.zeros((frames, wide), np.float32)
            got[t][:, :6] = was[:, :6]
    order = [t for t, _c in tracks if t not in gone]
    seen = {t: [s[i] for _n2, s in shots] for i, (t, _c) in enumerate(tracks)}
    rows = [r for r in rows if r[0] not in gone]
    for e in sorted(edit.get("added") or [], key=lambda x: x["kind"] == "prop"):      # people first: things are in their hands
        t = e["track"]
        try:
            if e["kind"] == "character":
                got[t] = mk.acted(e, frames)
                codes[t] = e["code"]
                rows.append([t, re.sub(r"[^A-Za-z0-9 ]", "", e.get("name") or t) or t, "Character", ""])
            else:
                got[t] = mk.carried(e, frames, got, codes)
                rows.append([t, e["model"], "model", mk.thing(e["model"])[0]])
        except ValueError as ex:
            left.append("%s: %s" % (e.get("name") or t, ex))
            continue
        order.append(t)
        seen[t] = [True] * len(shots)
    met = set()                                            # two people of one name: the game finds its performers by it
    for r in rows:
        if len(r) > 2 and r[2].lower() == "character":
            name, n = r[1], 2
            while r[1].lower() in met:
                r[1], n = "%s%s" % (name, n), n + 1
            met.add(r[1].lower())
    both = [(t, got[t].shape[1]) for t in order]
    out = np.concatenate([got[t] for t in order], 1).astype("<f4")
    pup = write_pup(both, [(n, [seen[t][i] for t in order]) for i, (n, _s) in enumerate(shots)])
    csv = "\r\n".join([",".join(head)] + [",".join(r) for r in rows]) + "\r\n"
    return pup, csv, struct.pack("<4sIfI", P.MAGIC, len(both), fps, frames) + out.tobytes(), {t: codes.get(t) for t in order if codes.get(t)}, left
