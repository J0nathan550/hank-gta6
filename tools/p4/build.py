"""P4: the game version of Hank. Reads work/Hank_work.blend (never saved), writes work/game/*.

  blender --background --factory-startup --disable-autoexec work/Hank_work.blend --python tools/p4/build.py -- work/game

Fewer triangles, four 1008 x 1008 texture tiles (with the importer's 8 pixel border they fill its 2048 image exactly,
without resizing), colour and relief baked from the full model, and Hank.glb in the layout VicePeds reads.
"""
import json
import math
import os
import struct
import sys
import time

import bmesh
import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "p3")]
from common import FEET_Y, JASON_HEIGHT, game_skeleton, w2g  # noqa: E402
from look import at_game_scale, gpu  # noqa: E402

OUT = os.path.abspath(sys.argv[sys.argv.index("--") + 1])
WORK = os.path.dirname(bpy.data.filepath)
os.makedirs(OUT, exist_ok=True)
SIZE = 1008
D, sc = bpy.data.objects, bpy.context.scene
scale = sc["hank_scale"]
at_game_scale(scale)
arm = D["HankGameSkeleton"]
BONES = [b.name for b in arm.data.bones]
high = {o.name: o for o in D if o.type == "MESH"}
for o in high.values():
    o.modifiers.clear()
    o.parent = None
TARGET = {"body": 18000, "coat": 7400, "Goggles_FACE": 2300, "Goggles_BODY": 2000, "Hank_IRIS": 480, "button": 340, "thread": 60,
          "ring": 260, "Plane": 420, "Wristguard": 800, "WristguardStrap": 380}
report = {}
start = time.time()


# ---------------------------------------------------------------- small helpers
def coords(m):
    a = np.empty(len(m.vertices) * 3)
    m.vertices.foreach_get("co", a)
    return a.reshape(-1, 3)


def link(o):
    sc.collection.objects.link(o)
    return o


def only(*objs, active=None):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = active or objs[0]


def copy(o, name):
    n = o.copy()
    n.data = o.data.copy()
    n.name = n.data.name = name
    return link(n)


def apply(o):
    m = bpy.data.meshes.new_from_object(o.evaluated_get(bpy.context.evaluated_depsgraph_get()), preserve_all_data_layers=True,
                                        depsgraph=bpy.context.evaluated_depsgraph_get())
    o.modifiers.clear()
    m.name = o.name
    o.data = m


def edit(o, *steps):
    only(o)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    for s in steps:
        s()
    bpy.ops.object.mode_set(mode="OBJECT")


def fewer(o, target):
    o.modifiers.new("t", "TRIANGULATE")
    apply(o)
    n = len(o.data.polygons)
    if n > target:
        d = o.modifiers.new("d", "DECIMATE")
        d.ratio, d.use_collapse_triangulate = target / n, True
        apply(o)
    return o


def sub(o, name, faces):
    """A new object with only FACES (a mask)."""
    n = copy(o, name)
    m = n.data
    for p, f in zip(m.polygons, faces):
        p.select = not f
    only(n)
    bpy.context.tool_settings.mesh_select_mode = (False, False, True)
    for x in (*m.vertices, *m.edges):
        x.select = False
    for p, f in zip(m.polygons, faces):
        p.select = not f
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.delete(type="FACE")
    bpy.ops.object.mode_set(mode="OBJECT")
    return n


def smooth(o, angle=None):
    o.data.shade_smooth()
    if angle:
        o.data.set_sharp_from_angle(angle=math.radians(angle))


def outer(o, name):
    """The outside layer of a part that got its thickness from Solidify, and that thickness."""
    n = len(o.data.vertices) // 2
    p = coords(o.data)
    t = float(np.median(np.linalg.norm(p[n:] - p[:n], axis=1)))
    return sub(o, name, [all(v < n for v in f.vertices) for f in o.data.polygons]), t


def thicken(o, t):
    s = o.modifiers.new("s", "SOLIDIFY")
    s.thickness, s.offset, s.use_rim = t, -1, True
    o.modifiers.new("t", "TRIANGULATE")
    apply(o)


