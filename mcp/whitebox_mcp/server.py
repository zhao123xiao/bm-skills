"""Local MCP tools for whitebox video evidence, plan execution and delivery audit.

Every tool is read-only with respect to source media, standards originals and the
L3 reference blend. Plans and render settings are always written to a distinct
output copy. Visual quality is never certified here.
"""
from __future__ import annotations

import base64
import json
import math
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import zipfile
from fractions import Fraction
from pathlib import Path

from whitebox.core.media import (
    detect_scene_cuts,
    extract_frame_at_index,
    make_contact_sheet,
    make_shot_sheet,
    probe_video,
    sha256_file,
)


TOOLS = [
    {"name": "inspect_video", "description": "Read local source video metadata, format and SHA-256 without changing it.", "inputSchema": {"type": "object", "properties": {"video_path": {"type": "string"}}, "required": ["video_path"]}},
    {"name": "suggest_shots", "description": "Suggest frame-based shot boundaries. Suggestions are candidates for manual review, never approved cuts (A1).", "inputSchema": {"type": "object", "properties": {"video_path": {"type": "string"}, "threshold": {"type": "number", "default": 0.3}}, "required": ["video_path"]}},
    {"name": "view_video_contact_sheet", "description": "Return an evenly sampled contact sheet, optionally limited to a frame range so long clips are reviewed in readable passes.", "inputSchema": {"type": "object", "properties": {"video_path": {"type": "string"}, "frames": {"type": "integer", "default": 16}, "start_frame": {"type": "integer"}, "end_frame": {"type": "integer"}}, "required": ["video_path"]}},
    {"name": "view_video_frame", "description": "Return decoded frame N exactly (select=eq(n,N)) for frame-accurate visual evidence.", "inputSchema": {"type": "object", "properties": {"video_path": {"type": "string"}, "frame": {"type": "integer"}}, "required": ["video_path", "frame"]}},
    {"name": "inspect_l3_rig", "description": "Read-only inventory of the L3 mesh, armature, widgets and forbidden L4/L5 objects (F1).", "inputSchema": {"type": "object", "properties": {"reference_blend": {"type": "string"}, "blender_executable": {"type": "string"}}, "required": ["reference_blend"]}},
    {"name": "apply_blender_plan", "description": "Apply a scene, camera or motion plan to a new .blend copy. Pass plan_path or plan_json (inline JSON text is written to a temp file).", "inputSchema": {"type": "object", "properties": {"project_blend": {"type": "string"}, "plan_type": {"type": "string", "enum": ["SCENE", "CAMERA", "MOTION"]}, "output_blend": {"type": "string"}, "plan_path": {"type": "string"}, "plan_json": {"type": "string"}, "blender_executable": {"type": "string"}}, "required": ["project_blend", "plan_type", "output_blend"]}},
    {"name": "apply_render_settings", "description": "Write explicit even delivery resolution (short edge >=1080, C3/C4) into a new .blend copy. Never use resolution_percentage to approximate 1080p.", "inputSchema": {"type": "object", "properties": {"project_blend": {"type": "string"}, "output_blend": {"type": "string"}, "width": {"type": "integer"}, "height": {"type": "integer"}, "percent": {"type": "integer", "default": 100}, "blender_executable": {"type": "string"}}, "required": ["project_blend", "output_blend", "width", "height"]}},
    {"name": "render_size_plan", "description": "Compute exact-ratio, even pixel dimensions whose short edge is >=1080 (C4).", "inputSchema": {"type": "object", "properties": {"width": {"type": "integer"}, "height": {"type": "integer"}}, "required": ["width", "height"]}},
    {"name": "audit_video_pair", "description": "Two-file technical comparison (original vs whitebox). Prefer audit_triplet when a comparison video exists.", "inputSchema": {"type": "object", "properties": {"original_path": {"type": "string"}, "whitebox_path": {"type": "string"}}, "required": ["original_path", "whitebox_path"]}},
    {"name": "audit_triplet", "description": "Three-file delivery audit: fps/frame-count/duration consistency (D2/D3/D4/D9), stacked comparison layout (A16), audio on whitebox and comparison (D8), black frames including the final second (A5/A23).", "inputSchema": {"type": "object", "properties": {"original_path": {"type": "string"}, "whitebox_path": {"type": "string"}, "comparison_path": {"type": "string"}}, "required": ["original_path", "whitebox_path"]}},
    {"name": "audit_package_folder", "description": "Flat-folder delivery audit (C5/D5/D6/D7): required files, no subfolders, no meta/backup/shortcut, blend magic bytes, clean naming, optional zip archive layout.", "inputSchema": {"type": "object", "properties": {"folder": {"type": "string"}, "sample_id": {"type": "string"}, "labels": {"type": "array", "items": {"type": "string"}}, "archive": {"type": "string"}}, "required": ["folder", "sample_id"]}},
    {"name": "hash_standards", "description": "Record SHA-256 of the eight standards originals so silent edits are detectable later.", "inputSchema": {"type": "object", "properties": {"standard_paths": {"type": "array", "items": {"type": "string"}}}, "required": ["standard_paths"]}},
]


