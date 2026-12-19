# 镜头语法与剪辑连续性

本文归纳可复用的镜头、运镜和剪辑检查项。具体数值、镜头表、源片、候选和用户意图由当前任务配置提供。行业来源解释语义，不自动构成项目硬门槛。

## 1. 运镜分类

记录 `static`、`pan`、`tilt`、`dolly`、`zoom`、`truck`、`pedestal`、`orbit`、`handheld`、`crane`、`whip` 等类型，并说明主运动、同拍辅助、动机、视差、HFOV、速度趋势和不确定度。zoom 只改变 FOV，dolly 改变透视。纯旋转、平移和混合运动分别记录。

## 2. 关键帧与速度

使用起点、转折/峰值和终点等必要状态打键。每次修改回放相邻区间，检查抖动、回弹、突变、遮挡和构图。缓入/缓出、匀速段和手持噪声按当前源片测量与项目配置记录，不能套用历史片段的秒数或像素值。

## 3. 动机与 blocking

每条相机运动属于 follow、reveal、POV 或 omniscient 等已说明动机。相机服务于经过审核的 blocking，不以相机运动强迫角色走位。走位、机位、构图和运动可以迭代，但每轮绑定单一假设和证据。

## 4. 轴线与衔接

相邻镜头记录屏幕方向、视线高度、景别、HFOV、轴线位置和剪切动机。跨轴时使用中性机位、镜内可见穿轴或无方向 cutaway 等明确重置。match on action、反打、coverage 和 cutaway 记录切点帧及动作连续性。任何反向或跳切例外写明意图。

## 5. 验收边界

相机计划先校验，再由同一计划写入派生工程，最后由独立 Q0 审核。残差、关键帧数量、可播放性或单帧构图通过不能替代逐帧视觉审核。具体来源和历史研究材料保留在知识库，当前任务只引用适用的条款。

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
## 12 主要来源

- 景别/特写定义：<https://www.studiobinder.com/blog/close-up-shot/>、<https://www.studiobinder.com/camera-shots/shot-size/extreme-close-up-shot/>、<https://www.studiobinder.com/blog/types-of-camera-shots-sizes-in-film/>
- 眼线/头顶留白：<https://en.wikipedia.org/wiki/Headroom_(photographic_framing)>、<https://www.premiumbeat.com/blog/common-framing-errors-in-cinematography/>
- 朝镜头走 / 纵向运动：<https://www.peachpit.com/articles/article.aspx?p=3089307&seqNum=5>
- 跟摇/安全区：<https://www.adobe.com/creativecloud/video/production/cinematography/camera-shots-and-angles/close-up-shot.html>、SMPTE ST 2046-1（动作安全区 93%）
- 夜戏/近黑帧：<https://beforesandafters.com/2020/03/04/what-actually-happens-when-a-director-asks-you-to-previs-a-scene/>、<https://theasc.com/article/obsession-cinematography-clemons/>、<https://sony-cinematography.com/articles/night-lighting---part-1---tackling-large-night-exteriors/>
- 近景"不做脸"/derive close-up：<https://studio.blender.org/tools/artist-guide/shot-production/lighting>、<https://blenderartists.org/t/help-with-shots-and-scene-setup-in-blender-for-animated-films/1529094>
- 摇镜 7 秒规则（A）：<https://www.reddigitalcinema.com/red-101/camera-panning-speed>
- 轴线三种重置、30° 三选一：<https://www.studiobinder.com/blog/what-is-the-180-degree-rule-film/>、<https://www.filmmakersacademy.com/glossary/30-degree-rule/>
- 反打/覆盖：<https://www.studiobinder.com/blog/shot-reverse-shot-cutaways-coverage/>、<https://theasc.com/article/shot-craft-where-do-you-put-the-camera/>
- 屏幕方向：<https://www.studiobinder.com/blog/what-is-screen-direction-in-film/>
