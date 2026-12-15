"""白模拆帧第一步 · 关键帧候选（只读）：读全帧向量（优先本地缓存），按镜头算候选帧，并出联系表供 agent 判定。

视频配置沿用 wb_kb_ingest.py 文件头 5 项，或 --config <video.json>；本机环境见 wb_env.py。
不改知识库；最终关键帧由 agent 看联系表确认后，写 keyframes_selected.json，再用 wb_keyframe_commit.py 回写。

候选规则（每个镜头内）：
  shot_start / shot_end  镜头首尾帧
  medoid                 与镜头内其他帧平均距离最小的帧（最能代表该镜头）
  change_peak            相邻帧向量距离的局部峰值（≥ 镜头内 p90 且 ≥ 3×中位数）之后那一帧：人物出入、遮挡变化、快速运镜
  coverage               k-center 补点：直到镜头内每一帧到最近候选的距离 ≤ tau
候选只是起点：快速横移/运动模糊段会让 coverage 补点过密，agent 按遮挡与机位变化取舍，其余标为过渡帧。

用法：<venv313>\\Scripts\\python.exe -I wb_keyframe_candidates.py [--tau 0.06] [--peak-q 0.9] [--config video.json]
输出：<out_root>\\<视频名>\\keyframes\\candidates.json / overview.jpg（全帧缩略图，候选红框）/ shot_SXX.jpg（候选大图）
"""
import argparse, json, sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import wb_kb_ingest as ing   # noqa: E402
import wb_vec_cache as cache  # noqa: E402


def font(size):
    for p in ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/segoeui.ttf"):
        try:
            return ImageFont.truetype(p, size)
        except Exception:
            pass
    return ImageFont.load_default()


def load_vectors():
    """兼容旧接口：返回 (kb, V)；优先本地缓存。"""
    kb, V, _ = cache.get_vectors()
    return kb, V


def to_ranges(frames):
    out, start, prev = [], None, None
    for f in sorted(frames):
        if start is None:
            start = prev = f
        elif f == prev + 1:
            prev = f
        else:
            out.append([start, prev]); start = prev = f
    if start is not None:
        out.append([start, prev])
    return out


def pick(V, s, e, tau, peak_q):
    X = V[s:e]
    D = 1.0 - X @ X.T
    reasons = {}

    def add(i, r):
        reasons.setdefault(int(i), []).append(r)

    add(s, "shot_start")
    add(e - 1, "shot_end")
    add(s + int(np.argmin(D.sum(1))), "medoid")
    d = 1.0 - np.sum(X[1:] * X[:-1], axis=1)   # d[j]: 帧 s+j → s+j+1
    if len(d) >= 3:
        thr = max(float(np.quantile(d, peak_q)), float(np.median(d)) * 3)
        for j in range(1, len(d) - 1):
            if d[j] >= thr and d[j] >= d[j - 1] and d[j] >= d[j + 1]:
                add(s + j + 1, f"change_peak d={d[j]:.3f}")
    while True:
        cols = [i - s for i in sorted(reasons)]
        mind = D[:, cols].min(1)
        far = int(np.argmax(mind))
        if mind[far] <= tau:
            break
        add(s + far, f"coverage gap={mind[far]:.3f}")
    sel = sorted(reasons)
    cols = [i - s for i in sel]
    assign = np.array(sel)[np.argmin(D[:, cols], 1)]
    cover = {i: to_ranges([s + k for k in range(e - s) if assign[k] == i]) for i in sel}
    radius = float(D[:, cols].min(1).max())
    stats = {"adj_median": float(np.median(d)) if len(d) else 0.0,
             "adj_p95": float(np.quantile(d, 0.95)) if len(d) else 0.0,
             "adj_max": float(d.max()) if len(d) else 0.0}
    return sel, reasons, cover, radius, stats


def thumb(path, w):
    im = Image.open(path)
    im.draft("RGB", (w * 2, w))
    im = im.convert("RGB")
    return im.resize((w, round(im.height * w / im.width)), Image.BILINEAR)


