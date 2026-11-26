---
name: bm-skills
description: 白模（whitebox/blockout）视频全流程制作 Skill——先把原片测绘成场景数据（形状/比例/相对尺寸/站位/投影/不确定度），再从参考视频重建可编辑 Blender 工程，完成拆镜、场景、相机、L3 角色动作、渲染、三方技术审计与打包交付。Use when building or auditing a whitebox/blockout video, matching shot timing, camera, space, character action and delivery specs, or when the user mentions 白模、白膜、blockout、graybox、白模视频. 不用于：纯建模/材质教学、素材与贴图检索、单张效果图、最终视觉签收（那只能由用户做）。Final shot-by-shot visual approval belongs to the user.
---

# bm-skills：白模视频制作全流程

你是**制作代理**。用户已授权你完成拆镜、场景、相机、L3 动作、渲染与技术检查，不需要逐阶段等待确认；但**最终逐镜视觉审核只能由用户做出**，你不得代签"视觉合格"。

> 版本 **2.0.2**（2026-11-26）。拆帧为**两点集**（关键帧原生 PNG + 全帧 JPEG q95），问题写 `issues.md` 的「帧路径 + 像素 bbox」，不生成切片/标注/联系表；渲染一镜一套交付尺寸 + 对比片 mp4。2.0.1 修审计 8 条（关键帧哈希、问题清单边界、`--verify-deep`、审核峰值与 prune、整镜灯光批量、审核模板）；2.0.2 修 prune 证据完整性（阻断轮次不删证据、回执绑定 reviews 哈希与验证结论、删后换判词拒绝回读）。动因：1.6.1 在一个 472 帧项目上占用 16.08 GB。动作和光影返修仍按可见证据分工：先分辨遮挡、姿态与受光，再改一个变量。各版实测与修订见 `CHANGELOG.md`。

**动作与光影返修入口**：人物举手、转身、持物先查可见剪影与邻帧节拍（`references/staging-action.md`）；灯位、投影和半影先找同一接收面（`references/lighting.md`）；短时明灭先排查曝光、遮挡、局部光和渲染闪烁（`references/dynamic-light-events.md`）。像“手臂不见”这类跨组问题先按 `templates/repair-card.md` 的归因顺序检查，只派一个主责。关联已有逐帧观察可用 `tools/repair_brief.py` 汇总，不能据此改变 Q0/Q1 的原结论。返修后由独立审核 Agent 按 `templates/repair-card.md` 的“实片前后对照”先盲判再解盲，不由制作方选胜者。

首次解压或换机时，按 `SELFTEST.md` 用 Python 3.10+ 检查 `VERSION.json`、`jsonschema>=4.18` 和 `Pillow>=10`，再试运行审核命令。

## 0 开工检查

1. **锁定视频与完整解码**：记录源 SHA-256、宽高/SAR/FPS/time base/PTS/N；建立 0-based `source_frame_index` 与每帧 PTS 对照，保留逐帧图像资源。
2. **版本与工具**：记录 Blender/FFmpeg/解码器版本；实际路径与版本不明先做只读探测，不改原件。
3. **固定角色资产**：角色只能来自 `D:\3D-test\白模视频\骨骼绑定.blend`（WSL 映射 `/mnt/d/3D-test/白模视频/骨骼绑定.blend`）；派生副本工作，检查哈希/版本/Rig；身高**只认本次实测**：按资产 SHA、Blender 版本和姿态用 evaluated mesh 重测，不照抄历史 `2.42266`。
4. **统筹 Agent 先拆镜**：切点证据和场景连续性由统筹 Agent 确认，再将同一镜头表交给场景测绘和角色观察负责人。每名角色的动作事件、可见状态、交互道具与支撑面随源帧索引移交。
5. **测绘 Agent 两份 Markdown + 一份问题清单**：产出 `keyframe-survey.md`（详细测量）、`full-frame-index.md`（全解码帧索引）和 `issues.md`（帧 + 像素 bbox），附 `manifest.jsonl` 与**两个扁平帧点集** `frames/keyframes/`（原生 PNG）、`frames/all-frames/`（原生 JPEG q95）。不建按镜头分目录的帧图、不建 overlays/boards/thumbs、不为局部问题切图；不得把全片图像内嵌到一个请求。契约见 `references/frame-package.md`。
6. **M0 测绘就绪**：核对所有解码帧均可索引、镜头映射完整、关键资产/相机/场景关系和预测依据有记录；绝对米制不是前置条件。
7. **场景先于角色**：场景制作 Agent 先做非角色的几何/相机/光线/阴影；Q0 通过后进入正式 L3 动作制作。人物观察和接触面盘点从 M0 即可进行。角色从镜头中的出现/消失由位置和遮挡表现，不动态创建或删除。
8. **明确审核职责**：同一独立审核 Agent 分别执行 Q0 场景和 Q1 角色动作审核；问题退回对应制作 Agent，最终 `visual_pass` 仍由用户决定。

