"""The coat below the waist as moving cloth: one open sheet from the left front edge round the back to the right one, slit at the back.
  python coat.py <importer app folder> <Hank_tails.glb> <folder with the tails' ties.json> <out folder>
Writes <out>/csw_hank_coat.zsm and <out>/ties_all.json (the tails' ties with the coat's as cloth 3, for tools/p6/cloth_model.py).
The model itself is not changed. Pattern: the skirt of the game's bathrobe, 21 points round, a row every 7 cm, the top row fixed.
The coat is a shell of two layers some 7 mm apart; the cloth lies between them. The lower buttons and their threads hang on it too.
"""
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "p6"))
import cloth_file as cf  # noqa: E402
import tail_cloth as tc  # noqa: E402

NAME, NUMBER = "csw_hank_coat", 3
TOP, END = 0.075, -0.795              # the fixed row, just under the belt's upper edge; the last row, just under the longest rag
FRAYED = -0.60                        # below this the hem is torn: the sheet's shape is carried on from above
HALF = 10                             # faces from a front edge to the middle of the back
ROWS = 12                             # faces from top to end
REACH, MOST = 0.45, 0.30              # metres a point may get away from its pose for each metre below the fixed row, and at most
FRICTION = 0.5                        # the game uses 0.2 to 0.9
BEHIND = 0.35                         # metres looked for the body behind the coat
DISC, CLEAR = 0.07, 0.012             # metres round a point that count as behind it; metres the sheet stays away from the body (half the coat is 4 mm)
MARGIN = 0.004                        # metres the sheet goes past the coat's edges, so that every visible point lies on a face
FASTENERS = ("button_", "thread")


def middle(z):
    """The y of the axis the coat is looked at from: its rings are open towards the front all the way down."""
    return float(np.interp(z, [-0.75, 0.08], [0.12, 0.0]))


def rings(P, T, zs, step):
    """For every height and direction (0 = back, + = the character's left) the middle of the coat's two layers, seen from the axis."""
    phis = np.arange(-np.pi, np.pi, step)
    lo, hi = np.full((len(zs), len(phis)), np.inf), np.full((len(zs), len(phis)), -np.inf)
    q = P[T]
    for k, z in enumerate(zs):
        s = q[:, :, 2] - z
        for t, u in zip(*(x[(s.min(1) < 0) & (s.max(1) > 0)] for x in (q, s))):
            cut = [t[i] + u[i] / (u[i] - u[(i + 1) % 3]) * (t[(i + 1) % 3] - t[i]) for i in range(3) if u[i] * u[(i + 1) % 3] < 0]
            if len(cut) != 2:
                continue
            n = max(2, int(np.linalg.norm(cut[1] - cut[0]) / 0.002))
            line = cut[0] + np.linspace(0, 1, n)[:, None] * (cut[1] - cut[0])
            x, y = line[:, 0], line[:, 1] - middle(z)
            i = ((np.arctan2(x, y) + np.pi) / step).astype(int) % len(phis)
            r = np.hypot(x, y)
            np.minimum.at(lo[k], i, r)
            np.maximum.at(hi[k], i, r)
    return phis + step / 2, (np.where(np.isfinite(lo), lo, np.nan) + np.where(np.isfinite(lo), hi, np.nan)) / 2


def smooth(v, n):
    for _ in range(n):
        v[1:-1] = (v[:-2] + 2 * v[1:-1] + v[2:]) / 4
    return v


