# L3 Motion Adapter 归档记录

**状态：archived / experimental / not default production**  
**归档日期：2026-11-23**

## 归档范围（原文件保留在原路径，避免破坏历史调用）

- 契约说明：`adapter-reference.md`
- Linux/通用适配工具：`../../tools/l3_motion_adapter.py`
- Windows 包装器：`../../tools/l3_motion_adapter_windows.py`
- 关联 Schema：`../../schemas/l3-motion-observations.schema.json`、`../../schemas/l3-motion-review.schema.json`、`../../schemas/l3-motion-run.schema.json`、`../../schemas/l3-bone-map.schema.json`
- L3 烘焙脚本（外部插件路径）：`../../../../blender_addon/whitebox_video/scripts/l3_motion_bake.py`（若该路径不存在，以项目插件仓库中的同名脚本为准）

## 归档原因与边界

Adapter 能约束输入观察、骨骼映射、外部求解数据导入和技术烘焙；它不是完整的单目动作求解器，也没有证明能将真实参考视频直接稳定地转成当前 L3 Rigify 控制器动画。已有 251 帧 OpenVINO 观测与 3 帧合成 L3 烘焙证据不能组成端到端生产验证。

现行生产流程改为指定 L3 上的人工/半自动制作；本机 OpenVINO 仅作观测辅助。原 Adapter 文件不删除、不改写历史运行证据；将来恢复前必须独立验证来源视频、映射、接触、烘焙重开和 Q1 全帧审核。
