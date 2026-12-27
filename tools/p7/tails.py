"""Both bandana tails as moving cloth, each with a cloth of its own, fixed only inside the knot.
  python tails.py <importer app folder> <Hank.glb> <out folder>
Writes <out>/Hank_tails.glb (Hank with the two tails laid anew, everything else byte for byte), <out>/csw_hank_tail_left.zsm and
_right.zsm, and <out>/ties.json for tools/p6/cloth_model.py. Hank.glb is only read.

A tail is a ribbon: 49 rings of 6 points, 35 mm wide, 2.4 mm thick, 2.6 cm between rings; the knot ends at ring 2. In the original it
stands out 5 cm from the knot and then drops clear of the collar. The game measures from this rest shape how far a point may go and where
the body behind it is, so here the ribbon is laid the way it hangs: out of the knot, down over the collar, along the back. Its length,
width and thickness stay.
"""
import json
import os
import struct
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "p6"))
import cloth_file as cf  # noqa: E402
import tail_cloth as tc  # noqa: E402

SIDES = (("Bandana_TOP", "csw_hank_tail_left", 0.013), ("Bandana_BOT", "csw_hank_tail_right", 0.008))    # part, cloth, metres from the coat
KNOT = 2                                              # the last ring inside the knot
ROWS = [0, *range(2, 49, 2)]                       # the rings that get a row of cloth points, evenly: closer ones near the knot stretched twice as much
FIXED_ROWS = 2
REACH = 0.8                                           # metres a free point may get away from its pose; at 0.6 the running tail had a kink, the game goes up to 1.0
BEND = 0.06                                           # radius of the bend behind the knot: a tighter one leaves the ribbon far off its even rows
FOLLOW = 8                                            # over so many rings the head's hold passes to the back
SLACK = 0.004                                         # metres a point may come nearer than the coat's surface: the tie's own error
BELOW = 0.10                                          # metres a point may hang lower or higher than at rest: the coat is looked at there too
HEAD = "SKEL_Head"


