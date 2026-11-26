# 动态灯效与时序诊断

本参考只回答：画面亮暗变化能否支持在某个镜头、某个事件窗口修改灯光？白模项目优先保持可测、可比、可复跑；不做炫光特效创作，也不对全片套去闪滤镜。

## 先沿用已有结论

- 本项目固定曝光、View Transform 和基础灯光，详见 `lighting.md`。旧三点灯、功率和灰阶阈值仅是特定项目的起始先验，不是本轮重新调研对象；三点布光不能解释每次时变亮度，也不证明画面里的物理光源数量。
- R1/R2 测绘已确认 S02 为源索引 110–189；149 与 152 已人工记录为同一镜头内的亮度变化，不是切镜。现行镜头表只在 110、190 处登记切点。依据 `D:/3D-test/whitebox-skill-work/ocean-piano-11/production-20261123/orchestration/shots.json` 及 `measurement/keyframe-survey.md`。本轮复用这些决定，不重新提议 149/152 切镜，也不把同一沙龙误作同一机位或固定构图。
- 原 review 中“先做几何/遮挡测绘、不可把相关性当真实运动或因果”的约束继续适用。R1/R2 的既有灯光文档不构成 S02 的物理灯位、曝光元数据或灯能量真值。

## 四种解释分开验证

| 观察到的现象 | 支持该解释的证据 | 不能单独证明的内容 |
|---|---|---|
| 曝光、白平衡或后期整体变化 | 固定并追踪多个未遮挡接收面；不同深度/材质的中间调近似同步改变；稳健线性亮度比例一致；相机/调色记录或测试片佐证。记录高光与暗部裁切，避免被饱和像素误导。 | 全幅平均灰度下降。相机移动、画面暗物体面积、压缩、光圈/快门、局部光与遮挡都能改变均值。单目成片通常不能区分曝光和统一照明变化。 |
| 移动物体遮挡或投影 | 连续跟踪物体轮廓、地面/接收面的阴影边缘；暗区随物体移动，遮挡边界/占比同步变化；未受影响的控制面维持稳定。区分“物体挡住相机”和“物体挡住光”，两者的边界行为不同。 | 物体移动与暗区相关。投影、物体自身明暗、镜面反射和相机运动会造成相似相关性。 |
| 局部或有动机的光事件 | 固定相机、曝光和材质后，事件区在多个相交接收面上出现方向一致的亮度变化；存在可见/已知 practical、光源运动或与之相符的投影/阴影变化；事件时段可重复定位。 | 亮区跟随灯具外观，或单个光滑表面的高光移动。画面不能直接给出灯的实际能量、光谱或 3D 位置。 |
| 渲染闪烁 | 输入场景静止、相机/灯光/曝光逐帧恒定时，同一帧重复渲染不一致，或随机采样/阴影/AO/去噪误差随帧变化；关闭或固定相关采样因素后变化减弱。 | 源片中的亮暗事件。渲染器诊断只适用于生成的白模序列，不能反向解释实拍来源。 |

## 最短诊断顺序

1. 读取可信镜头表和相邻帧，锁定 source index、PTS、原始栅格与源哈希。亮度阈值检测只生成候选；复用已签收的切镜表，不让亮度跳变自行创建镜头。
2. 固定输入曝光、View Transform、色彩空间和渲染设置。先检查源视频本身，再对渲染片做同一套分析；两类证据不混在一个结论里。
3. 在参考帧圈定三个区域：待观察的**接收面**（最好是漫反射且有稳定纹理）、独立**控制面**（类似灰阶/法线且无遮挡）、以及可能遮挡物和投影的检查区。逐帧跟踪同一物理表面，记录配准残差与被遮挡比例。跟踪失败就写 `unknown`，不可用屏幕固定 ROI 冒充同一材质点。
4. 对每个 ROI 记录线性亮度中位数/分位数、亮/暗裁切比例、有效未遮挡像素、配准内点/残差；另外记录物体轮廓、阴影边界和几何运动。JPEG/H.264 与相机响应可能破坏线性，故“线性化亮度”仍是码值代理，不是辐照度计。
5. 按上表比较事件开始、持续、恢复三个阶段，并逐个排除曝光/构图、接收面反射、运动遮挡、局部光及后期的替代解释。证据不足时固定灯光并保留 unknown。
6. 只有光源事件得到独立支持，才在对应事件范围打灯能量键，并审查起止邻帧、接收面、控制面和投影。否则保持全镜曝光和基础灯光锁定。生成序列另做静态帧重复渲染与采样/阴影诊断。不得以全片去闪替代归因。

