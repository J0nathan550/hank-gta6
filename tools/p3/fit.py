"""P3: put Hank on the game's skeleton at Jason's height. Run by Blender on SKEL_Hank_v1.0.blend, which is only read.

  blender --background --factory-startup --disable-autoexec SKEL_Hank_v1.0.blend --python tools/p3/fit.py -- work

Writes work/Hank_work.blend, work/hank_skeleton.json (joint places for the P4 export) and work/p3_numbers.json.
"""
import json
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *  # noqa: E402,F403

OUT = os.path.abspath(sys.argv[sys.argv.index("--") + 1])
D = bpy.data.objects
rig = D["rig"]
rig.data.pose_position = "REST"
BODY, COAT, TAILS = "Hank_BaseGeo.HighRes", "Trench_Coat", ("Bandana_TOP", "Bandana_BOT")
SRC = [b.name for b in rig.data.bones if b.use_deform]
SI = {n: i for i, n in enumerate(SRC)}
J = {b.name: np.array(b.head_local) for b in rig.data.bones if b.use_deform}
num = {}


def smooth(a, b, x):
    t = np.clip((np.asarray(x, float) - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def bake(o):
    """The object's evaluated mesh in the source file's world space, with its weights over SRC."""
    dg = bpy.context.evaluated_depsgraph_get()
    e = o.evaluated_get(dg)
    m = bpy.data.meshes.new_from_object(e, preserve_all_data_layers=True, depsgraph=dg)
    m.transform(e.matrix_world)
    if e.matrix_world.determinant() < 0:
        m.flip_normals()
    names = [g.name for g in o.vertex_groups]
    w = np.zeros((len(m.vertices), len(SRC)))
    for v in m.vertices:
        for g in v.groups:
            if g.group < len(names) and names[g.group] in SI:
                w[v.index, SI[names[g.group]]] = g.weight
    return m, w


def coords(m):
    a = np.empty(len(m.vertices) * 3)
    m.vertices.foreach_get("co", a)
    return a.reshape(-1, 3)


def norm(w):
    s = w.sum(1, keepdims=True)
    return np.divide(w, s, out=np.zeros_like(w), where=s > 1e-9)


class Surface:
    """Weights of the nearest point on a mesh."""
    def __init__(self, m, w):
        m.calc_loop_triangles()
        self.p, self.w = coords(m), w
        self.t = np.array([t.vertices for t in m.loop_triangles])
        self.tree = BVHTree.FromPolygons(self.p.tolist(), self.t.tolist())

    def at(self, pts):
        out = np.zeros((len(pts), self.w.shape[1]))
        for i, q in enumerate(pts):
            c, _, f, _ = self.tree.find_nearest(q.tolist())
            a, b, d = self.p[self.t[f]]
            B = np.linalg.lstsq(np.stack([b - a, d - a], 1), np.array(c) - a, rcond=None)[0]
            out[i] = np.array([1 - B.sum(), *B]) @ self.w[self.t[f]]
        return out


def one(name):
    r = np.zeros(len(SRC))
    r[SI[name]] = 1
    return r


# ---------------------------------------------------------------- body
parts = {}
body, bw = bake(D[BODY])
num["body_unweighted"] = int((bw.sum(1) < 1e-6).sum())
bw = norm(bw)
parts[BODY] = [body, bw]
skin = Surface(body, bw)

# ---------------------------------------------------------------- coat: weights on the raw mesh, then its own modifiers
coat = D[COAT]
for m in list(coat.modifiers):
    if m.type in ("CLOTH", "COLLISION", "ARMATURE"):
        coat.modifiers.remove(m)
    elif m.type == "DISPLACE":
        m.show_viewport = m.show_render  # the original's render look
raw = np.array([coat.matrix_world @ v.co for v in coat.data.vertices])
w = skin.at(raw)
for n in SRC:  # hands and feet don't move a coat
    if n.startswith(("hand", "thumb", "c_thumb", "index", "c_index", "middle", "c_middle", "ring", "c_ring", "pinky", "c_pinky")):
        w[:, SI["forearm_twist." + n[-1]]] += w[:, SI[n]]
        w[:, SI[n]] = 0
for n in ("head.x", "neck.x"):  # the collar stands on the shoulders; it only leans a little with the neck
    k = w[:, SI[n]].copy()
    w[:, SI[n]] = 0
    w[:, SI["neck.x"]] += 0.25 * k
    w[:, SI["spine_03.x"]] += 0.75 * k
# skirt: mostly the pelvis at the belt, more and more the thigh of its own side towards the knee
sk = np.zeros_like(w)
thigh = 0.65 * smooth(10.4, 5.4, raw[:, 2])
left = smooth(-0.9, 0.9, raw[:, 0])
sk[:, SI["thigh_stretch.l"]] = thigh * left
sk[:, SI["thigh_stretch.r"]] = thigh * (1 - left)
sk[:, SI["root.x"]] = 1 - thigh
armw = sum(w[:, SI[n + s]] for n in ("c_arm_twist_offset", "arm_stretch", "forearm_stretch", "forearm_twist") for s in (".l", ".r"))
k = (smooth(11.8, 10.4, raw[:, 2]) * (armw < 0.3))[:, None]
w = norm(w * (1 - k) + sk * k)
edges = np.array([e.vertices for e in coat.data.edges])
deg = np.bincount(edges.ravel(), minlength=len(w))[:, None]
for _ in range(10):
    a = np.zeros_like(w)
    np.add.at(a, edges[:, 0], w[edges[:, 1]])
    np.add.at(a, edges[:, 1], w[edges[:, 0]])
    w = 0.5 * w + 0.5 * a / deg
w = norm(w)
for i, n in enumerate(SRC):
    g = coat.vertex_groups.get(n) or coat.vertex_groups.new(name=n)
    for v in np.nonzero(w[:, i] > 1e-4)[0]:
        g.add([int(v)], float(w[v, i]), "REPLACE")
coat_raw_w = w
cm, cw = bake(coat)
parts[COAT] = [cm, norm(cw)]
cloth = Surface(cm, parts[COAT][1])

# ---------------------------------------------------------------- tails: from straight-out to hanging, same length
cp = coords(cm)
for name in TAILS:
    o, side = D[name], (1 if name.endswith("TOP") else -1)
    for m in list(o.modifiers):
        if m.type in ("HOOK", "CLOTH", "COLLISION"):
            o.modifiers.remove(m)
    p = np.array([o.matrix_world @ v.co for v in o.data.vertices])
    s = p[:, 1] - p[:, 1].min()
    length = float(s.max())
    lane = lambda u: side * (0.02 + 0.25 * smooth(0.6, 2.2, u) + 0.35 * u / length)  # noqa: E731
    # how far back the coat reaches at each height, around this tail
    zs = np.arange(2.5, 18.4, 0.1)
    back = np.full(len(zs), -9.0)
    for i, z in enumerate(zs):
        q = cp[(abs(cp[:, 2] - z) < 0.12) & (cp[:, 0] * side > -0.1) & (cp[:, 0] * side < 1.0)]
        if len(q):
            back[i] = q[:, 1].max()
    clear = 0.10 if side > 0 else 0.07
    y0, z0 = float(p[:, 1].min()), float(p[s < 0.01, 2].mean())
    path, y, z, v = [np.array([y0, z0])], y0, z0, np.array([1.0, 0.0])
    step = 0.02
    for i in range(int(length / step) + 2):  # leaves the knot straight back, falls, and rests on the coat
        u = i * step
        a = np.radians(88) * smooth(0.55, 1.7, u)
        v = np.array([np.cos(a), -np.sin(a)])
        y, z = path[-1] + v * step
        need = np.interp(z - 0.15, zs, back) + clear
        if y < need and u > 0.9:
            y = min(need, path[-1][0] + 0.8 * step)
            z = path[-1][1] - np.sqrt(max(step ** 2 - (y - path[-1][0]) ** 2, 1e-9))
        path.append(np.array([y, z]))
    path = np.array(path)
    for _ in range(40):  # take the corners out
        path[1:-1] = 0.5 * path[1:-1] + 0.25 * (path[2:] + path[:-2])
    L = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))])
    new = np.stack([p[:, 0] + lane(s), np.interp(s, L, path[:, 0]), np.interp(s, L, path[:, 1])], 1)
    inv = np.array(o.matrix_world.inverted())
    o.data.vertices.foreach_set("co", (new @ inv[:3, :3].T + inv[:3, 3]).ravel())
    o.data.update()
    rows = np.sort(np.unique(s.round(3)))
    mid = np.array([new[abs(s - r) < 0.01].mean(0) for r in rows])
    num[name] = {"length_before": length, "length_after": float(np.linalg.norm(np.diff(mid, axis=0), axis=1).sum()),
                 "lowest_z_units": float(new[:, 2].min())}
    m, _ = bake(o)
    q = coords(m)
    near = cloth.at(q)
    for i, b in enumerate(SRC):  # the arms don't pull at a tail
        if b.startswith(("shoulder", "c_arm", "arm", "forearm")):
            near[:, SI["spine_03.x"]] += near[:, i]
            near[:, i] = 0
    # how far along the tail each vertex sits; the weights change smoothly along it and not at all across it
    fine = np.linspace(0, rows[-1], 1500)
    line = np.stack([np.interp(fine, rows, mid[:, k]) for k in range(3)], 1)
    u = fine[np.argmin(((q[:, None] - line[None]) ** 2).sum(2), 1)]
    grid = np.linspace(0, rows[-1], 60)
    band = np.exp(-0.5 * ((u[None] - grid[:, None]) / 0.6) ** 2)
    band = band @ near / band.sum(1, keepdims=True)
    near = np.stack([np.interp(u, grid, band[:, i]) for i in range(len(SRC))], 1)
    h = (1 - smooth(1.0, 4.2, u))[:, None]
    parts[name] = [m, norm(h * one("head.x") + (1 - h) * near)]

