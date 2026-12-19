# -*- coding: utf-8 -*-
"""wb_keyframes.py — 关键帧选择：1s3帧采样 → Qwen3-VL-Embedding → k-center + 强制锚点

为什么不用余弦阈值：实测片内两两余弦被压在 0.96–0.99，同一阈值在不同片上保留 6–16 帧；
k-center（最远点）只用相对排序，跨片稳定。

用法（必须用**系统 python**，它装了 OpenVINO）：
  python wb_keyframes.py --video <mp4> --out keyframes.json [--every 1.0] [--k 14] [--cut-frames "<cut_indices>"]
"""
from __future__ import annotations
import argparse, json, math, os
from pathlib import Path

import numpy as np


def sample_indices(n_frames: int, fps: float, per_second: int = 3) -> list[int]:
    """每秒 per_second 帧：首/中/尾（按 fps 归一），并保首末帧。"""
    idx = {0, max(n_frames - 1, 0)}
    s = 0
    while s * fps < n_frames:
        for t in (0.0, 0.5, 1.0):
            x = int(round((s + t) * fps))
            x = min(max(x, 0), n_frames - 1)
            idx.add(x)
        s += 1
    return sorted(idx)


def kcenter_select(vecs: np.ndarray, k: int, anchors: list[int]) -> list[int]:
    sel = list(sorted(set(a for a in anchors if 0 <= a < len(vecs))))
    if not sel:
        sel = [0]
    rest = [i for i in range(len(vecs)) if i not in sel]
    while len(sel) < min(k, len(vecs)) and rest:
        sims = np.max(vecs[rest] @ vecs[sel].T, axis=1)
        j = int(np.argmin(sims))
        sel.append(rest[j]); rest.pop(j)
    return sorted(sel)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--k", type=int, default=14)
    ap.add_argument("--cut-frames", default="")
    ap.add_argument("--model", default=os.environ.get("WHITEBOX3D_LEGACY_OV_MODEL"))
    ap.add_argument("--device", default="GPU", choices=["GPU", "CPU"])
    ap.add_argument("--max-width", type=int, default=448)
    ap.add_argument("--instruction", default="Represent the scene.")
    a = ap.parse_args(argv)
    if not a.model or not Path(a.model).is_dir():
        ap.error("legacy replay only: set WHITEBOX3D_LEGACY_OV_MODEL to an existing OpenVINO model directory")

    import cv2
    import openvino as ov
    import openvino_genai as genai

    cap = cv2.VideoCapture(a.video)
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)); fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    want = sample_indices(n, fps)
    want_set = set(want)
    frames = {}
    cur = 0
    while True:
        ok, fr = cap.read()
        if not ok:
            break
        if cur in want_set:
            frames[cur] = fr
        cur += 1
    cap.release()

    pipe = genai.EmbeddingPipeline(a.model, a.device)
    idxs = [i for i in want if i in frames]
    vecs = []
    for i in idxs:
        img = frames[i]
        h, w = img.shape[:2]
        if w > a.max_width:
            img = cv2.resize(img, (a.max_width, int(h * a.max_width / w)), interpolation=cv2.INTER_AREA)
        rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
        v = np.asarray(pipe.embed(a.instruction, images=[ov.Tensor(np.ascontiguousarray(rgb))]).embeddings.data,
                       dtype=np.float32).reshape(-1)
        vecs.append(v / (np.linalg.norm(v) + 1e-9))
    V = np.stack(vecs)

    # 强制锚点：首末 + 切点最近的采样帧
    anchors = [0, len(idxs) - 1]
    cuts = [int(x) for x in str(a.cut_frames).split(",") if x.strip()]
    cut_hits = []
    for c in cuts:
        j = int(np.argmin([abs(f - c) for f in idxs]))
        anchors.append(j); cut_hits.append(idxs[j])
    sel = kcenter_select(V, a.k, anchors)
    kept = [idxs[s] for s in sel]

    payload = {"video": a.video, "frames": n, "fps": fps, "sampled": len(idxs),
               "k": a.k, "keyframes": kept,
               "anchors": {"first": idxs[0], "last": idxs[-1], "cut_neighbours": cut_hits},
               "model": Path(a.model).name, "device": a.device, "method": "kcenter+anchors",
               "note": "关键帧只用于几何测量/审阅索引；运镜与运动仍用全帧"}
    Path(a.out).write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"ok": True, "sampled": len(idxs), "kept": len(kept), "keyframes": kept}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
