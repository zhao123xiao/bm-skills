---
name: bm-skills
description: 白模（whitebox/blockout）视频全流程制作 Skill——先把原片测绘成场景数据（形状/比例/相对尺寸/站位/投影/不确定度），再从参考视频重建可编辑 Blender 工程，完成拆镜、场景、相机、L3 角色动作、渲染、三方技术审计与打包交付；并含"由文字或图片生成场景/道具白模几何"的可选通道（候选规则，非验收条款）与从失败反哺规则的台账机制。Use when building or auditing a whitebox/blockout video, matching shot timing, camera, space, character action and delivery specs, when generating whitebox geometry for scene/props from text or images, or when the user mentions 白模、白膜、blockout、graybox、白模视频、文本生成白模、AI 生成场景。不用于：纯建模/材质教学、素材与贴图检索、单张效果图、最终视觉签收（那只能由用户做）。Final shot-by-shot visual approval belongs to the user.
---

# bm-skills：白模视频制作全流程

**当前 Skill 版本 2.9.0（本分支审阅候选）**。评分、资产、灯光等项目口径从当前任务的知识库语义检索临时综合，不在技能中预设。新增低分复核队列、SAM/YOLO 诊断和语义规范回执。

**规则与项目分开保存**。技能保存输入契约、制作方法、验证器和无项目数据的模板。片名、源路径、帧数、切点、灯光阈值、评分策略、机器与资产实测只从本次项目读取。开始制作前按 `references/policy-retrieval.md` 从知识库语义检索并临时综合适用规则，回执记录查询和摘要哈希。不要把单片数据、失败帧或制作成绩追加到技能及其默认值。

**每轮经验**按 [知识库治理](references/knowledge-governance.md) 整理。将可迁移的现象、适用条件、证据、根因、修法、反例和复测结果写入获准的白模经验库，记录检索时间、查询主题、结果摘要哈希、解析与全文摘要比对。不要把单个文档 ID 固定为所有项目的规范来源。单片原帧和测绘仍留在该片专库或原项目目录。缺少写入权限时明确标记待入库。
你负责用户指定范围内的制作、诊断和技术检查。最终逐镜视觉签收只归用户。
**动作与光影返修入口**：人物举手、转身、持物先查可见剪影与邻帧节拍（`references/staging-action.md`）；灯位、投影和半影先找同一接收面（`references/lighting.md`）；短时明灭先排查曝光、遮挡、局部光和渲染闪烁（`references/dynamic-light-events.md`）。像“手臂不见”这类跨组问题先按 `templates/repair-card.md` 的归因顺序检查，只派一个主责。关联已有逐帧观察可用 `tools/repair_brief.py` 汇总，不能据此改变 Q0/Q1 的原结论。返修后由独立审核 Agent 按 `templates/repair-card.md` 的“实片前后对照”先盲判再解盲，不由制作方选胜者。

首次解压或换机时，按 `SELFTEST.md` 用 Python 3.10+ 检查 `VERSION.json`、`jsonschema>=4.18` 和 `Pillow>=10`，再试运行审核命令。

## 0 开工检查

0. **先做语义规范检索**（`references/policy-retrieval.md`），再核对当前验收原件和用户要求。模型临时综合检索结果，记录查询与结果摘要哈希。冲突、无适用规则或结果不足时向用户提问，不靠固定文档 ID 自动裁决。

1. **锁定视频与完整解码**：记录源 SHA-256、宽高/SAR/FPS/time base/PTS/N；建立 0-based `source_frame_index` 与每帧 PTS 对照，保留逐帧图像资源。
2. **版本与工具**：记录 Blender/FFmpeg/解码器版本；实际路径与版本不明先做只读探测，不改原件。
3. **核验当前项目指定的角色资产**。按语义检索得到的适用范围和用户要求确认资产来源与许可；记录资产哈希、Blender 版本、姿态、Rig、骨名、单位与轴向，按本次求值网格实测身高与足底。
4. **统筹 Agent 先拆镜**：切点证据和场景连续性由统筹 Agent 确认，再将同一镜头表交给场景测绘和角色观察负责人。每名角色的动作事件、可见状态、交互道具与支撑面随源帧索引移交。
5. **拆帧第一步固定为"全帧向量 → 关键帧"**（2.4.0）：全帧点集先建、关键帧后补；关键帧由 Agent 结合向量判定，不在拆帧时预先指定、不按固定间隔。找画面先查 `tools/wb_vec_query.py`，不逐张读全帧。详见 `references/frame-vector-keyframe.md`。**测绘 Agent 两份 Markdown + 一份问题清单**：产出 `keyframe-survey.md`（详细测量）、`full-frame-index.md`（全解码帧索引）和 `issues.md`（帧 + 像素 bbox），附 `manifest.jsonl` 与**两个扁平帧点集** `frames/keyframes/`（原生 PNG）、`frames/all-frames/`（原生 JPEG q95）。不建按镜头分目录的帧图、不建 overlays/boards/thumbs、不为局部问题切图；不得把全片图像内嵌到一个请求。契约见 `references/frame-package.md`。
6. **M0 测绘就绪**：核对所有解码帧均可索引、镜头映射完整、关键资产/相机/场景关系和预测依据有记录；绝对米制不是前置条件。
7. **按项目规范安排制作顺序**：先从经验库检索角色与环境制作的依赖和审核门禁，再按当前源片开展测绘、建模与动作工作。人物观察和接触面盘点可与环境测绘并行。角色的出现、消失和遮挡依据当前镜头证据处理。
8. **明确审核职责**：按项目语义检索得到的审核范围安排独立审核者；问题退回对应制作负责人，最终 `visual_pass` 仍由用户决定。
9. **AI 几何前置（仅在用到生成式几何时）**：先填齐三样东西再动手——**许可卡**（模型/来源/许可证/是否可商用/是否需署名/取得方式/结论）、**溯源字段**（`.blend` 属性 `whitebox_source` 与内部交接 JSON `models[]` 同内容）、**冻结策略**（不能保证同 seed 同输出的模型，只生成一次并存 `.glb` + 哈希，返修不重生成）。三样缺一，产物只能标 `unrecorded`，不得进场景。详见 `references/ai-geometry-production.md`。

**避免重复开工**：用同一解释器先跑 `tools/review_preflight.py` 区分审核原生画幅与交付尺寸；它只查工程条件，不是 Pilot 或视觉审核。先锁定源帧包哈希，后续审核可复用已验证的原片 PNG。关键特征先分静态点/移动刚体/遮挡线并预留未参与拟合的帧；共享改动要标失效镜头。角色工作的阶段顺序及审核门禁按当前项目语义检索结果执行；技术检查不能冒充视觉审核或用户签收。详见 `references/production-feedback-r1-r2.md`、`templates/repair-card.md`。