def smooth(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def back_of(B, T, xs, zs):
    """The coat's outer surface seen from behind: the greatest y for each x and z."""
    A, U, V = B[T[:, 0]], B[T[:, 1]], B[T[:, 2]]
    out = np.full((len(xs), len(zs)), -np.inf)
    lo, hi = np.minimum(np.minimum(A, U), V), np.maximum(np.maximum(A, U), V)
    det = (U[:, 0] - A[:, 0]) * (V[:, 2] - A[:, 2]) - (V[:, 0] - A[:, 0]) * (U[:, 2] - A[:, 2])
    for i, x in enumerate(xs):
        for j, z in enumerate(zs):
            k = np.where((lo[:, 0] <= x) & (hi[:, 0] >= x) & (lo[:, 2] <= z) & (hi[:, 2] >= z) & (np.abs(det) > 1e-12))[0]
            if not len(k):
                continue
            a, u, v, d = A[k], U[k], V[k], det[k]
            p = ((x - a[:, 0]) * (v[:, 2] - a[:, 2]) - (v[:, 0] - a[:, 0]) * (z - a[:, 2])) / d
            q = ((u[:, 0] - a[:, 0]) * (z - a[:, 2]) - (x - a[:, 0]) * (u[:, 2] - a[:, 2])) / d
            ok = (p >= 0) & (q >= 0) & (p + q <= 1)
            if ok.any():
                out[i, j] = (a[:, 1] + p * (u[:, 1] - a[:, 1]) + q * (v[:, 1] - a[:, 1]))[ok].max()
    return out


def way_down(start, away, xs, zs, back, x_of, length):
    """The ribbon's middle line from the knot: a quarter bend, then straight down, pushed out by whatever of the coat is higher up."""
    y0, z0 = start
    line = [(y0 + BEND * np.sin(a), z0 - BEND * (1 - np.cos(a))) for a in np.linspace(0, np.pi / 2, 16)]
    y, z, s = *line[-1], BEND * np.pi / 2
    while s < length:
        z -= 0.002
        x = x_of(s)
        near = back[(xs >= x - 0.019) & (xs <= x + 0.019)][:, (zs <= z + 0.012) & (zs >= z - 0.022)]
        want = max(y, near.max() + away)              # hanging, it never swings back in under a higher place
        step = min(want - y, 0.002)                   # and it goes over a bulge at 45 degrees at most
        s += float(np.hypot(step, 0.002))
        y += step
        line.append((y, z))
    line = np.array(line)
    for _ in range(12):                               # rounder corners
        line[1:-1] = (line[:-2] + 2 * line[1:-1] + line[2:]) / 4
    return line


def lay(P, N, inf, order, back, xs, zs, away):
    """New places, normals and bones for a tail."""
    C = np.array([P[r].mean(0) for r in order])
    gap = np.linalg.norm(np.diff(C, axis=0), axis=1)
    far = np.r_[0, np.cumsum(gap)]
    x_of = lambda s: float(np.interp(s + far[KNOT], far, C[:, 0]))
    line = way_down(C[KNOT, 1:], away, xs, zs, back, x_of, far[-1] - far[KNOT] + 0.03)
    went = np.r_[0, np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))]
    D, at = C.copy(), 0.0
    for i in range(KNOT + 1, len(C)):                 # each ring as far from the last one as it was
        dx = C[i, 0] - C[i - 1, 0]
        at += np.sqrt(max(gap[i - 1] ** 2 - dx * dx, 0))
        D[i, 1:] = [np.interp(at, went, line[:, k]) for k in (0, 1)]

    def frames(X, wides):
        t = np.gradient(X, axis=0)
        t /= np.linalg.norm(t, axis=1)[:, None]
        w = wides - (wides * t).sum(1)[:, None] * t
        w /= np.linalg.norm(w, axis=1)[:, None]
        return np.stack([w, np.cross(t, w), t], 1)
    wides = []
    for r, c in zip(order, C):
        w = np.linalg.svd(P[r] - c)[2][0]
        wides.append(w if w[0] > 0 else -w)
    old, new = frames(C, np.array(wides)), frames(D, np.array(wides))
    P2, N2, inf2 = P.copy(), N.copy(), list(inf)
    for i, r in enumerate(order):
        if i <= KNOT:
            continue
        w, q = np.array(wides[i]), P[r] - C[i]
        flat = np.linalg.svd(q)[2][1]                 # the ring's own plane: across and through
        flat = flat if flat @ old[i][1] > 0 else -flat
        P2[r] = D[i] + np.outer(q @ w, new[i][0]) + np.outer(q @ flat, new[i][1])
        n = N[r] @ old[i].T @ new[i]
        N2[r] = n / np.linalg.norm(n, axis=1)[:, None]
        h = float(1 - smooth((i - KNOT) / FOLLOW))
        for k in r:
            rest = {b: x for b, x in inf[k] if b != HEAD}
            total = sum(rest.values())
            if total < 1e-3:
                rest, total = {"SKEL_Spine6": 1.0, "SKEL_Spine5": 1.0}, 2.0
            mix = {HEAD: h, **{b: x / total * (1 - h) for b, x in rest.items()}}
            four = sorted(((b, x) for b, x in mix.items() if x > 1e-4), key=lambda x: -x[1])[:4]
            inf2[k] = [(b, x / sum(y for _, y in four)) for b, x in four]
    return P2, N2, inf2