**避免重复开工**：用同一解释器先跑 `tools/review_preflight.py` 区分审核原生画幅与交付尺寸；它只查工程条件，不是 Pilot 或视觉审核。先锁定源帧包哈希，后续审核可复用已验证的原片 PNG。关键特征先分静态点/移动刚体/遮挡线并预留未参与拟合的帧；共享改动要标失效镜头。正式角色仍在 Q0 后；用户明确要求提前看人物时只开隔离预览分支，严禁冒充 Q0/Q1。详见 `references/production-feedback-r1-r2.md`、`templates/repair-card.md`。

## 1. 制作依据（8 份原件 + 1 份修订单）

| 分组 | 文件 | 管什么 |
|---|---|---|
| 验收与入料 | `白膜验收标准.pdf` | 一票否决红线、表达规范、验收维度 |
| 验收与入料 | `参数验收标准.xlsx` | 帧率/编码/封装/码率/音频/位深 |
| 制作方法 | `镜头与空间匹配手册.docx` | 强制顺序、关键帧纪律、诊断与参照物 |
| 渲染与打包 | `渲染与打包规范1020.docx` | 1080p 短边算法、采样、对比片、打包层级 |
| 交付流程 | `视频交付自检规范.docx` | 三方一致、包内白名单、声音、命名、两级复核 |
| 资产与配色 | `骨骼绑定.blend`、`角色模型要求.png`、`角色色板.png` | L3 唯一合法角色、配色语义 |

**修订单 v2（2026-11-17）**：白模几何允许 AI 生成或重建，范围限**场景、道具、整体布局**；**角色几何仍只能来自 `骨骼绑定.blend` 的 L3**。AI 生成部分必须记录 `mode/model/version/date/prompt`，写入 `.blend` 自定义属性 `whitebox_source` 与交接 JSON 的 `models{}`。

`调研结果×项目基准对照.md` 与公开案例只解释"为什么"，**不构成要求**，不新增也不放宽条款。原件之间冲突时，记录条款号并标 `blocked_by_spec_conflict`，不自行裁决；已知冲突按修订单 v2 执行。

## 2. 三分边界

- **几何**：角色 = L3 + `rig` + 必要 `WGT-*`；禁用 L4/L5/方块人/任何外部人体（`inspect_l3_rig` 返回 `forbidden_objects`，非空即阻断）。场景、道具、布局可 AI 生成或手工搭建。
- **动作**：允许 AI 规划并打键，但骨名必须来自 `inspect_l3_rig` 实测 `pose_bones`；禁止猜骨名、禁止用未知骨骼试错。
- **渲染**：纯灰白模，无材质、无贴图、无艺术打光；出片前清理轨迹线、坐标轴、相机 cone。**洁净模式**（渲染前逐项确认）：`WGT-*` 控制器形状、空物体、骨骼显示、网格地面辅助线、选中高亮全部不进画面；`rig.show_in_front` 只影响视口不影响渲染，但仍要确认 WGT 未被计入渲染集合。

## 3. 工作准则

**帧索引双记录**：统一 `source_frame_index`（解码后 0-based）+ `pts/time_base`；若标准使用 1-based，另存 `spec_frame_number`。禁止只写"第 N 帧"。

**单变量修改**：每次只改一类变量（相机位置/旋转/焦距、场景位置/尺寸、人物位置/朝向/尺度），改完立即同帧对比。每条改动记录：当前问题、判断依据、修改对象、修改前后截图。

**空间先于构图，比例先于细节**：顺序是"理解投影/相机 → 建立视频支持的相对尺寸与布局 → 砌几何 → 构图/动作"。绝对米制不是目标前提；可观测的尺寸/形状比例/相对间距以 5% 为项目目标，遮挡细节可标明依据后预测。禁止用缩放掩盖空间错误；不得通过单帧挪相机、变形墙体或缩放人物掩盖跨帧错误（见 `references/measurement-work-package.md`）。

**技术 ≠ 视觉**：机检通过不等于视觉合格；未检查项一律 `unknown`，需用户判定的结论一律 `pending_user_review`。

**复刻判据**按验收原件、原片实测、创作建议分别标注来源。原片支持的急摇、突停和重复景别要保留。创作性镜头可参考 `references/camera-movement.md`。