def _path(value: str, must_exist: bool = True) -> Path:
    path = Path(value).expanduser().resolve()
    if must_exist and not path.is_file():
        raise ValueError(f"File does not exist: {path}")
    return path


def _blender_path(value: str | None = None) -> str:
    path = value or os.environ.get("WHITEBOX_BLENDER")
    if not path or not Path(path).is_file():
        raise ValueError("Set WHITEBOX_BLENDER to the installed Blender executable")
    return str(Path(path).resolve())


def _blender_arg_path(path: Path) -> str:
    text = str(path.resolve())
    if os.name != "nt":
        match = re.match(r"^/mnt/([a-zA-Z])/(.*)$", text)
        if match:
            return f"{match.group(1).upper()}:\\{match.group(2).replace('/', chr(92))}"
    return text


def _ffmpeg_binary() -> str:
    binary = shutil.which("ffmpeg")
    if not binary:
        raise ValueError("ffmpeg is unavailable; configure it on PATH")
    return binary


def _rate(value: object) -> Fraction | None:
    """Parse an ffprobe frame rate without float rounding or string comparison."""
    text = str(value or "").strip()
    if not text:
        return None
    try:
        numerator, denominator = (int(part) for part in text.split("/", 1))
    except ValueError:
        try:
            return Fraction(text).limit_denominator(100000)
        except ValueError:
            return None
    if denominator == 0:
        return None
    return Fraction(numerator, denominator)


def _frames(media: dict) -> int:
    try:
        return int(media.get("decoded_frames") or 0)
    except (TypeError, ValueError):
        return 0


def _duration(media: dict) -> float | None:
    value = media.get("duration_seconds")
    try:
        return float(value)
    except (TypeError, ValueError):
        pass
    rate = _rate(media.get("fps"))
    frames = _frames(media)
    if rate and frames:
        return float(frames / rate)
    return None


def _checks() -> tuple[list[dict], "callable"]:
    items: list[dict] = []

    def add(name: str, passed: bool | None, actual: object = None, note: str | None = None) -> None:
        entry = {"check": name, "status": "unknown" if passed is None else ("pass" if passed else "fail"), "actual": actual}
        if note:
            entry["note"] = note
        items.append(entry)

    return items, add


def _verdict(checks: list[dict]) -> int:
    if any(item["status"] == "fail" for item in checks):
        return 1
    if any(item["status"] == "unknown" for item in checks):
        return 2
    return 0


def _per_file_checks(add, label: str, media: dict) -> None:
    rate = _rate(media.get("fps"))
    add(f"{label}.integer_fps", rate is not None and rate.denominator == 1, str(media.get("fps")), "B1/D2: integer frame rate")
    add(f"{label}.fps_at_least_24", rate is not None and rate >= 24, float(rate) if rate else None, "B1/A15")
    add(f"{label}.short_edge_at_least_1080", min(int(media["width"]), int(media["height"])) >= 1080, [media["width"], media["height"]], "C4: short edge, not long edge")
    add(f"{label}.h264", media.get("video_codec") == "h264", media.get("video_codec"), "B2")
    add(f"{label}.mp4_container", "mp4" in str(media.get("format_name", "")), media.get("format_name"), "B3")


