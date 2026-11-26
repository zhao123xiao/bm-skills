#!/usr/bin/env python3
r"""ARCHIVED 2026-11-23: not a default production path. See references/l3-local-first.md.

Local-compatible L3 Motion Adapter orchestration and observation tools.

The WSL CLI orchestrates the Windows OpenVINO runtime in D:\models. It does not
claim that 2D observations are 3D ground truth; unresolved depth/contact remains
blocked for final acceptance.
"""
from __future__ import annotations
import argparse, hashlib, json, math, re, shutil, subprocess, sys
from pathlib import Path
from fractions import Fraction
try:
    from jsonschema import Draft202012Validator, FormatChecker
except ImportError:
    Draft202012Validator = FormatChecker = None

ROOT = Path(__file__).resolve().parents[1]
OBS_SCHEMA = ROOT / "schemas" / "l3-motion-observations.schema.json"
MAP_SCHEMA = ROOT / "schemas" / "l3-bone-map.schema.json"
RUN_SCHEMA = ROOT / "schemas" / "l3-motion-run.schema.json"
DEFAULT_RUNTIME = Path("/mnt/d/models/envs/ov-2026.5/Scripts/python.exe")
DEFAULT_DETECTOR = Path("/mnt/d/models/vision/comfyui/detection/yolov10m.onnx")
DEFAULT_VITPOSE = Path("/mnt/d/models/vision/comfyui/detection/vitpose-l-wholebody.onnx")
DEFAULT_3D_MODEL = Path("/mnt/d/models/l3-motion-models/human-pose-estimation-3d-0001.xml")
OMZ_IR_HASHES = (
    "b90b34286719876bb3eca1991b90de109b288e0ce0233399836a6f1feca9d608",
    "6335d32df896c5a9f0118a1b5ef215dad17b543c2d24030717a018f454f5b1d5",
)
CONTACTS = {"left_foot", "right_foot", "left_palm", "right_palm"}
RESOLVED_CONTACTS = {"verified", "not_applicable"}
MOTION_CHANNELS = {"fk_rotation", "root_translation", "ik_target", "ik_pole"}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def win_path(path: Path) -> str:
    path = path.resolve()
    if len(path.parts) < 3 or path.parts[:2] != ("/", "mnt") or not re.fullmatch(r"[a-zA-Z]", path.parts[2]):
        raise ValueError(f"Windows backend requires a mounted Windows drive path (/mnt/<drive>/...): {path}")
    return path.parts[2].upper() + ":\\" + "\\".join(path.parts[3:])


def runtime_path(value: str | None) -> Path:
    p = Path(value) if value else DEFAULT_RUNTIME
    if not p.is_file():
        raise ValueError(f"OpenVINO Windows runtime not found: {p}")
    return p


