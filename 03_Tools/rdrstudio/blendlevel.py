"""The 3D editor's level with every Studio object as a Blender project (2026-12-29, the user: "Give the option to export the model with
all studio objects, all organized in the collections in blender"). The page sends one .glb whose nodes carry their collection's path
(web/blenderexport.js); Blender, run in the background as for the .fbx animations, sorts them into nested collections, packs the
pictures and saves the .blend. Without Blender on the PC: the .glb and the same script, zipped."""
import glob
import io
import os
import re
import subprocess
import tempfile
import zipfile

from . import fbxanim


class BlendError(Exception):
    pass


# <level.glb> [<out.blend>]. By hand (no Blender found): open it in Blender's Scripting tab beside the .glb and press Run Script
SCRIPT = r'''# RDR Modding Studio: a level's .glb sorted into collections (Scripting tab > Open > this file > Run Script, in an empty scene)
import bpy, glob, os, sys
args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
if args:
    src = args[0]
    bpy.ops.wm.read_factory_settings(use_empty=True)
else:
    here = os.path.dirname(bpy.context.space_data.text.filepath)
    src = sorted(glob.glob(os.path.join(here, "*.glb")))[0]
before = set(bpy.data.objects)
bpy.ops.import_scene.gltf(filepath=src)
scene = bpy.context.scene
made, shown = {}, {}


def collection(path):
    if path in made:
        return made[path]
    up, _, name = path.rpartition("/")
    parent = collection(up) if up else scene.collection
    c = bpy.data.collections.new(name)
    parent.children.link(c)
    made[path] = c
    return c


count = 0
for o in [o for o in bpy.data.objects if o not in before]:
    path = o.get("rdr_collection")
    if not path:
        continue
    c = collection(path)
    for x in list(o.users_collection):
        x.objects.unlink(o)
    c.objects.link(o)
    shown[path] = shown.get(path, 0) or int(o.get("rdr_shown", 1))
    for k in ("rdr_collection", "rdr_shown"):
        if k in o:
            del o[k]
    if "/Volumes" in path or path.endswith("Ambience zones"):
        o.display_type = "WIRE"                           # (filled boxes would fog the whole view)
    if o.type == "EMPTY":
        o.empty_display_size = 0.5
    count += 1
for c in [c for c in bpy.data.collections if not c.objects and not c.children]:
    bpy.data.collections.remove(c)

# the light baked into the level's corners multiplied into its pictures; a laid-on shadow multiplies what is under it
for m in bpy.data.materials:
    if not m.use_nodes:
        continue
    nt = m.node_tree
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if not bsdf:
        continue
    for name in ("Specular IOR Level", "Specular"):
        if name in bsdf.inputs:
            bsdf.inputs[name].default_value = 0.0
    base = bsdf.inputs["Base Color"]
    if m.get("rdr_multiply"):
        mix = nt.nodes.new("ShaderNodeBsdfTransparent")
        out = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None)
        if base.is_linked:
            src_col = base.links[0].from_socket
            if m["rdr_multiply"] == 2:                        # the game's double modulate, on the picture's plain values
                steps = (("MULTIPLY", 2.0), ("POWER", 2.2))
                im = src_col.node.image if src_col.node.type == "TEX_IMAGE" else None
                if im:
                    im.colorspace_settings.name = "Non-Color"
                    if im.channels == 4 and min(im.pixels[:][3::4]) < 0.98:   # the Xbox maps' own: the shading is the alpha, full = as it is
                        src_col, steps = src_col.node.outputs["Alpha"], steps[1:]
                for op, val in steps:
                    n = nt.nodes.new("ShaderNodeVectorMath" if op == "MULTIPLY" else "ShaderNodeGamma")
                    if op == "MULTIPLY":
                        n.operation = op
                        n.inputs[1].default_value = (val, val, val)
                    else:
                        n.inputs[1].default_value = val
                    nt.links.new(src_col, n.inputs[0])
                    src_col = n.outputs[0]
            nt.links.new(src_col, mix.inputs["Color"])
        else:
            mix.inputs["Color"].default_value = base.default_value
        if out:
            nt.links.new(mix.outputs[0], out.inputs["Surface"])
        if hasattr(m, "surface_render_method"):
            m.surface_render_method = "BLENDED"
        elif hasattr(m, "blend_method"):
            m.blend_method = "BLEND"
    elif m.get("rdr_baked"):
        for n in nt.nodes:                                  # (some versions of the importer put it in themselves)
            if n.type in ("VERTEX_COLOR",):
                break
        else:
            col = nt.nodes.new("ShaderNodeVertexColor")
            mul = nt.nodes.new("ShaderNodeVectorMath")
            mul.operation = "MULTIPLY"
            if base.is_linked:
                nt.links.new(base.links[0].from_socket, mul.inputs[0])
            else:
                mul.inputs[0].default_value = base.default_value[:3]
            nt.links.new(col.outputs["Color"], mul.inputs[1])
            nt.links.new(mul.outputs[0], base)


# a shadow layer lies exactly in the ground it shades: 2 cm up as a delta, so its own coordinates stay the game's
for o in bpy.data.objects:
    if o.type == "MESH" and o.data.materials and all(m and m.get("rdr_multiply") for m in o.data.materials):
        o.delta_location.z = 0.02


def layer(lc, path):
    for c in lc.children:
        p = (path + "/" if path else "") + c.collection.name
        real = next((k for k, v in made.items() if v == c.collection), None)
        if real in shown and not shown[real]:
            c.hide_viewport = True                          # (the eye: as it was in the Studio; click it to see them)
        layer(c, p)


layer(bpy.context.view_layer.layer_collection, "")
for a in (s for w in bpy.data.screens for s in w.areas if s.type == "VIEW_3D"):
    for sp in a.spaces:
        if sp.type == "VIEW_3D":
            sp.shading.type = "MATERIAL"
            sp.clip_end = 5000
bpy.ops.file.pack_all()
print("RDR: %d objects in %d collections" % (count, len(made)))
if len(args) > 1:
    bpy.ops.wm.save_as_mainfile(filepath=args[1], compress=True)
'''

