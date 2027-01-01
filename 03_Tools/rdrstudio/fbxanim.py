"""FBX animations into the Animations tab's Blender round trip (2026-12-17, the user: "Add an option to import fbx
animations to the Animations Blender Round Trip option").

FBX is a closed, many-versioned format; Blender reads it well. So an .fbx goes through Blender in the background
(no window, factory settings): its armature's animation is sampled at the clip's own rate for exactly the clip's
number of keys (held on its last pose when shorter, cut when longer) and written as BVH. That BVH is then put in
the order of the clip's own BVH (the one Export BVH writes), joint by NAME: the BVH import reads joints by their
place in the file, and Blender writes them in its own order. A joint the FBX does not have keeps the clip's
motion. The result goes through the ordinary BVH import (its check, its report, Write it).

Round trip: Export BVH (or Export animation with current model) -> Blender -> animate -> File > Export > FBX
(Armature, Bake Animation) -> Import .bvh / .fbx. The FBX's rest pose has to be the game's (an armature that came
from the Studio's export); a rig of another program (Mixamo ...) is not retargeted here.
"""
import glob
import json
import os
import re
import shutil
import subprocess
import tempfile


class FbxError(Exception):
    pass


def find_blender():
    """blender.exe: RDR_BLENDER, the newest Blender Foundation install, Steam's, or on the PATH."""
    env = os.environ.get("RDR_BLENDER")
    if env and os.path.isfile(env):
        return env
    if os.name != "nt":
        from . import system
        return (system.blenders() or [None])[0]
    found = []
    for root in (os.environ.get("ProgramFiles", r"C:\Program Files"), os.environ.get("ProgramFiles(x86)", "")):
        if root:
            found += glob.glob(os.path.join(root, "Blender Foundation", "Blender*", "blender.exe"))

    def ver(p):
        m = re.search(r"Blender\s*([\d.]+)", p)
        return [int(x) for x in m.group(1).split(".") if x.isdigit()] if m else [0]
    if found:
        return max(found, key=ver)
    for p in (r"C:\Program Files (x86)\Steam\steamapps\common\Blender\blender.exe",
              r"C:\Program Files\Steam\steamapps\common\Blender\blender.exe"):
        if os.path.isfile(p):
            return p
    return shutil.which("blender")


