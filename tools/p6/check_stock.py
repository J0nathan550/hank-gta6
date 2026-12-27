"""Proves cloth_file.py on the game's own files: takes the basic numbers of each simple stock cloth (points, faces, how far a
point may move, bones, material), rebuilds the file and compares every derived field with the original.
  python check_stock.py <folder with .zsm files, as `vicerpf extract` writes them>"""
import collections
import glob
import os
import struct
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cloth_file as cf  # noqa: E402
from cloth_read import Mesh, R  # noqa: E402

good, bad = collections.Counter(), collections.defaultdict(list)


def test(what, ok, info=""):
    good[what] += bool(ok)
    if not ok:
        bad[what].append(info)


def constants(m, s):
    """The softness numbers behind a stock file's links."""
    out = collections.defaultdict(list)
    for k, a, b, L, kind in s.links((1, 1, 1)):
        out[kind].append((tuple(sorted((a, b))), k))
    have = {tuple(sorted((int(l["a"]), int(l["b"])))): float(l["k"]) for l in m.link if l["a"] != l["b"]}
    return tuple(float(np.median([have[e] / k for e, k in out[t] if e in have] or [1.0])) for t in (0, 1, 2)), have


def main(folder):
    n = 0
    for path in sorted(glob.glob(os.path.join(folder, "**", "*.zsm"), recursive=True)):
        r = R(path)
        if r.u8(0x1A) != 2 or r.v(0x570) is not None:
            continue
        m = Mesh(r, 0x28)
        near = m.near()
        n += 1
        name = r.name[6:-4]
        s = cf.Shape(m.pts[:, :3], m.faces(), near[:, 0] / 4096)
        soft, have = constants(m, s)
        density = r.f(0x28 + 0x118) / float(m.rows()[8].sum())
        side = (near[:, 1].astype(float) - 32767) / 4096
        bones, body = ([[(h, w / 255) for h, w in inf] for inf in (m.bones(k) or m.bones(0x180))] for k in (0x180, 0x1F0))
        counts = [r.u16(0x2C8 + 0x290 + 2 * k) for k in range(3)]
        data = cf.cloth(s, name, soft=soft, density=density, drag=(r.f(0x77C), r.f(0x780)), air=r.f(0x754), bones=bones, body=body,
                        body_side=side, friction=near[0, 4] / 65535, coarse=[k for k in range(3) if counts[k]],
                        rounds=(r.u32(0x28 + 0x298), r.u32(0x2C8 + 0x298)))
        w = R(data)
        for o, kind in ((0x28, "fine"), (0x2C8, "coarse")):
            a, b = Mesh(r, o), Mesh(w, o)
            na, nb = a.near(), b.near()
            test("points", np.array_equal(a.pts[:, :3], b.pts[:, :3]), name)
            test("1 / mass within 1%", np.allclose(a.pts[:, 3], b.pts[:, 3], rtol=0.01), (name, float(np.abs(a.pts[:, 3] / b.pts[:, 3] - 1).max())))
            test("area and mass rows", np.allclose(a.rows()[7:], b.rows()[7:], rtol=0.01), name)
            ea, eb = ({tuple(sorted((int(l["a"]), int(l["b"])))): l for l in x.link if l["a"] != l["b"]} for x in (a, b))
            test("the same links", set(ea) == set(eb), (name, kind, "missing", len(set(ea) - set(eb)), "more", len(set(eb) - set(ea)), "of", len(ea)))
            both = [e for e in ea if e in eb]
            ka, kb = (np.array([float(x[e]["k"]) for e in both]) for x in (ea, eb))
            off = np.abs(ka - kb) / np.maximum(ka, 1e-3)
            test("softness: half the links within 10%", np.median(off) < 0.10, (name, kind, round(float(np.median(off)), 3)))
            la, lb = (np.array([float(x[e]["len"]) for e in both]) for x in (ea, eb))
            test("link lengths within 2 mm", np.abs(la - lb).max() < 2e-3, (name, float(np.abs(la - lb).max())))
            test("counts of edges, diagonals, bends", a.r.d[o + 0x290:o + 0x298] == b.r.d[o + 0x290:o + 0x298], (name, kind))
            full = all(len({int(x) for l in b.link[k:k + 8] if l["a"] != l["b"] for x in (l["a"], l["b"])}) ==
                       2 * sum(l["a"] != l["b"] for l in b.link[k:k + 8]) for k in range(0, b.nl, 8))
            test("no point twice in a batch", full, name)
            test("room for links within two batches", abs(a.nl - b.nl) <= 16, (name, kind, a.nl, b.nl))
            test("the round numbers", (a.r.u8(o + 0x120) & 15, a.r.u32(o + 0x298)) == (b.r.u8(o + 0x120), b.r.u32(o + 0x298)), name)
            test("max distance", np.array_equal(na[:, 0], nb[:, 0]), name)
            test("body side", np.abs(na[:, 1].astype(int) - nb[:, 1]).max() <= 1, (name, int(np.abs(na[:, 1].astype(int) - nb[:, 1]).max())))
            test("leash within 2 mm", np.abs(na[:, 2].astype(int) - nb[:, 2]).max() <= 8, (name, int(np.abs(na[:, 2].astype(int) - nb[:, 2]).max())))
            test("nearest fixed point", np.mean(na[:, 3] == nb[:, 3]) > 0.9, (name, float(np.mean(na[:, 3] == nb[:, 3]))))
            test("friction and end marks", np.array_equal(na[:, [4, 10]], nb[:, [4, 10]]) or len(set(na[:, 4])) > 1, name)
            test("neighbour counts", np.array_equal(na[:, 5], nb[:, 5]), (name, na[:3, 5].tolist(), nb[:3, 5].tolist()))
            test("neighbours", all(set(na[v, 6:10]) == set(nb[v, 6:10]) or na[v, 5] & 255 >= 4 for v in range(a.n)), name)
            four = [a.r.np(a.arr[k][2], "<u2", a.arr[k][1])[:a.n].astype(int) for k in (0x140, 0x150, 0x160, 0x170)]
            qa = a.rows()[3:7, :a.n].T
            mine = np.array([s.quaternion([int(x[v]) for x in four]) for v in range(a.n)])
            test("rotation from the file's own direction points", np.median(np.abs((qa * mine).sum(1))) > 0.9999, (name, float(np.median(np.abs((qa * mine).sum(1))))))
            N = np.array([np.cross(*(cf.unit(s.P[q] - s.P[p]) for p, q in (w4[:2], w4[2:]))) for w4 in (s.directions(v) for v in range(a.n))])
            test("two directions, not one", np.linalg.norm(N, axis=1).min() > 0.05, (name, float(np.linalg.norm(N, axis=1).min())))
            for at, what, tol in ((0x118, "total mass", 0.01), (0x124, "longest edge", 0.04), (0x288, "mean edge", 0.02), (0x28C, "farthest swing", 0.25)):
                test(what, abs(r.f(o + at) - w.f(o + at)) <= tol * abs(r.f(o + at)), (name, round(r.f(o + at), 5), round(w.f(o + at), 5)))
            ca, cb = (set(x.r.np(x.r.v(x.arr[0x268][2] + 16 + 24 * next(i for i in range(16) if x.r.d[x.arr[0x268][2] + i] < 0x80) + 16), "<u2",
                          x.r.u32(x.arr[0x268][2] + 16 + 24 * next(i for i in range(16) if x.r.d[x.arr[0x268][2] + i] < 0x80) + 12)).tolist()) for x in (a, b))
            test("corners are in the point list", cb <= ca, (name, sorted(cb - ca)))
            test("the game's file: every bone place is found in the bone map", not a.lost(), (name, a.lost()[:2]))
            test("the rebuilt file: every bone place is found in the bone map", not b.lost(), (name, b.lost()[:2]))
            test("the rebuilt file: every array starts where the game can read it", not b.askew(), (name, b.askew()[:2]))
            for k in (0x180, 0x1F0):
                if a.r.u8(o + k + 0x32) and all(h or not w for inf in a.bones(k) for h, w in inf):
                    zero = [any(0 in struct.unpack_from("<8I", x.r.d, x.arr[k][2] + 40 * i) for i in range(x.n)) for x in (a, b)]
                    test("as many bones in the map, or fewer only for named bones without weight", zero[0] != zero[1] or b.r.u32(o + k + 0x24) == len(
                        {h for i in range(a.n) for h, w in zip(*(struct.unpack_from(f, a.r.d, a.arr[k][2] + 40 * i + d) for f, d in (("<8I", 0), ("<8B", 32)))) if w or not h}),
                        (name, hex(k), a.r.u32(o + k + 0x24), b.r.u32(o + k + 0x24)))
            test("bones and weights, to the rounding", all(abs(dict(p).get(h, 0) - dict(q).get(h, 0)) <= 2 for p, q in zip(a.bones(0x180), b.bones(0x180))
                 for h in {h for h, _ in p + q}), name)
        if len(set(near[:, 4].tolist())) == 1:
            test("the friction byte, to the rounding", abs(r.u8(0x19) - w.u8(0x19)) <= 1, (name, r.u8(0x19), w.u8(0x19)))
        zero = [k for k in range(0, 0x7A0, 4) if r.u32(k) == 0 and w.u32(k) != 0]
        test("nothing written where the game has zeros", not [k for k in zero if k not in range(0x28 + 0x180, 0x28 + 0x228) and k not in range(0x2C8 + 0x180, 0x2C8 + 0x228)], (name, [hex(k) for k in zero][:8]))
        miss = [k for k in range(0, 0x7A0, 4) if r.u32(k) != 0 and w.u32(k) == 0 and k not in (0x18, 0x750)]
        test("nothing left out", not [k for k in miss if k not in range(0x28 + 0x180, 0x28 + 0x228) and k not in range(0x2C8 + 0x180, 0x2C8 + 0x228)], (name, [hex(k) for k in miss][:8]))
    every = [R(p) for p in sorted(glob.glob(os.path.join(folder, "**", "*.zsm"), recursive=True))]
    for r in every:                      # the rule itself, on every cloth of the game and not only on those that are rebuilt here
        if r.u8(0x1A) == 2:
            for o in (0x28, 0x2C8):
                m = Mesh(r, o)
                test("all the game's cloths: every array starts on the multiple this project asks for", not m.askew(), (r.name, m.askew()[:2]))
                if m.arr[0x140][1]:
                    test("all the game's cloths: at least nine points in ten have axes on the side of their normal", m.turned() < 0.1, (r.name, round(m.turned(), 2)))
    print(n, "stock files rebuilt")
    for what in list(dict.fromkeys(list(good) + list(bad))):
        total = good[what] + len(bad[what])
        print(f"{good[what]:4d} of {total:4d}  {what}", "" if not bad[what] else f"   e.g. {bad[what][:3]}")


if __name__ == "__main__":
    main(sys.argv[1])
