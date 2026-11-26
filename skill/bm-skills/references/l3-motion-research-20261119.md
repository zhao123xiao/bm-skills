# L3 动捕研究决策与证据（2026-11-19）

## 1. 资料归并与取舍

| 原件 | 采纳 / 纠正 |
|---|---|
| `/mnt/d/3D-test/L3-Motion-Adapter-调研与验证交接-20261119.md` §§1–10 | L3 身体范围、资产与环境基线、候选模型和统一比较流程。旧 smoke 与 `2 passed / 4 failed` 是历史快照，不代表当前结果；原记录的 smoke 目录已不在原路径，本轮另外复跑。 |
| `/mnt/d/3D-test/HANDOFF-动捕调研-20261119.md` §§0.5、4–8、10 | 采纳分段观测/相机/时序/接触思路、体型与坐标变换、手臂疑点。修订 A 的 XPU 条件优于旧“本机无 XPU”；不照搬未知 checkpoint 的 349/491 维数，不按粗 3D 让 `make-motion-plan` 通过，不采用 20 帧抽检或旧 4.5 脚底值。 |
| `/mnt/d/3D-test/out/XPU_RESEARCH.md`、`/mnt/d/3D-test/out/HANDOFF.md`、`/mnt/d/3D-test/out/report.md` | 区分代理 benchmark、真实 checkpoint、模型候选目录与落盘资产；OpenVINO / XPU / CPU 分工和完整测量见 [本机后端证据](local-motion-backends-20261119.md)。不使用“未找到 Blender”作为现状；不套通用 5 mm、2 mm/帧、12 ms 等示意指标作为本片硬门。 |
| `motion-capture-research-evidence-20261119.json`、`/mnt/d/3D-test/out/models_catalog.csv` | 研究入口和候选目录，不是权重、许可/来源核准或生产通过证明。上游版本、模型、数据等条款按 commit/权重逐项复核。 |

## 2. 候选如何参与，不预设赢家

| 层 | 候选 / 对照 | 本机状态及不可替代项 |
|---|---|---|
| 每帧观测 | YOLOv10m + ViTPose-L → 对照可选 OMZ 粗 3D；下一候选 RTMW3D-L/X（RTMPose3D） | 前者本轮 OpenVINO GPU 运行原片 251 帧；RTMW3D 未验证落盘/运行。都不是世界相机、绝对尺度或接触。 |
| 视频时序人体 | MotionBERT / VideoPose3D 作轻量 baseline；ExMR、GVHMR、WHAM 作时序/重力/接触候选，FlowHMR 作模块/生成先验研究 | 未在本机验证真实模型，不能从 XPU synthetic OP 或其他机器结果推出可运行；同一批帧对比，不用生成先验填入不可证实动作。 |
| 人体—相机—场景 | TRAM、Human3R、FlowHMR/VGGT 作研究参考 | 不搬整栈。移动镜头不可套静态相机；用获批场景锚、投影、姿态与遮挡证据互检。 |
| 特殊输入/表示 | GEM-X/SOMA-X：Native77 与模块拆分；PromptHMR：多人关系；MAMMA：同步标定多视角参考 | 均未本机验证；多视角不能作为单目平替。CUDA/Warp 或限制权重须逐模块确认，不作为默认路线。 |
| 重定向/接触 | SOMA Retargeter、Contact-Aware Retargeting、MoCapAnything 作为方法参考；本机先做 CPU 几何、FK/IK、接触与 Blender QA | `tools/pipeline_core.py --selftest` 只覆盖随机/合成数学用例；未接入完整 L3 求解链。Kimodo/ARDY/MotionBricks 属先验/研究，不是实拍重建通过。 |

候选先以相同解码帧、尺度、显示/像素坐标、人物身份、镜头对照运行。对短片确认输出语义和失效类型后扩展全片；按行报告覆盖、丢人/遮挡、重投影 p50/p95/最坏帧、切镜错误、支撑和交互、性能与内存，**不可用平均值掩盖单帧硬失败**。许可已限定个人非商业研究；仍逐项核对代码、checkpoint、人体模板和数据集条款，未核准不混入可再分发训练数据。

## 3. 当前证据与优先级

本轮原始日志保存在 `/mnt/d/3D-test/whitebox-skill-work/bm-l3-validation-20261119`。Rig SHA-256 `4d83ea9cedf7cebb7bed544457231d425be679c07bc7bfba1aeaaf43daa0d948`，Blender 5.2.4，只读回读 706 骨，evaluated mesh 高约 2.42266 m；这些是本文件/姿态/版本值。莫比亚斯源片实际文件名为 `暗夜博士·莫比亚斯-CDL薛欢乐-04.mp4`，SHA-256 核对一致，本轮验证 **251** 个源 PTS/解码像素哈希（`1/15360`）；随后也完成 251 帧候选观测推理，**不是 251 帧 L3 动作求解/验收**。从源片前 3 帧抽取的连续衍生短片测试了 OpenVINO GPU 检测/2D/OMZ 解码；3 个观测行，2 帧有粗 3D，3 帧身份未核，最终 blocked。`pipeline_core.py --selftest` 通过，不计入 Blender/L3 集成。 完整原片观察共 **178 帧有粗 3D（含 1 帧多人歧义）、30 帧只有 2D、43 帧未检测**，48.58 s（单次全流程 wall time，不等于模型基准）。对 251 帧的 overlay/hash 检查全覆盖，但身份与接触仍未核，不能据此训练或烘焙。详细镜头分段、证据链接及回归见该目录的 `REPORT.md`。


**本轮新发现：**对原件做左右臂小扰动 A/B，Blender 5.2.4 的 `IK_FK=0` 响应 `hand_ik`，`IK_FK=1` 响应 `upper_arm_fk`；旧文档写反，不能据旧结果判定 DEF 链坏。见 [L3 人物 §3.2.1](character-l3.md#321-上臂排除fk-天生不驱动的误判)。另外用 3 帧**合成 root-only 动作**在 L3 派生工程实测 Action Slot 烘焙、保存重开、三条 F-curves 每条 3 键及 evaluated mesh 位移。此动作不是源视频动作，未做全身体、接触、碰撞或视觉验收。

1. **P0 身体控制门**：以已确认的上臂 IK/FK 模式为基准，继续在真实工作副本验证多轴、关节范围/极向、端点/渲染、接触和保存重载；需驱动而仍不可用的通道不能批准。去掉“只因骨名存在就映射”的路径。
2. **P1 逐镜动作求解**：先把相机、世界尺度/地面、时序和接触证据绑定到同一源索引；先用当前 OpenVINO 基线和人工解算，以最小身体子问题验证空间变换，之后才对照 RTMW3D 等。若必须比较 XPU，先持正式权重做单模块基准，不试图直接迁完整 FlowHMR。
3. **P2 完整 L3/QC**：跑完整身体控制、根轨迹、支撑/手接触、碰撞、遮挡及重投影；所有源帧分别输出环境/角色状态和最终复核；技术、视觉、用户签收及训练可用各自记录，不相互替代。
