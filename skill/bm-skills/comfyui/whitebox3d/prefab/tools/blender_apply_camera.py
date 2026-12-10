# -*- coding: utf-8 -*-
"""blender_apply_camera.py — 把 camera-plan.json 落到 Blender 场景（无 MCP 时的等效实现）

用法（headless）：
  blender -b <in.blend> -P blender_apply_camera.py -- --plan camera-plan.json --shot S01 --out <out.blend>

行为
- 读 plan.shots[] 里该 shot 的 focal_mm / sensor_mm / hfov_deg / freedom
- 建/复用相机 WB_CAM：sensor_fit=HORIZONTAL、sensor_width=36、lens=focal_mm
- 按 plan.keys[] 打关键帧（frame / position / rotation_euler_deg / lens_mm）
- 若 plan 里没有 keys，只设相机参数不改位置
- 打印 APPLIED 摘要（供节点解析）

注意（台账 3.3）：正式交付路径是 `camera_plan_check.py` → MCP `apply_blender_plan`；
本脚本是**等效离线实现**，字段一一对应，产出必须同样过 camera_plan_check 与 Q0。
"""
import argparse
import json
import os
import sys
from math import radians

import bpy
from mathutils import Vector


def parse_args():
    argv = sys.argv
    argv = argv[argv.index("--") + 1:] if "--" in argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", required=True)
    ap.add_argument("--shot", default="")
    ap.add_argument("--out", default="")
    ap.add_argument("--camera-name", default="WB_CAM")
    return ap.parse_args(argv)


def ensure_camera(name):
    cam = bpy.data.objects.get(name)
    if cam is None:
        data = bpy.data.cameras.new(name)
        cam = bpy.data.objects.new(name, data)
        bpy.context.scene.collection.objects.link(cam)
    cam.data.sensor_fit = "HORIZONTAL"
    cam.data.sensor_width = 36.0
    bpy.context.scene.camera = cam
    return cam


def main():
    a = parse_args()
    plan = json.load(open(a.plan, encoding="utf-8"))
    shots = plan.get("shots", [])
    shot = None
    for s in shots:
        if not a.shot or str(s.get("shot_id")) == str(a.shot):
            shot = s
            break
    if shot is None:
        raise SystemExit(f"plan 里找不到 shot={a.shot}")

    cam = ensure_camera(a.camera_name)
    # 焦距 / 传感器
    if shot.get("focal_mm") not in (None, "unknown"):
        cam.data.lens = float(shot["focal_mm"])
    if shot.get("sensor_mm") not in (None, "unknown"):
        cam.data.sensor_width = float(shot["sensor_mm"])
    elif shot.get("hfov_deg") not in (None, "unknown") and cam.data.lens > 0:
        pass  # 以 focal 为准；hfov 仅校验用

    keys = [k for k in plan.get("keys", []) if "frame" in k]
    if keys:
        for k in keys:
            f = int(k["frame"]) + 1          # plan 帧号 0-based → Blender frame_start=1 起
            bpy.context.scene.frame_set(f)
            if k.get("position"):
                cam.location = Vector([float(x) for x in k["position"]])
            if k.get("rotation_euler_deg"):
                cam.rotation_mode = "XYZ"
                cam.rotation_euler = tuple(radians(float(x)) for x in k["rotation_euler_deg"])
            cam.keyframe_insert(data_path="location", frame=f)
            cam.keyframe_insert(data_path="rotation_euler", frame=f)
            if k.get("lens_mm"):
                cam.data.lens = float(k["lens_mm"])
                cam.data.keyframe_insert(data_path="lens", frame=f)
        # 线性插值（避免过冲；台账 E8：少键 + 回报播放）
        # Blender 4.4+/5.x 用 slotted actions：fcurves 在 layers→strips→channelbags 里
        def _iter_fcurves(action):
            if action is None:
                return []
            fcs = []
            if hasattr(action, "fcurves"):
                try:
                    fcs.extend(list(action.fcurves))
                except Exception:
                    pass
            for layer in getattr(action, "layers", []) or []:
                for strip in getattr(layer, "strips", []) or []:
                    for bag in getattr(strip, "channelbags", []) or []:
                        fcs.extend(list(getattr(bag, "fcurves", []) or []))
            return fcs

        if cam.animation_data and cam.animation_data.action:
            for fc in _iter_fcurves(cam.animation_data.action):
                for kp in fc.keyframe_points:
                    kp.interpolation = "LINEAR"

    bpy.context.scene.frame_set(int(keys[0]["frame"]) + 1 if keys else 1)
    summary = {
        "camera": cam.name, "shot": shot.get("shot_id"),
        "focal_mm": shot.get("focal_mm"), "sensor_mm": shot.get("sensor_mm"),
        "hfov_deg": shot.get("hfov_deg"), "freedom": shot.get("freedom"),
        "focal_status": shot.get("focal_status"), "sensor_mm_source": shot.get("sensor_mm_source"),
        "keys": len(keys), "blend_in": bpy.data.filepath,
    }
    print("APPLIED " + json.dumps(summary, ensure_ascii=False))

    if a.out:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(a.out))
        print("SAVED", a.out)


if __name__ == "__main__":
    main()
