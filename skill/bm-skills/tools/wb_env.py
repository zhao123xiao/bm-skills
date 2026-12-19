"""白模拆帧第一步（全帧向量 → 关键帧）的本机环境与视频配置。

API 模式使用 BM_WEKNORA_* 进程变量，见 references/weknora-api.md。
以下是 host 模式的两类配置。
  环境（每台机器一份）：WeKnora 地址/租户、嵌入服务、占位模型端口、数据库容器、输出根目录。
      查找顺序：--env <文件> → 环境变量 WB_ENV → ~/.bm-skills/wb-env.json → 本文件 DEFAULT_ENV。
      不认识的键直接拒绝（防止拼错键名后静默用默认值）。
  视频（每个视频一份）：video_name / total_frames / frame_pkg / cuts / label_prefix（可省）。
      每次运行都必须显式传入 --config <video.json>，不会从调用脚本读取样片配置。

令牌只存文件路径，从不进配置、不打印。模板见 templates/wb-env.example.json、templates/wb-video.example.json。
"""
import json
import os
from pathlib import Path

DEFAULT_ENV = {
    "weknora_base": "http://127.0.0.1:8080",
    "tenant_id": "REPLACE_WITH_TENANT_ID",
    "weknora_token_file": "~/.bm-skills/secrets/weknora-token",
    "embed_url": "http://127.0.0.1:3299/v1/embeddings",
    "embed_token_file": "~/.bm-skills/secrets/embedding-token",
    "embed_model_id": "REPLACE_WITH_ACTIVE_MODEL_ID",
    "embed_model_name": "REPLACE_WITH_ACTIVE_MODEL_NAME",
    "embed_dim": 0,
    "image_prompt": "Represent this image.",
    "stub_name": "whitebox-label-stub",
    "stub_port": 3301,
    "stub_base_url_from_app": "http://host.docker.internal:{port}/v1",
    "app_container": "REPLACE_WITH_APP_CONTAINER",
    "db_container": "REPLACE_WITH_DATABASE_CONTAINER",
    "db_name": "REPLACE_WITH_DATABASE_NAME",
    "out_root": "~/.bm-skills/kb_ingest",
    "upload_window": 24,
    "stall_timeout_s": 600,
}
_ALLOWED_EXTRA = {"_comment"}
VIDEO_KEYS = {"video_name", "total_frames", "frame_pkg", "cuts", "label_prefix", "max_keyframes_per_shot", "_comment"}


class ConfigError(ValueError):
    pass


def expand(p):
    return Path(os.path.expandvars(os.path.expanduser(str(p))))


def _read_json(path):
    p = expand(path)
    if not p.is_file():
        raise ConfigError(f"配置文件不存在：{p}")
    try:
        return json.loads(p.read_text(encoding="utf-8-sig")), p
    except json.JSONDecodeError as e:
        raise ConfigError(f"配置文件不是合法 JSON：{p}（{e}）")


def load_env(explicit=None, video=""):
    """返回 (env dict, 来源说明)。"""
    if api_mode():
        return api_env(video), "BM_WEKNORA_*"
    env = dict(DEFAULT_ENV)
    src = None
    if explicit:
        src = explicit
    elif os.environ.get("WB_ENV"):
        src = os.environ["WB_ENV"]
    elif (Path.home() / ".bm-skills" / "wb-env.json").is_file():
        src = Path.home() / ".bm-skills" / "wb-env.json"
    if src is None:
        raise ConfigError("host mode requires a machine-local environment JSON via --env, WB_ENV, or ~/.bm-skills/wb-env.json")
    data, p = _read_json(src)
    unknown = set(data) - set(DEFAULT_ENV) - _ALLOWED_EXTRA
    if unknown:
        raise ConfigError(f"环境配置有未知键 {sorted(unknown)}：{p}")
    for k, v in data.items():
        if k in DEFAULT_ENV and type(v) is not type(DEFAULT_ENV[k]):
            raise ConfigError(f"环境配置键 {k} 类型应为 {type(DEFAULT_ENV[k]).__name__}：{p}")
    env.update({k: v for k, v in data.items() if k in DEFAULT_ENV})
    for key in ("tenant_id", "weknora_token_file", "embed_token_file", "embed_model_id", "embed_model_name", "app_container", "db_container", "db_name"):
        value = env.get(key)
        if not isinstance(value, str) or not value.strip() or value.startswith(("REPLACE_", "UNVERIFIED")):
            raise ConfigError(f"主机环境配置必须填写当前机器的 {key}")
    if type(env.get("embed_dim")) is not int or env["embed_dim"] < 1:
        raise ConfigError("主机环境配置必须填写实际 image embedding 维数")
    return env, str(p)