# ---------------------------------------------------------------- low-poly parts. item: (tile, low, high, reach in metres)
items, density = [], {}


def item(tile, low, hi, reach, dense=1.0):
    items.append((tile, low, hi, reach))
    density[low.name] = dense


HEAD, UPPER, LEGS, COAT = "head", "upper", "legs", "coat"
body = fewer(copy(high["Hank_BaseGeo.HighRes"], "low_body"), TARGET["body"])
smooth(body)
m = body.data
normals = np.array([v.normal[:] for v in m.vertices])
# whole texture islands go to a tile, by the bones they follow: no new seams
uv = np.empty(len(m.loops) * 2)
m.uv_layers.active.data.foreach_get("uv", uv)
uv = uv.reshape(-1, 2).round(5)
par = list(range(len(m.polygons)))


def root(x):
    while par[x] != x:
        par[x] = par[par[x]]
        x = par[x]
    return x


first = {}
for p in m.polygons:
    for li in p.loop_indices:
        k = (m.loops[li].vertex_index, *uv[li])
        if k in first:
            par[root(p.index)] = root(first[k])
        else:
            first[k] = p.index
names = [g.name for g in body.vertex_groups]
part_of = {n: HEAD if ("Neck" in n or "Head" in n) else LEGS if any(k in n for k in ("Thigh", "Calf", "Foot", "Toe", "Pelvis")) else UPPER for n in names}
vote = np.zeros((len(m.vertices), 3))
for v in m.vertices:
    for g in v.groups:
        vote[v.index, (HEAD, UPPER, LEGS).index(part_of[names[g.group]])] += g.weight
tally = {}
for p in m.polygons:
    tally.setdefault(root(p.index), np.zeros(3))[:] += vote[list(p.vertices)].sum(0) * p.area
which = np.array([int(tally[root(p.index)].argmax()) for p in m.polygons])
report["body_islands"] = {t: int(sum(1 for v in tally.values() if v.argmax() == i)) for i, t in enumerate((HEAD, UPPER, LEGS))}
tree_pos = {tuple(c): n for c, n in zip(coords(m).round(7), normals)}
for i, t in enumerate((HEAD, UPPER, LEGS)):
    o = sub(body, "low_body_" + t, which == i)
    o.data.normals_split_custom_set_from_vertices([tree_pos[tuple(c)].tolist() for c in coords(o.data).round(7)])  # no line where tiles meet
    item(t, o, high["Hank_BaseGeo.HighRes"], .006)
D.remove(body)

for n, tile, tris, reach, dense, angle in (
        ("Goggles_BODY", HEAD, TARGET["Goggles_BODY"], .002, 1.7, 75), ("Goggles_FACE", HEAD, TARGET["Goggles_FACE"], .002, 1.7, 85),
        ("Hank_IRIS", HEAD, TARGET["Hank_IRIS"], .001, 1.2, 75), ("Goggles_STRAPS", HEAD, 9999, .001, 1, 45),
        ("Belt", UPPER, 9999, .001, 1, None), ("Belt_Buckle", UPPER, 9999, .001, 1.3, None),
        ("Wristguard_L", UPPER, TARGET["Wristguard"], .003, .8, 75), ("Wristguard_R", UPPER, TARGET["Wristguard"], .003, .8, 75),
        ("WristguardStrap_L", UPPER, TARGET["WristguardStrap"], .002, .6, 75), ("WristguardStrap_R", UPPER, TARGET["WristguardStrap"], .002, .6, 75),
        ("BezierCircle", COAT, TARGET["ring"], .0008, 1, None), ("BezierCircle.001", COAT, TARGET["ring"], .0008, 1, None),
        ("Plane", COAT, TARGET["Plane"], .002, 1, 75), ("Plane.001", COAT, TARGET["Plane"], .002, 1, 75),
        ("button_L0", LEGS, TARGET["button"], .002, 2.5, 75), ("thread.007", LEGS, TARGET["thread"], .001, 1.5, None)):
    o = copy(high[n], "low_" + n)
    if n == "Goggles_FACE":  # its faces overlap and share edges, which stops the reducer: rebuild it as one clean skin first
        v = o.modifiers.new("r", "REMESH")
        v.mode, v.voxel_size = "VOXEL", .0004
        apply(o)
        o.vertex_groups.clear()
        o.vertex_groups.new(name="SKEL_Head").add(range(len(o.data.vertices)), 1, "REPLACE")
    fewer(o, tris)
    smooth(o)  # hard edges are in the baked relief; splitting the surface there would only cost points
    if not o.data.uv_layers:
        o.data.uv_layers.new(name="UVMap")
    edit(o, lambda: bpy.ops.uv.smart_project(angle_limit=math.radians(angle or 66), island_margin=0.002))
    item(tile, o, high[n], reach, dense)



