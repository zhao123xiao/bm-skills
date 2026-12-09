#!/usr/bin/env python3
"""Prepare the two-set measurement frame package (keyframes + all frames).

Contract v2.0 replaces the per-shot frame explosion with exactly two flat raster
sets plus Markdown:

    measurement/
      keyframe-survey.md      # scene measurement report (agent-written)
      full-frame-index.md     # one row per decoded frame
      issues.md               # problem ledger: frame path + pixel bbox, never a crop
      manifest.jsonl          # machine-readable index, hashes, sizes
      frames/keyframes/       # native-resolution lossless PNG, flat, f%06d
      frames/all-frames/      # every decoded frame, native resolution, JPEG

There is no per-shot directory, no overlay/board/thumbnail directory, and no
cropped derivative image. A defect is recorded in ``issues.md`` as a bounding
box in native pixels pointing at the frame that already exists. Downstream agents
read frames by index range, not by folder.

This tool extracts and indexes evidence only. It does not detect shots, choose
semantic keyframes (the orchestrator must justify each one), measure geometry, or
make visual judgments.

Two-step mode (bm-skills 2.4.0, references/frame-vector-keyframe.md):

    1. build with ``--keyframes none``  -> all-frames set only, keyframe_count 0,
       keyframe_status "pending_selection" (frames then go to the per-video KB as vectors)
    2. after the agent picks keyframes from the vectors (wb_keyframe_commit.py):
       ``--add-keyframes keyframes.json --out <package> --video <source>``
       -> re-hashes every all-frame JPEG, checks the source SHA, decodes only the chosen
          frames losslessly from the source, proves each PNG is the same frame as its
          JPEG, then updates manifest / survey / index. issues.md is never touched.
          Refuses (nothing changed) if the survey or index was already edited.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

PROTOCOL = "bm-measurement-frame-package/2.0"
SAFE_ID = re.compile(r"^[A-Za-z0-9_-]{1,32}$")
FRAME_FILE = re.compile(r"^f(\d{6})\.(png|jpg)$")
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".bmp", ".exr"}
KEYFRAME_DIR = Path("frames") / "keyframes"
ALL_FRAME_DIR = Path("frames") / "all-frames"
SEVERITIES = ("blocker", "major", "minor", "note")
STATUSES = ("open", "fixed", "accepted", "unknown")
ISSUE_COLUMNS = ("issue_id", "shot", "frame", "frame_path", "bbox_px", "region",
                 "severity", "observation", "evidence", "status")


class PackageError(Exception):
    pass


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def run_json(command: list[str]) -> dict[str, Any]:
    try:
        result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace")
    except OSError as exc:
        raise PackageError(f"could not execute {command[0]}: {exc}") from None
    if result.returncode:
        raise PackageError(result.stderr.strip()[-3000:] or f"command failed ({result.returncode})")
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise PackageError(f"tool did not return valid JSON: {exc}") from None


def probe_video(video: Path, ffprobe: str) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    stream_doc = run_json([
        ffprobe, "-v", "error", "-count_frames", "-select_streams", "v:0",
        "-show_entries",
        "stream=codec_name,width,height,sample_aspect_ratio,avg_frame_rate,r_frame_rate,time_base,nb_read_frames",
        "-of", "json", str(video),
    ])
    streams = stream_doc.get("streams", [])
    if len(streams) != 1:
        raise PackageError("expected exactly one selected primary video stream")
    stream = streams[0]
    try:
        width, height = int(stream["width"]), int(stream["height"])
    except (KeyError, TypeError, ValueError):
        raise PackageError("video width/height are unavailable") from None
    if width < 1 or height < 1:
        raise PackageError("video dimensions must be positive")

    frame_doc = run_json([
        ffprobe, "-v", "error", "-select_streams", "v:0", "-show_frames",
        "-show_entries", "frame=best_effort_timestamp,best_effort_timestamp_time,pts,pts_time",
        "-of", "json", str(video),
    ])
    frames = frame_doc.get("frames", [])
    if not frames:
        raise PackageError("ffprobe returned no decoded video frames")
    declared_count = stream.get("nb_read_frames")
    if declared_count not in (None, "N/A"):
        try:
            if int(declared_count) != len(frames):
                raise PackageError(f"ffprobe count_frames={declared_count} but show_frames returned {len(frames)}")
        except ValueError:
            raise PackageError(f"invalid nb_read_frames value: {declared_count}") from None
    meta = {
        "codec": stream.get("codec_name"),
        "width": width,
        "height": height,
        "sample_aspect_ratio": stream.get("sample_aspect_ratio"),
        "avg_frame_rate": stream.get("avg_frame_rate"),
        "r_frame_rate": stream.get("r_frame_rate"),
        "time_base": stream.get("time_base"),
        "decoded_frames": len(frames),
    }
    return meta, frames


def load_shots(path: Path, n_frames: int) -> list[dict[str, Any]]:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise PackageError(f"could not read shots JSON: {exc}") from None
    shots = raw.get("shots") if isinstance(raw, dict) else raw
    if not isinstance(shots, list) or not shots:
        raise PackageError("shots JSON must contain a non-empty shots array")
    normalized = []
    for position, shot in enumerate(shots):
        if not isinstance(shot, dict):
            raise PackageError(f"shot {position} must be an object")
        shot_id = shot.get("id", shot.get("shot_id"))
        start = shot.get("source_index0_start", shot.get("start_frame"))
        end = shot.get("source_index0_end", shot.get("end_frame"))
        scene_id = shot.get("scene_id")
        if not isinstance(shot_id, str) or not SAFE_ID.fullmatch(shot_id):
            raise PackageError(f"shot {position} id must match {SAFE_ID.pattern}")
        if not isinstance(start, int) or not isinstance(end, int) or end < start:
            raise PackageError(f"shot {shot_id} requires a valid inclusive source-index range")
        if scene_id is not None and (not isinstance(scene_id, str) or not SAFE_ID.fullmatch(scene_id)):
            raise PackageError(f"shot {shot_id} scene_id must match {SAFE_ID.pattern}")
        normalized.append({"id": shot_id, "scene_id": scene_id,
                           "source_index0_start": start, "source_index0_end": end})
    normalized.sort(key=lambda item: item["source_index0_start"])
    if normalized[0]["source_index0_start"] != 0:
        raise PackageError("shot ranges must begin at source_frame_index 0")
    if normalized[-1]["source_index0_end"] != n_frames - 1:
        raise PackageError(f"shot ranges must end at {n_frames - 1}")
    for index, shot in enumerate(normalized):
        if shot["source_index0_start"] < 0 or shot["source_index0_end"] >= n_frames:
            raise PackageError(f"shot {shot['id']} is outside decoded frame range")
        if index and shot["source_index0_start"] != normalized[index - 1]["source_index0_end"] + 1:
            raise PackageError(f"shot ranges overlap or have a gap before {shot['id']}")
    ids = [shot["id"] for shot in normalized]
    if len(ids) != len(set(ids)):
        raise PackageError("shot ids must be unique")
    return normalized


def load_keyframes(spec: str, n_frames: int, allow_empty: bool = False) -> list[dict[str, Any]]:
    """Parse an explicit keyframe list.

    Accepts a comma-separated index list or a JSON file holding either a list of
    integers or a list of objects with ``index`` / ``source_frame_index`` / ``frame``
    and optional ``reason`` / ``shot`` (wb_keyframe_commit's keyframes_selected.json
    and keyframes.json both work). ``none`` means "build the all-frames set first"
    and is only accepted when ``allow_empty`` is true. A fixed interval is deliberately
    not supported: keyframes must be justified by geometric information gain, which
    this tool cannot judge.
    """
    text = spec.strip()
    if text.lower() == "none":
        if allow_empty:
            return []
        raise PackageError("'none' is only valid for --keyframes at build time; --add-keyframes needs a real list")
    raw: Any
    if text.startswith("[") or text.startswith("{"):
        raw = json.loads(text)
    else:
        candidate = Path(spec).expanduser()
        if candidate.is_file():
            raw = json.loads(candidate.read_text(encoding="utf-8"))
        else:
            raw = [item for item in text.split(",") if item.strip()]

    if isinstance(raw, dict):
        raw = raw.get("keyframes", raw.get("frames"))
    if not isinstance(raw, list) or not raw:
        raise PackageError("--keyframes must resolve to a non-empty list")

    normalized: list[dict[str, Any]] = []
    for position, item in enumerate(raw):
        if isinstance(item, bool) or not isinstance(item, (int, str, dict)):
            raise PackageError(f"keyframe entry {position} must be an index or object")
        shot = None
        if isinstance(item, dict):
            index = item.get("index", item.get("source_frame_index", item.get("frame")))
            reason = item.get("reason") or item.get("selection_reason") or ""
            shot = item.get("shot", item.get("shot_id"))
            if shot is not None and not isinstance(shot, str):
                raise PackageError(f"keyframe entry {position} shot must be a string")
        else:
            index = item
            reason = ""
        if isinstance(index, str):
            if not index.strip().isdigit():
                raise PackageError(f"keyframe entry {position} has a non-numeric index: {index!r}")
            index = int(index.strip())
        if not isinstance(index, int) or not 0 <= index < n_frames:
            raise PackageError(f"keyframe index out of range 0..{n_frames - 1}: {index!r}")
        if not isinstance(reason, str):
            raise PackageError(f"keyframe {index} reason must be a string")
        normalized.append({"source_frame_index": index, "reason": reason.strip(), "shot": shot})

    normalized.sort(key=lambda item: item["source_frame_index"])
    seen = set()
    for item in normalized:
        if item["source_frame_index"] in seen:
            raise PackageError(f"duplicate keyframe index {item['source_frame_index']}")
        seen.add(item["source_frame_index"])
    return normalized


def png_dimensions(path: Path) -> tuple[int, int]:
    try:
        with path.open("rb") as stream:
            header = stream.read(24)
        if len(header) < 24 or header[:8] != b"\x89PNG\r\n\x1a\n" or header[12:16] != b"IHDR":
            raise ValueError("invalid PNG signature/IHDR")
        return struct.unpack(">II", header[16:24])
    except (OSError, ValueError, struct.error) as exc:
        raise PackageError(f"invalid extracted PNG {path.name}: {exc}") from None


def encode_jpeg(source: Path, target: Path, quality: int, subsampling: int) -> None:
    try:
        from PIL import Image
    except ImportError as exc:
        raise PackageError("Pillow is required to encode the all-frames JPEG set; install Pillow>=10") from None
    try:
        with Image.open(source) as image:
            image.convert("RGB").save(
                target, "JPEG", quality=quality, subsampling=subsampling, optimize=False, progressive=False,
            )
    except (OSError, ValueError) as exc:
        raise PackageError(f"could not encode {target.name}: {exc}") from None


def md_cell(value: Any) -> str:
    if value is None:
        return ""
    return str(value).replace("|", "\\|").replace("\n", " ")


def human_mb(value: float) -> str:
    return f"{value:.1f} MB"


def estimate_all_frames_bytes(source: Path, quality: int, subsampling: int) -> int:
    """Encode the middle frame in memory to project the all-frames set size."""
    try:
        from PIL import Image
        import io
    except ImportError:
        return 0
    buffer = io.BytesIO()
    with Image.open(source) as image:
        image.convert("RGB").save(buffer, "JPEG", quality=quality, subsampling=subsampling, optimize=True)
    return buffer.tell()


def write_markdown(out: Path, source: Path, source_hash: str, media: dict[str, Any],
                   shots: list[dict[str, Any]], keyframes: list[dict[str, Any]],
                   frame_rows: list[dict[str, Any]], manifest_path: Path) -> None:
    shot_of = {}
    for shot in shots:
        for index in range(shot["source_index0_start"], shot["source_index0_end"] + 1):
            shot_of[index] = shot
    keyframe_of = {item["source_frame_index"]: item for item in keyframes}

    lines = [
        "# 关键帧场景测绘报告",
        "",
        "> 状态：`measurement_pending`。由测绘 Agent 按 `references/measurement-work-package.md` 完成；",
        "> 本文件是全片唯一的场景测量正文，不另建测量图、切片图或联系表文件。",
        "",
        "## 0. 源视频/解码锁定",
        f"- source_file: `{source}`",
        f"- source_sha256: `{source_hash}`",
        f"- video: {media['width']}x{media['height']}, SAR={media['sample_aspect_ratio']}, "
        f"avg_frame_rate={media['avg_frame_rate']}, time_base={media['time_base']}",
        f"- decoded_frames_N: {media['decoded_frames']}",
        f"- manifest: `manifest.jsonl` (SHA-256 `{sha256(manifest_path)}`)",
        f"- 帧集: `{KEYFRAME_DIR.as_posix()}/` = 原生 PNG（测量基准）; "
        f"`{ALL_FRAME_DIR.as_posix()}/` = 全部 {media['decoded_frames']} 帧 JPEG q{media['jpeg_quality']}"
        f"（对照/时序/白模基准）。二者都是原生 {media['width']}x{media['height']}，扁平命名 `f%06d`。",
        "",
        "## 1. 镜头/场景总览",
        "",
        "| shot_id | scene_id | first_index0 | last_index0 | cut evidence | camera/parallax | unresolved |",
        "|---|---|---:|---:|---|---|---|",
    ]
    for shot in shots:
        lines.append(f"| {shot['id']} | {shot.get('scene_id') or ''} | {shot['source_index0_start']} | "
                     f"{shot['source_index0_end']} | pending | pending | pending |")

    lines += [
        "",
        "## 2. 关键帧索引（每个关键帧必须写明几何信息增益）",
        "",
        "| keyframe_id | shot_id | source_frame_index | PTS | keyframe_path | selection reason | measurements enabled |",
        "|---|---|---:|---:|---|---|---|",
    ]
    for item in keyframes:
        index = item["source_frame_index"]
        shot = shot_of.get(index)
        lines.append(
            f"| K{index:06d} | {shot['id'] if shot else ''} | {index} | {frame_rows[index]['pts']} | "
            f"`{KEYFRAME_DIR.as_posix()}/f{index:06d}.png` | {md_cell(item['reason']) or 'pending'} | pending |"
        )

    lines += [
        "",
        "## 3. 全片资产表",
        "",
        "| asset_id | name/class | shot_ids | shape/ratio | relative dimensions/position | observed/estimated/inferred | confidence | build decision |",
        "|---|---|---|---|---|---|---|---|",
        "",
        "## 4. 逐镜测量",
        "",
        "每镜按下方条目填写；引用帧一律写 `frames/all-frames/f%06d.jpg` 或 `frames/keyframes/f%06d.png`，",
        "需要指出局部问题时写像素 bbox 到 `issues.md`，不要切图。",
        "",
    ]
    for shot in shots:
        lines += [
            f"### {shot['id']}（{shot['source_index0_start']}–{shot['source_index0_end']}）",
            "",
            "- scene_id:",
            "- camera/自由度和视差依据:",
            "- 资产清单与可见状态:",
            "- 形状/比例/相对尺寸/相对位置:",
            "- 走廊/墙面方向与投影证据（消失点、地平线、线段角）:",
            "- 光线/阴影/可见性:",
            "- 预测（inferred）与假设:",
            "- 未决项:",
            "",
        ]
    (out / "keyframe-survey.md").write_text("\n".join(lines), encoding="utf-8")

    index_lines = [
        "# 全解码帧制作索引",
        "",
        f"> `source_frame_index=0…{media['decoded_frames'] - 1}` 全覆盖，每帧一行。",
        f"> 帧图：`{ALL_FRAME_DIR.as_posix()}/f%06d.jpg`（全帧）；关键帧另有原生 PNG。",
        f"> source_sha256: `{source_hash}` · decoded_frames_N: `{media['decoded_frames']}` · manifest: `manifest.jsonl`",
        "",
        "| source_frame_index | frame_number1 | PTS | time_base | shot_id | scene_id | keyframe | jpeg_path | jpeg_sha256 | native_png_path | asset states/events | notes |",
        "|---:|---:|---|---|---|---|---|---|---|---|---|---|",
    ]
    for row in frame_rows:
        native = row.get("keyframe_path") or ""
        index_lines.append("| " + " | ".join(md_cell(row.get(key)) for key in (
            "source_frame_index", "frame_number1", "pts", "time_base", "shot_id", "scene_id",
            "is_keyframe", "frame_path", "frame_sha256")) + f" | {md_cell(native)} | pending_measurement | |")
    (out / "full-frame-index.md").write_text("\n".join(index_lines) + "\n", encoding="utf-8")

    issue_lines = [
        "# 问题清单（帧 + 像素 bbox，不切图）",
        "",
        "> 每个问题只写一行，指向**已存在**的帧文件与原生像素 bbox；禁止新建裁剪图、标注图、联系表作为证据。",
        "> `bbox_px` 格式：`x,y,w,h`，原点左上，单位=原生像素；整帧问题写 `0,0,{w},{h}`。",
        "> 校验：`python tools/frame_issue_ref.py --package <measurement-dir>`。",
        "",
        "| " + " | ".join(ISSUE_COLUMNS) + " |",
        "|" + "|".join("---" for _ in ISSUE_COLUMNS) + "|",
        "",
        "## 允许的 severity / status",
        "",
        f"- severity: {', '.join(f'`{item}`' for item in SEVERITIES)}",
        f"- status: {', '.join(f'`{item}`' for item in STATUSES)}",
        "",
        "## 写法示例（照抄格式，不要照抄内容）",
        "",
        "> 下面这行是示例，前面带 `>` 所以不参与校验；真正的问题写成不带 `>` 的表格行。",
        ">",
        f"> | I-001 | S01 | 0 | `{ALL_FRAME_DIR.as_posix()}/f000000.jpg` | 4200,300,600,900 | 右侧砖墙凹槽 | "
        "major | 凹槽被做成外凸层板，原片为内凹暗槽 | 对比 f000000 与白模同一区域 | open |",
        "",
    ]
    (out / "issues.md").write_text("\n".join(issue_lines), encoding="utf-8")


def build_package(args: argparse.Namespace) -> int:
    source = Path(args.video).expanduser().resolve()
    shots_path = Path(args.shots).expanduser().resolve()
    out = Path(args.out).expanduser().resolve()
    if not source.is_file():
        raise PackageError(f"source video does not exist: {source}")
    if not shots_path.is_file():
        raise PackageError(f"confirmed shot map does not exist: {shots_path}")
    if out.exists():
        raise PackageError(f"output path already exists; refusing to overwrite: {out}")
    if not 70 <= args.jpeg_quality <= 100:
        raise PackageError("--jpeg-quality must be within 70..100")
    if args.jpeg_subsampling not in (0, 1, 2):
        raise PackageError("--jpeg-subsampling must be 0 (4:4:4), 1 (4:2:2) or 2 (4:2:0)")

    source_hash = sha256(source)
    media, source_frames = probe_video(source, args.ffprobe)
    shots = load_shots(shots_path, media["decoded_frames"])
    keyframes = load_keyframes(args.keyframes, media["decoded_frames"], allow_empty=True)
    media["jpeg_quality"] = args.jpeg_quality
    media["jpeg_subsampling"] = args.jpeg_subsampling

    out.parent.mkdir(parents=True, exist_ok=True)
    out.mkdir()
    success = False
    try:
        key_dir = out / KEYFRAME_DIR
        all_dir = out / ALL_FRAME_DIR
        key_dir.mkdir(parents=True)
        all_dir.mkdir(parents=True)

        manifest_path = out / "manifest.jsonl"
        frame_rows: list[dict[str, Any]] = []
        keyframe_index_set = {item["source_frame_index"] for item in keyframes}
        shot_for: dict[int, dict[str, Any]] = {}
        for shot in shots:
            for index in range(shot["source_index0_start"], shot["source_index0_end"] + 1):
                shot_for[index] = shot

        with tempfile.TemporaryDirectory(prefix=".decode-", dir=out) as temp_name:
            raw_dir = Path(temp_name)
            pattern = raw_dir / "frame_%08d.png"
            command = [args.ffmpeg, "-hide_banner", "-loglevel", "error", "-i", str(source),
                       "-map", "0:v:0", "-fps_mode", "passthrough", "-start_number", "0", str(pattern)]
            result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace")
            if result.returncode:
                raise PackageError(result.stderr.strip()[-3000:] or f"ffmpeg failed with exit code {result.returncode}")
            extracted = sorted(raw_dir.glob("frame_*.png"))
            expected_n = media["decoded_frames"]
            if len(extracted) != expected_n:
                raise PackageError(f"extracted frame count {len(extracted)} != ffprobe decoded frame count {expected_n}")

            projection = estimate_all_frames_bytes(extracted[0], args.jpeg_quality, args.jpeg_subsampling)
            projected = projection * expected_n + len(keyframes) * extracted[0].stat().st_size
            print(f"projected two-set size ≈ {human_mb(projected / 1024 / 1024)} "
                  f"({expected_n} JPEG + {len(keyframes)} PNG, native raster)")

            for source_index0, image in enumerate(extracted):
                if image.name != f"frame_{source_index0:08d}.png":
                    raise PackageError(f"non-contiguous extracted frames near source index {source_index0}")
                width, height = png_dimensions(image)
                if (width, height) != (media["width"], media["height"]):
                    raise PackageError(f"frame {source_index0} raster {width}x{height} differs from "
                                       f"source {media['width']}x{media['height']}")

                native_relative = ""
                native_sha256 = None
                native_bytes = None
                if source_index0 in keyframe_index_set:
                    native_relative = (KEYFRAME_DIR / f"f{source_index0:06d}.png").as_posix()
                    native_target = out / native_relative
                    shutil.move(str(image), native_target)
                    native_sha256 = sha256(native_target)
                    native_bytes = native_target.stat().st_size

                jpeg_relative = (ALL_FRAME_DIR / f"f{source_index0:06d}.jpg").as_posix()
                jpeg_target = out / jpeg_relative
                encode_jpeg(image if image.exists() else out / native_relative,
                            jpeg_target, args.jpeg_quality, args.jpeg_subsampling)

                info = source_frames[source_index0]
                shot = shot_for[source_index0]
                frame_rows.append({
                    "record_type": "frame",
                    "source_frame_index": source_index0,
                    "frame_number1": source_index0 + 1,
                    "pts": info.get("best_effort_timestamp", info.get("pts")),
                    "pts_time": info.get("best_effort_timestamp_time", info.get("pts_time")),
                    "time_base": media.get("time_base"),
                    "shot_id": shot["id"],
                    "scene_id": shot.get("scene_id"),
                    "is_keyframe": source_index0 in keyframe_index_set,
                    "keyframe_path": native_relative or None,
                    "keyframe_sha256": native_sha256,
                    "keyframe_bytes": native_bytes,
                    "frame_path": jpeg_relative,
                    "frame_sha256": sha256(jpeg_target),
                    "file_bytes": jpeg_target.stat().st_size,
                    "width": width,
                    "height": height,
                    "asset_states": "pending_measurement",
                })
                if source_index0 % 100 == 0:
                    print(f"  encoded {source_index0}/{expected_n}")

        try:
            version_result = subprocess.run([args.ffmpeg, "-version"], capture_output=True, text=True,
                                            encoding="utf-8", errors="replace")
        except OSError as exc:
            raise PackageError(f"could not execute {args.ffmpeg}: {exc}") from None
        ffmpeg_version = version_result.stdout.splitlines()[0] if version_result.stdout.splitlines() else "unknown"

        total_bytes = sum(row["file_bytes"] for row in frame_rows)
        total_bytes += sum((out / row["keyframe_path"]).stat().st_size for row in frame_rows if row["keyframe_path"])
        package_row = {
            "record_type": "package",
            "protocol": PROTOCOL,
            "source_path": str(source),
            "source_sha256": source_hash,
            "decoder": "ffmpeg/ffprobe",
            "ffmpeg_version": ffmpeg_version,
            **media,
            "shot_map_sha256": sha256(shots_path),
            "keyframe_count": len(keyframes),
            "keyframe_status": "selected" if keyframes else "pending_selection",
            "keyframe_format": "png",
            "all_frames_format": "jpeg",
            "all_frames_quality": args.jpeg_quality,
            "all_frames_subsampling": args.jpeg_subsampling,
            "raster_policy": "native source raster, no resize, no crop, no per-shot directory",
            "extraction_mode": "ffmpeg -fps_mode passthrough; no frame-rate resampling",
            "total_image_bytes": total_bytes,
            "forbidden_outputs": ["overlays", "boards", "thumbs", "crops", "per-shot directories"],
        }
        with manifest_path.open("w", encoding="utf-8", newline="\n") as stream:
            stream.write(json.dumps(package_row, ensure_ascii=False) + "\n")
            for row in frame_rows:
                stream.write(json.dumps(row, ensure_ascii=False) + "\n")

        write_markdown(out, source, source_hash, media, shots, keyframes, frame_rows, manifest_path)
        verify_package(out, source, hashes=False, check_source=False)

        if not keyframes:
            print("keyframes=none: all-frames set only. Next: wb_kb_ingest -> wb_vec_cache build -> "
                  "wb_keyframe_candidates -> agent -> wb_keyframe_commit -> --add-keyframes")
        print(f"PREPARED {len(frame_rows)} decoded frames across {len(shots)} shots")
        print(f"keyframes={len(keyframes)} (PNG native)  all_frames={len(frame_rows)} (JPEG q{args.jpeg_quality})")
        print(f"source_sha256={source_hash}")
        print(f"keyframe_survey={out / 'keyframe-survey.md'}")
        print(f"full_frame_index={out / 'full-frame-index.md'}")
        print(f"issue_ledger={out / 'issues.md'}")
        print(f"manifest={manifest_path}")
        print(f"package_total={human_mb(total_bytes / 1024 / 1024)}")
        success = True
        return 0
    finally:
        if not success:
            shutil.rmtree(out, ignore_errors=True)


def parse_commitments(package: Path) -> dict[str, Any]:
    manifest = package / "manifest.jsonl"
    if not manifest.is_file():
        raise PackageError(f"manifest missing: {manifest}")
    package_row = None
    rows = []
    with manifest.open("r", encoding="utf-8") as stream:
        for line in stream:
            line = line.strip()
            if not line:
                continue
            document = json.loads(line)
            if document.get("record_type") == "package":
                package_row = document
            elif document.get("record_type") == "frame":
                rows.append(document)
    if package_row is None:
        raise PackageError("manifest has no package record")
    if not rows:
        raise PackageError("manifest has no frame records")
    return {"package": package_row, "frames": rows}


def verify_package(package: Path, source: Path | None, hashes: bool, check_source: bool, deep: bool = False) -> int:
    errors: list[str] = []
    warnings: list[str] = []
    commitments = parse_commitments(package)
    package_row = commitments["package"]
    rows = commitments["frames"]
    n = package_row.get("decoded_frames")

    if package_row.get("protocol") != PROTOCOL:
        errors.append(f"protocol is {package_row.get('protocol')!r}, expected {PROTOCOL!r}")
    if n and len(rows) != n:
        errors.append(f"frame rows {len(rows)} != decoded_frames {n}")
    indices = [row.get("source_frame_index") for row in rows]
    if indices != list(range(len(rows))):
        errors.append("frame rows are not contiguous from 0")
    if package_row.get("keyframe_count") != sum(1 for row in rows if row.get("is_keyframe")):
        errors.append("keyframe_count does not match is_keyframe flags")
    if package_row.get("keyframe_status") == "pending_selection":
        if package_row.get("keyframe_count"):
            errors.append("keyframe_status is pending_selection but keyframe_count is not 0")
        warnings.append("keyframes not selected yet (built with --keyframes none); "
                        "run --add-keyframes after wb_keyframe_commit.py")

    for row in rows:
        jpeg = package / row["frame_path"]
        if not jpeg.is_file():
            errors.append(f"missing all-frame file: {row['frame_path']}")
            continue
        expected_name = f"f{row['source_frame_index']:06d}.jpg"
        if jpeg.name != expected_name:
            errors.append(f"all-frame path does not match its index: {row['frame_path']} (expected {expected_name})")
        if hashes and sha256(jpeg) != row.get("frame_sha256"):
            errors.append(f"hash mismatch: {row['frame_path']}")
        if row.get("keyframe_path"):
            png = package / row["keyframe_path"]
            if not png.is_file():
                errors.append(f"missing keyframe file: {row['keyframe_path']}")
                continue
            expected_png = f"f{row['source_frame_index']:06d}.png"
            if png.name != expected_png:
                errors.append(f"keyframe path does not match its index: {row['keyframe_path']} (expected {expected_png})")
            if hashes:
                recorded = row.get("keyframe_sha256")
                if not recorded:
                    errors.append(f"manifest has no keyframe_sha256 for {row['keyframe_path']}; rebuild the package "
                                  f"with 2.0.1+ so the measurement baseline is hash-covered")
                elif sha256(png) != recorded:
                    errors.append(f"keyframe hash mismatch: {row['keyframe_path']}")

    for relative in (KEYFRAME_DIR, ALL_FRAME_DIR):
        directory = package / relative
        if not directory.is_dir():
            errors.append(f"missing frame set directory: {relative.as_posix()}")
            continue
        for path in directory.iterdir():
            if not path.is_file():
                errors.append(f"nested path inside a flat frame set: {path.relative_to(package).as_posix()}")
                continue
            match = FRAME_FILE.fullmatch(path.name)
            if not match:
                errors.append(f"unexpected file name in frame set: {path.name}")
                continue
            if int(match.group(1)) >= len(rows):
                errors.append(f"frame index beyond decoded count: {path.name}")

    allowed_images = {row["frame_path"] for row in rows}
    allowed_images |= {row["keyframe_path"] for row in rows if row.get("keyframe_path")}
    for path in package.rglob("*"):
        if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES:
            relative = path.relative_to(package).as_posix()
            if relative not in allowed_images:
                errors.append(f"duplicate/derived image outside the two sets: {relative}")

    for required in ("keyframe-survey.md", "full-frame-index.md", "issues.md"):
        if not (package / required).is_file():
            errors.append(f"missing Markdown deliverable: {required}")

    index_path = package / "full-frame-index.md"
    if index_path.is_file():
        indexed = 0
        for line in index_path.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if not stripped.startswith("|"):
                continue
            cells = split_table_row(stripped)
            if cells and cells[0].isdigit():
                indexed += 1
        if indexed != len(rows):
            errors.append(f"full-frame-index.md indexes {indexed} rows, expected one per decoded frame ({len(rows)})")

    if deep:
        deep_errors, deep_warnings = verify_deep(package, rows)
        errors.extend(deep_errors)
        warnings.extend(deep_warnings)

    if check_source:
        if source is None or not source.is_file():
            errors.append("source video missing; cannot verify source hash")
        elif sha256(source) != package_row.get("source_sha256"):
            errors.append("source SHA-256 does not match the locked manifest")

    issue_result = validate_issues(package, strict=False)
    errors.extend(issue_result["errors"])
    warnings.extend(issue_result["warnings"])

    for message in errors:
        print(f"FAIL: {message}", file=sys.stderr)
    for message in warnings:
        print(f"WARN: {message}")
    if errors:
        print(f"VERIFY FAILED: {len(errors)} error(s)", file=sys.stderr)
        return 1
    total = sum(path.stat().st_size for path in package.rglob("*") if path.is_file())
    print(f"VERIFY OK: {len(rows)} frames, {sum(1 for row in rows if row.get('is_keyframe'))} keyframes, "
          f"2 flat sets, {human_mb(total / 1024 / 1024)} on disk")
    return 0


def verify_deep(package: Path, rows: list[dict[str, Any]]) -> tuple[list[str], list[str]]:
    """Row-by-row checks that structure-only --verify deliberately does not make.

    This is the difference between "the package is well formed" and "the measurement
    handoff is ready": index rows must agree with the manifest frame by frame, and
    every keyframe in the survey must carry a reason and a measurement scope instead
    of the generator's ``pending`` placeholder.
    """
    errors: list[str] = []
    warnings: list[str] = []
    index_path = package / "full-frame-index.md"
    if not index_path.is_file():
        return [f"deep verify needs full-frame-index.md"], warnings

    header: list[str] | None = None
    index_map: dict[str, int] = {}
    seen: list[int] = []
    for line in index_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped.startswith("|"):
            continue
        cells = split_table_row(stripped)
        if header is None:
            lowered = [cell.lower() for cell in cells]
            if "source_frame_index" in lowered:
                header = cells
                index_map = {name.replace(" ", "_"): position for position, name in enumerate(lowered)}
            continue
        if all(set(cell) <= {"-", ":", " "} for cell in cells):
            continue
        index_cell = cells[index_map.get("source_frame_index", 0)].strip()
        if not index_cell.isdigit():
            continue
        index = int(index_cell)
        seen.append(index)
        if index >= len(rows):
            errors.append(f"full-frame-index row {index} is beyond decoded frames")
            continue
        row = rows[index]
        path_cell = cells[index_map["jpeg_path"]].strip().strip("`") if "jpeg_path" in index_map else ""
        if path_cell and path_cell != row["frame_path"]:
            errors.append(f"index row {index}: jpeg_path {path_cell!r} != manifest {row['frame_path']!r}")
        hash_cell = cells[index_map["jpeg_sha256"]].strip().strip("`") if "jpeg_sha256" in index_map else ""
        if hash_cell and hash_cell != (row.get("frame_sha256") or ""):
            errors.append(f"index row {index}: jpeg_sha256 disagrees with manifest")
        native_cell = cells[index_map["native_png_path"]].strip().strip("`") if "native_png_path" in index_map else ""
        if native_cell and native_cell != (row.get("keyframe_path") or ""):
            errors.append(f"index row {index}: native_png_path {native_cell!r} != manifest "
                          f"{row.get('keyframe_path')!r}")
        keyframe_cell = cells[index_map["keyframe"]].strip().lower() if "keyframe" in index_map else ""
        if keyframe_cell:
            expects = row.get("is_keyframe", False)
            got = keyframe_cell in {"yes", "y", "true", "1"}
            if got != expects:
                errors.append(f"index row {index}: keyframe flag disagrees with manifest")

    if seen != list(range(len(rows))):
        missing = sorted(set(range(len(rows))) - set(seen))
        duplicates = sorted({value for value in seen if seen.count(value) > 1})
        if missing:
            errors.append(f"full-frame-index misses {len(missing)} frame rows (first: {missing[:5]})")
        if duplicates:
            errors.append(f"full-frame-index repeats frame rows: {duplicates[:5]}")

    survey_path = package / "keyframe-survey.md"
    if survey_path.is_file():
        survey_header: list[str] | None = None
        survey_map: dict[str, int] = {}
        keyframe_rows = 0
        for line in survey_path.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if not stripped.startswith("|"):
                continue
            cells = split_table_row(stripped)
            if survey_header is None:
                lowered = [cell.lower() for cell in cells]
                if "keyframe_id" in lowered:
                    survey_header = cells
                    survey_map = {name.replace(" ", "_"): position for position, name in enumerate(lowered)}
                continue
            if all(set(cell) <= {"-", ":", " "} for cell in cells):
                continue
            first = cells[survey_map.get("keyframe_id", 0)].strip()
            if not first.upper().startswith("K"):
                continue
            keyframe_rows += 1
            reason = cells[survey_map["selection_reason"]].strip() if "selection_reason" in survey_map else ""
            scope = cells[survey_map["measurements_enabled"]].strip() if "measurements_enabled" in survey_map else ""
            if not reason or reason.lower() == "pending":
                errors.append(f"survey keyframe {first}: selection reason is empty/pending")
            if not scope or scope.lower() == "pending":
                errors.append(f"survey keyframe {first}: measurements enabled is empty/pending")
        expected = sum(1 for row in rows if row.get("is_keyframe"))
        if keyframe_rows != expected:
            errors.append(f"keyframe-survey lists {keyframe_rows} keyframes, manifest marks {expected}")

    return errors, warnings


def split_table_row(line: str) -> list[str]:
    text = line.strip()
    if text.startswith("|"):
        text = text[1:]
    if text.endswith("|"):
        text = text[:-1]
    cells, buffer, escaped = [], [], False
    for character in text:
        if escaped:
            buffer.append(character)
            escaped = False
        elif character == "\\":
            escaped = True
        elif character == "|":
            cells.append("".join(buffer).strip())
            buffer = []
        else:
            buffer.append(character)
    cells.append("".join(buffer).strip())
    return cells


def validate_issues(package: Path, strict: bool = True) -> dict[str, Any]:
    path = package / "issues.md"
    errors: list[str] = []
    warnings: list[str] = []
    issues: list[dict[str, Any]] = []
    if not path.is_file():
        return {"errors": [f"issues.md missing: {path}"] if strict else [], "warnings": [],
                "issues": [], "path": str(path)}

    lines = path.read_text(encoding="utf-8").splitlines()
    header = None
    index_map: dict[str, int] = {}
    in_fence = False
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence or stripped.startswith(">"):
            continue
        if not stripped.startswith("|"):
            continue
        cells = split_table_row(line)
        if header is None:
            lowered = [cell.lower() for cell in cells]
            if "issue_id" in lowered:
                header = cells
                index_map = {name: lowered.index(name) for name in ISSUE_COLUMNS if name in lowered}
            continue
        if all(set(cell) <= {"-", ":", " "} for cell in cells if cell):
            continue
        if len(cells) < len(ISSUE_COLUMNS):
            errors.append(f"issues.md row has {len(cells)} cells, expected {len(ISSUE_COLUMNS)}: {line.strip()[:90]}")
            continue
        try:
            issue = {name: cells[position] for name, position in index_map.items()}
        except IndexError:
            errors.append(f"issues.md row truncated: {line.strip()[:90]}")
            continue
        issue_id = issue.get("issue_id", "").strip()
        if not issue_id or issue_id.startswith("I-XXX"):
            continue
        frame_text = issue.get("frame_path", "").strip().strip("`")
        frame_index = issue.get("frame", "").strip()
        bbox_text = issue.get("bbox_px", "").strip().strip("`")
        severity = issue.get("severity", "").strip()
        status = issue.get("status", "").strip()

        if not re.fullmatch(r"I-\d{3,}", issue_id):
            errors.append(f"{issue_id!r}: issue_id must match I-001 style")
        if severity not in SEVERITIES:
            errors.append(f"{issue_id}: severity must be one of {SEVERITIES}, got {severity!r}")
        if status not in STATUSES:
            errors.append(f"{issue_id}: status must be one of {STATUSES}, got {status!r}")

        allowed = (KEYFRAME_DIR.as_posix() + "/", ALL_FRAME_DIR.as_posix() + "/")
        target: Path | None = None
        if not frame_text:
            errors.append(f"{issue_id}: frame_path is empty")
        elif "\\" in frame_text or frame_text.startswith("/") or ".." in Path(frame_text).parts:
            errors.append(f"{issue_id}: frame_path must be a relative posix path without '..': {frame_text!r}")
        elif not frame_text.startswith(allowed):
            errors.append(f"{issue_id}: frame_path must live under {allowed[0]} or {allowed[1]}: {frame_text!r}")
        elif not FRAME_FILE.fullmatch(Path(frame_text).name):
            errors.append(f"{issue_id}: frame_path must end with f%06d.png/jpg: {frame_text!r}")
        else:
            target = package / frame_text
            resolved = target.resolve()
            package_root = package.resolve()
            if not str(resolved).startswith(str(package_root) + os.sep):
                errors.append(f"{issue_id}: frame_path escapes the package: {frame_text!r}")
                target = None
            elif not target.is_file():
                errors.append(f"{issue_id}: frame_path does not exist: {frame_text}")
                target = None

        if target is not None:
            match = FRAME_FILE.fullmatch(target.name)
            if not frame_index.isdigit():
                errors.append(f"{issue_id}: frame must be an integer source_frame_index, got {frame_index!r}")
            elif match and int(match.group(1)) != int(frame_index):
                errors.append(f"{issue_id}: frame={frame_index} disagrees with file name {target.name}")
            if frame_text.startswith(allowed[0]) and target.suffix.lower() != ".png":
                errors.append(f"{issue_id}: keyframes ledger path must be a .png native frame")
            if frame_text.startswith(allowed[1]) and target.suffix.lower() not in (".jpg", ".jpeg"):
                errors.append(f"{issue_id}: all-frames ledger path must be a .jpg frame")

        if not bbox_text:
            errors.append(f"{issue_id}: bbox_px is required (whole-frame claim uses 0,0,{package_row_width(package)},"
                          f"{package_row_height(package)})")
        else:
            parts = [part.strip() for part in bbox_text.split(",")]
            if len(parts) != 4 or any(not re.fullmatch(r"\d+", part) for part in parts):
                errors.append(f"{issue_id}: bbox_px must be four non-negative integers 'x,y,w,h' "
                              f"(no decimals, no other separators): {bbox_text!r}")
            else:
                x, y, width, height = (int(part) for part in parts)
                if width <= 0 or height <= 0:
                    errors.append(f"{issue_id}: bbox width/height must be positive")
                if target is not None:
                    frame_w, frame_h = package_frame_size(package)
                    decoded = package_decoded_frames(package)
                    if decoded and int(frame_index) >= decoded:
                        errors.append(f"{issue_id}: frame {frame_index} is beyond decoded frames ({decoded})")
                    if frame_w and (x + width > frame_w or y + height > frame_h):
                        errors.append(f"{issue_id}: bbox exceeds frame {frame_w}x{frame_h}")
        issues.append(issue)

    ids = [issue.get("issue_id") for issue in issues]
    duplicates = sorted({item for item in ids if ids.count(item) > 1})
    if duplicates:
        errors.append(f"duplicate issue_id: {', '.join(duplicates)}")

    # A derived-image check: no evidence raster may be added next to issues.md.
    for path_candidate in package.rglob("*"):
        if path_candidate.is_file() and path_candidate.suffix.lower() in IMAGE_SUFFIXES:
            relative = path_candidate.relative_to(package).as_posix()
            if not relative.startswith((KEYFRAME_DIR.as_posix() + "/", ALL_FRAME_DIR.as_posix() + "/")):
                errors.append(f"derived image outside the two frame sets: {relative}")

    return {"errors": errors, "warnings": warnings, "issues": issues, "path": str(path)}


def package_decoded_frames(package: Path) -> int:
    manifest = package / "manifest.jsonl"
    try:
        with manifest.open("r", encoding="utf-8") as stream:
            for line in stream:
                if not line.strip():
                    continue
                document = json.loads(line)
                if document.get("record_type") == "package":
                    return int(document.get("decoded_frames") or 0)
    except (OSError, json.JSONDecodeError, ValueError):
        return 0
    return 0


def package_frame_size(package: Path) -> tuple[int, int]:
    manifest = package / "manifest.jsonl"
    try:
        with manifest.open("r", encoding="utf-8") as stream:
            for line in stream:
                if not line.strip():
                    continue
                document = json.loads(line)
                if document.get("record_type") == "package":
                    return int(document.get("width") or 0), int(document.get("height") or 0)
    except (OSError, json.JSONDecodeError, ValueError):
        return 0, 0
    return 0, 0


def shots_from_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Rebuild the confirmed shot ranges from manifest frame rows (contiguous shot_id runs)."""
    shots: list[dict[str, Any]] = []
    for row in rows:
        index = row["source_frame_index"]
        if shots and shots[-1]["id"] == row.get("shot_id") and shots[-1]["source_index0_end"] == index - 1:
            shots[-1]["source_index0_end"] = index
        else:
            shots.append({"id": row.get("shot_id"), "scene_id": row.get("scene_id"),
                          "source_index0_start": index, "source_index0_end": index})
    return shots


