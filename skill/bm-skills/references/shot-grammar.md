# 镜头语法与构图判据（白模逐帧复刻用）

来源：2026-11-17 对 StudioBinder / PremiumBeat / Adobe / Sony Cinematography（ASC 署名）/ Peachpit / Wikipedia / Neil Oseman 的抓取，规则表与未取到清单见 `D:\3D-test\whitebox-research\20261117d\sub-grammar\grammar-rules.md`。凡标「推算」的百分比都是按 §0 公式算出，不是原文引用。

**先记住一条**：影视语法只给**解剖 landmark**（肩/胸/腰/膝），**没有**给"头占画面百分之几"的一手规范。百分比只能当辅助阈值，主判据用 landmark 裁切线。

## 1 景别与裁切线（主判据）

| 景别 | 下沿裁切线 | 说明 |
|---|---|---|
| 中全景（MS/knies） | 膝上 | — |
| 中景（MS） | 腰 | "waist up" |
| 中近景（MCU） | 胸口 | "chest up"，头+肩+胸 |
| 特写（CU） | 肩 | "starts at the shoulders and ends at the top of the head"，**整头 + 少量余量** |
| 大特写（ECU） | 额头上方（头顶出画） | 头部被裁是 ECU 的合法定义，不是错误 |
| 牛仔镜头 | 大腿中段 | — |

- **禁止**把下沿切在膝、踝、腕、下巴、眼——这是最常见的"看起来差一点"的来源。
- 白模头部是球体，没有五官，**CU 只能表达"头的大小、朝向、在画面里的位置"**，不要试图用 CU 表达表情；原片是面部近景时，白模对齐的是构图与头部运动，不是表情。
- 行业 previz 的近景做法是**"不做脸"**：需要近景时把整个场景（含动画）复制到新 Scene、只换一台怼脸相机（Blender Studio 正式流程同样是"先 wide，再 derive close-up/insert"）；替身默认用有肢体的 capsule/灰 mannequin，需要区分身份时用 2–3 个签名特征（兜帽、护目镜、手提灯）代替五官。**没有"blockout 禁止面部特写"的明文教条**，但也没有靠建五官做近景的反例项目。

出处：StudioBinder close-up / extreme-close-up / shot sizes；Noam Kroll（PremiumBeat）。

## 2 眼线与头顶留白

- **眼线放在画面上 1/3**（`y/H≈0.33`）；来源同时把"眼线只有 28%"举为**头顶留白不足**的反例 → 机检给 `0.28–0.38` 带宽，**不要卡 33% 单点**。
- **越近，头顶留白越少**：MS/MCU `0.02–0.08 H`；CU `0–0.04 H`；ECU 头顶出画。`>0.10 H` 判"头太空"（dead space），`<0` 判"切头"（CU 除外）。
- 留白过多是首要构图错误；典型反例是头顶留出"一英尺（≈30 cm）"。
- 头部被裁的语义是压迫/幽闭；留白过多是"不安定/空"。

## 3 头高百分比（辅助阈值，推算）

| 景别 | 头高 / 画高 |
|---|---|
| MCU | 35–50% |
| CU | 60–80% |
| ECU | >100%（裁切） |

同一镜头内不得来回跨档（MCU↔CU 会让剪辑/对比判读跳变）。

## 4 3D 专用：用距离反解焦距（不要照搬实拍"85mm 几米"）

实拍的"85 mm 全身 3.5 m / 半身 2 m / 头肩 1 m"只在 36×24 全画幅成立。**3D 里焦距只决定视场角，透视压缩完全由相机距离决定**。复刻时先锁"相机—人物距离"或"头高比"，再反解焦距：

```
垂直画幅高  H = d × S_v / f          （S_v = 传感器高，36×24 画幅为 24 mm）
头高比      r = h_head / H = f × h_head / (d × S_v)
→ 求焦距    f = r × d × S_v / h_head
```

- 本片画幅 2674×1120（2.3875:1）：按"片门宽 36 mm"假设推得 `S_v = 36 / 2.3875 = 15.08 mm`。**这是假设值**：若原片是裁切/变形/超 35，整条链会整体错一个常数。能测就记 `hfov_deg`（Blender 锁 `sensor_fit='HORIZONTAL'` 后设 `angle_x`），不能测就把 `sensor_mm_source` 标 `assumed`，误差预算 ±5%。
- L3 头部球体直径约 **0.30 m**。这个数原是按 "85 mm / 3.4 m / 头占 50%" 反推的，**与焦距互为前提（循环论证）**；要用它反解焦距，必须先用独立来源实测：在 Blender 里取 L3 头部球体的世界包围盒/顶点跨度，记录 `head_diameter_m`，再用下式。0.30 只能当量级参考，不得进尺度链。
- 头占 50% 时：35 mm → 1.40 m；50 mm → 1.99 m；85 mm → 3.38 m；105 mm → 4.18 m（按上述假设，仅作构图换算）。
- 头占 60% 时：85 mm → 2.82 m；50 mm → 1.66 m。头占 40% 时：85 mm → 4.23 m。
- **机位高度是离散档位，不是连续常量**：地面 / 膝 / 肩 / 眼平 / 高角 / 顶视 / 荷兰角。**眼平档**取 0.90–0.93 × 角色身高（1.82 m → 1.64–1.69 m）；**肩高档**（约 1.25–1.45 m）是"眼平的亚军"，带轻低角语义；低角/高角镜**不要**用眼高常量去判"高度错"。改 `rig.scale` 后同步改相机高度。荷兰角经验值 `roll ∈ [5°,20°]`，>20° 记强风格（C）。

