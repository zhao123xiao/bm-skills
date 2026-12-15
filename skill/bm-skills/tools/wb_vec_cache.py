"""白模拆帧第一步 · 本地向量缓存：把知识库里的全帧 image_vector 落成本地文件，供 agent/工具直接查，少读图、少查库。

缓存是本地权威副本（只放本地文件，不写任何 Redis）：
    <out_root>\\<视频名>\\vec-cache\\
      vectors.f32.npy      N×D float32，已归一化，第 i 行 = 第 i 帧（同帧复用的帧拷贝源帧向量）
      vector-index.jsonl   每帧一行：frame/label/shot/sha256/bytes/knowledge_id/same_as/is_keyframe/keyframe/keyframe_dist/file
      cache-meta.json      视频/知识库/帧数/切点/维度/嵌入模型/image_prompt/vectors_sha256/frames_sha256/关键帧/时间

子命令：
    build          从知识库读全帧向量 → 核对帧包 SHA 与库内 metadata.sha256 → 写缓存（原子替换）
    verify         全量核对：缓存文件哈希、帧包 SHA、缓存向量 vs 库内向量（全部 ≥0.9999）、首/中/尾直调嵌入抽检
    refresh-index  关键帧回写后刷新 vector-index.jsonl / cache-meta.json 的关键帧字段（不动向量）
    info           打印缓存概况
用法：<venv313>\\Scripts\\python.exe -I wb_vec_cache.py build [--config video.json] [--env wb-env.json]
其他工具用 get_vectors() 读向量：缓存有效就用缓存，无效就回落到知识库（并提示重建）。
退出码：0 通过 / 1 出错 / 2 配置或帧包不符 / 3 缓存无效或核对不通过
"""
import argparse, hashlib, json, os, sys
from datetime import datetime
from pathlib import Path

import numpy as np

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import wb_kb_ingest as ing  # noqa: E402

CACHE_VERSION = 1
CHUNK_TYPE = "image_vector"


class CacheInvalid(RuntimeError):
    pass


def cache_dir():
    return ing.out_dir() / "vec-cache"


def _atomic_write(path, data: bytes):
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "wb") as fh:
        fh.write(data)
    os.replace(tmp, path)


def _sha_bytes(b):
    return hashlib.sha256(b).hexdigest()


def _frames_digest(rows):
    return _sha_bytes("".join(f"{r['frame']}:{r['sha256']}\n" for r in rows).encode())


def same_as_map():
    """从 frames.jsonl（入库输出）读同帧复用关系 {frame: 源帧}。"""
    if ing.remote is not None:
        return ing.remote.aliases
    p = ing.out_dir() / "frames.jsonl"
    m = {}
    if p.is_file():
        for line in p.read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                if r.get("same_as") is not None:
                    m[int(r["frame"])] = int(r["same_as"])
    return m


def load_kb_vectors():
    """从 WeKnora 数据库读全帧 image_vector。返回 (kb, V[N×D], info{frame: {knowledge_id, sha256, label}})。"""
    if ing.remote is not None:
        exported = ing.remote.export()
        ing.EMBED_MODEL_ID = ing.ENV["embed_model_id"]
        return exported
    kb = ing.kb_id_by_name()
    rows = ing.db_rows(
        "SELECT k.metadata::jsonb->>'frame', k.id, coalesce(k.metadata::jsonb->>'sha256',''), "
        "coalesce(k.metadata::jsonb->>'ref_label',''), e.embedding::text FROM public.chunks c "
        "JOIN public.knowledges k ON k.id=c.knowledge_id JOIN public.embeddings e ON e.chunk_id::text=c.id::text "
        f"WHERE c.knowledge_base_id='{kb}' AND c.chunk_type='{CHUNK_TYPE}' AND c.deleted_at IS NULL "
        "AND k.deleted_at IS NULL AND k.parse_status='completed';")
    vec, info = {}, {}
    for fr, kid, sha, label, txt in rows:
        if not fr.isdigit():
            continue
        f = int(fr)
        if f in vec:
            raise SystemExit(f"帧 {f} 有多条 {CHUNK_TYPE}，先处理重复")
        v = np.array(json.loads(txt), dtype=np.float32)
        if v.shape[0] != ing.EMBED_DIM:
            raise SystemExit(f"帧 {f} 向量维度 {v.shape[0]} ≠ {ing.EMBED_DIM}")
        vec[f] = v / np.linalg.norm(v)
        info[f] = {"knowledge_id": kid, "sha256": sha, "label": label}
    sa = same_as_map()
    for f, src in sa.items():
        if f not in vec and src in vec:
            vec[f] = vec[src]
    missing = [f for f in range(ing.TOTAL_FRAMES) if f not in vec]
    if missing:
        raise SystemExit(f"缺少图像向量的帧：{missing[:20]}{' …' if len(missing) > 20 else ''}")
    return kb, np.stack([vec[f] for f in range(ing.TOTAL_FRAMES)]), info


