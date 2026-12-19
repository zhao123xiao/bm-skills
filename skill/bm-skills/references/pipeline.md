# 白模执行流水线

本文描述可复用的执行顺序和配置边界。Blender、Python、ComfyUI、模型、源视频、输出目录和设备都必须由当前任务的显式 `--config` 提供。任何工作站路径、版本或历史耗时都不是默认值。

## 1. 配置与输入

配置至少包含源媒体和 SHA、帧数/PTS/time_base、镜头表、资产/L3 身份、Blender 版本、工具版本、渲染设置、输出目录、缓存位置、磁盘预算和授权状态。运行前检查路径存在、哈希匹配、输出目录/写锁可用、空间足够和任务未重复提交。

## 2. 顺序

1. 锁定原片和帧包。
2. 完成 M0 测绘与场景清单并通过结构/输入校验。
3. 根据批准的相机计划在派生工程中构建场景。
4. 完成环境、资产、相机、灯光和遮挡的 Q0 逐帧审核。
5. 在指定 L3 派生副本中制作角色 blocking、动作和接触。
6. 保存、关闭、重开工程并执行 Q1 逐帧审核。
7. 以源片同帧制作白模视频、上白模下原片对照和可重渲染工程。
8. 分别回读媒体、帧数、PTS、音轨、输入/输出哈希和审核状态。

每一步的结构验证、技术通过、视觉状态和用户签收分开记录。

## 3. Headless Blender

使用当前配置中的 Blender 可执行文件和派生工程。命令参数中显式传递目标 scene/shot、配置和输出目录。禁止从环境变量、历史工作区或文件名猜测输入。保留 stdout、stderr、退出码、工程 SHA、脚本 SHA 和结果回执。

## 4. 渲染、缓存与恢复

中间帧按项目配置保存一套可恢复序列。缓存绑定精确输入字节、工程/场景依赖、工具/版本、渲染设置和帧身份。候选变更影响任一依赖时使相关缓存失效。不可覆盖的回执按首次运行或绑定相同候选的只读复用处理。

## 5. 失败与交付

脚本或 validator 非零退出、输入覆盖不足、哈希不符、时间线错误和输出缺帧均 fail closed。技术回读成功不能放行 Q0/Q1。最终视觉签收由用户完成，项目证据写入获准知识库。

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