# ---------------------------------------------------------------- what hangs on the coat
tri_of = {o.name: list(o.parent_vertices) for o in D if o.parent == coat and o.parent_type == "VERTEX_3"}
for o in D:
    root = o if o.name in tri_of else o.parent if o.parent and o.parent.name in tri_of else None
    if root is None or o.type not in ("MESH", "CURVE"):
        continue
    m, _ = bake(o)
    if o.name.startswith("Plane"):
        ww = cloth.at(coords(m))
    else:  # a button and its thread keep their shape: one set of weights, that of the coat where they sit
        ww = np.repeat(coat_raw_w[tri_of[root.name]].mean(0)[None], len(m.vertices), 0)
    parts[o.name] = [m, norm(ww)]

# ---------------------------------------------------------------- belt, buckle, goggles, wristguards
bm, belt_w = bake(D["Belt"])
c = coords(bm)  # in the original its back shows through the coat: tuck the hidden back in by up to 0.2 units (2 cm)
c[:, 1] -= 0.2 * smooth(0.9, 1.5, c[:, 1])
bm.vertices.foreach_set("co", c.ravel())
bm.update()
parts["Belt"] = [bm, norm(belt_w)]
m, _ = bake(D["Belt_Buckle"])
c = coords(m)
near = (np.abs(coords(bm)[:, None] - c.mean(0)) < (c.max(0) - c.min(0)) * [0.5, 1, 0.5] + [0.05, 0.1, 0.05]).all(2).any(1)
num["buckle_belt_points"] = int(near.sum())
avg = parts["Belt"][1][near].mean(0) if near.any() else one("root.x")
parts["Belt_Buckle"] = [m, norm(np.repeat(avg[None], len(c), 0))]
for name, bone in {"Goggles_BODY": "head.x", "Goggles_FACE": "head.x", "Goggles_STRAPS": "head.x", "Hank_IRIS": "head.x",
                   "Wristguard_L": "forearm_twist.l", "WristguardStrap_L": "forearm_twist.l",
                   "Wristguard_R": "forearm_twist.r", "WristguardStrap_R": "forearm_twist.r"}.items():
    m, _ = bake(D[name])
    parts[name] = [m, np.repeat(one(bone)[None], len(m.vertices), 0)]