def kb_keyframes(kb):
    """库内 custom_metadata.role=keyframe 的帧号（关键帧的权威来源）。"""
    if ing.remote is not None:
        live, _, info = load_kb_vectors()
        if live != kb:
            raise ing.Fault("keyframe_kb_mismatch")
        return sorted(f for f,row in info.items() if row["is_keyframe"])
    rows = ing.db_rows(
        "SELECT metadata::jsonb->>'frame', 'x' FROM public.knowledges "
        f"WHERE knowledge_base_id='{kb}' AND deleted_at IS NULL AND custom_metadata::jsonb->>'role'='keyframe';")
    return sorted(int(r[0]) for r in rows if r[0].isdigit())


def keyframe_assign(V, keyframes):
    """镜头内把每帧分给最近的关键帧 → {frame: (keyframe, dist)}；镜头无关键帧则为 (None, None)。"""
    out = {}
    for sid, s, e in ing.shot_bounds(len(V)):
        ks = [k for k in keyframes if s <= k < e]
        if not ks:
            for f in range(s, e):
                out[f] = (None, None)
            continue
        d = 1.0 - V[s:e] @ V[ks].T
        n = d.argmin(1)
        for j in range(e - s):
            out[s + j] = (ks[n[j]], round(float(d[j, n[j]]), 4))
    return out


def _index_rows(base_rows, V, keyframes):
    asg = keyframe_assign(V, keyframes)
    ks = set(keyframes)
    out = []
    for r in base_rows:
        k, dist = asg[r["frame"]]
        out.append({**{x: r[x] for x in ("frame", "label", "shot", "sha256", "bytes", "knowledge_id", "same_as", "file")},
                    "is_keyframe": r["frame"] in ks, "keyframe": k, "keyframe_dist": dist})
    return out


