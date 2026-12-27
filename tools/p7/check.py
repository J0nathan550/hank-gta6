"""Reads the finished character and the loose files back and checks every link: model -> map -> cloths -> bones.
  python check.py <importer app folder> <vicerpf.exe 0.15> <x.character> <folder that pack.py wrote> [<cloth> ...]        (after: . env.sh)
"""
import json
import os
import struct
import subprocess
import sys
import tempfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "p6"))
import cloth_model as cm  # noqa: E402
import tail_cloth as tc  # noqa: E402
from cloth_read import Mesh, R  # noqa: E402

app, vicerpf, char, packed, *OWN = sys.argv[1:]
OWN = tuple(OWN) or ("csw_hank_tail_left", "csw_hank_tail_right", "csw_hank_coat")
sys.path[:0] = [os.path.join(app, "tools", "zdd"), os.path.join(app, "tools", "characters")]
import skeleton  # noqa: E402
import zdd  # noqa: E402
from hashes import joaat, name64  # noqa: E402

GAME = os.environ["CHARACTERSWAP_GAME"]
FOLDER = "packs.rpf/packs/base/secondary_motion"
MAP = "characters_secondary_motion_asset_map"
BESIDE = {"csw_hank_coat": 0.006}      # metres a point may lie beside its face's normal: 2 mm on the tails, more among the coat's rags
SHAPES = (0xFD4C1601BCDB6BB3, 0x0867BC262A063C85)
GLOW = 0x2E920E9F                     # the material of the lenses, checked by p9/check_glow.py
fails = 0


def run(*args):
    p = subprocess.run([vicerpf, "--exe", os.path.join(GAME, "game_scarlett_master.exe"), *args], cwd=GAME, capture_output=True,
                       env={**os.environ, "VICERPF_NAMES": os.path.join(packed, "names.txt")})
    if p.returncode:
        raise SystemExit(f"{' '.join(args[:3])}: {p.stderr.decode(errors='replace').strip()[-300:]}")
    return p.stdout


def test(ok, text):
    global fails
    fails += not ok
    print(("PASS  " if ok else "FAIL  ") + text)


def look_up(r, key):
    """A model's entry, found as the game does: its group, then the next ones until one has room."""
    groups, at = r.u32(0x10), r.v(0x18)
    for k in range(groups):
        b = at + 0x210 * ((key >> 7) + k & groups - 1)
        for s in range(16):
            if r.d[b + s] == key & 0x7F and r.u64(b + 16 + 32 * s) == key:
                p = r.v(b + 16 + 32 * s + 24)
                h = r.u32(p)
                names = struct.unpack_from(f"<{(h & 7) + (h >> 3)}Q", r.d, p + 4)
                return names[:h & 7], names[h & 7:]
        if any(r.d[b + s] == 0x80 for s in range(16)):
            return None


def positions(r, gm):
    _, f, (o, sc, order) = zdd.decode_positions(r, gm)
    f, out = np.array(f, float), np.zeros((gm.nverts, 3))
    for k, axis in enumerate({0: (2, 1, 0), 1: (2, 0, 1), 2: (0, 1, 2)}[order]):
        out[:, axis] = f[:, k] * sc[k] + o[k]
    return out


raw = {}
for n in OWN:
    with open(os.path.join(packed, "stream", n + ".zsm"), "rb") as f:
        raw[n] = f.read()[16:]
cloth = [Mesh(R(raw[n]), 0x28) for n in OWN]
for n in OWN:
    both = [Mesh(R(raw[n]), at) for at in (0x28, 0x2C8)]
    test(not any(m.lost() for m in both), f"{n}: every bone name is in its map (the fault that froze the game)")
    test(not any(m.askew() for m in both), f"{n}: every array starts where the game can read it (the fault that crashed it)")
    test(not any(m.turned() for m in both), f"{n}: every point's axes face outwards, so its limit keeps it out of the body")
    with open(os.path.join(packed, "stream", n + ".zsm"), "rb") as f:
        head = struct.unpack("<4sIII", f.read(16))
    pages = R(raw[n]).u32(R(raw[n]).v(8) + 8)
    test(head[0] == b"RSC8" and head[1] == 0x1F6A and head[2] & ~15 == len(raw[n]) and pages == (1 if len(raw[n]) <= 0x10000 else 2), f"{n}: header fits its {len(raw[n]):,} bytes in {pages} memory block(s)")
have = {int(json.loads(x)["hash"], 16) for x in run("--json", "ls", f"{FOLDER}/characters_secondary_motion.rpf").splitlines()}
test(set(SHAPES) <= have and not {name64(n) for n in OWN} & have, "the body's shapes are in the game and our cloths' names are free")
stock = R(run("cat", f"{FOLDER}/{MAP}.rpf/{MAP}.zsmam"))
with open(os.path.join(packed, "stream", MAP + ".zsmam"), "rb") as f:
    ours = R(f.read())