# ---------------------------------------------------------------- pose Hank as the game's rest pose; no length changes
gb, GW = game_skeleton()
GI = {b["n"]: i for i, b in enumerate(gb)}
GP = {b["n"]: g2w(GW[i][:3, 3]) for i, b in enumerate(gb)}
X = {n: (np.eye(3), np.zeros(3)) for n in SRC}  # p -> R p + t


def rot(axis, a):
    x, y, z = unit(axis)
    K = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    return np.eye(3) + np.sin(a) * K + (1 - np.cos(a)) * K @ K


def twist(R, axis):
    q = np.array([R[2, 1] - R[1, 2], R[0, 2] - R[2, 0], R[1, 0] - R[0, 1]])
    return 2 * np.arctan2(q @ unit(axis), 1 + np.trace(R))


def about(R, src, dst):
    return R, dst - R @ src


def put(n, p):
    R, t = X[n]
    return R @ p + t


turns = {}
for s in "lr":
    j = lambda n: J[f"{n}.{s}"]  # noqa: E731
    g = lambda n: GP[f"SKEL_{s.upper()}_{n}"]  # noqa: E731
    # arm
    a, b = [j("c_arm_twist_offset"), j("forearm_stretch"), j("hand")], [g("UpperArm"), g("Forearm"), g("Hand")]
    ds, dt = [a[1] - a[0], a[2] - a[1]], [b[1] - b[0], b[2] - b[1]]
    aim = align(ds[0], dt[0])
    full = frame(dt[0], np.cross(*dt)) @ frame(ds[0], np.cross(*ds)).T
    roll = twist(full @ aim.T, dt[0])
    X[f"c_arm_twist_offset.{s}"] = about(rot(dt[0], roll / 2) @ aim, a[0], a[0])
    X[f"arm_stretch.{s}"] = about(full, a[0], a[0])
    elbow = put(f"arm_stretch.{s}", a[1])
    fore = align(full @ ds[1], dt[1]) @ full
    X[f"forearm_stretch.{s}"] = about(fore, a[1], elbow)
    wrist = put(f"forearm_stretch.{s}", a[2])
    hand = frame(g("Finger21") - b[2], g("Finger41") - g("Finger11")) @ frame(j("middle1") - a[2], j("pinky1") - j("index1")).T
    tw = twist(hand @ fore.T, dt[1])
    X[f"forearm_twist.{s}"] = about(rot(dt[1], 0.6 * tw) @ fore, a[1], elbow)
    X[f"hand.{s}"] = about(hand, a[2], wrist)
    for f, k in FINGERS.items():
        X[f"c_{f}1_base.{s}"] = X[f"hand.{s}"]
    for f, k in {"thumb": 0, **FINGERS}.items():
        names = [f"{f}1.{s}", f"c_{f}2.{s}", f"c_{f}3.{s}"]
        gn = [g(f"Finger{k}{i}") for i in ((0, 1, 2) if k == 0 else (1, 2, 3))]
        R, at = hand, put(f"hand.{s}", J[names[0]])
        for i, n in enumerate(names):
            if i < 2:
                R = align(R @ (J[names[i + 1]] - J[n]), gn[i + 1] - gn[i]) @ R
            X[n] = about(R, J[n], at)
            if i < 2:
                at = put(n, J[names[i + 1]])
    # leg
    a, b = [j("thigh_twist"), j("leg_stretch"), j("foot")], [g("Thigh"), g("Calf"), g("Foot")]
    ds, dt = [a[1] - a[0], a[2] - a[1]], [b[1] - b[0], b[2] - b[1]]
    aim = align(ds[0], dt[0])
    full = frame(dt[0], np.cross(*dt)) @ frame(ds[0], np.cross(*ds)).T
    kroll = twist(full @ aim.T, dt[0])
    X[f"thigh_twist.{s}"] = about(rot(dt[0], kroll / 2) @ aim, a[0], a[0])
    X[f"thigh_stretch.{s}"] = about(full, a[0], a[0])
    knee = put(f"thigh_stretch.{s}", a[1])
    calf = align(full @ ds[1], dt[1]) @ full
    X[f"leg_stretch.{s}"] = about(calf, a[1], knee)
    ankle = put(f"leg_stretch.{s}", a[2])
    yaw = lambda v: np.arctan2(v[0], -v[1])  # noqa: E731
    foot = rot([0, 0, 1], yaw(g("Toe0") - b[2]) - yaw(j("toes_01") - a[2]))  # only about the vertical: soles stay flat
    X[f"leg_twist.{s}"] = about(rot(dt[1], 0.5 * twist(foot @ calf.T, dt[1])) @ calf, a[1], knee)
    X[f"foot.{s}"] = X[f"toes_01.{s}"] = about(foot, a[2], ankle)
    turns[s] = {k: round(float(np.degrees(v)), 1) for k, v in
                {"arm_roll": roll, "hand_twist": tw, "knee_roll": kroll, "foot_yaw": twist(foot, [0, 0, 1])}.items()}