### P2 盲审冻结与可追踪性门槛

- 在提交盲审板前登记镜头/candidate、源帧与 PTS、工程哈希、实际相机及曝光、A/B 唯一变量、接收面的物理身份与稳定 landmark、独立控制面的身份、屏幕/世界坐标区域和邻帧范围。区域应由物体/表面身份或可复核 landmark 推导；不能只在结果图上按“变化最好看”的地方画框。
- 板上同时标注 source、A、B 的接收面和控制面区域，说明 source 到 render 的表面对应依据，显示事件前/中/后邻帧；面板标签隐藏新旧身份。记录板图 SHA-256 与匿名映射。审核后原板只读保留；修板、改 crop、改 ROI 或换帧都生成新证据 ID，不能覆盖已冻结板或沿用旧 verdict。
- A/B 固定工程、相机、帧、曝光、色彩管理、其他灯和渲染参数，只改一项。登记像素差只能描述该板的图像码值；不能替代同一物理接收面的对应、独立控制或投影因果。
- 若实拍与白模之间不能通过静态 landmark/邻帧追踪确认同一接收表面，或遮挡、反射、移动相机使控制区失效，结论为 `unknown/no comparable receiver`；不继续调框、不将“看起来相似的亮区”升级为同一光池，也不宣称某候选胜出。

### S01 n080 P2 结案记录（2026-11-24）

