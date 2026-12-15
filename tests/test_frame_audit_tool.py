"""Executable gate regression: the tool must keep the audited failure detectable.

These are contract/regression checks; real Blender integration runs are recorded
in frame-audit.md §6.1 (real corridor + rotated-wall synthetic case).
"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "skill" / "bm-skills" / "tools" / "frame_audit.py"
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "frame-gate-expected.json"


def test_frame_audit_tool_compiles_and_has_gate_contract():
    compile(TOOL.read_text(encoding="utf-8"), str(TOOL), "exec")
    text = TOOL.read_text(encoding="utf-8")
    for token in ("--wall-tol", "--floor-tol", "--contact-tol", "--jump-tol",
                  "--cut-index0", "CONFIG_ERROR", "max_deviation_m",
                  "--contact-json", "scene.frame_start", "semantic_state",
                  '"unknown" if (not windows or any(x["tolerance_m"] is None', "--require-complete",
                  "--diagnostic", '"strict"', '"diagnostic"',
                  '3 if incomplete and not args.diagnostic else 0',
                  "inside point", "scope", "exit_code", "read_only"):
        assert token in text, f"frame_audit.py missing {token}"
    assert "T1-T5" in text or "T1–T5" in text


def test_audited_failure_fixture_stays_detectable():
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    gates = data["gates"]
    assert gates["wall"]["status"] == "fail"
    assert gates["wall"]["frames"] == 134
    assert gates["wall"]["max_m"] == 0.16
    assert gates["floor"]["status"] == "fail" and gates["floor"]["max_m"] >= 0.0166
    rows = {(i["bone"], i["endpoint"]): i for i in gates["contact"]["items"]}
    assert rows[("foot_ik.L", "head")]["max_deviation_m"] == 0.4459
    assert rows[("foot_ik.R", "tail")]["max_deviation_m"] == 0.3878
    assert all(i["fail"] for i in gates["contact"]["items"])
    assert gates["cut_jumps"]["status"] == "pass"
    assert gates["cut_jumps"]["declared_cut_index0"] == [32, 98, 138]
    assert all(i["declared_cut"] for i in gates["cut_jumps"]["items"])
    assert data["exit_code"] == 1


def test_scope_text_is_not_overclaimed():
    text = (ROOT / "skill" / "bm-skills" / "references" / "frame-audit.md").read_text(encoding="utf-8")
    assert "自动化边界" in text
    assert "脚本 pass ≠ T1–T5 通过" in text
    assert "Q0/Q1" in text and "T1 场景/相机" in text and "人工" in text


def test_contact_and_time_evidence_documents_algorithm_boundaries():
    refs = ROOT / "skill" / "bm-skills" / "references"
    text = (refs / "contact-and-time-evidence.md").read_text(encoding="utf-8")
    assert "object-relative" in text
    assert "left-closed" in text
    assert "outside_inspection" in text
    assert "代理" in text and "unknown" in text
    assert "TimeRange" in text


def test_blender_case_covers_real_scene_execution():
    case = (Path(__file__).parent / "blender_contact_timeline_case.py").read_text(encoding="utf-8")
    for token in ("scene.frame_start, scene.frame_end = 0, 5", "start_index0", "target_object", "tolerance_m",
                  "declared_cut_index0", "outside_inspection", "audit_status", "source_index0_range"):
        assert token in case
    compile(case, "blender_contact_timeline_case.py", "exec")
