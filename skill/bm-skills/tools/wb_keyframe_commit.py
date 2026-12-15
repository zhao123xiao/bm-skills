"""白模拆帧第一步 · 关键帧回写：把 agent 选定的关键帧写回 WeKnora（custom_metadata），生成本地 keyframes.json，并刷新向量缓存索引。

输入：<out_root>\\<视频名>\\keyframes\\keyframes_selected.json（或 --selected 指定）
    {"video": 视频名, "selected_by": "...", "criteria": "...",
     "keyframes": [{"frame": 0, "shot": "S01", "reason": "..."}, ...],
     "transition_frames": {"S01": "6-8,13-16"},      # 可省；某镜头关键帧 > 8 个时必须给（或给 shot_notes）
     "shot_notes": {"S01": "快速横移 + 前景遮挡变化，需 12 帧"}}   # 可省
做法：
  1. 校验：视频名一致、帧号不重复且在范围内、镜头号与切点一致、每个镜头含首尾两帧、理由非空、
     单镜头 > 8 帧必须有 transition_frames 或 shot_notes 说明
  2. 用全帧向量（优先本地缓存）把镜头内每一帧分配给最近的关键帧 → 每个关键帧的覆盖范围
  3. PUT /api/v1/knowledge/:id 写 custom_metadata（只用标量值）：role=keyframe / 序号 / 镜头 / 理由 / 覆盖范围字符串 …
  4. 回读数据库核对 role=keyframe 集合与选定一致；输出 keyframes.json 与 frame_to_keyframe.json
  5. 本地向量缓存有效时执行 refresh-index（索引里的关键帧字段与库内一致）
只改 custom_metadata，不动图片、向量和 metadata。
用法：<venv313>\\Scripts\\python.exe -I wb_keyframe_commit.py [--dry-run] [--selected file.json] [--config video.json]
退出码：0 通过 / 1 出错 / 2 配置或选定清单不符 / 3 回读不一致
"""
import argparse, json, sys
from datetime import datetime
from pathlib import Path

import numpy as np

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

sys.path.insert(0, str(Path(__file__).resolve().parent))
import wb_kb_ingest as ing             # noqa: E402
import wb_keyframe_candidates as cand  # noqa: E402
import wb_vec_cache as cache           # noqa: E402

SOFT_MAX_PER_SHOT = 8


def fail(msg, code=2):
    print(f"✗ {msg}", file=sys.stderr)
    sys.exit(code)


