# -*- coding: utf-8 -*-
"""whitebox3d — 「3D白膜节点」：把白模流水线整条搬进 ComfyUI

借鉴（全网已有，未直接依赖）
  · ComfyUI-FFmpeg (MoonHugo)            → Video2Frames 思路
  · ComfyUI-pyscenedetect / Comfyui-SceneDetect (hndrr) → 场景检测思路
  · comfyui-image-metrics / Image Diff Metrics        → PSNR/SSIM 对比思路
  · GeekatPlay/ComfyUI_Blender_toolbox   → Blender bridge 思路
本包自研的部分（别处没有）：**消失点几何约束 / prefab 参数化建场景 / 边缘距离+差异 bbox / Blender headless 渲染**

节点
  WBFramePackage   视频 → 两点集帧包（调 bm-skills 的 prepare_measurement_package.py）
  WBLoadImagePath  任意路径图片 → IMAGE（ComfyUI 原生 LoadImage 只能读 input/）
  WBCutDetect      像素分 + SIFT 单应 → 切点清单 JSON（能排除亮度突变假切点）
  WBGeometry       scene_constraints detect → VP/焦距可用性 JSON
  WBPrefabBuild    scene.json → prefab OBJ + manifest + Blender 导入 .blend
  WBBlenderRender  manifest → Blender headless 渲染 → IMAGE
  WBDiffMetrics    两组帧目录 → edge_med/changed/diff_bbox JSON
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import torch

# Resolve the junction/symlink so a git pull updates both nodes and their tools.
__version__ = "0.3.1"
HERE = Path(__file__).resolve().parent
SKILL_TOOLS = HERE.parents[1] / "tools"
PREFAB = HERE / "prefab"
MYTOOLS = HERE / "helpers"
SYS_PY = os.environ.get("WHITEBOX3D_PYTHON") or sys.executable
BLENDER = os.environ.get("WHITEBOX3D_BLENDER") or "blender"


def _output(relative):
    import folder_paths
    root = os.environ.get("WHITEBOX3D_OUTPUT") or Path(folder_paths.get_output_directory()) / "whitebox3d"
    return str(Path(root).expanduser().resolve() / relative)


def _run(cmd, timeout=3600):
    t0 = time.time()
    try:
        p = subprocess.run([str(c) for c in cmd], capture_output=True, text=True,
                           timeout=timeout, encoding="utf-8", errors="replace",
                           env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    except FileNotFoundError as exc:
        raise RuntimeError(f"找不到可执行文件 {cmd[0]}；请检查本机工具安装与 whitebox3d 配置") from exc
    return {"rc": p.returncode, "seconds": round(time.time() - t0, 2),
            "stdout": (p.stdout or "")[-4000:], "stderr": (p.stderr or "")[-2000:]}


def _tensor_to_png(img: torch.Tensor, path) -> str:
    from PIL import Image
    arr = (img[0].detach().cpu().numpy() * 255.0).clip(0, 255).astype("uint8")
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(arr).save(path, format="PNG")
    return str(path)


def _png_to_tensor(path) -> torch.Tensor:
    from PIL import Image
    with Image.open(path) as img:
        rgb = np.asarray(img.convert("RGB"), dtype=np.float32) / 255.0
    return torch.from_numpy(rgb)[None, ...]


class WBFramePackage:
    """视频 → 两点集帧包（关键帧原生 PNG + 全帧 JPEG q95）+ manifest。已存在则复用。

    mode（bm-skills 2.4.x 两步式，references/frame-vector-keyframe.md）：
      one_step       旧用法：--keyframes <清单> 一次建好（兼容旧工作流，默认）
      none           第 1 步：--keyframes none，只建全帧点集，keyframe_status=pending_selection
      add_keyframes  第 2 步：wb_keyframe_commit 之后，用 keyframes_json 从源片无损补导关键帧
    """

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "video": ("STRING", {"default": ""}),
            "shots_json": ("STRING", {"default": ""}),
            "keyframes": ("STRING", {"default": ""}),
            "pkg_dir": ("STRING", {"default": _output("pkg")}),
            "jpeg_quality": ("INT", {"default": 95, "min": 60, "max": 100}),
        }, "optional": {
            "mode": (["none", "add_keyframes", "one_step"], {"default": "none"}),
            "keyframes_json": ("STRING", {"default": "", "tooltip": "add_keyframes 用：wb_keyframe_commit 输出的 keyframes.json"}),
        }}

    RETURN_TYPES = ("STRING", "STRING", "STRING", "STRING")
    RETURN_NAMES = ("pkg_dir", "keyframe0_path", "keyframes_dir", "allframes_dir")
    FUNCTION = "build"
    CATEGORY = "3D白膜"
    OUTPUT_NODE = False

    def build(self, video, shots_json, keyframes, pkg_dir, jpeg_quality, mode="one_step", keyframes_json=""):
        if mode in ("none", "add_keyframes"):
            return self._two_step(video, shots_json, pkg_dir, jpeg_quality, mode, keyframes_json)
        pkg = Path(pkg_dir)
        kfs = [int(x) for x in str(keyframes).split(",") if x.strip()]
        if not kfs:
            raise ValueError("one_step 需要明确的关键帧序号；未选择时请用 mode=none")
        kf0 = kfs[0]
        kf_path = pkg / "frames" / "keyframes" / f"f{kf0:06d}.png"
        kf_dir = pkg / "frames" / "keyframes"
        all_dir = pkg / "frames" / "all-frames"
        if (pkg / "manifest.jsonl").exists() and kf_path.exists():
            r = _run([SYS_PY, SKILL_TOOLS / "prepare_measurement_package.py",
                      "--out", pkg, "--verify", "--verify-hashes"])
            if r["rc"] != 0:
                raise RuntimeError(f"已有帧包校验失败: {(r['stderr'] or r['stdout'])[-400:]}")
            print(f"[3D白膜] 复用帧包 {pkg} verify rc={r['rc']} {r['seconds']}s", flush=True)
        else:
            pkg.parent.mkdir(parents=True, exist_ok=True)  # 工具拒绝写入已存在的目录，只建上级
            r = _run([SYS_PY, SKILL_TOOLS / "prepare_measurement_package.py",
                      "--video", video, "--shots", shots_json,
                      "--keyframes", str(keyframes), "--jpeg-quality", str(jpeg_quality),
                      "--jpeg-subsampling", "0", "--out", pkg])
            print(f"[3D白膜] 新建帧包 rc={r['rc']} {r['seconds']}s", flush=True)
            if r["rc"] != 0:
                raise RuntimeError(f"帧包构建失败: {r['stderr'][-300:]}")
        return (str(pkg), str(kf_path), str(kf_dir), str(all_dir))

    def _two_step(self, video, shots_json, pkg_dir, jpeg_quality, mode, keyframes_json):
        pkg = Path(pkg_dir); kf_dir = pkg / "frames" / "keyframes"; all_dir = pkg / "frames" / "all-frames"
        tool = SKILL_TOOLS / "prepare_measurement_package.py"
        if mode == "none":
            if (pkg / "manifest.jsonl").exists():
                r = _run([SYS_PY, "-I", tool, "--out", pkg, "--verify", "--verify-hashes"])
                print(f"[3D白膜] 复用全帧包 {pkg} verify rc={r['rc']} {r['seconds']}s", flush=True)
            else:
                pkg.parent.mkdir(parents=True, exist_ok=True)  # 工具拒绝写入已存在的目录，只建上级
                r = _run([SYS_PY, "-I", tool, "--video", video, "--shots", shots_json, "--keyframes", "none",
                          "--jpeg-quality", str(jpeg_quality), "--jpeg-subsampling", "0", "--out", pkg])
                print(f"[3D白膜] 新建全帧包（keyframes none）rc={r['rc']} {r['seconds']}s", flush=True)
            if r["rc"] != 0:
                raise RuntimeError(f"全帧包失败: {(r['stderr'] or r['stdout'])[-300:]}")
            return (str(pkg), "", str(kf_dir), str(all_dir))
        if not keyframes_json or not Path(keyframes_json).is_file():
            raise RuntimeError("add_keyframes 需要 keyframes_json（wb_keyframe_commit 输出的 keyframes.json）")
        r = _run([SYS_PY, "-I", tool, "--add-keyframes", keyframes_json, "--out", pkg, "--video", video])
        print(f"[3D白膜] 补导关键帧 rc={r['rc']} {r['seconds']}s", flush=True)
        if r["rc"] != 0:
            raise RuntimeError(f"补导关键帧失败（帧包未改）: {(r['stderr'] or r['stdout'])[-300:]}")
        v = _run([SYS_PY, "-I", tool, "--verify", "--out", pkg, "--video", video, "--verify-hashes", "--check-source"])
        if v["rc"] != 0:
            raise RuntimeError(f"补导后校验失败: {(v['stderr'] or v['stdout'])[-300:]}")
        pngs = sorted(kf_dir.glob("f*.png"))
        return (str(pkg), str(pngs[0]) if pngs else "", str(kf_dir), str(all_dir))


class WBVecCache:
    """全帧本地向量缓存：build / verify / refresh-index / info（调 bm-skills 的 wb_vec_cache.py）。"""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "action": (["info", "verify", "build", "refresh-index"], {"default": "info"}),
            "video_config": ("STRING", {"default": "",
                                        "tooltip": "视频配置 JSON（video_name/total_frames/frame_pkg/cuts/label_prefix）"}),
        }, "optional": {
            "env_json": ("STRING", {"default": "", "tooltip": "本机环境 JSON；留空按 WB_ENV → ~/.bm-skills/wb-env.json"}),
        }}

    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("report",)
    FUNCTION = "run"
    CATEGORY = "3D白膜"
    OUTPUT_NODE = True

    def run(self, action, video_config, env_json=""):
        if not video_config or not Path(video_config).is_file():
            raise ValueError("请选择本任务的 video_config 文件")
        cmd = [SYS_PY, "-I", SKILL_TOOLS / "wb_vec_cache.py", action, "--config", video_config]
        if env_json:
            cmd += ["--env", env_json]
        r = _run(cmd, timeout=1800)
        print(f"[3D白膜] wb_vec_cache {action} rc={r['rc']} {r['seconds']}s", flush=True)
        if r["rc"] != 0:
            raise RuntimeError(f"wb_vec_cache {action} 失败: {(r['stderr'] or r['stdout'])[-400:]}")
        return (r["stdout"].strip(),)


class WBVecQuery:
    """全帧向量查询（本地缓存）：以文搜帧 / 以帧搜帧，可按镜头、只关键帧过滤；输出 JSON（调 wb_vec_query.py --json）。
    向量分数只用于排序和分流，不作测量依据；文字检索只作粗筛（问题 #27）。"""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "video_config": ("STRING", {"default": ""}),
            "text": ("STRING", {"default": "", "tooltip": "以文搜帧；与 frame 二选一"}),
            "frame": ("INT", {"default": -1, "min": -1, "max": 1000000, "tooltip": "以帧搜帧；-1 = 不用"}),
            "top": ("INT", {"default": 5, "min": 1, "max": 200}),
            "skip_adjacent": ("INT", {"default": 0, "min": 0, "max": 1000}),
            "shot": ("STRING", {"default": "", "tooltip": "只在某镜头内查，如 S03；留空 = 全片"}),
            "keyframes_only": ("BOOLEAN", {"default": False}),
        }, "optional": {
            "env_json": ("STRING", {"default": ""}),
        }}

    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("result_json", "top1_file")
    FUNCTION = "run"
    CATEGORY = "3D白膜"
    OUTPUT_NODE = True

    def run(self, video_config, text, frame, top, skip_adjacent, shot, keyframes_only, env_json=""):
        if not video_config or not Path(video_config).is_file():
            raise ValueError("请选择本任务的 video_config 文件")
        if not text and frame < 0:
            raise RuntimeError("text 和 frame 至少给一个")
        cmd = [SYS_PY, "-I", str(SKILL_TOOLS / "wb_vec_query.py"), "--config", video_config, "--top", str(top), "--json"]
        if text:
            cmd += ["--text", text]
        if frame >= 0:
            cmd += ["--frame", str(frame)]
        if skip_adjacent:
            cmd += ["--skip-adjacent", str(skip_adjacent)]
        if shot:
            cmd += ["--shot", shot]
        if keyframes_only:
            cmd.append("--keyframes-only")
        if env_json:
            cmd += ["--env", env_json]
        p = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, timeout=600, encoding="utf-8", errors="replace")
        if p.returncode != 0:
            raise RuntimeError(f"wb_vec_query 失败: {(p.stderr or p.stdout)[-400:]}")
        out = p.stdout.strip(); top1 = ""
        try:
            doc = json.loads(out[out.index("{"):])
            for q in doc.get("queries", doc.get("results", [])) if isinstance(doc, dict) else []:
                hits = q.get("hits") if isinstance(q, dict) else None
                if hits:
                    top1 = hits[0].get("file", ""); break
        except Exception:
            pass
        return (out, top1)