# run inside Blender: <fbx> <clip.bvh> <out.bvh> <keys> <fps> <report.json>
# The clip's own BVH is loaded as the armature written out (its bones, order and rest are the round trip's); each of
# its bones takes the FBX bone of the same name's move from that bone's rest, in world space -- so bone rolls, the
# FBX's axes and a centimetre scale all cancel. A bone the FBX has not keeps the clip's own motion.
SCRIPT = r"""
import bpy, sys, json, math, re
from mathutils import Matrix
a = sys.argv[sys.argv.index("--") + 1:]
fbx, ref, out, keys, fps, rep = a[0], a[1], a[2], int(a[3]), float(a[4]), a[5]
new = len(a) > 6 and a[6] == "new"                       # a brand new clip: the FBX's own length, nothing kept
report = {}
def done(**kw):
    report.update(kw)
    json.dump(report, open(rep, "w"))
    sys.exit(0)
def norm(n):
    n = re.split(r"[:|]", n)[-1]
    return re.sub(r"\.\d{3}$", "", n).strip().lower()
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
try:
    bpy.ops.import_scene.fbx(filepath=fbx, use_anim=True)
except Exception as ex:
    done(error="Blender could not read the FBX: %s" % ex)
arms = [o for o in bpy.data.objects if o.type == "ARMATURE"]
if not arms:
    done(error="the FBX has no armature (skeleton)")
def act_of(o):
    return o.animation_data.action if o.animation_data and o.animation_data.action else None
src = max(arms, key=lambda o: (act_of(o) is not None, len(o.data.bones)))
act = act_of(src)
if act is None:
    done(error="the FBX's armature %s has no animation: in Blender's FBX export tick Bake Animation, and untick "
               "NLA Strips when the action is not in one" % src.name)
src_fps = sc.render.fps / (sc.render.fps_base or 1.0)
f0, f1 = act.frame_range
src_frames = int(round(f1 - f0)) + 1
if keys <= 0:
    keys = max(2, int(round((f1 - f0) / src_fps * fps)) + 1)
before = set(bpy.data.objects)
bpy.ops.import_anim.bvh(filepath=ref, global_scale=1.0, update_scene_fps=True, update_scene_duration=False)
dst = next(o for o in bpy.data.objects if o not in before and o.type == "ARMATURE")
by = {norm(b.name): b.name for b in src.data.bones}
order = [b.name for b in dst.data.bones]                 # parents first, as created
match = {n: by.get(norm(n)) for n in order}
matched = [n for n in order if match[n]]
# another program's humanoid (Unity's Hips / LeftUpperArm, Mixamo's LeftArm / LeftForeArm ...): RETARGETED onto the
# game's bones -- each bone's turn from its own rest, the two rests lined up (a T-pose's arms out onto the game's arms
# down), the two rigs turned to face the same way, the hips' travel scaled to the game's size (2026-12-18, the user's
# Fortnite dances: a few names matched by chance, "warped ... the head is backwards")
HUMAN = {"root": ["hips"], "spine_01": ["spinemid", "spine1", "spine"], "spine_02": ["upperchest", "chest", "spine2"],
         "neck_01": ["neck"], "head": ["head"]}
for sd, side in (("l", "left"), ("r", "right")):
    HUMAN.update({"clavicle_" + sd: [side + "shoulder"], "shoulder_" + sd: [side + "upperarm", side + "arm"],
                  "elbow_" + sd: [side + "lowerarm", side + "forearm"], "wrist_" + sd: [side + "hand"],
                  "hip_" + sd: [side + "upperleg", side + "upleg"], "knee_" + sd: [side + "lowerleg", side + "leg"],
                  "ankle_" + sd: [side + "foot"], "toe_" + sd: [side + "toes", side + "toebase"]})
    for i, (u, m) in enumerate((("proximal", "1"), ("intermediate", "2"), ("distal", "3")), 1):
        HUMAN["thumb_0%d_%s" % (i, sd)] = [side + "thumb" + u, side + "handthumb" + m]
        for f, (uf, mf) in enumerate((("index", "index"), ("middle", "middle"), ("ring", "ring"), ("little", "pinky")), 1):
            HUMAN["finger_%d%d_%s" % (f, i, sd)] = [side + uf + u, side + "hand" + mf + m]
AXIAL = ("root", "spine_01", "spine_02", "neck_01", "head")
src_by = {norm(b.name): b.name for b in src.data.bones}
hmatch = {}
for n, cs in HUMAN.items():
    if n in order:
        for c in cs:
            if c in src_by:
                hmatch[n] = src_by[c]
                break
retarget = len(matched) < len(order) / 2 and len(hmatch) >= 12 and "root" in hmatch
if retarget:
    matched = list(order)                                # every bone made: the mapped ones turn, the rest follow
if not matched:
    done(error="none of the FBX's bones (%s) is a bone of this clip (%s)" % (", ".join(list(by.values())[:8]),
                                                                           ", ".join(order[:8])))
# an RDR rig from another tool faces another way: the Blender add-on (io_rdr_revolver) builds characters facing -Y,
# this BVH faces +Y -- the same skeleton half a turn round, so its rest was taken for "not the game's" (33 cm off) and
# the motion came out wrong (2026-12-18, the user's Dance_Moves.fbx from the add-on). Turn the FBX about the up axis
# onto the clip's facing (left hip -> right hip lined up) and stand its root over the clip's, as a matrix (FACE) on its
# world matrices: the FBX importer keys the armature object itself, so moving the object would not stay.
FACE = Matrix.Identity(4)
if not retarget and "hip_l" in by and "hip_r" in by and "root" in by:
    from mathutils import Vector
    def _lr(o, l, r):
        v = o.matrix_world @ o.data.bones[l].head_local - o.matrix_world @ o.data.bones[r].head_local
        return Vector((v.x, v.y, 0.0))
    _s, _d = _lr(src, by["hip_l"], by["hip_r"]), _lr(dst, "hip_l", "hip_r")
    if _s.length > 1e-6 and _d.length > 1e-6:
        _ang = math.atan2(_s.x * _d.y - _s.y * _d.x, _s.x * _d.x + _s.y * _d.y)
        _R = Matrix.Rotation(_ang, 4, "Z")
        _off = (dst.matrix_world @ dst.data.bones["root"].head_local) - \
            (_R @ src.matrix_world @ src.data.bones[by["root"]].head_local)
        _off.z = 0.0
        FACE = Matrix.Translation(_off) @ _R
        report["turned_to_clip"] = round(math.degrees(_ang), 1)
# the clip's own poses (the bones the FBX has not keep them)
own, own_e, own_m = [], [], []
for k in range(keys):
    sc.frame_set(k + 1)
    own.append({n: dst.pose.bones[n].matrix_basis.copy() for n in order})
    own_e.append({n: dst.pose.bones[n].rotation_euler.copy() for n in order})
    own_m.append({n: dst.pose.bones[n].matrix.copy() for n in order})
dst_w = dst.matrix_world.copy()
dst_wi = dst_w.inverted()
rest_dst = {n: dst.data.bones[n].matrix_local.copy() for n in order}
if retarget:
    # the add-on's retarget (io_rdr_revolver retarget.py, shipped beside this script): bones matched by Unity /
    # Mixamo / Biped names, each RDR bone's rest lined up on its source bone's rest DIRECTION (from bone heads, so
    # a T-pose maps onto the game's arms-down pose without twisting the limbs), turns copied as world deltas, the
    # hips' travel scaled to the character, legs fitted with two-bone IK and planted feet locked (2026-12-18: my
    # own first retarget bent the arms the wrong way -- "It still looks wildly wrong")
    import importlib.util, os
    from mathutils import Vector
    spec = importlib.util.spec_from_file_location("rdr_retarget", os.path.join(os.path.dirname(rep), "rdr_retarget.py"))
    RT = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(RT)
    # the add-on copies each bone's world turn as it is, so both rigs must face the same way first: turn the FBX's
    # armature about the up axis onto the clip's (left hip -> right hip lined up), then make that turn its rest
    def flat(v):
        return Vector((v.x, v.y, 0.0))
    def lr(o, l, r):
        bl, br = o.data.bones.get(l), o.data.bones.get(r)
        if bl is None or br is None:
            return Vector()
        return flat(o.matrix_world @ bl.head_local - o.matrix_world @ br.head_local)
    lr_s = lr(src, hmatch.get("hip_l", ""), hmatch.get("hip_r", ""))
    lr_d = lr(dst, "hip_l", "hip_r")
    ang = 0.0 if lr_s.length < 1e-6 or lr_d.length < 1e-6 else \
        math.atan2(lr_s.x * lr_d.y - lr_s.y * lr_d.x, lr_s.x * lr_d.x + lr_s.y * lr_d.y)
    src.matrix_world = Matrix.Rotation(ang, 4, "Z") @ src.matrix_world
    for o in bpy.context.view_layer.objects:
        o.select_set(o == src)
    bpy.context.view_layer.objects.active = src
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    modes = {pb.name: pb.rotation_mode for pb in dst.pose.bones}   # the add-on turns them to quaternions
    try:
        rt_act, rt_rep = RT.retarget(bpy.context, dst, src, frame_range=(int(round(f0)), int(round(f1))),
                                     plant_feet=True)
    except Exception as ex:                               # noqa: BLE001
        done(error="the retarget onto the game's bones failed: %s" % ex)
    hmatch = dict(RT.match_bones(dst, src))
else:
    rest_src = {n: FACE @ src.matrix_world @ src.data.bones[match[n]].matrix_local for n in matched}
# which of the clip's own poses the FBX's rest is: the game's rest (a model's bind pose: the Studio's .glb), or one of
# the clip's frames (an armature alone exported from Blender takes its first frame as its rest) -- the FBX's moves are
# measured from it
def miss(c):
    return sum((c[n].translation - rest_src[n].translation).length for n in matched) / len(matched)
if retarget:
    ref_name, ref_miss, cands = "another rig's (retargeted onto the game's bones)", 0.0, None
else:
    cands = [("the game's rest pose", {n: dst_w @ rest_dst[n] for n in matched})]
    for k in range(keys):
        sc.frame_set(k + 1)
        cands.append(("the clip's frame %d" % (k + 1), {n: dst_w @ dst.pose.bones[n].matrix for n in matched}))
    ref_name, ref_w = min(cands, key=lambda c: miss(c[1]))
    ref_miss = miss(ref_w)
# each bone's axes, FBX -> clip: from the rest when the FBX's rest IS the game's (a model's bind pose); otherwise the
# FBX's armature is the round trip's own (bones with the clip armature's axes: Blender writes an armature alone with its
# pose at the time of export as its rest, so that rest says nothing) -- its world matrices are taken as they are
game_rest = (not retarget) and miss(cands[0][1]) < 0.01
K = {} if retarget else {n: (rest_src[n].inverted() @ (dst_w @ rest_dst[n])) if game_rest else Matrix.Identity(4)
                         for n in matched}
if game_rest:
    ref_name, ref_miss = "the game's rest pose (a bind pose)", 0.0
held = 0
frames = []
for k in range(keys):
    f = f0 + (k / fps) * src_fps
    if f > f1 + 1e-6:
        f = f1
        held += 1
    sc.frame_set(int(math.floor(f)), subframe=f - math.floor(f))
    pose = {}
    if retarget:
        for n in order:
            pose[n] = dst.pose.bones[n].matrix.copy()     # armature space, as the add-on's action posed it
    else:
        for n in matched:
            pw = FACE @ src.matrix_world @ src.pose.bones[match[n]].matrix
            pose[n] = dst_wi @ pw @ K[n]
    frames.append(pose)
# a bone the FBX moves as the clip does (within 1.5 degrees and 2 mm of its parent every frame) keeps the clip's own exact values:
# an FBX exporter simplifies its baked curves, and that wobble would otherwise read as an edit
kept = []
def local(mats, n):                                       # a bone relative to its parent (the parent's wobble left out)
    b = dst.data.bones[n]
    par = b.parent.name if b.parent else None
    if par is None:
        return mats[n]
    pm = mats.get(par)
    return (pm.inverted() @ mats[n]) if pm is not None else None
for n in ([] if new or retarget else matched):
    lim = 0.003 if dst.data.bones[n].parent is None else 0.002
    same = True
    for k in range(keys):
        a, b = local(frames[k], n), local(own_m[k], n)
        if a is None or a.to_quaternion().rotation_difference(b.to_quaternion()).angle >= math.radians(1.5) \
                or (a.translation - b.translation).length >= lim:
            same = False
            break
    if same:
        kept.append(n)
for n in kept:                                            # decided on the FBX's whole pose first, then taken out
    for k in range(keys):
        del frames[k][n]
if retarget:
    for pb in dst.pose.bones:                             # back to the clip's angles: the keys below are angles
        pb.rotation_mode = modes[pb.name]
act2 = bpy.data.actions.new("rdr_from_fbx")
dst.animation_data_create()
dst.animation_data.action = act2
for k in range(keys):
    arm = {}                                             # the armature-space matrix of each bone this frame
    for n in order:
        b = dst.data.bones[n]
        par = b.parent.name if b.parent else None
        if n in frames[k]:
            m = frames[k][n]
            if par:
                basis = (arm[par] @ rest_dst[par].inverted() @ rest_dst[n]).inverted() @ m
            else:
                basis = rest_dst[n].inverted() @ m
        else:
            basis = own[k][n]
            m = (arm[par] @ rest_dst[par].inverted() @ rest_dst[n] if par else rest_dst[n]) @ basis
        arm[n] = m
        pb = dst.pose.bones[n]
        loc, rot, _sc = basis.decompose()
        pb.location = loc
        # the angles nearest the clip's own at this frame: the same rotation can be written several ways, and the BVH
        # import compares angle by angle (a quaternion turned into angles made a held finger "move" 53 degrees)
        pb.rotation_euler = rot.to_euler(pb.rotation_mode if pb.rotation_mode not in ("QUATERNION", "AXIS_ANGLE")
                                         else "YZX", own_e[k][n])
        pb.keyframe_insert("location", frame=k + 1)
        pb.keyframe_insert("rotation_euler", frame=k + 1)
sc.frame_start, sc.frame_end = 1, keys
sc.render.fps, sc.render.fps_base = int(round(fps)), 1.0  # the keys' own rate (the clip's BVH set the scene to its own)
for o in bpy.context.view_layer.objects:
    o.select_set(o == dst)
bpy.context.view_layer.objects.active = dst
bpy.ops.export_anim.bvh(filepath=out, frame_start=1, frame_end=keys, global_scale=1.0, rotate_mode="NATIVE",
                        root_transform_only=True)
done(armature=src.name, matched=len(matched), bones=len(order), missing=[n for n in order if not match[n]],
     extra=sorted(set(by.values()) - set(match.values())), source_fps=src_fps, source_frames=src_frames, keys=keys,
     held=held, rest=ref_name, rest_miss=ref_miss, changed=[n for n in matched if n not in kept],
     retarget=bool(retarget), mapped=sorted(hmatch) if retarget else [])
"""