## 1. 项目规范检索

项目的验收原件、尺寸容差、角色资产与配色、制作顺序、审核门禁、灯光阈值和交付格式均按 `references/policy-retrieval.md` 从获准的 WeKnora 白模经验库语义检索，再由模型针对当前任务临时综合。不要把单片规范固化在技能中，也不创建本地项目规范文件。冲突或适用范围不明时标记 `unknown` 并询问用户。

## 2. 通用工作边界

- **几何与资产**：记录建模依据、资产来源、许可、版本及证据。具体角色类别、资产来源和视觉呈现由当前项目规范决定。
- **动作**：使用前先核对当前资产的控制骨、通道与时间范围；禁止猜测骨名或把未经验证的骨骼直接用于制作。
- **渲染**：按当前项目规范决定环境、角色、材质和灯光表现。渲染前检查辅助对象、控制器、轨迹与视口元素是否意外进入成片。
- **二维叠加层**：字幕、UI、贴纸和爆炸字样等若依据当前源帧判为屏幕叠加，默认不建模进 3D 场景，也不计入场景相似分数。只有当前项目语义检索和用户决定明确批准时才作为例外。无法判断是世界物体还是屏幕叠加时标 `unknown` 并询问。

## 3. 工作准则

**帧索引双记录**：统一 `source_frame_index`（解码后 0-based，JSON 字段用 `source_index0`，两者同义）+ `pts/time_base`；若标准使用 1-based，另存 `frame_number1`（`frame1 = source_index0 + 1`）。**`spec_frame_number` 已废止**——它在任何 schema 与模板里都不存在，写了等于没写。禁止只写"第 N 帧"。

**单变量修改**：每次只改一类变量（相机位置/旋转/焦距、场景位置/尺寸、人物位置/朝向/尺度），改完立即同帧对比。每条改动记录：当前问题、判断依据、修改对象、修改前后截图。

**空间先于构图，比例先于细节**：顺序是"理解投影/相机 → 建立视频支持的相对尺寸与布局 → 砌几何 → 构图/动作"。绝对米制不是目标前提；尺寸/形状比例/相对间距的容差由当前项目规范检索确认，遮挡细节应标明证据与不确定性。禁止用缩放掩盖空间错误；不得通过单帧挪相机、变形墙体或缩放人物掩盖跨帧错误（见 `references/measurement-work-package.md`）。

**技术 ≠ 视觉**：机检通过不等于视觉合格；未检查项一律 `unknown`，需用户判定的结论一律 `pending_user_review`。

**复刻判据**按验收原件、原片实测、创作建议分别标注来源。原片支持的急摇、突停和重复景别要保留。创作性镜头可参考 `references/camera-movement.md`。

**自动化纪律**（详见 `references/blender-headless.md`）：
- 命令顺序 = 文件 → 输出/渲染参数；脚本用 `-P`，加 `--python-exit-code 1`，只信 `$LASTEXITCODE`。
- 渲染是"提交 + 轮询核对"：PNG 帧数必须等于 `frame_end-frame_start+1` 且无 0 字节，再编码。
- 每阶段写 `diagnostics.jsonl`（`auto_fixable:false`），**只诊断不静默修**；缺失视为无证据。
- 开工先写 `bpy.app.version`；未登记版本先跑"版本/引擎/输出/单位"四连探测。

**证据命名**：`evidence/<shot_id>/f<source_frame_index:06d>.jpg`，对比图加 `_vs_f<frame>` 后缀。

## WeKnora 远程域名接入

视频任务设置 `BM_WEKNORA_MODE=api`，每个项目使用独立标签模型名，逐帧验证回执。主机提供真实图像向量和分页导出。客户端无需本地 embedding、rerank、数据库或 Docker。先按[API 使用说明](references/weknora-api.md)运行单帧，再按任务授权进入全片。

以下为旧 host 与只读 MCP 路径。本项目在 WeKnora HTTPS 域名发布了原生只读 MCP endpoint，限于 BM 经验库；3060 Claude Code 本机注册脚本使用 DPAPI 凭据。获准的 REST 工具走 HTTPS API；不通过公网暴露数据库。`tools/weknora_domain.py` 支持显式知识库限定的 `check/search/list/read/upload`；使用本机独立令牌文件，拒绝远程明文 HTTP 和重定向。测绘 Qwen embedding / 向量缓存若还依赖本机 embedding 端点、Docker/SQL，则远端域名可访问不代表该测绘子阶段已具备；没有受支持回执就标 blocked，不绕过公网安全边界。Windows RTX 3060 自适配说明见 `tools/rtx3060/PROMPT_3060_SELF_ADAPTATION.md`，只有检测到 RTX 3060 才由 `Read-AdaptationPrompt.ps1` 自动读取。

## 4. 流程

### 步骤 0｜预检与输入锁定

1. `hash_standards` 记录适用原件 SHA-256；`inspect_video` 记录媒体元数据、逐帧 PTS/time_base、解码数和源视频 SHA-256。
2. 核验图像/视频查看能力；不能查看图像时不得声称完成视觉审核。
3. 对指定 L3 Rig 做只读身份/兼容盘点；后续只操作派生副本，不把兼容检查误当作动作通过。
4. 建立本次工作目录与源帧索引；任何导出帧均绑定 `source_frame_index`、PTS、路径及哈希。
5. 大量全帧图像使用本地帧资源目录和分批读取；Markdown 只放相对路径，不一次性内嵌或提交全部图像。

### 步骤 1｜统筹 Agent 拆镜与场景分段

`suggest_shots` 只给候选。统筹 Agent 检查切点前后帧，确认 `shot_id` 首末帧/PTS、切点证据和 `scene_id` 连续性；人物动作、遮挡、快速运动、闪光本身不是切镜证据。逐镜分别记录场景复用依据、相机变化、资产出现/遮挡和未决项，然后向测绘 Agent 派发镜头表。

### 项目配置与返工交接

