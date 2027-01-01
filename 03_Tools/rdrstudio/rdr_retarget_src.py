"""The Blender add-on's retarget (io_rdr_revolver 0.31.4 retarget.py, its Blender UI left out) as text: fbxanim
writes it next to its Blender script and the script imports it inside Blender (bpy is not here). Keep in step with
RDR-ModTools/io_rdr_revolver/retarget.py."""

SRC = r'''"""Put an animation from another rig (an FBX from Unity, Mixamo, or the unity_anim_to_fbx converter; or another RDR
character) onto a Red Dead Revolver character's armature.

How: each RDR bone is matched to a source bone by name (Unity humanoid, Mixamo and common names; same names for
RDR to RDR). The RDR rig is first posed into the source's rest pose (arms hanging down -> the source's T-pose, bone
by bone, by turning each bone onto the source bone's direction), then every frame each matched bone gets the
source bone's turn away from its rest, in world space -- so the bones' own axes and rolls do not matter. Bones with
no match (pelvis, coattail ...) follow their parent. The hips' movement is scaled by the two rigs' hip heights;
"Keep feet planted" then bends the legs (two-bone IK) so the ankles follow the source's feet, scaled the same way,
and the feet keep the source's turn.

The result is a new action on the RDR armature, keyed every frame.
"""
import os
import re

import bpy
from mathutils import Matrix, Quaternion, Vector

SIDES = (('_l', 'left', 'l'), ('_r', 'right', 'r'))

# RDR bone (with {s} for _l/_r) -> source names, normalized (lower case, letters and digits only, {S} = left/right,
# {x} = l/r). The first a source has, and no earlier RDR bone took, wins; spine_02 is matched before spine_01.
CANDIDATES = [
    ('root', ['hips', 'pelvis', 'bip01pelvis', 'bippelvis']),
    ('spine_02', ['upperchest', 'spine2', 'chest', 'spine1', 'spine02', 'bip01spine2', 'bip01spine1']),
    ('spine_01', ['chest', 'spine1', 'spine', 'spine01', 'bip01spine1', 'bip01spine']),
    ('neck_01', ['neck', 'neck1', 'neck01', 'bip01neck']),
    ('head', ['head', 'bip01head']),
    ('clavicle{s}', ['{S}shoulder', 'clavicle{x}', '{x}clavicle', 'shoulder{x}', 'bip01{x}clavicle']),
    ('shoulder{s}', ['{S}upperarm', '{S}arm', 'upperarm{x}', '{x}upperarm', 'bip01{x}upperarm']),
    ('elbow{s}', ['{S}lowerarm', '{S}forearm', 'forearm{x}', 'lowerarm{x}', '{x}forearm', 'bip01{x}forearm']),
    ('wrist{s}', ['{S}hand', 'hand{x}', '{x}hand', 'bip01{x}hand']),
    ('thumb_01{s}', ['{S}thumbproximal', '{S}handthumb1', 'thumb01{x}', 'thumb1{x}', 'bip01{x}finger0']),
    ('thumb_02{s}', ['{S}thumbintermediate', '{S}handthumb2', 'thumb02{x}', 'thumb2{x}', 'bip01{x}finger01']),
    ('thumb_03{s}', ['{S}thumbdistal', '{S}handthumb3', 'thumb03{x}', 'thumb3{x}', 'bip01{x}finger02']),
    ('finger_11{s}', ['{S}indexproximal', '{S}handindex1', 'index01{x}', 'index1{x}', 'bip01{x}finger1']),
    ('finger_12{s}', ['{S}indexintermediate', '{S}handindex2', 'index02{x}', 'index2{x}', 'bip01{x}finger11']),
    ('finger_13{s}', ['{S}indexdistal', '{S}handindex3', 'index03{x}', 'index3{x}', 'bip01{x}finger12']),
    ('finger_21{s}', ['{S}middleproximal', '{S}handmiddle1', 'middle01{x}', 'middle1{x}', 'bip01{x}finger2']),
    ('finger_22{s}', ['{S}middleintermediate', '{S}handmiddle2', 'middle02{x}', 'middle2{x}', 'bip01{x}finger21']),
    ('finger_23{s}', ['{S}middledistal', '{S}handmiddle3', 'middle03{x}', 'middle3{x}', 'bip01{x}finger22']),
    ('finger_31{s}', ['{S}ringproximal', '{S}handring1', 'ring01{x}', 'ring1{x}', 'bip01{x}finger3']),
    ('finger_32{s}', ['{S}ringintermediate', '{S}handring2', 'ring02{x}', 'ring2{x}', 'bip01{x}finger31']),
    ('finger_33{s}', ['{S}ringdistal', '{S}handring3', 'ring03{x}', 'ring3{x}', 'bip01{x}finger32']),
    ('finger_41{s}', ['{S}littleproximal', '{S}handpinky1', 'pinky01{x}', 'pinky1{x}', 'little1{x}',
                      'bip01{x}finger4']),
    ('finger_42{s}', ['{S}littleintermediate', '{S}handpinky2', 'pinky02{x}', 'pinky2{x}', 'little2{x}',
                      'bip01{x}finger41']),
    ('finger_43{s}', ['{S}littledistal', '{S}handpinky3', 'pinky03{x}', 'pinky3{x}', 'little3{x}',
                      'bip01{x}finger42']),
    ('hip{s}', ['{S}upperleg', '{S}upleg', '{S}thigh', 'thigh{x}', 'upperleg{x}', '{x}thigh', 'bip01{x}thigh']),
    ('knee{s}', ['{S}lowerleg', '{S}leg', '{S}calf', '{S}shin', 'shin{x}', 'calf{x}', 'lowerleg{x}', '{x}calf',
                 'bip01{x}calf']),
    ('ankle{s}', ['{S}foot', 'foot{x}', '{x}foot', 'bip01{x}foot']),
    ('toe{s}', ['{S}toes', '{S}toebase', '{S}toe', 'toe{x}', 'toes{x}', '{x}toe0', 'bip01{x}toe0']),
]

# the bone each RDR bone points at, for the rest-pose match
AIM = {'spine_01': 'spine_02', 'spine_02': 'neck_01', 'neck_01': 'head'}
for _s, _S, _x in SIDES:
    AIM.update({f'clavicle{_s}': f'shoulder{_s}', f'shoulder{_s}': f'elbow{_s}', f'elbow{_s}': f'wrist{_s}',
                f'wrist{_s}': f'finger_21{_s}', f'thumb_01{_s}': f'thumb_02{_s}', f'thumb_02{_s}': f'thumb_03{_s}',
                f'hip{_s}': f'knee{_s}', f'knee{_s}': f'ankle{_s}', f'ankle{_s}': f'toe{_s}'})
    for _f in '1234':
        AIM[f'finger_{_f}1{_s}'] = f'finger_{_f}2{_s}'
        AIM[f'finger_{_f}2{_s}'] = f'finger_{_f}3{_s}'


# bones that copy only their turn away from the source's rest, not the source's rest direction: RDR collarbones slope
# down at rest while T-pose rigs have them level, so matching the direction would lift the shoulders into a constant
# shrug (the arms are copied on their own, so they still point the same way)
DELTA_ONLY = {'clavicle_l', 'clavicle_r'}


def norm(name):
    name = name.split(':')[-1].split('|')[-1]
    return re.sub(r'[^a-z0-9]', '', name.lower())


def is_rdr_rig(arm_ob):
    names = {b.name for b in arm_ob.data.bones}
    return {'root', 'spine_01', 'hip_l', 'knee_l', 'shoulder_l'} <= names


def match_bones(target, source):
    """{rdr bone: source bone} for the bones both have."""
    tnames = {b.name for b in target.data.bones}
    snames = [b.name for b in source.data.bones]
    if is_rdr_rig(source):
        return {n: n for n in tnames if n in set(snames)}
    by_norm = {}
    for n in snames:
        by_norm.setdefault(norm(n), n)
    used, out = set(), {}
    for pattern, cands in CANDIDATES:
        sides = SIDES if '{s}' in pattern else (('', '', ''),)
        for s, S, x in sides:
            rdr = pattern.format(s=s)
            if rdr not in tnames:
                continue
            for c in cands:
                src = by_norm.get(c.format(S=S, x=x))
                if src and src not in used:
                    out[rdr] = src
                    used.add(src)
                    break
    return out


def _rot(m):
    return m.to_3x3().normalized()


def _fcurves(action, ob):
    if hasattr(action, 'fcurves'):
        try:
            return action.fcurves
        except Exception:  # noqa: BLE001
            pass
    from bpy_extras import anim_utils
    return anim_utils.action_get_channelbag_for_slot(action, ob.animation_data.action_slot).fcurves


def _two_bone_ik(h, k, a, target, la, lb):
    """New knee and ankle positions for a leg hip h, knee k, ankle a reaching for target, the knee kept in its
    current bend plane."""
    ht = target - h
    d = max(min(ht.length, (la + lb) * 0.9995), abs(la - lb) * 1.001 + 1e-6)
    dirv = ht.normalized()
    hk = k - h
    bend = hk - dirv * hk.dot(dirv)
    if bend.length < 1e-6:
        return k, a
    bend.normalize()
    x = (la * la - lb * lb + d * d) / (2 * d)
    y = max(la * la - x * x, 0.0) ** 0.5
    return h + dirv * x + bend * y, h + dirv * d


def lock_feet(path, ground, lift=0.035, still=0.008, blend=4):
    """A foot's ankle path with its planted stretches pinned: where the ankle is within `lift` of its resting height
    and moving less than `still` a frame sideways (for 3 frames or more), it is held at that stretch's average spot,
    easing in and out over `blend` frames; then lightly smoothed (a 5-frame binomial). Takes out the small slides
    and shakes a planted foot picks up from the source. Returns (new path, frames locked)."""
    n = len(path)
    if n < 3:
        return list(path), 0
    speed = []
    for i in range(n):
        a, b = path[max(i - 1, 0)], path[min(i + 1, n - 1)]
        d = b - a
        speed.append((d.x * d.x + d.y * d.y) ** 0.5 / (min(i + 1, n - 1) - max(i - 1, 0)))
    contact = [path[i].z - ground < lift and speed[i] < still for i in range(n)]
    runs, i = [], 0
    while i < n:
        if contact[i]:
            j = i
            while j + 1 < n and contact[j + 1]:
                j += 1
            if j - i + 1 >= 3:
                runs.append((i, j, sum((path[k] for k in range(i, j + 1)), Vector()) / (j - i + 1)))
            i = j + 1
        else:
            i += 1
    out = []
    locked = 0
    for i in range(n):
        best_w, anchor = 0.0, None
        for a, b, spot in runs:
            dist = 0 if a <= i <= b else (a - i if i < a else i - b)
            if dist > blend:
                continue
            x = 1.0 - dist / (blend + 1)
            w = x * x * (3 - 2 * x)
            if w > best_w:
                best_w, anchor = w, spot
        if anchor is not None and best_w >= 1.0:
            locked += 1
        out.append(path[i].lerp(anchor, best_w) if anchor is not None else path[i].copy())
    kernel = (1, 4, 6, 4, 1)
    smooth = []
    for i in range(n):
        acc, ws = Vector(), 0
        for j, w in enumerate(kernel):
            k = min(max(i + j - 2, 0), n - 1)
            acc += out[k] * w
            ws += w
        smooth.append(acc / ws)
    return smooth, locked


def retarget(context, target, source, action=None, frame_range=None, plant_feet=True, in_place=False, name=None):
    """Bake source's animation onto the RDR armature target as a new action. Returns (action, report lines)."""
    scene = context.scene
    if action is not None:
        source.animation_data_create()
        source.animation_data.action = action
    act = source.animation_data.action if source.animation_data else None
    if act is None:
        raise RuntimeError(f'{source.name} has no animation')
    f0, f1 = frame_range or (int(round(act.frame_range[0])), int(round(act.frame_range[1])))
    mapping = match_bones(target, source)
    if 'root' not in mapping:
        raise RuntimeError(f'No hips bone found in {source.name} (looked for Hips, pelvis ...)')
    tb = target.data.bones
    order = [b.name for b in tb]  # parents come before children in Blender's bone list
    parent = {b.name: (b.parent.name if b.parent else None) for b in tb}
    wt = target.matrix_world
    wt_rot_inv = _rot(wt).inverted()
    ws = source.matrix_world
    ws_rot = _rot(ws)

    # rests in target armature space
    t_rest = {n: _rot(tb[n].matrix_local) for n in order}
    t_head = {n: tb[n].head_local.copy() for n in order}
    s_rest = {}
    s_head = {}
    for t, s in mapping.items():
        sb = source.data.bones[s]
        s_rest[t] = wt_rot_inv @ ws_rot @ _rot(sb.matrix_local)
        s_head[t] = wt.inverted() @ (ws @ sb.head_local)

    # turn each matched RDR bone onto its source bone's rest direction (the RDR rig posed in the source's rest pose)
    align = {}
    for n in order:
        aim = AIM.get(n)
        if n in DELTA_ONLY:
            align[n] = Matrix.Identity(3)
            continue
        if n in mapping and aim in mapping:
            dt = (t_head[aim] - t_head[n])
            ds = (s_head[aim] - s_head[n])
            if dt.length > 1e-6 and ds.length > 1e-6:
                align[n] = dt.normalized().rotation_difference(ds.normalized()).to_matrix()
                continue
        p = parent[n]
        align[n] = align.get(p, Matrix.Identity(3)) if p and n != 'root' else Matrix.Identity(3)

    # sizes: hip heights above each armature's origin
    origin = wt.inverted() @ ws.translation
    t_hip_h = t_head['root'].z
    s_hip_h = (s_head['root'] - origin).z
    ratio = t_hip_h / s_hip_h if s_hip_h > 1e-4 else 1.0

    legs = []
    for s, _S, _x in SIDES:
        bones = (f'hip{s}', f'knee{s}', f'ankle{s}')
        if plant_feet and all(b in mapping for b in bones):
            legs.append(bones)

    # sample the source
    frames = list(range(f0, f1 + 1))
    keep_frame = scene.frame_current
    samples = []
    spb = source.pose.bones
    for f in frames:
        scene.frame_set(f)
        smp = {}
        for t, s in mapping.items():
            m = ws @ spb[s].matrix
            smp[t] = (wt_rot_inv @ _rot(m), wt.inverted() @ m.translation)
        samples.append(smp)
    scene.frame_set(keep_frame)

    # "In place": take away the hips' travel (the line from the first frame's spot to the last's) and centre what
    # is left (the sway) on the rest spot; the feet move with it
    shift = [Vector((0.0, 0.0, 0.0)) for _ in samples]
    if in_place and samples:
        a, b = samples[0]['root'][1], samples[-1]['root'][1]
        n = max(len(samples) - 1, 1)
        rest_xy = s_head['root']
        resid = [smp['root'][1] - a.lerp(b, i / n) for i, smp in enumerate(samples)]
        mean = sum(resid, Vector()) / len(resid)
        for i, smp in enumerate(samples):
            c = smp['root'][1] - (resid[i] - mean + rest_xy)
            shift[i] = Vector((c.x, c.y, 0.0))
    # the hips' path, lightly smoothed (5-frame binomial) when the legs are fitted: the knees bend by the hip-to-ankle
    # distance, so a shaky hip height shows up as twitching knees
    root_path = [(smp['root'][1] - shift[fi] - s_head['root']) * ratio for fi, smp in enumerate(samples)]
    if legs and len(root_path) > 4:
        rp = root_path
        root_path = [sum((rp[min(max(i + j - 2, 0), len(rp) - 1)] * w for j, w in enumerate((1, 4, 6, 4, 1))),
                         Vector()) / 16 for i in range(len(rp))]
    # where each ankle should be every frame: the source's ankle, scaled like the hips; planted stretches locked
    foot_path = {}
    locked = 0
    for hip, knee, ankle in legs:
        raw = [t_head[ankle] + (smp[ankle][1] - shift[fi] - s_head[ankle]) * ratio for fi, smp in enumerate(samples)]
        foot_path[ankle], n_locked = lock_feet(raw, t_head[ankle].z)
        locked += n_locked
    rot_keys = {n: [[], [], [], []] for n in order}
    loc_keys = [[], [], []]
    prev_q = {}
    for fi, smp in enumerate(samples):
        posed = {}
        for n in order:
            p = parent[n]
            if n in mapping:
                sr, _ = smp[n]
                posed[n] = sr @ s_rest[n].inverted() @ align[n] @ t_rest[n]
            elif p:
                posed[n] = posed[p] @ t_rest[p].inverted() @ t_rest[n]
            else:
                posed[n] = t_rest[n].copy()
        # root position: the source hips' movement, scaled
        root_pos = t_head['root'] + root_path[fi]

        def heads():
            pos = {}
            for n in order:
                p = parent[n]
                if p is None:
                    pos[n] = root_pos if n == 'root' else t_head[n].copy()
                else:
                    off = t_rest[p].inverted() @ (t_head[n] - t_head[p])
                    pos[n] = pos[p] + posed[p] @ off
            return pos

        if legs:
            pos = heads()
            for hip, knee, ankle in legs:
                target_pos = foot_path[ankle][fi]
                h, k, a = pos[hip], pos[knee], pos[ankle]
                k2, a2 = _two_bone_ik(h, k, a, target_pos, (k - h).length, (a - k).length)
                r_up = (k - h).normalized().rotation_difference((k2 - h).normalized()).to_matrix()
                posed[hip] = r_up @ posed[hip]
                k_now = h + r_up @ (k - h)
                a_now = k_now + r_up @ (a - k)
                r_low = (a_now - k_now).normalized().rotation_difference((a2 - k_now).normalized()).to_matrix()
                posed[knee] = r_low @ r_up @ posed[knee]
                # the ankle keeps its own (source) rotation: posed[ankle] is absolute already

        for n in order:
            p = parent[n]
            if p:
                basis = (t_rest[p].inverted() @ t_rest[n]).inverted() @ (posed[p].inverted() @ posed[n])
            else:
                basis = t_rest[n].inverted() @ posed[n]
            q = basis.to_quaternion()
            pq = prev_q.get(n)
            if pq is not None and pq.dot(q) < 0:
                q.negate()
            prev_q[n] = q
            for c in range(4):
                rot_keys[n][c].append(q[c])
        loc = t_rest['root'].inverted() @ (root_pos - t_head['root'])
        for c in range(3):
            loc_keys[c].append(loc[c])

    # write the action
    target.animation_data_create()
    new = bpy.data.actions.new(name or f'{target.name}_{act.name.split("|")[0]}')
    new.use_fake_user = True
    target.animation_data.action = new
    for pb in target.pose.bones:
        pb.rotation_mode = 'QUATERNION'
        pb.keyframe_insert('rotation_quaternion', frame=f0)
    target.pose.bones['root'].keyframe_insert('location', frame=f0)
    xs = [float(f) for f in frames]
    for fc in _fcurves(new, target):
        bone = fc.data_path.split('"')[1]
        if fc.data_path.endswith('location'):
            if bone != 'root':
                continue
            vals = loc_keys[fc.array_index]
        else:
            vals = rot_keys[bone][fc.array_index]
        fc.keyframe_points.clear()
        fc.keyframe_points.add(len(xs))
        fc.keyframe_points.foreach_set('co', [v for pair in zip(xs, vals) for v in pair])
        fc.keyframe_points.foreach_set('interpolation', [1] * len(xs))  # linear: every frame is keyed
        fc.update()
    scene.frame_start, scene.frame_end = f0, f1

    missing = [n for n, _ in CANDIDATES if '{s}' not in n and n not in mapping]
    for pattern, _ in CANDIDATES:
        if '{s}' in pattern:
            missing += [pattern.format(s=s) for s, _S, _x in SIDES if pattern.format(s=s) not in mapping]
    missing = [m for m in missing if m in tb]
    report = [f'{new.name}: {len(mapping)} bones matched, frames {f0}-{f1}, size x{ratio:.2f}'
              + (f', feet planted ({locked} foot-frames locked to the ground)' if legs else '')]
    if missing:
        report.append('Not in the source (they follow their parent): ' + ', '.join(missing))
    return new, report
'''
