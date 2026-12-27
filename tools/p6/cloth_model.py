"""The importer's model builder (tools/zdd/build.py) with one addition: chosen points of the model are tied to moving cloth.
  python cloth_model.py <importer app folder> <ties.json> <build.py's own arguments...>

How the game's own files mark cloth (compared: 293 geometries of 52 models with and without it):
  - a tied point's bone numbers (streams 20 and 21) are four u32 instead of four bytes. In stream 20 the upper 20 bits of the
    first three hold (number of a cloth point + 1) << 8 | weight, the weights adding up to 255, and the fourth 0xB2100 for the
    model's first cloth, 0xB2200 for its second. All other points have 0 there. The normal weights and bones stay;
  - close up and at middle distance the shader is 39DDB9CA instead of D5ED50F4: the same parameters at the same places.
The importer is not changed: its functions are wrapped while this runs. ties.json is written by tail_cloth.py.
"""
import json
import os
import re
import struct
import sys

PLAIN, CLOTH = 0xD5ED50F4, 0x39DDB9CA
NARROW, WIDE = (4, 0x1E), (16, 0x03)          # bytes a point, format
CODES = {NARROW: 0x25, WIDE: 0x8C}            # the same in the vertex data's own header
BONES = (20, 21)
KEEP = 0.04                                   # of a level's triangles go to the tied parts, so that they can still bend


def geometries(r, zdd):
    """(drawable, model, geometry) at every level of detail."""
    out = []
    for dr, _ in r.drawables():
        for lo in (0x50, 0x58, 0x60, 0x68):
            l = r.v(dr + lo)
            for m in (r.models(l) if l is not None else None) or []:
                for i in range(r.u16(m + 0x36)):
                    out.append((dr, m, zdd.Geometry(r, r.v(r.v(m + 8) + 8 * i))))
    return out


def header_words(r, gm):
    """The vertex data's own header: {word number: (byte offset of a stream, code)}."""
    out = {}
    for w in range(1, 23):
        word = r.u32(gm.vd + 4 * w)
        if word:
            out[w] = (word & ~0x1FF) >> 7, word & 0x1FF
    return out


