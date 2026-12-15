# bm-skills

> **Current whitebox production Skill: 2.8.0.** This branch is a review candidate pending the RTX 3060 run. The MCP/Python distribution version in `pyproject.toml` is tracked separately and is not changed by a Skill-only release. Versioned package: [`skill/bm-skills-2.8.0.zip`](skill/bm-skills-2.8.0.zip) with SHA-256 in [`skill/bm-skills-2.8.0.zip.sha256`](skill/bm-skills-2.8.0.zip.sha256). The root `skill/bm-skills/` directory and compatibility alias `skill/bm-skills.zip` contain the same current Skill.

**3060 WeKnora 测试** 请读[客户端操作与回执](skill/bm-skills/references/weknora-api.md)。主机维护者请读[部署与回滚](scripts/weknora/README.md)。

白模（whitebox / blockout）视频工作流：参考视频 → **资产测绘（尺寸/面积/体积/站位/锚/误差）** → 可编辑 Blender 工程 → 渲染 → 三方技术审计 → 打包交付。

Skill 负责逐镜视觉推理与制作流程，MCP 负责读取素材与执行 Blender 操作。**代理做制作与技术检查，最终逐镜视觉审核由用户做。**

**3060 / ComfyUI**：[whitebox3d 安装与实跑核验](skill/bm-skills/comfyui/README.md)。制作插件源码现已随库提供（20 节点）；动作诊断包使用独立的 `bm3060`。

**Windows 已有 Git 检出（推荐）：** 在仓库的 `main` 分支运行 `git pull --ff-only origin main`，然后在 PowerShell 的仓库根运行：

```powershell
$comfy = Read-Host "ComfyUI directory"
py -3 .\scripts\install_whitebox3d.py --repair-git-eol --comfy-root "$comfy"
# 重启该 ComfyUI 后，8188 换成它的实际端口
py -3 .\skill\bm-skills\comfyui\verify_whitebox3d.py --port 8188 --smoke
```

首次克隆也可用同一组安装/复测命令。旧 Git for Windows 检出即使拉取成功，仍可能保留老文件的 CRLF 换行，导致严格的包摘要校验失败。上面的 Git 专用入口先逐文件核对 HEAD，只恢复可证明是纯 LF→CRLF 转换的普通文件，保留真正的改动（有改动、缺文件或有多余文件就停止，建议另作干净克隆，不要 reset/clean）。不打算改动时，可先单独运行 `py -3 .\scripts\install_whitebox3d.py` 仅读核验。校验通过才创建目录联接。安装后通常只需 pull、重启、复测。用 Release ZIP 则不经过 Git 换行转换，直接按[包内安装说明](skill/bm-skills/comfyui/README.md)即可。

**远端原帧写入：** [3060 单帧上传与 2048 维图像向量回读（CLI / 本机 MCP）](scripts/frame_write/README.md)。此入口用于获授权的片库；不要使用只读规则 MCP，也不要将模型端口或数据库暴露给笔记本。

## 目录

- `skill/bm-skills/`：可安装 Skill（`SKILL.md` + references + JSON Schemas + tools + `CHANGELOG.md`）。
  - 拆帧：`tools/prepare_measurement_package.py`（两点集生成/校验）、`tools/frame_issue_ref.py`（问题清单校验）
  - 几何：`tools/scene_constraints.py`（消失点/地平线/平面整流/4 点 PnP 量测）
  - 灯光：`tools/light_probe.py`（黑位/中位/高光/对比度 + 前后对比 + 一阶建议）
  - 审核：`tools/frame_review.py`、`tools/review_evidence.py`、`tools/frame_audit.py`、`tools/as_validate.py`
- `blender_addon/whitebox_video/`：Blender 面板、计划桥接、渲染尺寸写入。
- `mcp/whitebox_mcp/`：本地 stdio MCP 服务（12 个工具）。
- `whitebox/core/`：FFmpeg/ffprobe 分析核心。

发行 ZIP 可直接解压。包内 `SELFTEST.md` 给出三步自查，`VERSION.json` 标明版本、构建时间和文件内容摘要。Windows 和 WSL 的上一安装副本由发布回执记录。

## 2.0.0 变更（破坏性）

拆帧从「按镜头分目录 + 可选 overlays/boards/thumbs + 每轮渲染各存一套」改为：