def probe_video(path: Path) -> dict:
    if not path.is_file():
        raise ValueError(f"source video does not exist: {path}")
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        raise ValueError("ffprobe is required")
    cmd = [ffprobe, "-v", "error", "-select_streams", "v:0", "-show_frames",
           "-show_entries", "stream=width,height,avg_frame_rate,time_base,sample_aspect_ratio:frame=pts",
           "-of", "json", str(path)]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode:
        raise ValueError(p.stderr[-1000:])
    probed = json.loads(p.stdout)
    streams = probed.get("streams", [])
    if not streams:
        raise ValueError("source video has no video stream")
    s = streams[0]
    source_pts = [row.get("pts") for row in probed.get("frames", [])]
    if not source_pts or any(type(pts) is not int for pts in source_pts):
        raise ValueError("decoded source frame PTS missing; cannot bind source time base")
    framehash_cmd=[shutil.which("ffmpeg") or "ffmpeg", "-nostdin", "-v", "error", "-copyts", "-i", str(path),
                   "-map", "0:v:0", "-fps_mode", "passthrough", "-enc_time_base", "demux",
                   "-avoid_negative_ts", "disabled", "-f", "framehash", "-hash", "sha256", "-"]
    fh=subprocess.run(framehash_cmd,capture_output=True,text=True,encoding="utf-8",errors="replace")
    if fh.returncode:raise ValueError(f"ffmpeg framehash failed: {fh.stderr[-1000:]}")
    pts_rows=[]
    hash_time_base = None
    for line in fh.stdout.splitlines():
        if line.startswith("#tb 0:"):
            hash_time_base = line.split(":", 1)[1].strip()
        if not line or line.startswith('#'):continue
        cols=[x.strip() for x in line.split(',')]
        if len(cols)>=6:pts_rows.append({"pts":int(cols[2]),"duration":int(cols[3]),"sha256":cols[5]})
    count = len(source_pts)
    if len(pts_rows)!=count:raise ValueError(f"framehash count {len(pts_rows)} != decoded count {count}")
    if not hash_time_base or Fraction(hash_time_base) != Fraction(s["time_base"]) or [r["pts"] for r in pts_rows] != source_pts:
        raise ValueError("framehash timestamps/time_base do not match decoded source PTS")
    return {"path": str(path.resolve()), "sha256": sha256(path), "width": int(s["width"]),
            "height": int(s["height"]), "decoded_frames": count,
            "fps": float(Fraction(s["avg_frame_rate"])),"time_base":s.get("time_base"),"sample_aspect_ratio":s.get("sample_aspect_ratio"),"frame_hashes":pts_rows}


def schema_validate(doc, schema_path: Path, label: str):
    if Draft202012Validator is None:
        raise RuntimeError("jsonschema is required for WSL validation commands")
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    errors = sorted(Draft202012Validator(schema, format_checker=FormatChecker()).iter_errors(doc),
                    key=lambda e: (list(map(str, e.absolute_path)), e.message))
    if errors:
        e = errors[0]
        raise ValueError(f"{label} schema error at {'/'.join(map(str, e.absolute_path)) or '<root>'}: {e.message}")


def call_backend(args: list[str], runtime: Path):
    script = Path(__file__).with_name("l3_motion_adapter_windows.py")
    cmd = [str(runtime), win_path(script), *args]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode:
        raise RuntimeError(p.stderr[-3000:] or p.stdout[-3000:] or f"backend failed: {p.returncode}")
    # Backend logs may precede the final JSON line.
    for line in reversed(p.stdout.splitlines()):
        try: return json.loads(line)
        except json.JSONDecodeError: continue
    raise RuntimeError(f"backend returned no JSON result: {p.stdout[-1000:]}")


def resolve_device(runtime, detector, vitpose, pose3d, requested):
    if requested != "AUTO": return requested
    inspected=call_backend(["inspect","--detector",win_path(detector),"--vitpose",win_path(vitpose),
                            *( ["--pose3d",win_path(pose3d)] if pose3d else []),"--device","AUTO"],runtime)
    order=["GPU","NPU","CPU"]
    for dev in order:
        rows=[v for k,v in inspected.items() if isinstance(v,dict) and "compile" in v]
        if rows and all(v.get("compile",{}).get(dev)=="ok" for v in rows): return dev
    raise RuntimeError("none of GPU/NPU/CPU can compile every configured model")


def validate_pose3d_model(path: Path):
    bin_path = path.with_suffix(".bin")
    if (path.suffix.lower() != ".xml" or not path.is_file() or not bin_path.is_file()
            or (sha256(path), sha256(bin_path)) != OMZ_IR_HASHES):
        raise ValueError("unverified 3D IR: this decoder requires the registered OMZ XML/BIN pair; other models need a verified decoder")
    return bin_path