def widen(data, virt, zdd, writer):
    """A model file with wide bone numbers and, where it has the plain shader, the cloth one. Nothing is tied yet."""
    import numpy as np
    r = zdd.Res(data, virt)
    v, new = bytearray(data[:virt]), {}
    known = {}
    for _, _, gm in geometries(r, zdd):
        known[gm.vb + 0x18], known[gm.ml + 0x18] = gm.vd - virt, gm.md - virt
        slots = sorted(gm.slots, key=lambda x: x[1])
        start, n = slots[0][1], gm.nverts
        at, places, streams = start, {}, []
        for s, off, size, fmt in slots:
            if off != start + sum(z * n for _, o, z, _ in slots if o < off):
                raise ValueError("streams that don't follow each other")
            raw = bytes(r.d[gm.vd + off:gm.vd + off + size * n])
            if s in BONES:
                if (size, fmt) != NARROW:
                    raise ValueError("bone numbers of another form")
                raw = np.frombuffer(raw, "u1").astype("<u4").tobytes()
                size, fmt = WIDE
                v[gm.decl + 0xD0 + s], v[gm.decl + 0x104 + s] = size, fmt
            places[off] = at, s
            struct.pack_into("<I", v, gm.decl + 4 * s, at)
            streams.append(raw)
            at += size * n
        header = bytearray(r.d[gm.vd:gm.vd + start])
        for w, (off, code) in header_words(r, gm).items():
            if off not in places:
                raise ValueError(f"vertex header word {w} names no stream")
            to, s = places[off]
            if (s in BONES) != (code == CODES[NARROW]) and s in BONES:
                raise ValueError(f"vertex header word {w}: code {code:x} for bone numbers")
            struct.pack_into("<I", header, 4 * w, to << 7 | (CODES[WIDE] if s in BONES else code))
        stride = (at - start) // n
        word = r.u32(gm.decl + writer.COUNT_AT)
        if word != n << 10 | sum(z for _, _, z, _ in slots) << 2 | 1:
            raise ValueError("the declaration's count is not as expected")
        struct.pack_into("<I", v, gm.decl + writer.COUNT_AT, n << 10 | stride << 2 | 1)
        struct.pack_into("<I", v, gm.vb + 8, at // 4)
        if r.d[gm.g + 0x58:gm.g + 0x60] == r.d[gm.vb + 8:gm.vb + 0x10]:
            v[gm.g + 0x58:gm.g + 0x60] = v[gm.vb + 8:gm.vb + 0x10]
        new[gm.vd - virt] = bytes(header) + b"".join(streams)
        new[gm.md - virt] = bytes(r.d[gm.md:gm.md + gm.mlen])
    swapped = 0
    for m in re.finditer(b"atem", bytes(data[:virt])):
        shader = m.start() - 4
        if r.u32(shader) == PLAIN:
            struct.pack_into("<I", v, shader, CLOTH)
            swapped += 1
    phys = bytearray()
    for old in sorted(new):
        phys += bytes(-len(phys) % 16)
        for at, where in known.items():
            if where == old:
                struct.pack_into("<Q", v, at, zdd.PBASE + len(phys))
        phys += new[old]
    phys += bytes(-len(phys) % 16)
    phys += bytes(writer.physical_size(len(phys), len(data) - virt) - len(phys))
    return bytes(v + phys), swapped


class Ties:
    """Which points of the model are tied, found by their place: the importer moves none and makes no new ones."""

    def __init__(self, path):
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        self.words = {self.key(p): w for p, w in zip(data["points"], data["words"])}
        self.parts = {self.key(p) for p in data["part"]}      # every point of the parts that hold tied ones
        self.extra = data.get("extra")                        # a part that is added to the model (the control's flaps)
        self.colour = None                                    # the place in the model's picture that such a part shows

    @staticmethod
    def key(p):
        return tuple(round(c * 2e4) for c in p)               # to a twentieth of a millimetre

    def look(self, table, p):
        k = self.key(p)
        if k in table:
            return k
        near = [(k[0] + a, k[1] + b, k[2] + c) for a in (-1, 0, 1) for b in (-1, 0, 1) for c in (-1, 0, 1)]
        return next((x for x in near if x in table), None)    # a value on the edge of its step

    def word(self, p):
        k = self.look(self.words, p)
        return None if k is None else self.words[k]

    def split(self, ch, new):
        """The parts with ties and the rest, as two characters."""
        mine = [self.look(self.parts, p) is not None for p in ch.positions]
        out = []
        for want in (True, False):
            c, to = new(), {}
            for t in ch.triangles:
                if len({mine[v] for v in t}) != 1:
                    raise ValueError("a triangle between a tied part and the rest")
                if mine[t[0]] is not want:
                    continue
                for v in t:
                    if v not in to:
                        to[v] = len(c.positions)
                        for a, b in ((c.positions, ch.positions), (c.normals, ch.normals), (c.uvs, ch.uvs), (c.influences, ch.influences)):
                            a.append(b[v])
                c.triangles.append(tuple(to[v] for v in t))
            out.append(c)
        return out


    def added(self, new):
        c = new()
        c.positions = [tuple(p) for p in self.extra["points"]]
        c.normals = [tuple(n) for n in self.extra["normals"]]
        c.uvs = [self.colour] * len(c.positions)
        c.influences = [[(b, w) for b, w in inf] for inf in self.extra["influences"]]
        c.triangles = [tuple(t) for t in self.extra["triangles"]]
        return c


def reddest(writer, model, picture):
    """Where the model's picture is the clearest red, among the places the model shows (the goggles' lenses)."""
    from PIL import Image
    g = writer.Glb(model)
    places = [uv for _, prim, _ in g.skinned_primitives() for uv in g.accessor(prim["attributes"]["TEXCOORD_0"])]
    with Image.open(picture) as im:
        im = im.convert("RGB")
        w, h = im.size
        best = None
        for u, v in places:
            x, y = min(w - 1, max(0, int(u % 1 * w))), min(h - 1, max(0, int(v % 1 * h)))
            r, g, b = im.getpixel((x, y))
            if best is None or r - max(g, b) > best[0]:
                best = r - max(g, b), (u, v), (r, g, b)
    return best[1], best[2]


def wrap(writer, reduce, zdd, ties, log=print):
    """Makes the importer's builder tie the points. Parts without tied points (the empty ones) are written as always."""
    write_part, encode_streams, fit = writer.write_part, writer.encode_streams, reduce.fit

    def words_of(ch):
        return {i: w for i, p in enumerate(ch.positions) if (w := ties.word(p)) is not None} if len(ch.positions) > 3 else {}

    def write(template, virt, ch, **k):
        tied = words_of(ch)
        if tied:
            template, swapped = widen(template, virt, zdd, writer)
            log(f"  {len(tied)} of {len(ch.positions)} points are tied to cloth; {swapped} shaders are the cloth one")
        return write_part(template, virt, ch, **k)

    def encode(ch, r, gm, bone_index):
        streams, pos = encode_streams(ch, r, gm, bone_index)
        if {s: (size, fmt) for s, _, size, fmt in gm.slots}.get(20) == WIDE:
            b = bytearray(streams[20])
            for i, w in words_of(ch).items():
                for k in range(4):
                    struct.pack_into("<I", b, 16 * i + 4 * k, struct.unpack_from("<I", b, 16 * i + 4 * k)[0] | w[k] << 12)
            streams[20] = bytes(b)
        return streams, pos

    def fit_kept(body, hair, target, new, head):
        if ties.extra:
            more = ties.added(new)
            return reduce.join((fit(body, hair, target - len(more.triangles), new, head), more), new)
        if len(body.triangles) + len(hair.triangles) <= target:
            return fit(body, hair, target, new, head)
        mine, rest = ties.split(body, new)
        small = reduce.reduce(mine, max(300, round(target * KEEP)), new)
        return reduce.join((fit(rest, hair, target - len(small.triangles), new, head), small), new)

    writer.write_part, writer.encode_streams, reduce.fit = write, encode, fit_kept


def main():
    app, ties = sys.argv[1:3]
    folder = os.path.join(app, "tools", "zdd")
    sys.path.insert(0, folder)
    import build
    import reduce
    import writer
    import zdd
    ties = Ties(ties)
    if ties.extra:
        atlas = sys.argv[sys.argv.index("--textures") + 1]
        ties.colour, rgb = reddest(writer, os.path.join(atlas, "atlas.glb"), os.path.join(atlas, "colour.png"))
        print(f"  the added part takes the colour {rgb} from the model's picture")
    wrap(writer, reduce, zdd, ties)
    sys.argv = [os.path.join(folder, "build.py"), *sys.argv[3:]]
    build.main()


if __name__ == "__main__":
    main()
