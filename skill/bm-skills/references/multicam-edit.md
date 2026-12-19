# 多机位与剪辑衔接

本文总结多机位渲染、Action Slot、尺度调整、暗场和输出审计的通用规则。项目镜头、版本、路径、测试结果和软件版本由当前配置提供。

## 1. 同一 Scene 的 marker 切机位

为每个 marker 绑定目标 camera，并在切点前后各抽查至少一帧输出像素。不要仅凭 handler 日志或晚一帧的 `scene.camera` 状态判断切换。

## 2. 逐 Scene 批渲染

传入目标 Scene 名称，并为每个 Scene 使用独立输出目录和帧范围。不要只修改 filepath 后继续渲染当前活动 Scene，也不要让多个 Scene 共享可能覆盖的路径。单帧 `write_still` 的帧号需由循环显式生成，动画渲染的输出编号按当前 Blender 版本核对。CLI 参数顺序按项目脚本契约固定并在小样本验证。

## 3. Action Slot

给对象复用 Action 时显式创建或绑定正确 slot，批处理断言 `action_slot is not None`。多 Scene 共享同一 rig 时，确认是否应使用一条覆盖全片的 Action 和不同帧区间。不要按假设逐 Scene 替换 Action。

## 4. 角色尺度

角色尺度修正绑定当前 asset hash、Blender 版本、mesh 身高、脚底位置和相机设置。任何 armature scale、apply scale 或场景缩放都会影响 root 位移、IK 目标、脚锁和相机眼高，修改后需重新测量和复核。不要用缩放掩盖未解决的外部几何真值。

## 5. 暗场与曝光

先明确项目对“黑场”还是“可判读暗场”的要求。灯光、world、曝光、颜色管理和阴影设置需逐项绑定。曝光关键帧的插值方式必须验证，暗段至少抽查亮段末、暗段首和暗段中输出像素。不要仅改灯 energy 就宣称场景变黑。

## 6. 检查清单

- marker 切点前后输出像素与目标 camera 一致。
- 每 Scene 单独目录，避免静默覆盖。
- Action Slot 已绑定，共享 rig 的 Action 策略已记录。
- 改 scale 后重测脚、root、相机和 mesh。
- 暗场抽查逐帧亮度和轮廓，符合项目配置。
- 审计使用最终输出像素、帧哈希和时间轴回读。
