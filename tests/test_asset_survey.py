"""AssetSurvey contract: schemas, validator, and no-fake-precision wording."""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skill" / "bm-skills"
TOOL = SKILL / "tools" / "as_validate.py"
ASSETS = ROOT / "tests" / "fixtures" / "as" / "as-assets.example.json"
FRAMES = ROOT / "tests" / "fixtures" / "as" / "as-frames.example.json"


def _make_video(tmp_path, width=3000, height=1600, frames=300, fps=25):
    import shutil
    ffmpeg = shutil.which("ffmpeg")
    assert ffmpeg, "ffmpeg required for source-metadata validator tests"
    path = tmp_path / f"fixture-{width}x{height}-{frames}f-{fps}fps.mp4"
    subprocess.run([ffmpeg, "-v", "error", "-f", "lavfi", "-i",
                    f"color=c=gray:s={width}x{height}:r={fps}:d={frames/fps}",
                    "-frames:v", str(frames), "-an", "-c:v", "libx264", "-preset", "ultrafast",
                    "-pix_fmt", "yuv420p", "-y", str(path)], check=True)
    return path


def run_validator(tmp_path, *extra):
    assets, frames = _scaled_video_docs()
    return _run_docs(tmp_path, assets, frames, *extra)


def test_asset_survey_files_exist():
    for rel in ("references/asset-survey.md", "references/asset-survey-contract.md",
                "schemas/as-assets.schema.json", "schemas/as-frames.schema.json",
                "schemas/as-profile.schema.json", "tools/as_validate.py"):
        assert (SKILL / rel).is_file(), rel


def test_validator_accepts_contract_example(tmp_path):
    p = run_validator(tmp_path)
    assert p.returncode == 0, p.stdout + p.stderr
    assert "PASS assets=10 omitted=5 records=14" in p.stdout


def test_validator_requires_a_video_bound_profile_when_run(tmp_path):
    assets, frames = _scaled_video_docs()
    p = _run_docs(tmp_path, assets, frames, auto_profile=False)
    assert p.returncode == 2 and "project-specific --profile is required" in p.stdout
    import hashlib
    source = _make_video(tmp_path, 3000, 1600, 300)
    profile = {"profile_id": "local-test-policy", "description": "test", "source_video_sha256": hashlib.sha256(source.read_bytes()).hexdigest(), "approved_by": "test", "approval_evidence": "pytest fixture", "counts": {"assets_min": 11}, "measurement_gates": {"scale": {"value": "measured", "operator": "eq", "threshold": "measured", "unit": "status", "basis": "measured_from_video", "method": "test", "evidence": ["f0"], "source": "generated input", "decision": "block"}}}
    policy = tmp_path / "profile.json"
    policy.write_text(json.dumps(profile), encoding="utf-8")
    p = _run_docs(tmp_path, assets, frames, "--profile", str(policy))
    assert p.returncode == 1 and "profile local-test-policy" in p.stdout


def test_schema_version_and_required_contract_fields():
    a = json.loads((SKILL / "schemas" / "as-assets.schema.json").read_text(encoding="utf-8"))
    assert a["$defs"]["meta"]["properties"]["schema_version"]["const"] == "1.0.1"
    req = a["$defs"]["asset"]["required"]
    for field in ("dims_m", "pose", "method", "reference_anchor_id", "confidence",
                  "uncertainty_m", "evidence_frames", "must_appear", "must_not_appear"):
        assert field in req
    prop = a["$defs"]["asset"]["properties"]["pose"]["properties"]["position_m"]
    assert "bottom" in prop.get("description", "").lower() or "bottom" in json.dumps(prop).lower()


def test_measurement_reference_is_not_screen_grid_metric():
    text = (SKILL / "references" / "asset-survey.md").read_text(encoding="utf-8")
    for token in ("单目视频没有绝对的米制尺度", "H / Hc = (y_b - y_t) / (y_b - y_h)",
                  "屏幕网格不是米制网格", "T_contact(Z)", "ε_a", "24.4 cm", "confidence"):
        assert token in text, token
    assert "校验通过" not in text