def sheet(P, T, log):
    """The cloth's points and faces."""
    zs = np.arange(TOP + 0.01, END - 0.005, -0.01)
    phis, R = rings(P, T, zs, np.radians(1.5))
    have = np.isfinite(R)
    left, right = (np.array([phis[h][np.argmin(phis[h]) if w < 0 else np.argmax(phis[h])] if h.any() else np.nan for h in have]) for w in (-1, 1))
    # the slit: the widest gap near the middle of the back
    gap = []
    for h in have:
        near = np.where(np.abs(phis) < 0.6)[0]
        empty, best, run = ~h[near], (0, 0), 0
        for i, e in enumerate(empty):
            run = run + 1 if e else 0
            if run > best[0]:
                best = run, i
        gap.append((phis[near[best[1] - best[0] + 1]], phis[near[best[1]]]) if best[0] >= 2 else (np.nan, np.nan))
    gap = np.array(gap)
    slit = zs[next(k for k in range(len(zs)) if np.isfinite(gap[k:, 0]).all() or np.isfinite(gap[k:k + 12, 0]).all())]
    whole = zs > FRAYED

    def carry(v, use, way):
        """v down the coat: smoothed where it is whole, carried on in a straight line below, and turned outwards (WAY: -1 or 1) just so far
        that the longest rag is still inside."""
        out = v.copy()
        a = np.polyfit(zs[use][-12:], v[use][-12:], 1)
        last = np.where(use)[0][-1]
        out[last + 1:] = np.polyval(a, zs[last + 1:]) + v[use][-3:].mean() - np.polyval(a, zs[use][-3:]).mean()
        i = np.where(use)[0][0]
        out[i:] = smooth(out[i:], 6)
        deep = np.maximum(zs[last - 12] - zs, 0)
        there = np.isfinite(v) & (np.arange(len(zs)) > last)
        if there.any():
            out += way * deep * max(0.0, np.max(way * (v - out)[there] / deep[there]))
        return out
    left, right = carry(left, whole, -1), carry(right, whole, 1)
    open_ = whole & (zs <= slit) & np.isfinite(gap[:, 0])
    down_ = [np.where(open_, gap[:, i], np.nan) for i in (0, 1)]
    way_ = (carry(down_[0], open_, 0) + carry(down_[1], open_, 0)) / 2
    for k in np.where(~whole)[0]:                     # among the rags other gaps are as wide: only the one around the slit's own line counts
        l_, r_ = phis[have[k] & (phis < way_[k])], phis[have[k] & (phis > way_[k])]
        if len(l_) and len(r_) and r_[0] - l_[-1] > np.radians(5):
            down_[0][k], down_[1][k] = l_[-1], r_[0]
    gl, gr = carry(down_[0], open_, 1), carry(down_[1], open_, -1)
    back = float((gl + gr)[zs <= slit][0] / 2)
    log(f"  front edges at {np.degrees(left[0]):.0f} and {np.degrees(right[0]):.0f} degrees at the waist, {np.degrees(left[-1]):.0f} and {np.degrees(right[-1]):.0f} at the hem; "
        f"the slit starts at z {slit:.2f}, {np.degrees(gr[-1] - gl[-1]):.0f} degrees wide at the hem")
    # holes are filled from their sides; below the last whole ring, and past the edges, the shape goes on
    F = np.empty_like(R)
    for k in range(len(zs)):
        F[k] = np.interp(phis, phis[have[k]], R[k][have[k]]) if have[k].any() else np.nan
    last = np.where(whole)[0][-1]
    up = np.arange(last - 14, last + 1)
    slope = np.array([np.polyfit(zs[up], F[up, j], 1)[0] for j in range(len(phis))])
    slope = np.convolve(np.r_[slope[-8:], slope, slope[:8]], np.ones(17) / 17, "valid")
    # among the rags: the shape from above, corrected by a wide average of what is there
    on = F[last] + slope * (zs[:, None] - zs[last])
    near = lambda n, w: np.exp(-0.5 * ((np.arange(n)[:, None] - np.arange(n)) / w) ** 2)
    down, round_ = near(len(zs), 4), near(len(phis), 8)
    rest_ = np.where(have, R - on, 0)
    mean = down @ rest_ @ round_ / (down @ have.astype(float) @ round_ + 3)
    for k in range(last - 4, len(zs)):
        w = np.clip((k - last + 4) / 5, 0, 1)
        F[k] = (1 - w) * np.nan_to_num(F[k]) + w * (on[k] + mean[k])
    around = near(len(phis), 1.5)
    F = F @ (around / around.sum(0))

    def at(phi, z):
        k = np.clip((zs[0] - z) / 0.01, 0, len(zs) - 1.001)
        i = int(k)
        r = (1 - k + i) * np.interp(phi, phis, F[i]) + (k - i) * np.interp(phi, phis, F[i + 1])
        return np.stack([r * np.sin(phi), middle(z) + r * np.cos(phi), np.full_like(r, z)], -1)
    upper = max(2, round((TOP - slit) / (TOP - END) * ROWS))
    heights = [*np.linspace(TOP, slit + 0.01, upper + 1), *np.linspace(slit + 0.01, END, ROWS - upper + 1)[1:]]

    def row(z):
        """Points at equal steps along the coat, from the left edge (minus x) to the middle and from there to the right one."""
        out = []
        below = z < slit + 0.005
        for a, b in ((left, gl), (gr, right)):
            u, v = np.interp(-z, -zs, a), (np.interp(-z, -zs, b) if below or b is right else back)
            u = u if below or a is left else back
            f = np.linspace(u, v, 200)
            C = at(f, z)
            s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(C, axis=0), axis=1))]
            want = np.linspace(-MARGIN if a is left or below else 0, s[-1] + (MARGIN if b is right or below else 0), HALF + 1)
            Q = np.stack([np.interp(want, s, C[:, c]) for c in range(3)], 1)
            for w, e, i in ((want[0], (C[0] - C[4]), 0), (s[-1] - want[-1], (C[-1] - C[-5]), -1)):      # past the edge, straight on
                if w < 0:
                    Q[i] += -w * e / np.linalg.norm(e)
            out.append(Q)
        return out
    points, number = [], []
    for z in heights:
        A, B = row(z)
        apart = z < slit + 0.005
        rows = np.concatenate([A, B if apart else B[1:]])
        at0 = len(points)
        points += rows.tolist()
        number.append((list(range(at0, at0 + HALF + 1)), [at0 + HALF + (1 if apart else 0) + i for i in range(HALF + 1)]))
    faces = [(a[i], b[i], b[i + 1], a[i + 1]) for up_, dn in zip(number, number[1:]) for a, b in zip(up_, dn) for i in range(HALF)]
    points = np.array(points)
    n = np.cross(points[faces[HALF][2]] - points[faces[HALF][0]], points[faces[HALF][3]] - points[faces[HALF][1]])
    c = points[list(faces[HALF])].mean(0)
    if n[0] * c[0] + n[1] * (c[1] - middle(c[2])) < 0:
        faces = [f[::-1] for f in faces]
    return points, faces, slit


