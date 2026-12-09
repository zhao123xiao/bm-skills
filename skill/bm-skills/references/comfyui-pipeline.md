# ComfyUI 执行通道（候选，2.3 提案）

> 目的：把本 skill 的**可计算环节**放进 ComfyUI 一张工作流里跑，减少手工命令串。
> **性质：候选通道。** 不覆盖任何验收原件、不改变 Q0/Q1 的职责、不产生"视觉通过"。启用前需用户批准。
> 落地位置：`D:\3D-test\custom_nodes\whitebox3d`（插件显示名「3D白膜节点」，17 个节点）+ `D:\3D-test\workflows\*.json`。
> **2.4.0 更正**：节点包实际位于 `D:\comfyUI\ComfyUI_Intel_XPU\ComfyUI\custom_nodes\whitebox3d`，共 **18** 个节点（含 `WBSanitizeKeypoints`）。下表"关键帧选择"（`WBKeyframes`）已被 `references/frame-vector-keyframe.md` 取代，不再接进生产；关键帧一律由 Agent 结合知识库向量判定（FV-09），ComfyUI 侧读本地向量缓存 `vec-cache/`。

## 1. 边界（先读）

| 能进 ComfyUI | 不能进 ComfyUI |
|---|---|
| 帧包生成/校验、切点检测、几何 `detect/measure/rectify`、关键字选择（embedding + k-center）、COLMAP（CPU）、prefab 建场景与 Blender 导入、Blender headless 渲染、逐帧差异、灯光签名/对比、相机计划结构校验与落地、台账/审前/D0 校验 | **Q0/Q1 的视觉判定**、`visual_pass` 签收、决策台账裁决、角色 L3 打键、许可卡与交付说明 |

**红线不变**：节点的输出一律是**机检证据**（等于 `tools/*.py` 的输出），不得写成视觉通过；任何"看起来对"的结论仍由独立审核 Agent 与用户给。

## 2. 节点清单（17 个，全部 `CATEGORY="3D白膜"`）

| 节点 | 对应工具/环节 | 说明 |
|---|---|---|
| 帧包（视频→两点集） | `prepare_measurement_package.py` | 输出 pkg 目录与关键帧路径（字符串连线） |
| 读任意路径图片 | — | 原生 LoadImage 只能读 `input/` |
| 切点检测（像素+SIFT） | `wb_cuts.py`（自研） | 能排除亮度突变假切点（如 149/152） |
| 几何约束（VP/焦距） | `scene_constraints.py detect` | 不可靠必须写 `UNRELIABLE` |
| 关键帧选择 | `wb_keyframes.py`（Qwen3-VL-Embedding OV GPU + k-center） | 230 帧 → 14 帧实测；**2.4.0 起已取代，不进生产** |
| COLMAP 解算（CPU） | `wb_colmap.py`（colmap.exe，`--FeatureExtraction.use_gpu 0`） | 实测 28 帧→16 registered/647 points/1.087 px |
| prefab 建场景 + Blender 导入 | `build_scene.py` + `blender_import.py` | 产出 manifest，供水印与溯源 |
| Blender 渲染（headless） | `blender_render_test.py` | 可 `--blend` 用已落地相机 |
| 逐帧差异指标 | `wb_silhouette.py` | `edge_med_px/changed_ratio/diff_bbox`（比 PSNR/SSIM 更贴白模判据） |
| 灯光签名/对比 | `light_probe.py` | compare 用 **exit 1 表示判定不通过**，不是执行错误 |
| 相机计划校验 | `camera_plan_check.py` | 只验结构，不证明解算正确 |
| 相机计划落地 | `blender_apply_camera.py`（等效 apply_blender_plan 的离线实现） | Blender 5.x 需注意 slotted action |
| 问题台账校验 | `frame_issue_ref.py --strict` | 10 列表格 |
| 审前环境检查 | `review_preflight.py` | 只查工程条件 |
| D0 确定性门 | `render_determinism_check.py` | 只证可复现（红线 15） |
| prefab 自检 + 剪影 | `prefab/tools/selfcheck.py` | bbox/水密/剪影 |
| 通用 skill 工具 | 任意 `tools/*.py` + JSON 参数 | 覆盖 frame_review / scene_state / shot_handoff / as_validate / repair_brief / review_evidence 等 |

