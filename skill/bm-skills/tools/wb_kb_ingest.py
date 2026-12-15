"""白模拆帧第一步 · 全帧入库（固定流程）：每个视频一个 WeKnora 知识库，全帧原图 + 图像向量，描述固定为占位名。

API 模式要求 --config 和 BM_WEKNORA_*。先用 --first-only 核验首帧，--verify-only 只读恢复。
以下为 host 模式。每个视频只改下面「视频配置」5 项（或用 --config <video.json>），然后直接运行：
    <venv313>\\Scripts\\python.exe -I <bm-skills>\\tools\\wb_kb_ingest.py [--config video.json] [--env wb-env.json]
可选参数：
    --dry-run      只检查（帧数/帧号/知识库/占位模型/已入库情况），不上传
    --verify-only  不上传，只做验收
本机环境（WeKnora 地址、嵌入服务、令牌文件路径、输出根目录…）见 wb_env.py / templates/wb-env.example.json。

流程：
  1. 校验帧包：实际帧数必须等于 total_frames，帧号必须是 0..N-1 连续，否则拒绝运行（退出码 2）
  2. 确认占位视觉模型 whitebox-label-stub 已在 WeKnora 登记（没有就登记）
  3. 按视频名找知识库（没有就新建：VL-2B 2048 维，图像向量开，wiki/图谱关）
  4. 已入库且 SHA/名字一致的帧跳过；视频内完全相同的帧记为「同第 N 帧」不重复上传；同帧号不同内容记冲突，不自动删除
  5. 本进程内启动占位服务（127.0.0.1:<stub_port>，不调用任何 LLM），滑动窗口上传原图，等解析完成，结束自动停服务
  6. 验收：每帧都有 embed_dim 维 image_vector 且描述=占位名；编号连续不缺；占位服务无「缺标记」请求；
     抽 3 帧比对库内向量与直调向量服务（带 image_prompt）余弦 ≥ 0.9999
  7. 输出报告到 <out_root>\\<视频名>\\
下一步：wb_vec_cache.py build（本地向量缓存）→ wb_keyframe_candidates.py → agent 判定 → wb_keyframe_commit.py

令牌只从本机文件读取，从不打印。退出码：0 全部通过 / 1 出错 / 2 配置或帧包不符 / 3 验收不完整
"""
# ============================ 视频配置（每个视频改这里，或用 --config） ============================
VIDEO_NAME = "白膜-海上钢琴师-ET尹希乐-11"            # 知识库名 = 视频名
TOTAL_FRAMES = 230                                     # 帧包实际帧数必须与此一致
FRAME_PKG = r"D:\3D-test\test-step1-20261201\pkg"     # 帧包目录（含 frames\all-frames）
CUTS = [110, 190]                                      # 切点帧号（镜头首帧）→ 镜头号 S01/S02/S03…
LABEL_PREFIX = "海上钢琴师白膜参考"                     # 占位名 = 前缀 + 帧号（000 起，位数按总帧数）；可留空用默认
# ================================================================================================
_HEADER = {"video_name": VIDEO_NAME, "total_frames": TOTAL_FRAMES, "frame_pkg": FRAME_PKG,
           "cuts": list(CUTS), "label_prefix": LABEL_PREFIX}

import argparse, base64, hashlib, json, re, subprocess, sys, threading, time, urllib.error, urllib.request, uuid
from datetime import datetime
from http.server import ThreadingHTTPServer
from pathlib import Path

import numpy as np

# -I 模式会忽略 PYTHONIOENCODING；Windows 控制台默认 GBK 打不出 ✓ 等字符 → 强制 UTF-8
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import wb_env as wbenv        # noqa: E402  同目录：环境与视频配置
from frame_write.common import Fault
from frame_write.caption_gate import check_kb as check_caption_kb  # noqa: E402

remote = None
SEP = "\x1f"
UUID_RE = re.compile(r"^[0-9a-fA-F-]{36}$")

# 以下全局量由 configure() 设置
ENV = {}
CONFIG_SOURCE = ENV_SOURCE = None
BASE = TENANT = EMBED_URL = EMBED_MODEL_ID = EMBED_MODEL_NAME = IMAGE_PROMPT = STUB_NAME = None
EMBED_DIM = STUB_PORT = WINDOW = STALL_TIMEOUT_S = None
APP_CONTAINER = DB_CONTAINER = DB_NAME = None
OUT_ROOT = None


