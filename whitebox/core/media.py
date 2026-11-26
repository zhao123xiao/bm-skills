"""Safe, local media inspection helpers used by the MCP server."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import hashlib
from pathlib import Path


class MediaToolError(RuntimeError):
    """A local media operation could not be completed safely."""


def _binary(name: str) -> str:
    binary = shutil.which(name)
    if not binary:
        raise MediaToolError(f"{name} is unavailable; configure its executable path.")
    return binary


def _input_file(path: str | Path) -> Path:
    source = Path(path).expanduser().resolve()
    if not source.is_file():
        raise MediaToolError(f"Input file does not exist: {source}")
    return source


def sha256_file(path: str | Path, chunk_size: int = 1024 * 1024) -> str:
    """Hash an input in bounded memory for provenance records."""
    source = _input_file(path)
    digest = hashlib.sha256()
    with source.open("rb") as stream:
        for chunk in iter(lambda: stream.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


def probe_video(path: str | Path, ffprobe: str = "ffprobe") -> dict:
    """Return decoded stream metadata without changing the source file."""
    source = _input_file(path)
    command = [
        _binary(ffprobe), "-v", "error", "-count_frames",
        "-show_entries",
        "stream=index,codec_type,codec_name,width,height,avg_frame_rate,r_frame_rate,"
        "nb_read_frames,duration,sample_rate,channels,bit_rate,sample_fmt,"
        "bits_per_sample,bits_per_raw_sample:format=format_name,duration",
        "-of", "json", str(source),
    ]
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    if result.returncode:
        raise MediaToolError(result.stderr.strip() or "ffprobe failed")
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError as error:
        raise MediaToolError(f"ffprobe returned invalid JSON: {error}") from error

    videos = [stream for stream in payload.get("streams", []) if stream.get("codec_type") == "video"]
    if not videos:
        raise MediaToolError("Input has no video stream")
    video = videos[0]
    return {
        "path": str(source),
        "width": video.get("width"),
        "height": video.get("height"),
        "fps": video.get("avg_frame_rate"),
        "r_fps": video.get("r_frame_rate"),
        "decoded_frames": video.get("nb_read_frames"),
        "duration_seconds": video.get("duration", payload.get("format", {}).get("duration")),
        "video_codec": video.get("codec_name"),
        "format_name": payload.get("format", {}).get("format_name"),
        "audio": [
            {
                "codec": stream.get("codec_name"),
                "sample_rate": stream.get("sample_rate"),
                "channels": stream.get("channels"),
                "bit_rate": stream.get("bit_rate"),
                "duration_seconds": stream.get("duration"),
                "sample_fmt": stream.get("sample_fmt"),
                "bits_per_sample": stream.get("bits_per_sample"),
                "bits_per_raw_sample": stream.get("bits_per_raw_sample"),
            }
            for stream in payload.get("streams", [])
            if stream.get("codec_type") == "audio"
        ],
        "source_is_read_only": True,
    }


def detect_scene_cuts(
    path: str | Path,
    threshold: float = 0.30,
    ffmpeg: str = "ffmpeg",
) -> list[dict]:
    """Suggest cut timestamps using FFmpeg; suggestions are never auto-approved."""
    if not 0.0 < threshold <= 1.0:
        raise MediaToolError("threshold must be greater than 0 and at most 1")
    source = _input_file(path)
    command = [
        _binary(ffmpeg), "-hide_banner", "-nostats", "-i", str(source),
        "-vf", f"select='gt(scene,{threshold})',showinfo", "-an", "-f", "null", "-",
    ]
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    if result.returncode:
        raise MediaToolError(result.stderr.strip()[-2000:] or "FFmpeg scene scan failed")
    cuts = []
    for line in result.stderr.splitlines():
        match = re.search(r"pts_time:([0-9]+(?:\.[0-9]+)?)", line)
        score = re.search(r"lavfi\.scene_score=([0-9]+(?:\.[0-9]+)?)", line)
        if match:
            cuts.append({
                "time_seconds": float(match.group(1)),
                "score": float(score.group(1)) if score else None,
                "status": "ai_suggested_requires_review",
            })
    return cuts


def make_contact_sheet(
    path: str | Path,
    output: str | Path,
    frames: int = 12,
    ffmpeg: str = "ffmpeg",
    start_frame: int | None = None,
    end_frame: int | None = None,
) -> Path:
    """Extract a compact, evenly spaced visual overview as a JPEG contact sheet.

    ``start_frame``/``end_frame`` restrict the scan to a slice of the timeline so a
    long clip can be reviewed in readable passes instead of one sparse grid.
    """
    if not 2 <= frames <= 48:
        raise MediaToolError("frames must be between 2 and 48")
    source = _input_file(path)
    destination = Path(output).expanduser().resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    metadata = probe_video(source)
    total_frames = int(metadata["decoded_frames"] or 0)
    if total_frames < 1:
        raise MediaToolError("Decoded frame count is unavailable")
    first = 0 if start_frame is None else max(0, int(start_frame))
    last = total_frames - 1 if end_frame is None else min(total_frames - 1, int(end_frame))
    if last <= first:
        raise MediaToolError("end_frame must be greater than start_frame")
    columns = min(4, frames)
    rows = (frames + columns - 1) // columns
    step = max(1, (last - first + 1) // frames)
    filter_graph = (
        f"select='between(n\\,{first}\\,{last})*not(mod(n\\,{step}))',"
        f"scale=480:-2,tile={columns}x{rows}"
    )
    command = [
        _binary(ffmpeg), "-hide_banner", "-loglevel", "error", "-i", str(source),
        "-vf", filter_graph, "-frames:v", "1", "-q:v", "3", str(destination),
    ]
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    if result.returncode or not destination.is_file():
        raise MediaToolError(result.stderr.strip()[-2000:] or "Contact sheet generation failed")
    return destination


def extract_frame(path: str | Path, time_seconds: float, output: str | Path, ffmpeg: str = "ffmpeg") -> Path:
    """Extract the frame nearest a timestamp.

    Timestamp seeking is not frame exact: use extract_frame_at_index for evidence
    that must match a specific decoded frame number.
    """
    if time_seconds < 0:
        raise MediaToolError("time_seconds must be non-negative")
    source = _input_file(path)
    destination = Path(output).expanduser().resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    command = [
        _binary(ffmpeg), "-hide_banner", "-loglevel", "error", "-ss", f"{time_seconds:.6f}",
        "-i", str(source), "-frames:v", "1", "-q:v", "3", str(destination),
    ]
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    if result.returncode or not destination.is_file():
        raise MediaToolError(result.stderr.strip()[-2000:] or "Frame extraction failed")
    return destination


def extract_frame_at_index(path: str | Path, index: int, output: str | Path, ffmpeg: str = "ffmpeg") -> Path:
    """Extract decoded frame number ``index`` (0-based) exactly, independent of fps.

    Uses the ``select=eq(n,...)`` filter rather than timestamp seeking so that
    variable frame rate, B-frames and long GOPs cannot shift the result by one frame.
    """
    if index < 0:
        raise MediaToolError("index must be non-negative")
    source = _input_file(path)
    destination = Path(output).expanduser().resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    command = [
        _binary(ffmpeg), "-hide_banner", "-loglevel", "error", "-i", str(source),
        "-vf", f"select=eq(n\\,{int(index)})", "-vsync", "0", "-frames:v", "1",
        "-q:v", "3", str(destination),
    ]
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    if result.returncode or not destination.is_file():
        raise MediaToolError(result.stderr.strip()[-2000:] or f"Frame {index} extraction failed")
    return destination


def make_shot_sheet(path: str | Path, cuts: list[dict], fps: str) -> list[dict]:
    """Convert suggested cut timestamps into an editable frame-based shot list."""
    try:
        numerator, denominator = (int(value) for value in fps.split("/", 1))
        frame_rate = numerator / denominator
    except (ValueError, ZeroDivisionError, AttributeError) as error:
        raise MediaToolError("fps must be a rational string such as 24/1") from error
    if frame_rate <= 0:
        raise MediaToolError("fps must be positive")
    probe = probe_video(path)
    frame_count = int(probe["decoded_frames"] or 0)
    if frame_count < 1:
        raise MediaToolError("Decoded frame count is unavailable")
    starts = [0]
    starts.extend(max(0, round(float(cut["time_seconds"]) * frame_rate)) for cut in cuts)
    starts = sorted(set(frame for frame in starts if frame < frame_count))
    shots = []
    for index, start in enumerate(starts):
        end = starts[index + 1] - 1 if index + 1 < len(starts) else frame_count - 1
        shots.append({
            "shot_id": f"shot_{index + 1:03d}",
            "start_frame": start,
            "end_frame": end,
            "start_seconds": start / frame_rate,
            "end_seconds": (end + 1) / frame_rate,
            "cut_status": "suggested_requires_review" if index else "start_of_video",
        })
    return shots