def tear(o):
    """The coat's frayed hem is see-through texture, which the game version can't have: cut it out of the mesh."""
    mat = o.data.materials[0]
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    out, src = bsdf.outputs[0].links[0].to_node, bsdf.inputs["Alpha"].links[0].from_socket
    e = nt.nodes.new("ShaderNodeEmission")
    nt.links.new(src, e.inputs[0])
    nt.links.new(e.outputs[0], out.inputs[0])
    im = bpy.data.images.new("alpha", 2048, 2048, float_buffer=True)
    im.colorspace_settings.name = "Non-Color"
    t = nt.nodes.new("ShaderNodeTexImage")
    t.image = im
    nt.nodes.active = t
    sc.render.engine, sc.cycles.samples = "CYCLES", 4
    sc.render.bake.use_selected_to_active, sc.render.bake.margin = False, 8
    for x in D:
        x.hide_render = x != o
    only(o)
    bpy.ops.object.bake(type="EMIT")
    a = np.empty(2048 * 2048 * 4, "f4")
    im.pixels.foreach_get(a)
    a = a.reshape(2048, 2048, 4)[..., 0]
    nt.links.new(bsdf.outputs[0], out.inputs[0])
    nt.nodes.remove(t)
    nt.nodes.remove(e)

    def solid(uv):
        x = np.clip((uv * 2048).astype(int), 0, 2047)
        return a[x[..., 1], x[..., 0]]
    bm = bmesh.new()
    bm.from_mesh(o.data)
    lay = bm.loops.layers.uv.active
    corners = lambda f: np.array([l[lay].uv[:] for l in f.loops])  # noqa: E731
    lo_z = min(v.co.z for v in bm.verts)
    for _ in range(2):  # finer faces along the tears
        mixed = []
        for f in bm.faces:
            if f.calc_center_median().z < lo_z + .35:
                c = corners(f)
                k = np.linspace(0, 1, 5)
                g = np.array([(1 - u) * ((1 - v) * c[0] + v * c[-1]) + u * ((1 - v) * c[1] + v * c[-2 if len(c) > 3 else -1]) for u in k for v in k])
                q = solid(g)
                if q.min() < .5 < q.max():
                    mixed.append(f)
        bmesh.ops.subdivide_edges(bm, edges=list({e for f in mixed for e in f.edges}), cuts=1, use_grid_fill=True)
    gone = [f for f in bm.faces if solid(corners(f).mean(0)) < .5]
    report["see_through_above_hem_cm2"] = round(sum(f.calc_area() for f in gone if f.calc_center_median().z >= lo_z + .35) * 1e4, 2)
    gone = [f for f in gone if f.calc_center_median().z < lo_z + .35]
    report["torn_area_m2"] = round(sum(f.calc_area() for f in gone), 4)
    report["torn_highest_m"] = round(max((f.calc_center_median().z for f in gone), default=0), 3)
    bmesh.ops.delete(bm, geom=gone, context="FACES")
    seen, keep = set(), []
    for f0 in bm.faces:  # crumbs that hang on nothing
        if f0 in seen:
            continue
        part, todo = [], [f0]
        seen.add(f0)
        while todo:
            f = todo.pop()
            part.append(f)
            for e in f.edges:
                for g in e.link_faces:
                    if g not in seen:
                        seen.add(g)
                        todo.append(g)
        keep.append(part)
    big = max(keep, key=len)
    bmesh.ops.delete(bm, geom=[f for p in keep if p is not big for f in p], context="FACES")
    report["coat_pieces_dropped"] = len(keep) - 1
    bm.to_mesh(o.data)
    bm.free()


