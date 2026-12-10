# -*- coding: utf-8 -*-
"""wb_colmap.py — COLMAP（CPU）解算：特征→匹配→建图→(BA) → 相机与残差摘要

B370 上没有 CUDA，**必须** --FeatureExtraction.use_gpu 0（默认 1 会崩）。

用法：
  python wb_colmap.py --images <目录> --out <目录> [--cam-model SIMPLE_RADIAL|PINHOLE] [--matcher exhaustive|sequential]
输出 out/summary.json：registered_images / points / mean_reproj_error / sparse 目录
"""
from __future__ import annotations
import argparse, json, os, re, shutil, subprocess, sys
from pathlib import Path

COLMAP = os.environ.get("WHITEBOX3D_COLMAP") or shutil.which("colmap")


def run(cmd, timeout=3600):
    import time
    t0 = time.time()
    p = subprocess.run([str(c) for c in cmd], capture_output=True, text=True,
                       timeout=timeout, encoding="utf-8", errors="replace")
    return p.returncode, (p.stdout or "") + (p.stderr or ""), round(time.time() - t0, 1)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--images", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--cam-model", default="SIMPLE_RADIAL")
    ap.add_argument("--matcher", default="exhaustive", choices=["exhaustive", "sequential"])
    ap.add_argument("--single-camera", type=int, default=1)
    a = ap.parse_args(argv)

    if not COLMAP or not Path(COLMAP).is_file():
        print(json.dumps({"ok": False, "error": f"找不到 COLMAP，请设置 WHITEBOX3D_COLMAP 或将 colmap 加入 PATH"}, ensure_ascii=False)); return 2
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    db = out / "database.db"
    sparse = out / "sparse"
    sparse.mkdir(exist_ok=True)
    log = []

    rc, t, s = run([COLMAP, "feature_extractor", "--database_path", db, "--image_path", a.images,
                    "--ImageReader.single_camera", str(a.single_camera),
                    "--ImageReader.camera_model", a.cam_model,
                    "--FeatureExtraction.use_gpu", "0"])
    log.append({"step": "feature_extractor", "rc": rc, "seconds": s})
    if rc != 0:
        print(json.dumps({"ok": False, "step": "feature_extractor", "log": log[-1], "tail": t[-600:]}, ensure_ascii=False)); return 2

    mcmd = [COLMAP, "exhaustive_matcher" if a.matcher == "exhaustive" else "sequential_matcher",
            "--database_path", db, "--FeatureMatching.use_gpu", "0"]
    rc, t, s = run(mcmd)
    log.append({"step": "matcher", "rc": rc, "seconds": s})
    if rc != 0:
        print(json.dumps({"ok": False, "step": "matcher", "log": log[-1], "tail": t[-600:]}, ensure_ascii=False)); return 2

    rc, t, s = run([COLMAP, "mapper", "--database_path", db, "--image_path", a.images,
                    "--output_path", sparse])
    log.append({"step": "mapper", "rc": rc, "seconds": s})
    if rc != 0:
        print(json.dumps({"ok": False, "step": "mapper", "log": log[-1], "tail": t[-800:]}, ensure_ascii=False)); return 2

    # 找 sparse/0 或 sparse/N
    models = sorted([p for p in sparse.iterdir() if p.is_dir()]) if sparse.exists() else []
    if not models:
        print(json.dumps({"ok": False, "error": "mapper 未产出模型", "log": log}, ensure_ascii=False)); return 2
    model_dir = models[0]

    # 摘要：model_analyzer + 重投影误差
    rc, t, s = run([COLMAP, "model_analyzer", "--path", model_dir])
    log.append({"step": "model_analyzer", "rc": rc, "seconds": s})
    reg = re.search(r"Registered images:\s*(\d+)", t)
    pts = re.search(r"Points:\s*(\d+)", t)
    err = re.search(r"Mean reprojection error:\s*([\d.]+)", t)
    try:
        rc2, t2, _ = run([COLMAP, "model_analyzer", "--path", model_dir])
    except Exception:
        t2 = ""

    summary = {"ok": True, "images_dir": a.images, "sparse": str(model_dir),
               "registered_images": int(reg.group(1)) if reg else None,
               "points": int(pts.group(1)) if pts else None,
               "mean_reproj_error_px": float(err.group(1)) if err else None,
               "cam_model": a.cam_model, "matcher": a.matcher,
               "note": "COLMAP CPU 模式；需人工做几何三检与尺度锚定，模型输出不等于通过",
               "log": log}
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
