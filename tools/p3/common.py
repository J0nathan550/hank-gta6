"""Shared by the P3 scripts: the game skeleton, Hank's joints and small matrix helpers.

Work space: metres, Z up, facing -Y, own left = +X, floor at z = 0.
Game space (GLB): metres, Y up, facing +Z, floor at y = FEET_Y.
"""
import json
import os

import numpy as np

FEET_Y = -1.016
SKELETON = os.path.join(os.environ["APP"], "importer", "data", "skeleton_male.json")   # APP: see tools/README.md

# Jason, from an own copy of the game (metapeds_player.rpf / metapeds_f.rpf), measured on the meshes:
JASON_SCALP = 0.8162029981613159       # player_story000_01_head_mr1_cau_000_m, highest vertex, no hair
JASON_BARE_SOLE = -1.0009840726852417  # feet_mr1_000_nude_full_tattooprojection, lowest vertex
JASON_HEIGHT = JASON_SCALP - FEET_Y    # shoes on the game's floor level to scalp: Hank wears boots too

FINGERS = {"index": 1, "middle": 2, "ring": 3, "pinky": 4}


def g2w(p):
    p = np.asarray(p, float)
    return np.stack([p[..., 0], -p[..., 2], p[..., 1] - FEET_Y], -1)


def w2g(p):
    p = np.asarray(p, float)
    return np.stack([p[..., 0], p[..., 2] + FEET_Y, -p[..., 1]], -1)


def trs(b):
    x, y, z, w = b["r"]
    R = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                  [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                  [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
    m = np.eye(4)
    m[:3, :3] = R * np.array(b.get("s") or [1, 1, 1])
    m[:3, 3] = b["t"]
    return m


def game_skeleton():
    d = json.load(open(SKELETON, encoding="utf-8"))
    world = []
    for b in d["bones"]:
        m = trs(b)
        world.append(world[b["p"]] @ m if b["p"] >= 0 else m)
    return d["bones"], np.array(world)


def unit(v):
    return v / np.linalg.norm(v)


def align(a, b):
    """Smallest turn that takes direction a to b."""
    a, b = unit(a), unit(b)
    v, c = np.cross(a, b), float(a @ b)
    K = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + K + K @ K / (1 + c)


def frame(d, side):
    """Turn whose first axis is d and whose second lies as near SIDE as it can."""
    x = unit(d)
    y = unit(side - (side @ x) * x)
    return np.stack([x, y, np.cross(x, y)], 1)


def degrees(R):
    return float(np.degrees(np.arccos(np.clip((np.trace(R) - 1) / 2, -1, 1))))
