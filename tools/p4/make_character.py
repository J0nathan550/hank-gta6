"""VicePeds' make.py with Hank's higher detail setting (its own default is 24,000 / 14,000 / 5,000 triangles).
  python make_character.py <importer app folder> <Hank.glb> <out.character> <close> <middle> <far>   (after: . env.sh)"""
import os
import sys

app, glb, out, *tri = sys.argv[1:]
folder = os.path.join(app, "tools", "characters")
sys.path.insert(0, folder)
import make  # noqa: E402

tool = make.tool


def with_detail(args, **k):
    if os.path.basename(args[0]) == "build.py":
        args = [*args, "--triangles", *tri]
    return tool(args, **k)


make.tool = with_detail
sys.argv = [os.path.join(folder, "make.py"), os.path.abspath(glb), "--name", "Hank", "--out", os.path.abspath(out)]
make.main()
