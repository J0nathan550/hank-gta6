"""Bend tests on the finished GLB. blender --background --factory-startup --python tools/p4/bend.py -- work/game/Hank.glb work/pictures"""
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "p3")]
from common import FEET_Y, game_skeleton  # noqa: E402

glb, out = (os.path.abspath(x) for x in sys.argv[sys.argv.index("--") + 1:][:2])
bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete()
bpy.ops.import_scene.gltf(filepath=glb, bone_heuristic="BLENDER")
arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
bones, W = game_skeleton()
hinge_axis = {}
for i, b in enumerate(bones):
    y = W[i][:3, 1] / np.linalg.norm(W[i][:3, 1])
    hinge_axis[b["n"]] = Vector((y[0], -y[2], y[1]))
sc = bpy.context.scene
sc.render.engine = "BLENDER_WORKBENCH"
sc.display.shading.light, sc.display.shading.color_type = "STUDIO", "TEXTURE"
sc.view_settings.view_transform, sc.view_settings.exposure = "Standard", 1.2
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
cam.data.type = "ORTHO"
sc.collection.objects.link(cam)
sc.camera = cam
arm.hide_render = True
for o in bpy.data.objects:
    if o.type == "MESH" and not any(m.type == "ARMATURE" for m in o.modifiers):
        o.hide_render = True
P, X, Z = arm.pose.bones, Vector((1, 0, 0)), Vector((0, 0, 1))


def turn(b, axis, deg):
    P[b].rotation_mode = "QUATERNION"
    P[b].rotation_quaternion = Quaternion(P[b].bone.matrix_local.to_3x3().inverted() @ axis, np.radians(deg))


def flex(b, deg):
    turn(b, hinge_axis[b], deg)


def arms():
    for s, d in (("L", -75), ("R", 75)):
        turn(f"SKEL_{s}_UpperArm", Vector((0, 1, 0)), d)
        flex(f"SKEL_{s}_Forearm", 60)
        for f in range(1, 5):
            for k in (1, 2, 3):
                flex(f"SKEL_{s}_Finger{f}{k}", -60)


def crouch():
    for s, a, b in (("L", -95, 105), ("R", -60, 110)):
        turn(f"SKEL_{s}_Thigh", X, a)
        flex(f"SKEL_{s}_Calf", -b)


def stride():
    turn("SKEL_L_Thigh", X, -35), flex("SKEL_L_Calf", -10), turn("SKEL_R_Thigh", X, 22), flex("SKEL_R_Calf", -35)


def lean():
    for i in range(1, 7):
        turn(f"SKEL_Spine{i}", Vector((1, 0, .8)).normalized(), 9)
    for b in ("SKEL_Neck0", "SKEL_Neck1", "SKEL_Neck2", "SKEL_Head"):
        turn(b, Z, 14)


for name, pose in {"arms": arms, "crouch": crouch, "stride": stride, "lean": lean}.items():
    for b in P:
        b.matrix_basis = Matrix()
    pose()
    for i, d in enumerate(((.45, 1, -.15), (-.8, -.8, -.1))):
        d = Vector(d).normalized()
        cam.location = Vector((0, 0, .98 + FEET_Y)) - d * 10
        cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
        cam.data.ortho_scale = 2.2
        sc.render.resolution_x, sc.render.resolution_y = 480, 560
        sc.render.filepath = os.path.join(out, f"gamebend_{name}_{i}.png")
        bpy.ops.render.render(write_still=True)