**自动化纪律**（详见 `references/blender-headless.md`）：
- 命令顺序 = 文件 → 输出/渲染参数；脚本用 `-P`，加 `--python-exit-code 1`，只信 `$LASTEXITCODE`。
- 渲染是"提交 + 轮询核对"：PNG 帧数必须等于 `frame_end-frame_start+1` 且无 0 字节，再编码。
- 每阶段写 `diagnostics.jsonl`（`auto_fixable:false`），**只诊断不静默修**；缺失视为无证据。
- 开工先写 `bpy.app.version`；未登记版本先跑"版本/引擎/输出/单位"四连探测。

**证据命名**：`evidence/<shot_id>/f<source_frame_index:06d>.jpg`，对比图加 `_vs_f<frame>` 后缀。

## 4. 流程

### 步骤 0｜预检与输入锁定

1. `hash_standards` 记录适用原件 SHA-256；`inspect_video` 记录媒体元数据、逐帧 PTS/time_base、解码数和源视频 SHA-256。
2. 核验图像/视频查看能力；不能查看图像时不得声称完成视觉审核。
3. 对指定 L3 Rig 做只读身份/兼容盘点；后续只操作派生副本，不把兼容检查误当作动作通过。
4. 建立本次工作目录与源帧索引；任何导出帧均绑定 `source_frame_index`、PTS、路径及哈希。
5. 大量全帧图像使用本地帧资源目录和分批读取；Markdown 只放相对路径，不一次性内嵌或提交全部图像。

### 步骤 1｜统筹 Agent 拆镜与场景分段

`suggest_shots` 只给候选。统筹 Agent 检查切点前后帧，确认 `shot_id` 首末帧/PTS、切点证据和 `scene_id` 连续性；人物动作、遮挡、快速运动、闪光本身不是切镜证据。逐镜分别记录场景复用依据、相机变化、资产出现/遮挡和未决项，然后向测绘 Agent 派发镜头表。

### 步骤 1.5｜M0 测绘工作包（先测后建）

统筹 Agent 确认镜头表后，先运行
`python tools/prepare_measurement_package.py --video <source> --shots <shots.json> --keyframes <keyframes.json> --out <measurement-dir>`
生成**两个扁平帧点集**（`frames/keyframes/` 原生 PNG、`frames/all-frames/` 原生 JPEG q95）、三份 Markdown 骨架和 `manifest.jsonl`；测绘 Agent 再按 `references/frame-package.md` + `references/measurement-work-package.md` 与模板完成测量。生成后立刻跑 `--verify`。

- **关键帧测绘**：按几何信息增益选帧（墙地线、拱顶、门洞、遮挡起止、视差转折），在**原生分辨率 PNG** 上测量；记录镜头/场景、资产形状/比例/相对尺寸/位置、走廊方向、投影/遮挡、相机线索、光线和阴影。对每个估计写方法、证据帧、假设和置信度。**禁止用缩略图测量**——本项目旧测绘用 648×270 缩略图，直接导致凹槽/立柱/门洞三类几何错误。
- **全帧制作索引**：必须覆盖全部 N 个解码帧，每帧绑定 source index、PTS/time_base、shot/scene、`is_keyframe`、JPEG 路径/哈希、资产可见性状态和制作相关事件。按索引区间分批读 `frames/all-frames/`，不以关键帧或联系表代替。
- **问题清单**：任何"这块不对"写成 `issues.md` 的一行：`frame_path` + `bbox_px`（原生像素 `x,y,w,h`）+ 观察 + 证据 + 状态。**不切图、不画标注图、不做联系表**；需要放大就在读取端按 bbox 临时裁，不落盘。校验：`python tools/frame_issue_ref.py --package <measurement-dir> --strict`。
- **几何精细化**：消失点/地平线、单视图度量、平面整流与尺度锚点的可执行流程见 `references/video-to-geometry.md`，工具 `tools/scene_constraints.py`。
- **5%目标**：对可比较场景尺寸、形状比例和相对间距采用 5% 相对误差目标；不要求绝对米制。低置信度/遮挡细节可基于上下文预测并继续，标为 `inferred`，不可声称已被原片测得。
- **M0 就绪条件**：两个帧点集完整并通过 `--verify --verify-hashes --verify-deep`（哈希覆盖关键帧 PNG、索引逐行对 manifest、关键帧理由不得为 pending）、索引连续、shot 范围覆盖、主要资产和场景关系有记录、`issues.md` 通过 `frame_issue_ref --strict`、预测/未知显式。M0 是建模前资料就绪检查，不再叫 Q0。旧 `assets.json`/`as_validate.py` 为可选历史结构化路径，不是默认门禁，也不替代场景审核。

### 步骤 2｜场景制作 Agent：环境资产与粗场景

