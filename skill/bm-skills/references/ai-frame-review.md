# AI 全帧审阅协议与兼容说明

> 正式记录按 `schemas/ai-frame-reviews-v1.2.schema.json` 执行。候选、源片角色清单和证据绑定见 `references/candidate-review.md`。Q0/Q1 分别准备、逐帧审核、校验。
>
> `schemas/ai-frame-reviews-v1.0.schema.json` 是旧协议归档。旧 v1.0 将任何 P0/P1/P2 deviation 或 unknown 全部视为阻断；不得把该旧 all-or-nothing verdict 直接用作 1.3.0 Q0 的 5% 场景容差判断。

## 工具职责

`tools/frame_review.py prepare`：

- 默认分别对源片和对应白模渲染逐帧解码；有冻结回执时可用 `--source-package` 加 `--source-package-sha256` 复用 M0 原生原帧（非候选/非审核结论）；验证帧数、PTS 时间对齐、原始栅格尺寸一致；不重采样；
- 生成上白模/下原片的逐帧 PNG、每帧 manifest、图片哈希和 AI 审核提示；
- 通过 `--gate Q0_scene` 或 `--gate Q1_character` 将审核门写入 manifest。

正式候选流程在 `prepare` 命令加 `--formal`，并提供 `--gate`、`--candidate-id`、`--scene-state`；Q1 还须提供 `--actor-scope`。缺项会在媒体探测和帧提取前失败。未加 `--formal` 的旧式准备仍可用于历史回读，但会在开始工作前输出“未绑定候选、不能正式交接”的诊断，并把该说明写入 `AI_REVIEW_INSTRUCTIONS.md`。此兼容入口不改变源片与白模必须保持相同原生栅格/SAR、不得缩放或补边的要求，也不阻止读取已有旧包。

`tools/frame_review.py validate`：

- 逐项检查帧覆盖、source index/shot 对应、源/渲染/对照图路径与 SHA-256、Schema 结构，以及已填相对误差与容差的算术一致性；
- 正式 1.2 与历史 1.1 均汇总 `pass_within_tolerance / pass_with_predictions / needs_repair / review_incomplete`，允许如实记录在项目目标内的量和有依据的预测；
- **不判定图片是否真的视觉匹配、不替 reviewer 测量几何真值或选容差，也不设置用户的 `visual_pass`。**

## 逐帧审阅纪律

1. 以 manifest 为准，逐一查看目标 Q0 或 Q1 的全部解码帧。联系表只能导航；不得用抽帧替代。
2. 任何 issue 必须引用源帧索引/PTS、类别、证据图/区域和差异说明；跨帧动作可使用连续帧解释，但每帧仍需有记录。
3. 遮挡、低置信度、不可观测的内容应区分 `predicted_continue` 与无法负责推断的 `unknown`。有依据的预测可以继续并披露；unknown 不得标成 aligned。
4. Q0 忽略颜色/材质/纹理，审核场景几何/相机/相对尺寸/资产/光线/阴影/可见性；Q1 审核指定 L3 角色动作，不套用场景尺寸的 5% 公式。
5. 5% 是适用于 Q0 可比较场景量的项目目标；统计值本身不构成真实隐藏几何的真值证明。详细口径见 `references/q0-q1-review.md`。
6. 全帧覆盖/哈希通过只证明证据完备且未被替换，不证明 AI 判断正确。最终逐镜视觉签收只能由用户完成。

## 旧 v1.0 文件

旧版清单继续用对应的 1.0 或 1.1 格式复核。正式 1.2 回执由绑定候选的准备清单生成。