def _run_docs(tmp_path, assets, frames, *extra, auto_profile=True, source_frames=300, source_width=3000, source_height=1600):
    a, f = tmp_path / "assets.json", tmp_path / "frames.json"
    a.write_text(json.dumps(assets), encoding="utf-8")
    f.write_text(json.dumps(frames), encoding="utf-8")
    video = _make_video(tmp_path, source_width, source_height, source_frames)
    profile_args = []
    if auto_profile and "--profile" not in extra:
        import hashlib
        profile = {"profile_id": "fixture-measured-profile", "description": "test-only, bound to generated source", "source_video_sha256": hashlib.sha256(video.read_bytes()).hexdigest(), "approved_by": "automated test", "approval_evidence": "pytest fixture", "counts": {}, "measurement_gates": {"scale": {"value": "measured", "operator": "eq", "threshold": "measured", "unit": "status", "basis": "measured_from_video", "method": "fixture test input", "evidence": ["fixture-frame-0"], "source": "generated test video; not a production threshold", "decision": "block"}}}
        profile_path = tmp_path / "profile.json"
        profile_path.write_text(json.dumps(profile), encoding="utf-8")
        profile_args = ["--profile", str(profile_path)]
    return subprocess.run([sys.executable, str(TOOL), str(a), str(f), "--video", str(video), *profile_args, *extra],
                          capture_output=True, text=True, encoding="utf-8", errors="replace")


def _scaled_video_docs():
    """Build a 300-frame, six-shot, 3000x1600 variant from the compact fixture."""
    assets = json.loads(ASSETS.read_text(encoding="utf-8"))
    frames = json.loads(FRAMES.read_text(encoding="utf-8"))
    W, H, N = 3000, 1600, 300
    old_w, old_h = assets["meta"]["video"]["width"], assets["meta"]["video"]["height"]
    sx, sy = W / old_w, H / old_h
    video = assets["meta"]["video"]
    video.update(width=W, height=H, n_frames=N, shot_count=6, path="sample-300f-6shots.mp4")
    ranges = [(i * 50, (i + 1) * 50 - 1) for i in range(6)]
    template = assets["shots"][0]
    assets["shots"] = [{**template, "id": f"S{i+1}", "source_index0_start": lo,
                         "source_index0_end": hi,
                         "vp_uv": [template["vp_uv"][0] * sx, template["vp_uv"][1] * sy],
                         "horizon_y_px": template["horizon_y_px"] * sy}
                        for i, (lo, hi) in enumerate(ranges)]

    def shot_for(index):
        return f"S{index // 50 + 1}"

    for omitted in assets["omitted"]:
        x, y, bw, bh = omitted["bbox_xywh_px"]
        omitted["bbox_xywh_px"] = [round(x * sx), round(y * sy),
                                   max(1, min(round(bw * sx), W - round(x * sx))),
                                   max(1, min(round(bh * sy), H - round(y * sy)))]
    for asset in assets["assets"]:
        for e in asset["evidence_frames"]:
            i = e["source_index0"]
            e["shot"] = shot_for(i)
            e["bbox_xywh_px"] = [round(e["bbox_xywh_px"][0] * sx), round(e["bbox_xywh_px"][1] * sy),
                                  round(e["bbox_xywh_px"][2] * sx), round(e["bbox_xywh_px"][3] * sy)]
    for record in frames["records"]:
        i = record["source_index0"]
        record["shot"] = shot_for(i)
        record["corners_px"] = [[round(x * sx), round(y * sy)] for x, y in record["corners_px"]]
        record["bbox_xywh_px"] = [round(record["bbox_xywh_px"][0] * sx), round(record["bbox_xywh_px"][1] * sy),
                                  round(record["bbox_xywh_px"][2] * sx), round(record["bbox_xywh_px"][3] * sy)]
        record["area_px2"] = round(record["area_px2"] * sx * sy)
    return assets, frames


def test_validator_accepts_video_derived_dimensions_frames_and_six_shots(tmp_path):
    p = _run_docs(tmp_path, *_scaled_video_docs())
    assert p.returncode == 0, p.stdout + p.stderr
    assert "frames=300 shots=6" in p.stdout


def test_validator_rejects_unknown_or_mismatched_shot_membership(tmp_path):
    assets, frames = _scaled_video_docs()
    frames["records"][0]["shot"] = "S99"
    p = _run_docs(tmp_path, assets, frames)
    assert p.returncode == 1
    assert "unknown shot S99" in p.stdout