def media_from_package(package_row: dict[str, Any]) -> dict[str, Any]:
    media = {key: package_row.get(key) for key in (
        "width", "height", "sample_aspect_ratio", "avg_frame_rate", "time_base", "decoded_frames", "jpeg_quality")}
    if media["jpeg_quality"] is None:
        media["jpeg_quality"] = package_row.get("all_frames_quality")
    return media


def edited_generated_markdown(package: Path, package_row: dict[str, Any], rows: list[dict[str, Any]],
                              shots: list[dict[str, Any]]) -> list[str]:
    """Regenerate the keyframe-less survey/index in a scratch dir and list files that no longer match."""
    with tempfile.TemporaryDirectory(prefix="bm-mdcheck-", dir=package.parent) as temp_name:
        scratch = Path(temp_name)
        write_markdown(scratch, package_row["source_path"], package_row["source_sha256"],
                       media_from_package(package_row), shots, [], rows, package / "manifest.jsonl")
        changed = []
        for name in ("keyframe-survey.md", "full-frame-index.md"):
            current = package / name
            if not current.is_file() or current.read_bytes() != (scratch / name).read_bytes():
                changed.append(name)
    return changed


def match_keyframe_to_jpeg(png: Path, package: Path, rows: list[dict[str, Any]], index: int,
                           quality: int, subsampling: int) -> tuple[str, float]:
    """Prove the decoded PNG is source frame ``index``: exact JPEG re-encode, else pixel MAD vs neighbours."""
    try:
        from PIL import Image, ImageChops, ImageStat
        import io
    except ImportError:
        raise PackageError("Pillow is required for --add-keyframes") from None
    with Image.open(png) as image:
        rgb = image.convert("RGB")
    buffer = io.BytesIO()
    rgb.save(buffer, "JPEG", quality=quality, subsampling=subsampling, optimize=False, progressive=False)
    if hashlib.sha256(buffer.getvalue()).hexdigest() == rows[index].get("frame_sha256"):
        return "exact_jpeg_reencode", 0.0

    def mad(i: int) -> float:
        with Image.open(package / rows[i]["frame_path"]) as other:
            return sum(ImageStat.Stat(ImageChops.difference(rgb, other.convert("RGB"))).mean) / 3.0

    own = mad(index)
    neighbours = [mad(i) for i in (index - 1, index + 1) if 0 <= i < len(rows)]
    if own > 3.0:
        raise PackageError(f"decoded frame {index} differs from all-frames JPEG (MAD {own:.2f} > 3.0); "
                           "decoder/source mismatch, nothing changed")
    if neighbours and own > min(neighbours):
        raise PackageError(f"decoded frame {index} looks more like a neighbour (MAD {own:.2f} vs "
                           f"{min(neighbours):.2f}); possible off-by-one decode, nothing changed")
    return "pixel_mad", round(own, 3)