def to_bvh(fbx_bytes, clip_bvh, keys, fps, blender=None, timeout=300, new=False):
    """The FBX's armature animation on the clip's own BVH skeleton, sampled at fps for keys frames. -> (BVH text in
    Blender's joint order, report)."""
    blender = blender or find_blender()
    if not blender:
        raise FbxError("FBX needs Blender (it reads the file): install Blender, or set RDR_BLENDER to its "
                       "program (blender.exe) -- or export a .bvh from your program instead")
    from . import system
    tmp = tempfile.mkdtemp(prefix="rdr_fbx_")
    try:
        src, ref, out, rep, scr = (os.path.join(tmp, n) for n in ("in.fbx", "clip.bvh", "out.bvh", "report.json",
                                                                   "convert.py"))
        open(src, "wb").write(fbx_bytes)
        open(ref, "w", encoding="utf-8").write(clip_bvh)
        open(scr, "w", encoding="utf-8").write(SCRIPT)
        from .rdr_retarget_src import SRC as _RT
        open(os.path.join(tmp, "rdr_retarget.py"), "w", encoding="utf-8").write(_RT)
        try:
            subprocess.run([blender, "-b", "--factory-startup", "--python", scr, "--", src, ref, out, str(int(keys)),
                            "%g" % fps, rep] + (["new"] if new else []), capture_output=True, timeout=timeout,
                           creationflags=system.NO_WINDOW, env=system.outside_env())
        except subprocess.TimeoutExpired:
            raise FbxError("Blender took more than %d s on the FBX" % timeout)
        try:
            report = json.load(open(rep))
        except (OSError, ValueError):
            raise FbxError("Blender gave no answer on the FBX (%s)" % blender)
        if report.get("error"):
            raise FbxError(report["error"])
        if not os.path.isfile(out):
            raise FbxError("Blender wrote no BVH from the FBX")
        return open(out, encoding="utf-8", errors="replace").read(), report
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _norm(name):
    """A bone's name as both sides can agree on it: no namespace (mixamorig:, Armature|), no Blender .001."""
    n = re.split(r"[:|]", name)[-1]
    n = re.sub(r"\.\d{3}$", "", n)
    return n.strip().lower()


