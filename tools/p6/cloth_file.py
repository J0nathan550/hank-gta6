"""Writes the game's cloth files (.zsm, kind 2) and the map that ties a model to its cloth (.zsmam).

The layout comes from vicerpf's docs/FORMAT.md ("Moving cloth and hair") plus what was worked out here from the game's own
files; check_stock.py rebuilds stock files with this module and compares every field. Nothing here copies game data.

Units: metres, z up, the model's own space (a person's feet are near z = -1). A point whose max distance is 0 is fixed to
the skinned model. Names in the files are name64 (models, cloth) and joaat (bones, maps).
"""
import collections
import hashlib
import heapq
import math
import struct

import numpy as np

VBASE = 0x50000000
TAG = 0x7D8F3DB3            # u32 +0x1C, the same in every file
MAX_DISTANCE, PAINTED = 0xE4DF46D5, 0xBE8C1431   # the two byte maps the game's simplest files have
CORNERS = 0x89DDC1F5
LEASH = 1.05                # a point's leash: this times the way to the nearest fixed point
EDGES, DIAGONALS, BENDS = 0, 1, 2
# softness (edge, diagonal, bend), kg a square metre, the two numbers at the root's +0x77C that go with them, the links the
# coarse mesh has, and the number at +0x298 of the fine and the coarse mesh
MATERIALS = {
    "bandana": dict(soft=(0.0606, 0.0530, 0.4816), density=0.2, drag=(0.8, 50.0), coarse=(EDGES, DIAGONALS), rounds=(1, 1)),  # the game's bandana straps
    "garment": dict(soft=(0.1290, 0.0290, 1.0000), density=0.3, drag=(0.5, 15.0), coarse=(EDGES,), rounds=(2, 1)),   # ties, most clothes
    "tassel": dict(soft=(0.1290, 0.0245, 0.2036), density=0.3, drag=(0.8, 10.0), coarse=(EDGES,), rounds=(2, 1)),    # tops' tassels
    "robe": dict(soft=(0.0298, 0.0294, 0.0486), density=1.0, drag=(0.5, 18.0), coarse=(EDGES, DIAGONALS, BENDS), rounds=(2, 1)),  # the heavy belt of a bathrobe
}


def unit(v):
    return v / max(float(np.linalg.norm(v)), 1e-12)


def corners_of(face):
    """A face's points without the repeated corner of a triangle."""
    return list(dict.fromkeys(int(x) for x in face))


