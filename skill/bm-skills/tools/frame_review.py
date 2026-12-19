#!/usr/bin/env python3
"""Prepare and validate exhaustive AI visual review of aligned video frames.

prepare --formal --gate Q0_scene --candidate-id R1 --scene-state scene-state.json
        --policy-receipt policy-receipt.json --source original.mp4 --render whitebox.mp4
        --shots shots.json --out review_run
validate --manifest review_run/manifest.json --reviews review_run/reviews.json --require-pass

The tool guarantees media/frame coverage and evidence identity. It does NOT decide
whether the visual match is good; an AI vision reviewer must inspect every pair.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from jsonschema import Draft202012Validator, FormatChecker
from fractions import Fraction
from pathlib import Path
from PIL import Image
from frame_review_scope import PROTOCOL_12, SCENE, read_contract, expand_scope, actor_results, frame_status
from compact_panels import compact_pairs
from scene_archive import independent_copy, read_scene, exclusive
from tolerance import relative_error_pct, within_tolerance
from policy_retrieval import validate_formal_binding

PROTOCOL = "bm-ai-frame-review/1.0"  # manifest protocol
LEGACY_REVIEW_PROTOCOL = "bm-ai-frame-review/1.0"
REVIEW_PROTOCOL = "bm-ai-frame-review/1.1"
CATEGORIES = (
    "scene_camera", "composition_scale", "character_pose", "action_timing",
    "contact_occlusion", "lighting_visibility", "continuity_semantics",
)
STATUSES = {"aligned", "deviation", "unknown"}
SEVERITIES = {"P0", "P1", "P2"}


class ReviewError(Exception):
    pass


class PolicyBlocked(ReviewError):
    pass


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def run(command: list[str]) -> subprocess.CompletedProcess:
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.returncode:
        raise ReviewError(result.stderr.strip()[-2000:] or f"command failed ({result.returncode})")
    return result


def decoded_timestamps(path: Path, ffprobe: str) -> list[float]:
    command = [ffprobe, "-v", "error", "-select_streams", "v:0", "-show_frames",
               "-show_entries", "frame=best_effort_timestamp_time", "-of", "json", str(path)]
    result = run(command)
    try:
        frames = json.loads(result.stdout).get("frames", [])
        values = [float(frame["best_effort_timestamp_time"]) for frame in frames]
    except (ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        raise ReviewError(f"could not read presentation timestamps: {exc}") from None
    if not values or any(not math.isfinite(value) for value in values):
        raise ReviewError("video frame presentation timestamps are missing or non-finite")
    if any(cur <= prev for prev, cur in zip(values, values[1:])):
        raise ReviewError("video presentation timestamps are not strictly increasing")
    return values


def probe(path: Path, ffprobe: str) -> dict:
    path = path.expanduser().resolve()
    if not path.is_file():
        raise ReviewError(f"video does not exist: {path}")
    command = [ffprobe, "-v", "error", "-count_frames", "-select_streams", "v:0",
               "-show_entries", "stream=codec_name,width,height,sample_aspect_ratio,avg_frame_rate,r_frame_rate,nb_read_frames,time_base",
               "-of", "json", str(path)]
    result = run(command)
    try:
        streams = json.loads(result.stdout).get("streams", [])
        stream = streams[0]
        count = int(stream["nb_read_frames"])
        fps = Fraction(stream["avg_frame_rate"])
        if count < 1 or fps <= 0:
            raise ValueError("empty video or invalid FPS")
    except (ValueError, KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
        raise ReviewError(f"could not read decoded video metadata: {exc}") from None
    sar_text = stream.get("sample_aspect_ratio") or "1:1"
    try:
        sar = Fraction(sar_text.replace(":", "/"))
    except (ValueError, ZeroDivisionError):
        raise ReviewError(f"invalid sample aspect ratio: {sar_text}") from None
    timestamps = decoded_timestamps(path, ffprobe)
    if len(timestamps) != count:
        raise ReviewError(f"ffprobe count_frames={count} but show_frames returned {len(timestamps)} timestamps")
    return {"path": str(path), "sha256": sha256(path), "codec": stream.get("codec_name"),
            "width": int(stream["width"]), "height": int(stream["height"]),
            "sample_aspect_ratio": f"{sar.numerator}/{sar.denominator}",
            "fps_num": fps.numerator, "fps_den": fps.denominator,
            "fps": f"{fps.numerator}/{fps.denominator}", "time_base": stream.get("time_base"),
            "decoded_frames": count, "r_frame_rate": stream.get("r_frame_rate"),
            "frame_timestamps_sec": timestamps}


def load_shots(path: Path, n_frames: int) -> list[dict]:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        shots = raw["shots"] if isinstance(raw, dict) else raw
        if not isinstance(shots, list) or not shots:
            raise ValueError("shots must be a non-empty list")
        normalized = []
        for shot in shots:
            sid = shot.get("id", shot.get("shot_id"))
            start = shot.get("source_index0_start", shot.get("start_frame"))
            end = shot.get("source_index0_end", shot.get("end_frame"))
            if not isinstance(sid, str) or not sid or not isinstance(start, int) or not isinstance(end, int):
                raise ValueError("each shot requires string id and integer inclusive start/end source indices")
            normalized.append({"id": sid, "source_index0_start": start, "source_index0_end": end})
    except (OSError, UnicodeError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        raise ReviewError(f"invalid shot map: {exc}") from None
    normalized.sort(key=lambda s: (s["source_index0_start"], s["source_index0_end"]))
    if len({s["id"] for s in normalized}) != len(normalized):
        raise ReviewError("shot ids must be unique")
    if normalized[0]["source_index0_start"] != 0 or normalized[-1]["source_index0_end"] != n_frames - 1:
        raise ReviewError(f"shot map must cover source indices 0..{n_frames - 1}")
    for previous, current in zip(normalized, normalized[1:]):
        if current["source_index0_start"] != previous["source_index0_end"] + 1:
            raise ReviewError(f"shot ranges overlap or have a gap between {previous['id']} and {current['id']}")
    if any(s["source_index0_start"] < 0 or s["source_index0_end"] < s["source_index0_start"]
           for s in normalized):
        raise ReviewError("shot ranges must be non-negative, inclusive, and ordered")
    return normalized


def reuse_source_frames(manifest_path, expected_digest, source, shots_path, shots, directory, ffmpeg):
    """Reuse immutable copies of a previously locked, trusted M0 extraction (not reviews)."""
    mp = Path(manifest_path).expanduser().resolve()
    data = mp.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected_digest:
        raise ReviewError("source-package manifest digest differs from the independently locked M0 digest")
    try:
        rows = [json.loads(line) for line in data.splitlines()]
        h = rows[0]
        protocol = h.get("protocol") if isinstance(h, dict) else None
        if not isinstance(h, dict) or protocol not in ("bm-measurement-frame-package/1.0",
                                                       "bm-measurement-frame-package/2.0") \
                or h.get("record_type") != "package":
            raise ReviewError("unexpected source-package header")
        if not all(h.get(k) == source[v] for k, v in (("source_sha256", "sha256"), ("width", "width"), ("height", "height"), ("time_base", "time_base"), ("decoded_frames", "decoded_frames"))):
            raise ReviewError("source-package video identity, dimensions, timeline or count differs")
        if Fraction(str(h["sample_aspect_ratio"]).replace(":", "/")) != Fraction(source["sample_aspect_ratio"]):
            raise ReviewError("source-package SAR differs")
        if h.get("shot_map_sha256") != sha256(Path(shots_path)) or h.get("ffmpeg_version") != run([ffmpeg, "-version"]).stdout.splitlines()[0]:
            raise ReviewError("source-package shot map or FFmpeg version differs; use normal extraction")
        shot_for = [shot["id"] for shot in shots for _ in range(shot["source_index0_start"], shot["source_index0_end"] + 1)]
        if len(rows) != 1 + len(shot_for):
            raise ReviewError("source-package row count mismatch")
        v2 = protocol.endswith("2.0")
        for i, row in enumerate(rows[1:]):
            if not isinstance(row, dict) or row.get("record_type") != "frame" or type(row.get("pts")) is not int:
                raise ReviewError(f"invalid source-package row {i}")
            if (row.get("source_frame_index"), row.get("frame_number1"), row.get("shot_id"), row.get("time_base"), row.get("width"), row.get("height")) != (i, i + 1, shot_for[i], h["time_base"], h["width"], h["height"]):
                raise ReviewError(f"source-package frame mapping differs at {i}")
            # ffprobe's decimal timestamp is rounded to six places; compare to exact integer ticks.
            if abs(Fraction(row["pts"]) * Fraction(h["time_base"]) - Fraction(str(source["frame_timestamps_sec"][i]))) > Fraction(51, 100000000):
                raise ReviewError(f"source-package PTS differs at {i}")
            rel = Path(row["frame_path"])
            if v2:
                canonical = Path("frames") / "all-frames" / f"f{i:06d}.jpg"
                recorded = row.get("frame_sha256")
            else:
                canonical = Path("frames") / shot_for[i] / f"f{i:06d}.png"
                recorded = row.get("frame_sha256")
            original = (mp.parent / rel).resolve()
            if rel != canonical or not original.is_relative_to(mp.parent) or not original.is_file():
                raise ReviewError(f"invalid source-package frame path at {i}")
            target = directory / f"frame_{i:08d}.png"
            independent_copy(original, target)  # never share a writable inode with the measurement evidence
            # v2 stores the trusted frame as JPEG; PIL opens by content, and the digest
            # below is the manifest's own frame_sha256 either way.
            if sha256(target) != recorded:
                raise ReviewError(f"source-package frame digest differs at {i}")
        return {"mode": "verified_m0_copy", "manifest_sha256": expected_digest, "ffmpeg_version": h["ffmpeg_version"], "frames": len(shot_for)}
    except (ValueError, KeyError, TypeError, IndexError, ZeroDivisionError, UnicodeError) as exc:
        raise ReviewError(f"invalid source-package manifest: {exc}") from None


def prepare(args) -> int:
    with exclusive(Path(args.out).expanduser().resolve()):
        return _prepare(args)


def _prepare(args) -> int:
    bound_inputs = (args.gate and args.candidate_id and args.scene_state and
                    (args.gate != "Q1_character" or args.actor_scope))
    if getattr(args, "formal", False) and not bound_inputs:
        required = "--gate, --candidate-id, --scene-state, and --actor-scope for Q1"
        raise ReviewError(f"--formal requires candidate-bound inputs ({required}); refusing work before probing media")
    if not bound_inputs and any((args.candidate_id, args.scene_state, args.actor_scope)):
        if args.gate == "Q1_character" and args.candidate_id and args.scene_state:
            raise ReviewError("formal Q1 requires --actor-scope from source observation")
        raise ReviewError("partial candidate binding: supply --gate, --candidate-id and --scene-state together")
    policy_bytes = None
    policy_data = None
    if bound_inputs:
        policy_path = getattr(args, "policy_receipt", None)
        if not policy_path:
            raise ReviewError("formal candidate review requires --policy-receipt")
        try:
            policy_bytes = Path(policy_path).read_bytes()
            policy_data = json.loads(policy_bytes)
            if not isinstance(policy_data, dict):
                raise ValueError("receipt root must be an object")
            # Fail unresolved synthesis before probing or writing any candidate evidence.
            if policy_data.get("retrieval_state") != "complete" or policy_data.get("unknowns"):
                raise PolicyBlocked("policy receipt has unresolved retrieval or unknown items")
            gate_rows = [row for row in policy_data.get("gate_decisions", [])
                         if isinstance(row, dict) and row.get("gate") == args.gate]
            if len(gate_rows) == 1 and (gate_rows[0].get("applicability") != "current project" or
                    gate_rows[0].get("conflicts") or gate_rows[0].get("user_decision_required")):
                raise PolicyBlocked("policy gate is unknown, conflicting, or awaits user decision")
        except PolicyBlocked:
            raise
        except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
            raise ReviewError(f"invalid --policy-receipt: {exc}") from None
    if not bound_inputs:
        print("DIAGNOSTIC: this is an unbound historical 1.1 review package; it can be read and validated, "
              "but cannot qualify for formal handoff. Use --formal with candidate binding to fail fast.", file=sys.stderr)
    if not math.isfinite(args.aspect_tolerance) or not 0 <= args.aspect_tolerance <= 0.005:
        raise ReviewError("--aspect-tolerance must be between 0 and 0.005; do not use loose DAR matching")
    if not math.isfinite(args.timeline_tolerance_frames) or not 0 <= args.timeline_tolerance_frames <= 0.5:
        raise ReviewError("--timeline-tolerance-frames must be between 0 and 0.5")
    ffmpeg = shutil.which(args.ffmpeg)
    ffprobe = shutil.which(args.ffprobe)
    if not ffmpeg or not ffprobe:
        raise ReviewError("ffmpeg and ffprobe must be available (or pass --ffmpeg/--ffprobe)")
    source = probe(Path(args.source), ffprobe)
    render = probe(Path(args.render), ffprobe)
    if source["sha256"] == render["sha256"]:
        raise ReviewError("source and whitebox files are byte-identical; refusing a self-comparison")
    if source["decoded_frames"] != render["decoded_frames"]:
        raise ReviewError(f"decoded frame count mismatch: source={source['decoded_frames']} render={render['decoded_frames']}")
    if len(source["frame_timestamps_sec"]) != len(render["frame_timestamps_sec"]):
        raise ReviewError("presentation timestamp count mismatch")
    source_ts, render_ts = source["frame_timestamps_sec"], render["frame_timestamps_sec"]
    deltas = [cur - prev for prev, cur in zip(source_ts, source_ts[1:])]
    frame_duration = sorted(deltas)[len(deltas) // 2] if deltas else float(Fraction(source["fps_den"], source["fps_num"]))
    max_timeline_drift_frames = max(abs((a - source_ts[0]) - (b - render_ts[0])) / frame_duration
                                    for a, b in zip(source_ts, render_ts))
    if max_timeline_drift_frames > args.timeline_tolerance_frames:
        raise ReviewError(f"per-frame timeline drift {max_timeline_drift_frames:.3f} source-frame units exceeds tolerance {args.timeline_tolerance_frames:.3f}")
    if (source["width"], source["height"], source["sample_aspect_ratio"]) != (
        render["width"], render["height"], render["sample_aspect_ratio"]
    ):
        raise ReviewError(
            "source/render raster geometry or sample aspect ratio differs; refusing resize/pad "
            f"(source={source['width']}x{source['height']} SAR {source['sample_aspect_ratio']}, "
            f"render={render['width']}x{render['height']} SAR {render['sample_aspect_ratio']})"
        )
    shots = load_shots(Path(args.shots), source["decoded_frames"])
    shots_digest = sha256(Path(args.shots))
    if bound_inputs:
        try:
            policy_summary = validate_formal_binding(policy_data, source["sha256"], shots_digest, args.gate)
        except ValueError as exc:
            raise ReviewError(f"invalid formal policy receipt: {exc}") from None
        if policy_summary["blocked_for_user_decision"]:
            raise PolicyBlocked("policy receipt has unresolved applicability or conflicts")
    try:
        contract = read_contract(args, source, shots, sha256(Path(args.shots)))
    except (ValueError, OSError) as exc:
        raise ReviewError(f'invalid candidate/scope: {exc}') from None
    # Keep the exact source documents that produced the bound review contract.
    evidence = {}
    if contract:
        evidence['policy-receipt.json'] = (None, hashlib.sha256(policy_bytes).hexdigest())
        for name, path, key in [('scene-state.json', args.scene_state, 'scene_state_file_sha256'),
                                ('shots.json', args.shots, 'shots_sha256')]:
            data = Path(path)
            if sha256(data) != contract[key]:
                raise ReviewError(f'{name} changed during preparation')
            evidence[name] = (data,contract[key])
        if load_shots(Path(args.shots), source['decoded_frames']) != shots:
            raise ReviewError('shot map changed during preparation')
        contract['evidence_bundle'] = 'bm-review-evidence/1'
        contract['policy_receipt_sha256'] = hashlib.sha256(policy_bytes).hexdigest()
        contract['policy_receipt_bundle'] = 'policy-receipt.json'
        if 'exposure_sha256' in contract:
            evidence['scene-state.bms'] = evidence.pop('scene-state.json')
            contract['evidence_bundle'] = 'bm-review-evidence/2'
    compact = getattr(args, 'compact_frames', False)
    cache = getattr(args, "source_package", None)
    if compact and (cache or not contract):
        raise ReviewError('compact frames require a bound candidate and original video, without --source-package')
    digest = getattr(args, "source_package_sha256", None)
    if bool(cache) != bool(digest):
        raise ReviewError("provide both --source-package and its independently locked --source-package-sha256")
    # Peak-space preflight: three native PNG sets (source, whitebox, stacked comparison)
    # are written before the review; a 5184x2160/472-frame shot is several GB.
    peak_estimate = int(source["decoded_frames"] * source["width"] * source["height"] * 12)
    fixed_bytes = sum(p.stat().st_size for p, _ in evidence.values() if p is not None) + (len(policy_bytes) if policy_bytes else 0)
    if compact:
        peak_estimate = int(source['decoded_frames'] * source['width'] * source['height'] * 6)
    peak_estimate += fixed_bytes
    anchor = Path(args.out).expanduser().resolve()
    if not anchor.exists():
        anchor = anchor.parent
    free = shutil.disk_usage(anchor).free
    print(f"PEAK ESTIMATE: {peak_estimate / 1024 ** 3:.2f} GB for {source['decoded_frames']} frames "
          f"({source['width']}x{source['height']}, native review evidence); free {free / 1024 ** 3:.2f} GB")
    limit_gb = getattr(args, "max_peak_gb", None)
    if limit_gb is not None and (not math.isfinite(limit_gb) or limit_gb <= 0):
        raise ReviewError('invalid --max-peak-gb')
    if limit_gb is not None and peak_estimate > float(limit_gb) * 1024 ** 3:
        raise ReviewError(f"estimated peak {peak_estimate / 1024 ** 3:.2f} GB exceeds --max-peak-gb {limit_gb}; "
                          "review a shorter range or free space first")
    if free < peak_estimate * 1.15 and not getattr(args, "allow_tight_space", False):
        raise ReviewError(f"insufficient free space: need ~{peak_estimate * 1.15 / 1024 ** 3:.2f} GB, "
                          f"free {free / 1024 ** 3:.2f} GB. Free space or pass --allow-tight-space.")
    # Decode each input independently in native raster order. Never put both videos
    # through a timestamp-synchronizing filter graph: that can duplicate/drop frames.
    # No scale/SAR normalization is allowed; comparison panels preserve decoded pixels.
    out = Path(args.out).expanduser().resolve()
    checkpoint = out / 'compact-panels.jsonl'
    if out.exists() and any(out.iterdir()):
        allowed = compact and checkpoint.is_file() and {p.name for p in out.iterdir()} <= {'frames',checkpoint.name}
        if not allowed:
            raise ReviewError(f"output directory is not empty: {out} (incomplete evidence retained; inspect before retry)")
    out.mkdir(parents=True, exist_ok=True)
    source_dir, render_dir = out / "source_frames", out / "whitebox_frames"
    frames_dir = out / "frames"
    if frames_dir.is_symlink():
        raise ReviewError('linked frame directory')
    frames_dir.mkdir(exist_ok=compact)
    if not compact:
        source_dir.mkdir(); render_dir.mkdir()
    n = source["decoded_frames"]
    try:
        if compact:
            extraction = {"mode": "compact_rgb_v1"}
            budget = None if limit_gb is None else int(limit_gb * 1024**3) - fixed_bytes
            identity = {'source_sha256':source['sha256'],'render_sha256':render['sha256'],
                        'gate':args.gate,'candidate_id':args.candidate_id,
                        'scene_signature':contract['scene_signature'],'shots_sha256':contract['shots_sha256']}
            packed = compact_pairs(ffmpeg, source, render, frames_dir, max_bytes=budget,
                                   checkpoint=checkpoint,identity=identity)
            hashes = packed['frames']
            extraction.update(checkpoint='compact-panels.jsonl',checkpoint_sha256=packed['checkpoint_sha256'],
                              checkpoint_protocol='bm-compact-panels/1',checkpoint_identity=identity)
        else:
            extraction = {"mode": "native_decode"}
            if cache:
                extraction = reuse_source_frames(cache, digest, source, args.shots, shots, source_dir, ffmpeg)
            inputs = ((render, render_dir),) if cache else ((source, source_dir), (render, render_dir))
            for video, directory in inputs:
                pattern = directory / "frame_%08d.png"
                run([ffmpeg, "-hide_banner", "-loglevel", "error", "-i", video["path"],
                     "-map", "0:v:0", "-fps_mode", "passthrough", "-start_number", "0", str(pattern)])
                decoded = sorted(directory.glob("frame_*.png"))
                if len(decoded) != n or any(p.name != f"frame_{i:08d}.png" for i, p in enumerate(decoded)):
                    raise ReviewError(f"native frame extraction incomplete for {video['path']}: expected {n}, got {len(decoded)}")
            for i in range(n):
                source_image = source_dir / f"frame_{i:08d}.png"
                render_image = render_dir / f"frame_{i:08d}.png"
                target = frames_dir / f"frame_{i:08d}.png"
                with Image.open(render_image) as top, Image.open(source_image) as bottom:
                    if top.size != bottom.size or top.size != (source["width"], source["height"]):
                        raise ReviewError(f"decoded raster size mismatch at frame {i}; no resampling is permitted")
                    top = top.convert("RGB")
                    bottom = bottom.convert("RGB")
                    comparison = Image.new("RGB", (top.width, top.height * 2))
                    comparison.paste(top, (0, 0)); comparison.paste(bottom, (0, top.height))
                    comparison.save(target, format="PNG", optimize=False)
    except Exception:
        if not compact:
            shutil.rmtree(out, ignore_errors=True)
        raise
    w, h = source["width"], source["height"]
    shot_for = {}
    for shot in shots:
        for i in range(shot["source_index0_start"], shot["source_index0_end"] + 1):
            shot_for[i] = shot["id"]
    records = []
    images = sorted(frames_dir.glob("frame_*.png"))
    if len(images) != n:
        raise ReviewError('wrong comparison count')
    for i, image in enumerate(images):
        expected = f"frame_{i:08d}.png"
        if image.name != expected:
            raise ReviewError(f"missing/non-contiguous comparison frame: expected {expected}, got {image.name}")
        record = {"source_index0": i, "frame_number1": i+1, "shot_id": shot_for[i],
                  "comparison_image": str(image.relative_to(out)), "comparison_sha256": sha256(image),
                  "whitebox_panel": "top", "source_panel": "bottom", "review_status": "unreviewed"}
        if compact:
            record.update(hashes[i])
        else:
            source_frame = source_dir / expected
            whitebox_frame = render_dir / expected
            record.update(source_frame_image=str(source_frame.relative_to(out)), source_frame_sha256=sha256(source_frame),
                          whitebox_frame_image=str(whitebox_frame.relative_to(out)), whitebox_frame_sha256=sha256(whitebox_frame))
        records.append(record)
    source_meta, render_meta = {k: v for k, v in source.items() if k != "frame_timestamps_sec"}, {k: v for k, v in render.items() if k != "frame_timestamps_sec"}
    manifest = {"protocol": PROTOCOL, "created_by": "frame_review.py", "source_extraction": extraction, "source_video": source_meta,
                "whitebox_video": render_meta, "gate": args.gate, "timeline": {"max_index_drift_frames": max_timeline_drift_frames,
                    "tolerance_frames": args.timeline_tolerance_frames, "timestamps_relative_to_first_frame": True},
                "comparison_layout": "whitebox_top_source_bottom",
                "comparison_warning": "Review panels require equal decoded raster dimensions/SAR. The validator compares images at native raster without resampling; differing source/render geometry is blocked.",
                "comparison_width": w, "comparison_height": h * 2,
                "peak_estimate_bytes": peak_estimate,
                "pixel_transform": "none; native decoded raster; whitebox panel above source panel", "shot_count": len(shots),
                "shots": shots, "expected_frame_reviews": n, "frames": records}
    if contract:
        for name, (path, expected) in evidence.items():
            if name == 'policy-receipt.json':
                (out / name).write_bytes(policy_bytes)
            else:
                independent_copy(path,out / name)
            if sha256(out / name) != expected:
                raise ReviewError(f'{name} changed during archival')
        manifest['review_contract'] = contract
        if args.gate == 'Q1_character':
            source_scope = Path(args.actor_scope).read_bytes()
            if hashlib.sha256(source_scope).hexdigest() != contract['actor_scope_sha256']:
                raise ReviewError('source actor scope changed during preparation')
            (out / 'actor-scope.json').write_bytes(source_scope)
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    gate_hint = args.gate or "按任务选择 Q0_scene 或 Q1_character，并在 reviews.json 中固定使用"
    prompt = f"""# Q0/Q1 全解码帧审核任务