def _audio_checks(add, label: str, media: dict) -> None:
    tracks = media.get("audio") or []
    add(f"{label}.has_audio", bool(tracks), len(tracks), "D8: whitebox and comparison must carry sound")
    if not tracks:
        return
    audio = tracks[0]
    add(f"{label}.audio_aac", audio.get("codec") == "aac", audio.get("codec"), "B5")
    add(f"{label}.audio_stereo", audio.get("channels") == 2, audio.get("channels"), "B5")
    try:
        sample_rate = int(audio.get("sample_rate"))
    except (TypeError, ValueError):
        sample_rate = None
    add(f"{label}.audio_sample_rate_at_least_44100", sample_rate is not None and sample_rate >= 44100, audio.get("sample_rate"), "B5")
    try:
        bit_rate = int(audio.get("bit_rate"))
    except (TypeError, ValueError):
        bit_rate = None
    add(f"{label}.audio_bitrate_at_least_320000", bit_rate is not None and bit_rate >= 320000, audio.get("bit_rate"), "B5")
    bits = audio.get("bits_per_sample") or audio.get("bits_per_raw_sample")
    add(f"{label}.audio_not_24bit", None if not bits else int(bits) != 24, bits, "B6: 24-bit is rejected; AAC reports no PCM depth")


def _black_events(path: Path, start: float | None = None, duration: float | None = None) -> list[str]:
    command = [_ffmpeg_binary(), "-hide_banner", "-nostats", "-loglevel", "info", "-i", str(path)]
    if start is not None:
        command += ["-ss", f"{max(0.0, start):.6f}"]
    if duration is not None:
        command += ["-t", f"{max(0.001, duration):.6f}"]
    command += ["-vf", "blackdetect=d=0.02:pix_th=0.10", "-an", "-f", "null", "-"]
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    if result.returncode:
        return []
    return [line.strip() for line in (result.stderr or "").splitlines() if "black_start:" in line]


def inspect_video(video_path: str) -> dict:
    """Read local source video metadata; never modifies the source."""
    return {**probe_video(video_path), "sha256": sha256_file(video_path)}


def suggest_shots(video_path: str, threshold: float = 0.30) -> dict:
    """Suggest cut points and frame-based shots. Every cut remains unapproved."""
    metadata = probe_video(video_path)
    cuts = detect_scene_cuts(video_path, threshold)
    shots = make_shot_sheet(video_path, cuts, str(metadata["fps"]))
    return {
        "video": metadata,
        "cut_suggestions": cuts,
        "shots": shots,
        "warning": "Cut suggestions are evidence, not edits. Confirm every boundary on adjacent frames (A1).",
    }


def view_video_contact_sheet(
    video_path: str,
    frames: int = 16,
    start_frame: int | None = None,
    end_frame: int | None = None,
) -> tuple[str, bytes]:
    """Return an evenly sampled contact sheet for visual shot and action analysis."""
    source = _path(video_path)
    suffix = f"-{start_frame or 0}-{end_frame or 'end'}"
    output = Path(tempfile.gettempdir()) / "whitebox-video" / f"{source.stem}{suffix}-contact.jpg"
    image_path = make_contact_sheet(source, output, frames, start_frame=start_frame, end_frame=end_frame)
    return "image/jpeg", image_path.read_bytes()


def view_video_frame(video_path: str, frame: int) -> tuple[str, bytes]:
    """Extract decoded frame ``frame`` exactly and return it for visual inspection."""
    source = _path(video_path)
    metadata = probe_video(source)
    frame_count = _frames(metadata)
    if not 0 <= frame < frame_count:
        raise ValueError(f"frame must be between 0 and {frame_count - 1}")
    output = Path(tempfile.gettempdir()) / "whitebox-video" / f"{source.stem}-f{frame:08d}.jpg"
    image_path = extract_frame_at_index(source, frame, output)
    return "image/jpeg", image_path.read_bytes()


