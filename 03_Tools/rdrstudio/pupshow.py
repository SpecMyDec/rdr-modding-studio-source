"""Puppet shows: the game's real-time cutscenes, and the source of most of the pre-rendered ones.

A show is three files:

    SWAT.DAT     lvl_<x>_pupshow_NN.pup    the tracks: u32 count, then per track a NUL-ended name and a u32 float
                                           count; then the shots: u32 count, per shot u32 frames and a byte per
                                           track (1: shown in it)
    SWAT.DAT     lvl_<x>_pupshow_NN.csv    the cast: Actor,Name,Type,Skeleton (Character / Facial / model / Zone)
    PUPSHOW.DAT  lvl_<x>_pupshow_NN.iani   the motion: "SIA0", u32 tracks, f32 frames a second (30), u32 frames,
                                           then f32[frames][sum of the track counts], frame by frame, the tracks
                                           in the .pup's order

Measured 2026-12-16: 16 + 4 * floats * frames == the file size on 355 of the 356 shows with a .pup (the 356th,
lvl_tomb_pupshow_03, has one frame more). The camera track is 7 floats (position, rotation, field of view), a prop
or a moving zone 6 (position, rotation), a character 3 + 3 per bone -- exactly an `.anim`'s channel layout (root
translation, then each bone's rotation, depth first), so a character's track plays on its skeleton as a clip.
Faces are 15 or 16 weights.

The pre-rendered movies (Xbox bik/, PS2 .PSS) are these shows rendered offline: bridge01, coach02/03, diegocar,
jailnw01, mans07, royfi01, saloon06 (barfight 06), sher7001/07, station, stgopn01/stgmid01/stgend01, tng01,
tosher05/06 each have a show of the same name with its .pup and .iani on the disc.
"""

import array
import re
import struct

MAGIC = b"SIA0"
HEADER = 16
TRACK_ARCHIVE = "SWAT.DAT"
MOTION_ARCHIVE = "PUPSHOW.DAT"
SEP = "_pup_"                       # clip names: <track>_pup_<show>.anim


class PupError(Exception):
    pass


def parse_pup(data):
    """[(track name, float count)] in file order."""
    if len(data) < 4:
        raise PupError("too short for a .pup")
    n = struct.unpack_from("<I", data, 0)[0]
    if not 0 < n < 512:
        raise PupError("%d tracks is not a .pup" % n)
    o, out = 4, []
    for _ in range(n):
        e = data.index(b"\0", o)
        name = data[o:e].decode("latin-1")
        count = struct.unpack_from("<I", data, e + 1)[0]
        out.append((name, count))
        o = e + 5
    return out


def parse_shots(data):
    """[(frames, [shown, per track])] -- the camera shots, after the tracks."""
    tracks = parse_pup(data)
    o = 4 + sum(len(n) + 5 for n, _c in tracks)
    n = struct.unpack_from("<I", data, o)[0] if o + 4 <= len(data) else 0
    o, out = o + 4, []
    for _ in range(n):
        if o + 4 + len(tracks) > len(data):
            break
        out.append((struct.unpack_from("<I", data, o)[0], [bool(b) for b in data[o + 4:o + 4 + len(tracks)]]))
        o += 4 + len(tracks)
    return out


def cut_pup(data, cuts):
    """The .pup with its shots cut in two at these frames (who is shown stays; each half can be changed on its own)."""
    tracks, out, f = parse_pup(data), [], 0
    for n, shown in parse_shots(data):
        here = sorted({int(c) for c in cuts if f < int(c) < f + n})
        for a, b in zip([f] + here, here + [f + n]):
            out.append((b - a, shown))
        f += n
    head = struct.pack("<I", len(tracks)) + b"".join(n.encode("latin-1") + b"\0" + struct.pack("<I", c) for n, c in tracks)
    return head + struct.pack("<I", len(out)) + b"".join(struct.pack("<I", n) + bytes(int(v) for v in s) for n, s in out)


def edit_shots(data, edit):
    """The .pup with the user's cuts, then who they show in each shot (numbered with those cuts in)."""
    if edit.get("cuts"):
        data = cut_pup(data, edit["cuts"])
    return edit_pup(data, edit["shots"]) if edit.get("shots") else data


def edit_pup(data, hidden):
    """The .pup with [shot, track name, shown] changes."""
    tracks, b = parse_pup(data), bytearray(data)
    start = 4 + sum(len(n) + 5 for n, _c in tracks) + 4
    names = [n for n, _c in tracks]
    for shot, track, shown in hidden:
        at = start + int(shot) * (4 + len(names)) + 4 + names.index(track)
        if track in names and at < len(b):
            b[at] = 1 if shown else 0
    return bytes(b)


def splice_tracks(tracks, more, rename):
    return list(tracks) + [(rename.get(n, n), c) for n, c in more if n != "camera"]


