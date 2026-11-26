# 结构与工具契约

## 组件

- `blender_addon/whitebox_video/`：Blender 面板；创建独立工程、加载 L3 副本、应用 SCENE/CAMERA/MOTION 计划、写入交付分辨率。
- `mcp/whitebox_mcp/`：本机 stdio MCP 服务（12 个工具，Python 标准库 + FFmpeg）。
- `whitebox/core/media.py`：FFmpeg/ffprobe 分析核心。

## 安装

```powershell
# Blender 插件
# Preferences → Add-ons → Install from Disk → blender_addon/whitebox_video/__init__.py

# MCP（从 whitebox-plugin 根目录）
py -m venv .venv
.venv\Scripts\python -m pip install -e .
$env:WHITEBOX_BLENDER = "D:\3D-test\deps\blender-5.2.4\Blender Foundation\Blender 5.2\blender.exe"
```

`WHITEBOX_BLENDER` 是唯一版本来源；不要在文档里写死路径。L3 原件由更新版本 Blender 保存过，**先在副本上做"打开→姿态→渲染 1 帧→重开"四连**。

## 注册到各宿主

**Codex**（`config.toml`）：

```toml
[mcp_servers.bm_skills]
command = "D:\\3D-test\\whitebox-plugin\\.venv\\Scripts\\python.exe"
args = ["-m", "whitebox_mcp.server"]
cwd = "D:\\3D-test\\whitebox-plugin"
startup_timeout_sec = 30
tool_timeout_sec = 900

[mcp_servers.bm_skills.env]
WHITEBOX_BLENDER = "D:\\3D-test\\deps\\blender-5.2.4\\Blender Foundation\\Blender 5.2\\blender.exe"
```

