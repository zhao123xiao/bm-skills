"""Prune must bind the reviewed bytes and must not clean evidence for a blocked review.

Regression for the audit finding: prune ran validate with require_pass=False, deleted the
native PNGs anyway, and a later verdict swap validated as passing because the receipt only
bound manifest_sha256.
"""
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

from test_ai_frame_review import call, make_video

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "skill" / "bm-skills" / "tools" / "frame_review.py"
CATEGORIES = ("character_pose", "action_timing", "scene_camera", "contact_occlusion",
              "lighting_visibility", "continuity_semantics", "composition_scale")


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def dump(path, data):
    Path(path).write_text(json.dumps(data), encoding="utf-8")
    return path


def reviews_for(manifest_path, blocked=False):
    manifest = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
    records = []
    for index, row in enumerate(manifest["frames"]):
        categories = {category: "not_in_scope" for category in CATEGORIES}
        for category in ("scene_camera", "contact_occlusion", "lighting_visibility", "continuity_semantics"):
            categories[category] = "aligned"
        record = {"source_index0": row["source_index0"], "frame_number1": row["frame_number1"],
                  "shot_id": row["shot_id"], "comparison_sha256": row["comparison_sha256"],
                  "status": "aligned", "confidence": 0.9, "categories": categories, "issues": []}
        if blocked and index == 0:
            categories["scene_camera"] = "deviation"
            record["status"] = "needs_repair"
            record["issues"] = [{
                "issue_id": "I-1", "observation_id": "OBS-1", "severity": "P1",
                "category": "scene_camera", "description": "door offset",
                "evidence": {"panel": "source", "bbox_norm": [0.1, 0.1, 0.2, 0.2]},
            }]
        records.append(record)
    return {"protocol": "bm-ai-frame-review/1.2", "gate": "Q0_scene",
            "manifest_sha256": digest(manifest_path),
            "reviewer": {"model": "test-vision-model", "review_date": "2026-11-26",
                         "prompt_version": "bm-ai-frame-review/1.2"},
            "records": records}