本次审核门：{gate_hint}。必须按 manifest.json 逐一打开全部 {n} 张 comparison_image；不得抽帧替代。每张图上半是白模、下半是同一 source_index0 的原片。按 shot 顺序审阅；每帧都要有一条记录。

{"正式资格：本包已绑定候选；仍须完成 validate 并读取回执资格状态。" if contract else "醒目诊断：本包是未绑定候选的历史 1.1 包，只能回读，不能用于正式交接。"}

对每帧按 references/q0-q1-review.md 记录。Q0 场景审核的可比较尺寸/比例/相对间距逐项引用本项目 policy retrieval receipt 中确认的目标；没有有效回执时不得作正式判定。预测细节需列 assumptions 并可标 predicted_continue。Q1 角色动作审核使用项目确认的角色规则，不套用场景尺寸容差。每条明确差异须有证据区域；缺证据或无法判断才标 unknown。将结果保存为 reviews.json，协议 {PROTOCOL_12 if contract else "bm-ai-frame-review/1.1"}、根字段 gate 与 manifest gate 一致。完成后运行：

```
python tools/frame_review.py validate --manifest manifest.json --reviews reviews.json
```

此工具校验全帧覆盖、结构和证据身份，不替 AI 判断真实画面匹配，也不签用户 visual_pass。
"""
    if contract:
        prompt = prompt.replace(REVIEW_PROTOCOL, PROTOCOL_12)
        prompt += "\n请按 references/candidate-review.md 填写。绑定 manifest_sha256=" + sha256(out / 'manifest.json')
        prompt += "；Q1 逐人记录 actors，Q0 填 categories。可用 tools/review_journal.py 续审。\n"
    (out / "AI_REVIEW_INSTRUCTIONS.md").write_text(prompt, encoding="utf-8")
    print(f"PREPARED {n} frame pairs; manifest={out / 'manifest.json'}")
    return 0


def prune(args) -> int:
    """Delete the three native PNG sets only after a validation that recorded the verdict.

    The receipt binds the manifest *and* the reviewed bytes, so a later verdict swap cannot
    be replayed against deleted evidence. A review that is not formally eligible is kept by
    default; --allow-blocked archives it explicitly and flags the receipt.
    """
    manifest_path = Path(args.manifest).resolve()
    reviews_path = Path(args.reviews).resolve()
    root = manifest_path.parent
    receipt_path = root / "prune-receipt.json"
    if receipt_path.exists():
        print("nothing to prune: prune-receipt.json already present")
        return 0
    report_path = root / "prune-validation-report.json"
    if report_path.exists():
        report_path.unlink()
    guard = argparse.Namespace(manifest=str(manifest_path), reviews=str(reviews_path),
                               require_pass=False, report=str(report_path), evidence_dir=None)
    status = validate(guard)
    if status != 0:
        print("ERROR: validation failed; refusing to prune review evidence", file=sys.stderr)
        return status
    try:
        report = json.loads(report_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ReviewError(f"could not read the validation report for prune: {exc}") from None

    eligibility = report.get("formal_eligibility")
    allowed_blocked = bool(getattr(args, "allow_blocked", False))
    if eligibility != "eligible" and not allowed_blocked:
        print(f"REFUSED: review is not formally eligible "
              f"({report.get('formal_ineligible_reason') or eligibility}); native evidence kept. "
              f"Pass --allow-blocked only if you intend to archive a blocked run.", file=sys.stderr)
        return 3

    removed = []
    total_files = 0
    total_bytes = 0
    for name in ("frames", "source_frames", "whitebox_frames"):
        directory = root / name
        if not directory.is_dir():
            continue
        files = [path for path in directory.rglob("*") if path.is_file()]
        size = sum(path.stat().st_size for path in files)
        removed.append({"path": name, "files": len(files), "bytes": size})
        total_files += len(files)
        total_bytes += size
        shutil.rmtree(directory)
    payload = {
        "protocol": "bm-review-prune/1",
        "manifest": manifest_path.name,
        "manifest_sha256": sha256(manifest_path),
        "reviews": reviews_path.name,
        "reviews_sha256": report.get("reviews_sha256") or sha256(reviews_path),
        "validation": {
            "record_validation": report.get("record_validation"),
            "verdict": report.get("verdict"),
            "formal_eligibility": eligibility,
            "formal_ineligible_reason": report.get("formal_ineligible_reason"),
            "hard_block": report.get("hard_block"),
            "require_pass_exit": 0 if eligibility == "eligible" else 3,
        },
        "allowed_blocked": allowed_blocked,
        "pruned_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "removed": removed,
        "total_files": total_files,
        "total_bytes": total_bytes,
        "note": "native pixel evidence removed after the recorded validation; the receipt binds both the "
                "manifest and reviews bytes. Any later change to reviews.json is rejected on readback.",
    }
    receipt_path.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"PRUNED {total_files} files / {total_bytes / 1024 ** 3:.2f} GB; "
          f"eligibility={eligibility} allowed_blocked={allowed_blocked}; receipt {receipt_path}")
    if allowed_blocked and eligibility != "eligible":
        print("WARN: this prune archived a blocked/historical review; readback will stay non-passing.", file=sys.stderr)
    return 0


def validate(args) -> int:
    try:
        manifest_path = Path(args.manifest).resolve()
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        raw = json.loads(Path(args.reviews).read_text(encoding="utf-8"))
        if not isinstance(manifest, dict) or not isinstance(raw, dict):
            raise ValueError("manifest and reviews must be JSON objects")
        pruned = False
        receipt_blocked = False
        receipt_path = manifest_path.parent / "prune-receipt.json"
        if receipt_path.is_file():
            try:
                receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
                if receipt.get("manifest_sha256") == sha256(manifest_path):
                    current_reviews = sha256(Path(args.reviews))
                    bound_reviews = receipt.get("reviews_sha256")
                    if bound_reviews and bound_reviews != current_reviews:
                        print("ERROR: reviews.json changed after the native evidence was pruned "
                              f"(receipt binds {bound_reviews[:12]}…, current {current_reviews[:12]}…). "
                              "Formal readback refused: rebuild native evidence with frame_review.py prepare, "
                              "or open a new review round.", file=sys.stderr)
                        return 2
                    pruned = True
                    receipt_blocked = bool(receipt.get("allowed_blocked")) or \
                        (receipt.get("validation") or {}).get("formal_eligibility") != "eligible"
            except (OSError, UnicodeError, json.JSONDecodeError, TypeError):
                pruned = False
            if pruned:
                print("WARN: native frame evidence was pruned under the bound review; "
                      "pixel-level panel check is skipped (receipt matches manifest and reviews)",
                      file=sys.stderr)
        reviewer = raw["reviewer"]
        records = raw["records"]
        review_protocol = raw.get("protocol")
        if manifest.get("protocol") != PROTOCOL:
            raise ValueError("unsupported manifest protocol")
        if review_protocol not in (LEGACY_REVIEW_PROTOCOL, REVIEW_PROTOCOL, PROTOCOL_12):
            raise ValueError("unsupported review protocol")
        if not isinstance(reviewer, dict) or not reviewer.get("model") or not reviewer.get("review_date"):
            raise ValueError("reviewer.model and reviewer.review_date are required")
        schema_name = "ai-frame-reviews-v1.0.schema.json" if review_protocol == LEGACY_REVIEW_PROTOCOL else "ai-frame-reviews.schema.json"
        if review_protocol == PROTOCOL_12:
            schema_name = 'ai-frame-reviews-v1.2.schema.json'
        schema_path = Path(__file__).resolve().parents[1] / "schemas" / schema_name
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        schema_errors = sorted(Draft202012Validator(schema, format_checker=FormatChecker()).iter_errors(raw),
                               key=lambda e: (list(map(str, e.absolute_path)), e.message))
        if schema_errors:
            first = schema_errors[0]
            location = "/".join(map(str, first.absolute_path)) or "<root>"
            raise ValueError(f"AI review schema error at {location}: {first.message}")
        if not isinstance(records, list):
            raise ValueError("reviews.records must be an array")
    except (OSError, UnicodeError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        print(f"ERROR: {exc}")
        return 2
    for label in ("source_video", "whitebox_video"):
        meta = manifest.get(label)
        if not isinstance(meta, dict) or not isinstance(meta.get("path"), str):
            print(f"ERROR: {label} is missing or its metadata/path is invalid")
            return 2
        media_path = Path(meta["path"])
        if not media_path.is_file() or sha256(media_path) != manifest[label].get("sha256"):
            print(f"ERROR: {label} is missing or changed since prepare")
            return 2
    manifest_frames = manifest.get("frames", [])
    n_expected = manifest.get("expected_frame_reviews")
    source_meta, render_meta = manifest.get("source_video", {}), manifest.get("whitebox_video", {})
    if (not isinstance(n_expected, int) or n_expected < 1 or not isinstance(manifest_frames, list) or
        n_expected != len(manifest_frames) or source_meta.get("decoded_frames") != n_expected or
        render_meta.get("decoded_frames") != n_expected):
        print("ERROR: manifest frame count is inconsistent with both video metadata records")
        return 2
    shots = manifest.get("shots")
    if (not isinstance(shots, list) or manifest.get("comparison_layout") != "whitebox_top_source_bottom" or
            manifest.get("shot_count") != len(shots)):
        print("ERROR: manifest protocol/layout/shot count is invalid")
        return 2
    if not isinstance(shots, list) or not shots:
        print("ERROR: manifest shot map is missing")
        return 2
    bound = review_protocol == PROTOCOL_12
    modern = review_protocol != LEGACY_REVIEW_PROTOCOL
    gate = raw.get('gate') if modern else None
    contract = manifest.get('review_contract')
    actor_frames = {}
    evidence_verified = False
    evidence_source = None
    if bound != bool(contract):
        print('ERROR: candidate-bound manifests require protocol 1.2; historical pairs must be prepared again for formal review')
        return 2
    if bound:
        if (not isinstance(contract, dict) or contract.get('protocol') != PROTOCOL_12 or
                raw['manifest_sha256'] != sha256(manifest_path) or gate != manifest.get('gate')):
            print('ERROR: review does not match the frozen candidate manifest/gate')
            return 2
        try:
            policy_path = manifest_path.parent / 'policy-receipt.json'
            policy_bytes = policy_path.read_bytes()
            policy_data = json.loads(policy_bytes)
            if hashlib.sha256(policy_bytes).hexdigest() != contract.get('policy_receipt_sha256'):
                raise ValueError('policy receipt SHA-256 mismatch')
            if contract.get('policy_receipt_bundle') != 'policy-receipt.json':
                raise ValueError('policy receipt bundle reference is missing')
            policy_summary = validate_formal_binding(policy_data, source_meta.get('sha256'), contract.get('shots_sha256'), gate)
            if policy_summary['blocked_for_user_decision']:
                print('BLOCKED: policy receipt has unresolved applicability or conflicts')
                return 3
        except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
            print(f'ERROR: candidate policy receipt: {exc}')
            return 2
        marker = contract.get('evidence_bundle')
        detached = getattr(args, 'evidence_dir', None)
        if marker is not None and detached:
            print('ERROR: sealed packages must use their own evidence, not --evidence-dir')
            return 2
        if marker is not None or detached:
            try:
                if marker is not None and marker not in ('bm-review-evidence/1','bm-review-evidence/2'):
                    raise ValueError('unrecognized evidence bundle')
                evidence_dir = Path(detached).resolve() if detached else manifest_path.parent
                scene_path = evidence_dir / ('scene-state.bms' if marker == 'bm-review-evidence/2' else 'scene-state.json')
                shot_path = evidence_dir / 'shots.json'
                for item,key in ((scene_path,'scene_state_file_sha256'),(shot_path,'shots_sha256')):
                    if item.is_symlink() or sha256(item) != contract.get(key):
                        raise ValueError(f'{item.name} evidence hash mismatch')
                if load_shots(shot_path, n_expected) != shots:
                    raise ValueError('packaged shot map differs from manifest')
                binding = read_scene(scene_path,source_meta)
                if (('exposure_sha256' in binding) != (marker == 'bm-review-evidence/2')
                        or any(contract.get(k)!=v for k,v in binding.items())):
                    raise ValueError('packaged scene-state signature/timeline mismatch')
                evidence_verified = True
                evidence_source = 'verified_detached' if detached else 'packaged'
            except (OSError, ValueError, KeyError, TypeError, ReviewError) as exc:
                print(f'ERROR: candidate evidence: {exc}')
                return 2
        if gate == 'Q1_character':
            try:
                p = manifest_path.parent / 'actor-scope.json'
                data = p.read_bytes()
                if hashlib.sha256(data).hexdigest() != contract.get('actor_scope_sha256') or json.loads(data) != contract.get('actor_scope'):
                    raise ValueError('actor-scope evidence changed')
                actor_frames = expand_scope(contract['actor_scope'], source_meta['sha256'], contract['shots_sha256'], shots)
            except (OSError, ValueError, KeyError, TypeError) as exc:
                print(f'ERROR: {exc}')
                return 2
    if modern and manifest.get("gate") not in (None, gate):
        print("ERROR: review gate does not match the prepared manifest gate")
        return 2
    shot_ranges = []
    for shot in shots:
        if not isinstance(shot, dict) or not isinstance(shot.get("id"), str):
            print("ERROR: invalid manifest shot record")
            return 2
        start, end = shot.get("source_index0_start"), shot.get("source_index0_end")
        if type(start) is not int or type(end) is not int:
            print("ERROR: manifest shot range needs integer start and end")
            return 2
        shot_ranges.append((start, end, shot["id"]))
    shot_ranges.sort()
    if shot_ranges[0][0] != 0 or shot_ranges[-1][1] != n_expected - 1 or any(
        b < a or
        (j and a != shot_ranges[j - 1][1] + 1)
        for j, (a, b, _) in enumerate(shot_ranges)
    ):
        print("ERROR: manifest shot ranges do not continuously cover source frames")
        return 2
    compact = manifest.get('source_extraction',{}).get('mode') == 'compact_rgb_v1'
    if compact:
        if not bound or (manifest.get('comparison_width'), manifest.get('comparison_height')) != (source_meta['width'], 2 * source_meta['height']):
            raise ReviewError('compact frames require a bound, native raster')
        if not pruned:
            if manifest['source_extraction'].get('checkpoint') != 'compact-panels.jsonl':
                raise ReviewError('invalid compact journal path')
            checkpoint = manifest_path.parent / 'compact-panels.jsonl'
            extraction = manifest['source_extraction']
            if (not checkpoint.is_file() or checkpoint.is_symlink() or
                sha256(checkpoint) != extraction.get('checkpoint_sha256')):
                raise ReviewError('compact frame checkpoint changed')
            lines=checkpoint.read_bytes().splitlines()
            if not lines or json.loads(lines[0]) != {'protocol':'bm-compact-panels/1','identity':extraction.get('checkpoint_identity')}:
                raise ReviewError('compact journal identity mismatch')
            expected_identity = {'source_sha256':source_meta['sha256'], 'render_sha256':render_meta['sha256'],
                                 'gate':gate, 'candidate_id':contract['candidate_id'],
                                 'scene_signature':contract['scene_signature'], 'shots_sha256':contract['shots_sha256']}
            if extraction['checkpoint_identity'] != expected_identity:
                raise ReviewError('wrong compact checkpoint identity')
            cp_rows=[json.loads(line) for line in lines[1:]]
            if len(cp_rows)!=n_expected or any(r.get('i')!=i or r.get('native')!={k:manifest_frames[i].get(k) for k in ('whitebox_rgb_sha256','source_rgb_sha256')} or r.get('comparison_sha256')!=manifest_frames[i].get('comparison_sha256') for i,r in enumerate(cp_rows)):
                raise ReviewError('compact frame journal does not match the frozen manifest')
            compact_pairs(shutil.which(getattr(args,'ffmpeg','ffmpeg')), source_meta, manifest['whitebox_video'],
                          manifest_path.parent / 'frames', check=manifest_frames)
    expected = {}
    for row in manifest_frames:
        if not isinstance(row, dict) or not isinstance(row.get("source_index0"), int):
            print("ERROR: invalid manifest frame row")
            return 2
        if row["source_index0"] in expected:
            print(f"ERROR: duplicate manifest source_index0={row['source_index0']}")
            return 2
        expected[row["source_index0"]] = row
        if compact:
            if not pruned and sha256(manifest_path.parent / row['comparison_image']) != row.get('comparison_sha256'):
                raise ReviewError('modified compact comparison evidence')
            continue
        if not all(isinstance(row.get(k), str) for k in ("comparison_image", "source_frame_image", "whitebox_frame_image")):
            print(f"ERROR: invalid frame evidence path for frame {row['source_index0']}")
            return 2
        if pruned:
            continue
        image = (manifest_path.parent / row["comparison_image"]).resolve()
        panel_paths = []
        for path_key, hash_key, label in (("source_frame_image", "source_frame_sha256", "source"),
                                          ("whitebox_frame_image", "whitebox_frame_sha256", "whitebox")):
            panel = (manifest_path.parent / row.get(path_key, "")).resolve()
            if not panel.is_relative_to(manifest_path.parent) or not panel.is_file() or sha256(panel) != row.get(hash_key):
                print(f"ERROR: missing or modified {label} decoded-frame evidence for frame {row['source_index0']}")
                return 2
            panel_paths.append(panel)
        if not image.is_relative_to(manifest_path.parent) or not image.is_file() or sha256(image) != row.get("comparison_sha256"):
            print(f"ERROR: missing or modified comparison evidence for frame {row['source_index0']}")
            return 2
        try:
            with Image.open(image) as comparison, Image.open(panel_paths[0]) as source_panel, Image.open(panel_paths[1]) as whitebox_panel:
                comparison = comparison.convert("RGB")
                source_panel = source_panel.convert("RGB")
                whitebox_panel = whitebox_panel.convert("RGB")
                w, h = manifest.get("comparison_width"), manifest.get("comparison_height") // 2
                if comparison.size != (w, h * 2) or source_panel.size != (w, h) or whitebox_panel.size != (w, h):
                    raise ValueError("panel dimensions do not match manifest")
                if comparison.crop((0, 0, w, h)).tobytes() != whitebox_panel.tobytes() or comparison.crop((0, h, w, h * 2)).tobytes() != source_panel.tobytes():
                    raise ValueError("comparison panels differ from native decoded-frame evidence")
        except (OSError, ValueError, TypeError):
            print(f"ERROR: comparison PNG panels do not match decoded evidence at frame {row['source_index0']}")
            return 2
    if set(expected) != set(range(len(expected))):
        print("ERROR: manifest source indices are not contiguous from zero")
        return 2
    seen = set()
    issue_ids = set()
    errors = []
    p0 = p1 = p2 = unknown = 0
    repair_frames = predicted_frames = tolerance_frames = 0
    allowed_v11_statuses = {"aligned", "within_tolerance", "predicted_continue", "needs_repair", "unknown"}
    allowed_v11_outcomes = {"aligned", "within_tolerance", "predicted_continue", "deviation", "unknown", "not_visible", "not_in_scope"}
    for pos, record in enumerate(records):
        if not isinstance(record, dict):
            errors.append(f"record {pos}: review record must be an object")
            continue
        idx = record.get("source_index0")
        if not isinstance(idx, int) or idx not in expected:
            errors.append(f"record {pos}: invalid/unexpected source_index0={idx}")
            continue
        if idx in seen:
            errors.append(f"duplicate review for source_index0={idx}")
            continue
        seen.add(idx)
        shot_expected = next((sid for start, end, sid in shot_ranges if start <= idx <= end), None)
        if record.get("shot_id") != shot_expected:
            errors.append(f"frame {idx}: shot_id does not match manifest shot range")
        if record.get("frame_number1") != idx + 1:
            errors.append(f"frame {idx}: frame_number1 must equal source_index0+1")
        if record.get("shot_id") != expected[idx].get("shot_id"):
            errors.append(f"frame {idx}: shot_id mismatch")
        if record.get("comparison_sha256") != expected[idx].get("comparison_sha256"):
            errors.append(f"frame {idx}: comparison evidence hash mismatch")
        status = record.get("status")
        if not isinstance(record.get("confidence"), (int, float)) or not 0 <= record["confidence"] <= 1:
            errors.append(f"frame {idx}: confidence must be in [0,1]")
        categories = record.get("categories")
        actors_review = bound and gate == 'Q1_character'
        if actors_review:
            categories = {}
        elif not isinstance(categories, dict) or set(categories) != set(CATEGORIES):
            errors.append(f"frame {idx}: categories must contain exactly {list(CATEGORIES)}")
            categories = {}
        issues = record.get("issues")
        if not isinstance(issues, list):
            errors.append(f"frame {idx}: issues must be an array")
            issues = []
        issue_categories = {x.get("category") for x in issues if isinstance(x, dict)}
        outcomes = set(categories.values())

        if modern:
            observations = actor_results(record, actor_frames[idx], errors) if actors_review else [(None, k, v) for k, v in categories.items()]
            outcomes = {v for _, _, v in observations}
            if not actors_review and not any(v != 'not_in_scope' for _, _, v in observations):
                errors.append(f'frame {idx}: entire gate cannot be not_in_scope')
            if bound and gate == 'Q0_scene':
                if any(categories[k] != 'not_in_scope' for k in ('character_pose','action_timing')) or not any(categories[k] not in {'not_visible','not_in_scope'} for k in SCENE):
                    errors.append(f'frame {idx}: Q0 requires a scene observation or explicit unknown')
                if all(categories[k] in {'not_visible','not_in_scope'} for k in ('scene_camera','composition_scale','lighting_visibility')):
                    errors.append(f'frame {idx}: Q0 requires camera, projection or visibility evidence')
            if status not in allowed_v11_statuses:
                errors.append(f"frame {idx}: invalid 1.1 status {status}")
            for category, outcome in categories.items():
                if outcome not in allowed_v11_outcomes:
                    errors.append(f"frame {idx}: invalid {category} outcome {outcome}")
            assumptions = record.get("assumptions", [])
            if not isinstance(assumptions, list):
                errors.append(f"frame {idx}: assumptions must be an array")
                assumptions = []
            metrics = record.get("metrics", [])
            if not isinstance(metrics, list):
                errors.append(f"frame {idx}: metrics must be an array")
                metrics = []
            over_tolerance = False
            for metric_pos, metric in enumerate(metrics):
                if not isinstance(metric, dict):
                    errors.append(f"frame {idx} metric {metric_pos}: metric must be an object")
                    continue
                ref_value, model_value = metric.get("reference_value"), metric.get("model_value")
                reported_error, tolerance = metric.get("relative_error_pct"), metric.get("tolerance_pct")
                if not isinstance(ref_value, (int, float)) or not isinstance(model_value, (int, float)):
                    errors.append(f"frame {idx} metric {metric_pos}: reference/model values must be numeric")
                    continue
                if ref_value == 0:
                    if reported_error is not None or tolerance is not None:
                        errors.append(f"frame {idx} metric {metric_pos}: relative error/tolerance is undefined for a zero reference; use another metric")
                    continue
                if bound and gate == 'Q0_scene' and (reported_error is not None or tolerance is not None):
                    metric_name, metric_unit = metric.get('name'), metric.get('unit_or_basis')
                    gate_rows = [row for row in policy_data.get('gate_decisions', []) if row.get('gate') == gate]
                    declared = gate_rows[0].get('relative_tolerances', []) if len(gate_rows) == 1 else []
                    matches = [row for row in declared if row.get('name') == metric_name and row.get('unit') == metric_unit]
                    if len(matches) != 1:
                        errors.append(f"frame {idx} metric {metric_pos}: Q0 relative metric name/unit is not uniquely declared by policy receipt")
                    elif tolerance is None or not math.isclose(float(tolerance), float(matches[0]['tolerance_pct']), rel_tol=0, abs_tol=1e-9):
                        errors.append(f"frame {idx} metric {metric_pos}: tolerance_pct does not match policy receipt")
                computed_error = relative_error_pct(ref_value, model_value)
                if reported_error is not None and not math.isclose(float(reported_error), computed_error, rel_tol=0.01, abs_tol=0.05):
                    errors.append(f"frame {idx} metric {metric_pos}: reported relative_error_pct does not match reference/model values")
                if tolerance is not None and not within_tolerance(computed_error, tolerance):
                    over_tolerance = True
            if over_tolerance and status in ("aligned", "within_tolerance", "predicted_continue"):
                errors.append(f"frame {idx}: a recorded metric exceeds its tolerance but status is non-blocking")
            expected_status = frame_status(outcomes)
            if status != expected_status:
                errors.append(f'frame {idx}: {status} conflicts with observations; expected {expected_status}')
            if 'unknown' in outcomes and not record.get('unknown_reason','').strip():
                errors.append(f'frame {idx}: unknown category requires unknown_reason')
            if 'predicted_continue' in outcomes and not assumptions:
                errors.append(f'frame {idx}: predicted_continue requires evidence-backed assumptions')
            if bound and gate == 'Q0_scene' and 'within_tolerance' in outcomes and not any(m.get('tolerance_pct') is not None and m.get('reference_value') for m in metrics):
                errors.append(f'frame {idx}: Q0 tolerated comparison requires a nonzero reference and applicable tolerance')
            pairs = {(a, k) for a,k,v in observations if v == 'deviation'}
            if pairs != {(item.get('actor_id'),item['category']) for item in issues}:
                errors.append(f'frame {idx}: each deviation requires a matching issue for that actor and category')
            if bound and {(a,k) for a,k,v in observations if v == 'predicted_continue'} != {(item.get('actor_id'),item['category']) for item in assumptions}:
                errors.append(f'frame {idx}: each prediction requires its own actor/category assumption')
            repair_frames += 'deviation' in outcomes
            predicted_frames += 'predicted_continue' in outcomes
            tolerance_frames += 'within_tolerance' in outcomes
            unknown += 'unknown' in outcomes
        else:
            if not isinstance(status, str) or status not in STATUSES:
                errors.append(f"frame {idx}: status must be one of {sorted(STATUSES)}")
            for category, outcome in categories.items():
                if not isinstance(outcome, str) or outcome not in ("aligned", "deviation", "unknown", "not_visible"):
                    errors.append(f"frame {idx}: invalid {category} outcome {outcome}")
            if status == "aligned" and (issues or "deviation" in outcomes or "unknown" in outcomes):
                errors.append(f"frame {idx}: aligned status conflicts with issue/category results")
            if status == "deviation" and not issues:
                errors.append(f"frame {idx}: deviation requires at least one evidence-backed issue")
            if status == "unknown" and (not record.get("unknown_reason") or "unknown" not in outcomes):
                errors.append(f"frame {idx}: unknown requires an unknown category and unknown_reason")
            if "unknown" in outcomes and not record.get("unknown_reason"):
                errors.append(f"frame {idx}: unknown category requires unknown_reason")
            if any(value == "deviation" and category not in issue_categories for category, value in categories.items()):
                errors.append(f"frame {idx}: each deviation category requires a matching issue")
            if any(issue.get("category") in categories and categories[issue.get("category")] != "deviation"
                   for issue in issues if isinstance(issue, dict)):
                errors.append(f"frame {idx}: issue category must be marked deviation")
            if status == "unknown": unknown += 1

        if not actors_review and status == "aligned" and any(x == "not_visible" for x in outcomes) and not record.get("notes"):
            errors.append(f"frame {idx}: not_visible categories require a note")
        for issue_pos, issue in enumerate(issues):
            if not isinstance(issue, dict):
                errors.append(f"frame {idx} issue {issue_pos}: issue must be an object")
                continue
            issue_id = issue.get("issue_id")
            if not isinstance(issue_id, str) or not issue_id:
                errors.append(f"frame {idx} issue {issue_pos}: issue_id required")
            elif (issue.get('observation_id') if bound else issue_id) in issue_ids:
                errors.append(f"frame {idx} issue {issue_pos}: duplicate issue_id {issue_id}")
            else:
                issue_ids.add(issue['observation_id'] if bound else issue_id)
            if (not isinstance(issue.get("severity"), str) or issue.get("severity") not in SEVERITIES or
                not isinstance(issue.get("category"), str) or issue.get("category") not in CATEGORIES):
                errors.append(f"frame {idx} issue {issue_pos}: invalid severity/category")
            if not issue.get("description"):
                errors.append(f"frame {idx} issue {issue_pos}: description required")
            evidence = issue.get("evidence")
            if not isinstance(evidence, dict) or evidence.get("panel") not in ("source", "whitebox", "both"):
                errors.append(f"frame {idx} issue {issue_pos}: evidence.panel must be source/whitebox/both")
            elif "bbox_norm" in evidence:
                if evidence.get("panel") == "both" and evidence.get("bbox_panel") not in ("source", "whitebox"):
                    errors.append(f"frame {idx} issue {issue_pos}: bbox_panel is required when panel=both")
                box = evidence["bbox_norm"]
                if (not isinstance(box, list) or len(box) != 4 or
                    not all(isinstance(v, (int, float)) and 0 <= v <= 1 for v in box) or
                    box[2] <= box[0] or box[3] <= box[1]):
                    errors.append(f"frame {idx} issue {issue_pos}: bbox_norm must be valid [x1,y1,x2,y2] in 0..1")
            if issue.get("severity") == "P0": p0 += 1
            if issue.get("severity") == "P1": p1 += 1
            if issue.get("severity") == "P2": p2 += 1
    missing = sorted(set(expected) - seen)
    if missing:
        errors.append(f"missing {len(missing)} frame reviews; first indices={missing[:20]}")
    if len(records) != len(expected):
        errors.append(f"review record count {len(records)} != expected frame count {len(expected)}")
    if errors:
        for error in errors[:200]: print("FAIL", error)
        if len(errors) > 200: print(f"... {len(errors)-200} additional failures")
        print(f"COVERAGE {len(seen)}/{len(expected)}")
        return 1
    if modern:
        deviations = repair_frames
        verdict = ("needs_repair" if repair_frames else "review_incomplete" if unknown else
                   "pass_with_predictions" if predicted_frames else "pass_within_tolerance")
        hard_block = bool(repair_frames or unknown)
    else:
        deviations = sum(1 for record in records if record.get("status") == "deviation")
        verdict = ("blocked_p0" if p0 else "blocked_deviation" if deviations else
                   "blocked_unknown" if unknown else "ai_frame_review_pass")
        hard_block = bool(p0 or p1 or p2 or unknown)
    formal_eligibility = "eligible" if bound and evidence_verified and not hard_block else "ineligible"
    if not bound:
        formal_ineligible_reason = "historical_protocol_missing_candidate_binding"
    elif not evidence_verified:
        formal_ineligible_reason = "candidate_evidence_not_verified"
    elif hard_block:
        formal_ineligible_reason = "review_has_blocking_findings"
    else:
        formal_ineligible_reason = None
    result = {"protocol": review_protocol, "status": "complete", "verdict": verdict,
              "record_validation": "passed", "formal_eligibility": formal_eligibility,
              "formal_ineligible_reason": formal_ineligible_reason,
              "review_gate": gate, "source_video_sha256": source_meta.get("sha256"),
              "whitebox_video_sha256": render_meta.get("sha256"),
              "reviews_sha256": sha256(Path(args.reviews)),
              "frames_expected": len(expected), "frames_reviewed": len(seen),
              "coverage": 1.0 if expected else 0.0, "issues": {"P0": p0, "P1": p1, "P2": p2},
              "unknown_frames": unknown, "deviation_frames": deviations,
              "predicted_continue_frames": predicted_frames if modern else 0,
              "within_tolerance_frames": tolerance_frames if modern else 0,
              "hard_block": hard_block,
              "p0_hard_fail_count": p0, "visual_pass": "user_only",
              "reviewer": reviewer, "manifest_sha256": sha256(manifest_path)}
    if bound:
        result.update({k: contract[k] for k in ('candidate_id','scene_signature','shots_sha256','actor_scope_sha256','scene_state_file_sha256','exposure_sha256','source_blend_sha256','identity_sha256','policy_receipt_sha256') if k in contract})
        result['candidate_evidence_verified'] = evidence_verified  # 1.6.0 consumers
        result['candidate_evidence_status'] = 'verified' if evidence_verified else 'unverified'
        result['candidate_evidence_source'] = evidence_source
        if not evidence_verified:
            result['formal_ineligible_detail'] = 'Supply the exact locked scene-state.json and shots.json with --evidence-dir or prepare a separate run.'
        if actor_frames:
            result['actor_observations'] = sum(len(roles) for roles in actor_frames.values())
    out = Path(args.report) if args.report else Path(args.reviews).with_name("validation-report.json")
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False))
    return 3 if getattr(args, "require_pass", False) and (formal_eligibility != "eligible" or receipt_blocked) else 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("prepare", help="extract native-raster, frame-index-aligned whitebox/source PNG pairs for every frame")
    p.add_argument("--source", required=True)
    p.add_argument("--render", required=True)
    p.add_argument("--shots", required=True, help="approved inclusive source-index ranges JSON")
    p.add_argument("--out", required=True)
    p.add_argument('--candidate-id', help='ID of the candidate for a formal 1.2 run')
    p.add_argument('--formal', action='store_true', help='fail before media probing unless candidate binding inputs are complete')
    p.add_argument('--scene-state', help='measured scene/camera JSON or BMSTATE archive')
    p.add_argument('--compact-frames',action='store_true',help='write only native stacked frames; validate by independent video replay')
    p.add_argument('--actor-scope', help='source-bound interval roster with visibility per actor (required for formal Q1)')
    p.add_argument('--policy-receipt', help='temporary WeKnora semantic synthesis receipt bound to source and shots')
    p.add_argument("--source-package", help="optional trusted prepare_measurement_package.py manifest.jsonl (native PNGs); re-decodes candidate, never reuses reviews")
    p.add_argument("--source-package-sha256", help="digest from a previously trusted M0 receipt; required for --source-package")
    p.add_argument("--gate", choices=("Q0_scene", "Q1_character"), help="review gate to bind into the manifest")
    p.add_argument("--ffmpeg", default="ffmpeg")
    p.add_argument("--ffprobe", default="ffprobe")
    p.add_argument("--aspect-tolerance", type=float, default=0.001)
    p.add_argument("--timeline-tolerance-frames", type=float, default=0.5,
                   help="maximum per-index presentation-time drift after origin alignment")
    p.add_argument("--max-peak-gb", type=float,
                   help="refuse to prepare if the estimated three-set peak exceeds this many GB")
    p.add_argument("--allow-tight-space", action="store_true",
                   help="continue even if free disk space is below the estimated peak (unsafe)")
    p.set_defaults(func=prepare)
    pr = sub.add_parser("prune", help="after a passing validation, delete the three native PNG sets and keep a receipt")
    pr.add_argument("--manifest", required=True)
    pr.add_argument("--reviews", required=True, help="must pass validate before anything is deleted")
    pr.add_argument("--allow-blocked", action="store_true",
                    help="archive a blocked/historical review explicitly; the receipt stays non-passing")
    pr.set_defaults(func=prune)
    v = sub.add_parser("validate", help="validate complete AI reviews without scoring their visual truth")
    v.add_argument("--manifest", required=True)
    v.add_argument("--reviews", required=True)
    v.add_argument("--report")
    v.add_argument("--ffmpeg", default="ffmpeg", help="compact pair replay decoder")
    v.add_argument("--evidence-dir", help="old 1.2 manifests only: exact frozen scene-state.json and shots.json, without rewriting records")
    v.add_argument("--require-pass", action="store_true", help="exit 3 for a blocked or historical-only verdict")
    v.set_defaults(func=validate)
    args = parser.parse_args(argv)
    try:
        code = args.func(args)
    except PolicyBlocked as exc:
        print(f"BLOCKED: {exc}", file=sys.stderr)
        code = 3
    except (ReviewError, ValueError, OSError, subprocess.SubprocessError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        code = 2
    if args.command == "validate" and code in (1, 2):
        print(json.dumps({"record_validation": "failed", "formal_eligibility": "ineligible",
                          "exit_code": code}), file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
