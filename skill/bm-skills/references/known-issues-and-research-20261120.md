# bm-skills 问题台账、WeKnora 对齐与外部证据（2026-11-20）

> 本文件是 2026-11-20 只读审查与定向调研的追溯记录。外部模型未在本机运行；没有启动 WSL 模型服务。所引用的论文/官方文档证明的是其明确研究或软件功能，不等于已在本项目 L3 Rig 上验证。
>
> 当前整理后版本：`bm-skills 1.1.2`（基于 1.1.1 的小范围修订，2026-11-20）。本文件中“已修复”只表示代码/静态 smoke 的范围；pytest 与 Blender 端到端回归没有在本轮运行。


> **Q 编号历史说明（Skill 1.3.0）**：本文为 2026-11-20 历史审查记录；当时的 Q0/Q1 字段含义不覆盖 1.3.0。当前 M0/Q0/Q1 定义见主 `SKILL.md` 与 `q0-q1-review.md`。

## 1. 证据等级与采纳纪律

| 等级 | 证据 | 可支持什么 | 不可支持什么 |
|---|---|---|---|
| A — 项目原始实测 | 本机命令、原片/资产哈希、Blender/模型日志、逐帧输出、可复现脚本 | 明确范围内的本机事实 | 未测镜头、其他版本或端到端通过 |
| B — 论文实验 | 同行评审论文及其数据集、指标、消融 | 方法在论文所述数据/指标上的表现 | 当前源片、当前 Blender、当前 L3 直接可用 |
| C — 官方软件/API 文档 | 软件正式功能和参数语义 | 如何使用/软件承诺的行为 | 动画语义正确、项目验收通过 |
| D — 可复核开源案例 | 代码、样例输入输出、测试说明可访问 | 案例展示的实现形态 | 独立验证、量化精度或本项目兼容 |
| E — 经验文章/厂商案例 | 访谈、教程、厂商演示 | 产生候选流程或启发 | 生产级真实性或普适硬规则 |
| F — 项目推断 | 从证据推出但未直接测量 | 研究假设、待验证方案 | 不得写入硬门、不得冒充实测 |

任何被反哺到 skill 的数值/门槛必须同时保存来源、适用条件、方法、单位、不确定度和验证状态。论文 benchmark、公开 demo、本机模块 smoke、当前 L3 实测必须分栏；不能将它们写成同一种“通过”。

## 2. WeKnora ZIP 清点与版本裁决

### 2.1 输入与清点结果

输入：`C:\Users\赵晓晓\Downloads\knowledge-files-1795141037322.zip`（WSL 可见路径 `/mnt/c/Users/赵晓晓/Downloads/knowledge-files-1795141037322.zip`）。只用 Python `zipfile` 直接读取，没有解压到项目目录。

- 45 个 Markdown 文件，解压后合计 607,272 bytes。
- 10 组是 SHA-256 完全相同的重复副本：`art-direction.md`、`blender-headless.md`、`camera-movement.md`、`character-l3.md`、`craft.md`、`lighting.md`、`multicam-edit.md`、`scene-match.md`、`shot-grammar.md`、`spec-map.md`。重复副本主要是带 `bm-skills 0.8.1 -` 前缀与无前缀文件。
- ZIP 同时混有旧版 skill 快照、WeKnora 知识库副本、清洗报告、审计报告和实测摘要；**45 个文件不是 45 个独立来源，也不是当前发布包**。
- ZIP 中含 0.8.1 快照；无前缀的 `SKILL.md` 是更早内容。整理前正式版 `/mnt/d/3D-test/whitebox-plugin/skill/bm-skills` 为 1.1.1，且已有 Adapter、PTS/frame hash、schema、L3 门禁和研究说明。旧快照不得覆盖正式版。
- ZIP 自述的清洗报告与语料索引来自不同时间/阶段：重复数、归档量和 manifest 条数不同。没有底层 `cleanup_manifest.json`/全语料，所以只能标记“阶段口径不一致，待对源库追溯”，不能选一个总数作为最终事实。
- ZIP 内部审计声称知识库文档同步状态在不同日期发生变化（曾有解析完成，也有 pending/processing/disabled）；这是历史状态，不应写成当前 WSL 服务状态。

### 2.2 有价值内容及采纳状态