def _blocks(text):
    """[(name, channels_line_index)] of a BVH's joints in file order, the lines, the MOTION line index."""
    lines = text.replace("\r\n", "\n").split("\n")
    joints, name = [], None
    for i, l in enumerate(lines):
        t = l.strip().split()
        if not t:
            continue
        if t[0].upper() in ("ROOT", "JOINT"):
            name = " ".join(t[1:])
        elif t[0].upper() == "CHANNELS" and name is not None:
            joints.append((name, i))
            name = None
        elif t[0].upper() == "MOTION":
            return joints, lines, i
    raise FbxError("the BVH has no MOTION section")


def _rows(lines, mi):
    """(frame count, frame time line, [[floats]])."""
    rest = [l for l in lines[mi + 1:] if l.strip()]
    return rest[0], rest[1], [[float(x) for x in l.split()] for l in rest[2:]]


def remap(blender_bvh, clip_bvh, new=False):
    """Blender's BVH put in the clip's joint order, by name; the clip's own motion where the FBX lacks a joint.
    -> (text, {matched, missing, extra})."""
    bj, blines, bmi = _blocks(blender_bvh)
    cj, clines, cmi = _blocks(clip_bvh)
    bframes, btime, brows = _rows(blines, bmi)
    cframes, ctime, crows = _rows(clines, cmi)
    # columns of each joint in each file
    def cols(joints, lines):
        out, at = {}, 0
        for name, li in joints:
            n = int(lines[li].split()[1])
            out[name] = (at, at + n, lines[li].strip())
            at += n
        return out
    bcols, ccols = cols(bj, blines), cols(cj, clines)
    bymap = {_norm(n): n for n, _ in bj}
    matched, missing = [], []
    new_lines = list(clines[:cmi])
    plan = []
    for name, li in cj:
        src = bymap.get(_norm(name))
        if src is not None:
            a, b, decl = bcols[src]
            indent = re.match(r"\s*", clines[li]).group(0)
            new_lines[li] = indent + decl
            plan.append(("fbx", a, b))
            matched.append(name)
        else:
            a, b, _d = ccols[name]
            plan.append(("clip", a, b))
            missing.append(name)
    if not matched:
        raise FbxError("none of the FBX's bones (%s) is a bone of this clip's skeleton (%s): the FBX has to be on "
                       "the game's skeleton (export the clip from here, animate it in Blender, export that armature)"
                       % (", ".join(n for n, _ in bj[:8]), ", ".join(n for n, _ in cj[:8])))
    frames = len(brows) if new else len(crows)
    if new:
        cframes, ctime = "Frames: %d" % frames, btime            # the FBX's own length and rate
    out_rows = []
    for k in range(frames):
        br = brows[min(k, len(brows) - 1)] if brows else []
        row = []
        for kind, a, b in plan:
            row += (br[a:b] if kind == "fbx" else crows[min(k, len(crows) - 1)][a:b])
        out_rows.append(" ".join("%.6f" % v for v in row))
    used = {bymap.get(_norm(n)) for n in matched}
    extra = [n for n, _ in bj if n not in used]
    text = "\n".join(new_lines + ["MOTION", cframes, ctime] + out_rows) + "\n"
    return text, dict(matched=len(matched), missing=missing, extra=extra)


def clip_rate(clip_bvh):
    """(keys, fps) of the clip's own BVH."""
    _j, lines, mi = _blocks(clip_bvh)
    frames, ftime, rows = _rows(lines, mi)
    t = float(ftime.split(":", 1)[1])
    return len(rows), (1.0 / t if t > 0 else 30.0)