- 片级向量工具在主机与 API 模式均显式传入 `--config <video.json>`。按 templates/wb-video.example.json 填本片值，检查总帧、切点与实际帧包。灯光比较用 `light_probe.py --thresholds <本片阈值.json>`，未提供适用阈值只记录测量和无法判定。
- 每次返工先登记冻结基线、父候选、当前完整候选、在试分支、唯一缺陷、目标镜、改动变量、接受与撤回条件。跨分支累计实际修改轮数，同输入复跑和诊断另计。每阶段写 diagnostics.jsonl 并列出候选、开始结束时刻、输入输出摘要、运行方式、失效范围和下一项有效动作。单镜和同维度无改善的停止规则见第 6 节。
- 开始拟合前冻结独立留出帧。分开记录拟合、留出、邻镜控制样本和去重覆盖，参与调参的留出帧降级。相机先看固定背景，再看运动物体、光线与遮挡。先看原生图同帧误差、接触与控制区，再选择有依据的候选做全片编码验证。实际成片仍需完整逐帧审核。原生像素未变却跌线时，先对照解码、预处理和缓存摘要。
- 记录每个比较的基线、输入类型、分数策略和精确命中数。仅复用同一输入字节、模型、提示词和预处理版本的评分。禁止以平均分或局部抽样代替全帧审核。每次共享变化后重验受影响镜头。
- 查漏补选时，--add-keyframes 仅支持尚未选帧的包。用新修订从同源建立空包，先试导合并清单并核原帧身份，迁移人工记录并复核。再按获准流程回写同库、回读并检查一致性。dry-run 可能写本地输出，草稿用隔离目录。

### 步骤 1.5｜M0 测绘工作包（先测后建）

统筹 Agent 确认镜头表后，按 `references/frame-vector-keyframe.md` §1 的固定顺序执行（2.4.0 现行默认）：

1. `prepare_measurement_package.py --video <source> --shots <shots.json> --keyframes none --out <measurement-dir>`：只建全帧点集（`frames/all-frames/` 原生 JPEG q95 4:4:4），立刻 `--verify`；
2. **特定 WeKnora 占位描述适配路线**：3060 只上传原帧，WeKnora 主机用 `whitebox-label-stub` 按帧号返回固定描述，**不调用真实 VLM/LLM，不做 OCR/摘要**；只有图像向量由主机的 `当前知识库语义检索到的图像 embedding 模型` 对原图真实计算（按目标模型回执核验维数）。缺失或错标、路由未知、后台 LLM 富化仍开启即停止，不得回退网页默认上传。主机整片走 `tools/wb_kb_ingest.py --config <video.json>` 并按 FV-08 验收；3060 单帧复测用随包 [tools/frame_write/one_frame.py](tools/frame_write/one_frame.py) 或它的本机 MCP，按[正反例与回执](tools/frame_write/README.md)判定。此限制不覆盖后续关键帧测绘；
3. `wb_vec_cache.py build` → `verify`：本地向量缓存（`<out_root>/<视频名>/vec-cache/`），后续 Agent 的首选入口；
4. `wb_keyframe_candidates.py`：每镜候选 + 联系表（只读）；**Agent 看联系表判定**关键帧，写 `keyframes_selected.json`（每镜含首尾帧，理由必填，>8 帧写理由 + `transition_frames`）；
5. `wb_keyframe_commit.py --dry-run` → 正式回写 `custom_metadata`（只写标量），自动刷新缓存索引；
6. `prepare_measurement_package.py --add-keyframes <keyframes_selected.json> --video <source> --out <measurement-dir>`：从源片无损补导关键帧 PNG（逐帧证明与全帧 JPEG 是同一帧），更新 manifest/骨架，再 `--verify --verify-hashes --check-source`。

7. **查漏**：Agent 运行 `tools/survey_discovery/native_stage.py`（或 `--prepare-only` 后投隔离 Comfy 图），将原视频全帧候选与同库初选清单对照。独立原图核实后补原关键帧页或仅出新选帧草稿；未跑/失败记为未查漏，不得宣布完整。无原视频的文本模式不调用。见 `references/survey-discovery.md`。

此后测绘 Agent 按 `references/frame-package.md` + `references/measurement-work-package.md` 与模板完成测量。片级工具必须传 --config。旧的一步式 `--keyframes <keyframes.json>` 仅供历史兼容，不得用固定数量/间隔替代本片测绘和用户决定。需要找"某个画面"时先 `wb_vec_query.py --text/--frame`，只打开命中的帧号。

- **关键帧测绘**：按几何信息增益选帧（墙地线、拱顶、门洞、遮挡起止、视差转折），在**原生分辨率 PNG** 上测量；记录镜头/场景、资产形状/比例/相对尺寸/位置、走廊方向、投影/遮挡、相机线索、光线和阴影。对每个估计写方法、证据帧、假设和置信度。**禁止用缩略图测量**。
- **运镜参数：同镜全帧核对**（决策登记册 §3.12）。在本阶段按源帧号及 PTS 核对镜头首末之间的全部解码帧，由本地工具逐帧跟踪固定背景；Agent 查看起止、转折、遮挡和跟踪不可靠处的原帧及邻帧，必要时扩大复核范围。记录方向、速度变化和不可判原因；关键帧 JSON 引用镜头级核对记录。资产细节仍按关键帧测绘；非关键帧发现漏项时补选并回写。执行口径见 `references/measurement-work-package.md` §3.1 D。
- **光线：关键帧测空间分布，同镜全帧查时间变化**（决策登记册 §6.12）。关键帧测亮暗区域与阴影接收面；本地工具随运镜跟踪同一可辨表面，Agent 复核可疑变化及其前后原帧。整幅变亮不等于灯变亮；原因无法区分时保留帧段，记 `unknown`。
- **非人物动态资产**（决策登记册 §2.15）：关键帧记部件状态，同镜全帧核对影响布局或遮挡的运动事件。用固定背景区分物体运动与运镜；证据不足只报画面变化，不猜真实位移或角度。
- **一视频一套 WeKnora 测绘数据**（决策登记册 §5.15）：全帧和选出的关键帧共库；在对应帧文档维护测绘 JSON，按 `asset_id` 自动生成只读资产索引。场景制作按索引回到证据帧，不手工同步第二份参数。
- **全帧制作索引**：必须覆盖全部 N 个解码帧，每帧绑定 source index、PTS/time_base、shot/scene、`is_keyframe`、JPEG 路径/哈希、资产可见性状态和制作相关事件。按索引区间分批读 `frames/all-frames/`，不以关键帧或联系表代替。
- **问题清单**：任何"这块不对"写成 `issues.md` 的一行：`frame_path` + `bbox_px`（原生像素 `x,y,w,h`）+ 观察 + 证据 + 状态。**不切图、不画标注图、不做联系表**；需要放大就在读取端按 bbox 临时裁，不落盘。校验：`python tools/frame_issue_ref.py --package <measurement-dir> --strict`。
- **几何精细化**：消失点/地平线、单视图度量、平面整流与尺度锚点的可执行流程见 `references/video-to-geometry.md`，工具 `tools/scene_constraints.py`。
- **误差口径**：场景尺寸、形状比例和相对间距的项目容差从 WeKnora 语义检索后临时综合。低置信度或遮挡细节可在项目规则允许时基于上下文预测，标为 `inferred`，不可声称已被原片测得。
- **M0 就绪条件**：两个帧点集完整并通过 `--verify --verify-hashes --verify-deep`（哈希覆盖关键帧 PNG、索引逐行对 manifest、关键帧理由不得为 pending）、索引连续、shot 范围覆盖、主要资产和场景关系有记录、`issues.md` 通过 `frame_issue_ref --strict`、预测/未知显式；分别查每镜运镜、光线时序及适用的非人物动态资产的全帧核对记录，未核区间不得报完成。M0 是建模前资料就绪检查，不再叫 Q0。旧 `assets.json`/`as_validate.py` 为可选历史结构化路径，不是默认门禁，也不替代场景审核。