| 主题 | ZIP 中记录 | 当前正式版裁决 |
|---|---|---|
| Blender 多 Scene、Action Slot、headless 输出核验、Sensor Fit、evaluated mesh 测量 | `本地实测-问题与修复.md` 与 0.8.1 文档的实测摘要 | 只保留带 Blender 版本/资产哈希/可回查日志的结论；不能只凭摘要外推其它版本 |
| Q1–Q5 技术门、Q6 逐帧视觉记录、unknown 不算 pass | 0.8.1 `frame-audit.md`、`251帧诊断有效性审计.md` | 1.1.1 已吸收/扩展；门禁阻断问题，不代表自动修复问题 |
| L3 4.5 的身高 2.315m、sole 0.114m 及旧 IK/FK 方向 | 0.8.1 `character-l3.md` | 只能作为该版本历史数据；不能用于 5.2.4。5.2.4 上臂方向以本机 A/B 为准 |
| 通用步长、身高、门宽、像素容差 | 旧研究表/contract | 仅作假设/候选 prior；项目硬门必须由当前片锚点、误差和批准 profile 激活 |
| 多阶段调研/清洗统计 | `调研语料索引.md`、`数据清洗报告-20261118.md` | 两种统计口径并列记录，等待原始 corpus manifest；不合并或补造总量 |

### 2.3 数据清洗规则

1. 精确重复通过 SHA-256 判定；近似内容只报告相似度，不自动删除。保留的历史副本需标 `archived/superseded`，不能与正式入口并列。
2. 每条研究结论附 `source_id`、文件/URL、发布日期/抓取日期、来源类型、证据等级、适用条件、直接支持与不支持的结论、skill 落点和验证状态。
3. 文件存在 ≠ 可加载；可加载 ≠ forward 成功；forward 成功 ≠ 时序/尺度/世界坐标正确；求解成功 ≠ Rig retarget 正确；烘焙成功 ≠ 视觉/接触验收通过。
4. 保留反例、失败日志、被否决结论和版本差异，不把它们清洗掉；只将过期断言从“当前规则”降级为历史记录。

## 3. 已确认问题台账

