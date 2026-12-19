#!/usr/bin/env python3
"""Build a read-only per-shot handoff and review eligibility summary."""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

SHA256 = re.compile(r"^[0-9a-fA-F]{64}$")
PASS_VERDICTS = {"pass_within_tolerance", "pass_with_predictions"}
REVIEW_PROTOCOL = "bm-ai-frame-review/1.2"
GATES = ("Q0", "Q1")
GATE_NAMES = {"Q0": {"Q0", "Q0_scene"}, "Q1": {"Q1", "Q1_character"}}


def _read_json(path: str | Path) -> dict:
    value = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"JSON object required: {path}")
    return value


def _load(path: str | Path) -> dict:
    value = _read_json(path)
    if not isinstance(value, dict) or not isinstance(value.get("shots"), list):
        raise ValueError("input must be an object with a shots array")
    return value


def _valid_sha(value) -> bool:
    return isinstance(value, str) and SHA256.fullmatch(value) is not None


def _receipt(candidate: dict, gate: str, input_dir: Path) -> dict | None:
    receipts = candidate.get("receipts", {})
    value = receipts.get(gate) if isinstance(receipts, dict) else None
    if isinstance(value, str):
        path = Path(value)
        value = _read_json(path if path.is_absolute() else input_dir / path)
    return value if isinstance(value, dict) else None


def _is_new_receipt(receipt: dict) -> bool:
    required = {"protocol", "candidate_id", "scene_signature", "review_gate", "verdict",
                "hard_block", "coverage", "frames_expected", "frames_reviewed",
                "source_video_sha256", "shots_sha256", "whitebox_video_sha256", "manifest_sha256"}
    return required <= receipt.keys() and receipt.get("protocol") == REVIEW_PROTOCOL


def _receipt_validation_issues(receipt: dict, gate: str) -> list[str]:
    if receipt.get("formal_eligibility") == "ineligible":
        return [f"{gate} formal_eligibility is explicitly ineligible"]
    if "record_validation" in receipt or "candidate_evidence_status" in receipt:
        issues = []
        if receipt.get("record_validation") != "passed":
            issues.append(f"{gate} record_validation is not passed")
        if (receipt.get("candidate_evidence_status") != "verified" or
                ("candidate_evidence_verified" in receipt and receipt["candidate_evidence_verified"] is not True)):
            issues.append(f"{gate} candidate evidence status is not verified")
        if receipt.get("formal_eligibility") != "eligible":
            issues.append(f"{gate} formal_eligibility is not eligible")
        return issues
    if receipt.get("formal_eligibility") not in (None, "eligible"):
        return [f"{gate} legacy formal_eligibility is invalid"]
    if receipt.get("candidate_evidence_verified") is not True:
        return [f"{gate} legacy receipt has no verified scene snapshot/shot-map evidence"]
    return []


