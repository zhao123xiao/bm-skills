"""Tests for all-decoded-frame Markdown measurement package preparation."""
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "skill" / "bm-skills" / "tools" / "prepare_measurement_package.py"


def make_video(path, frames=6, width=64, height=48, fps=24):
    ffmpeg = shutil.which("ffmpeg")
    assert ffmpeg
    subprocess.run([ffmpeg, "-v", "error", "-f", "lavfi", "-i",
                    f"color=c=gray:s={width}x{height}:r={fps}:d={frames/fps}",
                    "-frames:v", str(frames), "-an", "-c:v", "libx264", "-preset", "ultrafast",
                    "-pix_fmt", "yuv420p", "-y", str(path)], check=True)
    return path


def call(*args):
    return subprocess.run([sys.executable, str(TOOL), *map(str, args)], capture_output=True,
                          text=True, encoding="utf-8", errors="replace")


def write_keyframes(path, indices):
    path.write_text(json.dumps({"keyframes": [{"index": i, "reason": f"frame {i}"} for i in indices]}),
                    encoding="utf-8")
    return path


def test_package_contains_all_decoded_frames_and_non_inline_markdown(tmp_path):
    video = make_video(tmp_path / "source.mp4")
    shots = tmp_path / "shots.json"
    shots.write_text(json.dumps({"shots": [
        {"id": "S001", "scene_id": "SC001", "source_index0_start": 0, "source_index0_end": 2},
        {"id": "S002", "scene_id": "SC001", "source_index0_start": 3, "source_index0_end": 5},
    ]}), encoding="utf-8")
    keyframes = write_keyframes(tmp_path / "keyframes.json", [0, 5])
    out = tmp_path / "package"
    result = call("--video", video, "--shots", shots, "--keyframes", keyframes, "--out", out)
    assert result.returncode == 0, result.stdout + result.stderr
    lines = [json.loads(line) for line in (out / "manifest.jsonl").read_text(encoding="utf-8").splitlines()]
    assert lines[0]["record_type"] == "package"
    rows = lines[1:]
    assert len(rows) == 6
    assert [row["source_frame_index"] for row in rows] == list(range(6))
    assert [row["shot_id"] for row in rows] == ["S001"] * 3 + ["S002"] * 3
    for row in rows:
        frame = out / row["frame_path"]
        assert frame.is_file()
        assert hashlib.sha256(frame.read_bytes()).hexdigest() == row["frame_sha256"]
        assert row["pts"] is not None
        if row["is_keyframe"]:
            png = out / row["keyframe_path"]
            assert png.is_file()
            assert hashlib.sha256(png.read_bytes()).hexdigest() == row["keyframe_sha256"]
    assert [row["source_frame_index"] for row in rows if row["is_keyframe"]] == [0, 5]
    full_index = (out / "full-frame-index.md").read_text(encoding="utf-8")
    assert "data:image" not in full_index and "Base64" not in full_index
    assert all(f"f{i:06d}.jpg" in full_index for i in range(6))
    assert "frames/keyframes/f000000.png" in full_index
    keyframes_doc = (out / "keyframe-survey.md").read_text(encoding="utf-8")
    assert "measurement_pending" in keyframes_doc and "S001" in keyframes_doc and "S002" in keyframes_doc


def test_package_rejects_shot_gap_and_never_overwrites(tmp_path):
    video = make_video(tmp_path / "source.mp4")
    keyframes = write_keyframes(tmp_path / "keyframes.json", [0])
    bad_shots = tmp_path / "bad-shots.json"
    bad_shots.write_text(json.dumps({"shots": [
        {"id": "S001", "source_index0_start": 0, "source_index0_end": 2},
        {"id": "S002", "source_index0_start": 4, "source_index0_end": 5},
    ]}), encoding="utf-8")
    out = tmp_path / "package"
    result = call("--video", video, "--shots", bad_shots, "--keyframes", keyframes, "--out", out)
    assert result.returncode == 2 and "gap" in result.stderr
    assert not out.exists()

    good_shots = tmp_path / "good-shots.json"
    good_shots.write_text(json.dumps({"shots": [{"id": "S001", "source_index0_start": 0, "source_index0_end": 5}]}), encoding="utf-8")
    out.mkdir()
    result = call("--video", video, "--shots", good_shots, "--keyframes", keyframes, "--out", out)
    assert result.returncode == 2 and "refusing to overwrite" in result.stderr


def test_keyframes_are_required_in_build_mode(tmp_path):
    video = make_video(tmp_path / "source.mp4")
    shots = tmp_path / "shots.json"
    shots.write_text(json.dumps({"shots": [{"id": "S001", "source_index0_start": 0, "source_index0_end": 5}]}),
                     encoding="utf-8")
    result = call("--video", video, "--shots", shots, "--out", tmp_path / "package")
    assert result.returncode == 2 and "--keyframes" in result.stderr