def inspect_l3_rig(reference_blend: str, blender_executable: str | None = None) -> dict:
    """Read-only inventory of the L3 mesh and armature in the supplied blend."""
    source = _path(reference_blend)
    blender = _blender_path(blender_executable)
    script = Path(__file__).resolve().parents[2] / "blender_addon" / "whitebox_video" / "scripts" / "inspect_rig.py"
    result = subprocess.run(
        [blender, "--background", "--factory-startup", _blender_arg_path(source), "--python", _blender_arg_path(script)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180, check=False,
    )
    if result.returncode:
        raise RuntimeError(result.stderr[-4000:] or "Blender rig inspection failed")
    marker = "WHITEBOX_RIG_JSON="
    line = next((line for line in result.stdout.splitlines() if line.startswith(marker)), None)
    if line is None:
        raise RuntimeError("Rig inspection returned no structured result")
    report = json.loads(line[len(marker):])
    report["forbidden_detected"] = bool(report.get("forbidden_objects"))
    return report


def _plan_file(plan_path: str | None, plan_json: str | None) -> Path:
    """Accept either a path to a plan file or inline JSON text."""
    candidate = plan_path or plan_json
    if not candidate:
        raise ValueError("Provide plan_path (file) or plan_json (inline JSON text)")
    text = str(candidate).strip()
    if text.startswith("{") or text.startswith("["):
        handle = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8")
        handle.write(text)
        handle.close()
        return Path(handle.name)
    return _path(text)


def apply_blender_plan(
    project_blend: str,
    plan_type: str,
    output_blend: str,
    plan_path: str | None = None,
    plan_json: str | None = None,
    blender_executable: str | None = None,
) -> dict:
    """Apply a scene/camera/motion plan to a copy of a .blend project."""
    project = _path(project_blend)
    plan = _plan_file(plan_path, plan_json)
    output = _path(output_blend, must_exist=False)
    if project == output:
        raise ValueError("output_blend must differ from project_blend; source projects are never overwritten")
    if output.exists():
        raise ValueError(f"output_blend already exists; refusing to overwrite: {output}")
    if plan_type not in {"SCENE", "CAMERA", "MOTION"}:
        raise ValueError("plan_type must be SCENE, CAMERA, or MOTION")
    blender = _blender_path(blender_executable)
    bridge = Path(__file__).resolve().parents[2] / "blender_addon" / "whitebox_video" / "scripts" / "apply_plan.py"
    output.parent.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(
        [blender, "--background", "--factory-startup", _blender_arg_path(project), "--python", _blender_arg_path(bridge), "--",
         _blender_arg_path(plan), plan_type, _blender_arg_path(output)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900, check=False,
    )
    if result.returncode or not output.is_file():
        raise RuntimeError((result.stderr + "\n" + result.stdout)[-6000:] or "Blender plan application failed")
    return {"output_blend": str(output), "plan_type": plan_type, "plan_file": str(plan), "source_preserved": True}


def apply_render_settings(
    project_blend: str,
    output_blend: str,
    width: int,
    height: int,
    percent: int = 100,
    blender_executable: str | None = None,
) -> dict:
    """Write explicit delivery resolution into a new .blend copy (C3/C4)."""
    project = _path(project_blend)
    output = _path(output_blend, must_exist=False)
    if project == output:
        raise ValueError("output_blend must differ from project_blend")
    if output.exists():
        raise ValueError(f"output_blend already exists; refusing to overwrite: {output}")
    if width % 2 or height % 2:
        raise ValueError("H.264 requires even width and height")
    if min(width, height) < 1080:
        raise ValueError("short edge must be at least 1080 pixels (C4)")
    if not 1 <= percent <= 100:
        raise ValueError("percent must be between 1 and 100")
    blender = _blender_path(blender_executable)
    script = Path(__file__).resolve().parents[2] / "blender_addon" / "whitebox_video" / "scripts" / "set_render.py"
    output.parent.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(
        [blender, "--background", "--factory-startup", _blender_arg_path(project), "--python", _blender_arg_path(script), "--",
         str(width), str(height), str(percent), _blender_arg_path(output)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600, check=False,
    )
    if result.returncode or not output.is_file():
        raise RuntimeError((result.stderr + "\n" + result.stdout)[-6000:] or "Render size application failed")
    return {"output_blend": str(output), "width": width, "height": height, "percent": percent, "source_preserved": True}


def render_size_plan(width: int, height: int) -> dict:
    """Calculate exact-ratio, even pixel dimensions with a short edge >=1080."""
    if width < 1 or height < 1:
        raise ValueError("width and height must be positive integers")
    divisor = math.gcd(width, height)
    unit_x, unit_y = width // divisor, height // divisor
    multiplier = math.ceil(1080 / min(unit_x, unit_y))
    if (unit_x * multiplier) % 2 or (unit_y * multiplier) % 2:
        multiplier += 1
    return {
        "source_pixels": [width, height],
        "minimum_exact_ratio_even_pixels": [unit_x * multiplier, unit_y * multiplier],
        "short_edge_pixels": min(unit_x * multiplier, unit_y * multiplier),
        "comparison_stack_pixels": [unit_x * multiplier, unit_y * multiplier * 2],
        "notes": ["Write this explicit size into the project; do not approximate 1080p with resolution_percentage.",
                  "The comparison stack is the whitebox above and the original below, each panel at the same size.",
                  "Upscaling cannot restore detail from a source below the required short edge."],
    }


def audit_triplet(original_path: str, whitebox_path: str, comparison_path: str | None = None) -> dict:
    """Audit original, whitebox and comparison delivery facts; visual QA stays pending."""
    media = {
        "original": probe_video(original_path),
        "whitebox": probe_video(whitebox_path),
    }
    if comparison_path:
        media["comparison"] = probe_video(comparison_path)
    checks, add = _checks()

    for label, item in media.items():
        _per_file_checks(add, label, item)

    rates = {label: _rate(item.get("fps")) for label, item in media.items()}
    baseline = rates["original"]
    add("fps_matches_all", all(rate == baseline for rate in rates.values()), {k: str(v) for k, v in rates.items()}, "D2/D9")
    frame_counts = {label: _frames(item) for label, item in media.items()}
    add("decoded_frame_count_matches", len(set(frame_counts.values())) == 1, frame_counts, "D4")

    durations = {label: _duration(item) for label, item in media.items()}
    tolerance = 0.5 / float(baseline) if baseline else 0.05
    origin = durations["original"]
    for label in ("whitebox", "comparison"):
        if label in durations and origin is not None and durations[label] is not None:
            add(f"duration_matches.{label}", abs(durations[label] - origin) <= tolerance, {label: durations[label], "original": origin}, f"D3/D9 tolerance={tolerance:.4f}s")

    if "comparison" in media:
        comparison = media["comparison"]
        original = media["original"]
        scale = comparison["width"] / original["width"] if original["width"] else 1.0
        panel_height = comparison["height"] / 2
        expected_panel = original["height"] * scale
        add("comparison_is_stacked_pair", comparison["height"] % 2 == 0 and abs(panel_height - expected_panel) <= 2, [panel_height, round(expected_panel, 2)], "A16 (2026-11-18 user revision): whitebox on top, original below; dimensions only, content order requires visual review")
        add("comparison_panel_short_edge", min(comparison["width"], panel_height) >= 1080, [comparison["width"], panel_height], "C4")
        add("comparison_audio_present", bool(comparison.get("audio")), len(comparison.get("audio") or []), "D8")
        _audio_checks(add, "comparison", comparison)

    _audio_checks(add, "whitebox", media["whitebox"])

    for label in ("whitebox", "comparison"):
        if label not in media:
            continue
        item = media[label]
        events = _black_events(Path(item["path"]))
        add(f"black_frames.{label}", not events, events[:10], "A5/A23")
        total = _duration(item) or 0.0
        tail = _black_events(Path(item["path"]), start=max(0.0, total - 1.0), duration=1.0)
        add(f"black_frames_last_second.{label}", not tail, tail[:5], "A5/A23: explicit final-second scan")

    return {
        "exit_code": _verdict(checks),
        "checks": checks,
        "visual_review": "pending_user_review",
        "notes": [
            "Passing technical checks never certifies shot timing, camera, occlusion, action or lighting.",
            "Audio bit depth is unknowable for AAC; a 24-bit source must be rejected before encoding (B6).",
            "Original media stays read-only; remux or re-encode always writes a new file.",
        ],
    }


def audit_video_pair(original_path: str, whitebox_path: str) -> dict:
    """Two-file subset of audit_triplet, kept for callers without a comparison video."""
    return audit_triplet(original_path, whitebox_path, None)


def _reparse_point(item: Path) -> bool:
    if item.is_symlink():
        return True
    try:
        attributes = item.stat().st_file_attributes
    except (AttributeError, OSError):
        return False
    return bool(attributes & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400))


def _blend_magic(item: Path) -> bool:
    try:
        with item.open("rb") as handle:
            head = handle.read(12)
    except OSError:
        return False
    return head.startswith(b"BLENDER") or head.startswith(b"\x1f\x8b")


SUSPICIOUS_NAME = re.compile(r"(副本|copy|final|备份|\(\d+\)|_v\d+|v\d+$)", re.IGNORECASE)


def audit_package_folder(
    folder: str,
    sample_id: str,
    labels: list[str] | None = None,
    archive: str | None = None,
) -> dict:
    """Read-only flat-folder check for the four required delivery artifacts."""
    root = Path(folder).expanduser().resolve()
    if not root.is_dir():
        raise ValueError(f"Package folder does not exist: {root}")
    if sample_id in {"", ".", ".."} or Path(sample_id).name != sample_id:
        raise ValueError("sample_id must be a single file-name component")
    required = {sample_id + ".mp4", sample_id + "白模.mp4", sample_id + "对比.mp4", sample_id + ".blend"}
    labels = set(labels or [])
    if any(Path(label).name != label or label in {".", ".."} for label in labels):
        raise ValueError("labels must be direct file names")
    if labels & required:
        raise ValueError("labels cannot replace required delivery files")
    allowed = required | labels
    children = list(root.iterdir())
    names = {item.name for item in children}
    backups = sorted(name for name in names if re.search(r"\.blend\d+$", name))
    checks = [
        {"check": "root_folder_matches_id", "status": "pass" if root.name == sample_id else "fail", "actual": root.name, "note": "A7/D7"},
        {"check": "flat_directory", "status": "pass" if all(item.is_file() and not _reparse_point(item) for item in children) else "fail", "note": "C5/D6"},
        {"check": "required_files", "status": "pass" if required <= names else "fail", "actual": sorted(required - names), "note": "C5"},
        {"check": "provided_labels", "status": "pass" if labels <= names else "fail", "actual": sorted(labels - names), "note": "D6"},
        {"check": "no_extra_files", "status": "pass" if not names - allowed else "fail", "actual": sorted(names - allowed), "note": "C5/D6: no meta, no subfolders, no reports"},
        {"check": "no_blend_backup", "status": "pass" if not backups else "fail", "actual": backups, "note": "D5"},
        {"check": "no_shortcut", "status": "pass" if not any(_reparse_point(root / name) for name in names) else "fail", "note": "D5"},
        {"check": "clean_names", "status": "pass" if not [n for n in names if SUSPICIOUS_NAME.search(n)] else "fail", "actual": sorted(n for n in names if SUSPICIOUS_NAME.search(n)), "note": "D7"},
    ]
    blend_name = sample_id + ".blend"
    if blend_name in names:
        checks.append({"check": "blend_is_real_file", "status": "pass" if _blend_magic(root / blend_name) else "fail", "note": "D5: BLENDER magic bytes"})
    for name in sorted(allowed & names):
        item = root / name
        checks.append({"check": "nonempty." + name, "status": "pass" if item.is_file() and item.stat().st_size > 0 else "fail", "actual": item.stat().st_size if item.is_file() else None})
    if archive:
        archive_path = _path(archive)
        with zipfile.ZipFile(archive_path) as bundle:
            members = [name.replace("\\", "/") for name in bundle.namelist() if not name.endswith("/")]
        prefix = sample_id + "/"
        nested = [name for name in members if name[len(prefix):].count("/") > 0] if all(name.startswith(prefix) for name in members) else members
        inside = {name[len(prefix):] for name in members if name.startswith(prefix)}
        checks += [
            {"check": "archive_name_matches_id", "status": "pass" if archive_path.stem == sample_id else "fail", "actual": archive_path.name, "note": "C5"},
            {"check": "archive_single_root", "status": "pass" if members and all(name.startswith(prefix) for name in members) else "fail", "actual": members[:5], "note": "C5"},
            {"check": "archive_flat", "status": "pass" if not nested else "fail", "actual": nested[:5], "note": "C5: no subfolders inside the sample folder"},
            {"check": "archive_contents", "status": "pass" if inside == allowed else "fail", "actual": sorted(inside ^ allowed), "note": "C5/D6"},
        ]
    return {
        "exit_code": _verdict(checks),
        "checks": checks,
        "notes": ["Layout only: reopen the .blend, decode all three videos and run audit_triplet. This is not a visual QA result."],
    }


def hash_standards(standard_paths: list[str]) -> dict:
    """Record SHA-256 for each standards original so later edits are detectable."""
    if not standard_paths:
        raise ValueError("standard_paths must contain at least one file")
    files = []
    for item in standard_paths:
        path = _path(item)
        files.append({"path": str(path), "size": path.stat().st_size, "sha256": sha256_file(path)})
    return {"count": len(files), "files": files, "note": "Compare before delivery; a changed hash means the baseline moved."}


def _tool_result(name: str, arguments: dict) -> dict:
    functions = {
        "inspect_video": inspect_video,
        "suggest_shots": suggest_shots,
        "view_video_contact_sheet": view_video_contact_sheet,
        "view_video_frame": view_video_frame,
        "inspect_l3_rig": inspect_l3_rig,
        "apply_blender_plan": apply_blender_plan,
        "apply_render_settings": apply_render_settings,
        "render_size_plan": render_size_plan,
        "audit_video_pair": audit_video_pair,
        "audit_triplet": audit_triplet,
        "audit_package_folder": audit_package_folder,
        "hash_standards": hash_standards,
    }
    if name not in functions:
        raise ValueError(f"Unknown tool: {name}")
    result = functions[name](**arguments)
    if isinstance(result, tuple) and len(result) == 2 and isinstance(result[1], bytes):
        mime_type, data = result
        return {"content": [{"type": "image", "mimeType": mime_type, "data": base64.b64encode(data).decode("ascii")}]}
    return {"content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False, indent=2)}]}


def _dispatch(request: dict) -> dict | None:
    method = request.get("method")
    request_id = request.get("id")
    params = request.get("params") or {}
    if method == "notifications/initialized" or request_id is None:
        return None
    if method == "initialize":
        requested = params.get("protocolVersion", "2024-11-05")
        return {"jsonrpc": "2.0", "id": request_id, "result": {
            "protocolVersion": requested,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "bm-skills", "version": "2.0.2"},
            "instructions": "Local whitebox-video tooling for bm-skills. Technical audit only; final visual approval belongs to the user.",
        }}
    if method == "ping":
        return {"jsonrpc": "2.0", "id": request_id, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": request_id, "result": {"tools": TOOLS}}
    if method == "tools/call":
        try:
            result = _tool_result(params["name"], params.get("arguments") or {})
            result["isError"] = False
            return {"jsonrpc": "2.0", "id": request_id, "result": result}
        except Exception as error:
            return {"jsonrpc": "2.0", "id": request_id, "result": {
                "content": [{"type": "text", "text": f"{type(error).__name__}: {error}"}],
                "isError": True,
            }}
    return {"jsonrpc": "2.0", "id": request_id, "error": {"code": -32601, "message": f"Method not found: {method}"}}


def main() -> None:
    for line in sys.stdin:
        try:
            request = json.loads(line)
            response = _dispatch(request)
        except Exception as error:
            response = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": str(error)}}
        if response is not None:
            sys.stdout.write(json.dumps(response, ensure_ascii=False, separators=(",", ":")) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