class Shape:
    """A cloth's points and faces, and everything that follows from them."""

    def __init__(self, points, faces, reach):
        self.P = np.asarray(points, float)
        self.n = len(self.P)
        self.F = [tuple(int(x) for x in f) for f in faces]
        self.reach = np.asarray(reach, float)          # metres a point may move away from the body's pose
        P, n = self.P, self.n
        self.edge_faces, self.diagonals, self.face_area = collections.defaultdict(list), {}, []
        self.around = collections.defaultdict(list)    # neighbours going round the faces: the one before, the one after
        self.area = np.zeros(n)
        for k, f in enumerate(self.F):
            u = corners_of(f)
            if len(u) == 4:
                a, b, c, d = P[u]
                A = (np.linalg.norm(np.cross(b - a, c - a)) + np.linalg.norm(np.cross(c - a, d - a))) / 2
                for x, y in ((0, 2), (1, 3)):
                    self.diagonals[tuple(sorted((u[x], u[y])))] = k
            else:
                A = np.linalg.norm(np.cross(P[u[1]] - P[u[0]], P[u[2]] - P[u[0]])) / 2
            self.face_area.append(A)
            self.area[u] += A / len(u)
            for i, v in enumerate(u):
                self.edge_faces[tuple(sorted((v, u[(i + 1) % len(u)])))].append(k)
                for w in (u[i - 1], u[(i + 1) % len(u)]):
                    if w not in self.around[v]:
                        self.around[v].append(w)
        self.length = {e: float(np.linalg.norm(P[e[0]] - P[e[1]])) for e in self.edge_faces}
        self.normals = self._normals()
        self.leash, self.anchor = self._leashes()

    def _normals(self):
        N = np.zeros((self.n, 3))
        for f in self.F:
            u = corners_of(f)
            p = self.P[u]
            x = np.cross(p[2] - p[0], p[3] - p[1]) if len(u) == 4 else np.cross(p[1] - p[0], p[2] - p[0])
            N[u] += x
        return N / np.maximum(np.linalg.norm(N, axis=1), 1e-12)[:, None]

    def _leashes(self):
        """The way along the edges from each point to the nearest fixed one."""
        fixed = [i for i in range(self.n) if self.reach[i] <= 0]
        way, own = {i: 0.0 for i in fixed}, {i: i for i in fixed}
        heap = [(0.0, i) for i in fixed]
        while heap:
            d, a = heapq.heappop(heap)
            if d > way[a]:
                continue
            for b in self.around[a]:
                e = d + self.length[tuple(sorted((a, b)))]
                if e < way.get(b, math.inf) - 1e-9:
                    way[b], own[b] = e, own[a]
                    heapq.heappush(heap, (e, b))
        return way, own

    def width(self, e):
        """The width of cloth an edge carries: half of each face beside it."""
        return sum(self.face_area[f] for f in self.edge_faces[e]) / 2 / self.length[e]

    def straight(self, v):
        """The pairs of neighbours that lie on opposite sides of V."""
        out, nb = [], self.around[v]
        for i, a in enumerate(nb):
            for b in nb[i + 1:]:
                if not any(a in corners_of(f) and b in corners_of(f) and v in corners_of(f) for f in self.F):
                    out.append((a, b))
        return out

    def directions(self, v):
        """Four points a, b, c, d whose directions a-b and c-d give the point's own axes: across, then along. The third axis they span must
        be on the side of the normal, as in all of the game's files: the limit plane follows it, and pushed the coat into the legs."""
        a, b, c, d = self._directions(v)
        z = np.cross(self.P[b] - self.P[a], self.P[d] - self.P[c])
        return (a, b, c, d) if z @ self.normals[v] >= 0 else (b, a, c, d)

    def _directions(self, v):
        pairs, nb = self.straight(v), self.around[v]
        if len(pairs) >= 2:
            (a, b), (c, d) = pairs[:2]
            return a, b, c, d
        if len(pairs) == 1:
            c, d = pairs[0]
            side = next((x for x in nb if x not in (c, d)), None)
            if side is not None:
                return (v, side, c, d) if self.first(v, side) else (side, v, c, d)
            return v, c, v, d
        a = nb[0]
        b = next((x for x in nb[1:]), a)
        return a, v, v, b

    def first(self, v, side):
        return v < side

    def quaternion(self, abcd):
        a, b, c, d = abcd
        P = self.P
        x, y = unit(P[b] - P[a]), unit(P[d] - P[c])
        h, k = unit(x + y), unit(x - y)
        X, Y = unit(h + k), unit(h - k)
        M = np.stack([X, Y, np.cross(X, Y)])
        return quaternion(M)

    def links(self, soft, kinds=(EDGES, DIAGONALS, BENDS)):
        """[(k, a, b, length, kind)]: edges, diagonals and bends with their softness."""
        se, sd, sb = soft
        out = []
        for e in self.edge_faces:
            out.append((se / self.width(e), *e, self.length[e], EDGES))
        for e, f in self.diagonals.items():
            L = float(np.linalg.norm(self.P[e[0]] - self.P[e[1]]))
            out.append((sd * L / self.face_area[f], *e, L, DIAGONALS))
        if BENDS in kinds:
            seen = set()
            for v in range(self.n):
                for a, b in self.straight(v):
                    e = tuple(sorted((a, b)))
                    if e in seen or e in self.edge_faces or e in self.diagonals:
                        continue
                    seen.add(e)
                    w = (self.width(tuple(sorted((a, v)))) + self.width(tuple(sorted((v, b))))) / 2
                    out.append((sb / w, *e, float(np.linalg.norm(self.P[a] - self.P[b])), BENDS))
        return [l for l in out if l[4] in kinds]


def quaternion(M):
    """x, y, z, w of the turn whose matrix has the rows M (each a unit axis)."""
    m = np.asarray(M, float)
    t = np.trace(m)
    if t > 0:
        s = math.sqrt(t + 1) * 2
        q = ((m[2, 1] - m[1, 2]) / s, (m[0, 2] - m[2, 0]) / s, (m[1, 0] - m[0, 1]) / s, s / 4)
    else:
        i = int(np.argmax(np.diag(m)))
        j, k = (i + 1) % 3, (i + 2) % 3
        s = math.sqrt(max(m[i, i] - m[j, j] - m[k, k] + 1, 1e-12)) * 2
        v = [0.0] * 4
        v[i], v[j], v[k] = s / 4, (m[j, i] + m[i, j]) / s, (m[k, i] + m[i, k]) / s
        v[3] = (m[k, j] - m[j, k]) / s
        q = tuple(v)
    q = np.array(q)
    return q / np.linalg.norm(q)


