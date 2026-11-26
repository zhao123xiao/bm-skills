# L3 人物：绑定事实与安全操作

> 唯一合法角色 = `骨骼绑定.blend` 里的 `L3` + `rig`（+ 220 个 `WGT-*`）。禁用 `L4(待定)`/`L5(禁用)`、另建方块人、任何替代的外部人体；L3 自带的简化造型原样保留。
> §1–2 的 4.5.16 LTS 数值来自历史实测；5.2.4 对比明确单列。数值不是所有工程通用常量。

## 1 结构事实（先读这一张表）

| 项 | 实测值 | 含义 |
|---|---|---|
| 骨骼 | 706（DEF 160 / ORG 159 / MCH 167 / 控制骨其余） | 只 K 控制骨；ORG/MCH/DEF 禁止手 K |
| 集合 | 23 个（`Torso`、`Arm.L (IK)`、`Arm.L (FK)`、`Leg.R (IK)`、`Fingers`、`Face (Primary)`…） | 按集合选骨，不按名字猜 |
| 约束 | 384 根骨带约束：`COPY_TRANSFORMS 168`、`STRETCH_TO 144`、`COPY_LOCATION 82`、`COPY_SCALE 45`、`IK 8`、`DAMPED_TRACK 34` | 改 DEF 会被覆盖，必须改控制骨 |
| 控制器形状 | **220 个 `WGT-*`** | 不参与渲染，但**必须保留**，否则控制器不可见/不可选 |
| 网格 | 578 顶点 / 590 面 / 160 顶点组 | 权重已刷好，不要重绑 |
| 颜色属性 | `Attribute`（1 个） | 配色语义，不要删 |
| Action | `rigAction`（0 条 F-Curve；slot `OBrig`） | 复用它或新建，但必须设 `action_slot` |
| 绑定类型 | **Rigify**（159 根骨带 `rigify_type`） | 见第 3 节 |
| 文件内脚本 | `rig_ui.py` 文本块 | **打开文件时 Blender 默认不执行**（见 3.1） |

### 1.1 动捕范围和控制准入（先做副本实验）

- 目标为 root/髋、躯干/肩颈头、双臂与手腕/手整体、双腿脚；两脚支撑、可见滑步、手掌必要接触和身位关系属于验收，不要求 finger 逐节匹配。保留 `Fingers` / `Fingers (Detail)`、原权重和 WGT；不把外部拟合网格用于出片。
- 仅在工作副本测试 `upper_arm_fk.L/R`、`arm/hand IK` 等候选。历史实验中上臂 FK 扰动未证明驱动，部分 IK 参数出现肘翻转/碎片；这不是所有版本中 Rig 已损坏的结论。先记录实际 IK/FK 切换和约束 influence，再做左右两侧基准/小角度单轴与组合测试，量 DEF、关节端点、evaluated mesh 与轮廓，保存重开复测。不可因骨名存在或 PNG 哈希变化批准该通道。
- 记录每个通过的控制器、写入空间/单位、可达域、旋转/极向、接触对象和验证证据。生产必须能驱动所有需表达的可见通道；不清楚的手臂标 `unknown/blocked`，不改原件、不手 K DEF/ORG/MCH/Tweak/WGT/VIS。当前动作制作默认见 [L3 本地优先工作流](l3-local-first.md)；历史 Adapter 契约归档在 [L3 Motion Adapter](l3-motion-adapter.md)，不作为默认生产方案。

## 2 尺度：L3 不是 1.8 m 成人（最容易踩的坑）

实测（2026-11-17 用 evaluated mesh 顶点在世界空间重测，推翻了旧值"身高 2.898 m"的结论）：