def test_validator_rejects_bad_frame_count_without_traceback(tmp_path):
    assets, frames = _scaled_video_docs()
    frames["records"][0]["source_index0"] = 300
    frames["records"][0]["frame1"] = 301
    p = _run_docs(tmp_path, assets, frames)
    assert p.returncode == 1
    assert "outside 0..299" in p.stdout or "for N=300" in p.stdout
    assert "Traceback" not in p.stdout + p.stderr


def test_validator_structural_failure_stops_semantics_cleanly(tmp_path):
    assets, frames = _scaled_video_docs()
    del assets["meta"]["video"]["n_frames"]
    p = _run_docs(tmp_path, assets, frames)
    assert p.returncode == 1
    assert "FAIL AS-25" in p.stdout
    assert "Traceback" not in p.stdout + p.stderr


def test_validator_reports_invalid_json_as_input_error(tmp_path):
    a, f = tmp_path / "assets.json", tmp_path / "frames.json"
    a.write_text("{bad", encoding="utf-8")
    f.write_text("{}", encoding="utf-8")
    video = _make_video(tmp_path)
    p = subprocess.run([sys.executable, str(TOOL), str(a), str(f), "--video", str(video)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert p.returncode == 2
    assert "ERROR AS-00" in p.stdout
    assert "Traceback" not in p.stdout + p.stderr


def test_validator_rejects_gap_in_shot_coverage(tmp_path):
    assets, frames = _scaled_video_docs()
    assets["shots"][2]["source_index0_start"] += 1
    p = _run_docs(tmp_path, assets, frames)
    assert p.returncode == 1 and "gap between shots" in p.stdout


def test_validator_rejects_anchor_and_omission_frames_outside_video(tmp_path):
    assets, frames = _scaled_video_docs()
    assets["anchors"][0]["frames"] = [301]
    assets["omitted"][0]["frame_range"] = [0, 300]
    p = _run_docs(tmp_path, assets, frames)
    assert p.returncode == 1
    assert "anchor ANCH-DOOR-001 frame 301 outside 1..300" in p.stdout
    assert "omitted OMIT-SIGN-001 range" in p.stdout


def test_validator_rejects_record_bbox_outside_source_dimensions(tmp_path):
    assets, frames = _scaled_video_docs()
    frames["records"][0]["bbox_xywh_px"] = [0, 0, 5000, 5000]
    p = _run_docs(tmp_path, assets, frames)
    assert p.returncode == 1 and "bbox invalid or outside source bounds 3000x1600" in p.stdout


def test_validator_rejects_nonfinite_json_number(tmp_path):
    a, f = tmp_path / "assets.json", tmp_path / "frames.json"
    a.write_text('{"x": NaN}', encoding="utf-8")
    f.write_text("{}", encoding="utf-8")
    video = _make_video(tmp_path)
    p = subprocess.run([sys.executable, str(TOOL), str(a), str(f), "--video", str(video)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert p.returncode == 2 and "non-standard JSON numeric constant NaN" in p.stdout


def test_validator_rejects_invalid_video_container_metadata(tmp_path):
    assets, frames = _scaled_video_docs()
    p = _run_docs(tmp_path, assets, frames, source_frames=250)
    assert p.returncode == 1 and "declared video n_frames=300 but source decodes as 250" in p.stdout


def test_validator_checks_declared_metadata_against_provided_video(tmp_path):
    assets, frames = _scaled_video_docs()
    assets["meta"]["video"]["width"] = 3001
    p = _run_docs(tmp_path, assets, frames)
    assert p.returncode == 1 and "declared video width=3001 but source decodes as 3000" in p.stdout


def test_schemas_do_not_hardcode_video_frame_or_shot_counts():
    assets_schema = json.loads((SKILL / "schemas" / "as-assets.schema.json").read_text(encoding="utf-8"))
    frames_schema = json.loads((SKILL / "schemas" / "as-frames.schema.json").read_text(encoding="utf-8"))
    video = assets_schema["$defs"]["meta"]["properties"]["video"]["properties"]
    assert all("const" not in video[key] for key in ("width", "height", "n_frames", "shot_count"))
    assert "maxItems" not in assets_schema["properties"]["shots"]  # no fixed K
    assert all("maxItems" not in assets_schema["properties"][key] for key in ("assets", "omitted", "anchors"))
    for schema in (assets_schema, frames_schema):
        text = json.dumps(schema)
        assert '"maximum": 251' not in text and '"maximum": 250' not in text
        assert '"enum": [\n          "S1"' not in text
    assert "maxItems" not in frames_schema["properties"]["records"]


def test_skill_routes_dynamic_video_metadata_rule():
    text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    assert "完整解码" in text and "解码帧" in text
    contract = (SKILL / "references" / "asset-survey-contract.md").read_text(encoding="utf-8")
    assert "shot_count" in contract and "do not assume a fixed number of cuts" in contract
    assert "--video <本次输入视频>" in (SKILL / "references" / "asset-survey.md").read_text(encoding="utf-8")


def test_validator_accepts_very_short_input_and_adapts_evidence_minimum(tmp_path):
    assets, frames = _scaled_video_docs()
    assets["meta"]["video"].update(n_frames=2, shot_count=1)
    assets["shots"] = [{**assets["shots"][0], "id": "single", "source_index0_start": 0,
                        "source_index0_end": 1}]
    for asset in assets["assets"]:
        evidence = asset["evidence_frames"][0]
        evidence.update(frame1=1, source_index0=0, shot="single", role="best_view")
        second = {**evidence, "frame1": 2, "source_index0": 1, "role": "last_seen"}
        asset["evidence_frames"] = [evidence, second]
    for anchor in assets["anchors"]:
        anchor["frames"] = [1]
    for omitted in assets["omitted"]:
        omitted["frame_range"] = [0, 1]
        omitted["bbox_xywh_px"] = [0, 0, 10, 10]
    records = []
    for index, record in enumerate(frames["records"][:2]):
        record.update(source_index0=index, frame1=index + 1, t_sec=index / 25, shot="single")
        records.append(record)
    frames["records"] = records
    p = _run_docs(tmp_path, assets, frames, source_frames=2)
    assert p.returncode == 0, p.stdout + p.stderr
    assert "frames=2 shots=1" in p.stdout


def test_validator_rejects_bbox_outside_image_even_when_area_is_small(tmp_path):
    assets, frames = _scaled_video_docs()
    frames["records"][0]["bbox_xywh_px"] = [3500, 10, 10, 10]
    p = _run_docs(tmp_path, assets, frames)
    assert p.returncode == 1 and "bbox invalid or outside source bounds 3000x1600" in p.stdout


def test_validator_blocks_missing_video_bound_measurement_profile(tmp_path):
    assets, frames = _scaled_video_docs()
    a, f = tmp_path / "assets.json", tmp_path / "frames.json"
    a.write_text(json.dumps(assets), encoding="utf-8"); f.write_text(json.dumps(frames), encoding="utf-8")
    video = _make_video(tmp_path, 3000, 1600, 300)
    p = subprocess.run([sys.executable, str(TOOL), str(a), str(f), "--video", str(video)], capture_output=True, text=True)
    assert p.returncode == 2 and "project-specific --profile is required" in p.stdout


def test_validator_blocks_profile_bound_to_different_source(tmp_path):
    assets, frames = _scaled_video_docs()
    a, f = tmp_path / "assets.json", tmp_path / "frames.json"
    a.write_text(json.dumps(assets), encoding="utf-8"); f.write_text(json.dumps(frames), encoding="utf-8")
    video = _make_video(tmp_path, 3000, 1600, 300)
    profile = {"profile_id":"wrong-source", "description":"test", "source_video_sha256":"f"*64, "approved_by":"test", "counts":{}, "measurement_gates":{"g":{"value":1,"operator":"eq","threshold":1,"unit":"x","basis":"project_approved","method":"test","evidence":["f0"],"source":"project test","decision":"block"}}}
    pp=tmp_path/"profile.json";pp.write_text(json.dumps(profile))
    p=subprocess.run([sys.executable,str(TOOL),str(a),str(f),"--video",str(video),"--profile",str(pp)],capture_output=True,text=True)
    assert p.returncode == 1 and "does not match exact input video" in p.stdout


def test_research_gate_only_warns_and_source_hard_gate_blocks(tmp_path):
    assets, frames = _scaled_video_docs()
    video = _make_video(tmp_path, 3000, 1600, 300)
    import hashlib
    base={"profile_id":"gate-test","description":"test","source_video_sha256":hashlib.sha256(video.read_bytes()).hexdigest(),"approved_by":"test","approval_evidence":"pytest fixture","counts":{},"measurement_gates":{"g":{"value":0.4,"operator":"gte","threshold":0.8,"unit":"m","basis":"research_warning","method":"test measurement","evidence":["frame-0"],"source":"research only","decision":"warn"}}}
    p=_run_docs(tmp_path,assets,frames,"--profile",str(tmp_path/"profile.json")) if False else None
    a,f=tmp_path/"assets.json",tmp_path/"frames.json";a.write_text(json.dumps(assets));f.write_text(json.dumps(frames))
    pp=tmp_path/"profile.json";pp.write_text(json.dumps(base))
    cmd=[sys.executable,str(TOOL),str(a),str(f),"--video",str(video),"--profile",str(pp)]
    p=subprocess.run(cmd,capture_output=True,text=True);assert p.returncode==0 and "WARN AS-28" in p.stdout
    base["measurement_gates"]["g"].update(basis="project_approved",decision="block",source="approval record: ticket-42")
    pp.write_text(json.dumps(base));p=subprocess.run(cmd,capture_output=True,text=True);assert p.returncode==1 and "FAIL AS-28" in p.stdout


def test_empirical_geometry_thresholds_are_not_universal_validator_failures(tmp_path):
    assets, frames = _scaled_video_docs()
    asset=assets["assets"][0]
    asset["dims_m"]["h"]=0.001
    asset["uncertainty_m"]["w"]=asset["dims_m"]["w"]*0.9
    if asset.get("volume", {}).get("method") == "box": asset["volume"]["value_m3"] = asset["dims_m"]["w"]*asset["dims_m"]["h"]*asset["dims_m"]["d"]
    if asset.get("surface_area", {}).get("method") == "box_sum":
        d=asset["dims_m"];asset["surface_area"]["value_m2"]=2*(d["w"]*d["h"]+d["w"]*d["d"]+d["h"]*d["d"])
    frames["records"][0]["residual_px"]=40.0
    frames["records"][0]["vis"]=0.3
    p=_run_docs(tmp_path,assets,frames)
    assert p.returncode==0,p.stdout+p.stderr


def test_schema_does_not_fix_grid_pitch_and_supports_non_corridor_assets():
    schema = json.loads((SKILL / "schemas" / "as-assets.schema.json").read_text(encoding="utf-8"))
    meta = schema["$defs"]["meta"]["properties"]
    assert "required" not in meta["grid"]
    for key in ("ground_pitch_m", "major_pitch_m", "screen_pitch_px"):
        assert "const" not in meta["grid"]["properties"][key]
    classes = set(schema["$defs"]["asset"]["properties"]["class"]["enum"])
    assert {"stair", "ramp", "road", "bridge", "terrain", "waterbody", "furniture", "generic_prop"} <= classes


def test_validator_checks_pixel_aspect_ratio_against_exact_video(tmp_path):
    assets, frames = _scaled_video_docs()
    assets["meta"]["video"]["pixel_aspect"] = 1.2
    p = _run_docs(tmp_path, assets, frames)
    assert p.returncode == 1 and "declared pixel_aspect" in p.stdout


def test_source_hard_gate_requires_verified_rule_registry_locator(tmp_path):
    assets, frames = _scaled_video_docs()
    video = _make_video(tmp_path, 3000, 1600, 300)
    import hashlib
    profile={"profile_id":"unverified-hard-rule","description":"test","source_video_sha256":hashlib.sha256(video.read_bytes()).hexdigest(),"approved_by":"test","approval_evidence":"ticket-1","counts":{},"measurement_gates":{"g":{"value":0.4,"operator":"gte","threshold":0.8,"unit":"m","basis":"source_hard_requirement","method":"test","evidence":["frame0"],"source":"official document page 1","decision":"block"}}}
    a,f=tmp_path/"assets.json",tmp_path/"frames.json";a.write_text(json.dumps(assets));f.write_text(json.dumps(frames));pp=tmp_path/"profile.json";pp.write_text(json.dumps(profile))
    p=subprocess.run([sys.executable,str(TOOL),str(a),str(f),"--video",str(video),"--profile",str(pp)],capture_output=True,text=True)
    assert p.returncode==1 and "no verified exact source rule" in p.stdout