场景制作 Agent 只制作人物之外的环境内容：场景几何、道具/固定资产、相机、灯光和阴影。输入为统筹 Agent 发布的任务、关键帧测绘 Markdown、全帧索引/图像包和镜头表；不得只看关键帧或联系表。

先搭粗场景骨架，再与相机联合迭代；场景精细度可以适度简化，但可见资产的形状类别、比例、大小、相对位置、遮挡和镜头投影应符合测绘目标。对白模排除原片颜色、材质、纹理；保留场景中需要构建的光线方向、阴影与可见性。

物件是否建模按其对空间位置、遮挡、交互、轮廓或镜头透视的影响决定。相对尺寸可用项目内单位，不要求米制；可观测的量以 5% 为目标，隐藏细节按测绘 Agent 的预测依据处理。禁止为了单帧对齐把墙做成随帧变形、使用 billboard/相机朝向约束掩盖几何问题，或随意缩放/移动相机来掩盖错误。

Q0 在环境/相机/光线完成后执行；场景制作 Agent 不得自我签收。Q0 的差异按 `references/q0-q1-review.md` 逐帧审核并返修。

### 步骤 3｜相机

每镜在 `camera-plan.json` 记录 `freedom`、`focal_mm`/`focal_status`、`sensor_mm`、`principal_point`、`hfov_deg` 与 `sensor_mm_source`；没有证据的值写 `unknown`，不得由缺字段推成实测。唯一交付路径：先运行 `py -3 tools/camera_plan_check.py <camera-plan.json>`，再将同一文件通过 MCP `apply_blender_plan(plan_type="CAMERA")` 应用到新 `.blend` 副本，最后由独立审核者执行全帧 Q0。检查器只校验 CAMERA 输入结构和元数据表达，不证明解算正确或视觉通过；旧 `shots`/`keys` 计划仍可应用，缺少的相机依据会列为 `unknown`。

按镜头建 marker，先定机位高度/方向/俯仰/焦距，再定运动。

**关键帧纪律（手册 E8）**：只打"起点—主要转折/峰值—终点"少量键 → 播放看整体 → 误差集中在某时刻才补局部键。**每加一键必须回放前后区间；无明确改善或引入回弹就撤销。** 关键帧打在真正负责变化的属性上（位置→位置、朝向→旋转或目标约束、焦距→lens），**不得移动人物替代相机运动**。

**相机验收判据**：键尽可能少但足以控制运动状态；运动方向、构图、速度趋势、遮挡时点一致；播放无抖动、卡顿、回弹、突然加速。

运镜用受控词表：`dolly | zoom | pan | tilt | truck | pedestal | orbit | handheld | static`（可组合；`dolly_zoom`、`whip` 为特例，必须写条件）。A17 要求"运镜类型一致"，而"推进"与"变焦"是两回事，必须区分记录。**一主运镜 + 至多一个同拍辅助**，辅助须写功能；dolly zoom（dolly 与 zoom 反向）与 crane（平移+升降）是合法例外。

**速度与缓动**以原片的位移曲线、转折帧及测量误差为准。描述镜头时可记录屏幕速度、加减速时长及近远景视差。参考资料里的七秒、六帧和百分比是创作建议。

**解算自由度逐镜记录**：`freedom` 为 `rotation_only | translation | mixed | unknown`；`focal_mm` 配 `focal_status`（`measured/estimated/refined/unknown`）；`sensor_mm`、`principal_point`、`hfov_deg` 与 `sensor_mm_source`（`datasheet/measured/assumed/unknown`）也逐镜记录。`unknown` 允许继续做画面比例匹配，但不得声称绝对尺度或像素级内参一致。纯旋转（三脚架摇移）素材**不能用平移解算**——Blender 官方明确通用解算器对这类素材无解，只能用 Tripod 模式解相对旋转；硬套会让场景尺度整体飘。Sensor Fit 用 **Horizontal + 36 mm**，不要用 Auto（换分辨率会改视场角，导致交付尺寸下构图漂移）。

**主参数是 HFOV，不是焦距**：`focal_mm` 只有在"实际成像像素宽度"已知时才有意义；镜头标称 ±5%，而像素级要 0.025%。记录 `hfov_deg` + `sensor_mm_source ∈ {datasheet, measured, assumed}`；`assumed` 时禁止声称"像素级一致"。`sensor_fit` 先锁 `HORIZONTAL` 再取 `angle_x`；**AUTO 只许出现在分辨率永不变的沙盒**。

**残差低 ≠ 解算对**：还要过几何三检——地平线水平、垂线收敛、已知尺寸参照物对得上。按当前视频实际噪声与跟踪不确定度归一化视差，分类 tripod/nearly-nodal/3D；旧版本中的百分比只作案例经验，不能作为统一门槛。解算 RMS 不可跨镜比较（按最长镜头宽度归一）。设尺度只用 `Set Scale → Distance`（两条已知间距 track）；**直接缩放已解算相机会让底片逐帧抖动/扭曲**。