def splice_pup(data, other, at, clips, rename, skip=0):
    """A show with shots of another cut in before frame `at`, the next `skip` of its own left out: clips [(from, frames)] of
    the other. Its people and things are tracks of their own, seen only in their shots; two names meeting: rename."""
    tracks, more = parse_pup(data), parse_pup(other)
    cam = [n for n, _c in tracks].index("camera")
    both, new = splice_tracks(tracks, more, rename), []
    f = 0
    for n, shown in parse_shots(data):
        own = shown + [False] * (len(both) - len(tracks))
        if f <= at < f + n:
            if at > f:
                new.append((at - f, own))
            for start, count in clips:
                vis = next(v for s, m, v in _shots_at(parse_shots(other)) if s <= start < s + m)
                new.append((count, [i == cam for i in range(len(tracks))]
                            + [v for v, (t, _c) in zip(vis, more) if t != "camera"]))
        left = n - max(0, min(f + n, at + skip) - max(f, at)) - (at - f if f < at < f + n else 0)
        if left > 0:
            new.append((left, own))
        f += n
    out = struct.pack("<I", len(both)) + b"".join(n.encode("latin-1") + b"\0" + struct.pack("<I", c) for n, c in both)
    return out + struct.pack("<I", len(new)) + b"".join(struct.pack("<I", n) + bytes(int(v) for v in vis) for n, vis in new)


def hold_pup(data, held):
    """A show with more people in it, who hold one pose: held [(track, how many values, the shots they are seen in: None all)]."""
    tracks, shots = parse_pup(data), parse_shots(data)
    both = tracks + [(n, c) for n, c, _s in held]
    out = struct.pack("<I", len(both)) + b"".join(n.encode("latin-1") + b"\0" + struct.pack("<I", c) for n, c in both)
    return out + struct.pack("<I", len(shots)) + b"".join(
        struct.pack("<I", n) + bytes(int(v) for v in shown + [s is None or i in s for _n, _c, s in held])
        for i, (n, shown) in enumerate(shots))