class WBLoadImagePath:
    """任意路径图片 → IMAGE（原生 LoadImage 只能读 ComfyUI/input）。"""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"path": ("STRING", {"default": ""})}}

    RETURN_TYPES = ("IMAGE",)
    RETURN_NAMES = ("image",)
    FUNCTION = "load"
    CATEGORY = "3D白膜"

    def load(self, path):
        return (_png_to_tensor(Path(path)),)


class WBCutDetect:
    """像素直方图 + SIFT 单应 → 切点清单（能排除亮度突变这类假切点）。"""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "allframes_dir": ("STRING", {"default": ""}),
            "pixel_threshold": ("FLOAT", {"default": 0.12, "min": 0.01, "max": 1.0, "step": 0.01}),
            "top_n": ("INT", {"default": 12, "min": 1, "max": 64}),
        }}

    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("cuts_json", "report")
    OUTPUT_NODE = True
    FUNCTION = "detect"
    CATEGORY = "3D白膜"

    def detect(self, allframes_dir, pixel_threshold, top_n):
        script = MYTOOLS / "wb_cuts.py"
        out = Path(allframes_dir).parent.parent / "cuts.json"
        if not script.exists():
            raise RuntimeError(f"缺脚本 {script}")
        r = _run([SYS_PY, script, "--frames-dir", allframes_dir,
                  "--out", str(out), "--pixel-threshold", str(pixel_threshold), "--top-n", str(top_n)])
        if r["rc"] != 0:
            raise RuntimeError(f"切点检测失败: {r['stderr'][-300:]}")
        return (out.read_text(encoding="utf-8"), r["stdout"])