Skill 目录复制到 `%USERPROFILE%\.codex\skills\bm-skills\`，新会话用 `$bm-skills` 调用。

**Claude / 其它宿主**：把同一命令注册为 `bm_skills` 的 stdio MCP；skill 目录放到宿主的 skills 路径（如 `~/.claude/skills/bm-skills`）。skill 正文与本文件对宿主保持中立，只有本节的路径示例是宿主相关的。

**DSH**：MCP 走同一 stdio 命令；skill 放进本机 skill 目录后由 catalog 暴露。

## Plan JSON

**SCENE**（每个 `scene_id` 一份）：

```json
{
  "scene_id": "scene_001",
  "objects": [
    {"name": "WB_Back_Wall", "shape": "CUBE", "location": [0, 2, 2], "scale": [6, 0.2, 4]},
    {"name": "WB_Doorway", "shape": "CUBE", "location": [2, 1.8, 1.1], "scale": [1.1, 0.15, 2.2]}
  ],
  "lights": [
    {"type": "AREA", "energy": 650, "size": 3.5, "location": [-2, -3, 4], "look_at": [0, 0, 1.2]}
  ],
  "match": {
    "scale": {"status": "surveyed", "reference_object": "door_opening", "reference_mm": 900,
              "width_m": 1.26, "delta_mm": 17, "camera_height_m": 1.52},
    "camera": {"solve": "blender_clip", "hfov_deg": 63.2, "sensor_mm": 36,
               "sensor_mm_source": "assumed", "rms_px": 0.42, "freedom": "translation"},
    "planes": {"world_locked": true, "camera_parented_objects": []}
  }
}
```

`match` 是**可选记录块**：`apply_blender_plan` 只读 `objects`/`lights`，忽略其它键。`scale.status=unknown` 时不得进入验收；`sensor_mm_source=assumed` 时报告须标"FOV 为假设"。字段与机检见 `scene-match.md` §6。

**CAMERA**：

```json
{
  "shots": [{"shot_id": "shot_001", "start_frame": 0, "freedom": "unknown",
              "focal_mm": "unknown", "focal_status": "unknown", "sensor_mm": "unknown",
              "principal_point": "unknown", "hfov_deg": "unknown", "sensor_mm_source": "unknown"}],
  "keys": [
    {"frame": 0, "location": [0, -7, 2.1], "look_at": [0, 0, 1.1], "lens_mm": 42},
    {"frame": 48, "location": [0.4, -6.3, 2.1], "look_at": [0, 0, 1.1], "lens_mm": 42}
  ]
}
```

每个 `shots[]` 可附逐镜字段 `freedom`、`focal_mm`、`focal_status`、`sensor_mm`、`principal_point`、`hfov_deg`、`sensor_mm_source`；未知证据明确写 `unknown`。旧计划缺少这些字段仍可由 CAMERA operator 应用，但检查结果将依据列为 `unknown`。唯一交付路径是先运行 `py -3 tools/camera_plan_check.py <camera-plan.json>`，再通过 MCP `apply_blender_plan` 以 `plan_type="CAMERA"` 应用同一计划到新 `.blend` 副本；该检查只验证结构和字段表达，应用成功不等于解算或 Q0 通过。

Blender 4.5 保存重开后，按对象各自的 `animation_data.action_slot` 在对应 `channelbag` 读曲线。实测中相机物体和相机数据共用一个 Action，位置与旋转属于物体 slot，`lens` 属于数据 slot。另用第二个焦距值（42 → 55 mm）可区分真正写入的焦距曲线和碰巧相同的静态值。

**MOTION**（骨名必须来自 `inspect_l3_rig().pose_bones`）：

```json
{
  "rig": "rig",
  "source": {"mode": "ai", "model": "<model-name>", "version": "<version>", "date": "2026-11-17", "prompt_or_input": "<evidence ref>"},
  "keys": [
    {"frame": 0, "bones": {"root": {"location": [0, 0, 0]}, "torso": {"rotation_euler": [0, 0, 0]}}}
  ]
}
```

示例中的 root、torso 须在本次 Rig 中确认是可用控制骨。普通 MOTION 修改目标对象的活动动作与 slot，先校验整份计划，复用共享 Action 时为目标制作副本。详见 `references/action-editing-evidence.md`。

## 工具契约（12）

| 工具 | 关键参数 | 返回 | 约束 |
|---|---|---|---|
| `inspect_video` | `video_path` | 元数据 + SHA-256 | 只读 |
| `suggest_shots` | `video_path`, `threshold` | 候选切点 + 镜头表 | 候选，非真值 |
| `view_video_contact_sheet` | `video_path`, `frames`, `start_frame`, `end_frame` | 图片 | 长片分段看 |
| `view_video_frame` | `video_path`, `frame` | 图片 | **帧精确** `select=eq(n,N)` |
| `inspect_l3_rig` | `reference_blend` | 骨骼、`WGT-*`、`forbidden_objects` | 只读 |
| `apply_blender_plan` | `project_blend`, `plan_type`, `output_blend`, `plan_path` 或 `plan_json` | 新 `.blend` | 输出必须新文件；`plan_json` 传 JSON 文本会自动落盘 |
| `apply_render_settings` | `project_blend`, `output_blend`, `width`, `height`, `percent` | 新 `.blend` | 尺寸偶数且短边 ≥1080 |
| `render_size_plan` | `width`, `height` | 精确比例偶数像素 + 对比片高度 | 计算，不写盘 |
| `audit_video_pair` | `original_path`, `whitebox_path` | 检查表 | 无对比片时用 |
| `audit_triplet` | 三条路径 | 检查表 + `exit_code` | 有对比片必须用它 |
| `audit_package_folder` | `folder`, `sample_id`, `labels?`, `archive?` | 检查表 | 只查布局与文件头 |
| `hash_standards` | `standard_paths` | 每条 SHA-256 | 防基线漂移 |

`exit_code`：`0` 全通过、`1` 有 fail、`2` 有 unknown。**`2` 不等于通过。**

## 审计脚本（非 MCP）

- `tools/as_validate.py` 复核历史 AS 数据。当前 M0 交接使用源帧包与测绘记录。
- `tools/frame_audit.py` 执行 T3/T5 的 Blender 检查子集，结果按接触窗、参考坐标和时间线起点读取。参数与示例见 `references/frame-audit.md`。正式的 Q0/Q1 逐帧审核和交接见 `references/candidate-review.md`。

## 样片限制

成对的 `*对比.mp4` 是参考成品，不是可复刻的源片。真实端到端验收必须由用户指定一条独立源视频。
