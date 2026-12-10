# -*- coding: utf-8 -*-
"""wb_silhouette.py — 逐帧差异指标（D 类，确定性）

用途：把"人眼逐帧找差异"变成"指标指路"。
输入：原片帧目录 + 白模渲染帧目录（同帧号、同分辨率）
输出：diff.jsonl（每帧一条）+ summary.json + report.md

指标（不依赖渲染器、不需要模型）
- edge_med_px / edge_p95_px：白模帧边缘点到原片边缘的距离（px，越小越像）
- changed_ratio：|ΔLuma| > threshold 的像素占比
- diff_bbox：变化区域的最大连通块 bbox（原生像素，供 issues.md 直接引用）
- iou（可选）：给了 --source-mask-dir / --render-mask-dir 时计算前景 IoU

判据（默认阈值，可按镜头覆盖）
- aligned：edge_med ≤ 2 px 且 changed_ratio ≤ 2%
- needs_repair：edge_med > 6 px 或 changed_ratio > 10%
- 其余：review（z 区间）
"""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path
import numpy as np
import cv2


def load_gray(p: Path) -> np.ndarray:
    img = cv2.imdecode(np.fromfile(p, dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
    if img is None:
        raise FileNotFoundError(p)
    return img


def edge_distance(src_edges: np.ndarray, ren_edges: np.ndarray) -> tuple[float, float]:
    if src_edges.sum() == 0 or ren_edges.sum() == 0:
        return float("nan"), float("nan")
    # 原片边缘的"到最近边缘"距离场
    dt = cv2.distanceTransform((src_edges == 0).astype(np.uint8), cv2.DIST_L2, 3)
    vals = dt[ren_edges > 0]
    return float(np.median(vals)), float(np.percentile(vals, 95))


def largest_diff_bbox(diff: np.ndarray) -> list[int] | None:
    n, lab, stats, _ = cv2.connectedComponentsWithStats(diff.astype(np.uint8), 8)
    if n <= 1:
        return None
    areas = [(stats[i, cv2.CC_STAT_AREA], i) for i in range(1, n)]
    area, i = max(areas)
    if area < 64:
        return None
    x, y, w, h = stats[i, cv2.CC_STAT_LEFT], stats[i, cv2.CC_STAT_TOP], stats[i, cv2.CC_STAT_WIDTH], stats[i, cv2.CC_STAT_HEIGHT]
    return [int(x), int(y), int(w), int(h)]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source-dir", required=True)
    ap.add_argument("--render-dir", required=True)
    ap.add_argument("--template", default="f%06d.png")
    ap.add_argument("--luma-threshold", type=int, default=12)
    ap.add_argument("--edge-med-aligned", type=float, default=2.0)
    ap.add_argument("--edge-med-repair", type=float, default=6.0)
    ap.add_argument("--changed-repair", type=float, default=0.10)
    ap.add_argument("--source-mask-dir", default="")
    ap.add_argument("--render-mask-dir", default="")
    ap.add_argument("--out", required=True, help="diff.jsonl 路径")
    ap.add_argument("--report", default="")
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args(argv)

    sdir, rdir = Path(args.source_dir), Path(args.render_dir)
    sfiles = sorted(sdir.glob("*"))
    rows, n_ok = [], 0
    for i, sp in enumerate(sfiles):
        if args.limit and i >= args.limit:
            break
        # 依据原片文件名的数字定位同帧渲染
        digits = "".join(ch for ch in sp.stem if ch.isdigit())
        if not digits:
            continue
        idx = int(digits)
        rp = rdir / (args.template % idx)
        if not rp.exists():
            rows.append({"frame": idx, "status": "missing_render", "source": str(sp), "render": str(rp)})
            continue
        sg, rg = load_gray(sp), load_gray(rp)
        if sg.shape != rg.shape:
            rg = cv2.resize(rg, (sg.shape[1], sg.shape[0]), interpolation=cv2.INTER_AREA)
            resized = True
        else:
            resized = False
        se = cv2.Canny(sg, 60, 160)
        re_ = cv2.Canny(rg, 60, 160)
        med, p95 = edge_distance(se, re_)
        d = cv2.absdiff(sg, rg)
        changed = float((d > args.luma_threshold).mean())
        bbox = largest_diff_bbox(d > args.luma_threshold)
        rec = {"frame": idx, "source": str(sp), "render": str(rp), "resized_render": resized,
               "edge_med_px": None if np.isnan(med) else round(med, 3),
               "edge_p95_px": None if np.isnan(p95) else round(p95, 3),
               "changed_ratio": round(changed, 5), "diff_bbox": bbox,
               "luma_threshold": args.luma_threshold}
        # 可选 IoU
        if args.source_mask_dir and args.render_mask_dir:
            smp = Path(args.source_mask_dir) / (args.template % idx)
            rmp = Path(args.render_mask_dir) / (args.template % idx)
            if smp.exists() and rmp.exists():
                sm = cv2.imdecode(np.fromfile(smp, dtype=np.uint8), 0) > 127
                rm = cv2.imdecode(np.fromfile(rmp, dtype=np.uint8), 0) > 127
                inter = np.logical_and(sm, rm).sum(); union = np.logical_or(sm, rm).sum()
                rec["fg_iou"] = round(float(inter / union), 4) if union else None
        if rec["edge_med_px"] is None:
            rec["status"] = "unknown"
        elif rec["edge_med_px"] <= args.edge_med_aligned and rec["changed_ratio"] <= 0.02:
            rec["status"] = "aligned"; n_ok += 1
        elif rec["edge_med_px"] > args.edge_med_repair or rec["changed_ratio"] > args.changed_repair:
            rec["status"] = "needs_repair"
        else:
            rec["status"] = "review"
        rows.append(rec)

    out = Path(args.out); out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    counts = {}
    for r in rows:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    summary = {"frames_seen": len(rows), "counts": counts,
               "coverage_denominator": len(sfiles),
               "thresholds": {"edge_med_aligned": args.edge_med_aligned,
                              "edge_med_repair": args.edge_med_repair,
                              "changed_repair": args.changed_repair}}
    (out.parent / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))
    if args.report:
        lines = ["# wb_silhouette report", "", f"- 帧数: {len(rows)} / 分母 {len(sfiles)}",
                 f"- 状态分布: {counts}", ""]
        bad = [r for r in rows if r["status"] in ("needs_repair",)]
        lines.append("## 需返修帧（含 bbox，可直接抄进 issues.md）")
        for r in bad[:40]:
            lines.append(f"- f{r['frame']} bbox={r['diff_bbox']} edge_med={r['edge_med_px']} changed={r['changed_ratio']}")
        Path(args.report).write_text("\n".join(lines) + "\n", encoding="utf-8")
        print("report:", args.report)
    return 0 if counts.get("missing_render", 0) == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
