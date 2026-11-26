import sys
from pathlib import Path

import bpy

addon_root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(addon_root))
import whitebox_video

arguments = sys.argv[sys.argv.index("--") + 1:]
plan_path, plan_type, output_path = arguments
whitebox_video.register()
scene = bpy.context.scene
scene.whitebox_plan_file = str(Path(plan_path).resolve())
scene.whitebox_project_file = str(Path(output_path).resolve())
result = bpy.ops.whitebox.apply_plan(plan_type=plan_type)
if "CANCELLED" in result:
    raise RuntimeError("Whitebox plan operator cancelled")
bpy.ops.wm.save_as_mainfile(filepath=str(Path(output_path).resolve()))
print("WHITEBOX_PLAN_APPLIED=" + plan_type)
