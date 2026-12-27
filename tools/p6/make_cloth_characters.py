"""VicePeds' make.py for the cloth test: Hank with points tied to moving cloth, once per set of ties, under several names.
  python make_cloth_characters.py <importer app folder> <Hank.glb> <out folder> <close> <middle> <far> <ties.json> <name> [<name>...]
  python make_cloth_characters.py <importer app folder> <Hank.glb> <out folder> <close> <middle> <far> robe <name>
(after: . env.sh). The slow part, building the model, is done once; the other names get copies of it.

`robe` makes the strictest control: a new character on Hank's skeleton who wears the game's own clothes, among them its bathrobe,
whose belt and sleeves are moving cloth. Model, map entry and cloth are the game's files; Hank's model is in the file but not worn.
"""
import os
import re
import shutil
import sys

app, glb, out, close, middle, far, ties, *names = sys.argv[1:]
here = os.path.dirname(os.path.abspath(__file__))
folder = os.path.join(app, "tools", "characters")
sys.path.insert(0, folder)
import make  # noqa: E402

tool, from_glb = make.tool, make.from_glb
kept = {}
# What the game's list of clothes names for the bathrobe: its model and four pictures, then two values of its material and the
# plain one for a third, which the tank top has and the bathrobe has not. The stock outfit's tank top is the slot it goes into.
ROBE = "jacketrobe_mr1_001_regular_c_hl_long_full"
PICTURES = ("9d9f88237296672e", "139e9109fcbe4bb3", "be37f07e4a48656f")
VALUES = {"0x1A271DE4": "8a8cd967d0fa2fca", "0x1D543995": "f592f4a19200d517", "0x46E1A048": "e038ff28cb5bf413"}
TOP, TOP_BASE = "DF3C7B22", "C3774A65"


def with_cloth(args, **k):
    if os.path.basename(args[0]) == "build.py":
        args = [os.path.join(here, "cloth_model.py"), app, os.path.abspath(ties), *args[1:], "--triangles", close, middle, far]
    said = tool(args, **k)
    if os.path.basename(args[0]) == "cloth_model.py":
        print("\n".join(x for x in said.splitlines() if "tied to cloth" in x or "added part" in x or "points," in x), flush=True)
    return said


def plain(args, **k):
    return tool([*args, "--triangles", close, middle, far] if os.path.basename(args[0]) == "build.py" else args, **k)


def once(source):
    """The built files, kept beside make.py's own folder, which it empties for every character."""
    keep = make.BUILD.rstrip("\\/") + "_kept"
    if not kept:
        mod, images, height, kind = from_glb(source)
        shutil.rmtree(keep, ignore_errors=True)
        shutil.copytree(mod, keep)
        kept.update(images=[os.path.relpath(p, mod) for p in images], rest=(height, kind))
        return mod, images, height, kind
    mod = os.path.join(make.BUILD, "mod")
    shutil.copytree(keep, mod)
    return mod, [os.path.join(mod, p) for p in kept["images"]], *kept["rest"]


def robe(src, dst, new, *_):
    """The stock outfit as it is, but for new ids (as outfit.py gives them) and the bathrobe in place of the tank top."""
    o = make.outfit
    with open(src, encoding="utf-8") as f:
        s = f.read()
    ids, changed = [], []

    def record(m):
        r = m[0]
        i = re.search(r"<_0x65121749>0x([0-9A-F]{8})<", r)[1]
        ids.append(i)
        if i in (TOP, TOP_BASE):
            model = make.name64(ROBE).to_bytes(8, "little").hex()
            r = o.images(r, (model, *PICTURES)) if i == TOP else r.replace(re.search(r'<_0x41ACF8EB hex="1">([0-9a-f]{16})<', r)[1], model)
            for name, value in VALUES.items():
                r = re.sub(rf'(<_0x6098A50E>{name}</_0x6098A50E>\s*<_0x063FA3F2 type="\w+">\s*<_0x7DEBA6F8 hex="1">)[0-9a-f]{{16}}', rf"\g<1>{value}", r)
            changed.append(r.count(model))
        return r
    s = re.sub(rf"^(?:{re.escape(o.KIT)}|{re.escape(o.OUTFIT)})$.*?^        </Item>$", record, s, flags=re.S | re.M)
    if len(ids) != 46 or len(set(ids)) != 46 or changed != [1, 2]:
        raise make.Stop(f"The stock outfit isn't as expected: {len(ids)} records, {changed}")
    own = {i: f"{o.joaat(f'{new}_{i}'):08X}" for i in ids}
    s = re.sub(r"(<_0x(?:65121749|080EEC39)>0x)([0-9A-F]{8})<", lambda m: m[1] + own.get(m[2], m[2]) + "<", s)
    with open(dst, "w", encoding="utf-8", newline="\n") as f:
        f.write(s)


make.tool, make.from_glb = plain if ties == "robe" else with_cloth, once
if ties == "robe":
    make.outfit.main = robe
bad = 0
for name in names:
    sys.argv = [os.path.join(folder, "make.py"), os.path.abspath(glb), "--name", name, "--out", os.path.join(os.path.abspath(out), name + ".character")]
    bad += make.main()
shutil.rmtree(make.BUILD.rstrip("\\/") + "_kept", ignore_errors=True)
sys.exit(bad)