def command_inspect(args):
    runtime = runtime_path(args.runtime)
    models = {"detector": Path(args.detector), "pose2d": Path(args.vitpose)}
    if args.pose3d:
        models["pose3d"] = Path(args.pose3d)
    for name, path in models.items():
        if not path.is_file():
            raise ValueError(f"{name} model missing: {path}")
    if args.pose3d:
        models["pose3d_weights"] = validate_pose3d_model(models["pose3d"])
    device=resolve_device(runtime,models["detector"],models["pose2d"],models.get("pose3d"),args.device)
    result = call_backend(["inspect", "--detector", win_path(models["detector"]),
                           "--vitpose", win_path(models["pose2d"]),
                           *( ["--pose3d", win_path(models["pose3d"])] if "pose3d" in models else []),
                           "--device", device], runtime)
    result["selected_device"] = device
    result["runtime"] = str(runtime)
    result["models"] = {k: {"path": str(v), "sha256": sha256(v)} for k, v in models.items()}
    result["verification_scope"] = "compile_only_not_inference_or_L3_motion"
    print(json.dumps(result, ensure_ascii=False, indent=2))


def command_extract(args):
    source = Path(args.source).resolve()
    meta = probe_video(source)
    runtime = runtime_path(args.runtime)
    detector, vitpose = Path(args.detector).resolve(), Path(args.vitpose).resolve()
    for p in (detector, vitpose):
        if not p.is_file():
            raise ValueError(f"model missing: {p}")
    out = Path(args.out).resolve()
    win_path(out)  # fail before creating output or extracting frames
    pose3d_path = Path(args.pose3d).resolve() if args.pose3d else None
    models = {"detector": detector, "pose2d": vitpose}
    if pose3d_path:
        models.update(pose3d=pose3d_path, pose3d_weights=validate_pose3d_model(pose3d_path))
    model_sha256 = {key: sha256(path) for key, path in models.items()}
    if out.exists() and any(out.iterdir()):
        raise ValueError(f"output directory is not empty: {out}")
    out.mkdir(parents=True, exist_ok=True)
    frames_dir = out / "inference_frames"
    frames_dir.mkdir()
    # Use ffmpeg only for temporary inference-size frames; source evidence remains the original video.
    scale = args.inference_width
    pattern = frames_dir / "frame_%08d.jpg"
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", str(source),
           "-map", "0:v:0", "-vf", f"scale={scale}:-2:flags=lanczos", "-fps_mode", "passthrough", "-q:v", "3", "-start_number", "0", str(pattern)]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode:
        raise RuntimeError(p.stderr[-2000:])
    frames = sorted(frames_dir.glob("frame_*.jpg"))
    if len(frames) != meta["decoded_frames"]:
        raise ValueError(f"frame extraction mismatch: expected {meta['decoded_frames']}, got {len(frames)}")
    device=resolve_device(runtime,detector,vitpose,pose3d_path,args.device)
    backend_args = ["infer", "--frames-dir", win_path(frames_dir), "--output", win_path(out / "backend.json"),
                    "--width", str(meta["width"]), "--height", str(meta["height"]), "--device", device,
                    "--detector", win_path(detector), "--vitpose", win_path(vitpose)]
    if pose3d_path:
        backend_args += ["--pose3d", win_path(pose3d_path)]
    call_backend(backend_args, runtime)
    raw = json.loads((out / "backend.json").read_text(encoding="utf-8"))
    frames_out = raw.get("frames", [])
    if [f.get("source_index0") for f in frames_out] != list(range(meta["decoded_frames"])):
        raise ValueError("backend did not return one ordered observation per decoded frame")
    for i,frame in enumerate(frames_out):
        frame["source_pts"]=meta["frame_hashes"][i]["pts"]
        frame["source_frame_sha256"]=meta["frame_hashes"][i]["sha256"]
    meta.pop("frame_hashes")
    doc = {"protocol": "bm-l3-motion-observations/1.0", "source_video": meta,
           "backend": {"runtime": str(runtime), "device": device, "detector": str(detector),
                       "pose2d": str(vitpose), "pose2d_score_semantics":"raw_heatmap_peak_not_probability",
                       "detector_score_semantics":"model_score_normalized_if_percent_not_calibrated",
                       "pose3d": str(pose3d_path) if pose3d_path else None, "depth": None,
                       "model_sha256": model_sha256,
                       "pose3d_joint_order": (["neck","nose","pelvis_unobserved","left_shoulder","left_elbow","left_wrist","left_hip","left_knee","left_ankle","right_shoulder","right_elbow","right_wrist","right_hip","right_knee","right_ankle","right_eye","left_eye","right_ear","left_ear"] if args.pose3d else None)},
           "frames": frames_out}
    schema_validate(doc, OBS_SCHEMA, "observations")
    (out / "observations.json").write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if not args.keep_frames:
        shutil.rmtree(frames_dir)
    n3d=sum(1 for f in frames_out if f.get("skeleton3d_coarse"))
    quality="candidate_3d" if n3d==len(frames_out) else ("mixed_3d_2d" if n3d else "candidate_2d")
    (out / "RUN_STATUS.json").write_text(json.dumps({"status": quality,
        "final_acceptance": "blocked_until_l3_solve_and_full_review", "source_sha256": meta["sha256"],
        "frames": meta["decoded_frames"], "observed_3d_frames": n3d}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": "complete", "observations": str(out / "observations.json"),
                      "frames": meta["decoded_frames"], "observed_3d_frames":n3d,"device":device,"quality":quality,"final_acceptance":"blocked_until_l3_solve_and_full_review"}, ensure_ascii=False))


