"""Determinism and change sensitivity for the Blender scene-state signature."""
import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "skill" / "bm-skills" / "tools" / "scene_state.py"


def blender_exe():
    configured = os.environ.get("BLENDER_EXE")
    candidates = [configured, shutil.which("blender"),
                  r"D:\3D-test\deps\blender-4.5.16\Blender Foundation\Blender 4.5\blender.exe"]
    return next((Path(item) for item in candidates if item and Path(item).is_file()), None)


def run_blender(exe, *args):
    return subprocess.run([str(exe), "--background", *map(str, args)], capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=180)


def signature(exe, blend, out_dir, tag):
    state, audit = out_dir / f"{tag}.json", out_dir / f"{tag}.audit.json"
    result = run_blender(exe, blend, "--python", TOOL, "--", "--output", state, "--audit", audit,
                         "--environment", "Environment", "--exclude-collection", "Characters")
    assert result.returncode == 0, result.stdout + result.stderr
    document = json.loads(state.read_text(encoding="utf-8"))
    audit_doc = json.loads(audit.read_text(encoding="utf-8"))
    timeline = document["state"]["timeline"]
    assert document["protocol"] == "bm-scene-state/1.0"
    assert timeline["frame_count"] == len(timeline["frame_indices"])
    assert timeline["frame_indices"] == list(range(timeline["frame_start"],
                                                      timeline["frame_end"] + 1,
                                                      timeline["frame_step"]))
    assert timeline["frame_count"] == len(timeline["frame_indices"]) == len(document["state"]["frames"])
    assert timeline["frame_indices"] == [row["frame"] for row in document["state"]["frames"]]
    assert timeline["fps_num"] > 0 and timeline["fps_den"] > 0
    assert audit_doc["scene_state_file_sha256"] == hashlib.sha256(state.read_bytes()).hexdigest()
    assert audit_doc["scene_signature"] == document["scene_signature"]
    return document["scene_signature"], audit_doc["source_blend_sha256"]


@pytest.mark.skipif(blender_exe() is None, reason="Blender executable not available")
def test_blender_signature_is_deterministic_scoped_and_change_sensitive(tmp_path):
    exe = blender_exe()
    fixture = tmp_path / "make_cases.py"
    script = '''
import bpy, sys
from pathlib import Path
out = Path(sys.argv[sys.argv.index("--") + 1])
def clean():
    bpy.ops.object.select_all(action="SELECT"); bpy.ops.object.delete(use_global=False)
    for c in list(bpy.data.collections):
        if c.name != "Collection": bpy.data.collections.remove(c)
    env = bpy.data.collections.get("Environment") or bpy.data.collections.new("Environment")
    chars = bpy.data.collections.get("Characters") or bpy.data.collections.new("Characters")
    scene = bpy.context.scene
    if env.name not in scene.collection.children: scene.collection.children.link(env)
    if chars.name not in scene.collection.children: scene.collection.children.link(chars)
    scene.frame_start, scene.frame_end, scene.frame_step = 1, 3, 1
    bpy.ops.mesh.primitive_cube_add(location=(0,0,0)); wall=bpy.context.object; wall.name="Wall"
    for c in list(wall.users_collection): c.objects.unlink(wall)
    env.objects.link(wall)
    bpy.ops.object.camera_add(location=(0,-6,2)); cam=bpy.context.object; cam.name="MainCamera"; scene.camera=cam
    for c in list(cam.users_collection): c.objects.unlink(cam)
    env.objects.link(cam)
    bpy.ops.mesh.primitive_cube_add(location=(0,0,2)); person=bpy.context.object; person.name="Person"
    for c in list(person.users_collection): c.objects.unlink(person)
    chars.objects.link(person)
    bpy.ops.object.light_add(type="AREA", location=(1,-2,3)); light=bpy.context.object; light.name="Key"
    for c in list(light.users_collection): c.objects.unlink(light)
    env.objects.link(light)
    return wall, cam, person, light
for kind in ("base", "repeat", "character", "camera", "geometry", "occlusion", "light", "timeline"):
    wall, cam, person, light = clean()
    scene=bpy.context.scene
    if kind == "character": person.location.x=9
    if kind == "camera": cam.location.x=0.5
    if kind == "geometry": wall.scale.x=1.5
    if kind == "occlusion": wall.location.y=0.5
    if kind == "light": light.data.energy=700
    if kind == "timeline": scene.frame_end=4
    bpy.ops.wm.save_as_mainfile(filepath=str(out / f"{kind}.blend"))
'''
    result = run_blender(exe, "--python-expr", "exec(" + repr(script) + ")", "--", tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr

    base, base_file_hash = signature(exe, tmp_path / "base.blend", tmp_path, "base")
    base_doc = json.loads((tmp_path / "base.json").read_text(encoding="utf-8"))
    assert base_doc["state"]["timeline"] == {
        "frame_start": 1, "frame_end": 3, "frame_step": 1, "frame_count": 3,
        "fps_num": 24, "fps_den": 1, "frame_indices": [1, 2, 3]}
    repeated, repeat_file_hash = signature(exe, tmp_path / "repeat.blend", tmp_path, "repeat")
    assert base == repeated
    assert base_file_hash != repeat_file_hash  # source bytes are audited, never part of the signature
    assert base == signature(exe, tmp_path / "character.blend", tmp_path, "character")[0]
    for variant in ("camera", "geometry", "occlusion", "light", "timeline"):
        changed, _ = signature(exe, tmp_path / f"{variant}.blend", tmp_path, variant)
        assert base != changed, variant
    timeline = json.loads((tmp_path / "timeline.json").read_text(encoding="utf-8"))["state"]["timeline"]
    assert timeline["frame_count"] == 4 and timeline["frame_indices"] == [1, 2, 3, 4]
