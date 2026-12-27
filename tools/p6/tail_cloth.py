"""The first moving cloth for Hank: one bandana tail (own), or two flaps on the back that hang on cloths of the game (control).
  python tail_cloth.py own <importer app folder> <Hank.glb> <Bandana_TOP|Bandana_BOT> <cloth name> <out folder>
  python tail_cloth.py control <importer app folder> <out folder> <a game's cloth.zsm>...
Writes <out>/ties.json, for cloth_model.py, and for `own` <out>/<cloth name>.zsm (its bytes alone) with a report.

The tail is a tube: 49 rings of 6 points, 2.6 cm apart. Its cloth is a strip of two columns with a row at every second ring.
The first two rows lie on the collar and are fixed; from there it hangs free, 1.1 m.
"""
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import cloth_file as cf  # noqa: E402
from cloth_read import Mesh, R  # noqa: E402

FIRST, EVERY = 2, 2          # the first row's ring, and one row every so many rings
FIXED_ROWS = 2
REACH = 0.6                  # metres a free point may get away from where the animation alone puts it
MOST_BEHIND = 0.25           # metres looked for the coat behind the tail
FLAP = 0.01                  # the control's flaps lie this far outside the game's cloth (its own models: up to 0.03)
TAILS = ("Bandana_TOP", "Bandana_BOT")


# ---------- ties: visible points to cloth points ----------

def triangles(faces):
    """The triangles that points are tied to: in all 4,475 ties looked at in the game's models a face is cut into its corners
    0, 1, 2 and 2, 3, 0, named in this order."""
    out = []
    for f in faces:
        u = cf.corners_of(f)
        out += [(u[0], u[1], u[2]), (u[2], u[3], u[0])] if len(u) == 4 else [tuple(u)]
    return out


def tie(P, C, faces):
    """For each visible point the corners of the cloth triangle nearest to it, their weights, and how far off the triangle's
    own normal it is (metres). In the game's files a visible point always lies on the normal of one triangle of one face."""
    tri = np.array(triangles(faces))
    a, b, c = (C[tri[:, k]] for k in range(3))
    out = []
    for p in P:
        w = barycentric(p, a, b, c)
        q = w[:, :1] * a + w[:, 1:2] * b + w[:, 2:] * c
        d = np.linalg.norm(q - p, axis=1)
        k = int(np.argmin(d + 1e-7 * np.arange(len(d))))
        n = cf.unit(np.cross(b[k] - a[k], c[k] - a[k]))
        side = p - q[k]
        out.append((tri[k].tolist(), w[k], float(np.linalg.norm(side - n * (side @ n)))))
    return out


def barycentric(p, a, b, c):
    """The weights of the point of each triangle that is nearest to p."""
    ab, ac, ap = b - a, c - a, p - a
    d1, d2 = (ab * ap).sum(1), (ac * ap).sum(1)
    aa, bb, abac = (ab * ab).sum(1), (ac * ac).sum(1), (ab * ac).sum(1)
    det = np.maximum(aa * bb - abac * abac, 1e-20)
    v, w = (bb * d1 - abac * d2) / det, (aa * d2 - abac * d1) / det
    inside = (v >= 0) & (w >= 0) & (v + w <= 1)
    best = np.where(inside[:, None], np.stack([1 - v - w, v, w], 1), 0.0)
    dist = np.where(inside, 0.0, np.inf)
    for i, j, x, y in ((0, 1, a, b), (0, 2, a, c), (1, 2, b, c)):       # else the nearest place on an edge
        e = y - x
        t = np.clip(((p - x) * e).sum(1) / np.maximum((e * e).sum(1), 1e-20), 0, 1)
        d = np.linalg.norm(x + t[:, None] * e - p, axis=1)
        cand = np.zeros_like(best)
        cand[:, i], cand[:, j] = 1 - t, t
        take = ~inside & (d < dist)
        best[take], dist[take] = cand[take], d[take]
    return best


