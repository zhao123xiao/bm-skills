# 制作经验卡（craft）

> 用途：执行时的"查表 + 判据"。**这些是行业做法，不是验收条款**；与 `D:\3D-test\白模视频` 8 份原件冲突时，以原件为准。
> 来源：`20261117b\白模制作经验调研与落地.md` 第 8 节 + 两个子代理的原始记录（`20261117b\sub-camera\camera-rules.md`、`20261117b\sub-anim\`）。

**目录**：1 [尺度数据卡](#1-尺度数据卡)（含 [1.4 L3 角色基准](#14-l3-角色基准mesh-2315-m)）· 2 [相机数据卡](#2-相机数据卡) · 3 [动作判据](#3-动作判据) · 4 [渲染与审片](#4-渲染与审片) · 5 [评审六项](#5-评审六项组长复核前自检) · 6 [常见误判](#6-常见误判) · 7 [来源](#7-来源)
> 灯光细节 → `lighting.md`；L3 绑定 → `character-l3.md`；headless 纪律 → `blender-headless.md`。

## 1 尺度数据卡

### 1.1 角色包围盒与视高

| 体系 | 包围盒（宽×高） | 视高 |
|---|---|---|
| Unity | 1.0 × 1.8 m（或 2.0 m） | 1.5–1.7 m |
| Unreal | 60 × 176 cm | 152 cm |
| Source | 32 × 72 in | 64 in |
| 真人均值 | 20 × 69 in | 66 in |

- 包围盒大于模型本身（为移动稳定），不是 hitbox。
- **游戏/预演视高通常低于真实眼高**；默认相机高度取 **1.5–1.7 m**，除非原片明显不同。

### 1.2 现代室内建筑尺寸

| 体系 | 内墙（厚×高） | 最小走廊 | 门（宽×高） | 台阶（高×深） |
|---|---|---|---|---|
| Unity | 0.1 × 3.0 m | 2.0 m | 1.25 × 2.5 m | 0.1 × 0.15 m |
| Unreal | 20 × 300 cm | 150 cm | 110 × 220 cm | 15 × 25 cm |
| Source | 16 × 128 in | 64 in | 56 × 112 in | 8 × 12 in |
| 现实（美） | 6 × 96 in | 48 in | 36 × 80 in（0.914 × 2.032 m） | 7 × 11 in |
| 中国住宅 | 墙厚 0.20 m（内墙常见） | ≥1.0 m（户内过道，条文未取到原文） | 门**洞** 0.70–1.20 m 宽 × **2.00 m** 高（无本片实测时的候选先验） | 0.15 × 0.28 m（常见） |

- 走廊 ≥ **2× 人体宽**；门窄于走廊（给门框留位）。
- **门高用 2.00 m（中国门洞）/ 2.032 m（美标 80 in）**；旧写法 2.1 m 偏高 4–5%，会让整场尺度系统性偏大。
- **走廊宽度用横向标尺量**（门洞宽/踢脚线/地砖），不要用纵向灭点推；见 `scene-match.md` §2。
- 楼梯每 **12–16 级**一平台，坡度 **30–35°**（7/11 ≈ 32°）。
- 没有层高信息时，先按 **1.7 m × 1.75 ≈ 3.0 m** 起步，再用原片的门/窗比例校正。
- 墙体高 ≈ **人高的 1.5–2 倍**（Level Design Book 的 blockout 步骤）。

### 1.3 尺度建立顺序

1. 地面（带 1 m 网格，浅色）。
2. **比例占位**：优先用指定 `L3` 并先按当前 Blender/资产/姿态运行 `inspect-rig`（见 `character-l3.md` §2）；没有可用 L3 时才用带明确 prior 标签的 1.8 m 灰人形。previz 的明文原则是"**反映真实世界尺度**"，参照物要米制、Z-up、脚在 z=0；尺度不对时**改角色，不改场景**（场景承载门高、层高、机位高这些外部真值）。
3. 墙体/门窗，按 1.2 表；门洞先留空后补。若保持 L3 原样，门/桌高度同比例放大，否则"巨人进屋"。
4. 相机穿行检查：门、家具、角色是否同一尺度。

### 1.4 L3 角色基准（按当前工程实测）

**不得将下列历史数字作为当前默认值。** Blender 4.5.16 + 当时的 `骨骼绑定.blend` 测量曾记录：`rig.scale = 1.1962`、mesh 身高 2.315 m、T-pose 臂展 1.889 m、sole Z 0.114 m。Blender 5.2.4 对该资产另有约 2.42266 m / 0.00732 m 的记录，说明版本/姿态/求值差异会改变结果。每个新工程必须以当前 `inspect-rig` 的 evaluated mesh、资产 SHA、Blender 版本、姿态和 scale 为准。旧 `rig` 包围盒值和重复乘 scale 的值都不能当 mesh 身高。

- **不要**默认它是 1.8 m 成人。每镜先选尺度策略并记录：A) 没有可靠真人尺度锚时保留相对尺度，不得假称米制；B) 仅在项目批准目标身高和尺度锚后，按当前 `inspect-rig` 实测 mesh height 计算缩放比，并在缩放后重新测 sole Z/父空间。上段 4.5.16 数字是历史测量示例，不得复制到其他版本。
- 骨空间到米制的换算依赖当前 rig/object 变换、场景单位和父空间；必须在当前工程实测，不可套固定 `rig.scale` 系数。
- 量身高只信 evaluated mesh 顶点的 z 跨度（代码见 `character-l3.md` §2）。
- 细节见 `character-l3.md`。

### 1.5 单位 / 朝向 / 原点（三件套，进任何下游都要过）

| 项 | 设定 | 检查 |
|---|---|---|
| 单位 | `METRIC`、`scale_length = 1.0`、1 unit = 1 m | `scene_audit.issues` 为空或有书面理由 |
| 朝向 | 角色面向 **−Y**、脚 **Z = 0**、**X = 0** 居中 | 世界 bbox 的 `min_z ≈ 0`、x 对称 |
| 原点 | 道具原点在**底部中心**；模块件 pivot `corner`/`bottom-center` | 不用 world origin 当 pivot |
| 变换 | `Ctrl+A` 应用旋转与缩放；**不允许负缩放**（会翻法线） | 所有物件 scale ≈ 1 |
| 网格 | 模块化：0.5 m 吸附、1/2/4 m 模块；清理 `remove_doubles(1e-4)` | 非墙厚/饰条的块面尺寸是 0.5 的整数倍 |

- 白模尺度参照：外部 1.8 m 仅作带来源的比例先验；本项目以当前版本实测的 L3 evaluated mesh 作一致性参照，不预设 2.315 m。
- QA 阈值（第三方工具经验）：z-fight 判定 **1 mm**（大场景 5 mm / 小件 0.2 mm），修复偏移 **2–5 mm**；>300k tris 可跳过 z-fight/浮空细查。
- 来源：<https://dev.epicgames.com/documentation/unreal-engine/designer-01-project-setup-and-level-blockout-in-unreal-engine>、<https://github.com/EL4CTEO/blender-skills>。

> 尺度是 blockout 阶段最常见的问题；只能靠"在空间里走一遍 + 逐镜检查"发现。

## 2 相机数据卡

### 2.1 解算自由度（逐镜必记）

| 字段 | 取值 | 说明 |
|---|---|---|
| `freedom` | `rotation_only` / `translation` / `mixed` | 纯旋转（三脚架摇移）不能用通用解算器 |
| `focal_mm` | 数值 | 注明 `measured` / `estimated` / `refined` |
| `sensor_mm` | 默认 36（全画幅宽） | 必须与 Sensor Fit 一致 |
| `principal_point` | 默认 (0,0) | 有偏移必须记录 |
| `reference_distance` | 米 | 单帧匹配缺尺度，必须给一个已知尺寸（门高/人身高/砖） |

- **纯旋转素材**：Blender 官方明确"generic solver 无法跟踪"，只能用 **Tripod Motion** 解相对旋转 + 球面重投影；**5–10 条 track/帧**通常够用，多不一定准。
- PFTrack 对这类镜头的模式叫 **Off-Centre**（不是 No Translation）：因为**转轴 ≠ 光心**，用"无平移"反而会错；文档里 No Translation 标注为"rarely used"。
- **Refine**（焦距/光心/径向/切向畸变）只在初值接近时有效；初值离谱 → 解算失败。
- **Sensor Fit 用 Horizontal + 36 mm**；不要用 Auto（Auto 随分辨率变，换尺寸后构图漂移）。
- **有效画幅要查**：全幅拍 16:9 时有效传感器是 **36×20.25**，不是 36×24；手机 EXIF 常只写 35 mm 等效，不能直接当物理焦距。

### 2.2 焦距 ↔ 视场角（人像经验值）

| 焦距 | 水平视场角（全画幅） |
|---|---|
| 20 mm | ≈ 84° |
| 24 mm | ≈ 74° |
| 35 mm | ≈ 54° |
| 50 mm | ≈ 40° |
| 70–100 mm | ≈ 29–20° |
| 200 mm | ≈ 10° |

**3D 里别照搬实拍的"85 mm 头肩 1 m"**：焦距只决定视场角，透视由相机距离决定；先把"头高比 / 相机—人物距离"定下来，再用 `f = r × d × S_v / h_head` 反解焦距（`S_v` 为本画幅传感器高；2674×1120 时 `S_v=15.08`；L3 头高实测 ≈0.30 m）。对照表与判据见 `shot-grammar.md` §4。

### 2.3 从原片反推相机（单帧 / 未知焦距）

**两消失点换算**（同一张图取"屋顶线 + 地面线"两条近平行线，尽量跨满画面）：

```
d1, d2 = 主点(画面中心)到两消失点的距离(像素)
f_rel  = sqrt(d1 * d2)            # 相对焦距（以图宽为单位）
f_mm   = (f_rel / 图宽) * 36      # 全画幅 36mm 宽基线
```

- 两线越接近平行，1 px 误差会把消失点推出几百像素 → 焦距估计崩掉。**线不够斜就别用灭点法**。
- 只有一个消失点：焦距与地平线必须手填，或改用"已知立方体/门框"约束。

**fSpy 的适用边界**（官方）：只吃**针孔**图像。以下四类直接放弃反推，改手摆机位 + 已知几何对位：
1. 鱼眼/重畸变；2. 做过 keystone 或移轴校正；3. 正交渲染；4. 拼接全景。

**单帧只给方向，不给尺度**：单帧约束的是视场角、朝向、位置；尺度必须另设 `reference_distance`。所以 blockout 顺序是：大形状 → 人形参照 → 二级形 → 机位 → 用已知尺寸校准整场比例。

**未知焦距（序列）**：设 `focal = Initialised + min/max`，勾选 "Constant focal length between initial frames"，先解初始解，再改 Known/Refine；定焦镜头直接填值。

**退化（纯旋转/少视差）四步救**：
1. 初始帧选**视差最大**的那一段；
2. 两张初始帧共视 tracker ≥ 6（建议 8+）；
3. 有 helper 照片时共视 ≥ 4（最好 6+）；
4. 锁 roll，或锁 tx/ty/tz 与 rx/ry/rz（3DE 有 6 个独立开关）。

**残差看形态，不看数值**：
- 个别帧突增（hard 约束）→ 那几帧机位/跟踪点错；
- 全程偏大 → tracker 不在固定 3D 点上（false corner）→ 降为 soft 或删。

> 白模没有底片可做重投影，**不承诺"解算精度"**：改成"已知元素在画面里的误差（px）+ 地平线水平 + 垂线收敛"三项可看判据。

### 2.4 运动类型判据

| 运动 | 近景 vs 远景 | 其他线索 |
|---|---|---|
| dolly（推进/后退） | 有视差变化；前景视差大、背景膨胀 | 遮挡边变化 |
| zoom（变焦） | 全画面等比放大/缩小，**无相对位移** | 透视不变 |
| truck（横移） | 前景与背景**反向**移动 | 遮挡关系变化 |
| pan（摇摄） | 角速度一致；nodal pan 刻意消视差 | 地平线不动 |
| pedestal（升降） | 前景/背景相对位移小 | 地平线在画面里的**高度不变**，地面/顶面可见量变 |
| tilt（俯仰） | 近景透视变化更大 | 地平线在画面里**上下移** |

- 24 mm@20 ft 与 200 mm@20 ft 透视相同——**机位定透视，焦距只定视场**。
- **推 vs 变焦的量化判据**（C 阈值）：背景-主体相对屏幕位移 `<0.5%W` 判 zoom，`>2%W` 判 dolly；`motion_type` 与实测不符即报。
- 要"主体大小不变、透视变化"（dolly zoom）：`distance = width / (2*tan(FOV/2))`；不变量 **`f/d = 常数`**，主体占高逐帧 max/min **≤1.03**，FOV 变化 **≥10%**，`f∈[50,135] mm`，且必须有背景纵深；没有这些条件就是炫技。
- 每镜至少标 2 组近/远景配对点，逐帧看相对位移，再定运动类型。

### 2.5 相机动画的行业做法

- **顺序（迭代，不冻结）**：走位草稿（blocking）→ 机位 → 镜头/构图 → 运动；有原片分镜时先复刻构图再回填走位。ASC 的现场范式是 `block, light, rehearse, shoot`，相机运动由排练走位驱动；**相机不许指挥走位**。
- **关键帧位置**：在极值/转折处 K，缓动长度**以帧计**（`L_in/L_out`，建议各 ≥6 帧、≤40% 镜长）；**不要按"每 10–20 帧一个 key"**——该说法无来源。
- **摇镜速度**：屏幕速度 ≤ **1 屏/7 秒 = 0.143 画幅宽/秒**（≈ `FOV/7`）；两端各留 **≥6（建议 12）帧 run-up/out**；匀速段 CV ≤0.15。
- **手持分两层**（角度量，不用屏幕像素）：低频 0.2–0.7 Hz / 0.2–0.8°；高频 2–6 Hz / 0.02–0.1°；两层都要 `blend_in/out ≥0.5 s`。单层 wiggle 会读成机械抖。
- **先定构图机位再定运动**：Disney 的 layout 是先用相机"拍"出镜头，再 polish。

### 2.6 3D layout 交付物 / 返工原因

- 交付：机位、镜头、构图、遮挡、运动节奏、时长，以及"现场能否复现"。
- 返工主因：构图/透视不对、遮挡错、运动与剪辑点不匹配。

### 2.7 透视不对的排查顺序

1. 有效传感器/画幅（16:9 = 36×20.25）；`sensor_fit` 是否锁 HORIZONTAL；
2. 是否在"改几何迁就相机"——错，应**相机迁就已知几何**；
3. 畸变是否已去（反推阶段）；
4. 地平线/相机高度；
5. 主点偏移（裁剪、移轴）；
6. 平面朝向：贴墙物体是否被 billboard/父级到相机，相机是否 `ORTHO`（见 `scene-match.md` §5）。

判据：垂线收敛中心 + 地平线位置 + 中心与四角是否同时贴合。

### 2.8 反求的硬门槛与可机检项

| 来源 | 残差判据 | 其他前提 |
|---|---|---|
| 静态照片（img2cube / fSpy） | **<1 px 优秀；<3 px 可接受**；>3 px 不进成片 | 每轴 ≥2 条线、≥2 轴、共 ≥4 条；输入一个已知实长（门**洞** 2.00 m 中 / 2.032 m 美标）定尺度；宽度另用横向标尺 |
| 实拍视频（跟踪解算） | **<0.3 px 优秀；<0.5 良好；>1 px 会滑** | 纯摇镜必须 `tripod=True`；解完必须定向：≥3 条地面轨 `set_plane(FLOOR)`、1 条 `set_origin()`、2 条已知间距 `set_scale(distance=)` |

- **残差低 ≠ 解算对**：0.4 px 但 3D 点关系全错、0.7159 px 解成一条直线的实例都存在。必须加几何三检：地平线水平、垂线收敛、已知尺寸参照物对得上；解算 RMS 按"最长镜头宽度"归一，**不可跨镜比较**。
- **设尺度只走 `Set Scale → Distance`**（两条已知间距 track）；**禁止**缩放已解算相机或父级空物体（底片会逐帧抖动/扭曲，官方 bug T91398）。`World Size` 是数值条件数，不是场景尺度。
- **主参数记 HFOV**：`sensor_width=36` 是假设；镜头标称 ±5%，像素级要 0.025%。记录 `hfov_deg` 与 `sensor_mm_source`，`assumed` 时不得声称像素级一致。
- **贴墙平面必须世界锁定**：画/招牌/门的法线由墙面决定，不得 Track To 相机、不得父级到相机（HUD 除外）；`Project from View` 对大面会拉花，需细分或烘焙。详见 `scene-match.md`。
| 无元数据照片 | 等同手调 | fSpy 只是"最小化猜测"；没有 sensor/focal/principal point 时不要写成必经步骤 |

- **先定分辨率，再谈 Sensor Fit**：`AUTO` 按输出分辨率"较大边"算方形传感器，改尺寸 FOV 就变；白模出片前先固定 Output Resolution，再显式 `HORIZONTAL`/`VERTICAL` + `sensor_width=36`。
- **灭点靠 Lens Shift 调，不靠转相机**：转相机会把垂线转成梯形；建筑/室内先动 `shift_x/shift_y` + 机位高度。
- **照片匹配先怀疑"相机没端平"**：远处角点不垂直 → 先修 pitch（相机视图 `R` 输入角度），再挪位置。
- **一主 + 至多一个同拍辅助**：一个镜头一个主运镜；辅助必须有功能说明（dolly zoom 是 dolly+zoom 反向，crane 是平移+升降同时，均属合法例外）；组合运镜必须沿同一空间路径，不能给互相冲突的机位。
- **景别阶梯**：相邻镜头景别跨一档最稳；同档相接像穿帮；跨三档必须有"揭示/冲击"理由并记录。

来源：<https://github.com/lylongfts/img2cube>、<https://github.com/stuffmatic/fSpy-Blender>、<https://docs.blender.org/manual/en/latest/render/cameras.html>、<https://blender.stackexchange.com/questions/94489/matching-up-perspective-to-background-image>。

## 3 动作判据

### 3.1 三段式与 stepped

| 项 | 做法 |
|---|---|
| blocking | 只验"姿势 + 节拍"；过渡顺不顺与目标无关 |
| blocking plus | 补过渡信息：髋下压前移、spine/head 反向、手臂略前移、头微抬；两姿势间可能只需 3 帧，但这 3 帧要挑 |
| spline | 只负责让过渡平滑，不承担表演决策 |
| 进 spline 的门禁 | ①姿势全敲定并对上帧号 ②每个姿势帧上**所有控制器**都有 key ③能单帧讲清剧情 ④snap 节奏已成立 |
| stepped 稀释 timing | 约 **50%**：24 帧姿势转 spline 后第 12 帧已走完一半 → 强 beats/需判 pose/snappy 冲击必须 stepped |
| 禁止整体切换 | **不要**全选 CONSTANT→BEZIER 一把切（stepped→spline "always scary and destructive"）；用**复制姿势成对 + plateau/clamped** 控制停留，再逐段 spline |
| 换 spline 顺序 | ①stepped 下每 3–4 帧至少一个 key（最宽 5）②全选换 auto tangent ③按 30–40 帧分段逐段 spline |

### 3.2 关键帧与间距

| 项 | 做法 |
|---|---|
| timing vs spacing | timing=用多少帧；spacing=每帧走多远；间距图**越密越慢、越疏越快**；breakdown 不必在正中间 |
| 先摆姿势后定时间 | 全摆出 KeyPose→Extreme→Breakdown（Stepped/Linear），再插/删帧定时，关键帧仍对齐节拍 |
| 关键帧密度 | blocking 相邻 key **≤5 帧，推荐 3–4 帧**；仅练 pose 可退到 5 帧 |
| 极值帧切线 | 顶点/底点手柄**压平**，否则多出"匀速漂移"段；抛物线 3 个 key 即可 |
| Fourth Down | 时间中点的 key 落在**距离 1/4** 处（±10%）——ease 的可算检查点 |
| 逐帧 K | 曲线退化成折线、ease 消失；cleanup 方向是**删 key 让曲线变顺** |
| 主姿势 hold | **6–12 帧**（1/4–1/2 秒）观众才读得清；不是越久越好，超过要换姿势 |
| slow in / out | **4–8 帧**；过短会"弹"，过长会"飘" |
| anticipation | 典型 **4 帧（±2）**；力量越大预备越长，但要与镜头时长匹配 |
| 直线中间帧 | **1–2 帧**；不需要更多 breakdown |

### 3.3 脚、速度、重心

| 项 | 做法 |
|---|---|
| 脚锁 | IK target 挂 root 下，动画中不动 root；每步 ≥3 个 key（补"抬脚中点"：离地、膝微屈、脚尖略下压） |
| 支撑脚 | 原地循环的支撑脚必须**匀速直线**后退（linear，无 ease）；整体位移速度调到与该后速相等 |
| 速度 | **位移速度 = 步幅 × 步频**；1×=5 m/s、目标 7 m/s → 播放 1.4×；角色缩放 n 倍倍率乘 1/n（只对既有动画重定时，不替代步态自洽） |
| 步态三件套 | **step（m/步）+ spm（步/分）+ v（m/s）** 必须同时记录；`位移/步数=step ±10%`、`v=step×spm/60 ±10%` |
| 常速默认 | **1.40 m/s / 120 步/分 / 0.72 m/步 / 12 帧/步**（12 帧是"常速偏快/城市步速"，不是唯一标准；散步用 14–15 帧/步） |
| L3 原尺度 | **1.63 m/s / 105 spm / 0.93 m/步 / 13.7 帧/步**（Froude 推算，C）；直接套 12 帧会让 L3 步频过快、步幅偏小 |
| 试跑判据 | 脚向后滑=走太慢；向前滑=太快 |
| 步频（24 fps） | 12=常速偏快；14–16=散步/室内；8=卡通/慢跑；20=老人；24=1 步/秒 |
| 步频（30 fps） | 30 帧循环=1 秒常速；20–24 快走；40–45 放松；60 慢走 2 秒 |
| 重心 | COG 在肚脐高度 ≈ **55% 身高**（C，无外部一手来源）；两脚承重按距离**反比**（4in/8in→2:1，C）；腾空段只查 CG 单一抛物线 |
| 打斗 | 攻击打空/停在目标前；靠撞击音 + 反应成立；**反应帧不得早于命中帧**（`react−impact ∈ [0,2]`）；命中帧躯干距 ≥0.35 m |

### 3.4 白模粒度

- 必做：line of action、髋/肩反向、wrist break、eye direction + blink + brow + jaw、head tilt。
- 可省：单指关节、掌纹、面部细纹。
- 剪影关卡：纯黑 + 目标观看距离 + 无上下文，抽 4 个关键姿势；读不出动作先整体夸张 **+20%** 再测。**必须在相机视角检查**，不是工作视图。
- **静音测试**：关掉声音看画面，能否读出关系与剧情；白模没有声音，直接可用。建议两位独立观看者，**3/4 能读出动作类别**才算过（阈值为 C）。
- **焦点让位**：两个同样大小的角色同时动，观众会分心；**非焦点角色幅度压到焦点的 ≤30%**，焦点才立得住。
- moving hold：overshoot 放关键姿势后 1–2 帧再回落；预算 anticipation 2–3 帧 / overshoot 1 帧 / settle 4–6 帧。
- 群戏：互动两角色尽量同帧打 full key，但**不同帧到极值**（其余各错 1–2 帧，头部可提前 2 帧）；B 成焦点时 A 振幅压到接近静止。
- 参考：**不要 frame-for-frame 转描**；只挑 2–3 个承担主要信息的点，主动夸张。
- **手臂不响应时**：先核实已测 IK/FK 组合与 evaluated mesh（见 `character-l3.md` §3.2.1）。替代动作只能作未验收诊断，不得用于断言复刻通过；未决动作/接触必须标 `unknown`。

### 3.5 可检查项（C1–C12）

1. 支撑脚接触段**每帧后退位移相等**，该通道为直线（无 ease）；偏差 >±5% 判循环步态的位移均匀性问题，不是接触窗口距离容差。
2. 循环末帧姿势=首帧；导出 1..N-1。
3. 每个姿势帧上**全部控制器**都有 key。
4. blocking 相邻 key ≤5 帧（推荐 3–4）。
5. 极值帧切线斜率 ≈0。
6. 顶/底之间时间中点 key 在距离 **1/4** 处（±10%）。
7. 剪影抽 4 帧，读不出动作即不合格。
8. 无 twinning（左右肢不同帧到极值；两角色不同帧停止）。
9. 腾空段 COG 单一抛物线。
10. **步态三件套自洽**：`位移/步数 = step ±10%`、`v = step × spm/60 ±10%`。
11. **打斗顺序**：`react_frame − impact_frame ∈ [0,2]`；命中帧躯干距 ≥0.35 m。
12. **手部诚实**：手臂不可用时 S10 记 `unknown`，不得写 pass；有道具握点时抓手到握点 ≤0.05 m。

> 非循环镜头（坐着说话）不要硬套 C2/C6。验收表述用"**逐镜可察觉**"，不要绝对零位移。

### 3.6 Blender 打键的硬规矩

| 项 | 做法 | 理由 |
|---|---|---|
| 三阶段 | blocking（Dope Sheet，`CONSTANT`）→ secondary（仍 `CONSTANT`）→ tweak（才换 `BEZIER`，auto-clamped 防过冲） | 先定姿势强度与节拍，再谈过渡 |
| 批量打键 | 用 keying set **`Available`**：只给"已有键"的骨补键 | 比逐骨按 I 快，也不像 Auto Key 全记一遍 |
| Auto Key | 若必须开：`use_keyframe_insert_needed=True`、`use_keyframe_insert_available=False` | 官方偏好项；**gotcha**：某通道还没有任何 key 时仍会被插 |
| 旋转 | 骨骼 `rotation_mode='QUATERNION'`（游戏/重定向目标） | 欧拉在跨 rig 时 roll 不一致会翻 |
| 缩放 | **不 K 骨骼 scale** | 移动端/Roblox 不支持；白模也不需要 |
| 矩阵赋值 | `pb.matrix = ...` 后先 `frame_set(f)` 再 `keyframe_insert` | 否则键落在旧帧 |
| 循环 | 首末帧姿势完全相同；`CYCLES` 修改器**不导出**，要 bake | 否则交付/预览首尾跳 |
| 重定向 | 复制目标骨架 → join 到源 → `Copy Transforms`(world→world) → `Bake Action`(Visual Keying) → 清约束 | 逐骨 `Copy Rotation` 实测最差（roll/rest 不一致） |

来源：<https://blenderartists.org/t/animation-workflow-in-blender/1164218>、<https://docs.blender.org/manual/en/latest/editors/preferences/animation.html>、<https://blenderartists.org/t/best-ways-of-retargeting/1502210>。

## 4 渲染与审片

> 灯光/曝光/审片一致性的完整做法见 `lighting.md`；L3 绑定操作见 `character-l3.md`。

- **EEVEE**：Render Samples 决定 TAA 噪点；白模交付建议 **32–64**，预览 8–16；Jittered Shadows 最终渲染总是开。
- 视口 **Samples = 0** 为持续重采样（预览方便，但会拖慢大场景）。
- **审片一致性**：统一用 `Solid + Cavity` 或 `EEVEE + AO` 截图，避免"不同人看到的白模不一样"。
- 对比片：原片上、白模下，帧号对齐；不做画中画/叠化/文字（以项目基准为准）。

## 5 评审六项（组长复核前自检）

1. 构图：主体位置/大小与原片一致（叠图可查）。
2. 机位：视高、俯仰、朝向一致。
3. 镜头：焦距/视场角一致（查 2.2）。
4. 空间：门/家具/角色比例一致（查 1.1–1.2）。
5. 运动：相机运动类型与自由度正确（查 2.1/2.4）。
6. 连续性：轴线/视线/屏幕方向不跳。

### 5.1 连续性三可数项（多镜头同场景）

1. 俯视图画一条**轴线**，所有机位必须在同一侧；
2. **eyeline** 方向与高度对上（一站一坐要体现高度差）；
3. 同主体相邻机位：**变角 ≥30° 或 焦距差 ≥20 mm 或 景别跨一档**（三选一），否则会读成跳切；只针对同主体相邻两镜。

> 180°/30° 是**剪辑规则**：单镜头单独交付时无法自检，只能作为多镜头同场景的检查项，不能写成单帧验收项。

## 6 常见误判

| 现象 | 可能原因 | 先查 |
|---|---|---|
| "人物变大" | 背景没有同步放大 | 视差与场景尺度，而不是缩放人物 |
| "房间变形" | 焦距错或传感器不匹配 | `focal_mm` + 有效画幅 |
| "相机在飘" | 纯旋转镜头用了平移解算 | `freedom` 记录（应 Off-Centre） |
| "动作抽动" | 逐帧 K 或噪声入曲线 | 关键帧密度 |
| "落地轻" | 缺缓冲步 | 落地后 1–2 步/回弹 |
| "多镜头接不上" | 各镜独立坐标系 | 场景共享坐标 + 轴线 |
| "手持像机械抖" | 只有高频、没有低频漂移 | 两层抖动 |
| "焦距追得很准但就是不像" | 假精度（0.05° 旋转差即肉眼可见） | 先对齐构图与机位 |

## 7 来源

官方：Blender Manual（Solve / Cameras / EEVEE Sampling / Viewport Shading）、PFTrack（Camera Solver / Estimate Focal / Lenses and Camera Tracking / Types of Camera Movement / Feature Tracking）、fSpy Basics、3DE4 devblog、Disney Animation（Layout）。
从业者/教学：Level Design Book（Blockout / Metrics / Modular）、World of Level Design、Animschool（blocking plus / splining 101 / walk cycle）、Animation Mentor（stepped vs spline / moving hold / staging / twinning / hands）、Pluralsight、Foundry、Artemisia、Animator Island、algarcia.org（动画物理 PDF）、BlenderArtists、GameDev.SE、FXiation、Silver Monkey、CGWire、VFS、AWN、Blender Studio、Learn About Film、StudioBinder、Filmmakers Academy、Pixelwolf。
第四轮补充（2026-11-18）：RED 101 摇镜 7 秒规则 <https://www.reddigitalcinema.com/red-101/camera-panning-speed>、ASC 运镜与机位两篇 <https://theasc.com/article/shot-craft-camera-movement/>、Adobe dolly zoom <https://www.adobe.com/creativecloud/video/production/cinematography/camera-shots-and-angles/dolly-zoom-shot.html>、ToonBoom 缓动以帧计 <https://docs.toonboom.com/help/storyboard-pro-20/storyboard/camera/add-ease.html>、Sony Cine 走位 <https://sony-cinematography.com/articles/the-cinematographer-and-scene-blocking/>、StudioBinder 走位 <https://www.studiobinder.com/blog/blocking-and-staging-scenes/>、Dramatics 走位 <https://dramatics.org/blocking-101/>、BJSM 步频 <https://bjsm.bmj.com/content/52/12/776>。

完整 URL 见 `20261117b\白模制作经验调研与落地.md` 第 8 节、`20261117b\sub-camera\camera-rules.md` 与 `20261118a\sub-camera\camera-rules.md`、`20261118a\sub-staging\staging-rules.md`。