### 步骤 1.6｜建模前生成并验证场景清单（必做）

统筹 Agent 从本片测绘及 WeKnora 原文档生成清单，锁定来源、时间线、可复用类别与独立实例、相机/变焦/切点、光线、遮挡及未决项。在开始生成白模之前先保存，再用 `tools/scene_manifest/run_manifest.py --check` 校验完整输入。运行方法及技术预演与正式验收的分界见 `references/scene-manifest-workflow.md`。

### 步骤 2｜场景制作 Agent：环境资产与粗场景

场景制作 Agent 只制作人物之外的环境内容：场景几何、道具/固定资产、相机、灯光和阴影。输入为通过建模前校验的场景清单、统筹 Agent 发布的任务、关键帧测绘 Markdown、全帧索引/图像包和镜头表；不得只看关键帧或联系表。

先搭粗场景骨架，再与相机联合迭代；场景精细度可以适度简化，但可见资产的形状类别、比例、大小、相对位置、遮挡和镜头投影应符合测绘目标。对白模排除原片颜色、材质、纹理；保留场景中需要构建的光线方向、阴影与可见性。

物件是否建模按其对空间位置、遮挡、交互、轮廓或镜头透视的影响决定。相对尺寸可用项目内单位，不要求米制；可观测量的容差由当前项目检索结果决定，隐藏细节按测绘 Agent 的预测依据处理。禁止为了单帧对齐把墙做成随帧变形、使用 billboard/相机朝向约束掩盖几何问题，或随意缩放/移动相机来掩盖错误。

**依据项目选定的尺度参照再建几何**：先以当前项目证据和语义规范确定适用的尺度锚。不得把未经验证的人体高度当作实测标尺。角色资产来源按当前项目授权决定。**机位高度必须单独记录 `camera_height_m`**（写依据或 `assumed`）；"相机高度靠猜且不记录"是本项目已发生的返工根因（`pitfalls` #58、SMC-10、MT-13）。

**先查本片语义规范回执**：门高先验、接触容差、机位高度、焦距能否求、角色配色等议题按当前项目检索和用户决定处理。结果冲突或不适用时保留 `unknown` 并向用户询问。

Q0 在环境/相机/光线完成后执行；场景制作 Agent 不得自我签收。Q0 的差异按 `references/q0-q1-review.md` 逐帧审核并返修。

### 步骤 2.5｜AI 几何生产（可选：图/文 → 白模几何）

**只在场景里确有缺口、且该缺口会影响空间位置/遮挡/交互/镜头透视时启用**（沿用 A12）。角色几何**永远不走这条路**（红线 1）。

三条路径只选前两条：**A 单件工厂**（生成单件道具/建筑 → 导入 → 按锚点定比例 → 进场景，默认）、**B 深度融合**（原片逐帧深度 + mask + 已知机位 → 几何草稿，产出永远标 `coarse`）。**C（指望 AI 直接产出可运镜的整场白模）永远不做**——生成侧没有场景层级、轴线与遮挡关系。

**必做的四件事**（详见 `references/ai-geometry-production.md`）：

1. **比例归一**：生成侧出口统一归一化到单位立方体，**没有真实尺度**。每件必须记 `scale_source ∈ {door_height, storey_height, floor_tile, human_height, relative_only}` 与 `scale_factor`；只有 `relative_only` 的标 `scale_unverified`，**不得参与任何米制结论**。禁止用"看起来差不多"定 scale。
2. **溯源**：`.blend` 属性 `whitebox_source` 与内部交接 JSON `models[]` 两处同内容，含 mode/model/version/engine/date/prompt/seed/octree_resolution/threshold/algorithm/`mesh_file_sha256`/scale_source/scale_factor/operator。没有它，"生成的"与"手砌的"在交接包里无法区分。
3. **许可闸**：启用任何生成模型前先填许可卡；`deny` 的不得进生产环境；`conditional` 的条件要抄进交付说明。**不得**用"开源"代替许可证结论。
4. **冻结**：生成侧不能保证"同 seed 同输出"（VAE 解码 + 等值面提取有浮点非确定性，部分节点甚至不暴露 seed）。所以不能保证的模型**只生成一次**并存 `.glb` + 哈希；返修改 `.glb` 或换新件，**不得重新生成**——重生成会把已校准好的比例和摆位全部打乱。

内部制作工程保留溯源。客户交付副本在完成内审后清除内部标签、审查清单和源路径，复开重渲验证。

**验收**：AI 道具同样要过 Q0（形状"像"不是判据，剪影与遮挡才是）。机检部分按 `AG-08…AG-12`（可读入、包围盒不退化、比例可复算、溯源齐备、Q0 位置正确）。**这些编号目前是候选规则**，未激活前违反只登记 `ag_rule_violation`，不判红线。

**停止条件**：角色来自 AI；缺 `mesh_file_sha256` 或 `whitebox_source`；`relative_only` 写进米制；同一道具在不同镜头被重生成两次且比例不同；许可证 `deny` 或未核；只跑一个 `threshold` 就宣称形状正确。

### 步骤 3｜相机

每镜在 `camera-plan.json` 记录 `freedom`、`focal_mm`/`focal_status`、`sensor_mm`、`principal_point`、`hfov_deg` 与 `sensor_mm_source`；没有证据的值写 `unknown`，不得由缺字段推成实测。唯一交付路径：先运行 `py -3 tools/camera_plan_check.py <camera-plan.json>`，再将同一文件通过 MCP `apply_blender_plan(plan_type="CAMERA")` 应用到新 `.blend` 副本，最后由独立审核者执行全帧 Q0。检查器只校验 CAMERA 输入结构和元数据表达，不证明解算正确或视觉通过；旧 `shots`/`keys` 计划仍可应用，缺少的相机依据会列为 `unknown`。

