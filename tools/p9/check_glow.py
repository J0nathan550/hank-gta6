"""Reads a glowing character back and compares it with the same Hank without glow.
  python check_glow.py <importer app folder> <vicerpf.exe> <Hank Coat.character> <x.character> <brightness> demon|own plain|same|first|as_was
(after: . env.sh)
"""
import json
import math
import os
import re
import struct
import subprocess
import sys
import tempfile

import numpy as np

app, vicerpf, plain, char, bright, picture, body = sys.argv[1:]
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(app, "tools", "zdd"), os.path.join(app, "tools", "characters")]
import glow  # noqa: E402
import zdd  # noqa: E402
from hashes import joaat, name64  # noqa: E402

fails = 0


def test(ok, text):
    global fails
    fails += not ok
    print(("PASS  " if ok else "FAIL  ") + text)


def files(path):
    """(id, {level: (data, virtual size)}, the .glb text vicerpf's own reader makes of the close one)"""
    with open(path, "rb") as f:
        d = f.read()
    n = struct.unpack_from("<I", d, 12)[0]
    about = json.loads(d[16:16 + n])
    at, size, _ = about["parts"]["model"]
    start = (16 + n + 15) // 16 * 16
    with tempfile.TemporaryDirectory() as tmp:
        rpf, names, piece = os.path.join(tmp, "model.rpf"), os.path.join(tmp, "names.txt"), f"csw_{about['id']}_piece"
        with open(rpf, "wb") as f:
            f.write(d[start + at:start + at + size])
        with open(names, "w") as f:
            f.write("\n".join(piece + e for e in glow.ENDS))
        run = lambda *a: subprocess.run([vicerpf, "--exe", os.path.join(os.environ["CHARACTERSWAP_GAME"], "game_scarlett_master.exe"), *a], check=True, capture_output=True, env={**os.environ, "VICERPF_NAMES": names}).stdout  # noqa: E731
        size = {e["name"]: e["virtual"] for e in map(json.loads, run("--json", "ls", rpf).splitlines())}
        out = {e: (run("cat", f"{rpf}/{piece}{e}.zdd"), size[piece + e]) for e in glow.ENDS}
        run("convert", "-o", os.path.join(tmp, "g"), f"{rpf}/{piece}+hi.zdd")
        glb = next(os.path.join(p, f) for p, _, fs in os.walk(os.path.join(tmp, "g")) for f in fs if f.lower().endswith((".glb", ".gltf")))
        with open(glb, "rb") as f:
            g = f.read()
    j = json.loads(g[20:20 + struct.unpack_from("<I", g, 12)[0]])
    return about["id"], out, [j["accessors"][p["indices"]]["count"] // 3 for m in j["meshes"] for p in m["primitives"]]


def points(r, gm):
    _, f, (o, sc, order) = zdd.decode_positions(r, gm)
    f, out = np.array(f, float), np.zeros((gm.nverts, 3))
    for k, axis in enumerate({0: (2, 1, 0), 1: (2, 0, 1), 2: (0, 1, 2)}[order]):
        out[:, axis] = f[:, k] * sc[k] + o[k]
    return out


def geometry(r, m, i):
    return zdd.Geometry(r, r.v(r.v(m + 8) + 8 * i))


def streams(r, gm):
    return {s: (size, fmt, bytes(r.d[gm.vd + off:gm.vd + off + size * gm.nverts])) for s, off, size, fmt in gm.slots}


def header(r, gm):
    """The vertex data's own list of its streams: {word: (stream, code)}, and the rest of its header."""
    at = {off: s for s, off, _, _ in gm.slots}
    return {w: (at[(x & ~0x1FF) >> 7], x & 0x1FF) for w in range(1, 23) if (x := r.u32(gm.vd + 4 * w))}, bytes(r.d[gm.vd + 92:gm.vd + gm.slots[0][1]])


def buffers(r, gm):
    return bytes(r.d[gm.vd:gm.vd + gm.vlen]), bytes(r.d[gm.md:gm.md + gm.mlen])


pid, old, _ = files(plain)
cid, new, seen = files(char)
test(len(seen) >= 2 and 408 in seen, f"vicerpf's own reader finds the parts of the close model: {seen} triangles")
for end in glow.ENDS:
    name = end or "base"
    a, b = zdd.Res(*old[end]), zdd.Res(*new[end])
    (da, _), (db, _) = *a.drawables(), *b.drawables()
    ma, mb = glow.models(a, da), glow.models(b, db)
    g = b.v(db + 0x10)
    count = b.u16(g + 0x18)
    order = (1, 0) if body == "first" else (0, 1)
    shaders = [b.v(b.v(g + 0x10) + 8 * i) for i in order]      # the body's, the lenses'
    x, n = b.v(db + 0xB0), len(mb)
    ok = count == b.u16(g + 0x1A) == 2 and len(ma) == n
    ok &= all(b.u16(m + o) == 2 for _, m in mb for o in (0x10, 0x12, 0x16, 0x36)) and all(b.u8(m + 0x35) == 5 for _, m in mb)
    ok &= [b.u16(x + o + 8) for o in range(0, 0x50, 16)] == [8 * n, n, n, 2 * n, 2 * n] == [b.u16(x + o + 10) for o in range(0, 0x50, 16)]
    spans = [[b.u32(b.v(x + o) + 4 * i) for i in range(c)] for o, c in ((0x10, n), (0x20, n), (0x30, 2 * n))]
    ok &= spans == [[i + 1 << 16 | i for i in range(n)], [2 * i + 2 << 16 | 2 * i for i in range(n)], [i + 1 << 16 | i for i in range(2 * n)]]
    ok &= [tuple(b.u16(b.v(m + 0x20) + 2 * i) for i in range(2)) for _, m in mb] == [order] * n
    ok &= all(b.u32(db + 0x80 + 4 * lv) == 0xFF00 | sum({1 << b.u8(s + 0x39) for s in shaders}) for lv, _ in mb)
    test(ok, f"{name}: two materials, wired as in every stock file with two")
    mine = a.v(a.v(a.v(da + 0x10) + 0x10))
    if body in ("first", "as_was"):
        same = all(buffers(a, geometry(a, p, 0)) == buffers(b, geometry(b, q, 0)) for (_, p), (_, q) in zip(ma, mb))
        # the old block may differ only where glow.py writes, and in the file's own name
        va, vb = old[end][0][:old[end][1]], bytearray(new[end][0][:old[end][1]])
        may = {db + 0x80 + i for i in range(16)} | {g + i for i in range(0x10, 0x1C)} | {x + i for i in range(0x50)}
        may |= {m + i for _, m in mb for i in (*range(8, 0x14), 0x16, 0x17, *range(0x18, 0x28), 0x35, 0x36, 0x37)}
        at = va.find(struct.pack("<I", joaat(f"csw_{pid}_piece")))
        may |= set(range(at, at + 4))
        test(same and all(p == q or i in may for i, (p, q) in enumerate(zip(va, vb))), f"{name}: Hank's own mesh, cloth ties and material are unchanged, byte for byte")
        test(a.u32(mine) == b.u32(shaders[0]), f"{name}: the body's material is the importer's")
    else:
        for (_, p), (_, q) in zip(ma, mb):
            ga, gb = geometry(a, p, 0), geometry(b, q, 0)
            sa, sb = streams(a, ga), streams(b, gb)
            (wa, ra), (wb, rb) = header(a, ga), header(b, gb)
            kept = {s: v for s, v in sa.items() if s not in glow.MUV_STREAMS}
            stride = sum(v[0] for v in sb.values())
            test(sb == kept and wb == {w: v for w, v in wa.items() if v[0] not in glow.MUV_STREAMS} and ra == rb and buffers(a, ga)[1] == buffers(b, gb)[1]
                 and b.u32(gb.decl + 0x138) == gb.nverts << 10 | stride << 2 | 1 and zdd.check_meshlets(b, gb),
                 f"{name}: Hank's own mesh and cloth ties are unchanged; only the streams {sorted(set(sa) - set(sb))} are gone ({gb.ntris} triangles, {stride} bytes a point)")
        want = {"+lo": joaat("ped_standard_lod")}.get(end, joaat("ped_standard_secmo") if body == "plain" else glow.GLOW_CLOTH)
        p = glow.parameters(b, shaders[0])
        pics = {k: (b.u32(v[1] - 8), b.u64(v[1] + 8)) for k, v in p.items() if v[0] == "picture" and v[1] is not None}
        own = {glow.DIFFUSE: (joaat(f"csw_{cid}_colour"), name64(f"csw_{cid}_colour")), glow.NORMAL_MAP: (joaat(f"csw_{cid}_normal"), name64(f"csw_{cid}_normal"))}
        dark = glow.BRIGHT not in p or b.f32(p[glow.BRIGHT][1]) == 0
        # the same table as a stock file has, with an address inside the file where the stock one has an address
        address = b.v(p[glow.OWN_ADDRESS][1])
        test(b.u32(shaders[0]) == want and b.u32(shaders[0] + 4) == 0x6D657461 and dark and address is not None and all(v == own.get(k, (glow.DEFAULT_32, glow.DEFAULT)) for k, v in pics.items()) and set(own) <= set(pics),
             f"{name}: the body's material is {b.u32(shaders[0]):08x}, shows Hank's own colour and normal picture and does not glow")
    test(b.u32(shaders[1]) == glow.GLOW, f"{name}: the lenses' material is the game's glowing one ({b.u32(shaders[1]):08x})")
    p = glow.parameters(b, shaders[1])
    keys = {(b.u32(p[k][1] - 8), b.u64(p[k][1] + 8)) for k in (glow.DIFFUSE, glow.EMISSIVE)}
    want = (joaat(f"csw_{cid}_colour"), name64(f"csw_{cid}_colour")) if picture == "own" else (0xA3500527, 0x46441ADA00AFFAD3)
    test(b.f32(p[glow.BRIGHT][1]) == float(bright) and keys == {want}, f"{name}: brightness {b.f32(p[glow.BRIGHT][1]):g}, picture {want[1]:016x}")
    for (_, q), (_, m) in zip(ma, mb):
        gm, main = geometry(b, m, 1), geometry(b, m, 0)
        P, M = points(b, gm), points(b, main)
        near = min(np.linalg.norm(M - c, axis=1).min() for c in P), max(np.linalg.norm(M - c, axis=1).min() for c in P)
        s = {k: (o, z, f) for k, o, z, f in gm.slots}
        uv = np.frombuffer(bytes(b.d[gm.vd + s[28][0]:gm.vd + s[28][0] + 4 * gm.nverts]), "<f2" if False else "<i2").reshape(-1, 2)
        lst = struct.unpack_from(f"<{b.u16(m + 0x14)}I", b.d, b.v(m + 0x28))
        idx = np.frombuffer(bytes(b.d[gm.vd + s[20][0]:gm.vd + s[20][0] + 4 * gm.nverts]), "u1").reshape(-1, 4)
        wt = np.frombuffer(bytes(b.d[gm.vd + s[16][0]:gm.vd + s[16][0] + 4 * gm.nverts]), "u1").reshape(-1, 4)
        heads = {lst[i] for i in idx[wt > 0].tolist()}
        box = np.frombuffer(bytes(b.d[b.v(m + 0x18):b.v(m + 0x18) + 96]), "<f4").reshape(3, 2, 4)
        good = np.allclose(box[2, 0, :3], P.min(0), atol=1e-4) and np.allclose(box[2, 1, :3], P.max(0), atol=1e-4) and np.allclose(box[0, 0], box[1:, 0].min(0)) and np.allclose(box[0, 1], box[1:, 1].max(0))
        test(gm.ntris == 408 and heads == {joaat("SKEL_Head")} and good and zdd.check_meshlets(b, gm), f"{name}: lenses {gm.ntris} triangles, {gm.nverts} points on the head bone; box {P.min(0).round(3).tolist()} to {P.max(0).round(3).tolist()}; "
             f"{near[0] * 1000:.1f} to {near[1] * 1000:.1f} mm from a point of the old lenses; picture places (raw) {uv.min(0).tolist()} to {uv.max(0).tolist()}")
    virt, phys = new[end][1], len(new[end][0]) - new[end][1]
    test(virt <= 0xFFF0 and (bool(phys >> 16) + bool(phys & 0xFFF0)) == (bool(len(old[end][0]) - old[end][1] >> 16) + bool(len(old[end][0]) - old[end][1] & 0xFFF0)), f"{name}: as many memory blocks as before ({virt:,} and {phys:,} bytes)")
print("all passed" if not fails else f"{fails} FAILED")
sys.exit(bool(fails))