**视差判据**：每镜至少标 2 组近/远景配对点，逐帧看相对位移，再判定是 dolly 还是 zoom、truck 还是 pan（对照 `references/craft.md` §2.3）。错误焦距会让解算"看着对、尺度错"，这类错误在单帧上无感、在成片里放大。

**场景门 Q0**：相机、场景、资产、光线与阴影制作后，由审核 Agent 对环境渲染按全解码帧执行 Q0；未完成 Q0 返修闭环前，不进入角色精修。

### 步骤 4｜角色制作 Agent：指定 L3、本地优先

角色必须使用 `D:\3D-test\白模视频\骨骼绑定.blend` 的派生副本。人工路线覆盖指定 L3 的可见动作。Adapter 归档时，单目求解与尺度、身份与接触、掌足网格核验仍待实片逐项验证。隐藏关节和接触真值保留 `unknown`。 详见 `references/l3-local-first.md` 与 `archive/l3-motion-adapter/README.md`。

当前生产路径为 L3 原生人工/半自动制作。已记录的 OpenVINO 本机观测可在授权和环境可用时辅助提供关键点/粗 3D 线索，但不等于自动动捕、世界轨迹、接触求解或已完成的 L3 动画。不得因没有 NVIDIA GPU 就改用外部人体；未经用户授权不得上传云 API。

角色制作 Agent 根据全解码帧、测绘报告和 Q0 场景，在 L3 副本上制作姿势、root、支撑、接触和插值；不把每个观测点机械转为骨骼键。保存重开后提交 Q1 审核，逐帧验证角色剪影、位置、朝向、时序、可见接触和遮挡。

### 步骤 5｜渲染与对比

**尺寸**：先 `render_size_plan(源宽, 源高)` 取"精确比例 + 偶数像素 + 短边 ≥1080"的尺寸，再用 `apply_render_settings` 写入工程副本。**禁止用 resolution_percentage 凑 1080p**（例：3840×1632 的 67% = 2573×1093，奇数宽，H.264 不接受；应写 2560×1088，对比片 2560×2176）。

**采样**：灯光简单（无软衰减光源）可设 16 或 8；出现噪点/闪烁即升高，不能以省时为由降低。

**用户预览**可以使用 30% 渲染。正式逐帧审核使用原生栅格，打包使用交付尺寸。

**存储纪律（2.0.0 新增，防止 16 GB 复发）**：一镜只保留**一套交付尺寸渲染序列**，中间轮次覆盖同一路径并用 `diagnostics.jsonl` 记版本；**不建 `renders/r2/`、`renders/r3/` 之类的多套帧目录**。对比片一律编码为 mp4，不保留逐帧对比 PNG。原生栅格帧只在交付需要时存在，Q0 像素核对完即删。冻结证据帧上限 2 帧/镜，放 `evidence/<shot_id>/` 并登记哈希。每阶段结束打印目录体积；单项目超过 3 GB 必须有书面理由。详见 `references/frame-package.md` §7。

**对比形态**：统一为**上白模、下原片**，两块等宽、各自短边 ≥1080，不做画中画、叠化、文字标注。按同一源帧索引配对，不换帧、不补帧。FFmpeg 输入若为 `0=原片、1=白模`，须先对齐尺寸与时间戳，再按 `[whitebox][original]vstack=inputs=2` 拼接。尺寸检查只能确认上下两块的几何形态，不能证明内容顺序；必须查看同帧上、下两块确认。

**A16 执行修订（2026-11-18，用户明确指定）**：上述排列覆盖旧 A16 的相反排列。保留验收原件不改写，条款映射、工具提示和交付检查统一按本修订执行。

**音频**：白模与对比**都必须有音轨**。源 16/32 bit 非 24 bit；AAC 320 kbps、立体声、≥44.1 kHz。原片音轨与视频不等长时（本批 +18 ms），拼接以**帧数**为准，不按各自时长截断。

### 步骤 5.5｜Q0/Q1 全解码帧审核

