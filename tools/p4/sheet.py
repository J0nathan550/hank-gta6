"""Full model over game version: python sheet.py <picture folder>"""
import pathlib
import sys
from PIL import Image, ImageDraw
d = pathlib.Path(sys.argv[1])
for part, names in (("body", ("front", "back", "left")), ("detail", ("face", "hand", "chest"))):
    s = Image.new("RGB", (2100, 1576))
    for i, n in enumerate(names):
        for k, w in enumerate(("full", "game")):
            im = Image.open(d / f"{w}_{n}.png").convert("RGB").resize((700, 788))
            if not i:
                ImageDraw.Draw(im).text((8, 6), "original, full detail" if w == "full" else "game version", fill="white")
            s.paste(im, (i * 700, k * 788))
    s.save(d / f"game_vs_full_{part}.png")
