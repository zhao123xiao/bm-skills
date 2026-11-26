# 走位、动作设计与打斗（白模/无脸版）

> 适用：白模里"人怎么站、怎么走、怎么停、怎么打"——没有脸、没有声音，靠剪影、肩线、头朝向和步伐读意图。
> 可信度：**A**=官方/一手从业者（ASC/DGA、戏校、生物力学论文）；**B**=行业教学；**C**=工程约定（无外部来源）。
> 下方人体距离、步态速度/步长等数字是镜头 blocking 的参考先验或项目推算；除非绑定当前角色尺度、FPS 和源片测量，不得用作 L3 的硬验收阈值。

## 1 Blocking：四元组与空间语法

- **每条走位 = 谁 / 从哪 / 到哪 / 触发（台词或事件）**。缺第四项 = 没动机，白模里会变成"随机平移"（A，CuePad）。
- **Blocking 与机位是同一轮迭代**：先排 blocking 草稿，再用取景器"拍"机位，再回修走位让位/遮挡；**错的是把其中一步冻结**（A，ASC + The Third Floor）。
- **距离即语义**：0.6 m（两英尺）是"中性距离"，什么都表达不了；亲密 0.3–0.5 m、社交 0.9–1.2 m、对峙 1.2–2.0 m（带为 C）。对峙戏**不要贴脸**——真实的人回避冲突，留距离才有升级空间（A）。
- **不要站在同一平面**：两人连线与相机光轴夹角 ≥20°，两人朝向差 ≥30°；同镜至少 3 个深度层（近/中/远），相邻层间隔 ≥0.5 m（A）。
- **高低差**：站/坐/跪/卧，同镜内头顶高度差 ≥0.3 m 或至少一人非站立；坐/站是权力动作（A/B）。
- **让位与开 3/4**：不要挡住另一角色的靠相机侧；对话时躯干朝相机偏 30–45°（角度为 C），不要 toe-to-toe 背对镜头（A）。
- **转身朝相机方向转**（脸圆朝观众）；指示/递物用**远侧手**，下跪用近侧膝，保持身体对相机开放（A）。
- **长镜头**：重要信息始终在画内；新主体进画前，旧主体先移出视野腾位置（A）。
- **用 move 标 beat**：每个 beat 边界 ±3 帧内有 move 或姿态变化；信息密集段保持静止（A）。
- **多机位一致性靠 mark**：同一场各机位复用同一份走位关键帧与地面坐标（误差 ≤0.05 m）；实拍是 stopping rehearsal + 彩带标记 + stand-in（A）。

## 2 步态：三件套（本项目最该固化）

| 量 | 常速参考先验 | L3 历史示例（4.5.16 / 2.315 m） | 依据 |
|---|---|---|---|
| 速度 v | **1.40 m/s**（1.10–1.65） | 1.63 m/s | 设计规范/综述（A）+ Froude 推算（C） |
| 步频 spm | **120 步/分**（12 帧/步 @24） | 105 步/分 | 生物力学区间（A）+ 推算 |
| 步长 step | **0.72 m**（0.70–0.73） | 0.93 m | `step = v/(spm/60)`（B/C） |
| 每步帧数 | **12 帧 @24 fps**（常速偏快/城市步速示例） | **13.7 帧 @24 fps** | `fps × 60 / spm`（示例按 24 fps；本片按探测到的 FPS 重算） |

- 步频分级：慢 60–79 / 中 80–99 / 快 100–119 / 更快 120+ 步/分（A）。
- 散步/室内在 24 fps 下约用 **14–15 帧/步**；其他帧率按 `fps × 60 / spm` 换算；不要把所有走都打成 12 帧。
- **步态三件套必须自洽**：`实际位移/步数 = step ±10%`，`v = step × spm/60 ±10%`。只改其中一个会出现"腿在走、人没动"或"步频对、速度错"。

## 3 动作节拍：可 K 的帧数档

| 动作 | 默认帧数 | 级别 |
|---|---|---|
| 主姿势 hold | **6–12 帧**（1/4–1/2 秒）观众才读得清 | A |
| slow in/out | 4–8 帧 | A |
| 直线中间帧 | 1–2 帧 | A |
| anticipation | **4 帧（±2）** | A |
| 起步前倾 | 前 2–4 帧躯干前倾 ≥5° | B |
| 刹车/停止 | 前 2–4 帧后仰/制动 ≥3° | B |
| 落地缓冲 | 落地后 COG 下沉 ≥0.02H，恢复 ≥2 帧 | B |
| 转身 180° | 16–24 帧（含预备步） | A 机制 / C 时长 |
| 坐→立 | 1.2–1.8 秒（椅高 0.43–0.45 m） | A/B |
| 开门 / 递物 | 开门 0.8–1.2 s；递物 伸手 6–8 + 交接 4–6 + 收回 6–8 帧 | C（无来源） |