def validate_observations(path, doc):
    schema_validate(doc, OBS_SCHEMA, "observations")
    n = doc["source_video"]["decoded_frames"]
    indices = [f["source_index0"] for f in doc["frames"]]
    if indices != list(range(n)):
        raise ValueError(f"observation coverage/order must be exactly 0..{n-1}")
    source_path=Path(doc["source_video"]["path"])
    current=probe_video(source_path)
    for key in ("sha256", "width", "height", "decoded_frames", "sample_aspect_ratio"):
        if current[key] != doc["source_video"][key]:
            raise ValueError(f"source {key} no longer matches observation manifest")
    if Fraction(current["time_base"]) != Fraction(doc["source_video"]["time_base"]):
        raise ValueError("source time_base does not match observation manifest")
    for i,frame in enumerate(doc["frames"]):
        decoded=current["frame_hashes"][i]
        if frame.get("source_pts")!=decoded["pts"] or frame.get("source_frame_sha256")!=decoded["sha256"]:
            raise ValueError(f"frame {i} source PTS/hash does not match current decoded source evidence")
        evidence=(path.parent/frame["evidence_frame"]).resolve()
        if not evidence.is_relative_to(path.parent) or not evidence.is_file() or sha256(evidence)!=frame["evidence_sha256"]:
            raise ValueError(f"frame {frame['source_index0']} keypoint evidence missing/modified")


def command_validate(args):
    path = Path(args.observations).resolve()
    doc = json.loads(path.read_text(encoding="utf-8"))
    validate_observations(path, doc)
    n = doc["source_video"]["decoded_frames"]
    source_pose3d=bool(doc["backend"].get("pose3d"))
    unknown = sum(not f.get("skeleton3d_coarse") or f["visibility"] == "unknown" for f in doc["frames"])
    ambiguous=sum(f.get("person_count",1)>1 or f.get("identity_status")!="manually_verified" or not f.get("identity_review") for f in doc["frames"])
    scale_unresolved=sum(f.get("scale_basis") not in ("calibrated_anchor","project_approved") for f in doc["frames"] if f.get("status")=="observed_3d")
    unresolved_contacts=sum(1 for f in doc["frames"] for key in CONTACTS if (f.get("contacts") or {}).get(key) not in RESOLVED_CONTACTS)
    print(json.dumps({"status": "validated", "frames": n, "coverage": 1.0, "frames_without_3d": unknown,"identity_unverified_frames":ambiguous,"scale_unresolved_frames":scale_unresolved,
                      "unresolved_contact_labels": unresolved_contacts,
                      "final_acceptance": "blocked" if unknown or unresolved_contacts or ambiguous or scale_unresolved or not source_pose3d else "candidate_only"}, ensure_ascii=False))


