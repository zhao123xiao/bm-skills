"""Run with blender --factory-startup -b -P this_file -- tool_path evidence_dir."""

import json
import subprocess
import sys
from pathlib import Path

import bpy


def cube(name, location, dimensions):
    bpy.ops.mesh.primitive_cube_add(size=1, location=location)
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = dimensions
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return obj


def run_audit(tool, evidence, case, config, cuts, frames="0:5", legacy_contact=None,
              require_complete=False, diagnostic=False):
    scene_path = evidence / f"{case}.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(scene_path))
    contact_args = (["--contact", legacy_contact] if legacy_contact is not None else
                    ["--contact-json", str(config)])
    output = evidence / f"{case}.json"
    cmd = [bpy.app.binary_path, "--factory-startup", "-b", str(scene_path),
           "-P", str(tool), "--", "--out", str(output), "--mesh", "L3", "--rig", "rig",
           "--walls", "Wall", "--inside-point", "0,0,1", "--frames", frames,
           *contact_args, "--cut-index0", cuts]
    if require_complete:
        cmd.append("--require-complete")
    if diagnostic:
        cmd.append("--diagnostic")
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    (evidence / f"{case}.log").write_text(
        proc.stdout + proc.stderr, encoding="utf-8")
    report = json.loads(output.read_text(encoding="utf-8")) if output.exists() else None
    log = proc.stdout + proc.stderr
    if report is None:
        assert proc.returncode == 2 and "CONFIG_ERROR " in log
        assert "FRAME_AUDIT " not in log
    else:
        assert report["exit_code"] == proc.returncode
        assert "FRAME_AUDIT " in log
        expected_code = {"pass": 0, "fail": 1}.get(report["audit_status"])
        if report["audit_status"] == "incomplete":
            expected_code = 0 if report["completion_policy"] == "diagnostic" else 3
        assert expected_code == proc.returncode
    return proc.returncode, report