def read_secret(path):
    """读本机令牌文件。调用方不得打印返回值。"""
    p = expand(path)
    if not p.is_file():
        raise ConfigError(f"令牌文件不存在：{p}")
    return p.read_text(encoding="utf-8").strip()


def default_prefix(video_name):
    """Build a project-specific label prefix from the configured video name."""
    parts = [s for s in video_name.split("-") if s]
    seg = parts[1] if len(parts) > 1 else (parts[0] if parts else "")
    return seg + "白膜参考"


def check_video(cfg, where="视频配置"):
    unknown = set(cfg) - VIDEO_KEYS
    if unknown:
        raise ConfigError(f"{where} 有未知键 {sorted(unknown)}")
    for k in ("video_name", "total_frames", "frame_pkg", "cuts"):
        if k not in cfg:
            raise ConfigError(f"{where} 缺少 {k}")
    n = cfg["total_frames"]
    if not isinstance(cfg["video_name"], str) or not cfg["video_name"].strip():
        raise ConfigError(f"{where}：video_name 必须是非空字符串")
    if not isinstance(n, int) or isinstance(n, bool) or n <= 0:
        raise ConfigError(f"{where}：total_frames 必须是正整数")
    cuts = cfg["cuts"]
    if not isinstance(cuts, list) or not all(isinstance(c, int) and not isinstance(c, bool) for c in cuts):
        raise ConfigError(f"{where}：cuts 必须是整数列表")
    if cuts != sorted(set(cuts)) or any(not 0 < c < n for c in cuts):
        raise ConfigError(f"{where}：cuts 必须严格递增且在 1..total_frames-1 之内")
    out = {"video_name": cfg["video_name"], "total_frames": n, "frame_pkg": str(cfg["frame_pkg"]),
           "cuts": list(cuts), "label_prefix": cfg.get("label_prefix") or default_prefix(cfg["video_name"])}
    if not isinstance(out["label_prefix"], str):
        raise ConfigError(f"{where}：label_prefix 必须是字符串")
    limit = cfg.get("max_keyframes_per_shot")
    if limit is not None and (type(limit) is not int or not 1 <= limit <= n):
        raise ConfigError(f"{where}：max_keyframes_per_shot 必须是 1..total_frames 的整数或 null")
    out["max_keyframes_per_shot"] = limit
    return out


def load_video(path):
    data, p = _read_json(path)
    return check_video(data, str(p)), str(p)


def add_args(ap):
    ap.add_argument("--config", required=True,
                    help="必填的视频配置 JSON（video_name/total_frames/frame_pkg/cuts/label_prefix）")
    ap.add_argument("--env", help="本机环境 JSON；不传则按 WB_ENV → ~/.bm-skills/wb-env.json → 默认值")
    return ap


def api_mode():
    """Legacy workstations keep WB_ENV. Partial API configuration never falls back."""
    configured = any(k.startswith('BM_WEKNORA_') for k in os.environ)
    mode = os.environ.get('BM_WEKNORA_MODE', 'api' if configured else 'host')
    if mode not in ('api', 'host'):
        raise ConfigError('invalid BM_WEKNORA_MODE')
    return mode == 'api'


def label_model(project, prefix='whitebox-label-stub', override=''):
    import hashlib, re
    slug = re.sub('[^a-zA-Z0-9]+', '-', project).lower().strip('-')[:32] or 'project'
    model = override or f'{prefix}-{slug}-{hashlib.sha256(project.encode()).hexdigest()[:8]}'
    if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9._-]{0,119}', model):
        raise ConfigError('invalid BM_WEKNORA_LABEL_MODEL_NAME or PREFIX')
    return model


