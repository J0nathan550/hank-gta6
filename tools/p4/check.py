"""Load the finished GLB with Blender's own importer, check it, and take the same pictures as of the full model.
  blender --background --factory-startup --python tools/p4/check.py -- work/game/Hank.glb work/pictures [views]"""
import json
import os
import struct
import sys

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "p3")]
from common import FEET_Y, JASON_HEIGHT, game_skeleton  # noqa: E402
from look import VIEWS, pictures  # noqa: E402

glb, out = sys.argv[sys.argv.index("--") + 1:][:2]
glb = os.path.abspath(glb)
bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete()
raw = open(glb, "rb").read()
doc = json.loads(raw[20:20 + struct.unpack_from("<I", raw, 12)[0]])
bpy.ops.import_scene.gltf(filepath=glb, bone_heuristic="BLENDER")
ob = [o for o in bpy.data.objects if o.type == "MESH" and any(m.type == "ARMATURE" for m in o.modifiers)]
dg = bpy.context.evaluated_depsgraph_get()
low, high, faults = 9, -9, []
for o in ob:
    m = o.evaluated_get(dg).data
    p = np.array([o.matrix_world @ v.co for v in m.vertices])
    raw_ = np.array([o.matrix_world @ v.co for v in o.data.vertices])
    if np.abs(p - raw_).max() > 1e-4:
        faults.append(f"{o.name}: the skeleton moves it at rest")
    if o.name.startswith("Hank_Body"):
        low, high = p[:, 2].min(), p[:, 2].max()
    for v in o.data.vertices:
        w = [g.weight for g in v.groups if g.weight > 0]
        if not 1 <= len(w) <= 4 or abs(sum(w) - 1) > 1e-3:
            faults.append(f"{o.name}: weights of vertex {v.index}")
            break
    if not o.data.uv_layers:
        faults.append(f"{o.name}: no texture coordinates")
bones, W = game_skeleton()
own = json.load(open(os.path.join(os.path.dirname(glb), "..", "hank_skeleton.json")))["joints"]
nodes = {n["name"]: n for n in doc["nodes"]}
turned = [b["n"] for b in bones if max(abs(x - y) for x, y in zip(nodes[b["n"]]["rotation"], b["r"])) > 1e-6]
print("P4 CHECK meshes", len(ob), "triangles", sum(len(o.data.polygons) for o in ob), "height", round(float(high - low), 5), "want", round(JASON_HEIGHT, 5),
      "floor", round(float(low) , 5), "want", FEET_Y, "bones", len([b for b in bones if b["n"] in nodes]), "turned bones", len(turned), "faults", faults)
print("P4 CHECK images", [(i.name, tuple(i.size)) for i in bpy.data.images if i.size[0]], "separate cloth", [n for n in nodes if n in ("Trench_Coat", "Bandana_TOP", "Bandana_BOT")])
for o in bpy.data.objects:
    if o not in ob:
        o.hide_render = True
for m in bpy.data.materials:  # the original's own low shine; what the game adds is its own and can't be shown here
    for n in m.node_tree.nodes if m.node_tree else ():
        if n.type == "BSDF_PRINCIPLED":
            n.inputs["Specular IOR Level"].default_value = .1
pictures(out, "game", lift=FEET_Y)
