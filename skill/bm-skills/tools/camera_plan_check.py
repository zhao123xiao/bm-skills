#!/usr/bin/env python3
"""Check CAMERA plan structure without claiming camera or visual acceptance."""

import argparse
import json
import math
from pathlib import Path


UNKNOWN = "unknown"
FREEDOM = {"rotation_only", "translation", "mixed", UNKNOWN}
FOCAL_STATUS = {"measured", "estimated", "refined", UNKNOWN}
SENSOR_SOURCE = {"datasheet", "measured", "assumed", UNKNOWN}


def _number(value, label, *, positive=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{label} must be a finite number or '{UNKNOWN}'")
    if positive and value <= 0:
        raise ValueError(f"{label} must be positive")


def _vector(value, label):
    if not isinstance(value, list) or len(value) != 3:
        raise ValueError(f"{label} must contain three numbers")
    for index, component in enumerate(value):
        _number(component, f"{label}[{index}]")


def check_plan(plan):
    if not isinstance(plan, dict):
        raise ValueError("CAMERA plan must be a JSON object")
    keys = plan.get("keys")
    if not isinstance(keys, list) or not keys:
        raise ValueError("CAMERA plan requires a non-empty keys array")
    for index, key in enumerate(keys):
        label = f"keys[{index}]"
        if not isinstance(key, dict):
            raise ValueError(f"{label} must be an object")
        frame = key.get("frame")
        if isinstance(frame, bool) or not isinstance(frame, int):
            raise ValueError(f"{label}.frame must be an integer")
        for field in ("location", "look_at", "rotation_euler"):
            if field in key:
                _vector(key[field], f"{label}.{field}")
        if "lens_mm" in key:
            _number(key["lens_mm"], f"{label}.lens_mm", positive=True)

    shots = plan.get("shots", [])
    if not isinstance(shots, list):
        raise ValueError("shots must be an array")
    unknown = []
    if not shots:
        unknown.append("shots")
    seen = set()
    for index, shot in enumerate(shots):
        label = f"shots[{index}]"
        if not isinstance(shot, dict):
            raise ValueError(f"{label} must be an object")
        shot_id = shot.get("shot_id")
        if not isinstance(shot_id, str) or not shot_id.strip() or shot_id in seen:
            raise ValueError(f"{label}.shot_id must be non-empty and unique")
        seen.add(shot_id)
        frame = shot.get("start_frame")
        if isinstance(frame, bool) or not isinstance(frame, int):
            raise ValueError(f"{label}.start_frame must be an integer")

        for field in ("freedom", "focal_mm", "focal_status", "sensor_mm",
                      "principal_point", "hfov_deg", "sensor_mm_source"):
            if field not in shot or shot[field] == UNKNOWN:
                unknown.append(f"{shot_id}.{field}")
        if "freedom" in shot and (not isinstance(shot["freedom"], str) or shot["freedom"] not in FREEDOM):
            raise ValueError(f"{label}.freedom has an unsupported value")
        for field in ("focal_mm", "sensor_mm", "hfov_deg"):
            if field in shot and shot[field] != UNKNOWN:
                _number(shot[field], f"{label}.{field}", positive=True)
        if "focal_status" in shot and (
            not isinstance(shot["focal_status"], str) or shot["focal_status"] not in FOCAL_STATUS
        ):
            raise ValueError(f"{label}.focal_status has an unsupported value")
        if "sensor_mm_source" in shot and (
            not isinstance(shot["sensor_mm_source"], str)
            or shot["sensor_mm_source"] not in SENSOR_SOURCE
        ):
            raise ValueError(f"{label}.sensor_mm_source has an unsupported value")
        if "principal_point" in shot and shot["principal_point"] != UNKNOWN:
            point = shot["principal_point"]
            if not isinstance(point, list) or len(point) != 2:
                raise ValueError(f"{label}.principal_point must contain two numbers or '{UNKNOWN}'")
            for axis, value in enumerate(point):
                _number(value, f"{label}.principal_point[{axis}]")

    # B-2（2.1.0 修正）：旧名 pass_with_unknowns 含 "pass" 且退出码 0，会被读成"门通过"。
    # 本检查器只证明**结构合规**，不证明解算正确或视觉通过；状态名不得含 pass。
    return {"status": "structurally_valid_with_unknowns" if unknown else "structurally_valid",
            "check_scope": "structure only; not a gate pass (see SKILL §步骤 3 / frame-audit §7)",
            "camera_evidence_unknown": unknown,
            "execution_fields": {"shots": len(shots), "keys": len(keys)}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    args = parser.parse_args()
    try:
        plan = json.loads(args.plan.read_text(encoding="utf-8-sig"))
        result = check_plan(plan)
    except (OSError, json.JSONDecodeError, ValueError) as error:
        print(json.dumps({"status": "invalid", "error": str(error)}, ensure_ascii=False))
        raise SystemExit(2)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