按镜头建 marker，先定机位高度/方向/俯仰/焦距，再定运动。

**关键帧纪律（手册 E8）**：只打"起点—主要转折/峰值—终点"少量键 → 播放看整体 → 误差集中在某时刻才补局部键。**每加一键必须回放前后区间；无明确改善或引入回弹就撤销。** 关键帧打在真正负责变化的属性上（位置→位置、朝向→旋转或目标约束、焦距→lens），**不得移动人物替代相机运动**。

**相机验收判据**：键尽可能少但足以控制运动状态；运动方向、构图、速度趋势、遮挡时点一致；播放无抖动、卡顿、回弹、突然加速。

运镜用受控词表：`dolly | zoom | pan | tilt | truck | pedestal | orbit | handheld | static`（可组合；`dolly_zoom`、`whip` 为特例，必须写条件）。A17 要求"运镜类型一致"，而"推进"与"变焦"是两回事，必须区分记录。**一主运镜 + 至多一个同拍辅助**，辅助须写功能；dolly zoom（dolly 与 zoom 反向）与 crane（平移+升降）是合法例外。

**速度与缓动**以原片的位移曲线、转折帧及测量误差为准。描述镜头时可记录屏幕速度、加减速时长及近远景视差。参考资料里的七秒、六帧和百分比是创作建议。

**解算自由度逐镜记录**。freedom 为 rotation_only、translation、mixed 或 unknown。有视差时采用 COLMAP global_mapper。纯旋转镜头按 COLMAP 两视图单应求相对旋转，不强行求平移。静止或纯平移时焦距不可辨则写 unknown，外部约束须注明来源。固定 Horizontal 传感器适配，传感器宽度按实测或明示假设填写。未取得对应求解工具与证据时不得宣布解算通过。

**相机投影参数**：`focal_mm` 只有在"实际成像像素宽度"已知时才有意义；标称焦距存在误差，不能据此声称像素级一致；按当前设备、裁切和成像证据测定或标为假设。记录 `hfov_deg` + `sensor_mm_source ∈ {datasheet, measured, assumed}`；`assumed` 时禁止声称"像素级一致"。`sensor_fit` 先锁 `HORIZONTAL` 再取 `angle_x`；**AUTO 只许出现在分辨率永不变的沙盒**。

**残差低 ≠ 解算对**：还要过几何三检——地平线水平、垂线收敛、已知尺寸参照物对得上。按当前视频实际噪声与跟踪不确定度归一化视差，分类 tripod/nearly-nodal/3D；旧版本中的百分比只作案例经验，不能作为统一门槛。解算 RMS 不可跨镜比较（按最长镜头宽度归一）。设尺度只用 `Set Scale → Distance`（两条已知间距 track）；**直接缩放已解算相机会让底片逐帧抖动/扭曲**。

**视差判据**：每镜至少标 2 组近/远景配对点，逐帧看相对位移，再判定是 dolly 还是 zoom、truck 还是 pan（见 `references/camera-movement.md`）。错误焦距会让解算"看着对、尺度错"，这类错误在单帧上无感、在成片里放大。

**Q0 场景审核**：按本片启用的审核范围，独立审核原生帧对、相机、几何、布局和光影。未解决的 Q0 阻断不能作为场景已通过或用户已验收。

### 步骤 4｜角色与动作（按项目适用范围）

角色资产及允许的制作方式按当前项目语义规范与用户决定执行。若选择绑定骨骼资产，在哈希/版本检查后的派生副本中工作。人工路线覆盖指定 L3 的可见动作。Adapter 归档时，单目求解与尺度、身份与接触、掌足网格核验仍待实片逐项验证。隐藏关节和接触真值保留 `unknown`。 详见 `references/l3-local-first.md` 与 `archive/l3-motion-adapter/README.md`。

当前项目若选择绑定骨架路线，先核验目标资产和工具契约。模型观测只能提供候选；单目姿态、根轨迹、尺度、接触和身份均要独立验证。

角色制作 Agent 依据全解码帧证据、角色范围和审核状态，在项目授权的派生副本中制作。保存后关闭、重开并查验实际变形与动作，不将观测点直接冒充骨骼键。

**接触审查**：在当前项目语义规范要求接触或滑移测量时，先说明被测表面、实际测点、坐标系、接触窗口和容差来源。无法确认时保留 unknown，不得用端点、目标位置、代理标记代替掌面/脚底真值。

### 步骤 5｜渲染与对比

**尺寸**：依据本片适用规范和源画幅确定输出尺寸；需要同比、偶数或特定像素下限时用显式计算后写入派生工程，不用百分比近似凑尺寸。

**采样**：根据本片光线、噪点、运动和交付规范选择采样与渲染器，保存可复核设置。出现闪烁或噪声时复测，不为省时牺牲已确认的画面要求。

**用户预览**：按本片要求可降采样或缩小画幅，必须标明预览状态。正式逐帧核对使用本片原生栅格；交付使用获批尺寸。

**存储纪律**。按阶段记录实际新增与复用字节、剩余磁盘和峰值预算。一镜保留一套交付序列。多机位分别输出防覆盖。用不可变摘要索引复用已验证帧，依赖不明时按全工程失效。审核证据、历史交付和上游输入原样保留。新场景优先 scene_state.py --archive，大型审核可用 --compact-frames，见 references/candidate-review.md。

**对比形态**：依据本片检索和用户确认的版式、上下顺序和画幅进行对齐。当前已确认的上下拼接顺序是**上白模、下原片**（2026-11-18 用户修订），项目若另有要求必须重新检索并确认。先按原片索引和 PTS 对齐同一帧，再按项目要求拼接或并排核对。尺寸检查不能证明内容顺序，必须回看对应画面。
交付对比布局记录为 `[whitebox][original]vstack=inputs=2`，它只描述当前项目的证据布局，不是所有项目的视觉规范。



**音频**：以本片语义检索和用户要求确定音轨、位深、声道、采样率、码率和尾差。按源帧与 PTS 核定时间线，不能以音频时长误截视频。

### 步骤 5.4｜D0 确定性门（是否启用由本片规范决定）

**只回答一个问题：同条件跑两遍，结果是不是同一份。** 详见 `references/determinism-gate.md`。

按本片预先冻结的诊断样本分层抽检，不用诊断抽检替代 Q0/Q1：登记每一分镜的代表性图像与已登记事件。清单必须显式写进报告（`<shot_id>/<source_frame_index>`），不得只写"抽查了若干帧"。

