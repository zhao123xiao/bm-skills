import json
import shutil
import subprocess
from pathlib import Path

import pytest

from whitebox.core.media import (
    MediaToolError,
    detect_scene_cuts,
    make_contact_sheet,
    make_shot_sheet,
    probe_video,
)


FFMPEG = shutil.which("ffmpeg")
FFPROBE = shutil.which("ffprobe")
pytestmark = pytest.mark.skipif(not FFMPEG or not FFPROBE, reason="FFmpeg tools are required")


@pytest.fixture
def synthetic_video(tmp_path):
    output = tmp_path / "two-shots.mp4"
    command = [
        FFMPEG, "-hide_banner", "-loglevel", "error",
        "-f", "lavfi", "-i", "color=c=gray:s=320x240:r=24:d=2",
        "-f", "lavfi", "-i", "color=c=white:s=320x240:r=24:d=2",
        "-filter_complex", "[0:v][1:v]concat=n=2:v=1:a=0[v]",
        "-map", "[v]", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(output),
    ]
    subprocess.run(command, check=True, capture_output=True)
    return output


def test_probe_and_shot_sheet_are_frame_based(synthetic_video):
    metadata = probe_video(synthetic_video)
    assert metadata["width"] == 320
    assert metadata["decoded_frames"] == "96"
    cuts = detect_scene_cuts(synthetic_video, threshold=0.1)
    shots = make_shot_sheet(synthetic_video, cuts, "24/1")
    assert len(shots) >= 2
    assert shots[0]["start_frame"] == 0
    assert shots[-1]["end_frame"] == 95
    assert all(shot["end_frame"] >= shot["start_frame"] for shot in shots)
    assert all(shot["cut_status"] != "approved" for shot in shots)


def test_contact_sheet_is_created(synthetic_video, tmp_path):
    output = make_contact_sheet(synthetic_video, tmp_path / "sheet.jpg", frames=8)
    assert output.is_file()
    assert output.stat().st_size > 1000


def test_invalid_inputs_fail_closed(tmp_path):
    with pytest.raises(MediaToolError, match="does not exist"):
        probe_video(tmp_path / "missing.mp4")
    with pytest.raises(MediaToolError, match="threshold"):
        detect_scene_cuts(tmp_path / "missing.mp4", threshold=2)
    with pytest.raises(MediaToolError, match="fps"):
        make_shot_sheet(tmp_path / "missing.mp4", [], "0/0")
