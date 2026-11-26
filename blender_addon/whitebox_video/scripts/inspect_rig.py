import json

import bpy

l3 = bpy.data.objects.get("L3")
rig = bpy.data.objects.get("rig")
widgets = sorted(obj.name for obj in bpy.data.objects if obj.name.startswith("WGT-"))
forbidden = sorted(
    obj.name
    for obj in bpy.data.objects
    if obj.type == "MESH" and obj.name.startswith(("L4", "L5"))
)
report = {
    "blender_version": bpy.app.version_string,
    "l3_found": bool(l3 and l3.type == "MESH"),
    "l3_vertices": len(l3.data.vertices) if l3 and l3.type == "MESH" else None,
    "rig_found": bool(rig and rig.type == "ARMATURE"),
    "bone_count": len(rig.data.bones) if rig and rig.type == "ARMATURE" else None,
    "pose_bones": [bone.name for bone in rig.pose.bones] if rig and rig.type == "ARMATURE" else [],
    "widget_objects": widgets,
    "objects": sorted(obj.name for obj in bpy.data.objects),
    "forbidden_objects": forbidden,
    "l3_is_standard_model": bool(l3) and not forbidden,
    "warnings": [
        "This is a read-only structural check; it does not validate IK/FK, motion, or rendering.",
        "The source file may have been saved by a newer Blender version; work on a copy.",
    ],
}
print("WHITEBOX_RIG_JSON=" + json.dumps(report, ensure_ascii=False))