class WBGeometry:
    """scene_constraints detect → VP/焦距可用性 JSON（不可靠就 UNRELIABLE，不硬给数）。"""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "image_path": ("STRING", {"default": ""}),
            "out_dir": ("STRING", {"default": _output("geometry")}),
        },
        "optional": {"max_width": ("INT", {"default": 1920, "min": 512, "max": 8192, "step": 64})}}

    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("constraints_json_path",)
    OUTPUT_NODE = True
    FUNCTION = "detect"
    CATEGORY = "3D白膜"

    def detect(self, image_path, out_dir, max_width=1920):
        d = Path(out_dir); d.mkdir(parents=True, exist_ok=True)
        stem = Path(image_path).stem
        js = d / f"{stem}.json"
        r = _run([SYS_PY, MYTOOLS / "wb_geometry_scaled.py",
                  "--image", image_path, "--out", js, "--report", d / f"{stem}.md",
                  "--max-width", str(int(max_width))])
        if r["rc"] != 0:
            raise RuntimeError(f"几何约束失败: {r['stderr'][-300:]}")
        return (str(js),)


class WBPrefabBuild:
    """scene.json → prefab OBJ/MTL + manifest + Blender 导入 .blend。"""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "scene_json": ("STRING", {"default": str(PREFAB / "examples" / "synthetic-wall.json")}),
            "out_dir": ("STRING", {"default": _output("scene")}),
        }}

    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("manifest", "blend")
    FUNCTION = "build"
    CATEGORY = "3D白膜"
    OUTPUT_NODE = True

    def build(self, scene_json, out_dir):
        out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
        r = _run([SYS_PY, PREFAB / "tools" / "build_scene.py",
                  "--scene", scene_json, "--out", out / "scene"])
        if r["rc"] != 0:
            raise RuntimeError(f"prefab 构建失败: {r['stderr'][-300:]}")
        man = out / "scene" / "manifest.json"
        blend = out / "scene.blend"
        r2 = _run([BLENDER, "--factory-startup", "--disable-autoexec", "-b", "--python-exit-code", "1", "-P", PREFAB / "tools" / "blender_import.py", "--",
                   "--manifest", man, "--blend", blend])
        if r2["rc"] != 0:
            raise RuntimeError(f"Blender 导入失败: {r2['stderr'][-300:]}")
        return (str(man), str(blend))