num["turns_deg"] = turns
XR, XT = np.array([X[n][0] for n in SRC]), np.array([X[n][1] for n in SRC])
JP = {n: put(n, J[n]) for n in SRC}


def posed(p, w):
    return np.einsum("vij,vj->vi", np.einsum("vb,bij->vij", w, XR), p) + w @ XT


before = {n: coords(m).copy() for n, (m, _) in parts.items()}
after = {n: posed(before[n], w) for n, (m, w) in parts.items()}

# ---------------------------------------------------------------- one uniform scale
lo, hi = after[BODY][:, 2].min(), after[BODY][:, 2].max()
S = JASON_HEIGHT / (hi - lo)
origin = np.array([JP["root.x"][0], JP["root.x"][1] - GP["SKEL_Pelvis"][1] / S, lo])
fit = lambda p: (p - origin) * S  # noqa: E731
after = {n: fit(p) for n, p in after.items()}
JP = {n: fit(p) for n, p in JP.items()}
b0 = before[BODY]
num.update(jason_height_m=JASON_HEIGHT, hank_height_units_file=float(b0[:, 2].max() - b0[:, 2].min()),
           hank_height_units_game_pose=float(hi - lo), scale=float(S),
           hank_height_m=float(after[BODY][:, 2].max() - after[BODY][:, 2].min()))