| ID | 严重度/状态 | 问题与证据 | 影响 | 建议/处理 |
|---|---|---|---|---|
| L3-001 | P0 — 本轮代码已修复，pytest 待跑 | `inspect_l3_motion_rig.py` 输出 `deform_bones` 为字符串数组；Adapter 原逻辑按 `{name:...}` 对象数组读取。此前缓存日志出现 `string indices must be integers, not 'str'`。旧测试 fixture 用空数组，漏掉真实形状。 | 有真实 deform bones 时，Rig map 校验/solved import 会阻断。 | Adapter 现兼容字符串与旧对象两种格式，并对非法 entry fail-closed；新增两种格式回归测试。仅用实际保存的 Rig 报告做了 Python 静态调用 smoke：160 个字符串条目可通过结构校验；**没有跑 pytest/Blender**。 |
| L3-002 | P0 — 未解决 | 当前没有已验证的单目视频→此 L3 Rig 的全身 retarget solver；`make-motion-plan` 明确只产出 blocked envelope。 | 观测不是动作，不能完成源片 L3 交付。 | 先定义分层求解接口与最小可证子问题；不得把诊断求解伪装 `bake_ready`。研究方法见 §4，均非当前 L3 实测。 |
| L3-003 | P0 — 未解决 | 单目 camera/world/root/公制尺度没有本片锚点闭环；外部模型输出的 root-relative 或 world-relative 坐标不能自动当项目米制真值。 | 角色漂移、场景尺寸和镜头补偿互相混淆。 | 保存内参/外参/尺度分离的数据；以静态场景锚、多视图或项目批准已知尺寸标定；不足时用 `relative_only/unknown`。 |
| L3-004 | P0 — 未解决 | 251 帧观测包含 2D、粗 3D、漏检/歧义；身份和接触没有全部核验。黑场/低照度中“检测不到”不能推成“人不存在”。 | 错人跟踪、补造姿势、错误接触标签。 | 按帧状态区分 visible-but-missed、occluded、dark-not-observable、absent（只有有证据时）；unknown 仍阻断正式 bake。 |
| L3-005 | P0 — 未解决 | 足部/掌面接触尚未从图像证据转成世界锁定目标与网格几何 QA。 | 足滑、穿地/穿墙、悬空、手掌假接触。 | 单独维护接触事件/置信度/区间；IK target 用场景空间变换；检查 evaluated mesh、接触面法线/间距/滑移，非只看 IK 骨或 `root.z`。 |
| L3-006 | P1 — 未解决 | 当前 Blender bake 只支持 PTS 等间距且与 Scene FPS 匹配；VFR 即使 frame index/hash 齐全，也没有经过验证的非线性时间映射。 | 帧正确但播放时长/采样时刻错误。 | 使用显式 `source_pts -> Blender frame/time` 映射，按原 time_base 验证；未实现前 VFR fail closed。 |
| L3-007 | P1 — 未解决 | 已有 3 帧合成 root-only 烘焙/保存重开证据，不是真实 251 帧源片动作；Mobius 求解缓存使用诊断先验且有 75 帧不可观测预览姿势。 | 容易把工具链 smoke 当动作通过。 | 产物名、报告状态明确 `synthetic/diagnostic_not_for_training`；真实源片全身烘焙与合成测试分别报告。 |
| L3-008 | P1 — 文档已标出，细节仍需统一 | L3 尺度值按 Blender 版本/资产/姿态而异：4.5.16 记录 2.315m/sole 0.114m；5.2.4 记录约 2.42266m/0.00732m。旧 `craft.md`/排错表存在容易照抄 2.315m 的表达。 | 角色缩放、地面补偿和相机尺度可能用错。 | 本轮把 `craft.md` 旧公式明确降级为 4.5.16 历史例子；通用流程只用当前 `inspect-rig` 实测。保存版本+asset hash+pose+scale。 |
| L3-009 | P1 — 未解决 | Rig `validate-bone-map` 只做结构/资产身份检查，不能证明扰动可驱动、控制空间正确或保存重开结果正确。 | “骨名存在”被误当“映射已验证”。 | 每个 motion channel 保存 baseline/single-axis/组合响应、世界空间、单位、可达域、IK/FK、变形和重开证据；批准 map 与结构 validation 区分。 |
| L3-010 | P1 — 未解决 | 烘焙报告的逐帧 `technical_pass`/最低 Z 是有限技术检查，不能代表关节、轮廓、接触、碰撞、遮挡或源帧语义通过。 | QA 状态过度解读。 | 分项列测量、误差、阈值来源、unknown；独立重开 blend 与源帧逐帧审阅。 |
| DOC-001 | P2 — 已修正文档 | `SKILL.md` 1.0.1 说明中重复引用 `l3-motion-adapter.md`。 | 路由/维护噪声。 | 删除重复引用。 |
| DOC-002 | P2 — 本轮已对齐 | `craft.md` 中 2.315m、0.114m 与缩放公式原呈现较像通用常量。 | 与 5.2.4 测量冲突。 | 明确标注仅为 4.5.16 历史示例，当前尺度只用本次实测。 |
| KB-001 | P2 — 部分信息缺原始 backing | ZIP 的清洗报告/语料索引报告的重复、归档、manifest 总量不一致；缺原始全库 manifest。 | 无法审计整个语料“0 冲突/0 重复”。 | 只采纳当前 skill 源文件或有原始证据的条目；待用户提供源 KB manifest 才能做全库 hash 复核。 |
| KB-002 | P2 — 已按历史快照隔离 | 45 篇含 0.7/0.8.1 快照、重复文档、研究摘要和清洗报告，时间状态混杂。 | 直接复制会带回旧 IK/FK、尺度和固定阈值。 | 按 §2 历史/重复/当前映射；旧内容仅追溯，不覆盖当前 1.1.2。 |
| AI-001 | P2 — 研究结论 | AI 几何生成、单图相机/人物方法只覆盖局部问题。 | 把生成内容误当比例、拓扑、相机或姿态真值。 | 仅进入 `candidate/blockout`；资产锚定、投影、拓扑、接触及人工审阅通过前不得改成 approved。 |
| SYS-001 | P1 — 未解决/能力边界已披露 | 主流程将 Q1–Q5/Q6 作为总门禁，但相机/尺度拟合、全身 pose residual、contact mesh/滑移、ROI 光照仍依赖人工/外部工具；`frame_review.py` 只准备/校验 coverage 和哈希，不会自己进行视觉判断。 | 门禁较完整，但工具覆盖不能被误读为自动完成全部检查。 | 每项验收显示 `automated / human / external solver / not implemented` owner、输入、数值、证据、失败/unknown；AI reviewer 记录身份及模型但不能自证已看图。 |
| SYS-002 | P1 — 方法约束已写，需持续守门 | 资产测绘和制作帧契约较重，存在把参考数值、A/B/C 级行业规则或研究阈值误写为项目硬标准的风险。 | 对不同视频、比例、帧率或镜头风格过度约束。 | 只有来源硬条款或当前片批准 profile 能启用阻断阈值；prior/default 只警告并记录不确定度。 |
| SYS-003 | P2 — 用户流程约束 | 用户当前明确规定 WSL 下不启动任何模型；通用文档示例仍含 OpenVINO/XPU 运行命令。 | 后续代理可能误把 skill 示例当作当前运行授权。 | 本项目当前任务需服从用户硬约束；运行示例不构成授权。模型/推理动作需在用户明确解禁后再执行。 |