class WBBlenderRender:
    """manifest → Blender headless 渲染 → IMAGE。"""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "manifest": ("STRING", {"default": ""}),
            "engine": (["EEVEE", "CYCLES"], {"default": "EEVEE"}),
            "width": ("INT", {"default": 1920, "min": 64, "max": 8192, "step": 8}),
            "height": ("INT", {"default": 816, "min": 64, "max": 8192, "step": 8}),
            "samples": ("INT", {"default": 16, "min": 1, "max": 512}),
        },
        "optional": {
            "outdir": ("STRING", {"default": _output("render")}),
            "copy_as": ("STRING", {"default": "f000000.png"}),
            "blend": ("STRING", {"default": ""}),
        }}

    RETURN_TYPES = ("IMAGE", "STRING")
    RETURN_NAMES = ("image", "render_path")
    FUNCTION = "render"
    CATEGORY = "3D白膜"

    def render(self, manifest, engine, width, height, samples, outdir="", copy_as="", blend=""):
        outdir = outdir or _output(f"blender_{int(time.time())}")
        Path(outdir).mkdir(parents=True, exist_ok=True)
        cmd = [BLENDER, "--disable-autoexec", "-b", "--python-exit-code", "1", "-P", PREFAB / "tools" / "blender_render.py", "--",
               "--manifest", manifest, "--outdir", outdir, "--engine", engine,
               "--samples", str(samples), "--res", f"{int(width)}x{int(height)}", "--import-if-empty"]
        if blend:
            cmd += ["--blend", blend]
        r = _run(cmd)
        if r["rc"] != 0:
            raise RuntimeError(f"Blender 渲染失败: {r['stderr'][-300:]}")
        rendered = Path(outdir) / f"render_{engine}_{int(width)}x{int(height)}.png"
        if not rendered.is_file():
            raise RuntimeError(f"未产出预期的 PNG: {rendered}")
        if copy_as:
            if Path(copy_as).name != copy_as or copy_as in (".", ".."):
                raise ValueError("copy_as must be a filename inside outdir")
            import shutil
            if (Path(outdir) / copy_as).resolve() != rendered.resolve():
                shutil.copy2(rendered, Path(outdir) / copy_as)
        backend = next((line.split()[-1] for line in r["stdout"].splitlines() if line.startswith("CYCLES_BACKEND ")), None)
        meta = {"render_path": str(rendered), "engine": engine, "cycles_backend": backend,
                "seconds": r["seconds"], "copied_as": copy_as or None}
        print("[3D白膜] blender render " + json.dumps(meta, ensure_ascii=False), flush=True)
        return (_png_to_tensor(rendered), json.dumps(meta, ensure_ascii=False))


