import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path


def test_stdio_mcp_initialize_and_tools_list():
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    environment = os.environ.copy()
    environment["PYTHONPATH"] = os.pathsep.join([os.path.join(root, "mcp"), root])
    requests = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
    ]
    result = subprocess.run(
        [sys.executable, "-m", "whitebox_mcp.server"],
        input="\n".join(json.dumps(request) for request in requests) + "\n",
        capture_output=True,
        text=True,
        env=environment,
        check=True,
    )
    responses = [json.loads(line) for line in result.stdout.splitlines()]
    assert responses[0]["result"]["serverInfo"]["name"] == "bm-skills"
    tools = responses[1]["result"]["tools"]
    assert len(tools) == 12
    assert {tool["name"] for tool in tools} >= {
        "inspect_video", "view_video_frame", "apply_blender_plan", "apply_render_settings",
        "audit_triplet", "audit_package_folder", "hash_standards",
    }


def test_tool_errors_are_returned_without_crashing():
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    environment = os.environ.copy()
    environment["PYTHONPATH"] = os.pathsep.join([os.path.join(root, "mcp"), root])
    request = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {
        "name": "inspect_video", "arguments": {"video_path": "/path/that/does/not/exist.mp4"}
    }}
    result = subprocess.run(
        [sys.executable, "-m", "whitebox_mcp.server"],
        input=json.dumps(request) + "\n",
        capture_output=True,
        text=True,
        env=environment,
        check=True,
    )
    response = json.loads(result.stdout)
    assert response["result"]["isError"] is True
    assert "does not exist" in response["result"]["content"][0]["text"]


def test_render_size_plan_preserves_ratio_and_even_dimensions():
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    environment = os.environ.copy()
    environment["PYTHONPATH"] = os.pathsep.join([os.path.join(root, "mcp"), root])
    request = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {
        "name": "render_size_plan", "arguments": {"width": 3840, "height": 1632}
    }}
    result = subprocess.run(
        [sys.executable, "-m", "whitebox_mcp.server"],
        input=json.dumps(request) + "\n",
        capture_output=True,
        text=True,
        env=environment,
        check=True,
    )
    payload = json.loads(result.stdout)["result"]["content"][0]["text"]
    plan = json.loads(payload)
    width, height = plan["minimum_exact_ratio_even_pixels"]
    assert min(width, height) >= 1080
    assert width % 2 == height % 2 == 0
    assert width * 1632 == height * 3840
    assert any("whitebox above and the original below" in note for note in plan["notes"])


def test_audit_package_rejects_backup_and_fake_blend():
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    environment = os.environ.copy()
    environment["PYTHONPATH"] = os.pathsep.join([os.path.join(root, "mcp"), root])
    with tempfile.TemporaryDirectory() as temporary:
        folder = Path(temporary) / "piano11"
        folder.mkdir()
        for name in ("piano11.mp4", "piano11白模.mp4", "piano11对比.mp4"):
            (folder / name).write_bytes(b"x")
        (folder / "piano11.blend").write_bytes(b"not a blend")
        (folder / "piano11.blend1").write_bytes(b"backup")
        request = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {
            "name": "audit_package_folder", "arguments": {"folder": str(folder), "sample_id": "piano11"}
        }}
        result = subprocess.run(
            [sys.executable, "-m", "whitebox_mcp.server"],
            input=json.dumps(request) + "\n",
            capture_output=True,
            text=True,
            env=environment,
            check=True,
        )
        report = json.loads(json.loads(result.stdout)["result"]["content"][0]["text"])
        statuses = {item["check"]: item["status"] for item in report["checks"]}
        assert statuses["no_blend_backup"] == "fail"
        assert statuses["blend_is_real_file"] == "fail"
        assert statuses["no_extra_files"] == "fail"
        assert report["exit_code"] == 1


def test_triplet_layout_note_requires_visual_order_review(monkeypatch):
    root = Path(__file__).resolve().parents[1]
    monkeypatch.syspath_prepend(str(root / "mcp"))
    from whitebox_mcp import server

    def probe(path):
        return {"path": path, "width": 1920, "height": 2160 if path == "comparison.mp4" else 1080,
                "fps": "30/1", "frame_count": 30, "duration_seconds": 1.0, "audio": [{}]}

    monkeypatch.setattr(server, "probe_video", probe)
    monkeypatch.setattr(server, "_per_file_checks", lambda *args: None)
    monkeypatch.setattr(server, "_audio_checks", lambda *args: None)
    monkeypatch.setattr(server, "_frames", lambda media: media["frame_count"])
    monkeypatch.setattr(server, "_duration", lambda media: media["duration_seconds"])
    monkeypatch.setattr(server, "_black_events", lambda *args, **kwargs: [])
    report = server.audit_triplet("original.mp4", "whitebox.mp4", "comparison.mp4")
    geometry = next(item for item in report["checks"] if item["check"] == "comparison_is_stacked_pair")
    assert geometry["status"] == "pass"
    assert "whitebox on top, original below" in geometry["note"]
    assert "dimensions only, content order requires visual review" in geometry["note"]
    assert report["visual_review"] == "pending_user_review"