def new_glb(source, target, tails):
    """The .glb with other places, normals and bones for the points of TAILS {part: (places, normals, bones)}."""
    with open(source, "rb") as f:
        b = bytearray(f.read())
    n = struct.unpack_from("<I", b, 12)[0]
    G, base = json.loads(b[20:20 + n]), 28 + n
    joints = {G["nodes"][k]["name"]: i for i, k in enumerate(G["skins"][0]["joints"])}
    for node in G["nodes"]:
        if node.get("name") not in tails:
            continue
        prim, = G["meshes"][node["mesh"]]["primitives"]
        P, N, inf = tails[node["name"]]
        J, W = np.zeros((len(P), 4), int), np.zeros((len(P), 4))
        for i, row in enumerate(inf):
            for k, (name, w) in enumerate(row):
                J[i, k], W[i, k] = joints[name], w
        for what, v in (("POSITION", np.stack([P[:, 0], P[:, 2], -P[:, 1]], 1)), ("NORMAL", np.stack([N[:, 0], N[:, 2], -N[:, 1]], 1)), ("JOINTS_0", J), ("WEIGHTS_0", W)):
            a = G["accessors"][prim["attributes"][what]]
            view = G["bufferViews"][a["bufferView"]]
            t = np.dtype({5121: "u1", 5123: "<u2", 5126: "<f4"}[a["componentType"]])
            at, step = base + view.get("byteOffset", 0) + a.get("byteOffset", 0), view.get("byteStride") or t.itemsize * v.shape[1]
            v = v.astype(t)
            for i in range(len(v)):
                b[at + i * step:at + i * step + t.itemsize * v.shape[1]] = v[i].tobytes()
            if "min" in a:
                a["min"], a["max"] = v.min(0).astype(float).tolist(), v.max(0).astype(float).tolist()
    head = json.dumps(G, separators=(",", ":"), ensure_ascii=False).encode()
    head += b" " * (-len(head) % 4)
    out = bytearray(b[:12]) + struct.pack("<I", len(head)) + b[16:20] + head + b[20 + n:]
    struct.pack_into("<I", out, 8, len(out))
    with open(target, "wb") as f:
        f.write(out)


