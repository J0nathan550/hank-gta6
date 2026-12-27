"""Glowing lenses: gives a finished Hank model file a second material that only the two goggle lenses use.

Hank's own mesh and cloth ties stay byte for byte. Added is a copy of the lenses, LIFT in front of the old ones, with the
material of the game's own glowing eyes on people (`ped_standard_emissive_layer`, taken from the slow demon's eyes at build time).

The body's material must be of the same family. The importer's (`ped_standard_muv...`) names no colour picture in the file: the game lays
the outfit's pictures on it. With the glowing material beside it, it did not, and the body was white in the game. No stock people file mixes
the two families either. So the body gets another material (BODIES):
  plain   the game's own for cloth pieces outside the muv family, from a stock hat; it names Hank's two pictures in the file
  same    the glowing one, for cloth, with its glow at 0
  first   the importer's, unchanged, but second in the list (a trial)
  as_was  the importer's, unchanged and first: white in the game, kept only to compare

How a model file holds several materials (the same in all 21,650 models of 16,328 stock people files, build/p9/rules.py):
  shader group  +10 list of shaders, +18 and +1A their number
  model         +08 list of geometries; +10, +12, +16, +36 their number n; +35 = 2n + 1; +18 boxes: with n > 1 first the whole, then one
                each; +20 which shader each geometry has (u16)
  drawable      +80 a u32 for each level: FF00 | the shaders' draw passes as bits (a shader's pass is byte 39 of it)
  drawable +B0  +00 four floats a geometry (the first is metres on the model for one picture width), +10 and +20 first and last + 1 of
                each level's models and geometries, +30 the same of each geometry, +40 a tilted box of 50 bytes a geometry
"""
import bisect
import math
import struct

GLOW = 0x2E920E9F                              # joaat("ped_standard_emissive_layer")
DONOR = "sc_slow_demon_head_mr1_gen_000_o_eyes_full"
DONOR_ARCHIVE = "packs.rpf/packs/base/models/metapeds_s.rpf"
DIFFUSE, EMISSIVE, BRIGHT = 0xC8E8C282, 0x8E0D63EE, 0x7AB0FD74
GLOW_CLOTH = 0x3E29E9AC                        # joaat("ped_standard_emissive_layer_secmo"): the same for pieces tied to cloth
NORMAL_MAP, OWN_ADDRESS = 0x1E77BF4C, 0xBCDFE0E9    # the second holds an address, not a number
CLOTH_DONOR = "hatbucket_fr1_007_regular_ws00_full"      # `ped_standard_secmo`, far away `ped_standard_lod`
CLOTH_DONOR_ARCHIVE = "packs.rpf/packs/base/models/metapeds_h.rpf"
DEFAULT, DEFAULT_32 = 0x5D7A3A87CC19967D, 0x5C74C225     # "no picture": what the demon's eyes and the importer name where they have none
MUV_STREAMS = (9, 11, 30)                                # only the muv family's files have these vertex streams
BODIES = ("plain", "same", "first", "as_was")
RED_EYE = (119 / 1024, 901 / 1024, 66 / 1024)    # the red eye in the demon's picture: centre and radius (clean red up to 66, pale up to 40), as parts of it
LIFT = 0.0015                                  # metres
LEVELS = (0x50, 0x58, 0x60, 0x68)
ENDS = ("+hi", "", "+lo")


def models(r, dr):
    """[(level, model)] in the file's order."""
    out = []
    for i, lo in enumerate(LEVELS):
        l = r.v(dr + lo)
        out += [(i, m) for m in (r.models(l) if l is not None else None) or []]
    return out


class Objects:
    """The virtual block's objects. An object ends where the next one that something points at begins."""

    def __init__(self, r):
        self.r = r
        self.pointers = [(o, t) for o in range(0, r.virt - 7, 8) if (t := r.v(o)) is not None]
        self.starts = sorted({t for _, t in self.pointers} | {r.virt})

    def end(self, at):
        return self.starts[bisect.bisect_right(self.starts, at)]

    def below(self, *starts):
        """{start: end} of the objects STARTS and all that they lead to."""
        out, todo = {}, list(starts)
        while todo:
            at = todo.pop()
            if at not in out:
                out[at] = self.end(at)
                todo += [t for o, t in self.pointers if at <= o < out[at]]
        return out