def main(app, glb, tails, out):
    sys.path.insert(0, os.path.join(app, "tools", "zdd"))
    import writer
    rest = writer.game_rest(os.path.join(app, "importer", "data", "skeleton_male.json"))
    get = lambda **k: writer.load_character(glb, rest, True, whole=False, **k)
    coat, body = get(only="Trench_Coat"), get(skip=(*tc.TAILS, "Trench_Coat", *FASTENERS))
    P, T = np.array(coat.positions), np.array(coat.triangles)
    low = (P[T][:, :, 2].min(1) < TOP + 0.03) & (np.abs(P[T][:, :, 0]).max(1) < 0.40)
    points, faces, slit = sheet(P, T[low], print)
    depth = TOP - points[:, 2]
    reach = np.where(depth < 1e-6, 0.0, np.minimum(REACH * depth, MOST))
    shape = cf.Shape(points, faces, reach)

    B, N = np.array(body.positions), np.array(body.normals)
    bones, under, side = [], [], []
    for v, p in enumerate(points):
        d = np.linalg.norm(P - p, axis=1)
        k = np.argsort(d)[:6]
        w = 1 / np.maximum(d[k], 0.003)
        bones.append(tc.mix([(x / w.sum(), coat.influences[i]) for x, i in zip(w, k)], writer.joaat))
        # the body behind the point: what of it comes nearest within a disc as wide as a face, since a flat face cuts the corner of a round leg
        n = shape.normals[v]
        d = (p - B) @ n
        beside = np.linalg.norm(p - B - d[:, None] * n, axis=1)
        there = np.where((beside < DISC) & (d > -0.03) & (d < BEHIND) & (N @ n > 0.2))[0]
        if len(there):
            k = there[np.argsort(d[there])[:6]]
            side.append(-max(d[k[0]] - CLEAR, 0.0))
            under.append(tc.mix([(1 / len(k), body.influences[i]) for i in k], writer.joaat))
        else:
            # between the legs: a plane that lies against the back of both, held half by each. Without it the flap beside the slit
            # slipped to the front of a leg when he sat down, and stayed there
            gap, hold = [], []
            for leg in (B[:, 0] < 0, B[:, 0] > 0):
                near = np.where(leg & (np.abs(B[:, 2] - p[2]) < 0.06) & (np.abs(B[:, 0]) < 0.3))[0]
                d = (p - B[near]) @ shape.normals[v]
                k = np.argmin(d)
                gap.append(d[k])
                hold.append((0.5, body.influences[near[k]]))
            side.append(-max(min(gap) - CLEAR, 0.0))
            under.append(tc.mix(hold, writer.joaat))
    data = cf.cloth(shape, NAME, material="robe", bones=bones, body=under, body_side=np.array(side), friction=FRICTION)
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, NAME + ".zsm"), "wb") as f:
        f.write(data)
    side = np.array(side)
    near = side[(side > -1) & (reach > 0)]
    print(f"{NAME}: cloth {NUMBER}, {shape.n} points, {len(faces)} faces, {(reach <= 0).sum()} fixed, {len(data):,} bytes; hangs {max(shape.leash.values()):.2f} m; "
          f"faces {np.percentile(list(shape.length.values()), [0, 50, 100]).round(3).tolist()} m a side; the body is behind {len(near)} points, {-near.max() * 1000:.0f} to {-near.min() * 1000:.0f} mm")

    with open(os.path.join(tails, "ties.json"), encoding="utf-8") as f:
        ties = json.load(f)
    for what, ch, use in (("coat", coat, P[:, 2] < TOP), *((n, c, np.array(c.positions)[:, 2] < TOP) for n in FASTENERS for c in [get(only=n)])):
        Q = np.array(ch.positions)
        i = np.where(use & (np.abs(Q[:, 0]) < 0.40))[0]
        got = tc.tie(Q[i], points, faces)
        off = np.array([o for *_, o in got])
        gone = np.linalg.norm(Q[i] - np.array([(np.array(w)[:, None] * points[c]).sum(0) for c, w, _ in got]), axis=1)
        ties["points"] += Q[i].tolist()
        ties["words"] += [tc.words(c, w, NUMBER) for c, w, _ in got]
        print(f"  {what}: {len(i)} of {len(Q)} points tied, up to {gone.max() * 1000:.1f} mm off the sheet; beside the normal: half under {np.median(off) * 1000:.2f}, 99 % under "
              f"{np.percentile(off, 99) * 1000:.2f}, worst {off.max() * 1000:.2f} mm")
    with open(os.path.join(out, "ties_all.json"), "w", encoding="utf-8") as f:
        json.dump(ties, f)
    return shape


if __name__ == "__main__":
    main(*sys.argv[1:5])
