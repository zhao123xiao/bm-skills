"""Full-coverage AI frame review preparation and report integrity tests."""
import hashlib
import json
import shutil
import struct
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "skill" / "bm-skills" / "tools" / "frame_review.py"
CATEGORIES = ("scene_camera", "composition_scale", "character_pose", "action_timing",
              "contact_occlusion", "lighting_visibility", "continuity_semantics")


def make_video(path, frames=6, width=64, height=48, fps=24, colour="gray", sar="1/1"):
    ffmpeg = shutil.which("ffmpeg")
    assert ffmpeg
    subprocess.run([ffmpeg, "-v", "error", "-f", "lavfi", "-i",
                    f"color=c={colour}:s={width}x{height}:r={fps}:d={frames/fps}",
                    "-frames:v", str(frames), "-an", "-c:v", "libx264", "-preset", "ultrafast",
                    "-vf", f"setsar={sar}", "-pix_fmt", "yuv420p", "-y", str(path)], check=True)
    return path


def call(*args):
    return subprocess.run([sys.executable, str(TOOL), *map(str, args)], capture_output=True,
                          text=True, encoding="utf-8", errors="replace")


def prepared_run(tmp_path, *, render_frames=6, render_width=64, shots=None, gate=None):
    source = make_video(tmp_path / "source.mp4", frames=6)
    render = make_video(tmp_path / "whitebox.mp4", frames=render_frames, width=render_width, colour="white")
    shots_file = tmp_path / "shots.json"
    shots_file.write_text(json.dumps(shots or [{"id": "shot_a", "start_frame": 0, "end_frame": 2},
                                                {"id": "shot_b", "start_frame": 3, "end_frame": 5}]), encoding="utf-8")
    out = tmp_path / "review"
    command = ["prepare", "--source", source, "--render", render, "--shots", shots_file, "--out", out]
    if gate:
        command.extend(["--gate", gate])
    result = call(*command)
    return result, out