def command_make_plan(args):
    observations = json.loads(Path(args.observations).read_text(encoding="utf-8"))
    bone_map = json.loads(Path(args.bone_map).read_text(encoding="utf-8"))
    schema_validate(bone_map, MAP_SCHEMA, "bone map")
    schema_validate(observations, OBS_SCHEMA, "observations")
    if [f["source_index0"] for f in observations["frames"]] != list(range(observations["source_video"]["decoded_frames"])):
        raise ValueError("observations are not in full-frame source order")
    # This command deliberately does not invent 3D rotations from 2D points.
    # It emits a blocked/candidate envelope for Blender or an external 3D solver.
    frames = [{**source_frame_ref(f), "bones": {},
               "contacts": f.get("contacts", {}), "status": "blocked"}
              for f in observations["frames"]]
    status = "blocked"
    if observations["backend"].get("pose3d"):
        reasons = ["3D pose observations exist, but semantic L3 retarget solver (joint-to-control rotations/root trajectory) is not implemented; do not bake empty motion"]
    else:
        reasons = ["2D-only observations cannot provide final 3D rotations/root trajectory; supply pose3d or manual solve"]
    write_run(args, observations, bone_map, frames, status, reasons)
    print(json.dumps({"status": status, "out": str(Path(args.out).resolve()), "blocking_reasons": reasons}, ensure_ascii=False))
def source_frame_ref(frame):
    return {k: frame[k] for k in ("source_index0", "source_pts", "source_frame_sha256")}