thick = {}
for n, tile in (("Trench_Coat", COAT), ("Bandana_TOP", LEGS), ("Bandana_BOT", LEGS)):
    hi, thick[n] = outer(high[n], "outer_" + n)
    if n == "Trench_Coat":
        tear(hi)
    lo = fewer(copy(hi, "low_" + n), TARGET["coat"] if n == "Trench_Coat" else 9999)
    smooth(lo)
    item(tile, lo, hi, .012 if n == "Trench_Coat" else .001, 1 if n == "Trench_Coat" else .7)

# ---------------------------------------------------------------- one layout a tile
layouts = {}
for tile in (HEAD, UPPER, LEGS, COAT):
    group = [lo for t, lo, _, _ in items if t == tile]
    V, F, U, base, spans, at = [], [], [], 0, [], 0
    for o in group:
        m = o.data
        V.append(coords(m))
        F += [tuple(v + base for v in p.vertices) for p in m.polygons]
        u = np.empty(len(m.loops) * 2)
        m.uv_layers.active.data.foreach_get("uv", u)
        U.append(u.reshape(-1, 2))
        base += len(m.vertices)
        spans.append((at, at + len(m.loops)))
        at += len(m.loops)
    m = bpy.data.meshes.new("layout")
    m.from_pydata(np.concatenate(V).tolist(), [], F)
    m.uv_layers.new(name="UVMap").data.foreach_set("uv", np.concatenate(U).ravel())
    lay = link(bpy.data.objects.new("layout", m))
    corners = [l.vertex_index for l in m.loops]
    bpy.context.tool_settings.use_uv_select_sync = True
    edit(lay, lambda: bpy.ops.uv.average_islands_scale())
    u = np.empty(len(lay.data.loops) * 2)
    lay.data.uv_layers.active.data.foreach_get("uv", u)
    u = u.reshape(-1, 2)
    for o, (a, b) in zip(group, spans):  # some parts deserve more pixels
        u[a:b] *= density[o.name]
    u = (u - u.min(0)) / np.ptp(u, 0).max()  # inside the first tile, or the packer picks a neighbouring one
    lay.data.uv_layers.active.data.foreach_set("uv", u.ravel())
    edit(lay, lambda: print("pack", bpy.ops.uv.pack_islands(rotate=True, scale=True, margin_method="ADD", margin=3 / SIZE, shape_method="CONCAVE")))
    if [l.vertex_index for l in lay.data.loops] != corners:
        raise SystemExit("the layout changed the order of the corners")
    lay.data.uv_layers.active.data.foreach_get("uv", (flat := np.empty(u.size)))
    u = flat.reshape(-1, 2)
    edge = 3 / SIZE  # the packer keeps the shapes but not always the size: fit the result to the tile
    u = (u - u.min(0)) / np.ptp(u, 0).max() * (1 - 2 * edge) + edge
    for o, (a, b) in zip(group, spans):
        o.data.uv_layers.active.data.foreach_set("uv", np.clip(u[a:b], 0, 1).ravel())
    t = u.reshape(-1, 3, 2)
    used = abs(np.cross(np.c_[t[:, 1] - t[:, 0], np.zeros(len(t))], np.c_[t[:, 2] - t[:, 0], np.zeros(len(t))])[:, 2]).sum() / 2
    area = sum(p.area for p in lay.data.polygons)
    layouts[tile] = {"filled": round(float(used), 3), "pixels_per_metre": round(math.sqrt(used * SIZE ** 2 / area))}
    D.remove(lay)
report["tiles"] = layouts

report["seconds_before_bake"] = round(time.time() - start)
# ---------------------------------------------------------------- bake relief, then colour
sc.render.engine = "CYCLES"
if os.environ.get("P4_GPU"):
    gpu(sc)
sc.cycles.samples, sc.cycles.use_denoising = 12, False
bk = sc.render.bake
bk.use_selected_to_active, bk.margin, bk.normal_space, bk.use_clear = True, 0, "TANGENT", True
node_mat = bpy.data.materials.new("bake_target")
node_mat.use_nodes = True
tex = node_mat.node_tree.nodes.new("ShaderNodeTexImage")
node_mat.node_tree.nodes.active = tex