def test_prepare_creates_exact_pair_for_every_decoded_frame(tmp_path):
    result, out = prepared_run(tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["expected_frame_reviews"] == 6
    assert [x["source_index0"] for x in manifest["frames"]] == list(range(6))
    assert len(list((out / "frames").glob("*.png"))) == 6
    assert all(x["whitebox_panel"] == "top" and x["source_panel"] == "bottom" for x in manifest["frames"])
    image = (out / manifest["frames"][0]["comparison_image"]).read_bytes()
    assert struct.unpack(">II", image[16:24]) == (64, 96)
    assert len(manifest["frames"][0]["comparison_sha256"]) == 64


def test_formal_prepare_fails_before_media_probe_and_unbound_package_warns(tmp_path):
    result = call("prepare", "--formal", "--source", tmp_path / "missing.mp4", "--render", tmp_path / "missing-render.mp4",
                  "--shots", tmp_path / "missing-shots.json", "--out", tmp_path / "formal")
    assert result.returncode == 2 and "--formal requires candidate-bound inputs" in result.stderr
    assert "video does not exist" not in result.stderr and not (tmp_path / "formal").exists()

    for partial in (("--candidate-id", "R1"), ("--scene-state", "s.json"), ("--actor-scope", "scope.json")):
        result = call("prepare", "--source", "missing.mp4", "--render", "other.mp4", "--shots", "s.json",
                      "--out", tmp_path / "partial", "--ffprobe", "absent-probe", *partial)
        assert result.returncode == 2 and "partial candidate binding" in result.stderr
        assert not (tmp_path / "partial").exists()

    unbound = tmp_path / "unbound"
    unbound.mkdir()
    result, out = prepared_run(unbound, gate="Q0_scene")
    assert result.returncode == 0 and "unbound historical 1.1" in result.stderr
    instructions = (out / "AI_REVIEW_INSTRUCTIONS.md").read_text(encoding="utf-8")
    assert "不能用于正式交接" in instructions


def test_prepare_rejects_frame_count_mismatch(tmp_path):
    result, _ = prepared_run(tmp_path, render_frames=5)
    assert result.returncode == 2 and "frame count mismatch" in result.stderr


def test_prepare_rejects_aspect_mismatch_and_shot_gaps(tmp_path):
    result, _ = prepared_run(tmp_path, render_width=80)
    assert result.returncode == 2 and "refusing resize/pad" in result.stderr
    other = tmp_path / "bad_shots"
    other.mkdir()
    result, _ = prepared_run(other, shots=[{"id": "a", "start_frame": 0, "end_frame": 1},
                                            {"id": "b", "start_frame": 3, "end_frame": 5}])
    assert result.returncode == 2 and "gap" in result.stderr


def make_reviews(manifest):
    records = []
    for row in manifest["frames"]:
        records.append({"source_index0": row["source_index0"], "frame_number1": row["frame_number1"],
                        "shot_id": row["shot_id"], "comparison_sha256": row["comparison_sha256"],
                        "status": "aligned", "confidence": 0.95,
                        "categories": {category: "aligned" for category in CATEGORIES}, "issues": []})
    return {"protocol": "bm-ai-frame-review/1.0",
            "reviewer": {"model": "test-vision-model", "review_date": "2026-11-18",
                         "prompt_version": "bm-ai-frame-review/1.0"}, "records": records}



def make_reviews_v11(manifest, gate="Q0_scene"):
    records = []
    for row in manifest["frames"]:
        categories = {category: "not_in_scope" for category in CATEGORIES}
        if gate == "Q0_scene":
            categories.update({"scene_camera": "aligned", "contact_occlusion": "aligned",
                               "lighting_visibility": "aligned", "continuity_semantics": "aligned"})
        else:
            categories.update({"character_pose": "aligned", "action_timing": "aligned",
                               "contact_occlusion": "aligned"})
        records.append({"source_index0": row["source_index0"], "frame_number1": row["frame_number1"],
                        "shot_id": row["shot_id"], "comparison_sha256": row["comparison_sha256"],
                        "status": "aligned", "confidence": 0.95, "categories": categories, "issues": []})
    return {"protocol": "bm-ai-frame-review/1.1", "gate": gate,
            "reviewer": {"model": "test-vision-model", "review_date": "2026-11-23",
                         "prompt_version": "bm-ai-frame-review/1.1"}, "records": records}


def test_v11_accepts_within_tolerance_and_explicit_prediction(tmp_path):
    result, out = prepared_run(tmp_path, gate="Q0_scene")
    assert result.returncode == 0, result.stderr
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["gate"] == "Q0_scene"
    reviews = make_reviews_v11(manifest)
    reviews["records"][0]["status"] = "within_tolerance"
    reviews["records"][0]["categories"]["composition_scale"] = "within_tolerance"
    reviews["records"][0]["metrics"] = [{"name": "asset_width_ratio", "reference_value": 100,
        "model_value": 104.8, "unit_or_basis": "relative_unit", "relative_error_pct": 4.8,
        "tolerance_pct": 5}]
    reviews["records"][1]["status"] = "predicted_continue"
    reviews["records"][1]["categories"]["composition_scale"] = "predicted_continue"
    reviews["records"][1]["assumptions"] = [{"category": "composition_scale",
        "description": "遮挡处沿连续墙线推断", "basis": "相邻帧线段连续", "confidence": 0.7,
        "evidence_frames": [0, 2]}]
    path = out / "reviews.json"
    path.write_text(json.dumps(reviews), encoding="utf-8")
    result = call("validate", "--manifest", out / "manifest.json", "--reviews", path)
    assert result.returncode == 0, result.stdout + result.stderr
    report = json.loads((out / "validation-report.json").read_text(encoding="utf-8"))
    assert report["verdict"] == "pass_with_predictions"
    assert report["review_gate"] == "Q0_scene"
    assert report["hard_block"] is False
    assert report["within_tolerance_frames"] == 1 and report["predicted_continue_frames"] == 1
    assert report["visual_pass"] == "user_only"


def test_unbound_v11_within_tolerance_is_readable_but_formally_ineligible(tmp_path):
    result, out = prepared_run(tmp_path)
    assert result.returncode == 0, result.stderr
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    reviews = make_reviews_v11(manifest)
    reviews["records"][0]["status"] = "within_tolerance"
    reviews["records"][0]["categories"]["composition_scale"] = "within_tolerance"
    path = out / "reviews.json"
    path.write_text(json.dumps(reviews), encoding="utf-8")

    result = call("validate", "--manifest", out / "manifest.json", "--reviews", path)
    assert result.returncode == 0, result.stdout + result.stderr
    report = json.loads((out / "validation-report.json").read_text(encoding="utf-8"))
    assert report["record_validation"] == "passed"
    assert "record_valid" not in report
    assert report["formal_eligibility"] == "ineligible"
    assert report["formal_ineligible_reason"] == "historical_protocol_missing_candidate_binding"
    assert report["verdict"] == "pass_within_tolerance" and report["visual_pass"] == "user_only"

    strict = call("validate", "--manifest", out / "manifest.json", "--reviews", path, "--require-pass")
    assert strict.returncode == 3


def test_v11_rejects_within_tolerance_status_when_metric_exceeds_target(tmp_path):
    result, out = prepared_run(tmp_path, gate="Q0_scene")
    assert result.returncode == 0, result.stderr
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    reviews = make_reviews_v11(manifest)
    record = reviews["records"][0]
    record["status"] = "within_tolerance"
    record["categories"]["composition_scale"] = "within_tolerance"
    record["metrics"] = [{"name": "asset_width_ratio", "reference_value": 100,
        "model_value": 106, "unit_or_basis": "relative_unit", "relative_error_pct": 6,
        "tolerance_pct": 5}]
    path = out / "reviews.json"; path.write_text(json.dumps(reviews), encoding="utf-8")
    result = call("validate", "--manifest", out / "manifest.json", "--reviews", path)
    assert result.returncode == 1 and "exceeds its tolerance" in result.stdout


def test_v11_q1_accepts_gate_specific_not_in_scope_categories(tmp_path):
    result, out = prepared_run(tmp_path, gate="Q1_character")
    assert result.returncode == 0, result.stderr
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    reviews = make_reviews_v11(manifest, gate="Q1_character")
    path = out / "reviews.json"; path.write_text(json.dumps(reviews), encoding="utf-8")
    result = call("validate", "--manifest", out / "manifest.json", "--reviews", path)
    assert result.returncode == 0, result.stdout + result.stderr
    report = json.loads((out / "validation-report.json").read_text(encoding="utf-8"))
    assert report["review_gate"] == "Q1_character" and report["verdict"] == "pass_within_tolerance"

def test_validate_requires_complete_frame_coverage_and_emits_user_only_visual_pass(tmp_path):
    result, out = prepared_run(tmp_path)
    assert result.returncode == 0, result.stderr
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    reviews = make_reviews(manifest)
    path = out / "reviews.json"
    path.write_text(json.dumps(reviews), encoding="utf-8")
    result = call("validate", "--manifest", out / "manifest.json", "--reviews", path)
    assert result.returncode == 0, result.stdout + result.stderr
    report = json.loads((out / "validation-report.json").read_text(encoding="utf-8"))
    assert report["frames_reviewed"] == 6 and report["coverage"] == 1.0
    assert report["verdict"] == "ai_frame_review_pass" and report["visual_pass"] == "user_only"

    reviews["records"].pop()
    path.write_text(json.dumps(reviews), encoding="utf-8")
    result = call("validate", "--manifest", out / "manifest.json", "--reviews", path)
    assert result.returncode == 1 and "missing 1 frame reviews" in result.stdout


def test_validate_rejects_stale_evidence_duplicate_indices_and_contradictory_pass(tmp_path):
    result, out = prepared_run(tmp_path)
    assert result.returncode == 0, result.stderr
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    reviews = make_reviews(manifest)
    reviews["records"][1]["comparison_sha256"] = "0" * 64
    reviews["records"][2]["source_index0"] = reviews["records"][1]["source_index0"]
    reviews["records"][3]["categories"]["scene_camera"] = "unknown"
    p = out / "reviews.json"; p.write_text(json.dumps(reviews), encoding="utf-8")
    result = call("validate", "--manifest", out / "manifest.json", "--reviews", p)
    assert result.returncode == 1
    assert "evidence hash mismatch" in result.stdout
    assert "duplicate review" in result.stdout
    assert "aligned status conflicts" in result.stdout


def test_validate_fails_if_comparison_png_is_modified_after_manifest_creation(tmp_path):
    result, out = prepared_run(tmp_path)
    assert result.returncode == 0, result.stderr
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    path = out / manifest["frames"][0]["comparison_image"]
    path.write_bytes(path.read_bytes() + b"tamper")
    reviews = make_reviews(manifest); review_path = out / "reviews.json"
    review_path.write_text(json.dumps(reviews), encoding="utf-8")
    result = call("validate", "--manifest", out / "manifest.json", "--reviews", review_path)
    assert result.returncode == 2 and "modified comparison evidence" in result.stdout


def test_ai_deviation_and_unknown_block_but_are_valid_complete_records(tmp_path):
    result, out = prepared_run(tmp_path)
    assert result.returncode == 0, result.stderr
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    reviews = make_reviews(manifest)
    row = reviews["records"][0]
    row["status"] = "deviation"
    row["categories"]["scene_camera"] = "deviation"
    row["issues"] = [{"issue_id": "G1", "category": "scene_camera", "severity": "P0",
                      "description": "透视方向不一致",
                      "evidence": {"panel": "both", "bbox_panel": "whitebox", "bbox_norm": [0.1, 0.1, 0.5, 0.5]}}]
    unknown = reviews["records"][1]
    unknown["status"] = "unknown"
    unknown["categories"]["contact_occlusion"] = "unknown"
    unknown["unknown_reason"] = "接触部位被遮挡"
    path = out / "reviews.json"; path.write_text(json.dumps(reviews), encoding="utf-8")
    result = call("validate", "--manifest", out / "manifest.json", "--reviews", path)
    assert result.returncode == 0, result.stdout + result.stderr
    report = json.loads((out / "validation-report.json").read_text(encoding="utf-8"))
    assert report["verdict"] == "blocked_p0" and report["hard_block"] and report["issues"]["P0"] == 1
    assert report["unknown_frames"] == 1


def test_ai_review_schema_has_seven_required_visual_categories():
    schema = json.loads((ROOT / "skill" / "bm-skills" / "schemas" / "ai-frame-reviews.schema.json").read_text(encoding="utf-8"))
    props = schema["$defs"]["review"]["properties"]["categories"]["properties"]
    assert set(props) == set(CATEGORIES)
    assert set(schema["$defs"]["review"]["required"]) >= {"source_index0", "frame_number1", "comparison_sha256", "status", "categories"}


def test_prepare_refuses_byte_identical_self_comparison(tmp_path):
    source = make_video(tmp_path / "same.mp4")
    shots = tmp_path / "shots.json"
    shots.write_text(json.dumps([{"id": "s", "start_frame": 0, "end_frame": 5}]), encoding="utf-8")
    result = call("prepare", "--source", source, "--render", source, "--shots", shots, "--out", tmp_path / "review")
    assert result.returncode == 2 and "byte-identical" in result.stderr


def test_validate_rejects_source_media_modified_after_prepare(tmp_path):
    result, out = prepared_run(tmp_path)
    assert result.returncode == 0, result.stderr
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    reviews = make_reviews(manifest); review_path = out / "reviews.json"
    review_path.write_text(json.dumps(reviews), encoding="utf-8")
    with open(manifest["source_video"]["path"], "ab") as f:
        f.write(b"tamper")
    result = call("validate", "--manifest", out / "manifest.json", "--reviews", review_path)
    assert result.returncode == 2 and "source_video is missing or changed" in result.stdout


def test_prepare_preserves_native_non_square_sample_aspect_ratio(tmp_path):
    source = make_video(tmp_path / "source_sar.mp4", sar="4/3")
    render = make_video(tmp_path / "render_sar.mp4", colour="white", sar="4/3")
    shots = tmp_path / "shots.json"
    shots.write_text(json.dumps([{"id": "all", "start_frame": 0, "end_frame": 5}]), encoding="utf-8")
    out = tmp_path / "sar_review"
    result = call("prepare", "--source", source, "--render", render, "--shots", shots, "--out", out)
    assert result.returncode == 0, result.stdout + result.stderr
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["comparison_width"] == 64
    assert manifest["pixel_transform"].startswith("none;")
    image = (out / manifest["frames"][0]["comparison_image"]).read_bytes()
    assert struct.unpack(">II", image[16:24]) == (64, 96)
    assert (out / "source_frames/frame_00000000.png").is_file()
    assert (out / "whitebox_frames/frame_00000000.png").is_file()


def test_p1_p2_findings_also_block_exact_match_acceptance(tmp_path):
    result, out = prepared_run(tmp_path)
    assert result.returncode == 0, result.stderr
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    reviews = make_reviews(manifest)
    row = reviews["records"][0]
    row["status"] = "deviation"
    row["categories"]["composition_scale"] = "deviation"
    row["issues"] = [{"issue_id": "P2-1", "category": "composition_scale", "severity": "P2",
                      "description": "轻微边缘位置差异", "evidence": {"panel": "whitebox"}}]
    path = out / "reviews.json"; path.write_text(json.dumps(reviews), encoding="utf-8")
    result = call("validate", "--manifest", out / "manifest.json", "--reviews", path)
    assert result.returncode == 0, result.stdout + result.stderr
    report = json.loads((out / "validation-report.json").read_text(encoding="utf-8"))
    assert report["verdict"] == "blocked_deviation" and report["hard_block"]
    assert report["issues"]["P2"] == 1 and report["visual_pass"] == "user_only"


def test_validate_rejects_modified_native_panel_evidence(tmp_path):
    result, out = prepared_run(tmp_path)
    assert result.returncode == 0, result.stderr
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    reviews = make_reviews(manifest)
    review_path = out / "reviews.json"
    review_path.write_text(json.dumps(reviews), encoding="utf-8")
    panel = out / manifest["frames"][0]["source_frame_image"]
    with panel.open("ab") as f:
        f.write(b"tamper")
    result = call("validate", "--manifest", out / "manifest.json", "--reviews", review_path)
    assert result.returncode == 2 and "modified source decoded-frame evidence" in result.stdout