```bash
blender -b shot.blend -P render_frame.py -- --frame 137 --out det/a.png
blender -b shot.blend -P render_frame.py -- --frame 137 --out det/b.png   # 同 .blend、同帧、同设置
py -3.12 tools/render_determinism_check.py det/a.png det/b.png --max-diff 0
```

两遍之间**不得**清缓存、不得重开工程、不得改 `--threads`。`--max-diff` 及允许差异由当前项目检索后配置；必须保存同条件样本和理由。

判据：`pass`（全部帧 `max_diff` 达标）、`fail`（任一超差，阻断并修非确定源后整轮重跑）、`not_run`（清单不足或只跑一遍，**不等于 pass**）。

**D0 只证明"可复现"，不证明场景/动作/画面正确。不得把 D0 通过写成 Q0 或技术通过（红线 8）。**

### 低分队列与候选诊断（2.9）

- 用 `tools/score_triage.py` 读取最终编码视频的逐帧分数。`--low-threshold` 和 `--mean-gate` 必须从本片明确配置传入；此工具不在代码中固定分数。
- 全片均值低于本片 `mean_gate` 时发起人工复核。这是分流触发器，不是画面通过门。低分段、相对冻结基线的新跌线和每镜正常控制帧始终进入复核队列；均值达标不能清除这些项目或正式 Q0/Q1 阻断。
- 每段先检查最低帧、段首尾及邻帧；出现明确差异后扩展至该段和邻段。审核回执说明触发原因、复核范围、判定人与逐帧证据。
- 在已获授权的 Intel XPU ComfyUI 实例运行独立的 YOLO/SAM 候选诊断。模型、工作流、设备、输入帧 SHA/PTS 和检测框/掩膜摘要进入运行回执。候选定位不能证明几何真值、接触或制作范围，也不自动赋予 Q0/Q1。
- 正式 Q0/Q1 仍覆盖全部解码帧。诊断队列不能替代全帧审核。

### 步骤 5.5｜Q0/Q1 全解码帧审核

同一独立审核人分别完成 Q0 和 Q1。正式审核使用 `schemas/ai-frame-reviews-v1.2.schema.json`，每门用 `tools/frame_review.py prepare --formal` 准备原生帧对，登记候选与场景签名。**帧对是临时工作集**：默认三套 PNG 以 `N×W×H×12` 字节加证据估算，绑定候选可选 `--compact-frames`，只写上下拼接 PNG 并按 `N×W×H×6` 加证据估算，验证时重新解码两片核对每帧原生 RGB，工具会打印 `PEAK ESTIMATE` 并在空间不足时拒绝（`--max-peak-gb` 可设硬上限）；`validate` 通过后跑 `frame_review.py prune --manifest … --reviews …` 删除三套 PNG。**prune 只接受正式资格 `eligible` 的审核**，被阻断的轮次默认保留证据（`--allow-blocked` 仅用于显式归档且回执永不放行）；回执同时绑定 manifest 与 reviews 的哈希，删证据后改判词会被拒绝回读。Q1 绑定原片逐人清单。`tools/review_journal.py` 支持按帧续审，`tools/frame_review.py validate --require-pass` 生成回执。操作与例子见 `references/candidate-review.md` 和 `tools/scene_archive.py`。

状态为 `aligned / within_tolerance / predicted_continue / needs_repair / unknown`。确认超差问题交给对应制作 Agent 修复；同帧可以同时有待修项和未知项。每轮先重看受影响帧段和邻帧，最终 pass 前对该门重新覆盖全部解码帧。场景测量与角色动作使用各自经项目检索确认的判定口径。被遮挡或低置信度细节有依据地预测可继续并披露；`unknown` 无法判断时不得伪装通过。审核 Agent 不制作、不修复，不替用户声明最终 `visual_pass`。

### 步骤 6｜交付

1. 按当前项目检索到的交付规范确认成品、对照素材、工程文件与内部审计材料的范围。
2. 使用适用的检查工具核验命名、音轨、逐帧时序、工程复开和渲染一致性；只在项目规范要求时检查特定格式或附属文件。
3. 内部原始输入、审核证据、返修记录、未决项、许可和机检报告按项目数据边界保存。清洁交付副本与内部工作区按项目要求管理。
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
| 走路像滑冰 | 同步检查步长、步频、速度和接触窗 | 只改根轨迹 |
| 两人像摆拍、没有戏 | 距离是否停在 0.6 m 中性；有无 move 标 beat | 明确距离语义，加动作/姿态变化 |
| 打斗读成"预知" | 反应帧是否早于命中帧 | 把反应推到 `impact+0..2` 帧 |
| 手在空气里抓 | 手臂 IK 是否激活；有无道具握点 | 用空物体做握点；S10 标 `unknown`，不得写 pass |
| 墙上画/招牌任何机位都是矩形 | 是否 billboard、父级/约束指向相机、相机是否 `ORTHO` | 世界锁定平面 + `PERSP`；Lens Shift 调灭点，不转相机 |
| 投影贴图在大平面上拉花 | 是否用 `Project from View` 贴未细分的大四边形 | 细分到面 <50–80 px，或烘焙（Window，UV 0–1 不重叠） |
| 推镜时贴图从边缘滑走 | 投影只保证解算机位，运动超界 | 分层投影/补真几何/限制运动范围 |
| 走廊宽窄异常 | 同深度横向参照、第二锚点、传感器与畸变 | 把先验当实测 |
| 解算残差很低但空间对不上 | 残差不是正确性证明；是否直接缩放过相机 | 几何三检；`Set Scale → Distance`，不要缩放相机 |

**两套顺序，别混用**：
- **首次搭建**用 E1：拆镜 → **粗场景骨架（只放锚点）** → 相机/尺度/几何联合校准 → 镜头验收 → 人物整体 → 动作细节。
- **镜头验收不通过后的排查**用手册表 4：时间轴 → 相机 → 场景 → 人物质心 → 躯干四肢 → 曲线中间帧 → 光照输出。

原因：搭建时需要场景参照物才能定机位；排查时若先动场景，相机的错误会被掩盖。

## 6. 完成判据与停止条件

对本片启用的每个审核分镜，应有：统筹确认的切点/场景表、M0 测绘工作包、Q0 全帧场景审核、角色 L3 制作状态、Q1 全帧动作审核、机检与未决项清单。

