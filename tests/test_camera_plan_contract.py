import importlib.util
import json
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "skill" / "bm-skills" / "tools" / "camera_plan_check.py"
SPEC = importlib.util.spec_from_file_location("camera_plan_check", TOOL)
camera_plan_check = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(camera_plan_check)


def test_legacy_camera_plan_shape_is_accepted_with_unknown_evidence():
    plan = json.loads((ROOT / "tests" / "camera-plan.json").read_text(encoding="utf-8"))
    result = camera_plan_check.check_plan(plan)
    assert result["status"] == "structurally_valid_with_unknowns"
    assert "structure only" in result["check_scope"]
    assert result["execution_fields"] == {"shots": 1, "keys": 2}
    assert "shot_001.freedom" in result["camera_evidence_unknown"]


def test_camera_metadata_can_mix_measured_and_unknown_values():
    plan = {
        "shots": [{
            "shot_id": "S1", "start_frame": 0, "freedom": "rotation_only",
            "focal_mm": "unknown", "focal_status": "unknown",
            "sensor_mm": 36, "principal_point": "unknown", "hfov_deg": 63.2,
            "sensor_mm_source": "datasheet",
        }],
        "keys": [{"frame": 0, "location": [0, -7, 2], "look_at": [0, 0, 1], "lens_mm": 42}],
    }
    result = camera_plan_check.check_plan(plan)
    assert result["status"] == "structurally_valid_with_unknowns"
    assert "structure only" in result["check_scope"]
    assert "S1.focal_mm" in result["camera_evidence_unknown"]


@pytest.mark.parametrize("field,value", [
    ("freedom", "static"),
    ("freedom", []),
    ("sensor_mm", 0),
    ("principal_point", [0.5]),
])
def test_invalid_camera_evidence_is_rejected(field, value):
    plan = {
        "shots": [{"shot_id": "S1", "start_frame": 0, field: value}],
        "keys": [{"frame": 0}],
    }
    with pytest.raises(ValueError):
        camera_plan_check.check_plan(plan)