def batches(links):
    """Links in batches of 8 with no point twice: each goes, softest last, into the first batch that has room for it."""
    out = []
    for l in sorted(links, key=lambda x: x[0]):
        for b in out:
            if len(b) < 8 and not {l[1], l[2]} & {p for x in b for p in x[1:3]}:
                b.append(l)
                break
        else:
            out.append([l])
    return out


class Blob:
    """The virtual block being written: arrays are appended, pointers filled in."""

    def __init__(self, size, split=None):
        self.d, self.split = bytearray(size), split

    def add(self, data, align=16):
        self.d += bytes(-len(self.d) % align)
        if self.split and len(self.d) < self.split < len(self.d) + len(data):
            self.d += bytes(self.split - len(self.d))        # no array may lie across two memory blocks
        at = len(self.d)
        self.d += data
        return at

    def put(self, at, fmt, *v):
        struct.pack_into("<" + fmt, self.d, at, *v)

    def pointer(self, at, to):
        self.put(at, "Q", VBASE + to)

    def array(self, at, data, count, align=16):
        """{ u32 room, u32 count, pointer } at AT; the data starts on a multiple of ALIGN."""
        self.put(at, "II", count, count)
        self.pointer(at + 8, self.add(data, align))


def pad8(v):
    v = list(v)
    return v + [v[-1]] * (-len(v) % 8)


def groups_for(count, least=1):
    g = least
    while count >= 14 * g:       # so in the game's files: twice the groups at 28, 56, ... keys
        g *= 2
    return g


def hash_map(keys, slot, groups, order=None):
    """A map's groups: 16 control bytes, then 16 slots of len(slot(...)) bytes. Returns (bytes, keys in slot order)."""
    size = len(slot(0, 0))
    ctl = [[0x80] * 16 for _ in range(groups)]
    held = [[None] * 16 for _ in range(groups)]
    for k in keys:
        g = (k >> 7) & (groups - 1)
        for step in range(groups):       # the next group when one is full
            gi = (g + step) & (groups - 1)
            free = next((s for s in range(16) if ctl[gi][s] == 0x80), None)
            if free is not None:
                ctl[gi][free], held[gi][free] = k & 0x7F, k
                break
        else:
            raise ValueError("a map without room")
    out, i, seq = bytearray(), 0, []
    for g in range(groups):
        out += bytes(ctl[g])
        for s in range(16):
            k = held[g][s]
            out += bytes(size) if k is None else slot(k, i if order is None else order[k])
            if k is not None:
                seq.append(k)
                i += 1
    return bytes(out), seq


def skin_rows(bones):
    """Eight bone hashes and eight weights that add up to 255 for each point. BONES: [[(hash, weight 0..1)]]."""
    out = bytearray()
    for inf in bones:
        inf = sorted(inf, key=lambda x: -x[1])[:8]
        total = sum(w for _, w in inf)
        raw = [w / total * 255 for _, w in inf]
        q = [int(x) for x in raw]
        for k in sorted(range(len(raw)), key=lambda k: q[k] - raw[k])[:255 - sum(q)]:
            q[k] += 1
        h = [b for b, _ in inf] + [0] * (8 - len(inf))
        out += struct.pack("<8I8B", *h, *(q + [0] * (8 - len(q))))
    return bytes(out)


def skin_set(b, at, bones):
    """One of a mesh's three sets of bones: the rows, and a map from a bone to its number. The map must hold every name in the rows,
    the 0 of the unused places too: the game looks up all eight of a row and never stops when one is missing (it froze on that)."""
    rows = skin_rows(bones)
    keys = list(dict.fromkeys(h for k in range(len(bones)) for h in struct.unpack_from("<8I", rows, 40 * k)))
    b.array(at, rows, len(bones))
    groups = groups_for(len(keys), 2)
    data, _ = hash_map(keys, lambda k, i: struct.pack("<II", k, i), groups)
    b.put(at + 0x20, "II", groups, len(keys))
    b.pointer(at + 0x28, b.add(data))
    b.put(at + 0x30, "HH", len(keys), 1)