for s, x in (("left", 1), ("right", -1)):
    q = after[BODY]
    num[f"sole_{s}_z"] = float(q[(q[:, 0] * x > 0.02), 2].min())

# ---------------------------------------------------------------- the game's bones at Hank's joints
anchor = {}


def along(names, pts):
    pts = np.array(pts)
    L = np.concatenate([[0], np.cumsum([np.linalg.norm(GP[b] - GP[a]) for a, b in zip(names, names[1:])])])
    P = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
    for n, l in zip(names, L / L[-1] * P[-1]):
        anchor[n] = np.array([np.interp(l, P, pts[:, k]) for k in range(3)])


SPINE, NECK = [f"SKEL_Spine{i}" for i in range(7)], [f"SKEL_Neck{i}" for i in range(3)]
along(NECK + ["SKEL_Head"], [JP["neck.x"], JP["head.x"]])
along(["SKEL_Spine0", *SPINE[1:], "SKEL_Neck0"], [JP["root.x"], JP["spine_02.x"], JP["spine_03.x"], JP["neck.x"]])
anchor["SKEL_Spine_Root"] = JP["root.x"]
anchor["SKEL_ROOT"], anchor["SKEL_Pelvis"] = GP["SKEL_ROOT"], GP["SKEL_Pelvis"]  # the importer keeps these two
MAP = {"root.x": "SKEL_Pelvis", "head.x": "SKEL_Head"}
for s in "lr":
    G = f"SKEL_{s.upper()}_"
    for a, b, joint in (("shoulder", "Clavicle", 1), ("c_arm_twist_offset", "UpperArm", 1), ("arm_stretch", "UpperArm", 0),
                        ("forearm_stretch", "Forearm", 1), ("forearm_twist", "Forearm", 0), ("hand", "Hand", 1),
                        ("thigh_twist", "Thigh", 1), ("thigh_stretch", "Thigh", 0), ("leg_stretch", "Calf", 1),
                        ("leg_twist", "Calf", 0), ("foot", "Foot", 1), ("toes_01", "Toe0", 1),
                        ("thumb1", "Finger00", 1), ("c_thumb2", "Finger01", 1), ("c_thumb3", "Finger02", 1)):
        MAP[f"{a}.{s}"] = G + b
        if joint:
            anchor[G + b] = JP[f"{a}.{s}"]
    for f, k in FINGERS.items():
        for a, i in ((f"c_{f}1_base", 0), (f"{f}1", 1), (f"c_{f}2", 2), (f"c_{f}3", 3)):
            MAP[f"{a}.{s}"] = f"{G}Finger{k}{i}"
            anchor[f"{G}Finger{k}{i}"] = JP[f"{a}.{s}"]