| 量 | 值 |
|---|---|
| `rig.scale` | **1.1962**（不是 1.0） |
| L3 **mesh** 世界尺寸（x/y/z） | 1.889 / 0.501 / **2.315** |
| L3 mesh 世界身高 | **2.315 m**（不是 2.9 m；2.898 是 `rig` 显示包围盒含骨骼/控件，不能当身高） |
| 身高 / scale | 1.935 m（scale=1.0 时 1.935 m） |
| 脚底 z | **0.114 m**（悬空，脚底不在地面） |
| 世界臂展（T-pose，mesh） | 1.889 m |
| 世界包围盒（rig） | z 0.009…2.907 —— 只用于"有没有溢出画面"，不用于比例 |

**量身高必须量 mesh，不量 rig，也不要把 `dimensions × rig.scale` 再乘一次**（此前的 2.898 = 2.423 × 1.1962，属于二次缩放）：

```python
import bpy
from mathutils import Vector
rig, l3 = bpy.data.objects["rig"], bpy.data.objects["L3"]
rig.animation_data.action = None
bpy.context.view_layer.update()
ev = l3.evaluated_get(bpy.context.evaluated_depsgraph_get())
me = ev.to_mesh()
pts = [ev.matrix_world @ v.co for v in me.vertices]
zmin, zmax = min(p.z for p in pts), max(p.z for p in pts)
print("mesh_height", zmax - zmin, "sole_z", zmin)   # 默认 scale: 2.315 / 0.114
ev.to_mesh_clear()
```

### 2.1 资产身份：版本 + 哈希 + 运行时实测（缺一不可）

上面的 2.315 / 0.114 是 **Blender 4.5.16 + 该源文件** 的实测，不是跨版本常数。记录里必须同时写：

| 字段 | 取值方式 | 为什么 |
|---|---|---|
| `asset_path` + `asset_sha256` | 原件只读哈希 | 防换文件/换版本后照抄旧数 |
| `blender_version` | `bpy.app.version_string` | 同一文件在 5.2.4 与 4.5 的 evaluated 结果可不同 |
| `rig_scale` / `object_scale` | 当前工程实测 | 缩放策略 A/B 会改它 |
| `mesh_height_m` / `sole_z_m` | 上面的 evaluated mesh 代码 | 唯一可用的身高/脚底依据 |
| `pose_state` | `animation_data.action=None`、`frame_set` 值 | 姿态会影响包围盒 |

- 本机 5.2.4 读同一资产的中性网格身高约 **2.42266 m**、最低 Z 约 **0.00732 m**，与 4.5 的 2.315 m / 0.114 m 不同；**不得把 2.315 / 0.114 当固定常数直接套**，也不得二次乘 scale。
- 改 `rig.scale` 后的脚底补偿（`rig.location.z = -0.114 × scale / 1.1962`）只对"4.5 + 该资产 + 原姿态"成立；换版本/换姿态必须重新实测 sole_z。
- 报告/计划里写"身高 1.8 m 角色"时，必须同时给 `character_height_m`、`rig_scale`、`mesh_height_m` 三个值，不能只写目标身高。

后果：
1. **骨空间 1 单位 = 当前 `rig.scale` 米**。默认 1.1962 时 root 走 1 m 写 0.836；改成 0.930 后写 1.075。改 scale 后所有速度判据都要按新 scale 重算。
2. 直接把 L3 当 1.8 m 成人用，会得到"巨人进屋"的比例错。每镜必须先决定尺度策略：
   - **A（推荐，默认）**：保持 L3 原样，按本次实测角色身高、镜头与场景锚搭；不要固定用历史 2.32 m 去改门/桌。适合没有明确真人比例的原片。
   - **B**：只有项目已批准目标身高且本片存在可信尺度锚时，按当前 `inspect-rig` 输出的 `mesh_height_m` 计算 `new_rig_scale = current_rig_scale × target_height / measured_mesh_height`；缩放后重新测 evaluated mesh 的 `sole_z_m` 并按当前父空间/单位补偿。历史 `1.1962 × target / 2.315` 和 `0.114 m` 补偿仅是 Blender 4.5.16 特定资产示例，不得复制到 5.2.4 或其它版本。
   - 不要用"缩放整个场景"来糊弄——相机焦距/视差会一起变。
