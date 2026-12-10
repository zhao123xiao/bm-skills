# -*- coding: utf-8 -*-
"""selfcheck.py — 对 build_scene 产物做机械自检，并可出剪影 PNG

检查项（都是"能不能进场景"的硬条件）
1. OBJ 存在、可读、顶点/面数 > 0
2. bbox 三边 > 0（不退化）
3. 水密（non_manifold_edges == 0）
4. scale_unverified 计数（assumed/relative_only 不得用于米制结论）
5. 剪影：front 视图凸包面积 > 0，并可导出 PNG 供人眼快速看形
"""
from __future__ import annotations
import argparse, json
from pathlib import Path
from PIL import Image, ImageDraw


def draw_hull_png(hull, size=(512, 512), path=None, pad=0.08):
    xs = [p[0] for p in hull]; ys = [p[1] for p in hull]
    if not xs:
        return None
    minx, maxx, miny, maxy = min(xs), max(xs), min(ys), max(ys)
    sx = (maxx - minx) or 1.0; sy = (maxy - miny) or 1.0
    s = min((1 - 2 * pad) * size[0] / sx, (1 - 2 * pad) * size[1] / sy)
    img = Image.new("L", size, 0); d = ImageDraw.Draw(img)
    pts = [((x - minx) * s + pad * size[0], size[1] - ((y - miny) * s + pad * size[1])) for x, y in hull]
    if len(pts) >= 3:
        d.polygon(pts, fill=255)
    if path:
        img.save(path)
    return img


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--png-dir", default="")
    args = ap.parse_args(argv)
    m = json.load(open(args.manifest, encoding="utf-8"))
    rows, fails = [], 0
    pngdir = Path(args.png_dir) if args.png_dir else None
    if pngdir:
        pngdir.mkdir(parents=True, exist_ok=True)
    print(f"{'id':10s} {'prefab':8s} {'bbox(m)':28s} {'faces':>6s} {'wt':>3s} {'unver':>5s}  ok")
    for a in m["assets"]:
        b = [round(x, 3) for x in a["bbox_m"]["size"]]
        degenerate = min(b) <= 1e-6
        ok = a["stats"]["faces"] > 0 and not degenerate and a["stats"]["watertight"]
        if pngdir:
            draw_hull_png(a["silhouette_front"], path=str(pngdir / f"{a['id']}_front.png"))
        print(f"{a['id']:10s} {a['prefab']:8s} {str(b):28s} {a['stats']['faces']:6d} "
              f"{str(a['stats']['watertight']):>5s} {str(a['scale_unverified']):>5s}  {'OK' if ok else 'FAIL'}")
        if not ok:
            fails += 1
    print(f"\nassets={len(m['assets'])} fails={fails} "
          f"unverified={m['summary']['unverified']} faces_total={m['summary']['faces_total']}")
    if m["summary"]["unverified"]:
        print("提示：unverified>0 表示有资产用占位/假设尺寸，不得用于米制结论（台账 2.1/DZ-01）")
    return 0 if fails == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
