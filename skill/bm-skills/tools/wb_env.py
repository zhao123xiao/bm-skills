"""白模拆帧第一步（全帧向量 → 关键帧）的本机环境与视频配置。

两类配置分开：
  环境（每台机器一份）：WeKnora 地址/租户、嵌入服务、占位模型端口、数据库容器、输出根目录。
      查找顺序：--env <文件> → 环境变量 WB_ENV → ~/.bm-skills/wb-env.json → 本文件 DEFAULT_ENV。
      不认识的键直接拒绝（防止拼错键名后静默用默认值）。
  视频（每个视频一份）：video_name / total_frames / frame_pkg / cuts / label_prefix（可省）。
      用 --config <video.json> 传入；不传时由调用脚本使用其文件头的「视频配置」。

令牌只存文件路径，从不进配置、不打印。模板见 templates/wb-env.example.json、templates/wb-video.example.json。
"""
import json
import os
from pathlib import Path

DEFAULT_ENV = {
    "weknora_base": "http://127.0.0.1:8080",
    "tenant_id": "10001",
    "weknora_token_file": "~/.xiaoxiao/weknora-token",
    "embed_url": "http://127.0.0.1:3299/v1/embeddings",
    "embed_token_file": "%LOCALAPPDATA%/WeKnoraOpenVINO/embedding-token.txt",
    "embed_model_id": "56178918-ff34-4f50-a306-2e9639ea4783",
    "embed_model_name": "qwen3-vl-embedding-2b-int8",
    "embed_dim": 2048,
    "image_prompt": "Represent this image.",
    "stub_name": "whitebox-label-stub",
    "stub_port": 3301,
    "stub_base_url_from_app": "http://host.docker.internal:{port}/v1",
    "app_container": "weknora-app",
    "db_container": "xiaoxiao-paradedb",
    "db_name": "weknora",
    "out_root": r"D:\3D-test\out-comfy\kb_ingest",
    "upload_window": 24,
    "stall_timeout_s": 600,
}
_ALLOWED_EXTRA = {"_comment"}
VIDEO_KEYS = {"video_name", "total_frames", "frame_pkg", "cuts", "label_prefix", "_comment"}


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


def load_env(explicit=None):
    """返回 (env dict, 来源说明)。"""
    env = dict(DEFAULT_ENV)
    src = None
    if explicit:
        src = explicit
    elif os.environ.get("WB_ENV"):
        src = os.environ["WB_ENV"]
    elif (Path.home() / ".bm-skills" / "wb-env.json").is_file():
        src = Path.home() / ".bm-skills" / "wb-env.json"
    if src is None:
        return env, "defaults"
    data, p = _read_json(src)
    unknown = set(data) - set(DEFAULT_ENV) - _ALLOWED_EXTRA
    if unknown:
        raise ConfigError(f"环境配置有未知键 {sorted(unknown)}：{p}")
    for k, v in data.items():
        if k in DEFAULT_ENV and type(v) is not type(DEFAULT_ENV[k]):
            raise ConfigError(f"环境配置键 {k} 类型应为 {type(DEFAULT_ENV[k]).__name__}：{p}")
    env.update({k: v for k, v in data.items() if k in DEFAULT_ENV})
    return env, str(p)


def read_secret(path):
    """读本机令牌文件。调用方不得打印返回值。"""
    p = expand(path)
    if not p.is_file():
        raise ConfigError(f"令牌文件不存在：{p}")
    return p.read_text(encoding="utf-8").strip()


def default_prefix(video_name):
    """视频名第二段 + 白膜参考：「白膜-海上钢琴师-ET尹希乐-11」→「海上钢琴师白膜参考」。"""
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
    return out


def load_video(path):
    data, p = _read_json(path)
    return check_video(data, str(p)), str(p)


def add_args(ap):
    ap.add_argument("--config", help="视频配置 JSON（video_name/total_frames/frame_pkg/cuts/label_prefix）；"
                                     "不传则用脚本文件头的视频配置")
    ap.add_argument("--env", help="本机环境 JSON；不传则按 WB_ENV → ~/.bm-skills/wb-env.json → 默认值")
    return ap
