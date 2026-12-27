"""Reader for the game's cloth files (.zsm, kind 2): the file as `vicerpf cat` or `extract` writes it, or its bytes.
Layout: vicerpf's docs/FORMAT.md, "Moving cloth and hair", and cloth_file.py."""
import os
import struct

import numpy as np

VBASE = 0x50000000
ARRAYS = (0x130, 0x140, 0x150, 0x160, 0x170, 0x180, 0x1B8, 0x1F0, 0x228, 0x238, 0x248, 0x258, 0x268)
LINK = [("a", "<u2"), ("b", "<u2"), ("len", "<f4"), ("k", "<f4"), ("x", "<u4")]


class R:
    def __init__(self, p):
        self.d = open(p, "rb").read() if isinstance(p, str) else bytes(p)
        self.name = os.path.basename(p) if isinstance(p, str) else ""
        if self.d[:4] in (b"RSC8", b"VRES"):
            self.d = self.d[16:]

    def u8(self, o): return self.d[o]
    def u16(self, o): return struct.unpack_from("<H", self.d, o)[0]
    def u32(self, o): return struct.unpack_from("<I", self.d, o)[0]
    def u64(self, o): return struct.unpack_from("<Q", self.d, o)[0]
    def f(self, o): return struct.unpack_from("<f", self.d, o)[0]

    def v(self, o):
        p = self.u64(o)
        return p - VBASE if VBASE <= p < VBASE + len(self.d) else None

    def np(self, o, dt, n): return np.frombuffer(self.d, dt, n, o)


class Mesh:
    def __init__(self, r, o):
        self.r, self.o, self.n = r, o, r.u16(o + 10)
        self.pts = r.np(r.v(o), "<f4", 4 * self.n).reshape(-1, 4)
        self.nl = r.u16(o + 0x1A)
        self.link = np.frombuffer(r.d, LINK, self.nl, r.v(o + 0x10)) if self.nl else np.zeros(0, LINK)
        self.arr = {k: (r.u32(o + k), r.u32(o + k + 4), r.v(o + k + 8)) for k in ARRAYS}

    def bones(self, k):
        _, n, a = self.arr[k]
        out = []
        for i in range(n if a is not None else 0):
            h = struct.unpack_from("<8I8B", self.r.d, a + 40 * i)
            out.append([(h[j], h[8 + j]) for j in range(8) if h[8 + j]])
        return out

    def lost(self):
        """Bone places the game would look for without end: it searches a set's map for all eight names of every row, whatever their
        weight, and goes on to the next group until it finds each. [(set, row, place, name)]; a set without a map is read otherwise."""
        r, out = self.r, []
        for k in (0x180, 0x1B8, 0x1F0):
            _, n, a = self.arr[k]
            groups, at = r.u32(self.o + k + 0x20), r.v(self.o + k + 0x28)
            if not n or not r.u8(self.o + k + 0x32):
                continue
            for i in range(n):
                for j, h in enumerate(struct.unpack_from("<8I", r.d, a + 40 * i)):
                    for step in range(groups):
                        b = at + 0x90 * ((h >> 7) + step & groups - 1)
                        if any(r.d[b + s] == h & 0x7F and r.u32(b + 16 + 8 * s) == h for s in range(16)):
                            break
                    else:
                        out.append((k, i, j, h))
        return out

    def askew(self):
        """Arrays that start where the game would crash: each kind must start on a multiple of the number that holds in all of the
        game's own files. For the rows that is 32, because the game reads them with an instruction that takes nothing less.
        [(kind, place in the file, the multiple it needs)]"""
        r, o = self.r, self.o
        found = [("points", r.v(o), 16), ("links", r.v(o + 0x10) if self.nl else None, 4)]
        found += [(what, self.arr[k][2] if self.arr[k][1] else None, need) for what, need, places in
                  (("near", 2, (0x130,)), ("directions", 2, (0x140, 0x150, 0x160, 0x170)), ("bones", 4, (0x180, 0x1B8, 0x1F0)), ("list of painted maps", 8, (0x228,)),
                   ("faces", 2, (0x238,)), ("rows", 32, (0x258,)), ("map of corners", 16, (0x268,))) for k in places]
        found += [("map of bones", r.v(o + k + 0x28) if r.u32(o + k + 0x20) else None, 16) for k in (0x180, 0x1B8, 0x1F0)]
        return [(what, at, need) for what, at, need in found if at is not None and at % need]

    def turned(self):
        """The share of points whose stored axes span a third one that faces away from their normal. The limit plane then pushes the cloth
        into the body instead of keeping it out. In the game's files hardly any point is like that."""
        P, F = self.pts[:, :3].astype(float), self.faces()
        N = np.zeros_like(P)
        for f in F:
            N[f] += np.cross(P[f[2]] - P[f[0]], P[f[3]] - P[f[1]]) if f[3] != f[2] else np.cross(P[f[1]] - P[f[0]], P[f[2]] - P[f[0]])
        a, b, c, d = (P[self.r.np(self.arr[k][2], "<u2", self.n).astype(int)] for k in (0x140, 0x150, 0x160, 0x170))
        return float(((np.cross(b - a, d - c) * N).sum(1) < 0).mean())

    def faces(self):
        _, n, a = self.arr[0x238]
        return self.r.np(a, "<u2", n).reshape(-1, 4).astype(int)

    def rows(self):
        _, n, a = self.arr[0x258]
        return self.r.np(a, "<f4", n).reshape(9, -1)[:, :self.n]

    def near(self):
        _, n, a = self.arr[0x130]
        return self.r.np(a, "<u2", 11 * n).reshape(n, 11)

    def maps(self):
        _, n, a = self.arr[0x228]
        out = {}
        for i in range(n):
            b = a + 0x18 * i
            out[self.r.u32(b)] = self.r.np(self.r.v(b + 16), "u1", self.r.u32(b + 12))
        return out