def words(corners, w, cloth):
    """A tied point's four numbers (the upper 20 bits of its bone numbers). CLOTH: 1 for the model's first cloth."""
    raw = [x * 255 for x in w]
    q = [int(x) for x in raw]
    for k in sorted(range(3), key=lambda k: q[k] - raw[k])[:255 - sum(q)]:
        q[k] += 1
    return [(c + 1) << 8 | x for c, x in zip(corners, q)] + [0xB2000 | cloth << 8]


# ---------- the tail ----------

def rings(P):
    """The tail's points ring by ring, from the knot down: it runs back over the collar, then hangs."""
    way = np.where(P[:, 2] > 0.70, P[:, 1], 0.14 + 0.70 - P[:, 2])
    order = np.argsort(way)
    out = np.split(order, np.where(np.diff(way[order]) > 0.012)[0] + 1)
    if {len(r) for r in out} != {6}:
        raise SystemExit("the tail is not made of rings of six points")
    return out


def strip(P, order):
    """Two columns of points along the tail, at the ends of every ring's width, and the faces between the rows."""
    points, rows = [], order[FIRST::EVERY]
    for r in rows:
        q = P[r]
        c = q.mean(0)
        wide = np.linalg.svd(q - c)[2][0]
        wide = wide if wide[0] > 0 else -wide
        half = np.abs((q - c) @ wide).max()
        points += [c - half * wide, c + half * wide]
    faces = [(2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2) for i in range(len(rows) - 1)]
    points = np.array(points)
    mid = faces[len(faces) // 2]
    n = np.cross(points[mid[2]] - points[mid[0]], points[mid[3]] - points[mid[1]])
    if n[1] < 0:                                   # the faces look away from the body (y is back), as in the game's files
        faces = [f[::-1] for f in faces]
    return points, faces


def hit(o, d, A, B, C):
    """The first triangle that a ray meets: (distance, triangle, weights of its corners), or None."""
    e1, e2 = B - A, C - A
    h = np.cross(np.broadcast_to(d, e2.shape), e2)
    det = (e1 * h).sum(1)
    ok = np.abs(det) > 1e-14
    f = 1 / np.where(ok, det, 1)
    s = o - A
    u = f * (s * h).sum(1)
    q = np.cross(s, e1)
    v, t = f * (q @ d), f * (e2 * q).sum(1)
    k = np.where(ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 0))[0]
    if not len(k):
        return None
    k = k[np.argmin(t[k])]
    return float(t[k]), int(k), (1 - u[k] - v[k], u[k], v[k])


def mix(parts, joaat):
    """[(joaat, weight)] from [(weight, [(bone name, weight)])]."""
    out = {}
    for w, inf in parts:
        for b, x in inf:
            out[joaat(b)] = out.get(joaat(b), 0.0) + w * x
    return sorted(out.items(), key=lambda x: -x[1])[:8]