```text
measurement/
├── keyframe-survey.md · full-frame-index.md · issues.md · manifest.jsonl
└── frames/
    ├── keyframes/f%06d.png     # 原生 PNG（测量基准）
    └── all-frames/f%06d.jpg    # 全部解码帧，原生 JPEG q95 4:4:4
```

- 缺陷一律写 `issues.md`（帧路径 + 原生像素 bbox），**不再切图**。
- 渲染一镜只存一套交付尺寸；对比片编码 mp4。
- 实测：472 帧项目 **16.08 GB → 543 MB**。
- 迁移步骤见 `skill/bm-skills/references/frame-package.md` §8；变更明细见 `CHANGELOG.md`。

## 快速开始

1. Blender → Preferences → Add-ons → Install from Disk，选 `blender_addon/whitebox_video/__init__.py`。
2. `python -m pip install -e .`（发行名 `bm-skills-tools`，控制台命令 `bm-skills-mcp`，兼容 `whitebox-mcp`）。
3. 设置 `WHITEBOX_BLENDER` 指向本机 Blender 可执行文件（唯一版本来源）。
4. 把 `skill/bm-skills/` 装进宿主 skills 目录；MCP 按 `skill/bm-skills/references/pipeline.md` 注册为 `bm_skills`。
5. 统筹确认镜头后，先用 `tools/review_preflight.py` 核原生审核画布及工具；再用 `tools/prepare_measurement_package.py --video … --shots … --keyframes … --out …` 建立 M0 两点集与三份 Markdown，并跑 `--verify`。
6. 场景完成后独立 Q0、正式角色完成后同人独立 Q1；各自运行 `tools/frame_review.py prepare --gate …`，逐帧查看并 `validate`。仅可复用经锁定的原片帧，不复用另一版候选/审核结论。
7. 开工前备齐 8 份原件：`白膜验收标准.pdf`、`参数验收标准.xlsx`、`镜头与空间匹配手册.docx`、`渲染与打包规范1020.docx`、`视频交付自检规范.docx`、`骨骼绑定.blend`、`角色模型要求.png`、`角色色板.png`。

## MCP 工具（12）

`inspect_video`、`suggest_shots`、`view_video_contact_sheet`、`view_video_frame`、`inspect_l3_rig`、`apply_blender_plan`、`apply_render_settings`、`render_size_plan`、`audit_video_pair`、`audit_triplet`、`audit_package_folder`、`hash_standards`。

契约与 Plan JSON 见 `skill/bm-skills/references/pipeline.md`；**资产测绘**见 `asset-survey.md` 与 `asset-survey-contract.md`（AS-01…AS-30，`tools/as_validate.py`）；镜头构图判据见 `shot-grammar.md`；多 Scene/多机位见 `multicam-edit.md`；AI全帧视觉流程见 `ai-frame-review.md`；已知问题/外部证据/WeKnora 对齐见 `known-issues-and-research-20261120.md`；常见坑（71 条）见 `pitfalls.md`；交付清单见 `delivery-checklist.md`。

版本与变更：当前白模 Skill 为 **2.8.0**（见 `skill/bm-skills/VERSION.json`）；Python/MCP 工具包版本由 `pyproject.toml` 与 MCP `serverInfo` 独立管理。

## 安全与证据

- 源视频、8 份原件、L3 工程一律只读；计划与尺寸写入**新** `.blend`，输出路径已存在即拒绝。
- 切镜检测只产候选：切点必须逐帧人工核定。
- `view_video_frame` 用 `select=eq(n,N)` 精确取帧，不依赖帧率换算。
- 对比片统一为**上白模、下原片**（2026-11-18 用户修订）；验收原件保留不改写。
- `frame_review.py` 生成每个解码帧的无损对照图并核对AI审阅覆盖/证据哈希；`audit_triplet` 检查帧率/帧数/时长、拼接尺寸、音频和片尾黑帧；AI完整审阅与用户视觉签收仍分开；`audit_package_folder` 检查扁平结构、`.blend1`、快捷方式、blend 魔数与命名。
- 技术审计只报可机检字段；AI全帧审阅完整性与视觉签收是两个状态；视觉质量保持 `pending_user_review`，直至用户签收。
- 样片里的 `*对比.mp4` 是参考成品，不是可复刻的源片；端到端验收必须由用户指定独立源视频。