CHAIN = {"spine_01.x": SPINE, "spine_02.x": SPINE, "spine_03.x": SPINE, "neck.x": NECK}
left = [n for n in SRC if n not in MAP and n not in CHAIN]
if left:
    raise SystemExit(f"unmapped bones: {left}")

kids = [[] for _ in gb]
for i, b in enumerate(gb):
    if b["p"] >= 0:
        kids[b["p"]].append(i)
gpos = np.array([GP[b["n"]] for b in gb])
at = [anchor.get(b["n"]) for b in gb]
legs = (JP["thigh_twist.l"][2] + JP["thigh_twist.r"][2]) / (GP["SKEL_L_Thigh"][2] + GP["SKEL_R_Thigh"][2])
new, ratio = [None] * len(gb), [None] * len(gb)


def below(i):
    for c in kids[i]:
        if at[c] is not None:
            yield c
        else:
            yield from below(c)


for i, b in enumerate(gb):  # helper bones keep their place on the limb, sized by that limb
    p = b["p"]
    if at[i] is not None:
        r = [np.linalg.norm(at[c] - at[i]) / np.linalg.norm(gpos[c] - gpos[i]) for c in below(i)
             if np.linalg.norm(gpos[c] - gpos[i]) > 0.02]
        new[i], ratio[i] = at[i], (float(np.mean(r)) if r else legs)
    elif p < 0:
        new[i], ratio[i] = gpos[i], 1.0
    else:
        new[i], ratio[i] = new[p] + ratio[p] * (gpos[i] - gpos[p]), ratio[p]
new = np.array(new)
NP = {b["n"]: new[i] for i, b in enumerate(gb)}

# ---------------------------------------------------------------- weights on the game's bones, four a vertex
USED = sorted({*MAP.values(), *SPINE, *NECK}, key=GI.get)
UI = {n: i for i, n in enumerate(USED)}


