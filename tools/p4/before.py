"""Pictures of the full model. blender --background --factory-startup work/Hank_work.blend --python tools/p4/before.py -- work/pictures"""
import os
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from look import at_game_scale, pictures  # noqa: E402

at_game_scale(bpy.context.scene["hank_scale"])
bpy.data.objects["HankGameSkeleton"].hide_render = True
pictures(sys.argv[-1], "full")