def parameters(r, shader):
    """{name: ("picture", its name's offset or None) or ("values", offset, count)}."""
    params, values, pictures, out = r.v(shader + 32), r.v(shader + 8), r.v(shader + 16), {}
    for i in range(r.u8(params + 4)):
        name, where = r.u32(params + 8 + 8 * i), r.u32(params + 12 + 8 * i)
        if i < r.u8(params + 1):
            t = r.v(pictures + 8 * i)
            out[name] = "picture", r.v(t + 0x30) if t is not None else None
        else:
            out[name] = "values", values + ((where & 0x3FFFFF) >> 8), where >> 22
    return out


def density(ch):
    """Metres of the model to one width of the picture (the root of the two areas' ratio)."""
    a = b = 0.0
    for t in ch.triangles:
        p, q, s = (ch.positions[v] for v in t)
        u, v = [q[k] - p[k] for k in range(3)], [s[k] - p[k] for k in range(3)]
        a += math.hypot(u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
        (x0, y0), (x1, y1), (x2, y2) = (ch.uvs[v] for v in t)
        b += abs((x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0))
    return math.sqrt(a / b) if b else 1.0


def copied(v, d, zdd, *starts):
    """Copies the objects STARTS of the file D, with all they lead to, to the end of the block V, each to an address with the same remainder
    by 16. Returns ({old place: new place}, {place in V of a pointer to a buffer: the buffer's place in D})."""
    parts, moved, buffers = Objects(d).below(*starts), {}, {}
    for a, b in sorted(parts.items()):
        v.extend(bytes((a - len(v)) % 16))
        moved[a] = len(v)
        v.extend(d.d[a:b])
    for a, b in parts.items():
        for o in range((a + 7) & ~7, b - 7, 8):
            if d.v(o) is not None:
                struct.pack_into("<Q", v, moved[a] + o - a, zdd.VBASE + moved[d.v(o)])
            elif d.p(o) is not None:
                buffers[moved[a] + o - a] = d.p(o)
    return moved, buffers


def name_picture(r, shader, name, key, key32):
    at = parameters(r, shader)[name][1]
    struct.pack_into("<I", r.d, at - 8, key32)
    struct.pack_into("<Q", r.d, at + 8, key)


def other_material(data, virt, cloth, cloth_virt, zdd, writer, pictures, glowing=None):
    """A model file with one geometry a level, with the material of the file CLOTH in place of its own, showing PICTURES (colour, normal: (name64, joaat)),
    and without the vertex streams that only the muv family has. With GLOWING (the demon's file and size) the material is the glowing one for
    cloth instead, its glow at 0 and the rest of its values as in CLOTH."""
    r, c = zdd.Res(data, virt), zdd.Res(cloth, cloth_virt)
    (dr, _), = r.drawables()
    group = r.v(dr + 0x10)
    source = c
    (cdr, _), = c.drawables()
    shader = c.v(c.v(c.v(cdr + 0x10) + 0x10))
    if glowing:
        source = zdd.Res(*glowing)
        (gdr, _), = source.drawables()
        like, shader = parameters(c, shader), source.v(source.v(source.v(gdr + 0x10) + 0x10))
        if source.u32(shader) != GLOW:
            raise ValueError("the glowing model's shader is another one")
        struct.pack_into("<I", source.d, shader, GLOW_CLOTH)
        for name, (kind, *at) in parameters(source, shader).items():
            if kind == "values" and name in like and name != OWN_ADDRESS:
                if like[name][2] != at[1]:
                    raise ValueError(f"the value {name:08X} has another length")
                source.d[at[0]:at[0] + 4 * at[1]] = c.d[like[name][1]:like[name][1] + 4 * at[1]]
        struct.pack_into("<f", source.d, parameters(source, shader)[BRIGHT][1], 0.0)
    for name, (kind, at, *_) in parameters(source, shader).items():
        if kind == "picture" and at is not None:
            name_picture(source, shader, name, *(pictures[0] if name == DIFFUSE else pictures[1] if name == NORMAL_MAP else (DEFAULT, DEFAULT_32)))
    v = bytearray(data[:virt])
    moved, buffers = copied(v, source, zdd, shader)
    if buffers or r.u16(group + 0x18) != 1:
        raise ValueError("a material that isn't as expected")
    struct.pack_into("<Q", v, r.v(group + 0x10), zdd.VBASE + moved[shader])
    if source.u8(shader + 0x39) != r.u8(r.v(r.v(group + 0x10)) + 0x39):
        raise ValueError("the new material is drawn in another pass")
    v += bytes(-len(v) % 16)

    # the vertex data without the streams
    new = {}
    for _, m in models(r, dr):
        if r.u16(m + 0x36) != 1:
            raise ValueError("a level with more than one geometry")
        gm = zdd.Geometry(r, r.v(r.v(m + 8)))
        slots, n = sorted(gm.slots, key=lambda x: x[1]), gm.nverts
        start = slots[0][1]
        header, streams, at, places = bytearray(r.d[gm.vd:gm.vd + start]), [], start, {}
        for s, off, size, _ in slots:
            if off != start + sum(z * n for _, o, z, _ in slots if o < off):
                raise ValueError("streams that don't follow each other")
            if s in MUV_STREAMS:
                places[off] = None
                struct.pack_into("<I", v, gm.decl + 4 * s, start)
                v[gm.decl + 0xD0 + s] = v[gm.decl + 0x104 + s] = 0
                continue
            places[off] = at
            struct.pack_into("<I", v, gm.decl + 4 * s, at)
            streams.append(bytes(r.d[gm.vd + off:gm.vd + off + size * n]))
            at += size * n
        for w in range(1, 23):
            word = r.u32(gm.vd + 4 * w)
            if word:
                to = places[(word & ~0x1FF) >> 7]
                struct.pack_into("<I", header, 4 * w, 0 if to is None else to << 7 | word & 0x1FF)
        if r.u32(gm.decl + writer.COUNT_AT) != n << 10 | sum(z for _, _, z, _ in slots) << 2 | 1:
            raise ValueError("the declaration's count is not as expected")
        struct.pack_into("<I", v, gm.decl + writer.COUNT_AT, n << 10 | (at - start) // n << 2 | 1)
        struct.pack_into("<I", v, gm.vb + 8, at // 4)
        if r.d[gm.g + 0x58:gm.g + 0x60] == r.d[gm.vb + 8:gm.vb + 0x10]:
            v[gm.g + 0x58:gm.g + 0x60] = v[gm.vb + 8:gm.vb + 0x10]
        new[gm.vd - virt] = bytes(header) + b"".join(streams)
        new[gm.md - virt] = bytes(r.d[gm.md:gm.md + gm.mlen])
    phys, to = bytearray(), {}
    for old in sorted(new):
        phys += bytes(-len(phys) % 16)
        to[old] = len(phys)
        phys += new[old]
    known = {o: r.p(o) - virt for a, b in Objects(r).below(dr).items() for o in range((a + 7) & ~7, b - 7, 8) if r.p(o) is not None}
    if set(known.values()) != set(new):
        raise ValueError("the file has other buffers than its mesh's")
    for o, old in known.items():
        struct.pack_into("<Q", v, o, zdd.PBASE + to[old])
    phys += bytes(-len(phys) % 16)
    phys += bytes(writer.physical_size(len(phys), len(data) - virt) - len(phys))
    return bytes(v), bytes(phys)


def with_lenses(main, virt, donor, donor_virt, zdd, joaat, name64, bright, picture=None, first=False):
    """MAIN with DONOR's geometries and material added. DONOR holds the lenses already (write_part wrote them, for MAIN's bones).
    FIRST: the added material goes before MAIN's own in the list."""
    r, d = zdd.Res(main, virt), zdd.Res(donor, donor_virt)
    (dr, _), = r.drawables()
    (ddr, _), = d.drawables()
    mine, other = models(r, dr), models(d, ddr)
    if [l for l, _ in mine] != [l for l, _ in other] or any(x.u16(m + 0x36) != 1 for x, ms in ((r, mine), (d, other)) for _, m in ms):
        raise ValueError("the two files don't have the same levels of one geometry each")
    group, dgroup = r.v(dr + 0x10), d.v(ddr + 0x10)
    shaders = [r.v(r.v(group + 0x10) + 8 * i) for i in range(r.u16(group + 0x18))]
    if d.u16(dgroup + 0x18) != 1:
        raise ValueError("the glowing model has more than one material")
    shader = d.v(d.v(dgroup + 0x10))
    if d.u32(shader) != GLOW:
        raise ValueError(f"the glowing model's shader is {d.u32(shader):08x}")
    for _, m in mine:
        if r.v(m + 0x20) is None or r.u16(r.v(m + 0x20)) >= len(shaders):
            raise ValueError("a geometry without a shader")
    # the material's own values: how bright, and which picture
    given = parameters(d, shader)
    _, at, n = given[BRIGHT]
    if n != 3 or d.f32(at + 4) != -1.0:
        raise ValueError("the brightness isn't where it was")
    struct.pack_into("<f", d.d, at, bright)
    if picture:
        for name in (DIFFUSE, EMISSIVE):
            key = given[name][1]
            struct.pack_into("<I", d.d, key - 8, joaat(picture))
            struct.pack_into("<Q", d.d, key + 8, name64(picture))

    v = bytearray(main[:virt])

    def add(data, to=16):
        v.extend(bytes(-len(v) % to))
        v.extend(data)
        return len(v) - len(data)

    geoms = [d.v(d.v(m + 8)) for _, m in other]
    moved, at = copied(v, d, zdd, shader, *geoms)
    sizes = {start: length for g in geoms for gm in [zdd.Geometry(d, g)] for start, length in ((gm.vd, gm.vlen), (gm.md, gm.mlen))}
    if not set(at.values()) <= set(sizes):
        raise ValueError("an unknown pointer in the glowing model")
    buffers = {o: bytes(d.d[start:start + sizes[start]]) for o, start in at.items()}   # where the pointer is in the new block: the donor's bytes

    def point(o, at):
        struct.pack_into("<Q", v, o, zdd.VBASE + at)

    # the drawable's list of materials
    point(group + 0x10, add(struct.pack(f"<{len(shaders) + 1}Q", *(zdd.VBASE + s for s in ([moved[shader], *shaders] if first else [*shaders, moved[shader]])))))
    struct.pack_into("<HH", v, group + 0x18, len(shaders) + 1, len(shaders) + 1)
    for (level, m), (_, dm), g in zip(mine, other, geoms):
        point(m + 8, add(struct.pack("<2Q", r.u64(r.v(m + 8)), zdd.VBASE + moved[g])))
        for o in (0x10, 0x12, 0x16, 0x36):
            if r.u16(m + o) != 1:
                raise ValueError("a model's counts aren't as expected")
            struct.pack_into("<H", v, m + o, 2)
        v[m + 0x35] = 5
        a, b = (struct.unpack_from("<8f", x.d, x.v(q + 0x18)) for x, q in ((r, m), (d, dm)))
        both = [min(p, q) for p, q in zip(a[:4], b[:4])] + [max(p, q) for p, q in zip(a[4:], b[4:])]
        point(m + 0x18, add(struct.pack("<24f", *both, *a, *b)))
        point(m + 0x20, add(struct.pack("<4H", *((r.u16(r.v(m + 0x20)) + 1, 0) if first else (r.u16(r.v(m + 0x20)), len(shaders))), 0, 0)))
        if r.u16(m + 0x14) != d.u16(dm + 0x14) or main[r.v(m + 0x28):r.v(m + 0x28) + 4 * r.u16(m + 0x14)] != bytes(d.d[d.v(dm + 0x28):d.v(dm + 0x28) + 4 * d.u16(dm + 0x14)]):
            raise ValueError("the lenses were written for other bones")
        mask = r.u32(dr + 0x80 + 4 * level)
        struct.pack_into("<I", v, dr + 0x80 + 4 * level, mask | 1 << d.u8(shader + 0x39))
    x, dx, n = r.v(dr + 0xB0), d.v(ddr + 0xB0), len(mine)
    each = []
    for size, o in ((16, 0), (0x50, 0x40)):
        each.append(b"".join(bytes(f.d[f.v(e + o) + size * i:f.v(e + o) + size * i + size]) for i in range(n) for f, e in ((r, x), (d, dx))))
    span = lambda k, count: struct.pack(f"<{count}I", *((k * i + k) << 16 | k * i for i in range(count)))  # noqa: E731
    for o, data, count in ((0, each[0], 8 * n), (0x10, span(1, n), n), (0x20, span(2, n), n), (0x30, span(1, 2 * n), 2 * n), (0x40, each[1], 2 * n)):
        if r.u16(x + o + 8) != count // (1 if o in (0x10, 0x20) else 2):
            raise ValueError("the drawable's lists aren't as expected")
        point(x + o, add(data))
        struct.pack_into("<HH", v, x + o + 8, count, count)
    v += bytes(-len(v) % 16)

    # the second block: the file's own buffers as they were, then the lenses'
    for o in range(0, virt - 7, 8):              # no pointer of the file may go past what is kept
        assert r.p(o) is None or r.p(o) - virt < len(main) - virt
    end = max(e for _, m in mine for gm in [zdd.Geometry(r, r.v(r.v(m + 8)))] for e in (gm.vd + gm.vlen, gm.md + gm.mlen)) - virt
    phys = bytearray(main[virt:virt + end])
    if any(main[virt + end:]):
        raise ValueError("the file holds more than its buffers")
    for o, data in buffers.items():
        phys += bytes(-len(phys) % 16)
        struct.pack_into("<Q", v, o, zdd.PBASE + len(phys))
        phys += data
    phys += bytes(-len(phys) % 16)
    return bytes(v), bytes(phys), len(main) - virt


def lenses(ch, colour, writer):
    """The lenses out of the goggles' body as the importer loads it: its red triangles. COLOUR(u, v) -> (r, g, b) of its picture."""
    class Lenses(writer.Character):
        bones = ()                               # the game file's own list, set for each level
    take = []
    for t in ch.triangles:
        r, g, b = colour(*(sum(ch.uvs[v][k] for v in t) / 3 for k in (0, 1)))
        if r - max(g, b) > 60:
            take.append(t)
    if any([b for b, _ in ch.influences[v]] != ["SKEL_Head"] for t in take for v in t):
        raise ValueError("the lenses hang on another bone than the head")
    c, to = Lenses(), {}
    for t in take:
        for v in t:
            if v not in to:
                to[v] = len(c.positions)
                c.positions.append(tuple(ch.positions[v]))
                c.normals.append(tuple(ch.normals[v]))
                c.uvs.append(tuple(ch.uvs[v]))
                c.influences.append([("SKEL_Head", 1.0)])
        c.triangles.append(tuple(to[v] for v in t))
    return c


def sides(c):
    """The lenses apart, as sets of points: left and right of the middle between them."""
    x = [p[0] for p in c.positions]
    mid = (min(x) + max(x)) / 2
    out = [[i for i, a in enumerate(x) if a < mid], [i for i, a in enumerate(x) if a >= mid]]
    if any((c.positions[t[0]][0] < mid) != (c.positions[v][0] < mid) for t in c.triangles for v in t):
        raise ValueError("a lens reaches over the middle")
    return out


def onto_eye(c):
    """Lifts the lenses and lays each on the demon's red eye, seen from the front (the character looks along +y or -y)."""
    ny = sum(n[1] for n in c.normals)
    front = 1.0 if ny > 0 else -1.0
    for side in sides(c):
        ps = [c.positions[i] for i in side]
        mid = [(min(p[k] for p in ps) + max(p[k] for p in ps)) / 2 for k in range(3)]
        far = max(math.hypot(p[0] - mid[0], p[2] - mid[2]) for p in ps)
        for i in side:
            p = c.positions[i]
            c.uvs[i] = (RED_EYE[0] + (p[0] - mid[0]) / far * RED_EYE[2], RED_EYE[1] - (p[2] - mid[2]) / far * RED_EYE[2])
    for i, p in enumerate(c.positions):
        c.positions[i] = (p[0], p[1] + front * LIFT, p[2])
    return c


def graft(files, donors, c, tools, bright, picture=None, log=print, body="as_was", cloth=None, pictures=None):
    """FILES {"+hi": sized file, ...} with the lenses C added; DONORS and CLOTH {"+hi": (data, virtual size), ...}; BODY one of BODIES;
    PICTURES the names of Hank's own colour and normal picture."""
    writer, zdd, names, joaat, name64 = tools
    out = {}
    for end in ENDS:
        head, data = files[end][:16], files[end][16:]
        virt = struct.unpack_from("<I", head, 8)[0]
        size0 = len(data) - virt
        if body in ("plain", "same"):
            v, p = other_material(data, virt, *cloth[end], zdd, writer, [(name64(x), joaat(x)) for x in pictures],
                                  donors[end] if body == "same" and end != "+lo" else None)
            data, virt = v + p, len(v)
        r = zdd.Res(data, virt)
        (dr, ms), = r.drawables()
        m = ms[0]
        hashes = struct.unpack_from(f"<{r.u16(m + 0x14)}I", data, r.v(m + 0x28))
        c.bones = [names[h] for h in hashes]
        dv, dp = writer.write_part(*donors[end], c, log=lambda s: None)
        d = zdd.Res(dv + dp, len(dv))
        (ddr, _), = d.drawables()
        four = d.v(d.v(ddr + 0xB0))
        for i in range(d.u16(d.v(ddr + 0xB0) + 8) // 4):
            struct.pack_into("<f", d.d, four + 16 * i, density(c))
        v, p, was = with_lenses(data, virt, bytes(d.d), len(dv), zdd, joaat, name64, bright, picture, body == "first")
        size = writer.physical_size(len(p), was)
        p += bytes(size - len(p))
        if writer.blocks(len(v), len(p)) != writer.blocks(struct.unpack_from("<I", head, 8)[0], size0):
            raise ValueError(f"memory blocks {writer.blocks(len(v), len(p))} instead of those before")
        out[end] = writer.sized(v, p)
        log(f"  {end or 'base'}: virtual {virt:,} -> {len(v):,}, physical {was:,} -> {len(p):,}; brightness {bright:g}, body {body}")
    return out
