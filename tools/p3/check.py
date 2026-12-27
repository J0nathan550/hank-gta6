"""Independent check of the saved work file. blender --background --factory-startup work/Hank_work.blend --python tools/p3/check.py"""
import json
import os
import sys

import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *  # noqa: E402,F403

here = os.path.dirname(bpy.data.filepath)
arm = bpy.data.objects["HankGameSkeleton"].data
sk = json.load(open(os.path.join(here, "hank_skeleton.json")))
bones, W = game_skeleton()
bad, parts = [], [o for o in bpy.data.objects if o.type == "MESH"]
for o in parts:
    names = [g.name for g in o.vertex_groups]
    for v in o.data.vertices:
        w = [g.weight for g in v.groups if g.weight > 0]
        if not 1 <= len(w) <= 4 or abs(sum(w) - 1) > 1e-4:
            bad.append((o.name, v.index, len(w), sum(w)))
    if set(names) - {b.name for b in arm.bones}:
        bad.append((o.name, "group without bone"))
    if max(abs(x - y) for a, b in zip(o.matrix_world, np.eye(4)) for x, y in zip(a, b)) > 1e-6:
        bad.append((o.name, "object is moved or scaled"))
place = max(np.abs(np.array(b.head_local) - g2w(sk["joints"][b.name])).max() for b in arm.bones)
move = [(b["n"], float(np.linalg.norm(np.array(sk["joints"][b["n"]]) - W[i][:3, 3]))) for i, b in enumerate(bones)]
fixed = {n: d for n, d in move if n in ("SKEL_ROOT", "SKEL_Pelvis")}
print("P3 CHECK parts", len(parts), "vertices with bad weights or parts with faults", len(bad), bad[:5], "bone place error m", float(place))
print("P3 CHECK all joints finite", bool(np.isfinite([sk["joints"][b["n"]] for b in bones]).all()), "of", len(bones), "root/pelvis moved by", fixed,
      "furthest moved", sorted(move, key=lambda x: -x[1])[:4])
print("P3 CHECK separate cloth parts", [n for n in ("Trench_Coat", "Bandana_TOP", "Bandana_BOT") if n in bpy.data.objects],
      "left-over constraints/drivers", sum(len(o.constraints) for o in bpy.data.objects), "cloth modifiers", sum(m.type == "CLOTH" for o in parts for m in o.modifiers))