def configure(config=None, env=None):
    """按 环境(--env/WB_ENV/~/.bm-skills/wb-env.json/默认) + 视频(--config 或文件头) 设置全局量。"""
    global ENV, CONFIG_SOURCE, ENV_SOURCE, BASE, TENANT, EMBED_URL, EMBED_MODEL_ID, EMBED_MODEL_NAME, IMAGE_PROMPT
    global STUB_NAME, EMBED_DIM, STUB_PORT, WINDOW, STALL_TIMEOUT_S, APP_CONTAINER, DB_CONTAINER, DB_NAME, OUT_ROOT
    global VIDEO_NAME, TOTAL_FRAMES, FRAME_PKG, CUTS, LABEL_PREFIX
    global remote
    remote = None
    if wbenv.api_mode() and not config:
        raise wbenv.ConfigError("API mode requires --config video.json")
    if config:
        v, CONFIG_SOURCE = wbenv.load_video(config)
    else:
        v, CONFIG_SOURCE = wbenv.check_video(dict(_HEADER), "脚本文件头视频配置"), "script-header"
    e, ENV_SOURCE = wbenv.load_env(env, v['video_name'])
    ENV = e
    if e.get('mode') == 'api':
        from wb_kb_ingest_api import VideoAPI
        remote = VideoAPI(e, v)
        VIDEO_NAME, TOTAL_FRAMES, FRAME_PKG = v['video_name'], v['total_frames'], v['frame_pkg']
        CUTS, LABEL_PREFIX = list(v['cuts']), v['label_prefix']
        BASE, TENANT, EMBED_MODEL_ID = e['weknora_base'], e['tenant_id'], e['embed_model_id']
        EMBED_MODEL_NAME, EMBED_DIM, IMAGE_PROMPT = e['embed_model_name'], e['embed_dim'], e['image_prompt']
        OUT_ROOT = remote.out.parent
        return v
    BASE, TENANT = e["weknora_base"].rstrip("/"), str(e["tenant_id"])
    EMBED_URL, EMBED_MODEL_ID, EMBED_MODEL_NAME = e["embed_url"], e["embed_model_id"], e["embed_model_name"]
    EMBED_DIM, IMAGE_PROMPT = int(e["embed_dim"]), e["image_prompt"]
    STUB_NAME, STUB_PORT = e["stub_name"], int(e["stub_port"])
    WINDOW, STALL_TIMEOUT_S = int(e["upload_window"]), int(e["stall_timeout_s"])
    APP_CONTAINER, DB_CONTAINER, DB_NAME = e["app_container"], e["db_container"], e["db_name"]
    OUT_ROOT = wbenv.expand(e["out_root"])
    VIDEO_NAME, TOTAL_FRAMES, FRAME_PKG = v["video_name"], v["total_frames"], v["frame_pkg"]
    CUTS, LABEL_PREFIX = list(v["cuts"]), v["label_prefix"]
    return v


_IMPORT_ERROR = None
try:
    if not wbenv.api_mode():
        configure()
except wbenv.ConfigError as _e:  # 让调用脚本在 setup() 里统一报错退出 2
    _IMPORT_ERROR = _e


def add_args(ap):
    return wbenv.add_args(ap)


def setup(a):
    """各工具 main() 开头调用：按命令行的 --config/--env 重新配置；配置错误 → 退出码 2。"""
    try:
        return configure(getattr(a, "config", None), getattr(a, "env", None))
    except wbenv.ConfigError as e:
        print(f"✗ 配置错误：{e}", file=sys.stderr)
        sys.exit(2)


# ---------------------------------------------------------------- 共享小工具（其他 wb_* 工具复用）
def wk_token():
    return wbenv.read_secret(ENV["weknora_token_file"])


def emb_token():
    return wbenv.read_secret(ENV["embed_token_file"])


def label_width(n=None):
    n = TOTAL_FRAMES if n is None else n
    return max(2, len(str(n - 1)))


def label_of(frame, n=None):
    return f"{LABEL_PREFIX}{frame:0{label_width(n)}d}"


def frame_index(p):
    d = "".join(c for c in Path(p).stem if c.isdigit())
    return int(d) if d else -1


def shot_of(frame):
    return f"S{1 + sum(frame >= c for c in CUTS):02d}"


def shot_bounds(n=None):
    n = TOTAL_FRAMES if n is None else n
    b = [0] + sorted(CUTS) + [n]
    return [(f"S{i + 1:02d}", b[i], b[i + 1]) for i in range(len(b) - 1)]


def frame_files():
    pkg = Path(FRAME_PKG)
    return sorted((pkg / "frames" / "all-frames").glob("*.jp*g"), key=frame_index) \
        or sorted(pkg.rglob("all-frames/*.jp*g"), key=frame_index)