class WBDiffMetrics:
    """两组帧目录 → edge_med / changed_ratio / diff_bbox（比 PSNR/SSIM 更贴白模判据）。"""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "source_dir": ("STRING", {"default": ""}),
            "render_dir": ("STRING", {"default": ""}),
            "out_jsonl": ("STRING", {"default": _output("diff.jsonl")}),
            "edge_med_aligned": ("FLOAT", {"default": 2.0, "min": 0.0, "max": 64.0, "step": 0.1}),
            "edge_med_repair": ("FLOAT", {"default": 6.0, "min": 0.0, "max": 256.0, "step": 0.1}),
        },
        "optional": {"render_image": ("IMAGE", {"default": None})},
        }

    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("summary_json",)
    OUTPUT_NODE = True
    FUNCTION = "run"
    CATEGORY = "3D白膜"

    def run(self, source_dir, render_dir, out_jsonl, edge_med_aligned, edge_med_repair, render_image=None):
        if render_image is not None:          # 建立执行依赖：保证渲染节点已写盘
            _p = Path(render_dir)
            _p.mkdir(parents=True, exist_ok=True)
            _tensor_to_png(render_image, _p / "f000000.png")
        r = _run([SYS_PY, MYTOOLS / "wb_silhouette.py",
                  "--source-dir", source_dir, "--render-dir", render_dir,
                  "--template", "f%06d.png", "--out", out_jsonl,
                  "--edge-med-aligned", str(edge_med_aligned),
                  "--edge-med-repair", str(edge_med_repair)], timeout=600)
        if r["rc"] != 0:
            raise RuntimeError(f"逐帧对比未完成: {(r['stderr'] or r['stdout'])[-400:]}")
        lines = (r["stdout"] or "").strip().splitlines()
        return (lines[-1] if lines else "{}",)


class WBLightProbe:
    """灯光签名：single（单图）/ compare（原片 vs 白模）/ plan（给一阶调整建议）。"""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "mode": (["single", "compare"], {"default": "single"}),
            "image": ("STRING", {"default": ""}),
            "render": ("STRING", {"default": ""}),
            "out_json": ("STRING", {"default": _output("light.json")}),
            "out_report": ("STRING", {"default": _output("light.md")}),
        },
        "optional": {
            "render_image": ("IMAGE", {"default": None}),
            "thresholds_json": ("STRING", {"default": ""}),
            "samples_json": ("STRING", {"default": ""}),
        },
        }

    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("summary_json", "report_path")
    FUNCTION = "run"
    CATEGORY = "3D白膜"
    OUTPUT_NODE = True

    def run(self, mode, image, render, out_json, out_report, render_image=None,
            thresholds_json="", samples_json=""):
        if render_image is not None:
            render = _tensor_to_png(render_image, _output("light_render_tmp.png"))
        cmd = [SYS_PY, SKILL_TOOLS / "light_probe.py"]
        if mode == "compare":
            cmd += ["--source", image, "--render", render]
        else:
            cmd += ["--image", image]
        if thresholds_json.strip():
            cmd += ["--thresholds", thresholds_json.strip()]
        if samples_json.strip():
            cmd += ["--samples", samples_json.strip()]
        Path(out_json).parent.mkdir(parents=True, exist_ok=True)
        cmd += ["--out", out_json]
        r = _run(cmd, timeout=600)
        # compare 用 1 表示阈值失败、3 表示没有足够项目阈值；二者都会写有效测量报告。
        if r["rc"] not in (0, 1, 3) or (r["rc"] != 0 and
                not (mode == "compare" and not r["stderr"].strip() and Path(out_json).is_file())):
            raise RuntimeError(f"light_probe 失败 rc={r['rc']}: {r['stderr'][-300:]}")
        try:
            from pathlib import Path as _P
            _P(out_report).parent.mkdir(parents=True, exist_ok=True)
            _P(out_report).write_text(r["stdout"] or "", encoding="utf-8")
        except OSError as e:
            raise RuntimeError(f"写入灯光报告失败: {out_report}") from e
        return (r["stdout"].strip(), out_report)