def mesh(b, at, shape, *, soft, density, bones, body, body_side, friction, seed, kinds, rounds, spread=None):
    """Writes one of a cloth's two meshes at AT."""
    s, n = shape, shape.n
    mass = density * s.area
    inv = 1 / mass
    b.pointer(at, b.add(b"".join(struct.pack("<4f", *s.P[i], inv[i]) for i in range(n))))
    b.put(at + 8, "HHI", n, n, 0)
    links = s.links(soft, kinds)
    rows, room = bytearray(), 0
    for batch in batches(links):
        for k, p, q, L, kind in batch:
            rows += struct.pack("<HHffI", p, q, L, k, 0xFFFE0000 if kind == EDGES else 0)
        rows += struct.pack("<HHffI", 0, 0, 1.0, 0.0, 0) * (8 - len(batch))
        room += 8
    b.pointer(at + 0x10, b.add(bytes(rows)))
    b.put(at + 0x18, "HHI", room, room, 0)
    b.put(at + 0xC4, "3f", 1e-6, 1e6, 1.0)
    b.d[at + 0xE8:at + 0xF0] = hashlib.sha256(seed.encode()).digest()[:8]
    b.put(at + 0xF4, "I", 8)
    b.put(at + 0x118, "f", float(mass.sum()))
    b.put(at + 0x120, "I", rounds + 1)
    b.put(at + 0x124, "f", 1.05 * max(s.length.values()) ** 2)
    near = bytearray()
    for v in range(n):
        nb = s.around[v][:4]
        fixed = s.reach[v] <= 0
        leash = 65535 if fixed or v not in s.leash else min(65534, int(LEASH * s.leash[v] * 4096))
        near += struct.pack("<11H", min(32767, int(s.reach[v] * 4096)), max(0, min(65535, 32767 + int(body_side[v] * 4096))), leash,
                            s.anchor.get(v, v), round(friction * 65535), len(nb) * 0x101, *(nb + [0] * (4 - len(nb))), 65535)
    b.array(at + 0x130, bytes(near), n)
    ways = [s.directions(v) for v in range(n)]
    for k in range(4):
        lst = pad8(w[k] for w in ways)
        b.array(at + 0x140 + 16 * k, struct.pack(f"<{len(lst)}H", *lst), len(lst))
    skin_set(b, at + 0x180, bones)
    skin_set(b, at + 0x1F0, body)
    most = max(float(s.reach.max()), 1e-6)
    maps = [(MAX_DISTANCE, bytes(int(max(0.0, r) / (spread or most) * 255) for r in s.reach)), (PAINTED, bytes(n))]
    places = [b.add(m) for _, m in maps]
    b.array(at + 0x228, b"".join(struct.pack("<IIIIQ", name, 0, n, n, VBASE + p) for (name, _), p in zip(maps, places)), len(maps))
    b.array(at + 0x238, b"".join(struct.pack("<4H", *f) for f in s.F), 4 * len(s.F))
    quats = np.array([s.quaternion(w) for w in ways])
    table = [s.P[:, 0], s.P[:, 1], s.P[:, 2], *quats.T, inv, s.area]
    # on a multiple of 32: the game reads these rows eight numbers at a time in a way that crashes anywhere else (it did)
    b.array(at + 0x258, b"".join(struct.pack(f"<{len(r)}f", *r) for r in (pad8(map(float, x)) for x in table)), 9 * (n + -n % 8), align=32)
    count = collections.Counter(v for f in s.F for v in corners_of(f))
    corner = [v for v in range(n) if count[v] == 1]
    where = b.add(struct.pack(f"<{len(corner)}H", *corner))
    data, _ = hash_map([CORNERS], lambda k, i: struct.pack("<IIIIQ", k, 0, len(corner), len(corner), VBASE + where) if k else bytes(24), 1)
    b.put(at + 0x268, "II", 1, 1)
    b.pointer(at + 0x270, b.add(data))
    swing = [min(1.05 * s.reach[v], 2 * LEASH * s.leash.get(v, math.inf)) for v in range(n)]
    b.put(at + 0x288, "ff", float(np.mean(list(s.length.values()))), max(swing))
    count = collections.Counter(l[4] for l in links)
    b.put(at + 0x290, "4H", count[EDGES], count[DIAGONALS], count[BENDS], 0)
    b.put(at + 0x298, "I", rounds)