def write_new_json(path, doc):
    with Path(path).open("x", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write("\n")


def write_run(args, observations, bone_map, frames, status, reasons):
    run = {"protocol": "bm-l3-motion-run/1.0",
           "source_video": {k: observations["source_video"][k] for k in ("path", "sha256", "decoded_frames", "time_base")},
           "l3_asset_sha256": bone_map["l3_asset_sha256"], "bone_map": str(Path(args.bone_map).resolve()),
           "bone_map_sha256": sha256(Path(args.bone_map)), "observations_sha256": sha256(Path(args.observations)),
           "frames": frames, "status": status, "blocking_reasons": reasons}
    schema_validate(run, RUN_SCHEMA, "motion run")
    write_new_json(args.out, run)

def command_apply_review(args):
    path=Path(args.observations).resolve();doc=json.loads(path.read_text(encoding="utf-8"));review=json.loads(Path(args.review).read_text(encoding="utf-8"))
    validate_observations(path, doc)
    schema_validate(review,ROOT/"schemas"/"l3-motion-review.schema.json","motion review")
    if review["source_video_sha256"]!=doc["source_video"]["sha256"]:raise ValueError("human review targets a different source video")
    n=doc["source_video"]["decoded_frames"]
    if [x["source_index0"] for x in review["frames"]]!=list(range(n)):raise ValueError("human review must cover every source frame in order")
    scale=review["scale"]
    if scale["status"] in ("calibrated_anchor","project_approved"):
        height=scale.get("known_height_m")
        if height is None:raise ValueError("known_height_m required for calibrated/project-approved scale")
        if not math.isfinite(height):raise ValueError("known_height_m must be finite")
    for target,annotation in zip(doc["frames"],review["frames"]):
        if annotation["identity_status"] == "manually_verified" and target["person_count"] != 1:
            raise ValueError(f"frame {target['source_index0']}: missing/ambiguous detection needs new observations, not a label override")
        target["identity_status"]=annotation["identity_status"]
        target["identity_review"]=annotation["identity_review"]
        target["contacts"]=annotation["contacts"]
        if "source_review" in annotation:
            target["source_review"]=annotation["source_review"]
    doc["applied_review"]={"reviewer":review["reviewer"],"evidence":review["evidence"],"scale_status":scale["status"],"known_height_m":scale.get("known_height_m"),"method":scale["method"], "scale_evidence": scale["evidence"]}
    out=Path(args.out).resolve();schema_validate(doc,OBS_SCHEMA,"reviewed observations")
    if out.parent != path.parent:
        raise ValueError("write reviewed observations beside the original manifest so relative evidence remains valid")
    write_new_json(out, doc)
    print(json.dumps({"status":"review_applied","frames":n,"raw_geometry_unchanged":True,"out":str(out),"final_acceptance":"still_requires_L3_solve_mesh_QA_and_source_frame_review"},ensure_ascii=False))

def command_import_solved(args):
    obs_path = Path(args.observations).resolve()
    observations=json.loads(obs_path.read_text(encoding="utf-8"))
    bone_map=json.loads(Path(args.bone_map).read_text(encoding="utf-8"))
    solved=json.loads(Path(args.solved).read_text(encoding="utf-8"))
    validate_observations(obs_path, observations)
    rig = json.loads(Path(args.rig_report).read_text(encoding="utf-8"))
    validate_bone_map(rig, bone_map)
    n=observations["source_video"]["decoded_frames"]
    if solved.get("protocol")!="bm-l3-solved-motion/1.0":raise ValueError("unsupported solved motion protocol")
    if solved.get("source_video_sha256")!=observations["source_video"]["sha256"]:raise ValueError("solved motion source video hash mismatch")
    if solved.get("l3_asset_sha256")!=bone_map["l3_asset_sha256"]:raise ValueError("solved motion L3 asset hash mismatch")
    if solved.get("bone_map_sha256") != sha256(Path(args.bone_map)) or solved.get("observations_sha256") != sha256(obs_path):
        raise ValueError("solved motion must bind the exact bone map and reviewed observation files by SHA-256")
    if solved.get("time_base") != observations["source_video"]["time_base"]:
        raise ValueError("solved motion time_base differs from observations")
    rows=solved.get("frames",[])
    if [x.get("source_index0") for x in rows]!=list(range(n)):raise ValueError("solved motion must contain exactly one ordered row for every source frame")
    reasons=[];out=[]; diagnostic=bool(args.diagnostic)
    structural_errors=[]
    periods={b["source_pts"]-a["source_pts"] for a,b in zip(observations["frames"],observations["frames"][1:])}
    if len(periods)>1 or (periods and min(periods)<=0):
        structural_errors.append("non-uniform/non-increasing source PTS requires a separately verified Blender time mapping")
    semantic = {key: value for key, value in bone_map["semantic_map"].items() if value["channel"] in MOTION_CHANNELS}
    review = observations.get("applied_review") or {}
    if review.get("scale_status") not in {"calibrated_anchor", "project_approved"} or not review.get("scale_evidence"):
        reasons.append("unresolved project scale review; raw pose prior is not a world scale")
    for row, frame in zip(rows, observations["frames"]):
        idx = frame["source_index0"]
        ref = source_frame_ref(frame)
        if any(row.get(k) != v for k, v in ref.items()):
            raise ValueError(f"frame {idx} solved motion PTS/hash does not match observations")
        if (frame["status"] in {"blocked", "unknown"} or frame["visibility"] == "unknown" or frame["person_count"] != 1
                or (frame.get('source_review') or {}).get('pose_observability') in {'not_observable', 'unresolved'}
                or frame["identity_status"] != "manually_verified" or not frame.get("identity_review")):
            reasons.append(f"frame {idx}: unresolved observed identity/visibility")
        values=row.get("bones",{});targets={}
        if not values or set(values) != set(semantic):
            structural_errors.append(f"frame {idx}: solved controls must cover the approved motion map exactly")
        for key,value in values.items():
            mapping=semantic.get(key)
            if not mapping or not mapping.get("approved"):
                structural_errors.append(f"frame {idx}: semantic mapping {key} is missing or unapproved");continue
            if value.get("target")!=mapping["target"] or value.get("channel")!=mapping["channel"]:
                structural_errors.append(f"frame {idx}: target/channel disagrees with approved map for {key}");continue
            vector = value.get("value")
            sizes = (3, 4) if mapping["channel"] == "fk_rotation" else (3,)
            if (not isinstance(vector, list) or len(vector) not in sizes
                    or any(type(component) not in (int, float) or not math.isfinite(component) for component in vector)
                    or (len(vector) == 4 and not math.isclose(math.hypot(*vector), 1, abs_tol=1e-4))):
                structural_errors.append(f"frame {idx}: invalid control vector for {key}");continue
            targets[key]={"target":mapping["target"],"channel":mapping["channel"],"value":vector}
        contacts=row.get("contacts",{})
        if (not isinstance(contacts, dict) or set(contacts) != CONTACTS or any(v not in RESOLVED_CONTACTS | {"unknown"} for v in contacts.values()) or contacts != frame.get("contacts")):
            structural_errors.append(f"frame {idx}: solved contact labels must match audited observations; missing/inconsistent evidence is not allowed")
        elif 'unknown' in contacts.values():
            reasons.append(f"frame {idx}: unresolved contact labels")
        notes=row.get('diagnostic_notes')
        if diagnostic and (not isinstance(notes,list) or not notes or any(not isinstance(note,str) or not note.strip() for note in notes)):
            structural_errors.append(f"frame {idx}: diagnostic solve requires explicit source/uncertainty notes")
        out.append({**ref,"bones":targets,"contacts":contacts,"status":"candidate",
                    **({'diagnostic_notes':notes} if diagnostic and isinstance(notes,list) and all(isinstance(x,str) for x in notes) else {})})
    status = ('diagnostic_bake_ready' if diagnostic else 'bake_ready') if not structural_errors and (diagnostic or not reasons) else 'blocked'
    if diagnostic:
        reasons.append('diagnostic only: unresolved source pose/scale/contact or unapproved reconstruction; not a production or training run')
    reasons.extend(structural_errors)
    if status=='blocked':
        for row in out: row["status"] = "blocked"
    reasons=sorted(set(reasons))
    write_run(args, observations, bone_map, out, status, reasons)
    print(json.dumps({"status":status,"frames":n,"blocking_reasons":reasons[:50],"out":str(Path(args.out).resolve())},ensure_ascii=False))


def command_inspect_rig(args):
    blender=Path(args.blender)
    blend=Path(args.blend).resolve()
    if not blender.is_file():raise ValueError(f"Blender executable not found: {blender}")
    if not blend.is_file():raise ValueError(f"L3 blend file not found: {blend}")
    script=Path(__file__).resolve().parents[3]/"blender_addon"/"whitebox_video"/"scripts"/"inspect_l3_motion_rig.py"
    cmd=[str(blender),"-b",win_path(blend),"--python",win_path(script)]
    p=subprocess.run(cmd,capture_output=True,text=True,encoding="utf-8",errors="replace")
    if p.returncode:raise RuntimeError(p.stderr[-3000:] or p.stdout[-3000:])
    line=next((x for x in reversed(p.stdout.splitlines()) if x.startswith("L3_MOTION_RIG_JSON=")),None)
    if not line:raise RuntimeError("Blender inspection script did not return L3_MOTION_RIG_JSON")
    report=json.loads(line.split("=",1)[1]);report["inspection_sha256"]=sha256(blend)
    out=Path(args.out).resolve();write_new_json(out, report)
    print(json.dumps({"status":"inspected","out":str(out),"l3_asset_sha256":report["l3_asset_sha256"],"bone_count":len(report["pose_bones"]),"mesh_height_m":report["evaluated_mesh_height_m"]},ensure_ascii=False))


def validate_bone_map(rig, bone_map):
    schema_validate(bone_map,MAP_SCHEMA,"bone map")
    if bone_map["l3_asset_sha256"]!=rig["l3_asset_sha256"]:raise ValueError("bone map is for a different L3 asset hash")
    if bone_map["blender_version"]!=rig["blender_version"]:raise ValueError("bone map Blender version differs from inspected rig")
    if bone_map["rig_id"] != rig.get("rig_id"):
        raise ValueError("bone map rig_id differs from inspected rig_id")
    pose_names={b["name"] for b in rig["pose_bones"]}
    deform=set()
    for entry in rig.get("deform_bones", []):
        # inspect_l3_motion_rig.py emits deform_bones as names, while early
        # development reports used {"name": ...} rows. Accept both shapes.
        name=entry if isinstance(entry,str) else entry.get("name") if isinstance(entry,dict) else None
        if not isinstance(name,str) or not name:
            raise ValueError("rig report deform_bones entries must be names or objects with a non-empty name")
        deform.add(name)
    errors=[]; properties=set()
    for semantic,row in bone_map["semantic_map"].items():
        target=row["target"]
        if not row["approved"]:errors.append(f"{semantic}: mapping not approved")
        if target not in pose_names:errors.append(f"{semantic}: target pose bone missing: {target}")
        if target in deform or target.upper().startswith(("DEF-","DEF_","ORG-","ORG_","MCH-","MCH_","WGT-","VIS_","TWEAK")) or "tweak" in target.lower():
            errors.append(f"{semantic}: deform/organizational bone cannot be a control target: {target}")
        if row["channel"] in MOTION_CHANNELS:
            property_key = (target, "rotation" if row["channel"] == "fk_rotation" else "location")
            if property_key in properties:
                errors.append(f"{semantic}: multiple entries drive the same bone property: {property_key}")
            properties.add(property_key)
    if errors:raise ValueError("invalid L3 bone map: "+"; ".join(errors[:50]))


def command_validate_map(args):
    rig=json.loads(Path(args.rig_report).read_text(encoding="utf-8"));bone_map=json.loads(Path(args.bone_map).read_text(encoding="utf-8"))
    validate_bone_map(rig, bone_map)
    print(json.dumps({"status":"validated","mapped_semantics":len(bone_map["semantic_map"]),"l3_asset_sha256":rig["l3_asset_sha256"]},ensure_ascii=False))

def main():
    ap=argparse.ArgumentParser(description=__doc__); sp=ap.add_subparsers(dest="command",required=True)
    p=sp.add_parser("inspect-models");p.add_argument("--runtime");p.add_argument("--detector",default=str(DEFAULT_DETECTOR));p.add_argument("--vitpose",default=str(DEFAULT_VITPOSE));p.add_argument("--pose3d");p.add_argument("--device",default="AUTO",choices=["AUTO","CPU","GPU","NPU"]);p.set_defaults(func=command_inspect)
    p=sp.add_parser("extract-observations");p.add_argument("--source",required=True);p.add_argument("--out",required=True);p.add_argument("--runtime");p.add_argument("--detector",default=str(DEFAULT_DETECTOR));p.add_argument("--vitpose",default=str(DEFAULT_VITPOSE));p.add_argument("--pose3d");p.add_argument("--device",default="AUTO",choices=["AUTO","CPU","GPU","NPU"]);p.add_argument("--inference-width",type=int,default=1280);p.add_argument("--keep-frames",action="store_true");p.set_defaults(func=command_extract)
    p=sp.add_parser("validate-observations");p.add_argument("--observations",required=True);p.set_defaults(func=command_validate)
    p=sp.add_parser("make-motion-plan");p.add_argument("--observations",required=True);p.add_argument("--bone-map",required=True);p.add_argument("--out",required=True);p.set_defaults(func=command_make_plan)
    p=sp.add_parser("import-solved-motion");p.add_argument("--observations",required=True);p.add_argument("--bone-map",required=True);p.add_argument("--rig-report",required=True);p.add_argument("--solved",required=True);p.add_argument("--out",required=True);p.add_argument("--diagnostic",action="store_true",help="admit labelled unknowns only for a separate, non-production bake");p.set_defaults(func=command_import_solved)
    p=sp.add_parser("inspect-rig");p.add_argument("--blend",required=True);p.add_argument("--blender",required=True);p.add_argument("--out",required=True);p.set_defaults(func=command_inspect_rig)
    p=sp.add_parser("validate-bone-map");p.add_argument("--rig-report",required=True);p.add_argument("--bone-map",required=True);p.set_defaults(func=command_validate_map)
    p=sp.add_parser("apply-human-review");p.add_argument("--observations",required=True);p.add_argument("--review",required=True);p.add_argument("--out",required=True);p.set_defaults(func=command_apply_review)
    args=ap.parse_args()
    try:return args.func(args) or 0
    except Exception as e:
        print(f"BLOCKED: {e}",file=sys.stderr);return 2
if __name__=="__main__":raise SystemExit(main())