class WBCameraPlanCheck:
    """camera-plan.json 结构校验（只验结构，不代表相机/视觉通过）。"""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"plan_path": ("STRING", {"default": ""})}}

    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("status", "detail_json")
    FUNCTION = "run"
    CATEGORY = "3D白膜"
    OUTPUT_NODE = True

    def run(self, plan_path):
        r = _run([SYS_PY, SKILL_TOOLS / "camera_plan_check.py", plan_path], timeout=300)
        out = (r["stdout"] or "").strip()
        return (("ok" if r["rc"] == 0 else f"exit{r['rc']}"), out)


class WBFrameIssueRef:
    """issues.md 台账校验（帧路径 + 像素 bbox，禁止切图）。"""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"pkg_dir": ("STRING", {"default": ""})}}

    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("summary",)
    FUNCTION = "run"
    CATEGORY = "3D白膜"
    OUTPUT_NODE = True

    def run(self, pkg_dir):
        r = _run([SYS_PY, SKILL_TOOLS / "frame_issue_ref.py", "--package", pkg_dir, "--strict"], timeout=300)
        return (((r["stdout"] or "") + (r["stderr"] or "")).strip(),)


class WBReviewPreflight:
    """审前环境检查（原生栅格/交付栅格/ffmpeg 可用），不判定视觉。"""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "source": ("STRING", {"default": ""}),
            "shots_json": ("STRING", {"default": ""}),
            "review_width": ("INT", {"default": 1920, "min": 64, "max": 8192}),
            "review_height": ("INT", {"default": 816, "min": 64, "max": 8192}),
        }}

    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("preflight_json",)
    FUNCTION = "run"
    CATEGORY = "3D白膜"
    OUTPUT_NODE = True

    def run(self, source, shots_json, review_width, review_height):
        r = _run([SYS_PY, SKILL_TOOLS / "review_preflight.py", "--source", source,
                  "--shots", shots_json, "--review-width", str(review_width),
                  "--review-height", str(review_height)], timeout=300)
        out = (r["stdout"] or "").strip()
        return ((out if out else (r["stderr"] or "")),)


class WBD0Check:
    """D0 确定性门：两帧逐像素比对（默认 max_diff=0）。"""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "image_a": ("STRING", {"default": ""}),
            "image_b": ("STRING", {"default": ""}),
            "max_diff": ("INT", {"default": 0, "min": 0, "max": 255}),
        }}

    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("result",)
    FUNCTION = "run"
    CATEGORY = "3D白膜"
    OUTPUT_NODE = True

    def run(self, image_a, image_b, max_diff):
        cmd = [SYS_PY, SKILL_TOOLS / "render_determinism_check.py", image_a, image_b]
        if max_diff > 0:
            cmd += ["--max-diff", str(max_diff), "--allow-relaxed"]
        r = _run(cmd, timeout=300)
        return (((r["stdout"] or "") + (r["stderr"] or "")).strip(),)


class WBPrefabSelfcheck:
    """prefab 产物机械自检（bbox/面数/水密/尺寸未验证计数）+ 剪影 PNG。"""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "manifest": ("STRING", {"default": ""}),
            "png_dir": ("STRING", {"default": _output("silhouette")}),
        }}

    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("check_report",)
    FUNCTION = "run"
    CATEGORY = "3D白膜"
    OUTPUT_NODE = True

    def run(self, manifest, png_dir):
        r = _run([SYS_PY, PREFAB / "tools" / "selfcheck.py",
                  "--manifest", manifest, "--png-dir", png_dir], timeout=600)
        return (((r["stdout"] or "") + (r["stderr"] or "")).strip(),)


class WBCameraApply:
    """把 camera-plan.json 落到 .blend（等效 apply_blender_plan 的离线实现）。"""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "plan_path": ("STRING", {"default": ""}),
            "blend_in": ("STRING", {"default": _output("scene/scene.blend")}),
            "shot_id": ("STRING", {"default": "S01"}),
            "blend_out": ("STRING", {"default": _output("scene/scene_cam.blend")}),
        }}

    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("blend_out", "applied_json")
    FUNCTION = "run"
    CATEGORY = "3D白膜"
    OUTPUT_NODE = True

    def run(self, plan_path, blend_in, shot_id, blend_out):
        r = _run([BLENDER, "--disable-autoexec", "-b", blend_in, "--python-exit-code", "1", "-P", PREFAB / "tools" / "blender_apply_camera.py", "--",
                  "--plan", plan_path, "--shot", shot_id, "--out", blend_out], timeout=900)
        if r["rc"] != 0:
            raise RuntimeError(f"相机落地失败: {r['stderr'][-300:]}")
        applied = ""
        for line in (r["stdout"] or "").splitlines():
            if line.startswith("APPLIED"):
                applied = line[len("APPLIED"):].strip()
        return (blend_out, applied)