- **M0**：`keyframe-survey.md`、`full-frame-index.md`、`issues.md`、manifest 和**两个**帧点集覆盖全部解码帧，并通过 `prepare_measurement_package.py --verify --verify-hashes --verify-deep`（结构、关键帧哈希、索引逐行一致、关键帧理由非 pending）与 `frame_issue_ref.py --strict`；关键帧测量（在原生 PNG 上）、相机/场景/资产关系、光线/阴影与预测假设齐备。**"包校验通过"不等于"测绘就绪"**：工具只证明证据完整，不替人判断测量质量。绝对米制不是通过前提。
- **存储**：单项目总占用与帧点集体积已打印；超过本片检索到的预算要有书面理由；不存在第三个图像目录、不存在第三套渲染帧、不存在为问题切的图。
- **D0（2.2.0 候选）**：每个 shot 的首帧、尾帧、事件帧已列入抽检清单并逐对比对；结果记 `pass | fail | not_run` 之一；`fail` 时已归因到具体非确定源并整轮重跑；`max_diff_allowed` 若大于 0 已写明理由且未超过 1。**D0 的 `pass` 只证明可复现，不证明画面正确，也不等于 Q0 或技术通过。**
- **Q0**：建好的环境/相机与源视频逐帧对照；颜色/材质/纹理差异不报错。场景尺寸/形状比例/相对间距按本片语义规范；有依据的隐藏细节预测可按项目规范披露。
- **Q1（如本片规范适用）**：当前项目指定角色资产的动作与源视频逐帧对照，审核动作、姿态、身份、位置、时序、遮挡和可见接触。角色审核使用本片角色规范，不借用几何容差。
- **技术/交付门**：`references/frame-audit.md` 中 T1–T5 独立执行；`tools/frame_audit.py` 仅覆盖 T3/T5 的说明子集，不是全自动视觉审核。
- **最终状态**：`technical_pass`、Q0/Q1 审核结果、预测/未决项分开写；`visual_pass` 只能由用户给。AI/机检覆盖完整不等于视觉真值。

返工预算由当前项目语义检索确认；每次只改一个变量并登记原因、范围和结果。超出预算或重复无改善时停止并复核根因并提交根因假设、前后帧证据和剩余风险转统筹处理；此返修治理不取消 Q0/Q1 全帧覆盖要求。

## 7. 红线（命中即停，不得交付）

1. 使用了违反当前项目资产来源或许可规范的角色资产。
2. 切点、总帧数与原片不一致，或对比片缺失/形态错误。
3. 白模或对比片没有音轨。
4. 包内多文件（meta、报告、子文件夹、`.blend1`）、blend 是快捷方式/备份。
5. 片尾最后一秒存在黑帧。
6. 人物漂浮、穿模、抽动、后段静止。
7. **接触或碰撞未过**。逐镜逐接触窗核对受检网格、固定测点和世界坐标滑移。相邻帧位移、整段变化率和测量不确定度分开记录。不得借用历史片的固定滑移容差。容差依据不足时阻断该项并标 unknown。
8. **把技术项当视觉验收**：用帧数、哈希、`action_slot`、全幅亮度均值、包格式审计替代画面/动作/空间验收。
9. 用"AI 生成"或"时间不够"解释对齐偏差。
10. 代用户声明视觉通过、代填飞书状态。
11. **把预测伪装成视频实测**；遗漏可见且影响场景关系的重要资产却不说明；对场景度量不记录方法/依据/预测状态。绝对米制不是要求。
12. **跨镜相机/场景比例有冲突却取平均掩盖**；全片只用一个接触容差。
13. **拆帧出现第三套图像**：按镜头分目录的帧图、`overlays/`、`boards/`、`thumbs/`、为某个问题切的裁剪图/标注图；或同一镜头的渲染帧存在多套副本、逐帧对比 PNG 未编码成 mp4。命中即按 `references/frame-package.md` 重建。**正式例外（2.4.0）**：WeKnora 每视频知识库里的全帧检索副本（与 `all-frames` 同字节、逐帧绑定 SHA，只检索不测量）与选帧用联系表（选定后可删、不得作证据），见 `references/frame-vector-keyframe.md` §3/§8。
14. **AI 生成的几何缺溯源**：没有 `whitebox_source`（或与交接 JSON `models[]` 不一致）、没有 `mesh_file_sha256`、或 `scale_source` 写 `relative_only` 却用于米制尺寸/体积结论；以及**许可证未核或结论为 `deny` 仍用于生产**。命中即从交付包移除该几何。
15. **用"可复现"冒充"正确"**：D0 通过被写成 Q0 通过、技术通过或视觉通过；或连续出现差异却不归因、直接重渲覆盖。命中即按红线 8 处理。

## 7.5 ComfyUI 执行通道（候选，2.3 提案）

**性质：候选通道，不覆盖任何验收原件、不改变 Q0/Q1 职责、不产生视觉通过；启用前需用户批准。** 详见 `references/comfyui-pipeline.md`。

- **可安装源码**：`comfyui/whitebox3d`（0.3.1，20 个注册名），见 [从干净检出安装与实跑核验](comfyui/README.md)。不再按制作机绝对路径找历史 17/18 节点包。3060 默认动作 worker 不安装；用户授权的制作主机按需安装。
- **能跑什么**：帧包、切点、几何约束、向量缓存/查询、COLMAP（CPU）、prefab/Blender、逐帧差异、灯光、相机与台账校验等。`WBKeyframes` 仅为旧图保留；生产关键帧由 Agent 按 `references/frame-vector-keyframe.md`（FV-09）判定。
- **不能跑什么**：Q0/Q1 视觉判定、`visual_pass`、台账裁决、角色 L3 打键、许可卡/交付说明（见 references/comfyui-pipeline.md）。
- **等价要求**：节点输出必须落盘并进 `manifest.jsonl`/`diagnostics.jsonl`；提交前用工作区外置的 `tools/pipeline_lock.py` 锁版本（规格/工作流/脚本/模型/Blender/ComfyUI），漂移即拒绝运行；**节点跑成功 ≠ 验收通过**（红线 8/15 照旧）。
- **范围**。记录本次节点注册名、图内实例数、实际执行节点、图哈希、prompt_id、输出与终态。补跑只能证明该任务的执行，不能追认早期制作路线。随包 WBColmap 仅作技术诊断，正式求解需按镜头自由度另验。
- **已知坑**：有副作用的节点必须 `OUTPUT_NODE=True`（否则静默不执行还报 success）；字符串传路径不建立执行顺序，需可选 `IMAGE` 输入连依赖边；`light_probe` compare 用 exit 1 表示判定不通过；Blender 5.x 用 slotted action（无 `action.fcurves`）。

## 8. 参考文件

按需加载（条件 → 文件）：