3. 改 `rig.scale` 后，脚底补偿、root 位移换算、构图（头高 = 0.92 × 身高）同步变化；相机眼高应按**新身高**重设，而不是沿用 1.7 m。

## 3 Rigify 控制

### 3.1 文件打开时脚本不执行

默认禁用 `.blend` 内嵌脚本是正常现象，不要全局开启自动执行。工作副本可直接读取/设定 Rig 属性，改后 `rig.update_tag()`、更新 view layer 和 evaluated depsgraph，再量控制结果。不要对未经验证的四肢套同一个值。

### 3.2 控制属性

| 属性 | 用法 |
|---|---|
| `IK_FK` | 左右臂、左右腿各有 parent 控制属性。**本 L3 + Blender 5.2.4 实测上臂 `0=IK、1=FK`，与旧文档相反**；不要把上臂结果未经实测套到腿或其它版本。 |
| `IK_Stretch` | 工作副本校验并设为 0 避免伸缩；再测可达域和翻转，不用伸长骨骼补偿误差。 |
| `pole_vector` / `pole_parent` / `FK_limb_follow` | 仅经有证据的校正才改；记录极向和父空间，不把起来/落下等语义直接当本地轴。 |
| `rubber_tweak` / `finger_curve` / `eyes_follow` / `neck_follow` / `head_follow` / `mouth_lock` | 保留原有结构；本 Adapter 不做手指、表情或口型求解。 |

### 3.2.1 上臂：排除“FK 天生不驱动”的误判

对原件（4d83ea9c…d948）以 Blender 5.2.4 LTS 在**无 Action 的中性帧**做只读 A/B：每次仅扰动单侧一个控件，前后均读取 DEF 尾端及 evaluated mesh 世界顶点。两侧结果一致：

| `upper_arm_parent.{L,R}["IK_FK"]` | 上臂 FK 本地 Z +0.15 rad | `hand_ik` basis Z +0.1 |
|---|---|---|
| `0`（原件默认，IK） | DEF 与网格变化 0 | 16 个顶点变化 >1e-5 m；max 约 0.15519 m |
| `1`（FK） | 16 个顶点变化 >1e-5 m；max 约 0.11985 m | DEF 与网格变化 0 |

这证明**测试模式下有驱动响应**，不证明大范围姿势、端点朝向、极向、渲染或接触验收通过。旧“上臂链断裂、必须先修 Rig”的推断不成立为当前默认：先切对模式并测量，只有实际坏链才在派生资产中排查，不改原件。证据：`/mnt/d/3D-test/whitebox-skill-work/bm-l3-validation-20261119/probe-arms.json` 与同目录脚本。

- 实际镜头固定映射模式，换挡须有独立帧/姿态匹配证据；烘焙工具不会代为切换。针对该资产和 Blender，`upper_arm_fk` / `hand_ik` 在错误模式时直接拒烘。其它通道还需逐个核实；小扰动响应、PNG 哈希变化都不能替代连续画面和接触/关节误差。
- 手的动作不能用改构图、肩线、头部或道具空物体掩盖；这些只可用于诊断或用户另行同意的自由创作。必要手接触量掌面到目标表面的距离、法线/遮挡及滑移；不能只看控制器位置。可见手腕/手臂仍未通过时记 `unknown/blocked`，不得写 pass。

### 3.3 选骨与打 key 的硬规则

1. **只在控制集合里选**：`Torso`、`Arm.* (IK|FK)`、`Leg.* (IK|FK)`、`Fingers`、`Face (Primary)`、`Root`。
   **禁止**：`MCH`、`ORG`、`DEF`、`* (Tweak)`（Tweak 只在修形时用，且会与 IK/FK 叠加）。
2. **每个姿势帧上，参与表演的控制器都要有 key**（C3）。不要只 K 半身；不要留"上一镜残留"的通道。
3. 不要 K `WGT-*` 物体——它们是形状，不是控制器。
4. `VIS_*`（如 `VIS_upper_arm_ik_pole.L`）只是极向指示，不 K。
5. 切换 IK↔FK 时，**不要在切换帧之前混 K**：先定用哪套，再打 key；否则会出现"姿势跳变"。