def main():
    args = sys.argv[sys.argv.index("--") + 1:]
    tool, evidence = Path(args[0]).resolve(), Path(args[1]).resolve()
    evidence.mkdir(parents=True, exist_ok=True)

    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    scene = bpy.context.scene
    scene.frame_start, scene.frame_end = 0, 5
    cube("L3", (0, 0, 1), (0.4, 0.4, 1))
    cube("Wall", (10, 0, 2), (0.1, 8, 4))
    support = cube("Support", (0, 0, 0), (2, 2, 0.1))

    arm = bpy.data.armatures.new("Rig")
    rig = bpy.data.objects.new("rig", arm)
    bpy.context.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    bone = arm.edit_bones.new("root")
    bone.head, bone.tail = (0, 0, 1), (0, 0, 2)
    foot = arm.edit_bones.new("foot_anchor")
    foot.head, foot.tail = (1, 0, 1), (1, 0, 2)
    bpy.ops.object.mode_set(mode="OBJECT")
    root_pose = rig.pose.bones["root"]

    for frame in range(6):
        x = frame * 0.1
        support.location.x = x
        support.keyframe_insert(data_path="location", frame=frame)
        support.rotation_euler.z = frame * 0.1
        support.keyframe_insert(data_path="rotation_euler", frame=frame)
        rig.location.x = x
        rig.keyframe_insert(data_path="location", frame=frame)
        rig.rotation_euler.z = frame * 0.1
        rig.keyframe_insert(data_path="rotation_euler", frame=frame)
        root_pose.location.x = 3.0 if frame >= 3 else 0.0
        root_pose.keyframe_insert(data_path="location", frame=frame)

    cfg = evidence / "contact-windows.json"
    cfg.write_text(json.dumps({"windows": [
        {"bone": "foot_anchor", "start_index0": 0, "end_index0": 2,
         "target_object": "Support", "tolerance_m": 0.001},
        {"bone": "foot_anchor", "start_index0": 2, "end_index0": 4,
         "target_object": "Support", "tolerance_m": 0.002},
    ]}, indent=2), encoding="utf-8")

    code, report = run_audit(tool, evidence, "declared-cut", cfg, "3")
    assert code == 0 and report["frame_range"] == [0, 5]
    assert report["source_index0_range"] == [0, 5] and report["audit_status"] == "pass"
    contact = report["gates"]["contact"]
    assert contact["status"] == "pass" and contact["configured_windows"] == 2
    assert report["gates"]["cut_jumps"]["declared_cut_index0"] == [3]
    assert {item["window"] for item in contact["items"]} == {0, 1}
    assert all(item["semantic_state"] == "object_relative" for item in contact["items"])
    assert [item["tolerance_m"] for item in contact["items"]] == [0.001, 0.001, 0.002, 0.002]
    assert all(item["continuity_state"] == "cut_segmented" for item in contact["items"][2:])
    assert all(item["cut_boundaries_index0"] == [3] and item["continuity_exempted"]
               for item in contact["items"][2:])
    assert report["gates"]["cut_jumps"]["items"] == [
        {"between": [2, 3], "to_index0": 3, "distance_m": 3.096, "declared_cut": True}]
    assert [row["source_index0"] for row in report["frames"]] == list(range(6))

    code, legacy = run_audit(tool, evidence, "legacy-windows", cfg, "3",
                             legacy_contact="foot_anchor=0:2,foot_anchor=2:4")
    assert code == 1 and legacy["gates"]["contact"]["configured_windows"] == 2
    assert all(item["semantic_state"] == "world_locked"
               for item in legacy["gates"]["contact"]["items"])

    code, subset = run_audit(tool, evidence, "inspection-subset", cfg, "3", frames="3:5")
    assert code == 0 and subset["source_index0_range"] == [3, 5]
    assert [row["source_index0"] for row in subset["frames"]] == [3, 4, 5]
    assert subset["gates"]["cut_jumps"]["items"][0]["between"] == [2, 3]
    assert [item["window"] for item in subset["gates"]["contact"]["items"]] == [0, 0, 1, 1]
    assert [item["range_status"] for item in subset["gates"]["contact"]["items"]] == [
        "outside_inspection", "outside_inspection", "outside_inspection", "outside_inspection"]

    code, partial = run_audit(tool, evidence, "partially-overlapping-windows", cfg,
                              "3", frames="1:3")
    assert code == 0 and partial["source_index0_range"] == [1, 3]
    assert [item["range_status"] for item in partial["gates"]["contact"]["items"]] == [
        "outside_inspection", "outside_inspection", "outside_inspection", "outside_inspection"]
    assert [item["span_index0"] for item in partial["gates"]["contact"]["items"]] == [
        [0, 2], [0, 2], [2, 4], [2, 4]]

    code, undeclared = run_audit(tool, evidence, "undeclared-cut-at-scope-start",
                                 cfg, "", frames="3:5")
    assert code == 1 and undeclared["gates"]["cut_jumps"]["status"] == "fail"
    assert undeclared["gates"]["cut_jumps"]["items"][0]["between"] == [2, 3]
    assert undeclared["gates"]["cut_jumps"]["items"][0]["declared_cut"] is False

    bad_cfg = evidence / "outside-scene-windows.json"
    bad_cfg.write_text(json.dumps({"windows": [
        {"bone": "root", "start_index0": 6, "end_index0": 7}]}), encoding="utf-8")
    code, bad = run_audit(tool, evidence, "outside-scene", bad_cfg, "")
    assert code == 2 and bad is None

    code, bad_cut = run_audit(tool, evidence, "outside-scene-cut", cfg, "6")
    assert code == 2 and bad_cut is None

    code, bad_range = run_audit(tool, evidence, "malformed-frame-range", cfg, "", frames="1:2:3")
    assert code == 2 and bad_range is None

    code, conflicting_policy = run_audit(tool, evidence, "conflicting-policy", cfg, "3",
                                         require_complete=True, diagnostic=True)
    assert code == 2 and conflicting_policy is None

    empty_cfg = evidence / "empty-contact-windows.json"
    empty_cfg.write_text('{"windows": []}', encoding="utf-8")
    code, empty = run_audit(tool, evidence, "empty-contact", empty_cfg, "3")
    assert code == 3 and empty["gates"]["contact"]["status"] == "unknown"
    assert empty["audit_status"] == "incomplete" and empty["exit_code"] == 3
    assert empty["completion_policy"] == "strict"
    code, empty_strict = run_audit(tool, evidence, "empty-contact-strict", empty_cfg, "3",
                                   require_complete=True)
    assert code == 3 and empty_strict["audit_status"] == "incomplete"
    assert empty_strict["exit_code"] == 3
    code, empty_diagnostic = run_audit(tool, evidence, "empty-contact-diagnostic", empty_cfg, "3",
                                       diagnostic=True)
    assert code == 0 and empty_diagnostic["audit_status"] == "incomplete"
    assert empty_diagnostic["exit_code"] == 0
    assert empty_diagnostic["completion_policy"] == "diagnostic"

    bpy.data.objects["L3"].location.z = -1.0
    code, mixed = run_audit(tool, evidence, "failed-and-unknown", empty_cfg, "3")
    assert code == 1 and mixed["audit_status"] == "fail" and mixed["exit_code"] == 1
    assert mixed["gates"]["floor"]["status"] == "fail"
    assert mixed["gates"]["contact"]["status"] == "unknown"
    bpy.data.objects["L3"].location.z = 1

    scene.frame_start, scene.frame_end = 10, 15
    for frame in range(10, 16):
        x = (frame - 10) * 0.1
        support.location.x = x
        support.keyframe_insert(data_path="location", frame=frame)
        support.rotation_euler.z = (frame - 10) * 0.1
        support.keyframe_insert(data_path="rotation_euler", frame=frame)
        rig.location.x = x
        rig.keyframe_insert(data_path="location", frame=frame)
        rig.rotation_euler.z = (frame - 10) * 0.1
        rig.keyframe_insert(data_path="rotation_euler", frame=frame)
        root_pose.location.x = 3.0 if frame >= 13 else 0.0
        root_pose.keyframe_insert(data_path="location", frame=frame)
    nonzero_cfg = evidence / "nonzero-contact-windows.json"
    nonzero_cfg.write_text(json.dumps({"windows": [
        {"bone": "foot_anchor", "start_index0": 0, "end_index0": 2,
         "target_object": "Support", "tolerance_m": 0.001},
        {"bone": "foot_anchor", "start_index0": 2, "end_index0": 4,
         "target_object": "Support", "tolerance_m": 0.002}]}), encoding="utf-8")
    code, nonzero = run_audit(tool, evidence, "nonzero-scene-origin", nonzero_cfg, "3")
    assert code == 0 and nonzero["frame_range"] == [10, 15]
    assert nonzero["source_index0_range"] == [0, 5]
    assert nonzero["gates"]["cut_jumps"]["items"][0]["between"] == [2, 3]

    print(json.dumps({"blender": bpy.app.version_string, "cases": [
        "moving_support_translation_rotation_two_windows_distinct_tolerances",
        "legacy_cli_repeated_bone_windows",
        "cut_at_first_inspected_frame_uses_predecessor",
        "empty_cut_table_still_detects_first_inspected_jump",
        "contact_window_outside_inspection_but_in_scene",
        "partially_overlapping_contact_window_coverage_label",
        "out_of_scene_contact_range_rejected",
        "out_of_scene_cut_rejected",
        "malformed_frame_range_is_configuration_error",
        "diagnostic_and_require_complete_conflict_rejected",
        "empty_contact_is_unknown_default_and_strict_exit",
        "explicit_diagnostic_allows_incomplete_exit",
        "gate_failure_precedes_unknown_in_mixed_audit",
        "scene_start_zero_and_nonzero",
        "first_and_last_checked_frames",
    ], "evidence_dir": str(evidence)}, indent=2))


if __name__ == "__main__":
    main()