keys = [stock.u64(b + 16 + 32 * s) for g in range(stock.u32(0x10)) for b in [stock.v(0x18) + 0x210 * g] for s in range(16) if stock.d[b + s] < 0x80]
test(len(keys) == stock.u32(0x14) and all(look_up(ours, k) == look_up(stock, k) is not None for k in keys), f"all {len(keys)} models of the game's own map are found as before")

with tempfile.TemporaryDirectory(dir=packed) as tmp:
    with open(char, "rb") as f:
        d = f.read()
    n = struct.unpack_from("<I", d, 12)[0]
    about = json.loads(d[16:16 + n])
    start = (16 + n + 15) // 16 * 16
    for what in ("model", "body"):
        at, size, _ = about["parts"][what]
        with open(os.path.join(tmp, what + ".rpf"), "wb") as f:
            f.write(d[start + at:start + at + size])
    piece = f"csw_{about['id']}_piece"
    test(look_up(ours, name64(piece)) == (tuple(name64(n) for n in OWN), SHAPES), f"{piece}: the map gives it {', '.join(f'{n[9:]} as cloth {i}' for i, n in enumerate(OWN, 1))}, and the body's shapes")
    listed = json.loads(run("--json", "ls", os.path.join(tmp, "body.rpf")).splitlines()[0])
    bones = {joaat(b) for b in skeleton.tables(run("cat", os.path.join(tmp, "body.rpf") + f"/{listed.get('name') or listed['hash']}.zft"), listed["virtual"])[4]}
    test(all(h in bones for m in cloth for key in (0x180, 0x1F0) for inf in m.bones(key) for h, _ in inf), f"every bone of the cloths is among the {len(bones)} of the body")
    models = [json.loads(x) for x in run("--json", "ls", os.path.join(tmp, "model.rpf")).splitlines()]
    # the importer's material for cloth, or one of the body materials of P9 (p9/check_glow.py looks at those closely)
    near, far = {cm.CLOTH, joaat("ped_standard_secmo"), joaat("ped_standard_emissive_layer_secmo")}, {0xEA8D09D0, joaat("ped_standard_lod")}
    for end, allowed in (("+hi", near), ("", near), ("+lo", far)):
        f = piece + end
        e = next(e for e in models if e.get("name") == f or e["hash"] == f"{name64(f):016x}")
        r = zdd.Res(run("cat", os.path.join(tmp, "model.rpf") + f"/{f}.zdd"), e["virtual"])
        for dr, m, gm in cm.geometries(r, zdd):
            i = next(i for i in range(r.u16(m + 0x36)) if r.v(r.v(m + 8) + 8 * i) == gm.g)
            shader = r.u32(r.v(r.v(r.v(dr + 0x10) + 0x10) + 8 * r.u16(r.v(m + 0x20) + 2 * i)))
            slots = {s: (o, z, fm) for s, o, z, fm in gm.slots}
            if slots[20][1:] == cm.NARROW and shader == GLOW and gm.ntris < 1000:
                continue                     # the glowing lenses (P9): bone numbers of the small form have no room for ties
            tie = np.frombuffer(bytes(r.d[gm.vd + slots[20][0]:gm.vd + slots[20][0] + 16 * gm.nverts]), "<u4").reshape(-1, 4) >> 12
            P = positions(r, gm)
            for number, m in enumerate(cloth, 1):
                on = np.where(tie[:, 3] == 0xB2000 | number << 8)[0]
                C, corners = m.pts[:, :3].astype(float), set(tc.triangles(m.faces().tolist()))
                idx, w = (tie[on, :3] >> 8).astype(int) - 1, (tie[on, :3] & 255) / 255
                good = len(on) > 0 and (idx >= 0).all() and (idx < m.n).all() and ((tie[on, :3] & 255).sum(1) == 255).all() and all(tuple(i) in corners for i in idx.tolist())
                N = np.cross(C[idx[:, 1]] - C[idx[:, 0]], C[idx[:, 2]] - C[idx[:, 0]])
                N /= np.linalg.norm(N, axis=1)[:, None]
                off = P[on] - (w[:, :, None] * C[idx]).sum(1)
                beside = np.linalg.norm(off - (off * N).sum(1)[:, None] * N, axis=1)
                test(good and shader in allowed and slots[20][1:] == cm.WIDE and beside.max() < BESIDE.get(OWN[number - 1], 0.002), f"{end or 'base'}, {OWN[number - 1][9:]}: {len(on)} points tied to {len(set(idx.ravel().tolist()))} of {m.n} "
                     f"cloth points, {np.linalg.norm(off, axis=1).max() * 1000:.1f} mm away at most, {beside.max() * 1000:.2f} mm beside the normal; shader {shader:08x}")
            test(set(np.unique(tie[tie.any(1), 3]).tolist()) == {0xB2000 | k << 8 for k in range(1, len(OWN) + 1)}, f"{end or 'base'}: no other ties among its {gm.nverts} points")
print("all passed" if not fails else f"{fails} FAILED")
sys.exit(bool(fails))
