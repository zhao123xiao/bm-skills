"""Write explicit delivery resolution into a copy of a whitebox project."""

import sys
from pathlib import Path

import bpy

arguments = sys.argv[sys.argv.index("--") + 1:]
width, height, percent, output_path = arguments
width, height, percent = int(width), int(height), int(percent)

if width % 2 or height % 2:
    raise RuntimeError("delivery width and height must be even for H.264")
if min(width, height) < 1080:
    raise RuntimeError("short edge must be at least 1080 pixels")

scene = bpy.context.scene
scene.render.resolution_x = width
scene.render.resolution_y = height
scene.render.resolution_percentage = percent
scene.render.pixel_aspect_x = 1.0
scene.render.pixel_aspect_y = 1.0

output = Path(output_path).resolve()
output.parent.mkdir(parents=True, exist_ok=True)
bpy.ops.wm.save_as_mainfile(filepath=str(output))
print(f"WHITEBOX_RENDER_SIZE={width}x{height}@{percent}")