## 5 朝镜头走来 / 出画

- 朝镜头走＝**自动走进近景**，情绪强度随距离上升，**不需要中途切镜**；走远＝走进远景、强调环境。纵向运动天生比横向更有戏。
- 出画只允许发生在镜头末帧或明确的"离开"事件；**穿出画面前必须至少 6 帧眼线仍在画内**（工程约定，未验证），否则观众读不到"他走了"。
- 做法：把"到达镜头平面"定在镜头末帧，反推速度：`v = (d_start − d_end) / 帧数 × fps`；末帧距离取 **0.6–0.9 m**（贴脸但不穿模）。
- 头高序列应单调递增（允许平台段）；末帧头高 >100% 时，检查前 6 帧眼线是否可见。

## 6 单镜头内的"近身段—暗帧段—远景段"

- **黑场是章节符**：只用于主题/时间/地点断点，**不是节奏工具**；"同地点稍后发生的事"用黑场"不自然"。
- **行业做夜戏/近黑帧的方式不是"压曝光到全黑"**：Halon 的第一遍 previz 是 Maya **grayscale**，直接送 editorial 对 pacing，光照是之后的 pass；"暗"的合法表达是**保底照度 + 有动机的光池造剪影**（ASC《Obsession》：整栋楼 black void，门廊顶一排灯做 pool of light，角色成剪影，黑但边缘有形状）。"如果没布光，它就会消失"——全黑区没有信息，也会在编码里出噪声。
- **"白模对比视频里的近黑帧该做黑场还是留灰模"没有行业约定**（6 组查询未取到）。采用"**可判读优先**"：不要压成纯黑，保留一条极窄发光面 + 主体轮廓（**≥ base 的 0.05，且 8-bit 值 ≥12/255；中间调占比 ≥12%**），让观众能看出"人还在、门缝在哪"。8:1 的对比仍"bright but still modeled"，只要留黑参考就成立——不可读来自"没有黑位参考 + 没有中间调"，不是来自高对比。
- 全黑时段在 editorial 上是 slug/黑场事件，长度＝实拍帧数；不要用"渲染出来的黑"冒充转场。
- 同一机位、同景别直接跳＝**jump cut**，属错误语言；原片若在同一 shot_id 内换机位，应视为**真切点**：换机位即换 shot（独立 Scene / marker 切相机），不要用同一相机"瞬移人物"伪造。previz 惯例是 **one shot per scene**、每镜头独立灯光集合 `_{shot}.lighting_`。
- 复刻判定（M07）：每次换段必须至少改变一项——景别、机位角、主体、黑场；四项都不变且动作不连续 → 报错。

## 7 跟摇（人物跑远、镜头慢慢摇）

- 跟摇的定义是"把移动主体保持在画面中"；相机只转不移 = pan（位移 <1% 主体距离），相机跟着走 = tracking/dolly，别混记。
- 摇镜三错拆成三条可机检：**太快**=屏幕速度 >1 屏/7 秒；**不匀**=匀速段速度变异系数 CV >0.15；**无目的**=没有 `follow/reveal/pov/omniscient` 动机标签。
- **速度上限（RED 官方，A 级）**：一屏 / 7 秒 = **0.143 画幅宽/秒**，与镜头/传感器无关；等价 `角速度 ≤ 该轴 FOV / 7`。50 mm ≈5.7°/s、35 mm ≈7.7°/s、85 mm ≈4.1°/s、20 mm ≈12.0°/s。高能场景可更快，但必须写明理由；close pass-by 可短暂豁免。
- **起收**：两端各留 **≥6 帧（建议 12 帧）run-up/run-out**，并把 `usable_in/out` 写进计划；剪辑再删多余。
- 机检：摇镜期间人物中心 x 偏离画面中心 ≤ ±0.15 W，且**相机到主体距离变化 ≤5%/镜**（pass-by 段豁免）；yaw 不得出现"停—跳—停"。

## 8 相邻镜头与连续性

- 同主体换机位：**变角 ≥30° 或 焦距变 ≥20 mm 或 景别跨一档**（三选一）；只针对**同一主体的相邻两镜**，不是通用构图规则。相邻镜头不要同景别（宽+近天然可剪，近+近不同角度剪不到一起）。
- 反打/对拍：**默认同景别（头高比）+ 同眼线高度**；焦距、距离、高度都**允许有理由的不一致**（Alien 的反打一低一平、一中景一近景仍成立），理由写进镜头记录。"同动静"为 C 级约定。
- 180° 轴：全场只在一侧拍。**合法重置只有三种**：①中性机位（相机落在轴线上，正对脸/后脑）；②一个镜头内**看得见地**穿越轴线；③切到无方向镜头（cutaway）。现条款只写"跨轴必须让观众看见移动"，会把中性机位/cutaway 误判为越轴。
- 同场屏幕方向：相邻镜主体屏幕 x 速度符号应一致（左→右后接右→左会"jarring"）；反向必须标 `intentional`。
- 白模六镜里，shot_02（近景）与 shot_01/shot_03 的景别差要 ≥1 级；shot_04 的"近身→远景"本身就是景别差，天然可剪。