def chain(p, names):
    """Blend over a run of bones by where along it a point sits."""
    ends = np.array([NP[n] for n in names] + [NP["SKEL_Neck0" if names is SPINE else "SKEL_Head"]])
    a, d = ends[:-1], np.diff(ends, axis=0)
    ok = [k for k in range(len(names)) if np.linalg.norm(d[k]) > 1e-4]
    t = np.stack([np.clip(((p - a[k]) @ d[k]) / (d[k] @ d[k]), 0, 1) for k in ok], 1)
    dist = np.stack([np.linalg.norm(p - a[k] - t[:, [c]] * d[k], axis=1) for c, k in enumerate(ok)], 1)
    c = dist.argmin(1)
    k, u = np.array(ok)[c], t[np.arange(len(p)), c] - 0.5
    out, r = np.zeros((len(p), len(names))), np.arange(len(p))
    other = np.clip(k + np.where(u >= 0, 1, -1), 0, len(names) - 1)
    out[r, k] += 1 - abs(u)
    out[r, other] += abs(u)
    return out


final, worst = {}, 0.0
for n, (m, w) in parts.items():
    g = np.zeros((len(w), len(USED)))
    for i, s in enumerate(SRC):
        if s in MAP:
            g[:, UI[MAP[s]]] += w[:, i]
    for names, run in ((SPINE, ("spine_01.x", "spine_02.x", "spine_03.x")), (NECK, ("neck.x",))):
        k = w[:, [SI[r] for r in run]].sum(1)
        c = chain(after[n], names)
        if n not in (BODY, COAT, "Belt", *TAILS) and not n.startswith("Plane"):
            c = np.repeat(c.mean(0)[None], len(c), 0)  # small hard pieces stay one piece
        for q, b in enumerate(names):
            g[:, UI[b]] += k * c[:, q]
    order = np.argsort(-g, 1)
    drop = np.take_along_axis(g, order[:, 4:], 1).sum(1)
    if n == BODY:
        num["body_weight_dropped_max"], num["body_weight_dropped_mean"] = float(drop.max()), float(drop.mean())
    np.put_along_axis(g, order[:, 4:], 0, 1)
    final[n] = norm(g)
    if abs(final[n].sum(1) - 1).max() > 1e-6:
        raise SystemExit(f"{n}: vertices without weights")

# ---------------------------------------------------------------- proportions, before and after
def dist(P, *names):
    return float(sum(np.linalg.norm(P[b] - P[a]) for a, b in zip(names, names[1:])))


rows = []
for s, side in (("l", "left"), ("r", "right")):
    for label, names in (("upper arm", ("c_arm_twist_offset", "forearm_stretch")), ("forearm", ("forearm_stretch", "hand")),
                         ("hand to middle finger's last joint", ("hand", "middle1", "c_middle2", "c_middle3")),
                         ("thigh", ("thigh_twist", "leg_stretch")), ("lower leg", ("leg_stretch", "foot")),
                         ("ankle to toe joint", ("foot", "toes_01"))):
        rows.append([f"{label}, {side}", *(dist(P, *(f"{n}.{s}" for n in names)) for P in (J, JP))])
rows.append(["shoulder joint to shoulder joint", *(dist(P, "c_arm_twist_offset.l", "c_arm_twist_offset.r") for P in (J, JP))])
rows.append(["hip joint to hip joint", *(dist(P, "thigh_twist.l", "thigh_twist.r") for P in (J, JP))])
rows.append(["spine, hips to neck", *(dist(P, "root.x", "spine_02.x", "spine_03.x", "neck.x") for P in (J, JP))])
headv = bw[:, SI["head.x"]] > 0.95
for label, n, sel, ax in (("head width (mesh)", BODY, headv, 0), ("head depth (mesh)", BODY, headv, 1), ("head height (mesh)", BODY, headv, 2),
                          ("belt width (mesh)", "Belt", slice(None), 0), ("goggles width (mesh)", "Goggles_BODY", slice(None), 0)):
    rows.append([label, *(float(np.ptp(P[n][sel][:, ax])) for P in (before, after))])
num["proportions"] = [[l, b, a, a / b / S] for l, b, a in rows]

