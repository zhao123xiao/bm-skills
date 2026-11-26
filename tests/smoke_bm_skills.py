"""Smoke test: prove the new tool contracts behave as documented."""

import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path[:0] = [r"D:\3D-test\whitebox-plugin\mcp", r"D:\3D-test\whitebox-plugin"]

import whitebox_mcp.server as srv

SRC = r"D:\3D-test\白模视频\测试题\白膜-海上钢琴师-ET尹希乐-11.mp4"
L3 = r"D:\3D-test\白模视频\骨骼绑定.blend"
COMPARISON = r"D:\3D-test\白模视频\作业参照标准\181415a458871ab447291b9b52aeee51_000_0-15p79对比.mp4"
if not Path(COMPARISON).exists():
    found = list(Path(r"D:\3D-test\白模视频").rglob("*对比.mp4"))
    COMPARISON = str(found[0]) if found else ""

out = {}

meta = srv.inspect_video(SRC)
out["inspect_video"] = {
    "size": [meta["width"], meta["height"]],
    "fps": meta["fps"],
    "frames": meta["decoded_frames"],
    "format_name": meta["format_name"],
    "audio": meta["audio"][:1],
    "sha256_prefix": meta["sha256"][:12],
}

mime, a = srv.view_video_frame(SRC, 143)
mime, b = srv.view_video_frame(SRC, 144)
out["frame_exact"] = {
    "f143_sha": hashlib.sha256(a).hexdigest()[:12],
    "f144_sha": hashlib.sha256(b).hexdigest()[:12],
    "adjacent_frames_differ": a != b,
    "bytes": [len(a), len(b)],
}

plan = srv.render_size_plan(3840, 1632)
out["render_size_plan"] = plan

with tempfile.TemporaryDirectory() as temporary:
    plan_path = Path(temporary) / "m.json"
    plan_path.write_text(
        json.dumps({"rig": "rig", "keys": [{"frame": 0, "bones": {"root": {"location": [0, 0, 0]}}}]}),
        encoding="utf-8",
    )
    resolved = srv._plan_file(str(plan_path), None)
    inline = srv._plan_file(None, '{"keys": []}')
    out["plan_resolution"] = {
        "path_passthrough": str(resolved) == str(plan_path),
        "inline_json_written": inline.is_file() and inline.read_text(encoding="utf-8") == '{"keys": []}',
    }

triplet = srv.audit_triplet(SRC, SRC, COMPARISON) if COMPARISON else srv.audit_triplet(SRC, SRC)
out["audit_triplet"] = {
    "exit_code": triplet["exit_code"],
    "checks": len(triplet["checks"]),
    "failed": [c["check"] for c in triplet["checks"] if c["status"] == "fail"][:8],
    "unknown": [c["check"] for c in triplet["checks"] if c["status"] == "unknown"][:5],
    "has_new_layout_check": any("stacked_pair" in c["check"] for c in triplet["checks"]),
    "has_last_second_check": any("last_second" in c["check"] for c in triplet["checks"]),
}

print("===SMOKE===")
print(json.dumps(out, ensure_ascii=False, indent=2))