## 4. 外部研究与实战证据（L3 优先）

> “论文真实实验”不是“当前机器真实执行”；代码有 demo 也不是本机已兼容。优先级按对当前阶段的直接相关性与证据可查性排序。

| 来源 | 类型/真实执行证据 | 可反哺结论 | 明确边界 | 置信度 |
|---|---|---|---|---|
| [GVHMR — World-grounded Human Motion Recovery via Gravity-view Coordinates](https://arxiv.org/abs/2409.06662), 2024；[作者实现](https://github.com/zju3dv/GVHMR) | 论文数据集实验 + 作者公开代码/demo | 单目人体运动上游应分离相机运动、重力/世界坐标和全局轨迹；可研究作为 candidate solver 输入 | 不产生当前 Rigify 控件曲线；不能替项目锚定米制尺度/接触，也未在本机或 L3 运行 | B，高（方法证据） |
| [WHAM — Reconstructing World-grounded Humans with Accurate 3D Motion](https://arxiv.org/abs/2312.07531)（CVPR 2024） | 论文评测 | world motion、相机、地面关系应共同估计；可以研究 root/world 与脚接触候选 | 不能把论文人体模型输出当 L3 FK/IK；不证明手掌接触或 L3 网格无滑移 | B，高（方法证据） |
| [PhysCap — Monocular Human Motion Capture with Physical Awareness](https://arxiv.org/abs/2008.08880), 2020 | 论文实验 | 逐帧姿态估计需另加物理/地面约束；接触应是独立可审计层 | 不是 Rigify retarget 方法；不应复制其人体模型或阈值 | B，高（方法证据） |
| [Pose2Sim](https://github.com/perfanalytics/pose2sim) 与[文档](https://pose2sim.readthedocs.io/) | 开源多相机工作流、代码/文档 | 标定、同步、三角化、滤波、运动学是 3D 重建的一组先决阶段 | 多机位方案不等于本项目单目可用；仍非 L3 控件求解 | D，中高（工程参考） |
| [Blender NLA Bake API](https://docs.blender.org/api/current/bpy.ops.nla.html) 与 [Rigify 手册](https://docs.blender.org/manual/en/latest/addons/rigging/rigify/index.html) | 官方软件/API 文档 | 可把评价后的约束动画烘焙到 F-Curves；需明确 Visual Keying、Action/slot 和重新打开回读 | 软件支持的功能不证明当前资产动作语义正确或 QA 通过 | C，高（功能边界） |
| [Autodesk MotionBuilder Characterization/Retargeting](https://help.autodesk.com/view/MOBPRO/2024/ENU/) | 官方生产软件文档（2024） | Character definition、control rig、effectors、pinning、plot/bake 可作成熟重定向工作流参照 | 不是 Blender/Rigify，也未验证当前 L3；只可借鉴阶段拆分，不能照抄其数值/API | C，高（软件能力）；L3 适用性低 |
| [FFmpeg ffprobe/framehash 文档](https://ffmpeg.org/ffprobe.html) / [formats](https://ffmpeg.org/ffmpeg-formats.html) | 官方文档 | 用 PTS/time_base/解码帧哈希保证时间与证据身份；PTS 本身不保证 downstream Blender mapping 正确 | 只能证明时间/身份线索，不能证明几何、动作或视觉正确 | C，高（证据链） |
| [OpenCV calib3d](https://docs.opencv.org/4.x/d9/d0c/group__calib3d.html) | 官方计算机视觉文档 | 分开管理内参、外参、畸变与投影；投影残差只证明几何一致性指标 | 单目绝对尺度和隐藏姿态仍欠定；不能只凭单一 residual 批准相机 | C，高（定义/方法） |
| [Single View Metrology](https://www.robots.ox.ac.uk/~vgg/publications/1999/Criminisi99/criminisi99.pdf), 1999 | 同行评审论文 | 单视图测量需平行线、消失点、已知参照或明确场景约束；尺度先验必须带来源 | 不为当前视频提供已知门宽/人体高度，也不自动解除歧义 | B，高（几何原理） |
| [COLMAP / Structure-from-Motion Revisited](https://openaccess.thecvf.com/content_cvpr_2016/html/Schonberger_Structure-From-Motion_Revisited_CVPR_2016_paper.html), CVPR 2016；[COLMAP](https://colmap.github.io/) | 论文实验 + 可运行项目 | 若镜头有纹理/视差，可作为相机/场景候选；报告轨迹、匹配覆盖、残差及失败帧 | 低纹理、黑场、动态人和弱视差会限制结果；SfM 通常需尺度锚；不产 L3 动作 | B/D，中高（条件性方法） |
| [TripoSR](https://arxiv.org/abs/2403.02151), 2024 | 论文评估 + 公开代码 | 单图物体网格可作快速道具/几何 blockout 候选 | 目标是对象重建，不是完整场景/相机/尺度/动作；拓扑和 hidden surfaces 不是真值 | B/D，中高（限定任务） |
| [RGBMocap](https://github.com/toyxyz/toyxyz_RGBMocap) | 公开项目/demo，未核独立量化评测 | 可作为视频动捕、接触处理、骨架重定向产品流程的低置信度案例 | 未在本机或当前 L3 实测；README/demo 不能作为生产精度证明 | D，低至中（案例线索） |
| [Halon previs workflow interview](https://www.unrealengine.com/en-US/developer-interviews/halon-evolves-previs-with-unreal-engine) | 预演工作室访谈，厂商平台一手叙述 | 真实 previz 重视 blocking、镜头迭代和导演沟通，可支持场景/相机/走位联合迭代的流程原则 | 有厂商案例宣传属性；没有可用于本项目的逐帧精度 benchmark，也不是 AI 动作/相机重建证据 | E，中（流程启发） |

### 4.1 研究形成的工程结论

- 没有找到足以证明“单目视频 → 当前 L3 Rigify → 251 帧真实动作 → 足掌接触通过”的现成方案。
- 最可信路线是模块化：`2D/3D observation` → `camera/world/scale candidate` → `identity/visibility review` → `body pose/root solve` → `contact event + IK target solve` → `L3-specific map/calibration` → `bake` → `reopen + geometric/visual QA`。
- 如果上游模型只给 root-relative pose，就必须有单独的 root/world/camera 解算；不同表示不可直接混用。
- `foot contact probability` 不是 Blender 地面锁定；接触需映射成世界目标，再以 L3 evaluated mesh 和目标几何核验。
- AI 3D 资产生成只作为可编辑粗模的初稿：保留 source frame、遮挡/未知标记、尺寸参数、镜头投影和人工可编辑性；任何未知区域不要凭生成模型补成事实。
- 本轮检索到的强证据主要是“单图对象重建”论文与传统 previz 实务案例，**尚无被独立量化、可复核的 AI-only 3D 白模 production 案例证明可直接恢复当前项目的场景、相机与 L3 动作**。因此不把厂商演示或生成视频列为高置信规则；后续如发现有正式数据集、相机/几何指标及可编辑交付的案例，再补充评审。
- 多机位 SfM/标定是“有视差且环境纹理足够”时的候选；单目/低纹理场景中不应假定可恢复绝对尺度。

## 5. 本轮正式版对齐与清洗变更

本轮对正式版进行小范围、证据可追溯的更新：

1. 修正 `deform_bones` consumer 兼容性（字符串列表和历史对象列表），新增回归测试；用实际落盘 rig report（160 个字符串）做直接静态 smoke，未启动 Blender。
2. 更新 `craft.md`、`character-l3.md`、`staging-action.md` 和 `pitfalls.md`，将旧尺度/步态示例明确降为版本限定 prior；当前制作必须运行 rig 检查器。
3. 更新 `character-l3.md` 排错文字，不再将旧身高写成通用值。
4. 修正主 Skill 内重复交叉引用；增加本问题台账入口。
5. 该项解决**明确的格式契约 bug**，不表示 L3 end-to-end 通过。完整 pytest 未运行（当前默认 Python 环境未安装 `pytest`），Blender 与所有模型均未启动。

## 6. 待办顺序（受模型禁令约束）

### 可在零模型状态继续

1. 执行本轮新增的 deform-bones 字符串/对象两种格式回归用例（当前 Python 缺 pytest，尚未执行）；必要时补固定的真实 inspector JSON fixture。
2. 定义 camera/world/scale/contact/motion 四类上游数据契约和状态转移；避免 `diagnostic_bake_ready` 可误认 production `bake_ready`。
3. 修订所有 L3 固定身高/步长示例，统一标注 Blender 版本、asset hash、pose 与 measurement state。
4. 盘点 `solved.json`、review manifest、每次运行输入输出哈希、blocked 原因；保留失败日志而不把诊断 run 归档为 production。
5. 对 WeKnora 语料需索取或只读定位原始 source manifest，才可继续做全量哈希和内容级重复核验。

### 必须另行获得用户明确许可后才能做

- 启动任何 WSL 或 Windows 模型服务/推理。
- 安装模型运行依赖、下载权重、运行候选模型比较。
- 任何可能占用 GPU/XPU/NPU 的任务。

在禁令解除前，不安排或暗中触发上述任务。