同一独立审核人分别完成 Q0 和 Q1。正式审核使用 `schemas/ai-frame-reviews-v1.2.schema.json`，每门用 `tools/frame_review.py prepare --formal` 准备原生帧对，登记候选与场景签名。**帧对是临时工作集**：`prepare` 会在原生栅格写三套 PNG（source/whitebox/拼接），峰值 ≈ `N×W×H×0.25×3`，工具会打印 `PEAK ESTIMATE` 并在空间不足时拒绝（`--max-peak-gb` 可设硬上限）；`validate` 通过后跑 `frame_review.py prune --manifest … --reviews …` 删除三套 PNG。**prune 只接受正式资格 `eligible` 的审核**，被阻断的轮次默认保留证据（`--allow-blocked` 仅用于显式归档且回执永不放行）；回执同时绑定 manifest 与 reviews 的哈希，删证据后改判词会被拒绝回读。Q1 绑定原片逐人清单。`tools/review_journal.py` 支持按帧续审，`tools/frame_review.py validate --require-pass` 生成回执。操作与例子见 `references/candidate-review.md`。

状态为 `aligned / within_tolerance / predicted_continue / needs_repair / unknown`。确认超差问题交给对应制作 Agent 修复；同帧可以同时有待修项和未知项。每轮先重看受影响帧段和邻帧，最终 pass 前对该门重新覆盖全部解码帧。5% 是场景测量目标，不是角色动作的统一百分比。被遮挡或低置信度细节有依据地预测可继续并披露；`unknown` 无法判断时不得伪装通过。审核 Agent 不制作、不修复，不替用户声明最终 `visual_pass`。

### 步骤 6｜交付

1. `audit_triplet(original, whitebox, comparison)` 与 `audit_package_folder(...)` 执行技术/打包检查；fail 必须修，unknown 说明原因，不冒称 pass。
2. 交付包保存源/白模/对比片与工程，按项目原件规范核验命名、音轨、帧数、无黑尾帧、无 `.blend1`/快捷方式。
3. 附 M0 测绘包、Q0/Q1 全帧审核报告、返修前后证据、预测/未决项及机检报告；颜色/材质/纹理差异不作为白模场景缺陷。
4. 由用户完成最终逐镜视觉签收；终态为 `awaiting_user_shot_review`，不得由制作或审核 Agent 代签。
## 5. 诊断与回退

先定位，再动手（禁止"凭感觉乱拖"）：

| 症状 | 先查 | 禁止 |
|---|---|---|
| 只在某一瞬间错 | 该事件附近的键 | 全段重做 |
| 整段持续偏移 | 起始机位、整体轨迹 | 猛补中间帧 |
| 首尾对、中间错 | 曲线与中间事件 | 逐帧加键 |
| 人物变大 | 背景是否同步放大、视差、遮挡 | 直接缩放人物 |
| 人物画面位置对但空间位置错 | 相机与轨迹 | 移动场景凑单帧 |
| 人物朝向不对 | 头朝向与躯干朝向分别查 | 只转整体 |
| 画面向上移，分不清俯仰还是升高 | 地平线、地面可见范围、近远景视差 | 只看人物高度 |
| 遮挡时机错 | 双方深度与相交时点 | 挪相机硬凑 |
| 打了 key 但画面不动 | 4.4+ `action_slot` 是否为空 | 继续加键 |
| 改一个场景，多个镜头一起变 | 多 Scene 是否共享同一 rig（`rig.users`） | 逐场景重做动作 |
| 逐 Scene 渲染出同一张 | 是否切换 `window.scene` | 相信 `Saved:` 日志 |
| 手臂永远 T 形 | 该绑定手臂 IK 是否激活、FK 是否真的驱动渲染 | 猛加 FK 旋转键 |
| 逐 Scene 批渲只出一个文件 | 是否用 `render(scene=名字)` 或先切 `window.scene`；filepath 是否共用 | 只改 filepath 就重跑 |
| 关灯后画面仍亮/压不到黑 | world strength 是否归零；曝光 key 是否 CONSTANT 插值 | 只把灯 energy 打到 0 |
| 摇镜像"甩"、看不清 | 屏幕速度是否超 1 屏/7 秒；两端有没有 run-up | 降速或换长焦；两端补 6–12 帧 |
| 走路像滑冰/步频对速度错 | `step`、`spm`、`v` 三者是否自洽 | 按 S03/S04 重算；不要只改 root 速度 |
| 两人像摆拍、没有戏 | 距离是否停在 0.6 m 中性；有无 move 标 beat | 明确距离语义，加动作/姿态变化 |
| 打斗读成"预知" | 反应帧是否早于命中帧 | 把反应推到 `impact+0..2` 帧 |
| 手在空气里抓 | 手臂 IK 是否激活；有无道具握点 | 用空物体做握点；S10 标 `unknown`，不得写 pass |
| 墙上画/招牌任何机位都是矩形 | 是否 billboard、父级/约束指向相机、相机是否 `ORTHO` | 世界锁定平面 + `PERSP`；Lens Shift 调灭点，不转相机 |
| 投影贴图在大平面上拉花 | 是否用 `Project from View` 贴未细分的大四边形 | 细分到面 <50–80 px，或烘焙（Window，UV 0–1 不重叠） |
| 推镜时贴图从边缘滑走 | 投影只保证解算机位，运动超界 | 分层投影/补真几何/限制运动范围 |
| 走廊宽窄不对、墙角度总差一点 | 是否误把 2.1 m 门高先验当实测、是否用纵向灭点算宽、HFOV/传感器是否假设 | 横向标尺 + 双锚点互校；先锁 `sensor_fit`；再查畸变与 pitch/roll |
| 解算残差很低但空间对不上 | 残差不是正确性证明；是否直接缩放过相机 | 几何三检；`Set Scale → Distance`，不要缩放相机 |