class WBSkillTool:
    """通用：调 bm-skills 白名单中的 CLI 工具（覆盖所有"薄封装"模块）。

    tool 下拉 = 固定的工具名列表；args_json 支持两种写法：
      ["--package","frame-package","--strict"]            → 位置参数数组
      {"--package":"frame-package","--strict":true}       → 转成 flag（true/false 自动处理）
    默认使用 ComfyUI 的解释器；可通过 WHITEBOX3D_PYTHON 指定具备依赖的 Python。
    """

    TOOLS = ["frame_review.py", "frame_audit.py", "scene_constraints.py", "scene_state.py",
             "shot_handoff.py", "production_frames_validate.py", "as_validate.py",
             "repair_brief.py", "review_evidence.py", "review_journal.py",
             "measurement_failure_ledger_selfcheck.py", "review_preflight.py",
             "camera_plan_check.py", "frame_issue_ref.py", "light_probe.py",
             "render_determinism_check.py", "prepare_measurement_package.py"]

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "tool": (cls.TOOLS, {"default": "scene_constraints.py"}),
            "args_json": ("STRING", {"default": '["detect","--image","frame.png","--out","constraints.json"]', "multiline": True}),
            "timeout_s": ("INT", {"default": 1800, "min": 10, "max": 7200}),
        }}

    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("stdout", "status")
    FUNCTION = "run"
    CATEGORY = "3D白膜"
    OUTPUT_NODE = True

    def run(self, tool, args_json, timeout_s):
        import json as _json
        if tool not in self.TOOLS:
            raise ValueError("tool must be a listed bm-skills tool")
        path = SKILL_TOOLS / tool
        if not path.exists():
            raise RuntimeError(f"工具不存在: {path}")
        try:
            spec = _json.loads(args_json) if args_json.strip() else []
        except Exception as e:
            raise RuntimeError(f"args_json 解析失败: {e}")
        argv = []
        if isinstance(spec, dict):
            for k, v in spec.items():
                if v is True:
                    argv.append(str(k))
                elif v is False or v is None:
                    continue
                elif isinstance(v, (list, tuple)):
                    argv.append(str(k)); argv.extend(str(x) for x in v)
                else:
                    argv.extend([str(k), str(v)])
        elif isinstance(spec, (list, tuple)):
            argv = [str(x) for x in spec]
        else:
            raise RuntimeError("args_json 必须是数组或对象")
        r = _run([SYS_PY, path] + argv, timeout=timeout_s)
        out = ((r["stdout"] or "") + (r["stderr"] or "")).strip()
        return (out, f"rc={r['rc']} {r['seconds']}s")


class WBKeyframes:
    """关键帧选择：1s3帧采样 → Qwen3-VL-Embedding(OV GPU) → k-center + 强制锚点。"""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "video": ("STRING", {"default": ""}),
            "out_json": ("STRING", {"default": _output("keyframes.json")}),
            "k": ("INT", {"default": 0, "min": 0, "max": 64}),
            "cut_frames": ("STRING", {"default": ""}),
        }}

    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("keyframes_json", "summary")
    FUNCTION = "run"
    CATEGORY = "3D白膜"
    OUTPUT_NODE = True

    def run(self, video, out_json, k, cut_frames):
        print("[3D白膜] WARNING: WBKeyframes 是旧兼容通道；首选全帧候选后由 Agent 按本片测绘选帧。", flush=True)
        if k < 1:
            raise RuntimeError("旧关键帧通道必须显式设置本片 k；不使用固定默认帧数")
        r = _run([SYS_PY, MYTOOLS / "wb_keyframes.py", "--video", video, "--out", out_json,
                  "--k", str(k), "--cut-frames", cut_frames], timeout=1800)
        if r["rc"] != 0:
            raise RuntimeError(f"关键帧选择失败: {r['stderr'][-300:]}")
        return (Path(out_json).read_text(encoding="utf-8"), r["stdout"].strip())


class WBColmap:
    """COLMAP（CPU）解算：特征→匹配→建图 → 相机与残差摘要。"""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "images_dir": ("STRING", {"default": ""}),
            "out_dir": ("STRING", {"default": _output("colmap")}),
            "cam_model": (["SIMPLE_RADIAL", "PINHOLE", "OPENCV"], {"default": "SIMPLE_RADIAL"}),
            "matcher": (["exhaustive", "sequential"], {"default": "exhaustive"}),
        }}

    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("summary_json", "sparse_dir")
    FUNCTION = "run"
    CATEGORY = "3D白膜"
    OUTPUT_NODE = True

    def run(self, images_dir, out_dir, cam_model, matcher):
        r = _run([SYS_PY, MYTOOLS / "wb_colmap.py", "--images", images_dir, "--out", out_dir,
                  "--cam-model", cam_model, "--matcher", matcher], timeout=7200)
        summary = Path(out_dir) / "summary.json"
        if r["rc"] != 0 or not summary.exists():
            raise RuntimeError(f"COLMAP 失败: {(r['stdout'] + r['stderr'])[-400:]}")
        txt = summary.read_text(encoding="utf-8")
        sparse = ""
        try:
            sparse = json.loads(txt).get("sparse", "")
        except Exception:
            pass
        return (txt, sparse)