### 3.4 Action / Slot / NLA（Blender 4.4+ 的坑）

实测：`rigAction` 有 1 个 slot `OBrig`，`animation_data.action_slot` 已设为它。

- 用脚本切换 action 必须同时设 slot，否则"动作在但不动"：

```python
rig.animation_data.action = act
rig.animation_data.action_slot = act.slots[0]
```

- 一个镜头一个 action；多镜头用 NLA 轨道分开（`nla_tracks` 当前为 0）。不要把多个镜头 K 进同一个 action。
- **例外（本项目实测）**：当多个 Scene 由 `scene.copy()` 而来、**共享同一个 rig/L3**（本片 222 个对象跨 6 个 Scene 共享）时，正确做法是**一条覆盖全片 0-250 的 action**，每 Scene 用各自的帧区间 + 相机/灯光区分镜头。逐 Scene 新建 action 会互相覆盖，最后只剩最后一个动作。判断方法：`sum(1 for sc in scenes if "rig" in sc.objects)` 与 `bpy.data.objects["rig"].users`；`users=1` 且多 Scene 可见 = 共享。
- 导出/交付前：`rig.animation_data.action` 必须是该镜头的 action，且帧范围覆盖镜头。

### 3.5 Rigify：不要手改生成后的 rig

- 生成信息存在 **metarig** 上；要改骨架就改 metarig 再 **Generate Rig**。直接改生成后的 rig，下次再生成会被覆盖（只有脚本化改动能存活）。本文件已经生成好，**不要重新 Generate**。
- WGT 自定义形状指向 mesh 的**内部副本**：原 mesh 删了形状仍在。`append`（非 link）不会带 widget 网格（它藏在隐藏的 `WGTS_*`/`Widgets` 集合里）。
- 形状"丢了"的修复：删掉整个 `WGTS_rig` 集合 → Rigify 面板 Generate 时 Overwrite 选 **New** + 开 **Force Widget Update**。白模交付**不做**这步（会重建 220 个 WGT），只在复制/清理后确认 `WGT-*` 数量仍为 220。
- `Rigify` 的变形骨在 `DEF` 集合；**不要**把 `DEF` 当控制器 K。

### 3.6 Pose Library 与重定向

- 复用姿势：Pose Mode 摆好 → 选骨 → Action Editor **Create Pose Asset**；Asset Shelf 单击应用、左右拖=Blend、拖时按 `Ctrl`=Flipped、`Tab` 原/混合、`E` 外插夸张；**有骨骼选中时只应用到选中骨骼**。预览图用 Workbench + 场景相机生成（与白模档位一致）。
- 重定向：逐骨 `Copy Rotation` 只在 roll 一致时可用（成功率最低）；稳法是**复制目标骨架 → join 到源 → `Copy Transforms`（world→world）→ `Bake Action` 开 Visual Keying → 清约束**；髋位移按髋高比缩放；T 与 A 必须先对齐。
- 变形检查：Armature 修改器 `use_vertex_groups=True`、`use_bone_envelopes=False`；无零权重顶点。出现"动骨不跟"先查这两项，不要急着重绑。

## 4 脚锁与走位（白模最常被挑的错）