def bake(kind, lo, hi, reach):
    im = bpy.data.images.new("b", SIZE, SIZE, alpha=True, float_buffer=True)
    im.colorspace_settings.name = "Non-Color" if kind == "NORMAL" else "Linear Rec.709"
    im.generated_color = (0, 0, 0, 0)
    tex.image = im
    lo.data.materials.clear()
    lo.data.materials.append(node_mat)
    lo.data.polygons.foreach_set("material_index", [0] * len(lo.data.polygons))
    bk.cage_extrusion, bk.max_ray_distance = reach, reach * 2.5
    only(lo, hi, active=lo)
    lo.hide_render = hi.hide_render = False
    bpy.ops.object.bake(type=kind)
    a = np.empty(SIZE * SIZE * 4, "f4")
    im.pixels.foreach_get(a)
    bpy.data.images.remove(im)
    lo.hide_render = hi.hide_render = True
    return a.reshape(SIZE, SIZE, 4)


def grow(a, mask, steps=40):
    """Spread baked pixels into the empty ones."""
    a, mask = a.copy(), mask.copy()
    for _ in range(steps):
        total, count = np.zeros_like(a), np.zeros(mask.shape)
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            r, k = np.roll(a, (dy, dx), (0, 1)), np.roll(mask, (dy, dx), (0, 1))
            total += r * k[..., None]
            count += k
        new = ~mask & (count > 0)
        a[new] = total[new] / count[new][:, None]
        mask |= new
    return a, mask


for o in D:
    o.hide_render = True  # each bake loads only its own two parts
tiles, relief = {}, {}
for kind in ("NORMAL", "EMIT"):
    if kind == "EMIT":  # colour without light: each surface shines with its own base colour
        for m in bpy.data.materials:
            if not m.node_tree or m == node_mat:
                continue
            nt = m.node_tree
            bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED" and n.outputs[0].is_linked), None)
            if not bsdf:
                continue
            out = bsdf.outputs[0].links[0].to_node
            e = nt.nodes.new("ShaderNodeEmission")
            src = bsdf.inputs["Base Color"]
            if src.is_linked:
                nt.links.new(src.links[0].from_socket, e.inputs[0])
            else:
                e.inputs[0].default_value = src.default_value
            nt.links.new(e.outputs[0], out.inputs[0])
    if kind == "NORMAL":  # relief comes without a mask: keep it until the colour bakes say which pixels are whose
        for tile, lo, hi, reach in items:
            relief[lo.name] = bake(kind, lo, hi, reach)[..., :3]
        continue
    done = {}
    for tile in (HEAD, UPPER, LEGS, COAT):
        colour, bumps, mask = np.zeros((SIZE, SIZE, 3)), np.zeros((SIZE, SIZE, 3)), np.zeros((SIZE, SIZE), bool)
        for t, lo, hi, reach in items:
            if t == tile:
                a = bake(kind, lo, hi, reach)
                k = a[..., 3] > .5
                colour[k], bumps[k], mask[k] = a[k][:, :3], relief[lo.name][k], True
        n = bumps * 2 - 1
        n /= np.maximum(np.linalg.norm(n, axis=2, keepdims=True), 1e-6)
        good = mask & (n[..., 2] > .15)  # the rest are rays that hit something else
        report.setdefault("bad_relief_pixels", {})[tile] = int((mask & ~good).sum())
        report.setdefault("baked_share", {})[tile] = round(float(mask.mean()), 3)
        bumps, k = grow((n + 1) / 2, good)
        bumps[~k] = (.5, .5, 1)
        colour, k = grow(colour, mask)
        colour[~k] = colour[k].mean(0)
        c = np.clip(colour, 0, 1)
        done[tile, "NORMAL"], done[tile, "EMIT"] = bumps, np.where(c <= .0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - .055)
    for (tile, kind), canvas in done.items():
        im = bpy.data.images.new(f"{tile}_{kind}", SIZE, SIZE, alpha=False)
        im.colorspace_settings.name = "Non-Color"
        im.pixels.foreach_set(np.concatenate([np.clip(canvas, 0, 1), np.ones((SIZE, SIZE, 1))], 2).astype("f4").ravel())
        path = os.path.join(OUT, f"{tile}_{'normal' if kind == 'NORMAL' else 'colour'}.png")
        im.filepath_raw, im.file_format = path, "PNG"
        im.save()
        tiles[tile, kind] = path

