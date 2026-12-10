# -*- coding: utf-8 -*-
"""wb_cuts.py — 切点检测 CLI（像素直方图预筛 + SIFT 单应确认）

规则（来自 6 部片实测）：
  ① 强切点：matches < 8 且 pixel_score ≥ 0.30        → cut
  ② 弱切点：matches ≤ 40 且 inliers ≤ 8              → cut
  ③ 连续：  inlier_ratio ≥ 0.60 且 res_full ≤ 0.80   → not_a_cut
  ④ SIFT 不足：matches < 8 且 pixel_score < 0.15     → unknown
  ⑤ 其余：灰区 → needs_human

用法：
  python wb_cuts.py --frames-dir <all-frames 目录> --out cuts.json [--pixel-threshold 0.12] [--top-n 12]
"""
from __future__ import annotations
import argparse, json
from pathlib import Path

import cv2
import numpy as np


def pixel_scores(frames):
    scores, prev = [], None
    for i, p in enumerate(frames):
        img = cv2.imdecode(np.fromfile(p, dtype=np.uint8), cv2.IMREAD_REDUCED_COLOR_4)
        if img is None:
            continue
        small = cv2.resize(img, (480, 204), interpolation=cv2.INTER_AREA)
        g = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
        h = cv2.calcHist([hsv], [0, 1], None, [32, 16], [0, 180, 0, 256])
        h = cv2.normalize(h, h).flatten()
        if prev is not None:
            hd = float(np.linalg.norm(h - prev[0])) / np.sqrt(2)
            ad = float(np.mean(np.abs(g.astype(np.float32) - prev[1].astype(np.float32))) / 255.0)
            scores.append((i, round(0.5 * hd + 0.5 * ad, 4)))
        prev = (h, g)
    return scores


def sift_pair(a_path, b_path):
    a, b = cv2.imdecode(np.fromfile(a_path, dtype=np.uint8), cv2.IMREAD_COLOR), cv2.imdecode(np.fromfile(b_path, dtype=np.uint8), cv2.IMREAD_COLOR)
    if a is None or b is None:
        return dict(matches=0, inliers=0, ratio=0.0, median=None)
    need = 1920
    def prep(img):
        h, w = img.shape[:2]
        s = need / w
        return cv2.resize(img, (need, int(h * s)), interpolation=cv2.INTER_AREA) if s < 1 else img
    ga = cv2.cvtColor(prep(a), cv2.COLOR_BGR2GRAY)
    gb = cv2.cvtColor(prep(b), cv2.COLOR_BGR2GRAY)
    sift = cv2.SIFT_create()
    ka, da = sift.detectAndCompute(ga, None)
    kb, db = sift.detectAndCompute(gb, None)
    if da is None or db is None:
        return dict(matches=0, inliers=0, ratio=0.0, median=None)
    bf = cv2.BFMatcher(cv2.NORM_L2)
    raw = bf.knnMatch(da, db, k=2)
    raw = [m for m in raw if len(m) == 2]
    good = [m[0] for m in raw if m[0].distance < 0.75 * m[1].distance]
    if len(good) < 8:
        return dict(matches=len(good), inliers=0, ratio=0.0, median=None)
    src = np.float32([ka[m.queryIdx].pt for m in good]).reshape(-1, 1, 2)
    dst = np.float32([kb[m.trainIdx].pt for m in good]).reshape(-1, 1, 2)
    H, mask = cv2.findHomography(src, dst, cv2.RANSAC, 3.0)
    inl = int(mask.sum()) if mask is not None else 0
    med = None
    if H is not None and inl >= 4:
        pr = cv2.perspectiveTransform(src, H).reshape(-1, 2)
        d = np.linalg.norm(pr - dst.reshape(-1, 2), axis=1)[mask.ravel() == 1]
        if len(d):
            w_full = a.shape[1]
            med = float(np.median(d) / (w_full / need))
    return dict(matches=len(good), inliers=inl, ratio=inl / max(len(good), 1), median=med)


def classify(c):
    m, inl, score = c["matches"], c["inliers"], c["pixel_score"]
    if m < 8 and score >= 0.30:
        return "cut"
    if m <= 40 and inl <= 8:
        return "cut"
    if c["ratio"] >= 0.60 and (c["median"] is None or c["median"] <= 0.80):
        return "not_a_cut"
    if m < 8 and score < 0.15:
        return "unknown"
    return "needs_human"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames-dir", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--pixel-threshold", type=float, default=0.12)
    ap.add_argument("--top-n", type=int, default=12)
    a = ap.parse_args(argv)

    frames = sorted(Path(a.frames_dir).glob("*.jpg")) or sorted(Path(a.frames_dir).glob("*.png"))
    if not frames:
        print(json.dumps({"error": "no frames", "dir": a.frames_dir}))
        return 2
    scores = pixel_scores(frames)
    # 像素预筛：分数 ≥ 阈值，间隔 ≥5 帧去重，取前 top_n
    cand, used = [], []
    for i, s in sorted(scores, key=lambda x: -x[1]):
        if s < a.pixel_threshold:
            continue
        if any(abs(i - u) < 5 for u in used):
            continue
        used.append(i); cand.append((i, s))
        if len(cand) >= a.top_n:
            break

    rows = []
    for i, s in cand:
        if i - 1 < 0:
            continue
        r = sift_pair(frames[i - 1], frames[i])
        r.update(idx=i, frame=frames[i].name, pixel_score=s)
        r["decision"] = classify(r)
        rows.append(r)

    cuts = [r["idx"] for r in rows if r["decision"] == "cut"]
    out = {"frames_dir": a.frames_dir, "frames": len(frames), "pixel_threshold": a.pixel_threshold,
           "rule": "①matches<8&score≥.30 ②matches≤40&inl≤8 ③ratio≥.60&res≤.80 ④<8&score<.15 ⑤其余",
           "cuts": cuts, "rows": rows}
    Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"ok": True, "frames": len(frames), "candidates": len(rows), "cuts": cuts},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