def out_dir():
    return OUT_ROOT / VIDEO_NAME


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def api(method, path, tok, body=None, form=None, timeout=180):
    headers = {"Authorization": "Bearer " + tok, "X-Tenant-ID": TENANT}
    data = None
    if form is not None:
        boundary = "----wb" + uuid.uuid4().hex
        parts = []
        for k, v in form.items():
            if isinstance(v, tuple):
                fn, raw, mime = v
                parts.append((f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"; filename="{fn}"\r\n'
                              f"Content-Type: {mime}\r\n\r\n").encode("utf-8") + raw + b"\r\n")
            else:
                parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n'.encode("utf-8")
                             + str(v).encode("utf-8") + b"\r\n")
        data = b"".join(parts) + f"--{boundary}--\r\n".encode()
        headers["Content-Type"] = f"multipart/form-data; boundary={boundary}"
    elif body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(BASE + path, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        txt = e.read().decode("utf-8", "replace")
        try:
            return e.code, json.loads(txt)
        except Exception:
            return e.code, {"raw": txt[:500]}
    except urllib.error.URLError as e:
        return 0, {"error": str(e.reason)}


_DB_USER = None


def db_rows(sql):
    if remote is not None:
        raise Fault("host_only_db")
    global _DB_USER
    if _DB_USER is None:
        env = subprocess.run(["docker", "inspect", APP_CONTAINER, "--format", "{{range .Config.Env}}{{println .}}{{end}}"],
                             capture_output=True, text=True, encoding="utf-8", check=True).stdout
        _DB_USER = next(l.split("=", 1)[1] for l in env.splitlines() if l.startswith("DB_USER="))
    r = subprocess.run(["docker", "exec", "-i", DB_CONTAINER, "psql", "-U", _DB_USER, "-d", DB_NAME,
                        "-q", "-A", "-t", "-F", SEP, "-v", "ON_ERROR_STOP=1"],
                       input="SET paradedb.planner_warnings = 'off';\n" + sql,
                       capture_output=True, text=True, encoding="utf-8")
    if r.returncode != 0:
        raise RuntimeError("psql failed: " + r.stderr[:300])
    return [l.split(SEP) for l in r.stdout.splitlines() if SEP in l]


def kb_id_by_name(name=None):
    """按视频名从数据库取知识库 id；必须恰好 1 个。"""
    if remote is not None:
        return remote.kb()["id"]
    n = (name or VIDEO_NAME).replace("'", "''")
    rows = db_rows(f"SELECT id, 'x' FROM public.knowledge_bases WHERE name='{n}' AND deleted_at IS NULL;")
    if len(rows) != 1:
        raise SystemExit(f"知识库「{name or VIDEO_NAME}」数量异常：{len(rows)}")
    kb = rows[0][0]
    if not UUID_RE.match(kb):
        raise RuntimeError("知识库 id 格式异常")
    return kb


def _post_embed(body, tok, timeout=300):
    req = urllib.request.Request(EMBED_URL, method="POST", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", "Authorization": "Bearer " + tok})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        v = np.array(json.loads(r.read())["data"][0]["embedding"], dtype=np.float32)
    return v / np.linalg.norm(v)


def embed_direct(path, tok):
    """直调嵌入服务取图像向量（原图 + image_prompt，与 WeKnora 入库一致）。"""
    raw = Path(path).read_bytes()
    content = [{"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(raw).decode()}},
               {"type": "text", "text": IMAGE_PROMPT}]
    return _post_embed({"model": EMBED_MODEL_NAME, "messages": [{"role": "user", "content": content}]}, tok)


def embed_text(text, tok):
    """直调嵌入服务取文本向量（与图像向量同一空间，用于以文搜帧）。"""
    return _post_embed({"model": EMBED_MODEL_NAME, "input": [text]}, tok, timeout=120)


# ---------------------------------------------------------------- 占位模型 / 服务 / 知识库
def pinned_stub_url():
    import wb_label_stub as stub
    url = ENV["stub_base_url_from_app"].format(port=STUB_PORT)
    # This tool runs on the WeKnora host. A remote/cloud caption endpoint is never an alternative.
    if STUB_NAME != stub.MODEL or url not in {f"http://{h}:{STUB_PORT}/v1" for h in ("host.docker.internal", "localhost", "127.0.0.1")}:
        raise SystemExit("FV-03: 未核实的本机占位模型/端点，拒绝写帧")
    return url


def find_stub_model(tok):
    expected = pinned_stub_url()
    st, j = api("GET", "/api/v1/models", tok)
    if st != 200:
        raise SystemExit(f"FV-03: 无法核对已登记模型，HTTP {st}")
    models = j.get("data") or []
    if isinstance(models, dict):
        models = models.get("items") or models.get("models") or []
    matches = [m for m in models if m.get("name") == STUB_NAME and m.get("type") in ("VLLM", "VLM")]
    if not matches:
        return None
    if len(matches) != 1 or not matches[0].get("id"):
        raise SystemExit("FV-03: 占位模型注册不唯一，拒绝写帧")
    m = matches[0]
    if ((m.get("parameters") or {}).get("base_url") or "").rstrip("/") != expected:
        raise SystemExit("FV-03: 占位模型名称匹配但端点未核实，拒绝写帧")
    return m["id"]


def register_stub_model(tok):
    expected = pinned_stub_url()
    body = {"name": STUB_NAME, "display_name": STUB_NAME, "type": "VLLM", "source": "remote",
            "description": "白模全帧入库用的本地占位视觉模型：不调用 LLM，回显 <<WB_LABEL:...>>（tools/wb_label_stub.py）",
            "parameters": {"base_url": expected, "api_key": "local-stub",
                           "provider": "generic", "interface_type": "openai", "supports_vision": True}}
    st, j = api("POST", "/api/v1/models", tok, body=body)
    if st not in (200, 201) or not (j.get("data") or {}).get("id"):
        raise RuntimeError(f"登记占位模型失败 status={st}")
    return j["data"]["id"]


def stub_health():
    with urllib.request.urlopen(f"http://127.0.0.1:{STUB_PORT}/health", timeout=3) as r:
        return json.loads(r.read())


def start_stub(allowed_labels):
    """返回 (server 或 None, 启动时的统计)。端口已有本服务在跑就直接复用。"""
    import wb_label_stub as stub
    try:
        h = stub_health()
        if h.get("model") != STUB_NAME or h.get("marker_policy") != "reject_invalid":
            raise SystemExit(f"端口 {STUB_PORT} 被其他服务占用，停止")
        return None, h
    except OSError:
        pass
    srv = ThreadingHTTPServer(("127.0.0.1", STUB_PORT), stub.H)
    srv.allowed_labels = frozenset(allowed_labels)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    time.sleep(0.3)
    return srv, stub_health()


def find_kb(tok):
    st, j = api("GET", "/api/v1/knowledge-bases", tok)
    for kb in (j.get("data") or []):
        if kb.get("name") == VIDEO_NAME:
            return kb.get("id")
    return None


def create_kb(tok, stub_id):
    body = {
        "name": VIDEO_NAME, "type": "document", "embedding_model_id": EMBED_MODEL_ID,
        "description": f"白模视频《{VIDEO_NAME}》：全帧原图 + 图像向量（描述为占位名，仅供定位）。精确数值以本地 JSON 为准。",
        "chunking_config": {"chunk_size": 1000, "chunk_overlap": 100, "separators": None},
        "image_processing_config": {"model_id": stub_id, "image_pipeline": "default", "image_vector_enabled": True,
                                    "image_pipeline_params": {"default.ocr_enabled": False, "default.caption_enabled": True}},
        "vlm_config": {"enabled": True, "model_id": stub_id, "description_language": "Chinese"},
        "indexing_strategy": {"vector_enabled": True, "keyword_enabled": True, "wiki_enabled": False, "graph_enabled": False},
        "wiki_config": {"auto_generate": False},
        "extract_config": {"enabled": False},
    }
    st, j = api("POST", "/api/v1/knowledge-bases", tok, body=body)
    if st not in (200, 201) or not (j.get("data") or {}).get("id"):
        raise RuntimeError(f"新建知识库失败 status={st}")
    return j["data"]["id"]


def existing_docs(kb):
    rows = db_rows(
        "SELECT id, parse_status, coalesce(metadata::jsonb->>'frame',''), coalesce(metadata::jsonb->>'sha256',''), "
        f"coalesce(metadata::jsonb->>'ref_label',''), coalesce(metadata::jsonb->>'shot','') FROM public.knowledges "
        f"WHERE knowledge_base_id='{kb}' AND deleted_at IS NULL AND parse_status NOT IN ('failed','deleting');")
    out = {}
    for kid, ps, fr, sha, label, shot in rows:
        if fr.isdigit():
            out.setdefault(int(fr), []).append({"id": kid, "parse_status": ps, "sha256": sha, "label": label, "shot": shot})
    return out


def frames_with_vector(kb):
    """已有 embed_dim 维 image_vector 的帧号集合（parse_status=completed 不代表有向量，见问题清单 #7/#12）。"""
    rows = db_rows(
        "SELECT DISTINCT k.metadata::jsonb->>'frame', 'x' FROM public.chunks c "
        "JOIN public.knowledges k ON k.id=c.knowledge_id JOIN public.embeddings e ON e.chunk_id::text=c.id::text "
        f"WHERE c.knowledge_base_id='{kb}' AND c.chunk_type='image_vector' AND c.deleted_at IS NULL "
        f"AND k.deleted_at IS NULL AND k.parse_status='completed' AND e.dimension={int(EMBED_DIM)};")
    return {int(r[0]) for r in rows if r[0].isdigit()}


def delete_docs(tok, kids, timeout_s=180):
    """删除本流程自己写入的残缺文档，并等它们离开有效集合（进入 deleting 或 deleted_at 非空）。返回失败列表。"""
    bad = []
    for kid in kids:
        if not UUID_RE.match(kid):
            bad.append((kid, "bad id")); continue
        st, j = api("DELETE", f"/api/v1/knowledge/{kid}", tok)
        if st not in (200, 201, 202, 204):
            bad.append((kid, f"status={st} {json.dumps(j, ensure_ascii=False)[:200]}"))
    failed_ids = {b[0] for b in bad}
    left = [k for k in kids if k not in failed_ids]
    t0 = time.time()
    while left and time.time() - t0 < timeout_s:
        lst = ",".join(f"'{k}'" for k in left)
        alive = {r[0] for r in db_rows(f"SELECT id, 'x' FROM public.knowledges WHERE id IN ({lst}) "
                                       "AND deleted_at IS NULL AND parse_status <> 'deleting';")}
        left = [k for k in left if k in alive]
        if left:
            time.sleep(2)
    bad += [(k, "still active after delete") for k in left]
    return bad


def upload_round(tok, kb, stub_id, todo):
    """起占位服务 → 上传 → 停服务；返回本轮占位服务统计。"""
    srv, h0 = start_stub({f["label"] for f in todo})
    try:
        run_uploads(tok, kb, stub_id, todo)
    finally:
        h1 = stub_health()
        stats = {k: h1[k] - h0[k] for k in ("requests", "labeled", "unlabeled")}
        if srv:
            srv.shutdown(); srv.server_close()
    return stats


# ---------------------------------------------------------------- 上传 / 解析
def upload(tok, kb, f, stub_id):
    raw = Path(f["file"]).read_bytes()
    label = f["label"]
    meta = {"video": VIDEO_NAME, "frame": str(f["frame"]), "shot": f["shot"], "total_frames": str(TOTAL_FRAMES),
            "sha256": f["sha256"], "role": "all-frame", "ref_label": label, "source_file": Path(f["file"]).name,
            "pipeline": "wb_kb_ingest"}
    pc = {"enable_multimodel": True, "image_pipeline": "default",
          "image_pipeline_params": {"default.ocr_enabled": False, "default.caption_enabled": True},
          "image_vector_enabled": True, "summary_enabled": False, "graph_enabled": False,
          "question_generation_config": {"enabled": False},
          "vlm_config": {"enabled": True, "model_id": stub_id, "description_language": "Chinese",
                         "custom_instructions": "忽略图片内容，只输出这一行文字：" + label + " <<WB_LABEL:" + label + ">>"}}
    suffix = Path(f["file"]).suffix
    form = {"file": (f"f{f['frame']:06d}{suffix}", raw, "image/jpeg"),
            "fileName": f"{f['shot']}/f{f['frame']:06d}{suffix}",
            "metadata": json.dumps(meta, ensure_ascii=False),
            "process_config": json.dumps(pc, ensure_ascii=False),
            "channel": "whitebox-pipeline", "enable_multimodel": "true"}
    st, j = api("POST", f"/api/v1/knowledge-bases/{kb}/knowledge/file", tok, form=form, timeout=300)
    d = j.get("data") if isinstance(j.get("data"), dict) else {}
    return st, d.get("id"), (None if st in (200, 201) else json.dumps(j, ensure_ascii=False)[:300])


def run_uploads(tok, kb, stub_id, todo):
    pending, i, done = {}, 0, 0
    last_progress = last_print = time.time()
    while i < len(todo) or pending:
        while i < len(todo) and len(pending) < WINDOW:
            f = todo[i]; i += 1
            st, kid, err = upload(tok, kb, f, stub_id)
            f["upload_status"] = st
            if st in (200, 201) and kid:
                f["knowledge_id"] = kid
                pending[kid] = f
            elif st == 409:
                f["result"], f["knowledge_id"], f["error"] = "duplicate_file", kid, err
            else:
                f["result"], f["error"] = "upload_failed", err
        time.sleep(2)
        for kid in list(pending):
            st, j = api("GET", f"/api/v1/knowledge/{kid}", tok)
            d = j.get("data") or {}
            if d.get("parse_status") in ("completed", "failed"):
                f = pending.pop(kid)
                f["result"], f["error"] = d["parse_status"], d.get("error_message") or None
                done += 1
                last_progress = time.time()
        if time.time() - last_print >= 15:
            print(f"  进度 {done}/{len(todo)} 完成，{len(pending)} 解析中，{len(todo) - i} 待上传", flush=True)
            last_print = time.time()
        if pending and time.time() - last_progress > STALL_TIMEOUT_S:
            for kid, f in pending.items():
                f["result"] = "timeout"
            print(f"  {STALL_TIMEOUT_S}s 无进展，{len(pending)} 帧判超时", flush=True)
            break


# ---------------------------------------------------------------- 验收
def verify(kb, frames):
    rows = db_rows(
        "SELECT k.metadata::jsonb->>'frame', c.content, e.dimension FROM public.chunks c "
        "JOIN public.knowledges k ON k.id=c.knowledge_id JOIN public.embeddings e ON e.chunk_id::text=c.id::text "
        f"WHERE c.knowledge_base_id='{kb}' AND c.chunk_type='image_vector' AND c.deleted_at IS NULL "
        "AND k.deleted_at IS NULL AND k.parse_status NOT IN ('failed','deleting');")
    vec = {}
    for fr, content, dim in rows:
        if fr.isdigit():
            vec.setdefault(int(fr), []).append((content.strip(), int(dim)))
    by = {f["frame"]: f for f in frames}
    for f in frames:
        src = f["same_as"] if f["same_as"] is not None else f["frame"]
        hits = vec.get(src, [])
        f["vector_ok"] = any(d == EMBED_DIM and c == by[src]["label"] for c, d in hits)
        f["vector_rows"] = len(hits)
    bad = [f["frame"] for f in frames if not f["vector_ok"]]
    multi = [fr for fr, h in vec.items() if len(h) > 1]

    # 一致性：首/中/尾 3 帧（均为独立帧且向量 OK）
    cand = [f for f in frames if f["same_as"] is None and f["vector_ok"]]
    picks = sorted({cand[0]["frame"], cand[len(cand) // 2]["frame"], cand[-1]["frame"]}) if cand else []
    consistency = []
    if picks:
        lst = ",".join(f"'{p}'" for p in picks)
        srows = db_rows(
            "SELECT k.metadata::jsonb->>'frame', e.embedding::text FROM public.chunks c "
            "JOIN public.knowledges k ON k.id=c.knowledge_id JOIN public.embeddings e ON e.chunk_id::text=c.id::text "
            f"WHERE c.knowledge_base_id='{kb}' AND c.chunk_type='image_vector' AND c.deleted_at IS NULL "
            f"AND k.deleted_at IS NULL AND k.metadata::jsonb->>'frame' IN ({lst});")
        etok = emb_token()
        for fr, txt in srows:
            s = np.array(json.loads(txt), dtype=np.float32); s /= np.linalg.norm(s)
            cos = float(s @ embed_direct(by[int(fr)]["file"], etok))
            consistency.append({"frame": int(fr), "cos": round(cos, 6), "ok": cos >= 0.9999})
    return {"frames_with_vector": len(frames) - len(bad), "missing_or_wrong": bad, "multiple_docs_frames": multi,
            "consistency": consistency, "consistency_ok": bool(consistency) and all(c["ok"] for c in consistency)}


# ---------------------------------------------------------------- 主流程
def main():
    ap = argparse.ArgumentParser(description="白模拆帧第一步：全帧原图 + 图像向量入库（每个视频一个知识库）")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--verify-only", action="store_true")
    ap.add_argument("--first-only", action="store_true", help="API: verify just the first original JPEG")
    add_args(ap)
    a = ap.parse_args()
    setup(a)
    if remote is not None:
        if a.dry_run and a.verify_only:
            ap.error('choose --dry-run or --verify-only')
        return remote.ingest(a.dry_run, a.verify_only, a.first_only)
    if a.first_only:
        ap.error('--first-only requires API mode')
    t0 = time.time()
    print(f"视频={VIDEO_NAME} 总帧数(配置)={TOTAL_FRAMES} 切点={CUTS} 前缀={LABEL_PREFIX} "
          f"[视频配置 {CONFIG_SOURCE} / 环境 {ENV_SOURCE}]", flush=True)

    allf = frame_files()
    idx = [frame_index(p) for p in allf]
    if len(allf) != TOTAL_FRAMES:
        print(f"✗ 帧包实际 {len(allf)} 帧，与配置 total_frames={TOTAL_FRAMES} 不符，停止", file=sys.stderr); sys.exit(2)
    if idx != list(range(TOTAL_FRAMES)):
        print("✗ 帧号不是 0..N-1 连续，停止", file=sys.stderr); sys.exit(2)
    frames, first_by_sha = [], {}
    for p in allf:
        fr = frame_index(p)
        sha = sha256_file(p)
        frames.append({"frame": fr, "file": str(p), "sha256": sha, "shot": shot_of(fr),
                       "label": label_of(fr), "same_as": first_by_sha.get(sha)})
        first_by_sha.setdefault(sha, fr)
    print(f"✓ 帧包校验通过：{TOTAL_FRAMES} 帧，编号 {frames[0]['label']} … {frames[-1]['label']}，"
          f"视频内重复帧 {sum(f['same_as'] is not None for f in frames)}", flush=True)

    tok = wk_token()
    stub_id = find_stub_model(tok)
    if not stub_id:
        if a.verify_only:
            raise SystemExit("FV-03: 未登记占位模型，verify-only 不写入")
        if a.dry_run:
            print("· 占位模型未登记（正式运行时会登记）")
        else:
            stub_id = register_stub_model(tok)
            print(f"✓ 已登记占位模型 id={stub_id}")
    else:
        print(f"✓ 占位模型 id={stub_id}")
    kb = find_kb(tok)
    if not kb:
        if a.dry_run or a.verify_only:
            print("· 知识库不存在" + ("（正式运行时会新建）" if a.dry_run else "，无法验收"))
            sys.exit(0 if a.dry_run else 3)
        kb = create_kb(tok, stub_id)
        print(f"✓ 已新建知识库 id={kb}")
    else:
        print(f"✓ 知识库 id={kb}")
    if not UUID_RE.match(kb):
        raise RuntimeError("知识库 id 格式异常")

    st, detail = api("GET", "/api/v1/knowledge-bases/" + kb, tok)
    if st != 200:
        raise SystemExit(f"FV-03: 无法读取片库配置 (HTTP {st})；未执行写帧")
    check_caption_kb(detail.get("data") or {}, kb, VIDEO_NAME, int(TENANT), EMBED_MODEL_ID)

    existing = existing_docs(kb)
    has_vec = frames_with_vector(kb)
    for f in frames:
        docs = existing.get(f["frame"], [])
        same = [d for d in docs if d["sha256"] == f["sha256"] and d["label"] == f["label"]]
        if f["same_as"] is not None:
            f["plan"] = "same_as"
        elif same and f["frame"] in has_vec and all(d["shot"] == f["shot"] for d in same):
            f["plan"] = "exists"
            f["knowledge_id"] = same[0]["id"]
        elif same and len(same) == len(docs):
            # 本流程写入、内容一致但没有图像向量（WeKnora 图片任务失败仍标 completed）：先删后传
            f["plan"] = "repair"
            f["stale_ids"] = [d["id"] for d in same]
        elif docs:
            f["plan"] = "conflict"   # 同帧号已有不同 SHA/名字的文档：不自动删除，报告人工处理
        else:
            f["plan"] = "todo"
    count = {k: sum(f["plan"] == k for f in frames) for k in ("todo", "repair", "exists", "same_as", "conflict")}
    print(f"计划：待上传 {count['todo']} / 修复(缺向量) {count['repair']} / 已入库 {count['exists']} / "
          f"同帧复用 {count['same_as']} / 冲突 {count['conflict']}", flush=True)

    od = out_dir()
    od.mkdir(parents=True, exist_ok=True)
    if a.dry_run:
        (od / "ingest_plan.json").write_text(json.dumps({"kb_id": kb, "count": count, "frames": frames},
                                                        ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"DRY-RUN 结束 → {od / 'ingest_plan.json'}")
        return

    stub_stats = None
    todo = [f for f in frames if f["plan"] in ("todo", "repair")]
    t_up = time.time()

    def add_stats(s):
        nonlocal stub_stats
        stub_stats = s if stub_stats is None else {k: stub_stats[k] + s[k] for k in s}

    if todo and not a.verify_only:
        rep = [f for f in todo if f["plan"] == "repair"]
        if rep:
            bad = delete_docs(tok, [k for f in rep for k in f["stale_ids"]])
            if bad:
                raise RuntimeError(f"删除缺向量的残缺文档失败：{bad[:3]}")
            print(f"✓ 已删除 {len(rep)} 帧缺向量的残缺文档：{[f['frame'] for f in rep]}", flush=True)
        print(f"开始上传 {len(todo)} 帧", flush=True)
        add_stats(upload_round(tok, kb, stub_id, todo))
        print(f"✓ 上传/解析结束 {time.time() - t_up:.1f}s，占位服务统计 {stub_stats}", flush=True)

    print("验收中…", flush=True)
    v = verify(kb, frames)
    retry_log = []
    if not a.verify_only:
        for rnd in (1, 2):   # 图片任务偶发失败（问题清单 #7）：缺向量的独立帧删掉重传，最多 2 轮
            miss = [f for f in frames if not f["vector_ok"] and f["same_as"] is None and f["plan"] != "conflict"]
            if not miss:
                break
            cur = existing_docs(kb)
            ids = [d["id"] for f in miss for d in cur.get(f["frame"], []) if d["sha256"] == f["sha256"]]
            bad = delete_docs(tok, ids)
            entry = {"round": rnd, "frames": [f["frame"] for f in miss], "deleted": len(ids) - len(bad), "delete_failed": bad}
            retry_log.append(entry)
            print(f"· 自动重试第 {rnd} 轮：{entry['frames']}", flush=True)
            if bad:
                break
            for f in miss:
                f.pop("result", None); f.pop("knowledge_id", None)
            add_stats(upload_round(tok, kb, stub_id, miss))
            todo += [f for f in miss if f not in todo]
            v = verify(kb, frames)
    upload_s = round(time.time() - t_up, 1)
    failed = [f["frame"] for f in todo if f.get("result") not in ("completed",)] if not a.verify_only else []
    ok = (not v["missing_or_wrong"] and v["consistency_ok"] and count["conflict"] == 0 and not failed
          and (stub_stats is None or stub_stats["unlabeled"] == 0))
    report = {"video": VIDEO_NAME, "kb_id": kb, "stub_model_id": stub_id, "total_frames": TOTAL_FRAMES, "cuts": CUTS,
              "label_range": [frames[0]["label"], frames[-1]["label"]], "plan_count": count,
              "upload_failed_or_timeout": failed, "stub_stats": stub_stats, "upload_seconds": upload_s,
              "auto_retry": retry_log,
              "total_seconds": round(time.time() - t0, 1), "verify": v, "pass": ok,
              "config_source": CONFIG_SOURCE, "env_source": ENV_SOURCE,
              "embed_model": {"id": EMBED_MODEL_ID, "name": EMBED_MODEL_NAME, "dim": EMBED_DIM}, "image_prompt": IMAGE_PROMPT,
              "finished": datetime.now().isoformat(timespec="seconds")}
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    (od / f"ingest_report_{stamp}.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    with open(od / "frames.jsonl", "w", encoding="utf-8") as fh:
        for f in frames:
            fh.write(json.dumps({k: f.get(k) for k in ("frame", "label", "shot", "sha256", "same_as", "plan",
                                                       "knowledge_id", "result", "vector_ok")}, ensure_ascii=False) + "\n")
    md = [f"# 全帧入库报告 · {VIDEO_NAME}", "",
          f"- 知识库：`{kb}` 占位模型：`{stub_id}`",
          f"- 帧数：{TOTAL_FRAMES}（{frames[0]['label']} … {frames[-1]['label']}） 切点：{CUTS}",
          f"- 配置来源：视频 {CONFIG_SOURCE} / 环境 {ENV_SOURCE}；嵌入 {EMBED_MODEL_NAME} {EMBED_DIM} 维",
          f"- 计划：待上传 {count['todo']} / 已入库 {count['exists']} / 同帧复用 {count['same_as']} / 冲突 {count['conflict']}",
          f"- 上传失败或超时：{failed or '无'}",
          f"- 占位服务：{stub_stats or '本次未上传'}",
          f"- 有 {EMBED_DIM} 维图像向量：{v['frames_with_vector']}/{TOTAL_FRAMES} 缺失或名字不符：{v['missing_or_wrong'] or '无'}",
          f"- 一致性抽检：{v['consistency']}",
          f"- 耗时：上传+解析 {upload_s}s，总计 {report['total_seconds']}s",
          f"- 结论：{'通过' if ok else '未通过'}",
          "", "下一步：`wb_vec_cache.py build` 建本地向量缓存 → `wb_keyframe_candidates.py`"]
    (od / "ingest_report.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md[2:]))
    print(f"报告 → {od}")
    sys.exit(0 if ok else 3)


def cli(main):
    try:
        main()
    except (Fault, wbenv.ConfigError) as exc:
        print(f"STOP: {exc}", file=sys.stderr)
        sys.exit(3)
    except (ValueError, KeyError, TypeError, OSError, AttributeError) as exc:
        if remote is None:
            raise
        sys.exit("STOP: invalid input or API response (" + type(exc).__name__ + ")")


if __name__ == "__main__":
    cli(main)