**打斗只做一层**：攻击**越过身体或停在目标前**（out of distance），靠撞击音（knap）+ 受击者反应让观众相信命中；**反应帧不得早于命中帧**（`react - impact ∈ [0,2]`）。命中帧双方躯干最小间距 ≥0.35 m，攻击末端到受击部位 0.05–0.20 m。

## 4 无脸可读性（白模核心）

- **静音测试**：关掉声音看画面，能否读出关系与剧情——白模正好没有声音，直接可用；建议两位独立观看者，**3/4 能读出动作类别**才算过（阈值为 C）。
- **剪影在相机视角检查**，不是工作视图；抽 4 个关键姿势做纯黑剪影，能读出动作 ≥3/4。
- 可读性五件套：**剪影 + 肩线 + 头朝向 + 脊柱单一弧线 + 焦点让位**。
- **焦点让位**：两个同样大小的角色同时动，观众会分心；非焦点角色幅度压到焦点的 **≤30%**（A）。
- 头/手比躯干**滞后 0–2 帧**（同帧到位=僵硬，>3=拖沓）。
- 手臂不可用时（见 `character-l3.md` §3.2.1）的替代通道：**肩线 roll ±10–15°、躯干 yaw ±10°、头朝向、步幅方向、道具接触点用空物体**；手部机检 S10 降级为 `unknown`，**不得写 pass**。

## 4.1 遮挡动作返修：只改可见且可证的局部

以下是把制作经验与编辑研究转成返修顺序；不是给 R2 套一个全身轨迹求解器。

1. **先锁镜头、人物和事件窗。** 在目标摄影机下取源片相邻帧；记录 source index/PTS、`actor_id`、当前可见侧，以及肢体最后可见/首次遮挡/末次遮挡/重新出现的位置。出画和被遮挡分开标。不可见区间只保留未知范围，不镜像补另一只手、不用前后可见姿势臆造遮挡内轨迹。
2. **先修姿势，再修时序。** 先冻结起势、主动作/极值、释放/恢复这些可见关键姿势，检查轮廓、line of action、关节前后关系和相机投影。轮廓或身体关系错，先改姿势而不挪事件帧；姿势读得通但节拍早/晚、hold 太短/长，再改事件起止与局部间距。每轮只改变一个诊断项，避免用 timing 掩盖姿势错位。
3. **沿身体参考看可见侧轨迹。** 在屏幕坐标逐帧看手腕相对肘/肩、肘相对肩/胸、膝/踝相对髋等可见点；同一段同时看躯干参考点，区分 root/机位投影变化与肢体相对变化。参考点必须在该帧实际可见；点被遮挡后停止追踪并记 unknown。屏幕弧线用于发现折返、突跳、弧线反转和不合理停顿，不等于世界轨迹或解剖真值。
4. **把起势、动作、保持、释放分开。** 为每段写清准备/起势、加速或发力、极值/接触候选、hold、释放/恢复分别在哪些帧可观察。被遮挡的接触、发力侧或释放时刻用有界窗口，不填一个虚假的精确帧。姿势关键点之间的变化应保留节拍差异；不要把全片或整个 Action 一次性 smooth。
5. **复查局部邻帧后再扩范围。** 对每个改动至少回看前一帧、目标帧、后一帧，并延伸到相关遮挡边界两侧，确认剪影进入/离开遮挡没有闪跳、穿换侧或突然多出肢体。只有局部证据无法解释时才扩大到整个事件窗；返修后再检查同一角色其它可见肢体及同伴/道具是否被连带改变。