def setup_formal(tmp_path):
    source = make_video(tmp_path / "src.mp4", frames=3)
    render = make_video(tmp_path / "render.mp4", frames=3, colour="white")
    shots = dump(tmp_path / "shots.json", [{"id": "S1", "start_frame": 0, "end_frame": 2}])
    state_data = {"protocol": "bm-scene-state/1.0", "scope": {"environment_collections": ["fixture"]},
                  "timeline": {"frame_start": 1, "frame_end": 3, "frame_step": 1, "frame_count": 3,
                               "frame_indices": [1, 2, 3], "fps_num": 24, "fps_den": 1},
                  "frames": [{"frame": i, "camera": {"name": "fixture"}} for i in (1, 2, 3)]}
    signature = hashlib.sha256(json.dumps(state_data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    state = dump(tmp_path / "state.json", {"protocol": "bm-scene-state/1.0", "state": state_data,
                                           "scene_signature": signature})
    receipt = dump(tmp_path / "policy.json", {"protocol":"bm-policy-retrieval/1", "retrieval_state":"complete",
        "query_topics":["Q0 review"], "retrieved_at":"2026-12-19T00:00:00Z", "retrieval_summary_hashes":["a"*64],
        "synthesis":[{"topic":"Q0 review", "applicability":"current project", "decision":"fixture policy",
            "conflicts":[], "assumptions":[], "user_decision_required":False}], "unknowns":[], "visual_pass":"user_only",
        "project_binding":{"source_video_sha256":digest(source), "shots_sha256":digest(shots)},
        "gate_decisions":[{"gate":"Q0_scene", "applicability":"current project", "decision":"qualitative review",
            "conflicts":[], "user_decision_required":False, "relative_tolerances":[]}]})
    out = tmp_path / "run"
    prepared = call("prepare", "--formal", "--source", source, "--render", render, "--shots", shots,
                    "--gate", "Q0_scene", "--candidate-id", "R-test", "--scene-state", state,
                    "--policy-receipt", receipt, "--out", out)
    assert prepared.returncode == 0, prepared.stderr
    manifest = out / "manifest.json"
    pass_reviews = dump(tmp_path / "reviews-pass.json", reviews_for(manifest, blocked=False))
    blocked_reviews = dump(tmp_path / "reviews-blocked.json", reviews_for(manifest, blocked=True))
    return out, manifest, pass_reviews, blocked_reviews


def test_prune_refuses_blocked_review_and_keeps_evidence(tmp_path):
    out, manifest, _, blocked = setup_formal(tmp_path)
    blocked_check = call("validate", "--manifest", manifest, "--reviews", blocked, "--require-pass")
    assert blocked_check.returncode == 3, blocked_check.stderr

    result = call("prune", "--manifest", manifest, "--reviews", blocked)
    assert result.returncode == 3
    assert "not formally eligible" in result.stderr
    assert len(list((out / "frames").glob("*.png"))) == 3
    assert (out / "source_frames").exists()
    assert not (out / "prune-receipt.json").exists()


def test_prune_binds_reviews_and_rejects_verdict_swap(tmp_path):
    out, manifest, passing, _ = setup_formal(tmp_path)
    assert call("validate", "--manifest", manifest, "--reviews", passing, "--require-pass").returncode == 0

    result = call("prune", "--manifest", manifest, "--reviews", passing)
    assert result.returncode == 0, result.stderr
    receipt = json.loads((out / "prune-receipt.json").read_text(encoding="utf-8"))
    assert receipt["manifest_sha256"] == digest(manifest)
    assert receipt["reviews_sha256"] == digest(passing)
    assert receipt["validation"]["formal_eligibility"] == "eligible"
    assert receipt["validation"]["require_pass_exit"] == 0
    assert receipt["allowed_blocked"] is False
    assert not (out / "frames").exists()

    # Same reviews: readback still passes (panel check skipped by the matching receipt).
    same = call("validate", "--manifest", manifest, "--reviews", passing, "--require-pass")
    assert same.returncode == 0, same.stderr
    assert "pixel-level panel check is skipped" in same.stderr

    # Swap the verdict after the evidence was deleted: must be refused.
    swapped = reviews_for(manifest, blocked=False)
    swapped["records"][0]["status"] = "needs_repair"
    swapped_path = tmp_path / "reviews-swapped.json"
    swapped_path.write_text(json.dumps(swapped), encoding="utf-8")
    after = call("validate", "--manifest", manifest, "--reviews", swapped_path, "--require-pass")
    assert after.returncode == 2
    assert "changed after the native evidence was pruned" in after.stderr


def test_prune_allow_blocked_records_nonpassing_receipt(tmp_path):
    out, manifest, _, blocked = setup_formal(tmp_path)
    result = call("prune", "--manifest", manifest, "--reviews", blocked, "--allow-blocked")
    assert result.returncode == 0, result.stderr
    receipt = json.loads((out / "prune-receipt.json").read_text(encoding="utf-8"))
    assert receipt["allowed_blocked"] is True
    assert receipt["validation"]["formal_eligibility"] == "ineligible"
    assert receipt["validation"]["require_pass_exit"] == 3
    assert receipt["reviews_sha256"] == digest(blocked)

    # Even with the same blocked reviews, readback must never become a pass.
    readback = call("validate", "--manifest", manifest, "--reviews", blocked, "--require-pass")
    assert readback.returncode == 3, readback.stderr
    # And a verdict swap is still refused by the reviews hash.
    swapped = tmp_path / "swapped.json"
    swapped.write_text(json.dumps(reviews_for(manifest, blocked=False)), encoding="utf-8")
    assert call("validate", "--manifest", manifest, "--reviews", swapped, "--require-pass").returncode == 2