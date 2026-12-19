"""Regression tests for light_probe: single, compare and whole-shot batch modes."""
import json
import subprocess
import sys
from pathlib import Path

from PIL import Image

TOOL = Path(__file__).resolve().parents[1] / "skill" / "bm-skills" / "tools" / "light_probe.py"


def call(*args):
    return subprocess.run([sys.executable, str(TOOL), *map(str, args)], capture_output=True,
                          text=True, encoding="utf-8", errors="replace")


def frame(path, value, size=(160, 90)):
    Image.new("RGB", size, (value, value, value)).save(path)
    return path


def thresholds(path):
    path.write_text(json.dumps({"black_level_abs": 1, "highlight_abs": 1,
                                "contrast_stops_abs": 1, "region_mean_pct": 100,
                                "shadow_to_lit_ratio_pct": 100}), encoding="utf-8")
    return path


def test_compare_flags_bright_render(tmp_path):
    src = frame(tmp_path / "src.png", 90)
    good = frame(tmp_path / "good.png", 90)
    bright = frame(tmp_path / "bright.png", 160)

    threshold_file = thresholds(tmp_path / "thresholds.json")
    ok = call("--source", src, "--render", good, "--thresholds", threshold_file, "--out", tmp_path / "ok.json")
    assert ok.returncode == 0, ok.stderr
    assert json.loads((tmp_path / "ok.json").read_text(encoding="utf-8"))["comparison"]["verdict"] == "pass"

    bad = call("--source", src, "--render", bright, "--thresholds", threshold_file, "--out", tmp_path / "bad.json")
    assert bad.returncode == 1
    assert "median_p50" in bad.stdout


def test_region_validation_rejects_out_of_bounds(tmp_path):
    src = frame(tmp_path / "src.png", 90)
    samples = tmp_path / "regions.json"
    samples.write_text(json.dumps({"regions": [{"name": "x", "rect": [0, 0, 500, 500], "role": "lit"}]}),
                       encoding="utf-8")
    result = call("--image", src, "--samples", samples)
    assert result.returncode == 2 and "exceeds image" in result.stderr


def test_batch_aggregates_and_marks_failing_frames(tmp_path):
    source_dir = tmp_path / "src"; source_dir.mkdir()
    render_dir = tmp_path / "rnd"; render_dir.mkdir()
    for index, value in enumerate([90, 90, 90]):
        frame(source_dir / f"f{index:06d}.jpg", value)
        # render frame numbering starts at 1 by project convention
        frame(render_dir / f"{index + 1:04d}.png", 160 if index == 1 else 90)

    report = tmp_path / "batch.json"
    csv = tmp_path / "batch.csv"
    threshold_file = thresholds(tmp_path / "thresholds.json")
    result = call("--source-dir", source_dir, "--render-dir", render_dir, "--start", "0", "--end", "2",
                  "--thresholds", threshold_file, "--out", report, "--csv", csv, "--report", tmp_path / "batch.md")
    assert result.returncode == 1, result.stdout + result.stderr
    data = json.loads(report.read_text(encoding="utf-8"))
    assert data["mode"] == "batch"
    assert data["aggregate"]["frames_compared"] == 3
    assert data["aggregate"]["failing_frames"] == [1]
    assert data["aggregate"]["verdict"] == "needs_repair"
    assert data["aggregate"]["metrics"]["median_p50"]["delta"] > 0
    rows = csv.read_text(encoding="utf-8").strip().splitlines()
    assert len(rows) == 1 + 3 * 5
    assert "整镜灯光对比" in (tmp_path / "batch.md").read_text(encoding="utf-8")


def test_batch_reports_missing_frames(tmp_path):
    source_dir = tmp_path / "src"; source_dir.mkdir()
    render_dir = tmp_path / "rnd"; render_dir.mkdir()
    frame(source_dir / "f000000.jpg", 90)
    frame(render_dir / "0001.png", 90)
    threshold_file = thresholds(tmp_path / "thresholds.json")
    result = call("--source-dir", source_dir, "--render-dir", render_dir, "--start", "0", "--end", "2",
                  "--thresholds", threshold_file)
    assert result.returncode == 3  # Missing frames leave the project comparison incomplete.
    assert "missing" in result.stdout.lower() or "WARN" in result.stdout
