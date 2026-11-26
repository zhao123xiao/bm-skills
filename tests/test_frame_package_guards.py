"""Regression guards for the 2.0.x frame-package contract.

Covers three audit findings that all passed a structure-only check:
  * --verify-hashes did not cover keyframe PNGs (measurement baseline),
  * issues.md accepted path traversal, empty severity/status and fractional bbox,
  * full-frame-index rows were only counted, never compared with the manifest.
"""
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "skill" / "bm-skills" / "tools"
PREPARE = TOOLS / "prepare_measurement_package.py"
ISSUE_TOOL = TOOLS / "frame_issue_ref.py"


def make_video(path, frames=4, width=64, height=48, fps=24):
    ffmpeg = shutil.which("ffmpeg")
    assert ffmpeg
    subprocess.run([ffmpeg, "-v", "error", "-f", "lavfi", "-i",
                    f"color=c=gray:s={width}x{height}:r={fps}:d={frames/fps}",
                    "-frames:v", str(frames), "-an", "-c:v", "libx264", "-preset", "ultrafast",
                    "-pix_fmt", "yuv420p", "-y", str(path)], check=True)
    return path


def call(*args):
    return subprocess.run([sys.executable, *map(str, args)], capture_output=True,
                          text=True, encoding="utf-8", errors="replace")


def build(tmp_path, frames=4):
    video = make_video(tmp_path / "s.mp4", frames=frames)
    shots = tmp_path / "shots.json"
    shots.write_text(json.dumps({"shots": [
        {"id": "S1", "source_index0_start": 0, "source_index0_end": frames - 1}]}), encoding="utf-8")
    keyframes = tmp_path / "kf.json"
    keyframes.write_text(json.dumps({"keyframes": [
        {"index": 0, "reason": "start anchor"},
        {"index": frames - 1, "reason": "end anchor"}]}), encoding="utf-8")
    out = tmp_path / "pkg"
    result = call(PREPARE, "--video", video, "--shots", shots,
                  "--keyframes", keyframes, "--out", out)
    assert result.returncode == 0, result.stdout + result.stderr
    return out, video


def manifest_rows(pkg):
    rows = [json.loads(line) for line in (pkg / "manifest.jsonl").read_text(encoding="utf-8").splitlines()]
    return rows[0], rows[1:]


def test_keyframe_png_hash_is_recorded_and_verified(tmp_path):
    pkg, _ = build(tmp_path)
    package_row, rows = manifest_rows(pkg)
    assert package_row["protocol"] == "bm-measurement-frame-package/2.0"
    key_rows = [row for row in rows if row["is_keyframe"]]
    assert key_rows and all(row.get("keyframe_sha256") for row in key_rows)

    png = pkg / key_rows[0]["keyframe_path"]
    assert hashlib.sha256(png.read_bytes()).hexdigest() == key_rows[0]["keyframe_sha256"]

    ok = call(PREPARE, "--verify", "--out", pkg, "--verify-hashes")
    assert ok.returncode == 0, ok.stdout + ok.stderr

    from PIL import Image
    with Image.open(png) as image:
        image.convert("RGB").point(lambda value: 255 - value).save(png)

    bad = call(PREPARE, "--verify", "--out", pkg, "--verify-hashes")
    assert bad.returncode != 0
    assert "keyframe hash mismatch" in bad.stderr


def add_issue(pkg, row):
    with (pkg / "issues.md").open("a", encoding="utf-8") as stream:
        stream.write(row + "\n")


def test_issue_ledger_rejects_path_escape_and_sloppy_fields(tmp_path):
    pkg, _ = build(tmp_path)
    outside = tmp_path / "outside.jpg"
    shutil.copyfile(pkg / "frames/all-frames/f000000.jpg", outside)

    good = ("| I-001 | S1 | 0 | `frames/all-frames/f000000.jpg` | 0,0,8,8 | wall | major | "
            "original is inset | b000001 | open |")
    add_issue(pkg, good)
    assert call(ISSUE_TOOL, "--package", pkg, "--strict").returncode == 0

    cases = {
        "path escape": "| I-002 | S1 | 0 | `../outside.jpg` | 0,0,8,8 | x | major | y | z | open |",
        "absolute path": f"| I-003 | S1 | 0 | `{outside.as_posix()}` | 0,0,8,8 | x | major | y | z | open |",
        "empty severity/status": "| I-004 | S1 | 0 | `frames/all-frames/f000000.jpg` | 0,0,8,8 | x |  | y | z |  |",
        "fractional bbox": "| I-005 | S1 | 0 | `frames/all-frames/f000000.jpg` | 0.9,0,2,2 | x | major | y | z | open |",
        "unknown severity": "| I-006 | S1 | 0 | `frames/all-frames/f000000.jpg` | 0,0,8,8 | x | blocker! | y | z | open |",
        "keyframe path as jpg": "| I-007 | S1 | 0 | `frames/keyframes/f000000.jpg` | 0,0,8,8 | x | major | y | z | open |",
    }
    for label, row in cases.items():
        original = (pkg / "issues.md").read_text(encoding="utf-8")
        add_issue(pkg, row)
        result = call(ISSUE_TOOL, "--package", pkg, "--strict")
        assert result.returncode != 0, f"{label} was accepted"
        prepare = call(PREPARE, "--verify", "--out", pkg, "--verify-hashes")
        assert prepare.returncode != 0, f"{label} passed prepare --verify"
        (pkg / "issues.md").write_text(original, encoding="utf-8")


def test_deep_verify_checks_index_rows_not_only_counts(tmp_path):
    pkg, _ = build(tmp_path)
    index = pkg / "full-frame-index.md"
    original = index.read_text(encoding="utf-8")

    shallow = call(PREPARE, "--verify", "--out", pkg)
    assert shallow.returncode == 0

    # Swap one path in the index but keep the row count: structure-only verify passes.
    tampered = original.replace("frames/all-frames/f000001.jpg", "frames/all-frames/f000002.jpg")
    assert tampered != original
    index.write_text(tampered, encoding="utf-8")
    assert call(PREPARE, "--verify", "--out", pkg).returncode == 0
    deep = call(PREPARE, "--verify", "--out", pkg, "--verify-deep")
    assert deep.returncode != 0
    assert "jpeg_path" in deep.stderr

    # A pending keyframe reason must block M0 readiness, not the structure check.
    index.write_text(original, encoding="utf-8")
    survey = pkg / "keyframe-survey.md"
    survey_text = survey.read_text(encoding="utf-8")
    survey.write_text(survey_text.replace("start anchor", "pending", 1), encoding="utf-8")
    assert call(PREPARE, "--verify", "--out", pkg).returncode == 0
    deep = call(PREPARE, "--verify", "--out", pkg, "--verify-deep")
    assert deep.returncode != 0
    assert "selection reason" in deep.stderr
