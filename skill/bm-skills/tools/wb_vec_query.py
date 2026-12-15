"""白模拆帧第一步 · 向量查询（只读）：API 模式使用服务端排序和 --image。host 模式用本地向量缓存以文搜帧、以帧搜帧，agent 先查这里再决定要不要看图。

    --text "三角钢琴"           以文搜帧（可重复多次，每个文本单独出结果；文本向量直调嵌入服务）
    --frame 120                  以帧搜帧（和第 120 帧最像的帧）；--skip-adjacent K 排除 |i-120|≤K 的相邻帧
    --shot S02                   只在某镜头内查（可重复）
    --keyframes-only             只返回关键帧
    --top 10                     返回条数
    --json                       输出 JSON（给 agent 解析）
用法：<venv313>\\Scripts\\python.exe -I wb_vec_query.py --text "仰视天花板" --top 5 [--config video.json]
输出每条：frame / label / shot / score（余弦）/ is_keyframe / keyframe（所属关键帧）/ file（帧包 JPEG 路径）
缓存无效时退出码 3，并提示先运行 wb_vec_cache.py build。分数只用于排序和分流，不作测量依据。
"""
import argparse, json, sys
from pathlib import Path

import numpy as np

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import wb_kb_ingest as ing   # noqa: E402
import wb_vec_cache as cache  # noqa: E402


def rank(V, rows, q, a, exclude=None):
    s = V @ q
    mask = np.ones(len(rows), dtype=bool)
    if a.shot:
        mask &= np.array([r["shot"] in a.shot for r in rows])
    if a.keyframes_only:
        mask &= np.array([bool(r["is_keyframe"]) for r in rows])
    if exclude is not None:
        mask &= ~exclude
    idx = [int(i) for i in np.argsort(-s) if mask[i]][:a.top]
    return [{"frame": rows[i]["frame"], "label": rows[i]["label"], "shot": rows[i]["shot"],
             "score": round(float(s[i]), 4), "is_keyframe": rows[i]["is_keyframe"], "keyframe": rows[i]["keyframe"],
             "file": rows[i]["file"]} for i in idx]


def main():
    ap = argparse.ArgumentParser(description="白模全帧向量查询（本地缓存）")
    ap.add_argument("--text", action="append", default=[])
    ap.add_argument("--frame", type=int)
    ap.add_argument("--image", help="API image search using a JPEG or PNG")
    ap.add_argument("--skip-adjacent", type=int, default=0)
    ap.add_argument("--shot", action="append")
    ap.add_argument("--keyframes-only", action="store_true")
    ap.add_argument("--top", type=int, default=10)
    ap.add_argument("--json", action="store_true")
    ing.add_args(ap)
    a = ap.parse_args()
    ing.setup(a)
    if ing.remote is not None:
        if not a.text and a.frame is None and not a.image:
            ap.error('choose --text, --image or --frame')
        return ing.remote.search(a)
    if a.image:
        ap.error('--image requires API mode')
    if not a.text and a.frame is None:
        ap.error("至少给一个 --text 或 --frame")
    try:
        meta, V, rows = cache.load(check_files=False)
    except cache.CacheInvalid as e:
        print(f"✗ 本地向量缓存无效：{e}\n  先运行：wb_vec_cache.py build" + (f" --config {a.config}" if a.config else ""),
              file=sys.stderr)
        sys.exit(3)

    results = []
    if a.frame is not None:
        if not 0 <= a.frame < len(V):
            ap.error(f"--frame 超出 0..{len(V) - 1}")
        ex = np.abs(np.arange(len(V)) - a.frame) <= a.skip_adjacent
        results.append({"query": {"frame": a.frame, "skip_adjacent": a.skip_adjacent}, "hits": rank(V, rows, V[a.frame], a, ex)})
    if a.text:
        tok = ing.emb_token()
        for t in a.text:
            results.append({"query": {"text": t}, "hits": rank(V, rows, ing.embed_text(t, tok), a)})

    if a.json:
        print(json.dumps({"video": meta["video"], "kb_id": meta["kb_id"], "results": results}, ensure_ascii=False, indent=1))
        return
    for r in results:
        print(f"== {r['query']}")
        for h in r["hits"]:
            kf = "★关键帧" if h["is_keyframe"] else f"→关键帧 f{h['keyframe']}"
            print(f"  f{h['frame']:>4} {h['shot']} {h['score']:.4f} {kf:<12} {h['label']}  {h['file']}")


if __name__ == "__main__":
    ing.cli(main)