## 9 安全区

- 动作安全区 **90%**（SMPTE ST 2046-1 改为 **93%**），标题安全区 80%。
- 白模：除刻意出画外，人物与手部动作保持在 93% 内；靠墙/靠门框时优先"人物与背景元素的关系"，不要把人贴到画面边缘（short-siding 的语义是被逼到角落/孤立）。

## 10 可机检项（可直接落脚本）

| ID | 判据 | 阈值 |
|---|---|---|
| G01 | 下沿裁切线 | 只允许腰/胸/肩/额上；禁止膝、踝、腕、下巴、眼 |
| G02 | 眼线高度 | `y/H ∈ [0.28,0.38]`；CU 可放宽到 `[0.22,0.35]`；ECU 不适用 |
| G03 | 头顶留白 | MS/MCU `0.02–0.08H`；CU `0–0.04H`；`>0.10H` 或 `<0` 报错 |
| G04 | 头高比 | MCU 35–50%，CU 60–80%，ECU >100%；镜内不跨档 |
| G05 | 出画前眼线可见 | 穿出画面前 ≥6 帧眼线在画内 |
| G06 | 换段合法性 | 景别/机位角/主体/黑场至少变一项 |
| G07 | 跟摇稳定性 | 人物中心 x 偏离 ≤±0.15W；距离变化 ≤5%；yaw 无停跳 |
| G08 | 相邻镜可剪 | 景别差 ≥1 级 **或** 机位角差 ≥30° **或** 焦距差 ≥20 mm（仅同主体） |
| G09 | 摇镜速度 | 任意 7 秒窗口屏幕位移 ≤1 画幅宽（swish/pass-by 豁免） |
| G10 | 摇镜匀度 | 匀速段 CV ≤0.15；无 >2× 均值尖峰 |
| G11 | 起收帧 | 有运动的镜头两端各 ≥6 帧 run-up/out（或显式 `no_runup`） |
| G12 | 推/变焦区分 | 背景-主体相对位移 <0.5%W=zoom、>2%W=dolly，与记录不符即报 |

## 11 未取到（不要编）

头高百分比的一手出处；黑场最短帧数规范；低模/白模近景专门教程；中国平台官方安全区；走/跑速度与焦距的定量关系；**横向出画/屏幕方向的一手规范**；靠墙/门框的定量禁忌；cut/dissolve/black 决策树。

## 12 主要来源

- 景别/特写定义：<https://www.studiobinder.com/blog/close-up-shot/>、<https://www.studiobinder.com/camera-shots/shot-size/extreme-close-up-shot/>、<https://www.studiobinder.com/blog/types-of-camera-shots-sizes-in-film/>
- 眼线/头顶留白：<https://en.wikipedia.org/wiki/Headroom_(photographic_framing)>、<https://www.premiumbeat.com/blog/common-framing-errors-in-cinematography/>
- 朝镜头走 / 纵向运动：<https://www.peachpit.com/articles/article.aspx?p=3089307&seqNum=5>
- 跟摇/安全区：<https://www.adobe.com/creativecloud/video/production/cinematography/camera-shots-and-angles/close-up-shot.html>、SMPTE ST 2046-1（动作安全区 93%）
- 夜戏/近黑帧：<https://beforesandafters.com/2020/03/04/what-actually-happens-when-a-director-asks-you-to-previs-a-scene/>、<https://theasc.com/article/obsession-cinematography-clemons/>、<https://sony-cinematography.com/articles/night-lighting---part-1---tackling-large-night-exteriors/>
- 近景"不做脸"/derive close-up：<https://studio.blender.org/tools/artist-guide/shot-production/lighting>、<https://blenderartists.org/t/help-with-shots-and-scene-setup-in-blender-for-animated-films/1529094>
- 完整规则表与未取到清单：`D:\3D-test\whitebox-research\20261117d\sub-grammar\grammar-rules.md`、`...\sub-previz\previz-rules.md`
- 摇镜 7 秒规则（A）：<https://www.reddigitalcinema.com/red-101/camera-panning-speed>
- 轴线三种重置、30° 三选一：<https://www.studiobinder.com/blog/what-is-the-180-degree-rule-film/>、<https://www.filmmakersacademy.com/glossary/30-degree-rule/>
- 反打/覆盖：<https://www.studiobinder.com/blog/shot-reverse-shot-cutaways-coverage/>、<https://theasc.com/article/shot-craft-where-do-you-put-the-camera/>
- 屏幕方向：<https://www.studiobinder.com/blog/what-is-screen-direction-in-film/>