def api_env(video=''):
    """Public configuration only. The key never becomes part of the returned dict."""
    import re
    from urllib.parse import urlsplit
    from frame_write.common import DIMS, MODEL, PROMPT

    def get(k, default=''):
        return os.environ.get('BM_WEKNORA_' + k, default)

    def number(k, default, maximum):
        s = get(k, str(default))
        if not re.fullmatch(r'[0-9]{1,18}', s) or not 1 <= int(s) <= maximum:
            raise ConfigError('invalid BM_WEKNORA_' + k)
        return int(s)

    def endpoint(value, name, label=False):
        try:
            u = urlsplit(value)
            local = u.hostname in ('127.0.0.1', 'localhost', '::1')
            ok = u.scheme == 'https' or (u.scheme == 'http' and (local or label))
            if (ok and u.hostname and u.port != 0 and u.username is None and not u.query and not u.fragment
                    and re.fullmatch(r'[\x21-\x7e]+', value) and '\\' not in value
                    and re.fullmatch(r'(/[a-zA-Z0-9._-]+)*/?', u.path) and '..' not in u.path):
                return value.rstrip('/')
        except ValueError:
            pass
        raise ConfigError('invalid BM_WEKNORA_' + name)

    missing = [k for k in ('BASE_URL', 'API_KEY') if not get(k)]
    if missing:
        raise ConfigError('missing ' + ', '.join('BM_WEKNORA_' + k for k in missing))
    if not re.fullmatch(r'[\x21-\x7e]{1,8192}', get('API_KEY')):
        raise ConfigError('invalid BM_WEKNORA_API_KEY')
    base = endpoint(get('BASE_URL'), 'BASE_URL')
    compat = endpoint(get('VECTOR_BASE_URL', base + '/api/bm-skills/v1'), 'VECTOR_BASE_URL')
    if urlsplit(base)[:2] != urlsplit(compat)[:2]:
        raise ConfigError('BM_WEKNORA_VECTOR_BASE_URL must share the API origin')
    if get('KB_AUTO_CREATE', '1') not in ('0', '1'):
        raise ConfigError('invalid BM_WEKNORA_KB_AUTO_CREATE')
    for k in ('EMBED_MODEL_ID', 'VLM_MODEL_ID', 'CHANNEL'):
        if get(k) and not re.fullmatch(r'[a-zA-Z0-9_.-]{1,128}', get(k)):
            raise ConfigError('invalid BM_WEKNORA_' + k)
    if get('EXPECTED_IMAGE_PROMPT', PROMPT) != PROMPT or get('EXPECTED_EMBED_DIM', str(DIMS)) != str(DIMS):
        raise ConfigError('FV-08 requires 2048 and Represent this image.')
    if video and (video in ('.', '..') or re.search(r'[<>:"/\\|?*\x00-\x1f]',video) or video.rstrip(' .') != video):
        raise ConfigError('unsafe video_name')
    project = get('PROJECT_NAME') or video
    return dict(mode='api', weknora_base=base, compat=compat, kb_id=get('KB_ID'), kb_name=get('KB_NAME'),
                tenant_id=number('EXPECTED_TENANT_ID', 0, 10**18) if get('EXPECTED_TENANT_ID') else None,
                auto_create=get('KB_AUTO_CREATE','1') == '1', embed_model_id=get('EMBED_MODEL_ID'),
                embed_model_name=MODEL, embed_dim=DIMS, image_prompt=PROMPT, vlm_id=get('VLM_MODEL_ID'),
                label_url=endpoint(get('LABEL_URL'), 'LABEL_URL', True) if get('LABEL_URL') else '',
                stub_name=label_model(project, get('LABEL_MODEL_PREFIX','whitebox-label-stub'), get('LABEL_MODEL_NAME')),
                channel=get('CHANNEL') or 'bm-skills-api', concurrency=number('CONCURRENCY',1,2),
                timeout=number('HTTP_TIMEOUT_S',60,600), upload_timeout=number('UPLOAD_TIMEOUT_S',300,1800),
                poll_timeout=number('POLL_TIMEOUT_S',900,86400), max_bytes=number('MAX_UPLOAD_MB',12,12)*1024**2,
                out_root=get('OUT_ROOT') or str(Path.home()/'.bm-skills'/'weknora'))