def _write_index(rows, meta):
    d = cache_dir()
    _atomic_write(d / "vector-index.jsonl",
                  ("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)).encode("utf-8"))
    _atomic_write(d / "cache-meta.json", json.dumps(meta, ensure_ascii=False, indent=1).encode("utf-8"))


def build():
    files = ing.frame_files()
    if [ing.frame_index(p) for p in files] != list(range(ing.TOTAL_FRAMES)):
        print(f"✗ 帧包帧数/帧号与配置不符（实际 {len(files)} 帧，配置 {ing.TOTAL_FRAMES}）", file=sys.stderr); sys.exit(2)
    kb, V, info = load_kb_vectors()
    sa = same_as_map()
    base, bad = [], []
    for p in files:
        f = ing.frame_index(p)
        sha = ing.sha256_file(p)
        src = sa.get(f)
        kinfo = info.get(f) or {}
        if kinfo and kinfo["sha256"] and kinfo["sha256"] != sha:
            bad.append(f)
        base.append({"frame": f, "label": ing.label_of(f), "shot": ing.shot_of(f), "sha256": sha,
                     "bytes": p.stat().st_size, "knowledge_id": kinfo.get("knowledge_id"), "same_as": src, "file": str(p)})
    if bad:
        print(f"✗ 帧包与知识库 metadata.sha256 不一致的帧：{bad[:20]}（帧包被改过？先重新入库）", file=sys.stderr); sys.exit(2)
    keyframes = (sorted(f for f,row in info.items() if row["is_keyframe"])
                 if ing.remote is not None else kb_keyframes(kb))
    d = cache_dir()
    d.mkdir(parents=True, exist_ok=True)
    import io
    buf = io.BytesIO()
    np.save(buf, V.astype(np.float32))
    raw = buf.getvalue()
    _atomic_write(d / "vectors.f32.npy", raw)
    now = datetime.now().isoformat(timespec="seconds")
    meta = {"cache_version": CACHE_VERSION, "video": ing.VIDEO_NAME, "kb_id": kb, "total_frames": ing.TOTAL_FRAMES,
            "cuts": ing.CUTS, "label_prefix": ing.LABEL_PREFIX, "dim": int(V.shape[1]), "chunk_type": CHUNK_TYPE,
            "embed_model_id": ing.EMBED_MODEL_ID, "embed_model_name": ing.EMBED_MODEL_NAME,
            "image_prompt": ing.IMAGE_PROMPT, "vectors_sha256": _sha_bytes(raw), "frames_sha256": _frames_digest(base),
            "keyframes": keyframes, "keyframes_source": "weknora custom_metadata.role=keyframe",
            "built_at": now, "refreshed_at": now, "built_by": "wb_vec_cache build"}
    if ing.remote is not None:
        meta.update(origin=ing.BASE, mode="api", label_model=ing.STUB_NAME)
    _write_index(_index_rows(base, V, keyframes), meta)
    print(f"✓ 缓存已建：{ing.TOTAL_FRAMES} 帧 × {V.shape[1]} 维，关键帧 {len(keyframes)} 个，"
          f"同帧复用 {len(sa)} 帧 → {d}")
    return 0


def load(check_files=True):
    """读缓存并做快速核对（不重算全部 SHA）。任何不符抛 CacheInvalid。返回 (meta, V, rows)。"""
    d = cache_dir()
    try:
        meta = json.loads((d / "cache-meta.json").read_text(encoding="utf-8"))
        raw = (d / "vectors.f32.npy").read_bytes()
        rows = [json.loads(l) for l in (d / "vector-index.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    except FileNotFoundError as e:
        raise CacheInvalid(f"缓存文件缺失：{e.filename}")
    expect = {"cache_version": CACHE_VERSION, "video": ing.VIDEO_NAME, "total_frames": ing.TOTAL_FRAMES,
              "cuts": ing.CUTS, "dim": ing.EMBED_DIM, "chunk_type": CHUNK_TYPE, "embed_model_id": ing.EMBED_MODEL_ID,
              "image_prompt": ing.IMAGE_PROMPT}
    if ing.remote is not None:
        kb = ing.remote.kb()
        expect.update(origin=ing.BASE, mode="api", label_model=ing.STUB_NAME, label_prefix=ing.LABEL_PREFIX,
                      kb_id=kb["id"], embed_model_id=kb["embedding_model_id"])
    for k, v in expect.items():
        if meta.get(k) != v:
            raise CacheInvalid(f"cache-meta.{k}={meta.get(k)!r} 与当前配置 {v!r} 不符")
    if _sha_bytes(raw) != meta.get("vectors_sha256"):
        raise CacheInvalid("vectors.f32.npy 哈希与 cache-meta 不符")
    import io
    V = np.load(io.BytesIO(raw))
    if V.shape != (ing.TOTAL_FRAMES, ing.EMBED_DIM) or V.dtype != np.float32 or not np.isfinite(V).all():
        raise CacheInvalid(f"向量形状 {V.shape} 不符")
    if [r["frame"] for r in rows] != list(range(ing.TOTAL_FRAMES)):
        raise CacheInvalid("vector-index.jsonl 帧号不是 0..N-1")
    if _frames_digest(rows) != meta.get("frames_sha256"):
        raise CacheInvalid("vector-index.jsonl 的帧 SHA 摘要与 cache-meta 不符")
    if ing.remote is not None:
        from wb_kb_ingest_api import frame_meta
        for r, (m, path, size) in zip(rows, frame_meta(ing.remote.video, ing.ENV)):
            if (Path(r['file']).resolve()!=path or r['sha256']!=m['sha256'] or r['bytes']!=size
                    or r['label']!=m['ref_label'] or r['shot']!=m['shot']
                    or check_files and (not path.is_file() or ing.sha256_file(path)!=m['sha256'])):
                raise CacheInvalid('cache and local manifest differ')
    if check_files:
        for r in rows:
            p = Path(r["file"])
            if not p.is_file() or p.stat().st_size != r["bytes"]:
                raise CacheInvalid(f"帧文件缺失或大小变化：{p}")
    return meta, V, rows


def get_vectors(prefer_cache=True, quiet=False):
    """返回 (kb, V, source)。source ∈ {"cache", "kb"}。"""
    if prefer_cache:
        try:
            meta, V, _ = load()
            return meta["kb_id"], V, "cache"
        except CacheInvalid as e:
            if not quiet:
                print(f"· 本地向量缓存不可用（{e}），改从知识库读取；建议运行 wb_vec_cache.py build", file=sys.stderr)
    kb, V, _ = load_kb_vectors()
    return kb, V, "kb"


def verify():
    try:
        meta, V, rows = load()
    except CacheInvalid as e:
        print(f"✗ 缓存无效：{e}", file=sys.stderr); return 3
    problems = []
    for r in rows:
        if ing.sha256_file(r["file"]) != r["sha256"]:
            problems.append(f"帧 {r['frame']} 帧包 SHA 变化")
    kb, Vk, info = load_kb_vectors()
    if kb != meta["kb_id"]:
        problems.append(f"知识库 id 变化 {meta['kb_id']} → {kb}")
    cos = np.sum(V * Vk, axis=1)
    low = [int(i) for i in np.where(cos < 0.9999)[0]]
    if low:
        problems.append(f"缓存向量与库内向量不一致的帧：{low[:20]}")
    for f, k in info.items():
        if k["sha256"] and k["sha256"] != rows[f]["sha256"]:
            problems.append(f"帧 {f} 与库内 metadata.sha256 不符")
    if ing.remote is not None:
        kfs = sorted(f for f,row in info.items() if row['is_keyframe'])
        if not np.array_equal(V,Vk) or any(r['knowledge_id']!=info.get(r['frame'],{}).get('knowledge_id')
                or r['same_as']!=ing.remote.aliases.get(r['frame']) for r in rows):
            problems.append('API vector or document mapping changed')
        if _index_rows(rows,V,kfs) != rows:
            problems.append('keyframe coverage index drift')
    else:
        kfs = kb_keyframes(kb)
    if kfs != meta.get("keyframes"):
        problems.append(f"关键帧与库内不一致（缓存 {len(meta.get('keyframes') or [])} / 库内 {len(kfs)}）→ 运行 refresh-index")
    etok = ing.emb_token() if ing.remote is None else None
    N = len(V)
    spot = []
    for f in (sorted({0, N // 2, N - 1}) if ing.remote is None else []):
        c = float(V[f] @ ing.embed_direct(rows[f]["file"], etok))
        spot.append({"frame": f, "cos": round(c, 6)})
        if c < 0.9999:
            problems.append(f"帧 {f} 直调嵌入余弦 {c:.6f} < 0.9999")
    if ing.remote is not None:
        spot = "API 使用主机逐帧回执哈希核验"
    print(f"缓存 vs 库内：最小余弦 {float(cos.min()):.6f}；直调抽检 {spot}；关键帧 {len(kfs)} 个")
    if problems:
        print("✗ 核对不通过：\n  " + "\n  ".join(problems), file=sys.stderr); return 3
    print(f"✓ 缓存核对通过：{N} 帧 × {V.shape[1]} 维 → {cache_dir()}")
    return 0


def refresh_index(quiet=False):
    """关键帧回写后刷新索引的关键帧字段。返回 0 成功 / 3 缓存无效。"""
    try:
        meta, V, rows = load()
    except CacheInvalid as e:
        if not quiet:
            print(f"✗ 缓存无效，无法刷新（{e}）；先运行 build", file=sys.stderr)
        return 3
    kfs = kb_keyframes(meta["kb_id"])
    meta["keyframes"] = kfs
    meta["refreshed_at"] = datetime.now().isoformat(timespec="seconds")
    _write_index(_index_rows(rows, V, kfs), meta)
    if not quiet:
        print(f"✓ 索引已刷新：关键帧 {len(kfs)} 个 {kfs}")
    return 0


def info():
    try:
        meta, V, rows = load(check_files=False)
    except CacheInvalid as e:
        print(f"✗ 缓存无效：{e}", file=sys.stderr); return 3
    if ing.remote is not None and kb_keyframes(meta["kb_id"]) != meta["keyframes"]:
        raise ing.Fault("cache_out_of_date_refresh_index")
    by_shot = {}
    for r in rows:
        s = by_shot.setdefault(r["shot"], {"frames": 0, "keyframes": 0, "max_dist": 0.0})
        s["frames"] += 1
        s["keyframes"] += int(r["is_keyframe"])
        if r["keyframe_dist"] is not None:
            s["max_dist"] = max(s["max_dist"], r["keyframe_dist"])
    print(json.dumps({k: meta[k] for k in ("video", "kb_id", "total_frames", "cuts", "dim", "embed_model_name",
                                           "built_at", "refreshed_at")}, ensure_ascii=False, indent=1))
    print(f"关键帧 {len(meta['keyframes'])} 个：{meta['keyframes']}")
    for s, v in by_shot.items():
        print(f"  {s}：{v['frames']} 帧，关键帧 {v['keyframes']}，最远帧到关键帧 {v['max_dist']:.4f}")
    print(f"目录：{cache_dir()}")
    return 0


def main():
    ap = argparse.ArgumentParser(description="白模全帧本地向量缓存")
    ap.add_argument("cmd", choices=["build", "verify", "refresh-index", "info"])
    ing.add_args(ap)
    a = ap.parse_args()
    ing.setup(a)
    rc = {"build": build, "verify": verify, "refresh-index": refresh_index, "info": info}[a.cmd]()
    sys.exit(rc or 0)


if __name__ == "__main__":
    ing.cli(main)