- **拆帧第一步（全帧向量入库 → 关键帧选取、本地向量缓存、以文/以帧搜帧）** → `references/frame-vector-keyframe.md`；工具 `tools/wb_kb_ingest.py`、`tools/wb_vec_cache.py`、`tools/wb_vec_query.py`、`tools/wb_keyframe_candidates.py`、`tools/wb_keyframe_commit.py`（环境 `tools/wb_env.py` + `templates/wb-env.example.json`、视频 `templates/wb-video.example.json`）。
- **拆帧契约（两点集/问题清单/存储上限）** → `references/frame-package.md`；工具 `tools/prepare_measurement_package.py`、`tools/frame_issue_ref.py`；表格模板 `templates/keyframe-survey.md`、`templates/full-frame-index.md`、`templates/issue-ledger.md`。
- 测绘方法与项目容差检索 → `references/measurement-work-package.md`。
- 几何/位置/角度精细化（消失点、单视图度量、平面整流、尺度锚点）→ `references/video-to-geometry.md`；工具 `tools/scene_constraints.py`。
- 灯光与原片对齐（光比、黑位、衰减、软硬）→ `references/lighting-calibration.md`；工具 `tools/light_probe.py`。
- Q0 场景、Q1 角色动作审核/返修闭环 → `references/q0-q1-review.md`；审核/制作角色提示词 → `templates/agent-prompts.md`。
- 动作/光影混合归因、动态灯效事件及实片匿名返修对照 → `references/dynamic-light-events.md`、`references/staging-action.md`、`templates/repair-card.md`。
- L3 当前本地优先制作与 Adapter 归档 → `references/l3-local-first.md`、`archive/l3-motion-adapter/README.md`；现有观测/模型实测细节 → `references/local-motion-backends-20261119.md`。
- 旧 JSON 测绘字段和验证器 → `references/asset-survey-contract.md`、`schemas/as-*.schema.json`、`tools/as_validate.py`；它们是可选 legacy 路径，不是默认 M0/Q0 门禁。方法背景 → `references/asset-survey.md`，研究数值不能替代当前项目语义检索与用户决定。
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
- 多 Scene/多机位渲染 → `references/multicam-edit.md`；交接/工具契约 → `references/pipeline.md`；常见故障经验检索与记录 → `references/pitfalls.md`。这些专题不替代当前项目审核范围。

- 逐人源片观察与姿势回放 → `references/character-observation-practice.md`。动作修改范围和项目回归 → `references/action-editing-evidence.md`。
- 制作反馈与复测方法 → `references/production-feedback-r1-r2.md`。
- 窗口、坐标系和帧起点 → `references/contact-and-time-evidence.md`。绑定候选和逐人审核 → `references/candidate-review.md` 和 `tools/scene_archive.py`。
- 按镜头派工、预览、正式候选与父工程 → `references/shot-handoff-practice.md`。审核中断、暂存和续审 → `references/review-journal.md`。
- 独立盲审板、标注图等额外输入的冻结、回读与判词关联 → `references/review-evidence.md`、`tools/review_evidence.py`。
- 旧双模块证据、动作适配及首轮研究归档 → `references/production-frame-contract.md`、`references/l3-motion-adapter.md`、`references/research-20261118.md`。

- **要查"同条件跑两遍是否一致"/跑 D0 → `references/determinism-gate.md`；工具 `tools/render_determinism_check.py`。**
- **要判接触/滑移/漂浮，或要拆 root_xz 与 lift → `references/contact-proxy-and-lift.md`。**
- **要用文字或图片生成场景/道具白模 → `references/ai-geometry-production.md`（AG-01…AG-12 为候选规则）；背景与边界 → `references/ai-geometry-research-20261130.md`。**
- **要把一次失败写成可回归的记录、或维护跨项目签名索引与规则状态 → `references/failure-record.md`、`references/signature-index.json`、`templates/failure-record.md`。**
- **任何"这个数该是多少 / 这个流程该怎么走"的问题 → `references/policy-retrieval.md`。按当前片源语义检索经验库并记录摘要哈希；冲突时向用户询问。**
- **要把知识库（WeKnora）与仓库对齐、或上传/巡检 → `references/knowledge-governance.md`（三代混存的处置、先删后传、SHA 回读、巡检四项）。**
- **要把可计算环节放进 ComfyUI 一张工作流跑（候选通道，需用户批准）→ `references/comfyui-pipeline.md`（随包制作节点、可跑/不可跑清单、锁版本与证据要求、已知坑）。**

### 完整参考文件索引

- `references/action-editing-evidence.md`
- `references/ai-frame-review.md`
- `references/ai-geometry-production.md`
- `references/ai-geometry-research-20261130.md`
- `references/art-direction.md`
- `references/asset-dimension-catalog.md`
- `references/asset-survey-contract.md`
- `references/asset-survey.md`
- `references/blender-headless.md`
- `references/camera-movement.md`
- `references/candidate-review.md`
- `references/character-l3.md`
- `references/character-observation-practice.md`
- `references/comfyui-pipeline.md`
- `references/contact-and-time-evidence.md`
- `references/contact-proxy-and-lift.md`
- `references/craft.md`
- `references/decision-register.md`
- `references/delivery-checklist.md`
- `references/determinism-gate.md`
- `references/dynamic-light-events.md`
- `references/failure-record.md`
- `references/frame-audit.md`
- `references/frame-package.md`
- `references/frame-vector-keyframe.md`
- `references/knowledge-governance.md`
- `references/known-issues-and-research-20261120.md`
- `references/l3-local-first.md`
- `references/l3-motion-adapter.md`
- `references/l3-motion-research-20261119.md`
- `references/lighting-calibration.md`
- `references/lighting.md`
- `references/local-motion-backends-20261119.md`
- `references/measurement-failure-ledger-20261121.md`
- `references/measurement-work-package.md`
- `references/multicam-edit.md`
- `references/pipeline.md`
- `references/pitfalls.md`
- `references/policy-retrieval.md`
- `references/production-feedback-r1-r2.md`
- `references/production-frame-contract.md`
- `references/production-integrity.md`
- `references/project-decisions-20261209.md`
- `references/q0-q1-review.md`
- `references/research-20261118.md`
- `references/review-evidence.md`
- `references/review-journal.md`
- `references/rtx3060-worker.md`
- `references/scene-manifest-workflow.md`
- `references/scene-match.md`
- `references/shot-grammar.md`
- `references/shot-handoff-practice.md`
- `references/spec-map.md`
- `references/staging-action.md`
- `references/survey-discovery.md`
- `references/video-to-geometry.md`
- `references/weknora-api.md`


- 版本化的项目范围和量测约定见 `references/project-decisions-20261209.md`。
- 车辆接触、盲审与增量渲染操作见 `references/production-integrity.md`。