def own(app, glb, tail, name, folder):
    sys.path.insert(0, os.path.join(app, "tools", "zdd"))
    import writer
    rest = writer.game_rest(os.path.join(app, "importer", "data", "skeleton_male.json"))
    t = writer.load_character(glb, rest, True, tail, whole=False)
    body = writer.load_character(glb, rest, True, skip=TAILS, whole=False)
    P, B, T = np.array(t.positions), np.array(body.positions), np.array(body.triangles)
    order = rings(P)
    points, faces = strip(P, order)
    n = len(points)
    reach = np.array([0.0] * (2 * FIXED_ROWS) + [REACH] * (n - 2 * FIXED_ROWS))
    shape = cf.Shape(points, faces, reach)

    # each cloth point moves with the tail's own bones, and the coat behind it with the coat's
    A3, B3, C3 = B[T[:, 0]], B[T[:, 1]], B[T[:, 2]]
    bones, under, side, away = [], [], [], []
    for i, p in enumerate(points):
        r = order[FIRST + EVERY * (i // 2)]
        near = r[np.argsort(np.linalg.norm(P[r] - p, axis=1))[:2]]
        bones.append(mix([(0.5, t.influences[k]) for k in near], writer.joaat))
        h = hit(p, -shape.normals[i], A3, B3, C3)
        if h and h[0] <= MOST_BEHIND:
            side.append(-h[0])
            under.append(mix([(w, body.influences[T[h[1]][k]]) for k, w in enumerate(h[2])], writer.joaat))
        else:
            side.append(-MOST_BEHIND)
            under.append(bones[-1])
        away.append(float(np.linalg.norm(B - p, axis=1).min()))
    data = cf.cloth(shape, name, material="robe", bones=bones, body=under, body_side=np.array(side))

    ties, seen = [], []
    first = {int(k): i for i, r in enumerate(order) for k in r}
    for i, (p, (c, w, off)) in enumerate(zip(P, tie(P, points, faces))):
        if first[i] >= FIRST:
            ties.append((p.tolist(), words(c, w, 1)))
            seen.append(off)
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, name + ".zsm"), "wb") as f:
        f.write(data)
    with open(os.path.join(folder, "ties.json"), "w", encoding="utf-8") as f:
        json.dump({"points": [p for p, _ in ties], "words": [w for _, w in ties], "part": P.tolist()}, f)
    m = Mesh(R(data), 0x28)
    print(f"{name}: {n} cloth points in {n // 2} rows, {2 * FIXED_ROWS} fixed, {len(faces)} faces, {m.nl // 8} batches of links; {len(data):,} bytes")
    print(f"  hangs {max(shape.leash.values()):.2f} m; rows {np.mean([shape.length[e] for e in shape.length if e[1] - e[0] == 2]) * 100:.1f} cm apart, {shape.length[(0, 1)] * 100:.1f} cm wide")
    print(f"  the coat behind it: {-max(side) * 1000:.0f} to {-min(side) * 1000:.0f} mm; nearest point of the coat {min(away) * 1000:.0f} mm")
    print(f"  {len(ties)} of the tail's {len(P)} points are tied; at most {max(seen) * 1000:.2f} mm beside their triangle's normal")
    return shape


# ---------- the control ----------

def control(app, folder, files):
    """Flaps the shape of the game's own cloths, FLAP outside them, seen from both sides. Each triangle is apart, so that its
    points lie exactly on its own normal."""
    with open(os.path.join(app, "importer", "data", "skeleton_male.json"), encoding="utf-8") as f:
        names = [b["n"] for b in json.load(f)["bones"]]
    sys.path.insert(0, os.path.join(app, "tools", "zdd"))
    import writer
    called = {writer.joaat(x): x for x in names}
    extra = {"points": [], "normals": [], "triangles": [], "influences": []}
    ties = []
    for number, path in enumerate(files, 1):
        m = Mesh(R(path), 0x28)
        C, faces = m.pts[:, :3].astype(float), m.faces().tolist()
        s = cf.Shape(C, faces, m.near()[:, 0] / 4096)
        weights = [[(called[h], w / 255) for h, w in inf] for inf in m.bones(0x180)]
        P = []
        for t in triangles(faces):
            n = cf.unit(np.cross(C[t[1]] - C[t[0]], C[t[2]] - C[t[0]]))
            for back in (False, True):
                at = len(extra["points"])
                for k, v in enumerate(t):
                    p = C[v] + (FLAP - (0.002 if back else 0)) * n
                    P.append(p)
                    extra["points"].append(p.tolist())
                    extra["normals"].append((-n if back else n).tolist())
                    extra["influences"].append(weights[v])
                    ties.append((p.tolist(), words(t, [float(j == k) for j in range(3)], number)))
                extra["triangles"].append([at + 2, at + 1, at] if back else [at, at + 1, at + 2])
        P = np.array(P)
        print(f"cloth {number}: {os.path.basename(path)}, {m.n} points, {len(faces)} faces; flaps at x {P[:, 0].min():.2f}..{P[:, 0].max():.2f}, "
              f"y {P[:, 1].min():.2f}..{P[:, 1].max():.2f}, z {P[:, 2].min():.2f}..{P[:, 2].max():.2f}")
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "ties.json"), "w", encoding="utf-8") as f:
        json.dump({"points": [p for p, _ in ties], "words": [w for _, w in ties], "part": [], "extra": extra}, f)
    print(f"  {len(ties)} points are tied, each on its triangle's normal")


if __name__ == "__main__":
    what, app, *rest_ = sys.argv[1:]
    if what == "own":
        own(app, *rest_)
    else:
        control(app, rest_[0], rest_[1:])