report["seconds_after_bake"] = round(time.time() - start)
# ---------------------------------------------------------------- finish the parts: thickness, the other buttons
final = {}  # node name -> [(tile, object)]
for t, lo, _, _ in items:
    n = lo.name[4:]
    if n in thick:
        thicken(lo, thick[n])
    final.setdefault("Hank_Body" if n.startswith("body_") else n, []).append((t, lo))
for first_, others in (("button_L0", [n for n in high if n.startswith("button_") and n != "button_L0"]),
                       ("thread.007", [n for n in high if n.startswith("thread") and n != "thread.007"])):
    lo, a = final[first_][0][1], coords(high[first_].data)
    for n in others:
        b = coords(high[n].data)
        T = np.linalg.lstsq(np.c_[a, np.ones(len(a))], b, rcond=None)[0]
        off = np.abs(np.c_[a, np.ones(len(a))] @ T - b).max()
        report["copy_error_mm"] = max(report.get("copy_error_mm", 0), float(off * 1000))
        o = copy(lo, "low_" + n)
        p = coords(lo.data)
        o.data.vertices.foreach_set("co", (np.c_[p, np.ones(len(p))] @ T).ravel())
        o.data.update()
        o.vertex_groups.clear()  # one set of weights a button, that of its own place on the coat
        for g in high[n].data.vertices[0].groups:
            o.vertex_groups.new(name=high[n].vertex_groups[g.group].name).add(range(len(p)), g.weight, "REPLACE")
        final[n] = [(LEGS, o)]

# ---------------------------------------------------------------- GLB
gb, GW = game_skeleton()
sk = json.load(open(os.path.join(WORK, "hank_skeleton.json")))
pos = np.array([sk["joints"][b["n"]] for b in gb])
W = GW.copy()
W[:, :3, 3] = pos
GI = {b["n"]: i for i, b in enumerate(gb)}
blob, views, accs = bytearray(), [], []


def view(raw):
    blob.extend(bytes(-len(blob) % 4))
    views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": len(raw)})
    blob.extend(raw)
    return len(views) - 1


def acc(a, ct, ty):
    a = np.ascontiguousarray(a)
    d = {"bufferView": view(a.tobytes()), "componentType": ct, "type": ty, "count": len(a)}
    if ty == "VEC3":
        d["min"], d["max"] = a.min(0).tolist(), a.max(0).tolist()
    accs.append(d)
    return len(accs) - 1


nodes = []
for i, b in enumerate(gb):
    t = np.linalg.solve(W[b["p"]][:3, :3], pos[i] - pos[b["p"]]) if b["p"] >= 0 else pos[i]
    nodes.append({"name": b["n"], "translation": t.tolist(), "rotation": b["r"], **({"scale": b["s"]} if b.get("s") else {})})
    if b["p"] >= 0:
        nodes[b["p"]].setdefault("children", []).append(i)
ibm = acc(np.array([np.linalg.inv(m).T for m in W], "<f4").reshape(-1, 16), 5126, "MAT4")
images, textures, materials, mat_of = [], [], [], {}
for tile in (HEAD, UPPER, LEGS, COAT):
    for kind in ("EMIT", "NORMAL"):
        images.append({"name": f"{tile}_{kind.lower()}", "mimeType": "image/png", "bufferView": view(open(tiles[tile, kind], "rb").read())})
        textures.append({"source": len(images) - 1})
    mat_of[tile] = len(materials)
    materials.append({"name": f"Hank_{tile}", "pbrMetallicRoughness": {"baseColorTexture": {"index": len(textures) - 2}, "metallicFactor": 0, "roughnessFactor": .65},
                      "normalTexture": {"index": len(textures) - 1}})