- 历史 `bm-skills-1.5.0-validation/static-light` A/B 是固定方块与漫反射平面的合成笔触测试：固定相机/曝光/能量，仅比较面积光尺寸 0.2 m 与 1.2 m 的笔触宽度。它验证该合成配置下的面积光尺寸效应，不是《海上钢琴师》镜头正例、生产 A/B 或可移植阈值。其方法依据与局限见静态验证报告及 Wyman/Hansen 的一手论文：论文将笔触图构建在灯具视角的 silhouette 边缘上，且指出 umbra 显著缩小/消失时近似会失效；PBRT v4 把面积光绑定为有形状/面积的发光体，几何面积与辐射量相互关联，不能把显示码值差直接当笔触因果。[历史 A/B 报告](D:/3D-test/whitebox-skill-work/bm-skills-1.5.0-validation/static-light/report.md)、[Penumbra Maps 原论文](https://cwyman.org/papers/egsr03_PenumbraMaps.pdf)、[PBRT v4 Area Lights](https://pbr-book.org/4ed/Light_Sources/Area_Lights)。Blender Studio 的 *Sprite Fright* 制作记录说明 shot lighting 可使用 shadow-caster objects 压暗画面区域，这是有制作来源的遮光做法，但不能证明本片镜头的灯具/接收面对应。[Blender Studio 制作记录](https://studio.blender.org/blog/sprite-fright-workflow-lighting-set-dressing/)。
- 实际候选标识：`scene-model-v03` 派生；source S01 n=80 / PTS 80，对应既有 render frame 81；原工程 SHA-256 `4da6ac15e5439855f10ae5e5cdd49a9bbe56da7c5cfec5000367a90c9388cce4`，source still SHA-256 `3e33d1020729768591da71dda700c499ee4810fa28d7d32c0853e02d9d8065d5`。在隔离副本上锁定 `S01 | moving wide` 于 Blender frame 81、AgX / look `AgX - Medium High Contrast`、Exposure `-1.111458`、原分辨率 2560×1088；仅将 `Raking parquet streak` Area `size` 从 1.9 m 改为 3.8 m，能量 790 W、`size_y=0.8 m`、其他灯和世界保持不变。
- 旧盲审 verdict 的输入板 SHA-256 为 `d68df948c8664269450096d8ee60769a63eb61b8743cf00121650ca3ac1b8e91`。独立审核结论是无胜者：板没有标出实际接收面/控制区，且源画面亮地面与 K7/M2 的右侧亮区无法证明是同一物理表面和 footprint。该 verdict 原文只读保存在 `D:/3D-test/whitebox-skill-work/bm-skills-1.5.2-validation/lighting/S01-n080/core/light-independent-verdict.md`。复核时按其引用的哈希重建并校验了原匿名板；现 SHA 与冻结值完全相同。
- A/B 输出对 1280×544 RGB8 码值的复核显示：floor receiver 候选区域 MAE `0.123398`、P95 单通道差 `1`；shadow candidate ROI MAE `0.061931`、P95 `0`；所谓 wall control MAE `1.181867`、P95 `4`。控制区比接收候选区变化大，且接收面/控制面都只是事后屏幕矩形，不是审核认可的物理区域。旧 board 未明确胜负，所以这些矩形数只作否定/排查信息，不构成修复证据。
- S01 白模相机每帧有动画关键点；现有独立复核还明确记录源片与 v03 的机位、投影、屏幕位置/尺度仍有显著差异。虽有源 n=79–81 与 render frames 80–82 文件，但没有可靠的跨源/渲染表面对应与已标控制区。**未制作第二块结果板、未追着结果移动 ROI、未宣称 A/B 正例或灯影修复。**本例结案为 `no comparable receiver/control; no winner; no lighting repair`。若后续出现已测表面映射与邻帧追踪链，须另立证据 ID，再按上述冻结流程复审。

## S02 局部复跑记录（2026-11-24）

样例脚本：`D:/3D-test/whitebox-skill-work/bm-skills-1.5.0-validation/dynamic-light/analyze_s02_light.py`。运行：

```powershell
py -3.12 -B D:\3D-test\whitebox-skill-work\bm-skills-1.5.0-validation\dynamic-light\analyze_s02_light.py
```

脚本读取既有 `measurement/frames/S02/f000146.png`–`f000155.png`，不触碰源视频或镜头包；将源视频 SHA-256（`728f1962...03b402ad`）与包记录比对，并将 10 张原始 3840×1632 帧哈希与既有 `manifest.jsonl` 逐帧比对，结果均匹配。它输出接触表、钢琴/背景屏幕裁带、原始分辨率全幅灰度指标和尝试的接收面/控制面跟踪结果。证据位于同目录：`source-readback.json`、`s02-light-metrics.json`、`s02-light-metrics.csv`、`s02-146-155-contact.png`、`s02-receiver-bands.png`、`s02-control-bands.png`、`s02-roi-reference.png`。

实际读数：全幅灰度均值 f148=80.385、f149=29.070、f150=33.086、f151=33.078、f152=81.786；灰度 ≤8 的像素比例分别为 0.225%、23.130%、20.199%、20.217%、0.035%。全幅最大通道 ≥250 的像素在这十帧均为 0%。这是显著的画面码值变化，但暗帧的黑位面积大幅增加；f149–151 同时出现近景/暗钢琴面占幅变化，f152 回到更亮、更宽的画面。它不能独立区分相机曝光、构图/镜面反射、局部照明或后期。

接收面候选选钢琴盖面，控制候选选后景墙/柱面；两者不是已知相同反射率或法线。脚本用 SIFT 相邻帧局部单应变换追踪同一 ROI，参考 f148 作为人工锚点；跟踪质量要求至少 8 个内点、重投影中位误差不高于 3 个处理像素。该样例中多数邻帧 ROI 没达到内点条件，所以没有输出 f149–155 的跟踪亮度值。此失败是有效结论：不能把屏幕固定区域或全幅均值当作同一接收点的照度变化。屏幕固定的手/琴沿检查框只输出边缘密度代理，受取景和主体位置影响，不是分割/遮挡真值。

视觉对照显示 149–151 钢琴亮面变为大面积暗反射，吊灯与背景的画面亮度也变化；152 后亮度/构图恢复。原始反馈明确将 149 与 152 标为 `not_a_cut`，并说明成因未证实。本轮未复审切点，也没有足够的同表面跟踪、曝光元数据、可靠阴影对应或灯具/投影运动证据把变化归因于实体光源。结论：保留镜头内亮暗事件记录；**不对该样例打灯能量键，不把它判为曝光闪烁、真实局部灯效或渲染闪烁，也不运行去闪**。

## 公开方法与制作先例

- Bonneel 等人的 *Blind Video Temporal Consistency*（SIGGRAPH Asia 2015）和论文实现提供了可核查的开源算法案例：给逐帧处理/风格化结果和原视频，使用原片到处理帧间的稠密对应约束梯度域调整。Lai 等人 2018 年的 ECCV 论文对该路线的已知限制有明确归纳：依赖光流/PatchMatch 对应，严重遮挡时可能失败；假设处理前后梯度相近，因而限制对新内容生成任务的适用性。2015 原论文还明确排除输入视频本身不稳定的情况。故它适用于“有参照帧的处理结果稳定化”，不识别真实灯具或曝光原因。[2015 论文](https://perso.liris.cnrs.fr/nicolas.bonneel/consistency/temporalconsistency.pdf)、[作者项目页](https://perso.liris.cnrs.fr/nicolas.bonneel/consistency/)、[公开实现与许可说明](https://github.com/lulu1315/BlindConsistency)、[2018 ECCV 对局限与方法比较](https://openaccess.thecvf.com/content_ECCV_2018/papers/Wei-Sheng_Lai_Real-Time_Blind_Video_ECCV_2018_paper.pdf)。该 GitHub README 表明此实现只支持帧序列、需 OpenCV/PatchMatch，且只许可研究/教育用途；不能当作 Blender 灯光诊断器或本项目去闪按钮。
- Lai 等人的 *Learning Blind Video Temporal Consistency*（ECCV 2018）将原视频和逐帧处理视频作为输入，以时序稳定与处理帧感知相似度的联合目标训练；作者明确写出两者之间的取舍，并指出对不同任务类型不能无条件适用。它是视频处理稳定化方法，不判定光源因果。[ECCV 论文](https://openaccess.thecvf.com/content_ECCV_2018/html/Wei-Sheng_Lai_Real-Time_Blind_Video_ECCV_2018_paper.html)。
- Blender Studio 的公开 shot-production 文档是制作实践而非物理测光规范：每镜单独 lighting file/collection，链接 animation/FX 输出；相邻镜头匹配光强、颜色、风格；FX 若投光或遮光，lighting 需要联动。[Lighting](https://studio.blender.org/tools/pipeline-overview/shot-production/lighting)、[Shot Assembly](https://studio.blender.org/tools/artist-guide/shot-production/shot-assembly)、[Effects](https://studio.blender.org/tools/artist-guide/shot-production/effects)。Lighting 页面标有 2023 年更新中提示，故只取其明确记载的镜头灯光职责、连续性、FX 联动实践，不外推为本镜头真实光源结论。

2026-11-24 联网读取 Blender Studio 页面返回 HTTP 402；该页正文另有本机历史抓取可回读：`D:/3D-test/whitebox-research/_archive/20261118-cleanup/dupes/20261118a/sub-lighting2/raw/studio_blender_org_tools_artist_guide_shot_production_lighting.md`。因此上条生产实例按抓取到的一手页面原文复核；算法论文和公开代码仓库另做联网回读。

以上来源支持分离时序伪影与真实场景动态、按镜头维护灯光并关联遮光 FX；它们不为 S02 指定光源数量、灯能量曲线或自动阈值。