**证据与适用边界。** Justin Sklar（Disney《Frozen》动画师）在 [AnimDesk 访谈](https://www.animdesk.com/justin-sklar) 描述先用 blocking 定重要姿势/节拍，再跟踪 hips、chest、nose、elbows、wrists 等画面可见弧线；Jonathan Colin（Lead Gameplay Animator）在 [AniMotionX 访谈](https://www.animotionx.com/post/interview-jonathan-colin-readability-silhouette-and-gameplay-animation-secrets) 强调起势与 follow-through pose 的轮廓对比，并逐帧找单帧朝向/过长blend错误。Autodesk Research 的 [TimeTunnel](https://www.research.autodesk.com/publications/timetunnel/) 将关键姿势与逐关节轨迹放在同一时空视图；CHI'24 新手实验（n=12）中 KeyPose 使寻姿势操作数降低 34.68%、姿势编辑耗时降低 46.17%，Trajectory 单独使用未显示显著主效应；专家实验 n=5 认为轨迹叠加直观但可能视觉拥挤。该研究输入是 mocap 角色，不是真实遮挡源视频或 L3 真值。作者的 [AutoKeyframe 论文](https://doi.org/10.1145/3721238.3730664) 与[公开实现](https://github.com/Cr7st/AutoKeyframe)使用全局 root trajectory 加稀疏关节提示生成关键帧；仓库代码设置 9 帧 keyframe 最小间隔，未发布论文的 Motion In-Betweening 模块，替代方案需 10 帧上下文，不能用于本项目 3 帧遮挡修复。核读状态、R2 样本和本地小试见 `D:/3D-test/whitebox-skill-work/bm-skills-1.5.0-validation/motion/readback.json`。

**新增的一手制作流程核读与去重。** Blender Studio 的 [Animating for Project DogWalk](https://studio.blender.org/blog/animations-for-dogwalk/) 是本地检索中未收录的第一方制作记录：电影镜头的 beats 由 storyboard/previs 建立，批准镜头仍可能有 retakes；游戏动画则更循环、模块化。Blender Studio 的 [Shot Production Artist Guide](https://studio.blender.org/tools/artist-guide/shot-production/animation) 与 [Sprite Fright 动画经验](https://studio.blender.org/blog/sprite-fright-animation-tips-learned-hard-way/)已在 `character-observation-practice.md` 覆盖意图沟通、blocking 早期反馈、简化姿势和逐帧检查，因此不在此重复一套通用流程。可执行的本项目补充仅限证据绑定：把原片可见袖缘按 source index/PTS 和像素坐标描成有限折线，头肩交叠区单独标 `uncertain`；派生工程只改一个 pose channel/key，再用同一相机渲染中心帧及两侧留出帧。坐标线是二维可见轮廓，不是骨骼中心线；制作流程来源不提供本片旋转角真值。核读与 R2 本地验证界限见 `D:/3D-test/whitebox-skill-work/bm-skills-1.5.2-validation/motion/research-readback.md`。

**R2 190–192 本地观察。** 父源 A（钢琴师）可辨认的深色抬臂斜穿画面中央；另一侧上肢受遮挡，不能据此认定只有一只手抬起。R2 红模却连续显示头部两侧分开的 U 形双前臂轮廓；把可见侧姿势作为待修，把隐藏侧和接触保持 unknown。父源 B（同伴）的抬臂方向可见，但手端受画幅限制，不能由这三帧确认手部轨迹或琴沿接触。本地 RGB 角色色蒙版质心在三帧间变化很大，但相机也在动、人物遮挡比例也在变，整个人物蒙版不是 root/关节点；不得据该质心自动平滑或直接改角色轨迹。

本地试验详情与数值在 `D:/3D-test/whitebox-skill-work/bm-skills-1.5.0-validation/motion/r2-screen-motion-test.json`：A 红蒙版质心 190→191 移 720.63 px、191→192 移 436.03 px；B 蓝蒙版分别移 480.96 px、211.35 px。相机同时有平移且蒙版是单个连通大块，所以这些数只作为“整人颜色中心会误导”的反例；正式动作返修仍要看配对帧中可见侧关节/剪影相对躯干的轨迹。

## 5 机检项（S，可直接落脚本）

> 统一用 evaluated mesh 世界坐标；脚底间隙与补偿必须读取当前 Blender/资产/姿态的 `sole_z_m`，不得固定补偿历史 0.114 m。

| ID | 检什么 | 判据 |
|---|---|---|
| S01 | 脚底接触 | 支撑脚最低 z ∈ [−0.01, +0.02] m；非支撑脚 ≥0.05 m |
| S02 | 支撑脚不滑 | 支撑相相邻帧水平位移 ≤5 mm；整段 CV ≤5% |
| S03 | 步幅自洽 | 实际位移/步数 = step ±10% |
| S04 | 速度自洽 | `v = step × spm/60` ±10% |
| S05 | 质心高度 | 站立 0.53–0.57H；行走波动 0.015–0.04H；非蹲跪不得 <0.45H |
| S06 | 起步/刹车 | 起步前 2–4 帧前倾 ≥5°；停止前后仰 ≥3° |
| S07 | 落地缓冲 | 落地后 COG 下沉 ≥0.02H，恢复 ≥2 帧 |
| S08 | 转身角速度 | 首末 ≈0（<5°/帧），峰值在中段，≤35°/帧 |
| S09 | 头/手滞后 | 头 yaw 峰值 − 躯干 yaw 峰值 ∈ [0,2] 帧 |
| S10 | 手与道具 | 抓握帧手心到握点 ≤0.05 m；释放后 ≥0.10 m（手臂不可用时 unknown） |
| S11 | 出画帧 | 越界帧 = 预设 ±1；出画前 ≥6 帧眼线在画内 |
| S12 | 遮挡次序 | 事件起止帧与 plan 差 ≤1 帧；深度符号翻转帧唯一 |
| S13 | 剪影可读 | 4 个关键姿势，≥3/4 能读出动作 |
| S14 | 站位形状 | 两人连线与光轴 ≥20°；朝向差 ≥30°；不得双人平行正对相机 |
| S15 | 打斗 | 命中帧躯干距 ≥0.35 m；末端距 0.05–0.20 m；`react−impact ∈ [0,2]` |
| S16 | 轴线 | 俯视机位相对角色连线叉积同号 |
| S17 | 群演队形 | 代表位与 plan 差 ≤0.3 m；个体不做独立表演骨骼 |
| S18 | 动作锁定 | 同场多机位复用同一 `blocking_keyframes`，地面误差 ≤0.05 m |

## 6 与旧条款的差异（已裁决）

| 旧写法 | 新写法 | 性质 |
|---|---|---|
| `craft.md` §2.5"镜头/构图→机位→走位→运动" | **走位草稿 → 机位 → 构图 → 运动**（两轮迭代，不冻结） | 冲突，改 |
| §3.3"12 帧/步 = 标准" | 12 帧 = **常速偏快/城市步速**；散步 14–15 帧 | 标签错，改 |
| 只按 `rig.scale` 换算速度 | 加 **step + spm + v 三件套** 与 L3 13.7 帧/步 | 缺口，补 |
| 手臂不可用但没有替代方案 | 加肩线/躯干/头/道具空物体替代；S10 降 unknown | 缺口，补 |
| 无打斗条款 | 加打空 + knap + 反应；`react−impact ∈ [0,2]` | 缺口，补 |
| 交付检查只有 rig 项 | 加 S01/S03/S04/S13 三项动作质量 | 缺口，补 |
| `SKILL.md`"先 spacing 后 timing" | 统一为"姿势可读 → 每姿势停留 → 过渡" | 措辞，改 |
| CONSTANT→BEZIER 整体切换 | 保留 CONSTANT 打姿势；**禁止整体切换**，改 copied pairs + plateau | 流程冲突，改 |

## 7 未取到 / 被否掉

**未取到**：转身/开门/递物/坐立的绝对时长（均为 C）；打斗 BPM；"8 拍"beat 数规范；横向出画/screen direction 的一手规范；COG 55% 的外部来源；Fourth Down 的原始出处。

**被否掉**：blocking 必须先于机位（实为迭代）；"贴脸对峙更有张力"（真实反应是回避）；"安静=没表演"（静止是标点）；"手部动作可以后期再说"（无脸时手是主要语义通道之一）。

## 8 来源

A/B 级 21 个，含 ASC/Sony Cine《The Cinematographer and Scene Blocking》<https://sony-cinematography.com/articles/the-cinematographer-and-scene-blocking/>、DGA 署名文、StudioBinder《Blocking and Staging》<https://www.studiobinder.com/blog/blocking-and-staging-scenes/>、Dramatics《Blocking 101》<https://dramatics.org/blocking-101/>、CuePad《Stage Blocking Guide》<https://cuepad.app/stage-blocking-guide>、Friends of the Groom《Stage Conventions》<https://www.friendsofthegroom.org/stageconventions>、Animation Mentor、AnimSchool、BJSM 步频研究 <https://bjsm.bmj.com/content/52/12/776>、Physiopedia STS <https://www.physio-pedia.com/30_Seconds_Sit_To_Stand_Test>、befores&afters（Halon 流程）<https://beforesandafters.com/2020/03/04/what-actually-happens-when-a-director-asks-you-to-previs-a-scene/>、VFX Voice。

抓取失败：NoFilmSchool 两篇（导航壳）、studentfilmmakers 打斗文（付费墙）、The Third Floor 与 Halon 官网（无正文）。

### 2026-11-24 S03 单变量投影试修（未接受）

在 `D:/3D-test/whitebox-skill-work/bm-skills-1.5.2-validation/motion/` 标出原片 source 191 的有限袖缘折线与独立 unknown 头肩交叠区；真实片段是父源 170–211、25 fps、42 帧同步上下画面，含 source 190 切点。单变量副本仅改 A 的 `upper_arm_fk.L.rotation_quaternion` 在 source 191 / Blender frame 192 的一把 17° 测试键；这是探路参数而非测得真值。渲染 190–192，并提交 `projection-trial-review-board.png` 供独立静帧复核。留出帧未改 key 但 192 的 evaluated pose 受曲线插值影响，不能当作统计独立或无干预控制；影片样例也只证明有 1.68 秒局部语境，并未完成全动作区间的原速审核。只有审核判明轮廓有明确胜者后才可决定下一次方向；当前状态是探索、保留未知、原问题未关闭。