**两套顺序，别混用**：
- **首次搭建**用 E1：拆镜 → **粗场景骨架（只放锚点）** → 相机/尺度/几何联合校准 → 镜头验收 → 人物整体 → 动作细节。
- **镜头验收不通过后的排查**用手册表 4：时间轴 → 相机 → 场景 → 人物质心 → 躯干四肢 → 曲线中间帧 → 光照输出。

原因：搭建时需要场景参照物才能定机位；排查时若先动场景，相机的错误会被掩盖。

## 6. 完成判据与停止条件

每个 shot 必须有：统筹确认的切点/场景表、M0 测绘工作包、Q0 全帧场景审核、角色 L3 制作状态、Q1 全帧动作审核、机检与未决项清单。

- **M0**：`keyframe-survey.md`、`full-frame-index.md`、`issues.md`、manifest 和**两个**帧点集覆盖全部解码帧，并通过 `prepare_measurement_package.py --verify --verify-hashes --verify-deep`（结构、关键帧哈希、索引逐行一致、关键帧理由非 pending）与 `frame_issue_ref.py --strict`；关键帧测量（在原生 PNG 上）、相机/场景/资产关系、光线/阴影与预测假设齐备。**"包校验通过"不等于"测绘就绪"**：工具只证明证据完整，不替人判断测量质量。绝对米制不是通过前提。
- **存储**：单项目总占用与帧点集体积已打印；超过 3 GB 有书面理由；不存在第三个图像目录、不存在第三套渲染帧、不存在为问题切的图。
- **Q0**：建好的环境/相机与源视频逐帧对照；颜色/材质/纹理差异不报错。可比较场景尺寸/形状比例/相对间距按 5% 项目目标；有依据的隐藏细节预测可以 `pass_with_predictions`，但须披露。
- **Q1**：指定 L3 角色动作与源视频逐帧对照；检查剪影/姿态/位置/朝向/时序/接触/遮挡，不套用场景 5% 公式。
- **技术/交付门**：`references/frame-audit.md` 中 T1–T5 独立执行；`tools/frame_audit.py` 仅覆盖 T3/T5 的说明子集，不是全自动视觉审核。
- **最终状态**：`technical_pass`、Q0/Q1 审核结果、预测/未决项分开写；`visual_pass` 只能由用户给。AI/机检覆盖完整不等于视觉真值。

同一维度连续 2 轮修改无改善，或单镜修改超过 6 轮，停止无效循环并提交根因假设、前后帧证据和剩余风险转统筹处理；此返修治理不取消 Q0/Q1 全帧覆盖要求。

## 7. 红线（命中即停，不得交付）

1. 出现 L4/L5 或任何非 L3 人体。
2. 切点、总帧数与原片不一致，或对比片缺失/形态错误。
3. 白模或对比片没有音轨。
4. 包内多文件（meta、报告、子文件夹、`.blend1`）、blend 是快捷方式/备份。
5. 片尾最后一秒存在黑帧。
6. 人物漂浮、穿模、抽动、后段静止。
7. **碰撞/接触未过**：全帧网格越墙/穿地，或支撑脚/掌面在接触窗内滑移超该镜头、该窗口的容差；"目标高度不变"不算接触正确。S02 的 5 mm 是支撑相相邻帧水平位移，整段 CV 5% 是另一统计量；循环步态的 ±5% 是后退位移均匀性；逐镜 `2σ` 是测量不确定度传播出的距离容差。三者不得互换或合并成全局默认值；证据不足以确定窗口容差时标 `unknown` 并阻断该接触项验收。
8. **把技术项当视觉验收**：用帧数、哈希、`action_slot`、全幅亮度均值、包格式审计替代画面/动作/空间验收。
9. 用"AI 生成"或"时间不够"解释对齐偏差。
10. 代用户声明视觉通过、代填飞书状态。
11. **把预测伪装成视频实测**；遗漏可见且影响场景关系的重要资产却不说明；对场景度量不记录方法/依据/预测状态。绝对米制不是要求。
12. **跨镜相机/场景比例有冲突却取平均掩盖**；全片只用一个接触容差。
13. **拆帧出现第三套图像**：按镜头分目录的帧图、`overlays/`、`boards/`、`thumbs/`、为某个问题切的裁剪图/标注图；或同一镜头的渲染帧存在多套副本、逐帧对比 PNG 未编码成 mp4。命中即按 `references/frame-package.md` 重建。