参考工作流：`D:\3D-test\workflows\whitebox_full.v3.json`（整链 25 节点，实测 104.7 s）、`whitebox_camera_test.v4.json`（相机+校验 9 节点，实测 10.1 s）。

## 3. 启用方式（本机）

```powershell
# 插件目录（只用这一个，第三方插件已隔离到 _disabled_nodes）
D:\comfyUI\ComfyUI_Intel_XPU\ComfyUI\custom_nodes\whitebox3d

# 启动（XPU；不需要 --disable-all-custom-nodes）
python main.py --listen 127.0.0.1 --port 8189 --oneapi-device-selector level_zero:gpu --reserve-vram 1.0 --disable-manager-ui

# 提交工作流
python D:\3D-test\tools\comfy_client.py --workflow D:\3D-test\workflows\whitebox_full.v3.json --tag run1
```

**XPU-only**：模型节点必须落在 `xpu:0`；若设备不是 XPU，按台账拒绝运行（`pipeline_run.py` 已有断言）。

## 4. 证据与复现要求（与命令行通道等价）

1. 每个节点必须把产物写到 `<workdir>` 内并可被 `manifest.jsonl`/`diagnostics.jsonl` 引用；**不落盘等于无证据**。
2. 提交工作流前用 `tools/pipeline_lock.py gen/verify` 锁住：规格、工作流 JSON、脚本、模型权重、Blender/ComfyUI 版本。漂移即拒绝运行。
3. 有副作用（写盘/调外部程序）的节点必须 `OUTPUT_NODE = True`，否则 ComfyUI **静默不执行**且仍报 `success`（已踩）。
4. 只靠字符串传路径不会建立执行顺序：下游节点需要可选 `IMAGE` 输入建立依赖边（已踩）。
5. 渲染帧数、命名、`frame_start/end` 仍按 `references/blender-headless.md` 校验；**节点跑成功 ≠ 渲染通过**。

## 5. 何时不该用这条通道

- 需要人工判断的环节（Q0/Q1、视觉签收、台账裁决、角色打键）——永远走 agent/人工。
- 一次性排查/诊断——命令行更直接、日志更完整。
- 需要严格审计的单步——命令行的 `diagnostics.jsonl` 与返回码更易核对。

> 一句话：**ComfyUI 承载"计算"，不承载"裁决"。**
## 6. 运行环境（2026-12-02 迁移后）

| 项 | 值 |
|---|---|
| 解释器 | `D:\comfyUI\ComfyUI_Intel_XPU\.venv313\Scripts\python.exe`（**Python 3.13.14**） |
| torch | **2.13.0+xpu**（torchvision 0.28.0+xpu） |
| ComfyUI | **v0.47.1**（最新 tag） |
| XPU 补丁层 | `custom_nodes\ComfyUI-Intel-Arc-XPU`（自带 `omni_xpu_kernel 0.2.0b3+torch213.bmg`） |
| comfy-kitchen | **必须 0.2.41**（0.2.42 会被 XPU runtime provider 拒绝，导致 `missing: sdp`） |
| comfy-aimdo | 0.6.0 + `comfy-aimdo-xpu-runtime` 0.6.0 |
| attention 后端 | 设 `OMNI_ATTN_BACKEND=esimd` 才启用 ESIMD FlashAttention（Windows 默认 torch） |
| 启动脚本 | `D:\3D-test\tools\start_comfy.ps1 -Background`（含就绪等待）；停止 `stop_comfy.ps1` |
| 已废弃 | `.venv`（Py3.12 + torch2.15）已改名 `.venv_old_2.15`，仅作回滚 |

**迁移注意**：
- `pipeline_run.py` 的 `{venvpy}` 已指向 `.venv313`；`comfy_start` 会带 `OMNI_ATTN_BACKEND`（默认 esimd）并**不再传** `--disable-all-custom-nodes`（否则补丁层被禁）。
- ComfyUI 日志走 **stderr** → 看 `logs\comfy_<port>.err`，`.log` 通常为空。
- torch 后端（`OMNI_ATTN_BACKEND=torch`）在 SDPose 上有 NaN 复现（kf=60）；生产用 esimd。
- 核显上 DynamicVRAM 的"主机暂存"会被跳过（`xpu_ram_staging_adapter: skipped`），其收益主要在独显。
- 锁文件 `pipelines\m0_shot_prep.v1.lock.json` 的 `runtime` 段已 pin：venv/python/torch/omni_xpu_kernel/kitchen/attn_backend。
