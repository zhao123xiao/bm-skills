"""Run inside Blender against a disposable in-memory copy of the R2 project."""
import json
import sys
import tempfile
from pathlib import Path

import bpy


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "blender_addon"))
import whitebox_video


def slot_curves(action, slot):
    curves = []
    for layer in action.layers:
        for strip in layer.strips:
            bag = strip.channelbag(slot)
            if bag:
                curves.extend(bag.fcurves)
    return curves


def snapshot(action, slot):
    return {
        (curve.data_path, curve.array_index): tuple(
            (round(point.co.x, 6), round(point.co.y, 7), point.interpolation)
            for point in curve.keyframe_points
        )
        for curve in slot_curves(action, slot)
    }


def curves_for_all_slots():
    result = {}
    for action in bpy.data.actions:
        for slot in action.slots:
            result[(action.name, slot.identifier)] = snapshot(action, slot)
    return result


def run():
    assert bpy.app.version >= (4, 5, 16), bpy.app.version_string
    companion = next(obj for obj in bpy.data.objects if obj.type == "ARMATURE" and "同伴" in obj.name)
    pianist = next(obj for obj in bpy.data.objects if obj.type == "ARMATURE" and "钢琴师" in obj.name)
    bottle = next(obj for obj in bpy.data.objects if "wine bottle" in obj.name.lower())
    bottle_action = bottle.animation_data.action
    bottle_slot = bottle.animation_data.action_slot
    bottle_before = snapshot(bottle_action, bottle_slot)
    companion_action = companion.animation_data.action
    companion_slot = companion.animation_data.action_slot
    companion_before = snapshot(companion_action, companion_slot)
    pianist_before = snapshot(pianist.animation_data.action, pianist.animation_data.action_slot)
    linear_keys_before = sum(point[2] == "LINEAR" for points in companion_before.values() for point in points)
    constant_keys_before = sum(point[2] == "CONSTANT" for points in bottle_before.values() for point in points)

    # Share the target action in memory so the operator must isolate its write.
    dummy = bpy.data.objects.new("Motion isolation shared-action probe", None)
    bpy.context.scene.collection.objects.link(dummy)
    dummy.animation_data_create()
    dummy.animation_data.action = companion_action
    dummy.animation_data.action_slot = companion_slot

    old_stage = bpy.context.scene.whitebox_stage
    old_source = companion.get("whitebox_source")
    bone = companion.pose.bones.get("root") or next(
        item for item in companion.pose.bones
        if not item.name.upper().startswith(("DEF-", "MCH-", "ORG-"))
    )
    with tempfile.TemporaryDirectory(prefix="whitebox-motion-isolation-") as temp_dir:
        temp = Path(temp_dir)
        bpy.context.scene.whitebox_project_file = str(temp / "probe.blend")
        plan_path = temp / "plan.json"
        bpy.context.scene.whitebox_plan_file = str(plan_path)
        invalid_plans = [
            ({"frame": 10001, "bones": {"missing-bone": {"location": [0, 0, 0]}}}, "Pose bone not found"),
            ({"frame": 10001, "bones": {"DEF-spine.006": {"location": [0, 0, 0]}}}, "deform/mechanism/organizational"),
            ({"frame": 10001, "bones": {bone.name: {"location": [0, float("nan"), 0]}}}, "finite numbers"),
        ]
        for invalid_key, message in invalid_plans:
            invalid_plan = {
                "rig": companion.name,
                "keys": [
                    {"frame": 10000, "bones": {bone.name: {"location": list(bone.location)}}},
                    invalid_key,
                ],
            }
            plan_path.write_text(json.dumps(invalid_plan), encoding="utf-8")
            before_invalid = curves_for_all_slots()
            try:
                result = bpy.ops.whitebox.apply_plan(plan_type="MOTION")
            except RuntimeError as error:
                assert message in str(error), error
            else:
                assert result == {"CANCELLED"}, result
            assert curves_for_all_slots() == before_invalid
            assert bpy.context.scene.whitebox_stage == old_stage
            assert companion.get("whitebox_source") == old_source

        plan_path.write_text(json.dumps({
            "rig": companion.name,
            "source": {"case": "R2 in-memory isolation"},
            "keys": [{"frame": 10000, "bones": {bone.name: {"location": list(bone.location)}}}],
        }), encoding="utf-8")
        all_actions_before = curves_for_all_slots()
        assert bpy.ops.whitebox.apply_plan(plan_type="MOTION") == {"FINISHED"}

    all_actions_after = curves_for_all_slots()
    assert all(all_actions_after[key] == value for key, value in all_actions_before.items())
    assert companion.animation_data.action is not companion_action
    assert dummy.animation_data.action is companion_action
    assert companion.animation_data.action_slot.identifier == companion_slot.identifier
    assert snapshot(companion_action, companion_slot) == companion_before
    assert snapshot(bottle_action, bottle_slot) == bottle_before
    assert snapshot(pianist.animation_data.action, pianist.animation_data.action_slot) == pianist_before
    target = snapshot(companion.animation_data.action, companion.animation_data.action_slot)
    changed_paths = {path for path, index in target if target[(path, index)] != companion_before.get((path, index))}
    assert changed_paths <= {f'pose.bones["{bone.name}"].location'}, changed_paths
    assert all(
        target[channel][:len(points)] == points
        for channel, points in companion_before.items()
    )
    added_keys = [point for points in target.values() for point in points if point[0] == 10000]
    assert len(added_keys) == 3, added_keys
    assert linear_keys_before == 132, linear_keys_before
    assert constant_keys_before == 18, constant_keys_before

    report = {
        "result": "PASS",
        "blender_version": bpy.app.version_string,
        "blend_loaded": bpy.data.filepath,
        "saved": False,
        "entrypoint": "bpy.ops.whitebox.apply_plan(plan_type='MOTION')",
        "target_rig": companion.name,
        "target_slot": companion.animation_data.action_slot.identifier,
        "shared_action_copied": True,
        "invalid_later_bone_forbidden_bone_and_value_cancelled_without_curve_mutation": True,
        "all_preexisting_action_slots_unchanged": True,
        "new_key_frame": 10000,
        "new_location_key_count": len(added_keys),
        "companion_linear_keys_before": linear_keys_before,
        "bottle_constant_keys_before": constant_keys_before,
        "companion_source_action_unchanged": True,
        "pianist_action_unchanged": True,
        "bottle_action_unchanged": True,
        "existing_interpolation_preserved": True,
    }
    output = Path(sys.argv[sys.argv.index("--") + 1])
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    bpy.data.objects.remove(dummy, do_unlink=True)
    print("MOTION_ISOLATION_RESULT=" + json.dumps(report, ensure_ascii=False))


whitebox_video.register()
try:
    run()
finally:
    whitebox_video.unregister()