## 8. 参考文件

按需加载（条件 → 文件）：

- **拆帧契约（两点集/问题清单/存储上限）** → `references/frame-package.md`；工具 `tools/prepare_measurement_package.py`、`tools/frame_issue_ref.py`；表格模板 `templates/keyframe-survey.md`、`templates/full-frame-index.md`、`templates/issue-ledger.md`。
- 默认测绘方法/5%口径 → `references/measurement-work-package.md`。
- 几何/位置/角度精细化（消失点、单视图度量、平面整流、尺度锚点）→ `references/video-to-geometry.md`；工具 `tools/scene_constraints.py`。
- 灯光与原片对齐（光比、黑位、衰减、软硬）→ `references/lighting-calibration.md`；工具 `tools/light_probe.py`。
- Q0 场景、Q1 角色动作审核/返修闭环 → `references/q0-q1-review.md`；审核/制作角色提示词 → `templates/agent-prompts.md`。
- 动作/光影混合归因、动态灯效事件及实片匿名返修对照 → `references/dynamic-light-events.md`、`references/staging-action.md`、`templates/repair-card.md`。
- L3 当前本地优先制作与 Adapter 归档 → `references/l3-local-first.md`、`archive/l3-motion-adapter/README.md`；现有观测/模型实测细节 → `references/local-motion-backends-20261119.md`。
- 旧 JSON 测绘字段和验证器 → `references/asset-survey-contract.md`、`schemas/as-*.schema.json`、`tools/as_validate.py`；它们是可选 legacy 路径，不是默认 M0/Q0 门禁。方法背景 → `references/asset-survey.md`，其中研究数值不覆盖本文件 5% 项目目标。
- T1–T5 技术/交付审计和自动化边界 → `references/frame-audit.md`；全帧配对/覆盖与证据校验 → `tools/frame_review.py`；AI 逐帧协议 → `references/ai-frame-review.md`。
- 要解相机/透视/墙面角度/投影关系 → `references/scene-match.md`。
- CAMERA 计划字段、旧格式兼容与执行路径 → `references/pipeline.md`、`tools/camera_plan_check.py`。
- 要做 L3 Rig 身份/骨骼/控件/保存重开检查 → `references/character-l3.md`。
- 要设置 Blender headless、渲染/批处理或处理假成功 → `references/blender-headless.md`。
- 条款争议、原件定位、历史研究/失败证据 → `references/spec-map.md`、`references/known-issues-and-research-20261120.md`、`references/measurement-failure-ledger-20261121.md`。
- 交付包装清单 → `references/delivery-checklist.md`；具体原件条款 → `references/spec-map.md`。
- L3 动捕候选的历史调研 → `references/l3-motion-research-20261119.md`；不构成当前本机端到端通过。
- 场景尺寸类别/先验目录 → `references/asset-dimension-catalog.md`；仅可作候选先验，默认测量以视频证据为准。
- 景别/眼线/相邻镜可剪性 → `references/shot-grammar.md`；运镜 → `references/camera-movement.md`；动作/打斗/步态 → `references/staging-action.md`；构图和光影 → `references/art-direction.md`、`references/lighting.md`。
- 多 Scene/多机位渲染 → `references/multicam-edit.md`；交接/工具契约 → `references/pipeline.md`；常见故障 → `references/pitfalls.md`（已知坑 71 条）。这些专题不覆盖 Q0/Q1 的新职责。

- 逐人源片观察与姿势回放 → `references/character-observation-practice.md`。动作修改范围和项目回归 → `references/action-editing-evidence.md`。
- R1/R2 制作反馈实片对照与局限 → `references/production-feedback-r1-r2.md`。
- 窗口、坐标系和帧起点 → `references/contact-and-time-evidence.md`。绑定候选和逐人审核 → `references/candidate-review.md`。
- 按镜头派工、预览、正式候选与父工程 → `references/shot-handoff-practice.md`。审核中断、暂存和续审 → `references/review-journal.md`。
- 独立盲审板、标注图等额外输入的冻结、回读与判词关联 → `references/review-evidence.md`、`tools/review_evidence.py`。
- 旧双模块证据、动作适配及首轮研究归档 → `references/production-frame-contract.md`、`references/l3-motion-adapter.md`、`references/research-20261118.md`。
