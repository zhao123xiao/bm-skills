# -*- coding: utf-8 -*-
"""wb_geometry_scaled.py — 几何约束的降采样包装（4K 原图 → 1920 再跑 detect）

为什么：scene_constraints detect 在 4K 上 11.1 s，在 1920 上 2.1 s（5.3×），
且 horizon/竖直线证据基本保留（线段 176→138，horizon 仍有，焦距仍 UNRELIABLE——结论不变）。
产出 JSON 里会写 original_image / detect_image / max_width，便于审计"在哪个尺度上测的"。

用法：
  python wb_geometry_scaled.py --image <原图> --out <json> [--report <md>] [--max-width 1920]
"""
from __future__ import annotations
import argparse
import json
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np

SKILL = Path(__file__).resolve().parents[3] / "tools" / "scene_constraints.py"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--report", default="")
    ap.add_argument("--max-width", type=int, default=1920)
    a = ap.parse_args(argv)

    src = Path(a.image)
    img = cv2.imdecode(np.frombuffer(src.read_bytes(), np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        print(json.dumps({"ok": False, "error": f"读不到图: {src}"}, ensure_ascii=False))
        return 2
    h, w = img.shape[:2]
    if w > a.max_width:
        scaled = cv2.resize(img, (a.max_width, int(h * a.max_width / w)), interpolation=cv2.INTER_AREA)
        tmp_dir = (Path(a.out).resolve().parent / "_geometry_inputs"); tmp_dir.mkdir(parents=True, exist_ok=True)
        tmp = tmp_dir / f"geo_{src.stem}_{a.max_width}.png"
        encoded, png = cv2.imencode(".png", scaled)
        if not encoded:
            print(json.dumps({"ok": False, "error": f"写临时图失败: {tmp}"}, ensure_ascii=False))
            return 2
        tmp.write_bytes(png.tobytes())
        detect_img = tmp
        note = f"downscaled {w}x{h} -> {scaled.shape[1]}x{scaled.shape[0]}"
    else:
        detect_img = src
        note = f"original {w}x{h}"

    cmd = [sys.executable, str(SKILL), "detect", "--image", str(detect_img), "--out", a.out]
    if a.report:
        cmd += ["--report", a.report]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0:
        print(json.dumps({"ok": False, "rc": p.returncode, "tail": (p.stderr or "")[-400:]}, ensure_ascii=False))
        return p.returncode

    # 在结果里补审计字段
    try:
        d = json.loads(Path(a.out).read_text(encoding="utf-8"))
        d["_scale_note"] = note
        d["_original_image"] = str(src)
        d["_detect_image"] = str(detect_img)
        d["_max_width"] = a.max_width
        Path(a.out).write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception:
        pass
    print(json.dumps({"ok": True, "note": note, "out": a.out}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