1. 走位用 `Root`（或 `torso` 父级）平移；**不要**用 object location 移动 `rig`：object 位移不会带动 IK target 的"世界锁定"逻辑，且与其他镜头对齐困难。
2. 支撑脚：把脚部 IK target 固定在落地位置（世界空间），root 前进时脚不动；抬脚段再移动 target。
3. 支撑脚后退速度必须与 root 前进速度相等，且该通道 **linear**（无 ease）；否则滑步（见 `craft.md` C1）。
4. 速度按当前 `rig.scale` 换算：`米/帧 = 局部位移 × scale / 帧数`；**同时维护 step/spm/v 三件套**（见 `staging-action.md` §2）：
   - 常速默认 1.40 m/s、120 步/分、0.72 m/步（12 帧/步）；
   - `rig.scale=0.930`（目标身高 1.82 m）时回落到 0.72 m / 1.45 m/s / 120 spm；
   - 历史步态先验（L3 4.5.16 / scale 1.1962）曾估为 0.93 m / 1.63 m/s / 105 spm / 13.7 帧/步；只用于起始 blocking 假设，实际步态必须从当前角色尺度和源动作逐镜测量，不是 L3 固定值；
   - `位移/步数=step ±10%`、`v=step×spm/60 ±10%` 两项都过才算步态自洽。

## 4.1 多机位动作锁定

- 同一场景各机位**复用同一份走位关键帧与地面坐标**（`blocking_keyframes`），只换相机；误差 ≤0.05 m。
- 实拍做法可借用：stopping rehearsal 定位置 → 彩带/sandbag 标记 → stand-in 复制走位；白模用"地面空物体 + 同一 action"等价实现。
- 不要为"这个机位好看"单独改人物走位；要改就改全部机位共用的那份数据，并记版本。

## 5 交付前检查（11 项）

- [ ] `forbidden_objects == []`（无 L4/L5/外部人体）
- [ ] `WGT-*` 数量仍为 220（没有被合并/删除）
- [ ] 网格仍有 160 个 `DEF-*` 顶点组与 `Attribute` 颜色属性
- [ ] 动作只落在控制骨上；`MCH/ORG/DEF` 无 F-Curve
- [ ] IK/FK 在同一镜头内未混用（或已记录切换帧）
- [ ] `IK_Stretch == 0`
- [ ] 一个镜头一个 action，`action_slot` 正确
- [ ] `rig.scale` 与镜头 JSON 的 `rig_scale` 一致；速度按该 scale 换算
- [ ] **动作质量三项**：支撑脚 z 接触（S01）、步态三件套自洽（S03/S04）、剪影 4 帧可读（S13）
- [ ] **打斗（如有）**：`react−impact ∈ [0,2]`、命中帧躯干距 ≥0.35 m
- [ ] **手部**：手臂不可用时 S10 记 `unknown`（不得写 pass）

## 6 常见错误

| 现象 | 原因 | 处置 |
|---|---|---|
| 改了姿势但渲染没变 | 改的是 DEF/ORG，被约束覆盖 | 改控制骨；查约束来源 |
| 动画"在但不动" | `action_slot` 未设 | 设 `animation_data.action_slot` |
| 姿势在切换 IK/FK 后跳 | 在切换帧混 K 了两套 | 统一一套；或用 `FK_limb_follow` 过渡 |
| 手臂越伸越长 | `IK_Stretch > 0` | 设 0 |
| 角色比例异常 | 沿用旧版本身高或误用 rig 包围盒 | 按当前 Blender/资产/姿态运行 `inspect-rig`，记录 evaluated mesh 身高、sole Z、asset hash；历史 2.315 m 仅适用于指定 4.5.16 测量 |
| 控制器看不见/选不中 | `WGT-*` 被删或 custom_shape 丢失 | 保留 220 个 WGT；不要 Purge |
| 手部抓握很假 | 忽略腕/手整体与道具的接触空间关系 | 对照实际掌面与目标，不用手指精修代替手部位置/时序验收 |
| 镜头之间动作串了 | 所有镜头共用一个 action | 每镜一个 action + NLA |
## 7 L3 Motion Adapter

见 [本地优先动作工作流](l3-local-first.md)、[归档 Adapter](l3-motion-adapter.md) 和 [研究/实测索引](l3-motion-research-20261119.md)。2D / 粗 3D 均只是观测；必须有可追溯的人工或外部 L3 解算和已批准映射才能进入 `bake_ready`。技术烘焙不证实姿态或接触；后续做保存重载、网格/根轨迹/足手接触/碰撞 QA、源片全帧对照和用户视觉签收。
