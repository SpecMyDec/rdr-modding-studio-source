"""The dead of a cutscene (2026-12-16, the user's find): the movie of the Saloon's ending has a dancer slumped at the wall, a
man on his back by the table, another bent over it, two more at the back. They were posed for the recording; the show has
no tracks of them. The theater still lists them as actors (dancinggirl1, tackle, amigo1 ...), so they are put in the show
as performers who hold one pose: lying ones are taken from the game's other cutscenes, sitting ones made here, the places
read off the movie through the show's own camera.

A person's track is the root's place, its turn, then three angles a bone (radians; Ry*Rz*Rx) in the order of the .skel;
they look down -z, a hip bends forward with +x, a knee back with -x."""
import math
import re

# the PS2 too (2026-12-17, the user: "do the Saloon dead bodies"): its 15 places hold the show's 4 and these 5;
# their files are in BARFIGHT.DAT (models) and SWAT.DAT (pictures)
PS2 = True       # seen in the game 2026-12-18 (all five); needs ps2_files to write their held poses into the PS2 .iani too

# movie: [(track, the theater's name for them, (x, y, z), turn added (degrees),
#          a pose: {bone: degrees} or (show, its track, the skeleton it is for, frame), the shots they are seen in: None all)]
CAST = {"saloon06": [
    ("ctn01", "dancinggirl1", (11.57, -2.29, -9.45), -92.0, {
        "root": (8, 0, 0), "spine_01": (-5, 0, 0), "spine_02": (-5, 0, 0), "neck_01": (-31, 0, 0), "head": (-31, 0, 0),
        "hip_l": (80, 0, -3), "hip_r": (80, 0, 3), "knee_l": (-5, 0, 0), "knee_r": (-5, 0, 0), "ankle_l": (-10, 0, 0),
        "ankle_r": (-10, 0, 0), "shoulder_l": (-14, 0, -8), "shoulder_r": (-14, 0, 8), "elbow_l": (14, 0, 0), "elbow_r": (14, 0, 0),
        "wrist_l": (-60, 0, 0), "wrist_r": (-60, 0, 0)}, None),
    ("tck01", "tackle", (15.62, -2.36, -7.40), 48.0, {
        "root": (90, 86, 0), "neck_01": (6, 22, 0), "head": (4, 34, 0), "shoulder_l": (-13, 0, -104), "elbow_l": (10, 0, 0),
        "shoulder_r": (-5, 0, 14), "elbow_r": (5, 0, 0), "hip_l": (-2, 0, -5), "hip_r": (-4, 0, 9), "knee_l": (-3, 0, 0),
        "knee_r": (-6, 0, 0)}, None),
    ("amg01", "amigo1", (16.90, -1.70, -8.38), 5.0, {
        "root": (-82, 0, 0), "spine_01": (-8, 0, 0), "spine_02": (-8, 0, 0), "neck_01": (0, 25, 0), "head": (0, 25, 0),
        "hip_l": (55, 6, -10), "hip_r": (61, 0, 8), "knee_l": (-8, 0, 0), "knee_r": (-6, 0, 0), "ankle_l": (-14, 0, 0),
        "ankle_r": (-14, 0, 0), "shoulder_l": (172, 0, -25), "shoulder_r": (165, 0, 25), "elbow_l": (15, 0, 0),
        "elbow_r": (25, 0, 0)}, (8,)),
    ("amg02", "amigo2", (19.9, -2.33, -5.4), 0.0, ("lvl_tomb_pupshow_06", "srd", "srd", 80), None),
    ("ncb01", "normalcowboy1", (15.5, -2.08, -1.0), 8.0, {
        "root": (14, 0, 0), "spine_01": (-6, 0, 0), "spine_02": (-6, 0, 0), "neck_01": (-20, 0, 9), "head": (-20, 0, 9),
        "hip_l": (66, 0, -24), "hip_r": (66, 0, 24), "knee_l": (-18, 0, 0), "knee_r": (-18, 0, 0), "ankle_l": (-25, 0, 0),
        "ankle_r": (-25, 0, 0), "shoulder_l": (-6, 0, -16), "shoulder_r": (-6, 0, 16), "elbow_l": (20, 0, 0), "elbow_r": (20, 0, 0),
        "wrist_l": (-40, 0, 0), "wrist_r": (-40, 0, 0)}, None)]}


def _names(skel):
    from .skeleton import parse
    return [b.name for b in parse(skel)[2]]


def _row(get, motion, code, place, turn, pose):
    """One frame of a person's track. get(file); motion(show): its .iani."""
    import array
    from . import pupshow as P
    mine = _names(get(code + ".skel"))
    at = {n: 3 + 3 * i for i, n in enumerate(mine)}
    row = [0.0] * (3 + 3 * len(mine))
    if isinstance(pose, dict):
        for n, deg in pose.items():
            row[at[n]:at[n] + 3] = [math.radians(v) for v in deg]
    else:
        show, track, skel, frame = pose
        tracks, data = P.parse_pup(get(show + ".pup")), motion(show)
        per, o = sum(c for _t, c in tracks), 0
        for t, c in tracks:
            if t == track:
                break
            o += c
        a = array.array("f")
        a.frombytes(data[P.HEADER + 4 * (per * frame + o):P.HEADER + 4 * (per * frame + o + c)])
        for i, n in enumerate(_names(get(skel + ".skel"))):
            if n in at and 6 + 3 * i <= c:
                row[at[n]:at[n] + 3] = a[3 + 3 * i:6 + 3 * i]
    row[:3] = place
    row[4] += math.radians(turn)
    return [round(float(v), 5) for v in row]


def cast(movie, get, motion):
    """[(track, name, [the frame it holds], shots or None)] for the movie; those whose files are there."""
    out = []
    for track, name, place, turn, pose, shots in CAST.get(movie, ()):
        out.append((track, name, _row(get, motion, re.sub(r"\d+$", "", track), place, turn, pose), shots))
    return out