def main():
    ap = argparse.ArgumentParser(description="白模关键帧回写 WeKnora")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--selected", help="选定清单 JSON；默认 <out>/keyframes/keyframes_selected.json")
    ing.add_args(ap)
    a = ap.parse_args()
    ing.setup(a)
    out = ing.out_dir() / "keyframes"
    sel_path = Path(a.selected) if a.selected else out / "keyframes_selected.json"
    if not sel_path.is_file():
        fail(f"找不到选定清单：{sel_path}")
    sel = json.loads(sel_path.read_text(encoding="utf-8"))
    if sel.get("video") != ing.VIDEO_NAME:
        fail("选定清单的视频名与配置不符")
    for k in ("selected_by", "criteria", "keyframes"):
        if not sel.get(k):
            fail(f"选定清单缺少 {k}")
    kb, V, src = cache.get_vectors()
    N = len(V)
    print(f"向量来源：{src}；{N} 帧 × {V.shape[1]} 维")
    kfs = sorted(sel["keyframes"], key=lambda k: k["frame"])
    frames = [k["frame"] for k in kfs]
    if len(set(frames)) != len(frames):
        fail("关键帧有重复帧号")
    for k in kfs:
        if not isinstance(k.get("frame"), int) or not 0 <= k["frame"] < N or ing.shot_of(k["frame"]) != k.get("shot"):
            fail(f"帧 {k.get('frame')} 越界或镜头号不符（应为 {ing.shot_of(k['frame']) if isinstance(k.get('frame'), int) else '?'}）")
        if not str(k.get("reason") or "").strip():
            fail(f"帧 {k['frame']} 缺少选择理由")
    notes = {**(sel.get("transition_frames") or {}), **(sel.get("shot_notes") or {})}

    frame_to_kf, shots = {}, []
    for sid, s, e in ing.shot_bounds(N):
        ks = [k for k in kfs if s <= k["frame"] < e]
        if not ks or ks[0]["frame"] != s or ks[-1]["frame"] != e - 1:
            fail(f"{sid} 缺少首帧 {s} 或尾帧 {e - 1}")
        if len(ks) > SOFT_MAX_PER_SHOT and not notes.get(sid):
            fail(f"{sid} 有 {len(ks)} 个关键帧（> {SOFT_MAX_PER_SHOT}），需在 transition_frames 或 shot_notes 里说明")
        K = np.stack([V[k["frame"]] for k in ks])
        d = 1.0 - V[s:e] @ K.T
        nearest = d.argmin(1)
        for j in range(e - s):
            frame_to_kf[s + j] = {"keyframe": ks[nearest[j]]["frame"], "dist": round(float(d[j, nearest[j]]), 4)}
        for n, k in enumerate(ks):
            k["covers"] = cand.to_ranges([s + j for j in range(e - s) if nearest[j] == n])
            k["covers_count"] = int((nearest == n).sum())
            k["label"] = ing.label_of(k["frame"], N)
        shots.append({"shot": sid, "range": [s, e - 1], "keyframes": [k["frame"] for k in ks],
                      "max_dist_to_keyframe": round(float(d.min(1).max()), 4),
                      "transition_frames": (sel.get("transition_frames") or {}).get(sid)})
        print(f"{sid} 帧 {s}–{e - 1}：关键帧 {[k['frame'] for k in ks]}，镜头内最远帧到关键帧距离 {shots[-1]['max_dist_to_keyframe']}")

    if ing.remote is not None:
        live, current, info = cache.load_kb_vectors()
        if live != kb or not np.array_equal(current, V):
            fail('API KB or vectors changed, rebuild cache before committing', 3)
        ids = {f: row['knowledge_id'] for f, row in info.items()}
        if set(frames) - ids.keys():
            fail('cannot commit alias frames without their own documents')
        if any(row['is_keyframe'] and f not in frames for f, row in info.items()):
            fail('existing keyframes would be left behind, resolve before writing', 3)
    else:
        ids = {int(fr): kid for kid, fr in ing.db_rows(
            "SELECT id, metadata::jsonb->>'frame' FROM public.knowledges "
            f"WHERE knowledge_base_id='{kb}' AND deleted_at IS NULL AND parse_status='completed';") if fr.isdigit()}
    now = datetime.now().isoformat(timespec="seconds")
    tok = ing.wk_token() if ing.remote is None else None
    for idx, k in enumerate(kfs):
        cm = {"role": "keyframe", "keyframe_index": idx, "shot": k["shot"], "frame": k["frame"], "label": k["label"],
              "reason": k["reason"],
              # WeKnora 的 custom_metadata 只接受标量值 → 覆盖范围写成 "0-4,7-8" 这样的字符串
              "covers": ",".join(f"{r[0]}-{r[1]}" if r[0] != r[1] else str(r[0]) for r in k["covers"]),
              "covers_count": k["covers_count"],
              "selected_by": sel["selected_by"], "criteria": sel["criteria"],
              "method": f"wb_keyframe_candidates(vl{V.shape[1]}, tau=0.06) + agent visual review", "selected_at": now}
        if ing.remote is not None and sel["selected_by"] == "synthetic-smoke":
            cm["method"] = "synthetic boundary fixture"
        kid = ids.get(k["frame"])
        if not kid:
            fail(f"帧 {k['frame']} 在知识库中找不到文档（同帧复用的帧不能单独做关键帧，改选其源帧）")
        k["knowledge_id"] = kid
        if a.dry_run:
            continue
        if ing.remote is not None:
            ing.remote.client.update_custom_metadata(kb,kid,cm)
            continue
        st, j = ing.api("PUT", f"/api/v1/knowledge/{kid}", tok, body={"custom_metadata": cm})
        print(f"  写入 f{k['frame']:>3} {k['shot']} → {st}")
        if st not in (200, 201):
            fail(f"写入失败 f{k['frame']}: {json.dumps(j, ensure_ascii=False)[:300]}", 1)

    out.mkdir(parents=True, exist_ok=True)
    (out / "keyframes.json").write_text(json.dumps(
        {"video": ing.VIDEO_NAME, "kb_id": kb, "total_frames": N, "cuts": ing.CUTS, "selected_at": now,
         "selected_by": sel["selected_by"], "criteria": sel["criteria"], "vector_source": src,
         "transition_frames": sel.get("transition_frames") or {}, "shots": shots, "keyframes": kfs},
        ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "frame_to_keyframe.json").write_text(json.dumps(frame_to_kf, ensure_ascii=False), encoding="utf-8")
    if a.dry_run:
        print(f"DRY-RUN：未写入知识库；本地输出 → {out}"); return

    got = cache.kb_keyframes(kb)
    ok = got == frames
    print(f"回读：知识库中 role=keyframe 共 {len(got)} 条；{'与选定一致' if ok else '与选定不一致！'}")
    rc = cache.refresh_index(quiet=True)
    print("向量缓存索引：" + ("已刷新" if rc == 0 else "缓存无效未刷新（运行 wb_vec_cache.py build）"))
    print(f"输出 → {out / 'keyframes.json'}，{out / 'frame_to_keyframe.json'}")
    sys.exit(0 if ok else 3)


if __name__ == "__main__":
    ing.cli(main)