def _receipt_issues(candidate: dict, gate: str, receipt: dict | None,
                    candidate_ids: set[str], handoff: dict, shot: dict) -> list[str]:
    if receipt is None:
        return [f"{gate} receipt missing"]
    if not _is_new_receipt(receipt):
        return [f"{gate} receipt is legacy; visible for continuity, not formal"]
    issues = []
    if receipt.get("review_gate") not in GATE_NAMES[gate]:
        issues.append(f"{gate} review_gate mismatch")
    allowed_ids = {candidate.get("candidate_id")} if gate == "Q1" else candidate_ids
    if receipt.get("candidate_id") not in allowed_ids:
        issues.append(f"{gate} candidate_id is not allowed for this candidate")
    sig = receipt.get("scene_signature")
    if not _valid_sha(sig) or sig != candidate.get("scene_signature"):
        issues.append(f"{gate} scene_signature invalid or mismatched")
    for field in ("scene_signature", "source_video_sha256", "whitebox_video_sha256", "manifest_sha256"):
        if not _valid_sha(receipt.get(field)):
            issues.append(f"{gate} {field} invalid")
    for field in ("source_video_sha256", "shots_sha256"):
        expected_hash = handoff.get(field)
        if not _valid_sha(expected_hash):
            issues.append(f"handoff {field} missing or invalid")
        elif receipt.get(field) != expected_hash:
            issues.append(f"{gate} {field} differs from handoff")
    expected_frames = shot.get("frames_expected")
    if (isinstance(expected_frames, bool) or not isinstance(expected_frames, int) or expected_frames < 1):
        issues.append("shot frames_expected missing or invalid")
    elif receipt.get("frames_expected") != expected_frames:
        issues.append(f"{gate} frames_expected differs from shot")
    registered_renders = candidate.get("review_render_sha256", {})
    expected_render = registered_renders.get(gate) if isinstance(registered_renders, dict) else None
    if not _valid_sha(expected_render):
        issues.append(f"candidate {gate} review_render_sha256 missing or invalid")
    elif receipt.get("whitebox_video_sha256") != expected_render:
        issues.append(f"{gate} whitebox_video_sha256 differs from candidate review render")
    issues.extend(_receipt_validation_issues(receipt, gate))
    if not _valid_sha(receipt.get('scene_state_file_sha256')):
        issues.append(f'{gate} has no verified scene snapshot/shot-map evidence')
    if receipt.get("hard_block") is not False:
        issues.append(f"{gate} hard_block is not false")
    if receipt.get("verdict") not in PASS_VERDICTS:
        issues.append(f"{gate} verdict is not an accepted pass")
    expected, reviewed, coverage = (receipt.get("frames_expected"),
                                    receipt.get("frames_reviewed"), receipt.get("coverage"))
    if (isinstance(expected, bool) or not isinstance(expected, int) or expected < 1 or
            isinstance(reviewed, bool) or not isinstance(reviewed, int) or reviewed != expected):
        issues.append(f"{gate} frame coverage is incomplete")
    if (isinstance(coverage, bool) or not isinstance(coverage, (float, int)) or
            coverage != 1.0):
        issues.append(f"{gate} coverage is not 1.0")
    if gate == "Q1":
        if not _valid_sha(receipt.get("actor_scope_sha256")):
            issues.append("Q1 actor_scope_sha256 missing or invalid")
    return issues


def _candidate_lineage(candidate: dict, candidates: dict[str, dict]) -> set[str]:
    lineage = {candidate["candidate_id"]}
    parent_id = candidate.get("parent_candidate_id")
    while parent_id:
        if parent_id in lineage:
            raise ValueError(f"candidate parent cycle at {parent_id}")
        parent = candidates.get(parent_id)
        if parent is None:
            break
        if parent.get("scene_signature") != candidate.get("scene_signature"):
            break
        lineage.add(parent_id)
        parent_id = parent.get("parent_candidate_id")
    return lineage


def _task_plan(shot: dict) -> tuple[list[dict], list[str]]:
    tasks = shot.get("tasks", [])
    if not isinstance(tasks, list):
        raise ValueError(f"shot {shot.get('shot_id')}: tasks must be an array")
    by_id = {task.get("id"): task for task in tasks if isinstance(task, dict) and task.get("id")}
    blockers = [b for b in shot.get("m0", {}).get("blockers", [])
                if isinstance(b, dict) and b.get("resolved") is not True]
    frozen = {task_id for blocker in blockers for task_id in blocker.get("blocks", [])}
    changed = True
    while changed:
        changed = False
        for task_id, task in by_id.items():
            if task_id not in frozen and any(dep in frozen for dep in task.get("depends_on", [])):
                frozen.add(task_id)
                changed = True
    plan = []
    for task_id, task in by_id.items():
        plan.append({"task_id": task_id, "owner": task.get("owner"),
                     "state": "frozen_by_m0" if task_id in frozen else "dispatchable"})
    return plan, sorted(frozen)


