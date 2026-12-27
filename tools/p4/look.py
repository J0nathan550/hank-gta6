"""Shared by P4: the source materials at game scale, and pictures of a model with fixed cameras and light."""
import os

import bpy
from mathutils import Vector


def at_game_scale(scale):
    """Relief depth is stored in scene units, so it has to shrink with Hank. Also drops two grains far finer than a pixel."""
    for m in bpy.data.materials:
        if not m.node_tree:
            continue
        for n in m.node_tree.nodes:
            if n.type == "BUMP":
                n.inputs["Distance"].default_value *= scale
            if n.type == "MIX" and n.blend_type == "OVERLAY":
                for i in n.inputs:
                    if i.name == "Factor" and i.type == "VALUE":
                        i.default_value = 0
        if m.name == "HANK_TRENCH":  # a colour-less pattern wired into a normal map: only noise
            s = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED").inputs["Normal"]
            for link in list(s.links):
                m.node_tree.links.remove(link)


def gpu(sc):
    p = bpy.context.preferences.addons["cycles"].preferences
    for t in ("OPTIX", "CUDA"):
        try:
            p.compute_device_type = t
            p.get_devices()
        except TypeError:
            continue
        if any(d.type == t for d in p.devices):
            for d in p.devices:
                d.use = d.type == t
            sc.cycles.device = "GPU"
            return


VIEWS = {"front": ((0, 0, .95), (0, 1, 0), 2.0, (800, 900)), "back": ((0, 0, .95), (0, -1, 0), 2.0, (800, 900)),
         "left": ((0, 0, .95), (-1, 0, 0), 2.0, (800, 900)), "face": ((0, 0, 1.65), (.25, 1, -.05), .5, (800, 900)),
         "hand": ((.6, -.15, 1.05), (-.3, 1, -.3), .5, (800, 900)), "chest": ((0, 0, 1.25), (-.2, 1, 0), .75, (800, 900))}


def pictures(folder, prefix, lift=0.0, views=VIEWS):
    os.makedirs(folder, exist_ok=True)
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    gpu(sc)
    sc.cycles.samples, sc.cycles.use_denoising = 32, True
    sc.world = bpy.data.worlds.new("look")
    sc.world.use_nodes = True
    b = sc.world.node_tree.nodes["Background"].inputs
    b[0].default_value, b[1].default_value = (.6, .65, .7, 1), 1.0
    sc.render.film_transparent = False
    for rot, e in (((.8, .2, .5), 5), ((1.1, 0, -2.4), 3)):
        lamp = bpy.data.lights.new("sun", "SUN")
        lamp.energy = e
        o = bpy.data.objects.new("sun", lamp)
        o.rotation_euler = rot
        sc.collection.objects.link(o)
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    cam.data.type = "ORTHO"
    sc.collection.objects.link(cam)
    sc.camera = cam
    sc.view_settings.view_transform = "Standard"
    for n, (at, d, size, res) in views.items():
        d = Vector(d).normalized()
        cam.location = Vector(at) + Vector((0, 0, lift)) - d * 10
        cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
        cam.data.ortho_scale = size
        sc.render.resolution_x, sc.render.resolution_y = res
        sc.render.filepath = os.path.join(os.path.abspath(folder), f"{prefix}_{n}.png")
        bpy.ops.render.render(write_still=True)