# ---------------------------------------------------------------- the work file: only Hank's game parts
scene = bpy.context.scene
for n, (m, _) in parts.items():
    m.vertices.foreach_set("co", after[n].ravel())
    m.name = "P3_" + n
    m.use_fake_user = True
    if m.shape_keys:
        raise SystemExit(f"{n} still has shape keys")
    m.update()
for o in list(D):
    bpy.data.objects.remove(o)
for c in list(bpy.data.collections):
    bpy.data.collections.remove(c)
col = bpy.data.collections.new("HANK_GAME")
scene.collection.children.link(col)
arm = bpy.data.armatures.new("HankGameSkeleton")
ao = bpy.data.objects.new("HankGameSkeleton", arm)
col.objects.link(ao)
bpy.context.view_layer.objects.active = ao
keep = set()  # the used bones and all above them; P4 writes the full set from hank_skeleton.json
for n in USED + ["SKEL_L_Toe0", "SKEL_R_Toe0", "PH_L_Hand", "PH_R_Hand"]:
    i = GI.get(n, -1)
    while i >= 0:
        keep.add(i)
        i = gb[i]["p"]
A = np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]], float)  # game axes -> work axes
bpy.ops.object.mode_set(mode="EDIT")
for i in sorted(keep):
    e = arm.edit_bones.new(gb[i]["n"])
    e.head, e.tail = (0, 0, 0), (0, 0.04, 0)
    R = A @ (GW[i][:3, :3] / np.linalg.norm(GW[i][:3, :3], axis=0))
    M = np.eye(4)
    M[:3, :3], M[:3, 3] = R, new[i]
    e.matrix = Matrix(M.tolist())
    p = gb[i]["p"]
    if p >= 0:
        e.parent = arm.edit_bones[gb[p]["n"]]
    e.use_deform = gb[i]["n"] in UI
bpy.ops.object.mode_set(mode="OBJECT")
ao.show_in_front = True
err = max(np.abs(np.array(arm.bones[gb[i]["n"]].matrix_local)[:3, :3]
                 - A @ (GW[i][:3, :3] / np.linalg.norm(GW[i][:3, :3], axis=0))).max() for i in keep)
num["bone_turn_error_max"] = float(err)
tris = {}
for n, (m, _) in parts.items():
    o = bpy.data.objects.new(n, m)
    m.use_fake_user = False
    col.objects.link(o)
    o.vertex_groups.clear()
    g = final[n]
    for i, b in enumerate(USED):
        idx = np.nonzero(g[:, i] > 0)[0]
        if len(idx):
            vg = o.vertex_groups.new(name=b)
            for v in idx:
                vg.add([int(v)], float(g[v, i]), "REPLACE")
    o.modifiers.new("Skeleton", "ARMATURE").object = ao
    o.parent = ao
    m.calc_loop_triangles()
    tris[n] = len(m.loop_triangles)
num["triangles"] = tris
num["bones_with_weights"] = len(USED)
num["max_weights_per_vertex"] = int(max((g > 0).sum(1).max() for g in final.values()))
scene["hank_scale"] = float(S)
scene.unit_settings.system, scene.unit_settings.scale_length = "METRIC", 1.0
bpy.data.orphans_purge(do_recursive=True)
os.makedirs(OUT, exist_ok=True)
json.dump({"feetY": FEET_Y, "height": JASON_HEIGHT, "scale": float(S), "axes": "game: Y up, facing +Z, metres",
           "joints": {b["n"]: w2g(new[i]).tolist() for i, b in enumerate(gb)}}, open(os.path.join(OUT, "hank_skeleton.json"), "w"), indent=0)
json.dump(num, open(os.path.join(OUT, "p3_numbers.json"), "w"), indent=1)
bpy.context.preferences.filepaths.save_version = 0
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "Hank_work.blend"), compress=True)
print("P3 DONE", json.dumps(num))