def summarize(data: dict, input_dir: str | Path = ".") -> dict:
    input_dir = Path(input_dir)
    summaries = []
    for shot in data["shots"]:
        if not isinstance(shot, dict) or not shot.get("shot_id"):
            raise ValueError("each shot requires shot_id")
        pending = shot.get("m0", {}).get("blockers", [])
        if not isinstance(pending, list) or any(not isinstance(b, dict) for b in pending):
            raise ValueError("M0 blockers must be an array of objects")
        task_plan, frozen = _task_plan(shot)
        blockers = [b for b in shot.get("m0", {}).get("blockers", [])
                    if isinstance(b, dict) and b.get("resolved") is not True]
        candidates_out = []
        candidates = shot.get("candidates", [])
        candidates_by_id = {item.get("candidate_id"): item for item in candidates
                            if isinstance(item, dict) and item.get("candidate_id")}
        for candidate in candidates:
            if not isinstance(candidate, dict) or not candidate.get("candidate_id"):
                raise ValueError(f"shot {shot['shot_id']}: candidate requires candidate_id")
            receipts = {gate: _receipt(candidate, gate, input_dir) for gate in GATES}
            lineage = _candidate_lineage(candidate, candidates_by_id)
            issues = {gate: _receipt_issues(candidate, gate, receipts[gate], lineage, data, shot)
                      for gate in GATES}
            if all(receipts[g] and _is_new_receipt(receipts[g]) for g in GATES):
                if receipts["Q0"].get("scene_signature") != receipts["Q1"].get("scene_signature"):
                    issues["Q1"].append("Q0/Q1 scene_signature differs")
                if receipts["Q0"].get("source_video_sha256") != receipts["Q1"].get("source_video_sha256"):
                    issues["Q1"].append("Q0/Q1 source_video_sha256 differs")
                if receipts["Q0"].get("shots_sha256") != receipts["Q1"].get("shots_sha256"):
                    issues["Q1"].append("Q0/Q1 shots_sha256 differs")
                for field in ("frames_expected", "frames_reviewed", "coverage", "exposure_sha256"):
                    if receipts["Q0"].get(field) != receipts["Q1"].get(field):
                        issues["Q1"].append(f"Q0/Q1 {field} differs")
            formal = (candidate.get("kind") == "formal" and shot.get("m0", {}).get("status") == "ready" and not blockers and
                      not issues["Q0"] and not issues["Q1"])
            repair_routes = []
            for gate, receipt in receipts.items():
                if receipt and receipt.get("verdict") == "needs_repair":
                    target = "scene_camera" if gate == "Q0" else "character"
                    scope = receipt.get("actor_scope_sha256") if gate == "Q1" else None
                    repair_routes.append({"gate": gate, "to": target, "scope": scope})
            candidates_out.append({
                "candidate_id": candidate["candidate_id"],
                "kind": candidate.get("kind", "preview"),
                "parent_project": candidate.get("parent_project"),
                "scene_file": candidate.get("scene_file"),
                "camera_id": candidate.get("camera_id"),
                "scene_signature": candidate.get("scene_signature"),
                "parent_candidate_id": candidate.get("parent_candidate_id"),
                "formal_eligible": formal,
                "unresolved_m0_blockers": len(blockers),
                "issues": issues,
                "repair_routes": repair_routes,
            })
        summaries.append({"shot_id": shot["shot_id"],
                          "m0": shot.get("m0", {}).get("status", "unknown"),
                          "m0_blockers": blockers,
                          "frozen_task_ids": frozen,
                          "tasks": task_plan,
                          "candidates": candidates_out})
    return {"protocol": "bm-shot-handoff/1.0", "read_only": True, "shots": summaries}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="handoff JSON; input files are never modified")
    parser.add_argument("--strict-candidate", nargs=2, metavar=("SHOT_ID", "CANDIDATE_ID"),
                        help="return 3 unless this exact candidate is formally eligible")
    args = parser.parse_args(argv)
    try:
        input_path = Path(args.input).expanduser().resolve()
        result = summarize(_load(input_path), input_path.parent)
    except (OSError, UnicodeError, json.JSONDecodeError, TypeError, ValueError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if args.strict_candidate:
        shot_id, candidate_id = args.strict_candidate
        selected = [candidate for shot in result["shots"] if shot["shot_id"] == shot_id
                    for candidate in shot["candidates"] if candidate["candidate_id"] == candidate_id]
        if len(selected) != 1 or selected[0]["formal_eligible"] is not True:
            return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