NOTE = """%s, from the RDR Modding Studio's 3D editor, with every Studio object.

The Studio found no Blender on this PC, so the sorting into collections is one step to do by hand:
  1. Blender: File > New > General, and delete what is in the scene.
  2. The Scripting tab > Open > "put in collections.py" (in this folder) > Run Script (the play arrow).
It brings the .glb in and sorts it. Then save it as a .blend.
"""


def blenders():
    """[(version, blender.exe)] on this PC, the newest first."""
    out = {}
    for root in (os.environ.get("ProgramFiles", r"C:\Program Files"), os.environ.get("ProgramFiles(x86)", "")):
        for p in glob.glob(os.path.join(root, "Blender Foundation", "Blender*", "blender.exe")) if root else []:
            m = re.search(r"Blender\s*([\d.]+)", p)
            out[m.group(1) if m else "?"] = p
    if os.name != "nt":
        from . import system
        for p in reversed(system.blenders()):
            m = re.search(r"blender-?([\d.]+\d)", p)
            out[m.group(1) if m else ""] = p
    if not out:
        p = fbxanim.find_blender()
        if p:
            out[""] = p
    return sorted(out.items(), key=lambda kv: [int(x) for x in re.findall(r"\d+", kv[0])], reverse=True)


def make(glb, name, version=None):
    """(bytes, file name, what was said): the .blend, or a .zip with the .glb and the script when there is no Blender."""
    if glb[:4] != b"glTF":
        raise BlendError("the level did not arrive whole")
    name = re.sub(r"[^\w\-]+", "_", name or "level").strip("_") or "level"
    have = blenders()
    exe = dict(have).get(version) or (have[0][1] if have else None)
    if not exe:
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr(name + ".glb", glb)
            z.writestr("put in collections.py", SCRIPT)
            z.writestr("READ ME.txt", NOTE % name)
        return b.getvalue(), name + "_blender.zip", "no Blender found"
    with tempfile.TemporaryDirectory(prefix="rdrblend", ignore_cleanup_errors=True) as tmp:
        src, out, py = (os.path.join(tmp, f) for f in (name + ".glb", name + ".blend", "sort.py"))
        with open(src, "wb") as f:
            f.write(glb)
        with open(py, "w", encoding="utf-8") as f:
            f.write(SCRIPT)
        from . import system
        system.runnable(exe)
        try:
            r = subprocess.run([exe, "--background", "--factory-startup", "--python-exit-code", "3", "--python", py, "--", src, out],
                               capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600,
                               creationflags=system.NO_WINDOW, env=system.outside_env())
        except subprocess.TimeoutExpired:
            raise BlendError("Blender took more than 10 minutes")
        if not os.path.isfile(out):
            tail = [ln for ln in (r.stdout + "\n" + r.stderr).splitlines() if ln.strip()][-4:]
            raise BlendError("Blender could not make the project: " + " / ".join(tail)[:600])
        said = next((ln[5:] for ln in r.stdout.splitlines() if ln.startswith("RDR: ")), "")
        with open(out, "rb") as f:
            return f.read(), name + ".blend", said