class WBSanitizeKeypoints:
    """POSE_KEYPOINT 清洗：把 NaN/Inf 坐标与分数替换为安全值（SDPose 在部分帧会输出 NaN）。"""

    DESCRIPTION = f"whitebox3d {__version__}: sanitize pose keypoints"

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"keypoints": ("POSE_KEYPOINT", {"default": None})}}

    RETURN_TYPES = ("POSE_KEYPOINT",)
    RETURN_NAMES = ("keypoints",)
    FUNCTION = "run"
    CATEGORY = "3D白膜"

    @staticmethod
    def _fix_scalar(v):
        import math
        if isinstance(v, float):
            if math.isnan(v) or math.isinf(v):
                return 0.0
            return v
        return v

    @classmethod
    def _walk(cls, obj):
        import math
        if isinstance(obj, dict):
            return {k: cls._walk(v) for k, v in obj.items()}
        if isinstance(obj, (list, tuple)):
            return type(obj)(cls._walk(v) for v in obj)
        if isinstance(obj, float):
            return 0.0 if (math.isnan(obj) or math.isinf(obj)) else obj
        try:
            import torch
            if isinstance(obj, torch.Tensor):
                return torch.nan_to_num(obj, nan=0.0, posinf=1e6, neginf=-1e6).clamp(-1e6, 1e6)
        except Exception:
            pass
        return obj

    def run(self, keypoints):
        fixed = self._walk(keypoints)
        # 统计被修掉的数量（日志可见）
        print("[3D白膜] sanitize keypoints: NaN/Inf 已归零", flush=True)
        return (fixed,)
NODE_CLASS_MAPPINGS = {
    "WBFramePackage": WBFramePackage, "WBLoadImagePath": WBLoadImagePath,
    "WBCutDetect": WBCutDetect, "WBGeometry": WBGeometry, "WBPrefabBuild": WBPrefabBuild,
    "WBBlenderRender": WBBlenderRender, "WBDiffMetrics": WBDiffMetrics,
    "WBLightProbe": WBLightProbe, "WBCameraPlanCheck": WBCameraPlanCheck,
    "WBFrameIssueRef": WBFrameIssueRef, "WBReviewPreflight": WBReviewPreflight,
    "WBD0Check": WBD0Check, "WBPrefabSelfcheck": WBPrefabSelfcheck, "WBCameraApply": WBCameraApply,
    "WBSkillTool": WBSkillTool, "WBKeyframes": WBKeyframes, "WBColmap": WBColmap,
    "WBSanitizeKeypoints": WBSanitizeKeypoints,
    "WBVecCache": WBVecCache, "WBVecQuery": WBVecQuery,
}
NODE_DISPLAY_NAME_MAPPINGS = {
    "WBFramePackage": "3D白膜节点 · 帧包（视频→两点集；mode: one_step / none / add_keyframes）",
    "WBVecCache": "3D白膜节点 · 全帧向量缓存（build/verify/refresh-index/info）",
    "WBVecQuery": "3D白膜节点 · 全帧向量查询（以文/以帧搜帧）",
    "WBLoadImagePath": "3D白膜节点 · 读任意路径图片",
    "WBCutDetect": "3D白膜节点 · 切点检测（像素+SIFT）",
    "WBGeometry": "3D白膜节点 · 几何约束（VP/焦距）",
    "WBPrefabBuild": "3D白膜节点 · prefab 建场景 + Blender 导入",
    "WBBlenderRender": "3D白膜节点 · Blender 渲染（headless）",
    "WBDiffMetrics": "3D白膜节点 · 逐帧差异指标",
    "WBLightProbe": "3D白膜节点 · 灯光签名/对比",
    "WBCameraPlanCheck": "3D白膜节点 · 相机计划校验",
    "WBFrameIssueRef": "3D白膜节点 · 问题台账校验",
    "WBReviewPreflight": "3D白膜节点 · 审前环境检查",
    "WBD0Check": "3D白膜节点 · D0 确定性门",
    "WBPrefabSelfcheck": "3D白膜节点 · prefab 自检 + 剪影",
    "WBCameraApply": "3D白膜节点 · 相机计划落地（.blend）",
    "WBSkillTool": "3D白膜节点 · 通用 skill 工具（frame_review/台账/场景…）",
    "WBKeyframes": "3D白膜节点 · 关键帧选择（已取代，不进生产；见 WBVecCache/WBVecQuery）",
    "WBColmap": "3D白膜节点 · COLMAP 解算（CPU）",
    "WBSanitizeKeypoints": "3D白膜节点 · 关键点清洗（NaN/Inf）",
}
__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS"]