def cloth(shape, name, *, material="bandana", bones, body=None, body_side=None, friction=0.8, air=0.09, soft=None, density=None, drag=None,
          coarse=None, rounds=None, spread=None, split=None):
    """A whole .zsm (its virtual block; there is no physical one). BONES: for each point [(joaat of a bone, weight)]. BODY: the
    same for the body under it. BODY_SIDE: metres along the point's normal to the body's surface, below 0 when it is behind."""
    if split is None:
        # a file of up to 64 KB is one memory block; a longer one has a second, which starts at 64 KB, or at 128 KB when the file is longer
        # than that. So in all 52 of the game's cloth files above 64 KB, and no array in them crosses that place
        given = {k: v for k, v in locals().items() if k not in ("shape", "name", "split")}
        for split, most in ((0, 0x10000), (0x10000, 0x20000), (0x20000, 0x30000)):
            data = cloth(shape, name, **{**given, "split": split})
            if len(data) <= most:
                return data
        raise ValueError("more than 192 KB: no such file in the game to learn from")
    m = MATERIALS[material]
    soft, density, drag, rounds = soft or m["soft"], density or m["density"], drag or m["drag"], rounds or m["rounds"]
    every = (EDGES, DIAGONALS, BENDS)
    b = Blob(0x7A0, split)
    b.put(0x18, "BBBB", 0, round(friction * 255), 2, 0)  # friction once more, kind 2, priority (0 to 100; 0 in the game's bandana straps)
    b.put(0x1C, "I", TAG)
    b.d[0x20:0x28] = bytes.fromhex("000100ff14000000")   # 0x10: the coarse mesh is the fine one, nothing ties them
    zero = np.zeros(shape.n)
    for at, what, kinds, turns in ((0x28, "fine", every, rounds[0]), (0x2C8, "coarse", coarse or m["coarse"], rounds[1])):
        mesh(b, at, shape, soft=soft, density=density, bones=bones, body=body or bones, body_side=zero if body_side is None else body_side,
             friction=friction, seed=f"{name} {what}", kinds=kinds, rounds=turns, spread=spread)
    b.put(0x64C, "3f", 1e-6, 1e6, 1.0)
    b.put(0x754, "18f", air, 0.125, 0.3, 0.1, 0.0, 0.02, 0.02, 1.0, 0.0, 0.0, *drag, 0.11, 1.0, 39.0, 1.0, 1.0, 1.0)
    # +0x750 stays 0: there the game's files name a track of recorded cloth movement in the game's animations. None of them is 0, so
    # that no animation can take our cloth over and it is always simulated
    return finish(b)


def finish(b):
    """Adds the page map, whose place is at +0x08, and rounds the block up."""
    at = b.add(bytes(8) + struct.pack("<I", 2 if b.split else 1) + bytes(20))
    b.pointer(8, at)
    b.d += bytes(-len(b.d) % 16)
    return bytes(b.d)


def cloth_map(entries):
    """A whole .zsmam: ENTRIES {name64 of a model: ([name64 of its cloths, in the order of their numbers], [name64 of the rest])}."""
    b = Blob(0x60)
    places = {}
    groups = groups_for(len(entries), 2)
    at = b.add(bytes(0x210 * groups))
    for model, (cloths, others) in entries.items():
        if not 0 < len(cloths) < 8:
            raise ValueError("one to seven cloths")
        places[model] = b.add(struct.pack(f"<I{len(cloths) + len(others)}Q", len(cloths) | len(others) << 3, *cloths, *others))
    data, _ = hash_map(list(entries), lambda k, i: struct.pack("<4Q", k, 0, 0, VBASE + places[k]) if k else bytes(32), groups)
    b.d[at:at + len(data)] = data
    b.put(0x10, "II", groups, len(entries))
    b.pointer(0x18, at)
    return finish(b)


def sized(virtual):
    """The container vicerpf's mod pack takes: VRES, 1, the two blocks' lengths, the blocks."""
    if len(virtual) > 0xFFF0:
        raise ValueError("more than one memory block: not needed so far, so not written")
    return b"VRES" + struct.pack("<III", 1, len(virtual), 0) + virtual