def hold_iani(tracks, data, rows):
    """The motion of hold_pup's show: the same values in every frame."""
    n, fps, frames = header(data)
    per, more = 4 * sum(c for _t, c in tracks), array.array("f", [v for r in rows for v in r]).tobytes()
    frames = min(frames, (len(data) - HEADER) // per)
    return struct.pack("<4sIfI", MAGIC, n + len(rows), fps, frames) + b"".join(
        data[HEADER + k * per:HEADER + (k + 1) * per] + more for k in range(frames))


def _shots_at(shots):
    f, out = 0, []
    for n, vis in shots:
        out.append((f, n, vis))
        f += n
    return out


def splice_iani(tracks, data, more, other, at, clips, offset, skip=0):
    """The motion of splice_pup's show. offset: how far the other's place was moved."""
    n, fps, frames = header(data)
    _n2, _f2, frames2 = header(other)

    def rows(trk, dat, count):
        per = sum(c for _t, c in trk)
        a = array.array("f")
        a.frombytes(dat[HEADER:HEADER + 4 * per * count])
        return [a[k * per:(k + 1) * per] for k in range(len(a) // per)]
    A, B = rows(tracks, data, frames), rows(more, other, frames2)
    at_b, cam_b, o = [], None, 0
    for t, c in more:
        if c >= 6 and not t.lower().endswith("facial"):
            for r in B:
                for k in range(3):
                    r[o + k] += offset[k]
        if t == "camera":
            cam_b = o
        else:
            at_b.append((o, c))
        o += c
    cam_a = sum(c for _t, c in tracks[:[t for t, _c in tracks].index("camera")])

    def tail(r):
        out = array.array("f")
        for o, c in at_b:
            out += r[o:o + c]
        return out
    rest, out = tail(B[clips[0][0]]), []
    for k, r in enumerate(A):
        if k == at:
            for start, count in clips:
                for j in range(start, start + count):
                    b = B[min(j, len(B) - 1)]
                    row = A[at - 1][:]
                    row[cam_a:cam_a + 7] = b[cam_b:cam_b + 7]
                    out.append(row + tail(b))
        if not at <= k < at + skip:
            out.append(r + rest)
    return struct.pack("<4sIfI", MAGIC, n + len(more) - 1, fps, len(out)) + b"".join(r.tobytes() for r in out)


def edit_iani(tracks, data, moves):
    """The motion with moves applied: [{track, from, to, move: [x, y, z], turn: degrees, tilt: degrees, fov, ease: frames}]. A
    turn is about the up axis, round where the track is at the first frame; a tilt is about its own sideways axis (a camera's
    up and down); ease: over how many frames it comes in at the start and goes out at the end. "set": the track's own values,
    from .. to (a camera's shot). "path" and the camera's other ways: cutcam.py; they come after all else, so a camera
    turned to someone sees where they were moved to. Same size as before."""
    import math
    from . import cutcam as CC
    _n, _fps, frames = header(data)
    per = sum(c for _t, c in tracks)
    frames = min(frames, (len(data) - HEADER) // (4 * per))
    a = array.array("f")
    a.frombytes(data[HEADER:HEADER + 4 * per * frames])
    off, at = 0, {}
    for n, c in tracks:
        at[n] = (off, c)
        off += c
    # who is moved first, then the camera's ways, and its glides last: from shot to shot as they came out
    for m in sorted(moves, key=lambda m: 0 if not CC.mine(m) else 2 if m.get("glide") else 1):
        if m.get("track") not in at:
            continue
        o, c = at[m["track"]]
        if m.get("set") is not None:
            for k in range(max(0, int(m.get("from") or 0)), min(frames - 1, int(m["to"])) + 1):
                a[k * per + o:k * per + o + c] = array.array("f", m["set"])
            continue
        if CC.mine(m):                                     # the camera led along a path, to someone ... (cutcam.py)
            CC.apply(a, per, frames, at, m)
            continue
        if c < 6:
            continue
        lo = max(0, min(frames - 1, int(m.get("from") or 0)))
        hi = max(lo, min(frames - 1, int(frames - 1 if m.get("to") is None else m["to"])))
        dx, dy, dz = [float(v or 0) for v in (m.get("move") or (0, 0, 0))]
        t = math.radians(float(m.get("turn") or 0))
        up, ease = math.radians(float(m.get("tilt") or 0)), max(0, int(m.get("ease") or 0))
        px, pz = a[lo * per + o], a[lo * per + o + 2]
        for k in range(lo, hi + 1):
            w = 1.0
            if ease:                                       # in from a start past the first frame, out to an end before the last
                w = min(1.0, (k - lo) / float(ease) if lo > 0 else 1.0, (hi - k) / float(ease) if hi < frames - 1 else 1.0)
                w = w * w * (3 - 2 * w)
            cs, sn = math.cos(t * w), math.sin(t * w)
            b = k * per + o
            x, z = a[b] - px, a[b + 2] - pz
            a[b] = px + x * cs + z * sn + dx * w
            a[b + 1] += dy * w
            a[b + 2] = pz - x * sn + z * cs + dz * w
            a[b + 3] += up * w
            a[b + 4] += t * w
            if c == 7 and m.get("fov"):
                a[b + 6] += math.radians(float(m["fov"])) * w
    return data[:HEADER] + a.tobytes() + data[HEADER + 4 * per * frames:]


# The level a show was filmed in: its own name's, or for the names no level has the one that has the place. {prefix or whole
# show: (level, only these pieces: a pattern, what to say)}
PLACES = {"lvl_bridgend": ("lvl_bridge", "", ""), "lvl_coachend": ("lvl_coach", "", ""), "lvl_coachmid": ("lvl_coach", "", ""),
          "lvl_maninta": ("lvl_mansinta", "", ""), "lvl_stageend": ("lvl_mansintb", "", ""),
          "lvl_stagemid": ("lvl_msn", "", "Hell Pass is made of pieces that slide by: all of them are drawn where they start."),
          "lvl_stageopn": ("lvl_msn", "", "Hell Pass is made of pieces that slide by: all of them are drawn where they start."),
          "lvl_diegocar": ("lvl_train", r"armouryC", ""), "lvl_station": ("lvl_tomb", "", "The room itself is only in the 2002 prototype."),
          "lvl_tng": ("", "", "This camp is not in the final game (the 2002 prototype has it)."),
          }
# parts of one building, in the same place: drawn together
TOGETHER = {"lvl_barfight": ("lvl_theater",), "lvl_theater": ("lvl_barfight",)}


# what people call the levels; the others go by their file's name
NAMES = {"lvl_perfnew": "Red's childhood", "lvl_hng": "Bounty Hunter", "lvl_sher70": "Sheriff 1870", "lvl_traincar": "Train car",
         "lvl_traingood": "Railroaded", "lvl_tomb": "Tombstone", "lvl_tombsher": "Tombstone: sheriff's office",
         "lvl_bank": "Tombstone: bank", "lvl_coach": "Sunset Canyon", "lvl_woods": "Bear Mountain", "lvl_waterfall":
         "Bear Mountain: waterfall", "lvl_tng": "Bear Mountain: the camp", "lvl_bridge": "The Bridge", "lvl_barfight": "Saloon",
         "lvl_theater": "Saloon: the theater", "lvl_msn": "Hell Pass", "lvl_mans": "The mansion", "lvl_mansinta":
         "The mansion: inside (1)", "lvl_mansintb": "The mansion: inside (2)", "lvl_mansroof": "The mansion: roof",
         "lvl_royfinal": "Battle Royale: final", "lvl_royale": "Battle Royale", "lvl_roydusk": "Battle Royale: dusk",
         "lvl_train": "End of the Line", "lvl_trainend": "End of the Line: the end", "lvl_core": "Jail", "lvl_corenew": "Jail (new)",
         "lvl_jailnew": "Jail: opening", "lvl_fort": "Fort Diego", "lvl_ghost": "Ghost town", "lvl_shernite": "Sheriff, by night",
         "lvl_station": "Railroaded: the station", "fac": "Talking faces"}


# The talking faces (fac_<where>_<who>_NN): no body in them, the game plays them on the one who talks (op1566). Who that is,
# for the names that are not a character's code (the levels' .enm: Barman is an own01 ...)
FACES = {"barman": "own07", "carnaby": "own02", "earlweatherby": "own01", "fitch": "own06", "ralphclover": "own04",
         "percy": "own03", "wilbur": "own01", "katie": "kt3", "perry": "pry", "engineer": "tdv", "player1": "srd", "ctn2": "ctn"}
# the sound the game's scripts start with each show (found 2026-12-16: the script's bank and code, through the level's sound
# list; a talking face's by who speaks, in which chapter): {show: stream of streams.dat}
SOUNDS = {
    "lvl_bank_pupshow_01": "ghost_bank_close03_plii",
    "lvl_tombsher_pupshow_01": "brim_close01a_plii",   # the office's list (snd_3598) code 2, as brim_kng_pupshow_01 plays it
    "fac_brim01_barman_01": "hanzkenyon_brim1_01", "fac_brim01_bma_01": "chryllynn_brim1_01",
    "fac_brim01_bma_02": "chryllynn_brim1_02", "fac_brim01_bma_03": "chryllynn_brim1_03",
    "fac_brim01_carnaby_01": "cp_brim1_01b", "fac_brim01_earlweatherby_01": "earlweatherby_brim1_01",
    "fac_brim01_fitch_01": "fitch_brim1_01", "fac_brim01_jdy_01": "jody_brim1_01b",
    "fac_brim01_jdy_02": "jody_brim1_02", "fac_brim01_jdy_03": "jody_brim1_03", "fac_brim01_kng_01": "sbar_brim1_01",
    "fac_brim01_kng_02": "sbar_brim1_02", "fac_brim01_kng_03": "sbar_brim1_03", "fac_brim01_kng_04": "sbar_brim1_04",
    "fac_brim01_kng_05": "sbar_brim1_05", "fac_brim01_np2_01": "mathiuslampry_brim1_01",
    "fac_brim01_np2_02": "mathiuslampry_brim1_02", "fac_brim01_np2_03": "mathiuslampry_brim1_03",
    "fac_brim01_np2_04": "mathiuslampry_brim1_04", "fac_brim01_np3_01": "san_brim1_01",
    "fac_brim01_np3_02": "san_brim1_02", "fac_brim01_np3_03": "san_brim1_03", "fac_brim01_np3_04": "san_brim1_04",
    "fac_brim01_np4_01": "vernewiggins_brim1_01", "fac_brim01_np4_02": "vernewiggins_brim1_02",
    "fac_brim01_np4_03": "vernewiggins_brim1_03", "fac_brim01_np4_04": "vernewiggins_brim1_04",
    "fac_brim01_npa_01": "ab_brim1_01a", "fac_brim01_npa_02": "ab_brim1_02a", "fac_brim01_npa_03": "ab_brim1_03b",
    "fac_brim01_npa_04": "ab_brim1_04a", "fac_brim01_npb_01": "lilybelleparsons_brm1_01",
    "fac_brim01_npb_02": "lilybelleparsons_brm1_02", "fac_brim01_npb_03": "lilybelleparsons_brm1_03",
    "fac_brim01_npb_04": "lilybelleparsons_brm1_04", "fac_brim01_percy_01": "pm_brim01_01",
    "fac_brim01_ralphclover_01": "ralphclover_brim1_01", "fac_brim01_zzt_01": "oscarnavarro_brim1_01",
    "fac_brim02_barman_01": "hanzkenyon_brim2_01", "fac_brim02_carnaby_01": "cp_brim2_01a",
    "fac_brim02_earlweatherby_01": "earlweatherby_brim2_01", "fac_brim02_elt_01": "billycougar_brim2_01b",
    "fac_brim02_elt_02": "billycougar_brim2_02", "fac_brim02_fitch_01": "fitch_brim2_01",
    "fac_brim02_jck_01": "jackswift_brim2_01", "fac_brim02_jck_02": "jackswift_brim2_02",
    "fac_brim02_jck_03": "jackswift_brim2_03", "fac_brim02_jck_04": "jackswift_brim2_04",
    "fac_brim02_jdy_01": "jody_brim2_01", "fac_brim02_jdy_02": "jody_brim2_02", "fac_brim02_jdy_03": "jody_brim2_03",
    "fac_brim02_np1_01": "jebidahcole_brim1_01", "fac_brim02_np1_02": "jebidahcole_brim1_02",
    "fac_brim02_np1_03": "jebidahcole_brim1_03", "fac_brim02_np4_01": "vernewiggins_brim2_01",
    "fac_brim02_np4_02": "vernewiggins_brim2_02", "fac_brim02_np4_03": "vernewiggins_brim2_03",
    "fac_brim02_np4_04": "vernewiggins_brim2_04", "fac_brim02_npa_01": "ab_brim2_01a",
    "fac_brim02_npa_02": "ab_brim2_02b", "fac_brim02_npa_03": "ab_brim2_03a", "fac_brim02_npa_04": "ab_brim2_04b",
    "fac_brim02_npb_01": "lilybelleparsons_brm2_01", "fac_brim02_npb_02": "lilybelleparsons_brm2_02",
    "fac_brim02_npb_03": "lilybelleparsons_brm2_03", "fac_brim02_npb_04": "lilybelleparsons_brm2_04",
    "fac_brim02_percy_01": "pm_brim02_01", "fac_brim02_percy_02": "pm_brim02_02",
    "fac_brim02_ralphclover_01": "ralphclover_brim2_01", "fac_brim02_zzt_01": "oscarnavarro_brim2_01",
    "fac_brim02_zzt_02": "oscarnavarro_brim2_02", "fac_brim03_barman_01": "hanzkenyon_brim3_01",
    "fac_brim03_carnaby_01": "cp_brim3_01a", "fac_brim03_ctn2_01": "christina_brim3_01b",
    "fac_brim03_ctn2_02": "christina_brim3_02a", "fac_brim03_earlweatherby_01": "earlweatherby_brim3_01",
    "fac_brim03_fitch_01": "fitch_brim3_01", "fac_brim03_jdy_01": "jody_brim3_01",
    "fac_brim03_jdy_02": "jody_brim3_02", "fac_brim03_jdy_03": "jody_brim3_03b",
    "fac_brim03_np1_01": "jebidahcole_brim3_01", "fac_brim03_np1_02": "jebidahcole_brim3_02",
    "fac_brim03_np1_03": "jebidahcole_brim3_03", "fac_brim03_np1_04": "jebidahcole_brim3_04",
    "fac_brim03_np1_05": "jebidahcole_brim3_05", "fac_brim03_np2_01": "mathiuslampry_brim3_01",
    "fac_brim03_np2_02": "mathiuslampry_brim3_02", "fac_brim03_np2_03": "mathiuslampry_brim3_03",
    "fac_brim03_np2_04": "mathiuslampry_brim3_04", "fac_brim03_np2_05": "mathiuslampry_brim3_05",
    "fac_brim03_np3_01": "san_brim3_01", "fac_brim03_np3_02": "san_brim3_02", "fac_brim03_np3_03": "san_brim3_03",
    "fac_brim03_np3_04": "san_brim3_04", "fac_brim03_np3_05": "san_brim3_05",
    "fac_brim03_npb_01": "lilybelleparsons_brm3_04", "fac_brim03_npb_02": "lilybelleparsons_brm3_05",
    "fac_brim03_ralphclover_01": "ralphclover_brim3_01", "fac_brim04_barman_01": "hanzkenyon_brim4_01",
    "fac_brim04_carnaby_01": "cp_brim4_01b", "fac_brim04_earlweatherby_01": "earlweatherby_brim4_01",
    "fac_brim04_fitch_01": "fitch_brim4_01", "fac_brim04_jdy_01": "jody_brim4_01",
    "fac_brim04_jdy_02": "jody_brim4_02a", "fac_brim04_jdy_03": "jody_brim4_03b",
    "fac_brim04_mrk_01": "mrkelley_brim4_01", "fac_brim04_mrk_02": "mrkelley_brim4_02",
    "fac_brim04_mrk_03": "mrkelley_brim4_03", "fac_brim04_mrk_04": "mrkelley_brim4_04",
    "fac_brim04_np1_01": "jebidahcole_brim4_01", "fac_brim04_np1_02": "jebidahcole_brim4_02",
    "fac_brim04_np1_03": "jebidahcole_brim4_03", "fac_brim04_np2_01": "mathiuslampry_brim4_01",
    "fac_brim04_np2_02": "mathiuslampry_brim4_02", "fac_brim04_np3_01": "san_brim4_01",
    "fac_brim04_np3_02": "san_brim4_02", "fac_brim04_np3_03": "san_brim4_03", "fac_brim04_np3_04": "san_brim4_04",
    "fac_brim04_np3_05": "san_brim4_05", "fac_brim04_npa_01": "ab_brim4_01a", "fac_brim04_npa_02": "ab_brim4_02b",
    "fac_brim04_npa_03": "ab_brim4_03a", "fac_brim04_npa_04": "ab_brim4_04b",
    "fac_brim04_npb_01": "lilybelleparsons_brm4_01", "fac_brim04_npb_02": "lilybelleparsons_brm4_02",
    "fac_brim04_npb_03": "lilybelleparsons_brm4_03", "fac_brim04_npb_04": "lilybelleparsons_brm4_04",
    "fac_brim04_ntl_01": "natalie_brim4_01", "fac_brim04_ntl_02": "natalie_brim4_02",
    "fac_brim04_ralphclover_01": "ralphclover_brim4_01", "fac_brim05_ani_01": "anniestokes_brim5_01",
    "fac_brim05_ani_02": "anniestokes_brim5_02", "fac_brim05_ani_03": "anniestokes_brim5_03",
    "fac_brim05_ani_04": "anniestokes_brim5_04", "fac_brim05_barman_01": "hanzkenyon_brim5_01",
    "fac_brim05_carnaby_01": "cp_brim5_01b", "fac_brim05_earlweatherby_01": "earlweatherby_brim5_01",
    "fac_brim05_elt_01": "billycougar_brim5_01b", "fac_brim05_elt_02": "billycougar_brim5_02a",
    "fac_brim05_elt_03": "billycougar_brim5_03a", "fac_brim05_elt_04": "billycougar_brim5_04a",
    "fac_brim05_fitch_01": "fitch_brim5_01", "fac_brim05_jck_01": "jackswift_brim5_01",
    "fac_brim05_jck_02": "jackswift_brim5_02", "fac_brim05_jck_03": "jackswift_brim5_03",
    "fac_brim05_jck_04": "jackswift_brim5_04", "fac_brim05_jdy_01": "jody_brim5_01b",
    "fac_brim05_jdy_02": "jody_brim5_02", "fac_brim05_jdy_03": "jody_brim5_03b",
    "fac_brim05_kng_01": "sbar_brim5_01b", "fac_brim05_kng_02": "sbar_brim5_02a",
    "fac_brim05_kng_03": "sbar_brim5_03a", "fac_brim05_kng_04": "sbar_brim5_04a",
    "fac_brim05_mrk_01": "mrkelley_brim5_01", "fac_brim05_mrk_02": "mrkelley_brim5_02",
    "fac_brim05_mrk_03": "mrkelley_brim5_03", "fac_brim05_mrk_04": "mrkelley_brim5_04",
    "fac_brim05_np3_01": "san_brim5_01", "fac_brim05_np3_02": "san_brim5_02", "fac_brim05_np3_03": "san_brim5_03",
    "fac_brim05_npb_01": "lilybelleparsons_brm5_01b", "fac_brim05_npb_02": "lilybelleparsons_brm5_02",
    "fac_brim05_npb_03": "lilybelleparsons_brm5_03", "fac_brim05_npb_04": "lilybelleparsons_brm5_04",
    "fac_brim05_percy_01": "pm_brim05_01", "fac_brim05_percy_02": "pm_brim05_02",
    "fac_brim05_ralphclover_01": "ralphclover_brim5_01", "fac_brim06_barman_01": "hanzkenyon_brim6_01",
    "fac_brim06_ctn2_01": "christina_brim6_01a", "fac_brim06_ctn2_02": "christina_brim6_02a",
    "fac_brim06_ctn_01": "christina_brim6_01b", "fac_brim06_ctn_02": "christina_brim6_02b",
    "fac_brim06_jck_01": "jackswift_brim6_01", "fac_brim06_jck_02": "jackswift_brim6_02",
    "fac_brim06_jck_03": "jackswift_brim6_03", "fac_brim06_jck_04": "jackswift_brim6_04",
    "fac_brim06_kng_01": "sbar_brim6_01", "fac_brim06_kng_02": "sbar_brim6_02", "fac_brim06_kng_03": "sbar_brim6_03",
    "fac_brim06_mrk_01": "mrkelley_brim6_01a", "fac_brim06_mrk_02": "mrkelley_brim6_02",
    "fac_brim06_mrk_03": "mrkelley_brim6_03", "fac_brim06_mrk_04": "mrkelley_brim6_04",
    "fac_brim06_sev_01": "jasoncornet_brim6_01a", "fac_brim06_sev_02": "jasoncornet_brim6_02b",
    "fac_brim06_sev_03": "jasoncornet_brim6_03a", "fac_brim4_ntl_01": "natalie_brim4_01",
    "fac_core_katie_01": "katie_mine_01", "fac_core_katie_02": "katie_mine_02", "fac_core_katie_04": "katie_mine_04",
    "fac_traincar_cls_01": "grady_train_01", "fac_traincar_cls_02": "grady_train_02a",
    "fac_traincar_cls_03": "grady_train_03a", "fac_traincar_np1_01": "jeb_train_01",
    "fac_traincar_np1_02": "jeb_train_02", "fac_traincar_np1_03": "jeb_train_03",
    "fac_traincar_np2_01": "mat_train_01", "fac_traincar_np3_01": "san_train_01",
    "fac_traincar_np3_02": "san_train_02", "fac_traincar_np3_03": "san_train_03",
    "fac_traincar_npa_01": "ab_train_01", "fac_traincar_npa_02": "ab_train_02", "fac_traincar_npa_03": "ab_train_03a",
    "fac_traincar_npa_04": "ab_train_04b", "fac_traincar_npb_01": "claramay_traincar1",
    "fac_traincar_npb_02": "claramay_traincar2", "fac_traincar_npb_03": "claramay_traincar3",
    "fac_traingood_engineer_01": "rail_ingame2a_plii", "fac_traingood_engineer_02": "cr_railroaded_06a",
    "lvl_barfight_pupshow_01": "11_saloon_open1_plii", "lvl_barfight_pupshow_03": "11_saloon_ingame2_plii",
    "lvl_bomb_pupshow_01": "06_rogue_open02_plii", "lvl_bomb_pupshow_02": "06_rogue_ingame1a_plii",
    "lvl_bomb_pupshow_03": "06_rogue_ingame1b_plii", "lvl_bomb_pupshow_04": "06_rogue_ingame02_plii",
    "lvl_bomb_pupshow_05": "06_rogue_close01_plii", "lvl_bridge_pupshow_02": "12_traitor_ingame_01_plii",
    "lvl_bridge_pupshow_03": "traitor_ingame02_plii", "lvl_cemetery_pupshow_01": "ghosttown_ingame03_plii",
    "lvl_cemetery_pupshow_02": "ghosttown_close01_plii", "lvl_coach_pupshow_01": "warwagon_open01_plii",
    "lvl_core_pupshow_01": "15_redwolfmine_ingame05_plii", "lvl_corenew_pupshow_01": "15_redwolfmine_close01_plii",
    "lvl_corenew_pupshow_02": "15_redwolfmine_close02_plii", "lvl_fort_pupshow_01": "fort_open01_plii",
    "lvl_fort_pupshow_02": "fort_ingame01_plii", "lvl_fort_pupshow_03": "fort_close01_plii",
    "lvl_ghost_pupshow_01": "08_carnivallife_open01_plii", "lvl_ghost_pupshow_02": "08_carnivallife_ingame01_plii",
    "lvl_ghost_pupshow_04": "08_carnivallife_ingame02_plii", "lvl_ghost_pupshow_05": "08_carnivallife_close01_plii",
    "lvl_gunsmoke_pupshow_01": "ghosttown_open02_plii", "lvl_gunsmoke_pupshow_02": "07_ghost_ingame01_plii",
    "lvl_gunsmoke_pupshow_03": "ghosttown_ingame02_plii", "lvl_hng_pupshow_01": "02_bounty_open1a_plii",
    "lvl_hng_pupshow_02": "02_bounty_open1b_plii", "lvl_hng_pupshow_03": "02_bounty_ingame02_plii",
    "lvl_hng_pupshow_04": "02_bounty_ingame03_plii", "lvl_hng_pupshow_05": "02_bounty_close01_plii",
    "lvl_mans_pupshow_01": "20_siege_open_ab_plii", "lvl_mans_pupshow_02": "20_siege_ingame01_plii",
    "lvl_mans_pupshow_04": "20_siege_ingame03_plii", "lvl_mans_pupshow_05": "20_siege_ingame03a_plii",
    "lvl_mansinta_pupshow_01": "20_siege_ingame04_plii", "lvl_mansinta_pupshow_02": "20_siege_ingame05_plii",
    "lvl_mansintb_pupshow_01": "20_siege_ingame06_plii", "lvl_mansintb_pupshow_02": "20_siege_ingame07abc_plii",
    "lvl_mansintb_pupshow_03": "20_siege_ingame08_plii", "lvl_mansintb_pupshow_04": "xtra_pupshow_plii",
    "lvl_mansroof_pupshow_01": "20_siege_ingame09_plii", "lvl_mansroof_pupshow_02": "20_siege_ingame10_plii",
    "lvl_mansroof_pupshow_03": "20_siege_ingame11_plii", "lvl_perfnew_pupshow_01": "01_bull_open01_plii",
    "lvl_perfnew_pupshow_02": "01_bull_ingame1a_plii", "lvl_perfnew_pupshow_03": "01_bull_close_plii",
    "lvl_perfnew_pupshow_04": "01_bull_close2_plii", "lvl_ranch_pupshow_01": "10_rangewar_open01_plii",
    "lvl_ranch_pupshow_03": "rangewar_close01_plii", "lvl_royale_pupshow_01": "battleroyale_ingame01_plii",
    "lvl_roydusk_pupshow_01": "battleroyale_ingame02_plii", "lvl_royfinal_pupshow_01": "battleroyale_ingame03ab_plii",
    "lvl_royfinal_pupshow_03": "battleroyale_close01_plii", "lvl_sher70_pupshow_02": "03_uglyfight_ingame_02_plii",
    "lvl_sher70_pupshow_03": "03_uglyfight_ingame_03_plii", "lvl_sher70_pupshow_04": "03_uglyfight_ingame_04_plii",
    "lvl_sher70_pupshow_06": "03_uglyfight_ingame_06_plii", "lvl_shernite_pupshow_01": "trickortreat_open01_plii",
    "lvl_shernite_pupshow_02": "trickortreat_ingame01_plii", "lvl_shernite_pupshow_03": "trickortreat_ingame02_plii",
    "lvl_shernite_pupshow_04": "trickortreat_close_01_plii", "lvl_shernite_pupshow_05": "09_shernite_ingm_add01_plii",
    "lvl_shernite_pupshow_06": "09_shernite_ingm_add02_plii",
    "lvl_shernite_pupshow_07": "09_shernite_ingm_add03_plii", "lvl_theater_pupshow_02": "11_saloon_ingame3_plii",
    "lvl_theater_pupshow_03": "11_saloon_ingame4_plii", "lvl_tomb_pupshow_01": "brim_open_01_plii",
    "lvl_tomb_pupshow_02": "battleroyale_open01_plii",
    "lvl_traincar_pupshow_01": "rail_open1a_plii",
    "lvl_trainend_pupshow_01": "18_line_ingame_plii", "lvl_trainend_pupshow_02": "18_line_close_new_plii",
}


WHERE = {"core": "Jail", "duel": "Duel", "nite": "Sheriff, by night", "traincar": "Train car", "traingood": "Railroaded"}


def face_owner(track):
    """The character code a facial track is of: BarmanFacial -> own01, srd01Facial -> srd01, kngFacial1 -> kng."""
    t = re.sub("(?i)facial.*", "", track).lower()
    return FACES.get(t, t)


def face_title(show):
    """fac_brim02_ctn_01 -> "Tombstone, chapter 2: ctn 1"."""
    p = show.split("_")
    if len(p) < 4:
        return show
    m = re.match(r"brim0?(\d)", p[1])
    return "%s: %s %s" % ("Tombstone, chapter " + m.group(1) if m else WHERE.get(p[1], p[1]), p[2], p[3].lstrip("0"))


def name_of(level):
    return NAMES.get(level) or level.replace("lvl_", "").capitalize()


def place_of(show):
    """(the level's name or "", a pattern for its pieces, what to say about it)"""
    pre = show.split("_pupshow")[0]
    if show in PLACES:
        return PLACES[show]
    if pre in PLACES:
        return PLACES[pre]
    if not show.startswith("lvl_"):
        return "", "", "A talking face, not a scene: it has no place."
    return pre, "", ""


def group_of(show):
    """The level a show is listed under."""
    pre = show.split("_pupshow")[0]
    if not pre.startswith("lvl_"):
        return "fac"
    got = PLACES.get(show) or PLACES.get(pre)
    if pre == "lvl_station":                               # filmed in a missing level; it is the end of Railroaded
        return "lvl_traingood"
    if pre == "lvl_tng":
        return "lvl_woods"
    if pre == "lvl_theater":                               # the Saloon's other half
        return "lvl_barfight"
    return got[0] or pre if got else pre


def put_tracks(tracks, data, new):
    """The motion with whole tracks replaced: {track: bytes of f32, frames x its values}."""
    per = sum(c for _t, c in tracks)
    frames = (len(data) - HEADER) // (4 * per)
    a = array.array("f")
    a.frombytes(data[HEADER:HEADER + 4 * per * frames])
    o = 0
    for t, c in tracks:
        if t in new and len(new[t]) == 4 * c * frames:
            b = array.array("f", new[t])
            for k in range(frames):
                a[k * per + o:k * per + o + c] = b[k * c:(k + 1) * c]
        o += c
    return data[:HEADER] + a.tobytes() + data[HEADER + 4 * per * frames:]


def default_cast(tracks):
    """A cast for a show shipped without its .csv (barfight_06): Red the player, the others under their codes."""
    rows = ["Actor,Name,Type,Skeleton"]
    for n, c in tracks:
        low = n.lower()
        who = "Player 1" if low.startswith("srd") else re.sub("(?i)facial.*", "", n)
        if n == "camera":
            continue
        if "facial" in low:
            rows.append("%s,%s,Facial," % (n, who))
        elif low.endswith("_anim"):
            rows.append("%s,zone_%s_01,Zone," % (n, n))
        elif c > 12:
            rows.append("%s,%s,Character," % (n, who))
        elif low.startswith("ptl"):
            rows.append("%s,ptl_lod_01,model,ptl" % n)
    return "\r\n".join(rows) + "\r\n"


def parse_cast(text):
    """{track name: (display name, type, skeleton)} from the show's .csv."""
    out = {}
    for line in text.splitlines()[1:]:
        cells = [c.strip() for c in line.split(",")]
        if len(cells) >= 3 and cells[0]:
            out[cells[0]] = (cells[1], cells[2].lower(), cells[3] if len(cells) > 3 else "")
    return out


def kind_of(name, count, cast):
    t = cast.get(name, ("", "", ""))[1]
    if name == "camera":
        return "camera"
    if t == "zone" or name.endswith("_anim"):
        return "zone"
    if t == "model" or (count < 60 and t != "character" and "facial" not in name.lower()):
        return "prop"                                      # a gun has joints as well: 9 values, not a person
    if t == "character" or (count >= 60 and (count - 3) % 3 == 0 and "facial" not in name.lower()):
        return "character"
    if t == "facial" or "facial" in name.lower():
        return "facial"
    if t == "zone" or name.endswith("_anim"):
        return "zone"
    return "prop"


def header(data):
    if len(data) < HEADER or data[:4] != MAGIC:
        raise PupError("not an .iani (SIA0)")
    _m, tracks, fps, frames = struct.unpack_from("<4sIfI", data, 0)
    return tracks, fps, frames


def _entries(disc, archive, ext):
    try:
        return {e.name: e for e in disc.archive(archive) if e.ext.lower() == ext}
    except Exception:                                      # noqa: BLE001
        return {}


def list_shows(disc):
    """Every show with motion on this disc: [{show, frames, fps, seconds, tracks: [{name, floats, kind, actor}]}]."""
    motion = _entries(disc, MOTION_ARCHIVE, "iani")
    pups = _entries(disc, TRACK_ARCHIVE, "pup")
    out = []
    for iname in sorted(motion):
        show = iname[:-5]
        if show + ".pup" not in pups:
            continue
        try:
            tracks = parse_pup(disc.read(TRACK_ARCHIVE, show + ".pup"))
        except Exception:                                  # noqa: BLE001
            continue
        try:
            cast = parse_cast(disc.read(TRACK_ARCHIVE, show + ".csv").decode("latin-1"))
        except Exception:                                  # noqa: BLE001
            cast = {}
        per = sum(c for _n, c in tracks)
        size = motion[iname].size_full
        frames = (size - HEADER) // (4 * per) if per else 0
        out.append(dict(show=show, level=group_of(show), frames=frames, fps=30.0, seconds=round(frames / 30.0, 1),
                        tracks=[dict(name=n, floats=c, kind=kind_of(n, c, cast),
                                     actor=cast.get(n, ("", "", ""))[0]) for n, c in tracks]))
    return out


_cache = {}


def load(disc, show):
    """(tracks, frames, fps, float array) for a show, the last two shows kept."""
    if show in _cache:
        return _cache[show]
    tracks = parse_pup(disc.read(TRACK_ARCHIVE, show + ".pup"))
    data = disc.read(MOTION_ARCHIVE, show + ".iani")
    _n, fps, frames = header(data)
    per = sum(c for _t, c in tracks)
    have = (len(data) - HEADER) // (4 * per)
    frames = min(frames, have)
    a = array.array("f")
    a.frombytes(data[HEADER:HEADER + 4 * per * frames])
    if len(_cache) >= 2:
        _cache.pop(next(iter(_cache)))
    _cache[show] = (tracks, frames, fps, a)
    return _cache[show]


def track_values(disc, show, track):
    """(float count, frames, fps, [frame][count] flat list) of one track."""
    tracks, frames, fps, a = load(disc, show)
    per = sum(c for _t, c in tracks)
    off = 0
    for name, count in tracks:
        if name == track:
            break
        off += count
    else:
        raise PupError("%s has no track %r" % (show, track))
    flat = array.array("f")
    for k in range(frames):
        b = k * per + off
        flat.extend(a[b:b + count])
    return count, frames, fps, flat


def values_of(tracks, data, track):
    """track_values, of motion at hand (edited)."""
    _n, fps, frames = header(data)
    per, off = sum(c for _t, c in tracks), 0
    for name, count in tracks:
        if name == track:
            break
        off += count
    else:
        raise PupError("the show has no track %r" % track)
    frames = min(frames, (len(data) - HEADER) // (4 * per))
    flat = array.array("f")
    for k in range(frames):
        b = HEADER + 4 * (k * per + off)
        flat.frombytes(data[b:b + 4 * count])
    return count, frames, fps, flat


def raw_anim(count, frames, flat):
    """The game's uncompressed `.anim` (see animraw.py): 17-byte header, f32[frames][channels]."""
    head = struct.pack("<4sIIIB", b"\0\0\0\0", frames, count, 0, 0)
    return head + flat.tobytes()


def clip_name(track, show):
    return "%s%s%s.anim" % (track, SEP, show)


def split_clip(clip):
    stem = clip[:-5] if clip.lower().endswith(".anim") else clip
    if SEP not in stem:
        raise PupError("%r is not a puppet show clip" % clip)
    track, show = stem.split(SEP, 1)
    return track, show