def add_keyframes(args: argparse.Namespace) -> int:
    package = Path(args.out).expanduser().resolve()
    source = Path(args.video).expanduser().resolve()
    manifest_path = package / "manifest.jsonl"
    if not manifest_path.is_file():
        raise PackageError(f"--add-keyframes needs an existing package (manifest missing): {package}")
    if not source.is_file():
        raise PackageError(f"source video does not exist: {source}")
    commitments = parse_commitments(package)
    package_row, rows = commitments["package"], commitments["frames"]
    if package_row.get("protocol") != PROTOCOL:
        raise PackageError(f"protocol is {package_row.get('protocol')!r}, expected {PROTOCOL!r}")
    existing = [row["source_frame_index"] for row in rows if row.get("is_keyframe")]
    if existing or package_row.get("keyframe_count"):
        raise PackageError(f"package already has {len(existing)} keyframes; --add-keyframes only fills a package "
                           "built with --keyframes none (build a new package instead of mixing keyframe sets)")
    key_dir = package / KEYFRAME_DIR
    if key_dir.is_dir() and any(key_dir.iterdir()):
        raise PackageError(f"{KEYFRAME_DIR.as_posix()}/ is not empty; nothing changed")

    keyframes = load_keyframes(args.add_keyframes, len(rows))
    no_reason = [item["source_frame_index"] for item in keyframes if not item["reason"]]
    if no_reason:
        raise PackageError(f"every added keyframe needs a selection reason; missing for {no_reason[:10]}")
    for item in keyframes:
        row_shot = rows[item["source_frame_index"]].get("shot_id")
        if item.get("shot") and item["shot"] != row_shot:
            raise PackageError(f"keyframe {item['source_frame_index']} is in shot {row_shot}, list says {item['shot']}")
    shots = shots_from_rows(rows)
    changed = edited_generated_markdown(package, package_row, rows, shots)
    if changed:
        raise PackageError(f"{', '.join(changed)} changed after the build; adding keyframes would overwrite that work. "
                           "Nothing changed. Build a fresh package with --keyframes none, or add keyframes before editing.")

    print(f"checking package: re-hashing {len(rows)} all-frame JPEGs …")
    if verify_package(package, None, hashes=True, check_source=False) != 0:
        raise PackageError("package verification failed before adding keyframes; nothing changed")
    if sha256(source) != package_row.get("source_sha256"):
        raise PackageError("source video SHA-256 does not match the package manifest; nothing changed")

    indices = [item["source_frame_index"] for item in keyframes]
    quality = int(package_row.get("all_frames_quality") or package_row.get("jpeg_quality") or 95)
    subsampling = int(package_row.get("all_frames_subsampling") or package_row.get("jpeg_subsampling") or 0)
    spec_path = Path(args.add_keyframes).expanduser()
    spec_sha = sha256(spec_path) if spec_path.is_file() else hashlib.sha256(args.add_keyframes.encode()).hexdigest()

    with tempfile.TemporaryDirectory(prefix="bm-addkf-", dir=package.parent) as temp_name:
        raw_dir = Path(temp_name)
        expression = "+".join(f"eq(n\\,{index})" for index in indices)
        command = [args.ffmpeg, "-hide_banner", "-loglevel", "error", "-i", str(source), "-map", "0:v:0",
                   "-vf", f"select='{expression}'", "-fps_mode", "passthrough", "-start_number", "0",
                   str(raw_dir / "kf_%08d.png")]
        result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if result.returncode:
            raise PackageError(result.stderr.strip()[-3000:] or f"ffmpeg failed with exit code {result.returncode}")
        extracted = sorted(raw_dir.glob("kf_*.png"))
        if len(extracted) != len(indices):
            raise PackageError(f"decoded {len(extracted)} keyframes, expected {len(indices)}; nothing changed")
        matches = []
        for index, png in zip(indices, extracted):
            width, height = png_dimensions(png)
            if (width, height) != (package_row.get("width"), package_row.get("height")):
                raise PackageError(f"keyframe {index} raster {width}x{height} differs from package "
                                   f"{package_row.get('width')}x{package_row.get('height')}")
            method, mad = match_keyframe_to_jpeg(png, package, rows, index, quality, subsampling)
            matches.append({"frame": index, "method": method, "mad": mad})
        print(f"decoded {len(indices)} keyframes; all match their all-frame JPEG "
              f"({sum(m['method'] == 'exact_jpeg_reencode' for m in matches)} exact re-encode, "
              f"{sum(m['method'] == 'pixel_mad' for m in matches)} pixel MAD)")

        backups = {path: path.read_bytes() for path in (
            manifest_path, package / "keyframe-survey.md", package / "full-frame-index.md", package / "issues.md")
            if path.is_file()}
        key_dir.mkdir(parents=True, exist_ok=True)
        moved: list[Path] = []
        success = False
        try:
            for index, png in zip(indices, extracted):
                relative = (KEYFRAME_DIR / f"f{index:06d}.png").as_posix()
                target = package / relative
                shutil.move(str(png), target)
                moved.append(target)
                rows[index].update({"is_keyframe": True, "keyframe_path": relative,
                                    "keyframe_sha256": sha256(target), "keyframe_bytes": target.stat().st_size})
            package_row["keyframe_count"] = len(indices)
            package_row["keyframe_status"] = "selected"
            package_row["keyframes_added"] = {
                "spec": str(spec_path) if spec_path.is_file() else "inline",
                "spec_sha256": spec_sha,
                "added_at": datetime.datetime.now().isoformat(timespec="seconds"),
                "method": "ffmpeg select (lossless PNG from source) + match against all-frame JPEG",
                "exact_reencode": sum(m["method"] == "exact_jpeg_reencode" for m in matches),
                "max_mad": max(m["mad"] for m in matches),
            }
            package_row["total_image_bytes"] = (sum(row["file_bytes"] for row in rows)
                                                + sum(row["keyframe_bytes"] for row in rows if row.get("keyframe_path")))
            with manifest_path.open("w", encoding="utf-8", newline="\n") as stream:
                stream.write(json.dumps(package_row, ensure_ascii=False) + "\n")
                for row in rows:
                    stream.write(json.dumps(row, ensure_ascii=False) + "\n")
            write_markdown(package, package_row["source_path"], package_row["source_sha256"],
                           media_from_package(package_row), shots, keyframes, rows, manifest_path)
            issues_path = package / "issues.md"
            if issues_path in backups:  # issues.md is agent-owned: never rewritten by --add-keyframes
                issues_path.write_bytes(backups[issues_path])
            if verify_package(package, source, hashes=True, check_source=False) != 0:
                raise PackageError("verification failed after adding keyframes; rolled back")
            success = True
        finally:
            if not success:
                for target in moved:
                    target.unlink(missing_ok=True)
                for path, data in backups.items():
                    path.write_bytes(data)
    print(f"ADDED {len(indices)} keyframes (native PNG) to {package}")
    print(f"keyframes={indices}")
    print(f"package_total={human_mb(package_row['total_image_bytes'] / 1024 / 1024)}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--video", help="source video path (required to build; optional to verify)")
    parser.add_argument("--shots", help="confirmed shot ranges JSON; inclusive 0-based source indices")
    parser.add_argument("--out", help="new output directory (build) or existing package (--verify)")
    parser.add_argument("--keyframes", help="explicit keyframe indices: comma list, or JSON path with indices/reasons; "
                                             "'none' = all-frames set only, keyframes added later with --add-keyframes")
    parser.add_argument("--add-keyframes", metavar="SPEC",
                        help="fill keyframes (JSON path or comma list, reasons required) into an existing package "
                             "built with --keyframes none; requires --out <package> and --video <source>")
    parser.add_argument("--jpeg-quality", type=int, default=95, help="all-frames JPEG quality (default 95)")
    parser.add_argument("--jpeg-subsampling", type=int, default=0,
                        help="all-frames JPEG chroma subsampling: 0=4:4:4 (default), 2=4:2:0")
    parser.add_argument("--ffmpeg", default="ffmpeg")
    parser.add_argument("--ffprobe", default="ffprobe")
    parser.add_argument("--verify", action="store_true", help="verify an existing package instead of building one")
    parser.add_argument("--verify-hashes", action="store_true",
                        help="with --verify: re-hash every JPEG and every keyframe PNG")
    parser.add_argument("--verify-deep", action="store_true",
                        help="with --verify: row-by-row index/manifest check and M0 keyframe-reason check")
    parser.add_argument("--check-source", action="store_true", help="with --verify: re-hash the source video")
    args = parser.parse_args(argv)
    try:
        if args.add_keyframes:
            if args.verify or args.keyframes:
                raise PackageError("--add-keyframes cannot be combined with --verify or --keyframes")
            if not args.out or not args.video:
                raise PackageError("--add-keyframes requires --out <existing package> and --video <source>")
            return add_keyframes(args)
        if args.verify:
            if not args.out:
                raise PackageError("--verify requires --out <measurement-dir>")
            if args.check_source and not args.video:
                raise PackageError("--check-source requires --video")
            return verify_package(Path(args.out).expanduser().resolve(),
                                  Path(args.video).expanduser().resolve() if args.video else None,
                                  hashes=args.verify_hashes, check_source=args.check_source, deep=args.verify_deep)
        if not args.video or not args.shots or not args.out or not args.keyframes:
            raise PackageError("build mode requires --video, --shots, --out and --keyframes")
        return build_package(args)
    except PackageError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())