def main():
    ap = argparse.ArgumentParser(description="白模关键帧候选（只读）")
    ap.add_argument("--tau", type=float, default=0.06)
    ap.add_argument("--peak-q", type=float, default=0.9)
    ap.add_argument("--no-sheets", action="store_true", help="不出联系表（只要 candidates.json）")
    ing.add_args(ap)
    a = ap.parse_args()
    ing.setup(a)

    kb, V, src = cache.get_vectors()
    N = len(V)
    print(f"视频={ing.VIDEO_NAME} kb={kb} 读入图像向量 {N} 帧 × {V.shape[1]} 维（来源：{src}）", flush=True)

    adj = 1.0 - np.sum(V[1:] * V[:-1], axis=1)
    top = np.argsort(-adj)[:6]
    print("全片相邻距离 Top6（切点复核）：" + ", ".join(f"{i}→{i + 1}:{adj[i]:.3f}" for i in top), flush=True)
    cut_ok = sorted(int(i) + 1 for i in np.argsort(-adj)[:len(ing.CUTS)]) == sorted(ing.CUTS)
    print(f"切点复核：向量最大 {len(ing.CUTS)} 处跳变{'与配置切点一致' if cut_ok else '与配置切点不一致（以 SIFT 为准，交 agent 复核）'}",
          flush=True)

    shots, all_cand = [], {}
    for sid, s, e in ing.shot_bounds(N):
        sel, reasons, cover, radius, stats = pick(V, s, e, a.tau, a.peak_q)
        cands = [{"frame": f, "label": ing.label_of(f, N), "reasons": reasons[f], "covers": cover[f]} for f in sel]
        shots.append({"shot": sid, "range": [s, e - 1], "frames": e - s, "coverage_radius": round(radius, 4),
                      **{k2: round(v, 4) for k2, v in stats.items()}, "candidates": cands})
        for c in cands:
            all_cand[c["frame"]] = (sid, c["reasons"])
        print(f"{sid} 帧 {s}–{e - 1}（{e - s} 帧）相邻距离 中位 {stats['adj_median']:.4f} / p95 {stats['adj_p95']:.4f} / "
              f"最大 {stats['adj_max']:.4f}；候选 {len(sel)} 个，覆盖半径 {radius:.4f}", flush=True)
        for c in cands:
            print(f"   f{c['frame']:>3}  {'; '.join(c['reasons'])}  覆盖 {c['covers']}", flush=True)

    out = ing.out_dir() / "keyframes"
    out.mkdir(parents=True, exist_ok=True)
    (out / "candidates.json").write_text(json.dumps(
        {"video": ing.VIDEO_NAME, "kb_id": kb, "total_frames": N, "cuts": ing.CUTS, "tau": a.tau,
         "peak_q": a.peak_q, "vector_source": src, "cut_check_ok": cut_ok,
         "top_adjacent": [{"from": int(i), "to": int(i + 1), "dist": round(float(adj[i]), 4)} for i in top],
         "shots": shots}, ensure_ascii=False, indent=1), encoding="utf-8")
    if a.no_sheets:
        print(f"输出 → {out / 'candidates.json'}", flush=True)
        return

    files = {ing.frame_index(p): p for p in ing.frame_files()}
    # 全帧总览：10 列，候选红框，切点帧左侧蓝条
    tw, cols, lab = 192, 10, 18
    th = thumb(files[0], tw).height
    rows = (N + cols - 1) // cols
    sheet = Image.new("RGB", (cols * tw, rows * (th + lab)), "white")
    dr, f12 = ImageDraw.Draw(sheet), font(13)
    for f in range(N):
        x, y = (f % cols) * tw, (f // cols) * (th + lab)
        sheet.paste(thumb(files[f], tw), (x, y + lab))
        txt = f"{f}" + (f" {all_cand[f][0]}*" if f in all_cand else "")
        dr.text((x + 3, y + 2), txt, fill="red" if f in all_cand else "black", font=f12)
        if f in all_cand:
            dr.rectangle([x + 1, y + lab + 1, x + tw - 2, y + lab + th - 2], outline="red", width=3)
        if f in ing.CUTS:
            dr.rectangle([x, y, x + 4, y + lab + th], fill="blue")
    sheet.save(out / "overview.jpg", quality=88)

    # 每镜候选大图：3 列
    bw, bcols, blab = 640, 3, 40
    for sh in shots:
        cs = sh["candidates"]
        bh = thumb(files[cs[0]["frame"]], bw).height
        r = (len(cs) + bcols - 1) // bcols
        img = Image.new("RGB", (bcols * bw, r * (bh + blab)), "white")
        d2, f18, f13 = ImageDraw.Draw(img), font(20), font(13)
        for i, c in enumerate(cs):
            x, y = (i % bcols) * bw, (i // bcols) * (bh + blab)
            img.paste(thumb(files[c["frame"]], bw), (x, y + blab))
            d2.text((x + 4, y + 1), f"f{c['frame']}  {sh['shot']}", fill="red", font=f18)
            d2.text((x + 4, y + 23), "; ".join(c["reasons"])[:90], fill="black", font=f13)
        img.save(out / f"shot_{sh['shot']}.jpg", quality=90)
    print(f"输出 → {out}", flush=True)


if __name__ == "__main__":
    ing.cli(main)