meshes, count, points, low_y, high_y = [], {}, 0, 9, -9
for name, parts in final.items():
    prims = []
    for tile, o in parts:
        m = o.data
        m.calc_loop_triangles()
        P, groups = coords(m), [g.name for g in o.vertex_groups]
        JN, WT = np.zeros((len(P), 4), "<u2"), np.zeros((len(P), 4))
        for v in m.vertices:
            g = sorted(((x.weight, GI[groups[x.group]]) for x in v.groups if x.weight > 1e-4), reverse=True)[:4]
            if not g:
                raise SystemExit(f"{name}: a vertex without weights")
            s = sum(x[0] for x in g)
            for k, (wt, j) in enumerate(g):
                JN[v.index, k], WT[v.index, k] = j, wt / s
        L = np.array([t.loops for t in m.loop_triangles]).ravel()
        vi = np.empty(len(m.loops), int)
        m.loops.foreach_get("vertex_index", vi)
        N = np.array([c.vector[:] for c in m.corner_normals])
        U = np.empty(len(m.loops) * 2)
        m.uv_layers.active.data.foreach_get("uv", U)
        U = U.reshape(-1, 2)
        key = np.c_[vi, (N * 200).round(), (U * 1e5).round()]
        _, keep, back = np.unique(key, axis=0, return_index=True, return_inverse=True)
        back = back.ravel()
        G = w2g(P[vi[keep]])
        GN = N[keep][:, [0, 2, 1]] * [1, 1, -1]
        GN /= np.linalg.norm(GN, axis=1, keepdims=True)
        prims.append({"attributes": {"POSITION": acc(G.astype("<f4"), 5126, "VEC3"), "NORMAL": acc(GN.astype("<f4"), 5126, "VEC3"),
                                     "TEXCOORD_0": acc(np.c_[U[keep][:, 0], 1 - U[keep][:, 1]].astype("<f4"), 5126, "VEC2"),
                                     "JOINTS_0": acc(JN[vi[keep]], 5123, "VEC4"), "WEIGHTS_0": acc(WT[vi[keep]].astype("<f4"), 5126, "VEC4")},
                      "indices": acc(back[L].astype("<u4"), 5125, "SCALAR"), "material": mat_of[tile]})
        count[name] = count.get(name, 0) + len(L) // 3
        points += len(keep)
        report.setdefault("points_by_part", {})[name] = report.get("points_by_part", {}).get(name, 0) + len(keep)
        if name == "Hank_Body":
            low_y, high_y = min(low_y, G[:, 1].min()), max(high_y, G[:, 1].max())
    nodes.append({"name": name, "mesh": len(meshes), "skin": 0})
    meshes.append({"name": name, "primitives": prims})
report.update(triangles=count, triangles_total=sum(count.values()), points=points, height_m=float(high_y - low_y), floor_y=float(low_y))
roots = [i for i, b in enumerate(gb) if b["p"] < 0] + list(range(len(gb), len(nodes)))
doc = {"asset": {"version": "2.0", "generator": "Hank P4"}, "scene": 0,
       "scenes": [{"nodes": roots, "extras": {"characterswap": {"target": "male", "height": round(JASON_HEIGHT, 4)}}}],
       "nodes": nodes, "meshes": meshes, "skins": [{"joints": list(range(len(gb))), "inverseBindMatrices": ibm}],
       "materials": materials, "textures": textures, "images": images, "accessors": accs, "bufferViews": views}
blob.extend(bytes(-len(blob) % 4))
doc["buffers"] = [{"byteLength": len(blob)}]
js = json.dumps(doc).encode()
js += b" " * (-len(js) % 4)
with open(os.path.join(OUT, "Hank.glb"), "wb") as f:
    f.write(struct.pack("<4sII", b"glTF", 2, 28 + len(js) + len(blob)) + struct.pack("<I4s", len(js), b"JSON") + js + struct.pack("<I4s", len(blob), b"BIN\0") + blob)
json.dump(report, open(os.path.join(OUT, "p4_numbers.json"), "w"), indent=1)
print("P4", json.dumps(report))
