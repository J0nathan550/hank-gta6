"""Packs Hank's cloths and the map that ties the character's model to them, as loose files (way 2 of P6, the one that works).
  python pack.py <importer app folder> <vicerpf.exe 0.15> <folder with the cloths> <out folder> <character's name> [<cloth> ...]
(after: . env.sh). The cloths go in the order of their numbers in the model; without names: both tails and the coat.
Several characters with the same cloths are given as one word, "Name 1|Name 2". The game's files are only read. Writes <out>/stream/: the cloths and the game's own map with one model added.
"""
import os
import re
import shutil
import struct
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "p6"))
import cloth_file as cf  # noqa: E402

app, vicerpf, own, out, character, *OWN = sys.argv[1:]
OWN = OWN or ["csw_hank_tail_left", "csw_hank_tail_right", "csw_hank_coat"]
sys.path.insert(0, os.path.join(app, "tools", "characters"))
from hashes import name64  # noqa: E402

GAME = os.environ["CHARACTERSWAP_GAME"]
EXE = os.path.join(GAME, "game_scarlett_master.exe")
CARVE = os.path.join(app, "external", "vicerpf-carve", "target", "release", "vicerpf.exe")
FOLDER = "packs.rpf/packs/base/secondary_motion"
CLOTHS = f"{FOLDER}/characters_secondary_motion.rpf"
MAP = "characters_secondary_motion_asset_map"
MAPS = f"{FOLDER}/{MAP}.rpf"
LIKE = "cloth_jacketrobe_mr1_001_regular_c_hl_long_tassles"      # the entry whose place in the archive's table ours copies
LONG = "edfeb8a68dae2cb9"                                        # one of the game's own cloths above 64 KB: its header is the pattern for ours
SHAPES = (0xFD4C1601BCDB6BB3, 0x0867BC262A063C85)                # the game's shapes for a man's head and neck, and for his trunk and legs


def run(tool, *args):
    p = subprocess.run([tool, "--exe", EXE, *args], cwd=GAME, capture_output=True, env={**os.environ, "VICERPF_NAMES": NAMES})
    if p.returncode:
        raise SystemExit(f"{os.path.basename(tool)} {' '.join(args[:3])}: {p.stderr.decode(errors='replace').strip()[-400:]}")
    return p.stdout


def loose(name, data):
    """A cloth as the game stores one: packed into a small archive with the game's own tools and taken out whole. Those tools write one
    memory block only, so a cloth above 64 KB gets its header here. In all of the game's cloths of that size it is the same but for the length."""
    if len(data) > 0xFFF0:
        theirs = run(vicerpf, "cat", "--loose", f"{CLOTHS}/{LONG}.zsm")
        magic, version, virt, phys = struct.unpack("<4sIII", theirs[:16])
        if magic != b"RSC8" or virt != len(theirs) - 16 | 6 or phys != 0x0A or len(data) & 15:
            raise SystemExit("the game's long cloths are not laid out as expected")
        return struct.pack("<4sIII", magic, version, len(data) | 6, phys) + data
    game, mod, done = (os.path.join(out, "work", f"{name}_{k}") for k in ("game", "mod", "out"))
    for d in (game, os.path.join(mod, "one.rpf"), done):
        os.makedirs(d)
    run(CARVE, "carve", CLOTHS, f"{LIKE}.zsm={name}.zsm", "-o", os.path.join(game, "one.rpf"))
    with open(os.path.join(mod, "one.rpf", f"{name}.zsm"), "wb") as f:
        f.write(cf.sized(data))
    run(CARVE, "mod", "pack", game, mod, "-o", done)
    path = os.path.join(done, "one.rpf")
    if run(CARVE, "cat", f"{path}/{name}.zsm") != data:
        raise SystemExit(f"{name} didn't come back from its archive as it was written")
    return run(vicerpf, "cat", "--loose", f"{path}/{name}.zsm")


def add_to_map(data, model, cloths, others):
    """The game's own map with one model added; its list goes behind everything else. A full group's key goes into the next with room."""
    d = bytearray(data)
    groups, count, at = *struct.unpack_from("<II", d, 0x10), struct.unpack_from("<Q", d, 0x18)[0] - cf.VBASE
    b, free = next((at + 0x210 * g, s) for k in range(groups) for g in [((model >> 7) + k) & (groups - 1)] for s in range(16) if d[at + 0x210 * g + s] == 0x80)
    d += bytes(-len(d) % 16)
    lst = len(d)
    d += struct.pack(f"<I{len(cloths) + len(others)}Q", len(cloths) | len(others) << 3, *cloths, *others)
    d[b + free] = model & 0x7F
    struct.pack_into("<4Q", d, b + 16 + 32 * free, model, 0, 0, cf.VBASE + lst)
    struct.pack_into("<I", d, 0x14, count + 1)
    return bytes(d + bytes(-len(d) % 16))


for d in ("work", "stream"):
    shutil.rmtree(os.path.join(out, d), ignore_errors=True)
    os.makedirs(os.path.join(out, d))
NAMES = os.path.join(out, "names.txt")
pieces = [f"csw_{re.sub('[^a-z0-9]+', '_', c.lower())}_piece" for c in character.split("|")]
shutil.copy(os.path.join(app, "tools", "data", "names.txt"), NAMES)
with open(NAMES, "a", encoding="utf-8") as f:
    f.write("\n".join(["", *OWN, LIKE, MAP, *pieces, ""]))
for name in OWN:
    with open(os.path.join(own, name + ".zsm"), "rb") as f:
        whole = loose(name, f.read())
    with open(os.path.join(out, "stream", name + ".zsm"), "wb") as f:
        f.write(whole)
stock = run(vicerpf, "cat", f"{MAPS}/{MAP}.zsmam")
patched = stock
for piece in pieces:
    patched = add_to_map(patched, name64(piece), [name64(n) for n in OWN], SHAPES)
magic, version, virt, phys = struct.unpack("<4sIII", run(vicerpf, "cat", "--loose", f"{MAPS}/{MAP}.zsmam")[:16])
if magic != b"RSC8" or virt & 0x7FFFFFF0 != len(stock) or phys & 0xFFFFFFF0:
    raise SystemExit("the game's map is not laid out as expected")
with open(os.path.join(out, "stream", MAP + ".zsmam"), "wb") as f:
    f.write(struct.pack("<4sIII", magic, version, virt & ~0x7FFFFFF0 | len(patched), phys) + patched)
shutil.rmtree(os.path.join(out, "work"))
print(f"{', '.join(pieces)} -> {', '.join(OWN)}; " + ", ".join(f"{f} ({os.path.getsize(os.path.join(out, 'stream', f)):,} bytes)" for f in sorted(os.listdir(os.path.join(out, "stream")))))