def cloth_of(t, body, name, back, xs, zs, joaat):
    """The tail's cloth: two columns of points, only the rows in the knot fixed."""
    P, B, T = np.array(t.positions), np.array(body.positions), np.array(body.triangles)
    order = rings(t)
    points = []
    for i in ROWS:
        q = P[order[i]]
        c, w = q.mean(0), np.linalg.svd(q - q.mean(0))[2][0]
        w = w if w[0] > 0 else -w
        half = np.abs((q - c) @ w).max()
        points += [c - half * w, c + half * w]
    points = np.array(points)
    faces = [(2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2) for i in range(len(ROWS) - 1)]
    mid = faces[len(faces) // 2]
    if np.cross(points[mid[2]] - points[mid[0]], points[mid[3]] - points[mid[1]])[1] < 0:      # they look away from the body
        faces = [f[::-1] for f in faces]
    n = len(points)
    shape = cf.Shape(points, faces, [0.0] * (2 * FIXED_ROWS) + [REACH] * (n - 2 * FIXED_ROWS))
    bones, under, side = [], [], []
    A3, B3, C3 = B[T[:, 0]], B[T[:, 1]], B[T[:, 2]]
    for v, p in enumerate(points):
        ring = ROWS[v // 2]
        r = order[ring]
        near = r[np.argsort(np.linalg.norm(P[r] - p, axis=1))[:2]]
        bones.append(tc.mix([(0.5, t.influences[k]) for k in near], joaat))
        # the coat behind the point and a little above and below it, as the point's own normal sees it
        gap = tc.MOST_BEHIND
        for i in np.where(np.abs(xs - p[0]) <= 0.022)[0]:
            for j in np.where(np.abs(zs - p[2]) <= BELOW)[0]:
                if np.isfinite(back[i, j]) and shape.normals[v][1] > 0.3:
                    q = np.array([p[0], back[i, j], zs[j]])
                    gap = min(gap, float((p - q) @ np.array([0, 1, 0]) * shape.normals[v][1]))
        side.append(-max(gap + SLACK, 0.0))
        h = float(1 - smooth((ring - KNOT) / FOLLOW))
        k = tc.hit(p, np.array([0, -1.0, 0]), A3, B3, C3)
        coat = tc.mix([(w, body.influences[T[k[1]][c]]) for c, w in enumerate(k[2])], joaat) if k and k[0] < tc.MOST_BEHIND else bones[-1]
        both = {joaat(HEAD): h}
        for b, w in coat:
            both[b] = both.get(b, 0) + (1 - h) * w
        under.append(sorted(((b, w) for b, w in both.items() if w > 1e-4), key=lambda x: -x[1])[:8])
    data = cf.cloth(shape, name, material="robe", bones=bones, body=under, body_side=np.array(side))
    return data, shape, order, side


def rings(t):
    """The tail's points ring by ring. The points of a ring follow no order in the file, but the picture's v runs along the tail."""
    v = np.array(t.uvs)[:, 1]
    out = {}
    for i in range(len(v)):
        out.setdefault(int(np.argmin(np.abs(RING_V - v[i]))), []).append(i)
    if len(out) != 49 or {len(x) for x in out.values()} != {6}:
        raise SystemExit("the tail is not made of 49 rings of six points")
    return [np.array(out[i]) for i in range(49)]


RING_V = None


def main(app, glb, out):
    global RING_V
    sys.path.insert(0, os.path.join(app, "tools", "zdd"))
    import writer
    os.makedirs(out, exist_ok=True)
    rest = writer.game_rest(os.path.join(app, "importer", "data", "skeleton_male.json"))
    body = writer.load_character(glb, rest, True, skip=tc.TAILS, whole=False)
    B, T = np.array(body.positions), np.array(body.triangles)
    xs, zs = np.arange(-0.14, 0.1401, 0.007), np.arange(-0.62, 0.7001, 0.008)
    back = back_of(B, T, xs, zs)
    moved = {}
    for part, _, away in SIDES:
        t = writer.load_character(glb, rest, True, part, whole=False)
        P, N = np.array(t.positions), np.array(t.normals)
        order = tc.rings(P)                           # by place, as the original lies
        v = np.array([np.mean([t.uvs[k][1] for k in r]) for r in order])
        if np.abs(np.diff(v)).min() < 1e-3 or RING_V is not None and np.abs(v - RING_V).max() > 1e-3:
            raise SystemExit("the rings can't be told apart in the picture")
        RING_V = v
        moved[part] = lay(P, N, t.influences, order, back, xs, zs, away)
        Q = moved[part][0]
        was, now = ([np.linalg.norm(X[b].mean(0) - X[a].mean(0)) for a, b in zip(order[:-1], order[1:])] for X in (P, Q))
        print(f"{part}: laid anew; {sum(was):.3f} m long before, {sum(now):.3f} m now; its end at z {P[order[-1]].mean(0)[2]:.3f} before, {Q[order[-1]].mean(0)[2]:.3f} now")
    target = os.path.join(out, "Hank_tails.glb")
    new_glb(glb, target, moved)
    ties = {"points": [], "words": [], "part": []}
    for number, (part, name, _) in enumerate(SIDES, 1):
        t = writer.load_character(target, rest, True, part, whole=False)
        data, shape, order, side = cloth_of(t, body, name, back, xs, zs, writer.joaat)
        P, off = np.array(t.positions), []
        first = {int(k): i for i, r in enumerate(order) for k in r}
        for i, (p, (c, w, o)) in enumerate(zip(P, tc.tie(P, shape.P, shape.F))):
            if first[i] >= ROWS[0]:
                ties["points"].append(p.tolist())
                ties["words"].append(tc.words(c, w, number))
                off.append(o)
        ties["part"] += P.tolist()
        with open(os.path.join(out, name + ".zsm"), "wb") as f:
            f.write(data)
        print(f"{name}: cloth {number}, {shape.n} points in {len(ROWS)} rows, {2 * FIXED_ROWS} fixed, {len(data):,} bytes; hangs {max(shape.leash.values()):.2f} m free; "
              f"room to the coat {-max(side[4:]) * 1000:.0f} to {-min(side[4:]) * 1000:.0f} mm; {len(off)} points tied, at most {max(off) * 1000:.2f} mm beside the normal")
    with open(os.path.join(out, "ties.json"), "w", encoding="utf-8") as f:
        json.dump(ties, f)


if __name__ == "__main__":
    main(*sys.argv[1:4])
