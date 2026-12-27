"""Hank with moving cloth and glowing lenses: the model is built once, then one character is saved for each kind of glow.
  python make_glow_characters.py <importer app folder> <Hank.glb> <out folder> <close> <middle> <far> <ties.json> <kind> [<kind>...]
(after: . env.sh). A kind is  "name=brightness=picture=body":  picture  demon  (the glow shows the red eye in the demon's picture, which
every game has) or  own  (Hank's own picture); body  plain, same, first  or  as_was  (BODIES in glow.py).
"""
import json
import os
import re
import shutil
import subprocess
import sys

app, glb, out, close, middle, far, ties, *kinds = sys.argv[1:]
here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, here)
import glow  # noqa: E402
folder = os.path.join(app, "tools", "characters")
sys.path.insert(0, folder)
import make  # noqa: E402  (it puts the importer's tools/zdd on the path as well)
import writer  # noqa: E402
import zdd  # noqa: E402
from PIL import Image  # noqa: E402

tool, from_glb = make.tool, make.from_glb
kinds = {name: (float(bright), {"demon": False, "own": True}[picture], glow.BODIES[glow.BODIES.index(body)]) for name, bright, picture, body in (k.split("=") for k in kinds)}
kept, now = {}, None
CLOTH = os.path.join(os.path.dirname(here), "p6", "cloth_model.py")


def with_cloth(args, **k):
    cloth = os.path.basename(args[0]) == "build.py"
    if cloth:
        args = [CLOTH, app, os.path.abspath(ties), *args[1:], "--triangles", close, middle, far]
    said = tool(args, **k)
    if cloth:
        print("\n".join(x for x in said.splitlines() if "tied to cloth" in x or "points," in x), flush=True)
    return said


def game(*args):
    return subprocess.run([make.install.VICERPF, "--exe", os.path.join(make.GAME, "game_scarlett_master.exe"), *args], cwd=make.GAME, check=True,
                          capture_output=True, env={**os.environ, "VICERPF_NAMES": make.install.NAMES}).stdout


def stock(archive, name):
    """{level: (a model file of the game, its virtual size)}"""
    sizes = {e["name"]: e["virtual"] for e in map(json.loads, game("--json", "ls", archive).splitlines()) if e.get("name") and e["type"] == "zdd"}
    return {e: (game("cat", f"{archive}/{name}{e}.zdd"), sizes[name + e]) for e in glow.ENDS}


def prepare(source):
    """The built files, kept beside make.py's own folder, which it empties for every character; the lenses; the glowing model."""
    keep = make.BUILD.rstrip("\\/") + "_kept"
    mod, images, height, kind = from_glb(source)
    shutil.rmtree(keep, ignore_errors=True)
    shutil.copytree(mod, keep)
    atlas = os.path.join(make.BUILD, "atlas")
    with open(os.path.join(app, "importer", "data", "skeleton_male.json"), encoding="utf-8") as f:
        bones = [b["n"] for b in json.load(f)["bones"]]
    body = writer.load_character(os.path.join(atlas, "atlas.glb"), writer.game_rest(os.path.join(app, "importer", "data", "skeleton_male.json")), True, "Goggles_BODY")
    with Image.open(os.path.join(atlas, "colour.png")) as im:
        im = im.convert("RGB")
        w, h = im.size
        lens = glow.lenses(body, lambda u, v: im.getpixel((min(w - 1, max(0, int(u * w))), min(h - 1, max(0, int(v * h))))), writer)
    donors, cloth = stock(glow.DONOR_ARCHIVE, glow.DONOR), stock(glow.CLOTH_DONOR_ARCHIVE, glow.CLOTH_DONOR)
    kept.update(keep=keep, images=[os.path.relpath(p, mod) for p in images], rest=(height, kind), lens=lens, donors=donors, cloth=cloth,
                names={writer.joaat(b): b for b in bones})
    print(f"the lenses: {len(lens.triangles)} triangles, {len(lens.positions)} points", flush=True)
    shutil.rmtree(mod)


def built(source):
    if not kept:
        prepare(source)
    mod = os.path.join(make.BUILD, "mod")
    shutil.copytree(kept["keep"], mod)
    bright, own, body = kinds[now]
    lens = type(kept["lens"])()
    for k in ("positions", "normals", "uvs", "influences", "triangles"):
        setattr(lens, k, list(getattr(kept["lens"], k)))
    was = list(lens.uvs)
    glow.onto_eye(lens)
    if own:
        lens.uvs = was
    paths = {e: os.path.join(make.at(mod, make.MODELS), f"{make.PIECE}{e}.zdd") for e in glow.ENDS}
    files = {}
    for e, p in paths.items():
        with open(p, "rb") as f:
            files[e] = f.read()
    print(f"{now}:", flush=True)
    pictures = [f"csw_{make.make_id(now)}_{k}" for k in ("colour", "normal")]
    done = glow.graft(files, kept["donors"], lens, (writer, zdd, kept["names"], writer.joaat, make.name64), bright,
                      pictures[0] if own else None, body=body, cloth=kept["cloth"], pictures=pictures)
    for e, p in paths.items():
        with open(p, "wb") as f:
            f.write(done[e])
    return mod, [os.path.join(mod, p) for p in kept["images"]], *kept["rest"]


make.tool, make.from_glb = with_cloth, built
bad = 0
for now in kinds:
    sys.argv = [os.path.join(folder, "make.py"), os.path.abspath(glb), "--name", now, "--out", os.path.join(os.path.abspath(out), re.sub(r'[<>:"/\\|?*]', " ", now) + ".character")]
    bad += make.main()
shutil.rmtree(make.BUILD.rstrip("\\/") + "_kept", ignore_errors=True)
sys.exit(bad)
