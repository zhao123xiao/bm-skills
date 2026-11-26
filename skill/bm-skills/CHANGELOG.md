# bm-skills 变更记录

## 2.0.2 — 2026-11-26（prune 证据完整性）

审计在 2.0.1 上复现出一条证据完整性问题：正式 Q0 的 `validate --require-pass` 对 `needs_repair` 返回 3，但 `prune` 内部固定用 `require_pass=False`，仍返回 0 并删除三套原生 PNG（复现用 3 帧 → 9 张）；删完后把 `reviews.json` 改成 `aligned`，`validate --require-pass` 返回 0。回执只绑定 `manifest_sha256`，不绑定判词与验证结论。

- **prune 默认严格**：先跑 `validate` 并读取验证报告（`verdict` / `formal_eligibility` / `hard_block`）。只有正式资格 `eligible` 才删除证据；被阻断的审核返回 3 并**保留全部 PNG**。
- **`--allow-blocked`**：仅用于显式归档阻断/历史轮次。回执记 `allowed_blocked=true` 与当时的 `require_pass_exit=3`，之后任何 `validate --require-pass` 都不返回 0。
- **回执绑定判词**：`prune-receipt.json` 新增 `reviews_sha256` 与 `validation{...}`；删证据后 reviews 字节一旦变化（哪怕只把 `needs_repair` 改 `aligned`），`validate` 以 exit 2 拒绝正式回读，提示重建原生证据或开新一轮复审。
- **现场记录**：`prune-validation-report.json` 保留"删证据时看到的结论"。
- 新增 `tests/test_review_prune.py`：阻断拒绝且零删除、哈希绑定与换判词拒绝、`--allow-blocked` 永不放行。

## 2.0.1 — 2026-11-26（审计复现后的回归修复）

2.0.0 发布后独立审计提出 8 条问题，全部复现并修复（安装回执在项目 `_install/receipt-2.0.1.md`，不随包发行）：

- **关键帧哈希（审计 #3）**：manifest 新增 `keyframe_sha256` / `keyframe_bytes`；`--verify-hashes` 现在同时重算关键帧 PNG。旧包缺字段会在哈希校验时明确报"rebuild the package with 2.0.1+"。复现：改动一张关键帧 PNG 后旧版仍 `VERIFY OK`，新版报 `keyframe hash mismatch`。
- **问题清单边界（审计 #4）**：`frame_path` 必须是包内相对 posix 路径、只允许两个点集、扩展名与点集一致、禁止 `..`/绝对路径/反斜杠；`severity`/`status` 改为必填枚举；`bbox_px` 只接受四个非负整数（小数/空格分隔一律拒绝）。复现：`../outside.jpg`、空 severity/status、`0.9,0,2,2` 旧版全部通过，新版全部失败。
- **索引深度校验（审计 #8）**：新增 `--verify-deep`，逐行比对 `full-frame-index.md` 的帧号/路径/哈希/关键帧标志与 manifest，并要求 `keyframe-survey.md` 的关键帧理由与测量范围不再是 `pending`。文档明确"包校验通过 ≠ M0 测绘就绪"。
- **审核工作集峰值（审计 #5）**：`frame_review.py prepare` 增加 `PEAK ESTIMATE`（`N×W×H×0.25×3`）、磁盘余量检查、`--max-peak-gb` / `--allow-tight-space`；新增 `frame_review.py prune`，在 `validate` 通过后删除三套原生 PNG 并写 `prune-receipt.json`（绑定 manifest 哈希）。
- **审核模板（审计 #6）**：`templates/agent-prompts.md` 第 1 条由"所有图像按镜头分目录保存"改为两个扁平点集。
- **工具能力标注与测试（审计 #7）**：`light_probe.py` 新增整镜批量模式（`--source-dir/--render-dir/--start/--end/--csv/--report`），并在文档与输出中声明"只比分布，不验证配准"；新增 `tests/test_light_probe.py` 与 `tests/test_scene_constraints.py`。
- **测试回归（审计 #2）**：修 4 个仍按旧接口调用的测试；新增 `tests/test_frame_package_guards.py`，全量 **219 passed, 2 subtests passed**。
- **源帧复用兼容**：`frame_review.py --source-package` 现在接受 v2 两点集（`frames/all-frames/f%06d.jpg`），并区分"与锁定基线逐字节一致"与"与新鲜解码一致"两种语义。
- **主机安装（审计 #1）**：2.0.1 已安装到 Windows Codex skills、WSL skills 与 MCP 环境，并生成安装回执（版本/哈希/路径/回滚副本）。

## 2.0.0 — 2026-11-26（拆帧两点集、问题索引化、灯光与几何标定）

**动因（实测）**：`D:\3D-test\out\霸主-tar10-20261125`（472 帧、5184×2160）落地后占用 **16.08 GB / 4837 文件**，其中 13.57 GB 是 PNG；同一批 472 帧被存了 9–10 份（`measurement/frames/S01..S05`、`analysis/thumbs`、`review/Q0-R4-frames` 三套、`renders/` 五套）。旧测绘只用 648×270 缩略图，直接导致"砖墙暗槽做成外凸层板""门洞位置错""多出立柱"。

- **拆帧只保留两个扁平点集**：`frames/keyframes/`（原生 PNG，测量基准）+ `frames/all-frames/`（全部 N 帧，原生 JPEG q95 4:4:4）。不建按镜头分目录、不建 `overlays/boards/thumbs/crops`。`prepare_measurement_package.py` 重写为 v2 协议：先解码 PNG 再写两集、逐帧哈希、生成三份 Markdown 骨架、自带 `--verify`；新增 `--keyframes` 必填（不许固定间隔凑数）。实测同一片源：**16.08 GB → 543 MB**。
- **问题不进图**：新增 `issues.md` 契约与 `tools/frame_issue_ref.py`。缺陷写成「帧路径 + 原生像素 bbox + severity/status」，校验器会拦下不存在的帧、越界 bbox、帧号与文件名不符，以及**任何两个点集之外的图像**（含切片/标注图/联系表）。`templates/issue-ledger.md` 给出允许值与三类常见写错。
- **渲染存储纪律**：一镜只存一套交付尺寸序列，中间轮次覆盖写；对比片编码 mp4；冻结证据帧 ≤2/镜；单项目 >3 GB 必须有书面理由。写进 `references/frame-package.md` §7 与 `SKILL.md` 步骤 5；红线新增第 13 条。
- **灯光标定**：新增 `references/lighting-calibration.md` + `tools/light_probe.py`。把"灯光不一致"拆成黑位/中位/高光/对比四条可测指标，并给出参数映射（exposure→中位、world→黑位、无阴影 fill→对比、practical→高光）。实片 S01 同一工程只改灯光：对比从 **0.96 stop → 3.27 stop**（原片 3.12），中位 **133 → 24.2**（原片 17.0），高光 **226 → 137**（原片 150）；逐帧误差见项目 `s01-comparison.md`。根因是 18 盏 `use_shadow=False` 的 bounce/fill + AO/raytracing 关闭 + 31 盏灯以 2–3 m 间距铺满走廊。
- **几何精细化**：新增 `references/video-to-geometry.md` + `tools/scene_constraints.py`（LSD 线段 → VP RANSAC → 焦距/地平线 → 平面整流 → 4 点 PnP → 相机空间量测）。合成真值校验：相机高 1.5 / 竖直 2.0 / 间距 2.0 全部 0.00% 误差。实片三帧实测：竖直 VP 支撑 36–85、中位角 89.8–90.5° 稳定；**VP 求焦距不可靠（90–220 mm 等效）**，工具改为拒绝并写 `focal_px=null`，而不是输出好看的错数。
- **文档**：`measurement-work-package.md` 改口径（禁缩略图测量、索引只一份、判据加 `issues.md`）；`SKILL.md` 版本行、开工检查、步骤 1.5/5、完成判据、红线、参考文件同步；`templates/keyframe-survey.md`、`templates/full-frame-index.md` 改为两点集路径。
- **未改动**：Q0/Q1 的视觉签收责任、L3 唯一来源、5% 是项目目标而非米制保证，均保持 1.6.1 原状。

## 1.6.1 — 2026-11-25（独立返修审核与交接）

- BM-25/27/28/30 给返修材料、审核判词和索引分别提供 schema 与中文范例。`index` 只在各份判词引用的材料一致时发布快照，`verify-all` 在接收端按锁定的索引摘要逐项回读。正式逐帧协议继续用 1.2。
- BM-01/26/29 将 `prepare --formal` 放在正式制作入口，候选绑定缺项时在解码前返回。回执分别给出记录校验、候选证据核验和单门准入结果。统筹用 `shot_handoff.py --strict-candidate` 按指定镜头与候选检查 M0 和两门回执。
- BM-02/22 区分门高先验、支撑相帧间位移、窗口漂移和步态统计。米制硬门附尺度和深度条件。`camera_plan_check.py` 能检查旧计划并列出缺失的光学证据。相机应用、工程重开、逐帧画面对齐分步验收。
- BM-03 脚本默认用退出码 3 报告审核未完成。有明确诊断用途时可用 `--diagnostic` 取得原先的诊断退出行为。BM-09/17 补全制作反馈索引与门级语义说明。BM-18 允许文档删去退役的照度比。
- BM-06/12/13 标出 Adapter 归档时的四项能力缺口，更新正式协议入口，并将七项 Q0 业务观察映射到五个实际类别和可派工种。
- BM-07/08 增加包内版本戳和解压自检。新版本安装前后均核对文件清单和回滚副本。
- 实片复测保留了 S03 旧判词中无法回读的袖缘标注 SHA。两名独立审核 Agent 另看同一封存板，在 190–192 帧均无法可靠区分 X/Y。这份局部观察保留无胜者结论。

## 1.6.0 — 2026-11-24（复现缺陷与证据可追溯）

- BM-01：审核回执分开报告 `record_valid` 与 `formal_eligibility`；未绑定历史协议保持可读但不具正式交接资格，`--require-pass` 的历史阻断码 3 不变，`visual_pass` 仍只由用户签收。
- BM-03：measurement ledger selfcheck 检测 Python `-O` 并失败退出，不再因 assert 被优化掉而报 PASS；`frame_audit.py --require-complete` 对 unknown/incomplete 返回 3，默认诊断退出行为保持兼容。
- BM-04：新增 `tools/review_evidence.py` 冻结/回读独立盲审板、裁图和标注等额外输入；判词绑定清单哈希。旧 pending 请求快照与历史判词不改写；同一证据上的独立判词可以并存，只有明确决定时才 supersede。
- BM-09/BM-10：补齐动态灯效与返修卡索引；解释 coverage 四字段，明确帧记录覆盖不等于判断正确、观察分拣完毕或用户签收。
- BM-14/BM-15：澄清 AS-16 的 8 px 是旧研究/人工 QA 建议而非 `as_validate.py` 硬门；说明 legacy validator 仅在提供视频绑定的批准 profile 时运行，无 profile 就跳过，不临时编造策略。
- 调研去重：复用已有 RFC 8493 BagIt、候选绑定帧哈希和 append-only review journal 指引；新增 W3C PROV、in-toto、Git 对象、OCI descriptor 的适用边界见 1.6.0 验证目录 research 报告。研究/哈希不能证明审核人已看图或判断正确。
- 验证：WSL Python 3.12 全量 **179 passed, 1 skipped**；Blender 4.5.16 合成接触场景通过默认兼容/严格 incomplete 退出码矩阵；`quick_validate.py` 通过。

## 1.5.2 — 2026-11-24（返修证据与派单）

- 派单器逐帧核对同镜头/类别的时序依据和 Q1 同一可见角色；显式报告审核覆盖帧数，防止“观察均已分拣”被误读成“全片审完”。同一观察不可同时派工和暂缓；保留旧记录里合法的多个暂缓理由。
- S03 钢琴师实片试修：标出 source 191 可见袖缘，头肩交叠仍未知；单变量 17° 上臂候选仅为探索。新的独立匿名静帧审核在 190–192 均无法区分 X/Y，不接受、不签 Q1；原速上下画面样例仅建立局部回看材料，未据此声称完整动作通过。此前被撤回的 34° 候选另有独立旧判词，两轮不合并。
- S01 灯影 A/B 盲审未能确认 source/render 接收面与控制面对应；结论是无胜者、不调入正式工程。不是灯影成功案例。

## 1.5.1 — 2026-11-24（实片返修前后对照）

- 审核 Agent 独立看原片与匿名 X/Y：预先锁定同帧和可见判据，判词先冻结再解盲。局部改善、退步、未知和正式全片签收分别记录。

## 1.5.0 — 2026-11-24（角色动作与光影返修）

- 逐人动作先修可见的姿势和轮廓，再查时序；被遮住的肢体、无法看到的接触和起势保留未知。固定机位的部件轮廓对照用于区分动作、遮挡、照明责任。
- 静态灯光按发光体、挡光体与接收面检查；动态明暗须有同一表面与独立对照，不能由全幅灰度反推灯能量。相机曝光、色温和灯功率旧先验不构成通用白模验收要求。
- 统筹可从冻结的旧审核记录生成返修单。纯色差不派工、证据不足先待查；同一持续问题跨帧合单，保留未知项与未分拣项。此工具不新增视觉门。

## 1.4.1 — 2026-11-23（候选证据的可移交性）

- 正式帧包收录并复核原始 `scene-state.json` 和 `shots.json` 字节；核对快照签名、时间线及规范化镜头区间后才发出可用于统筹的回执。隔离预览、历史图片和视觉审核记录均不被覆盖。
- 旧候选可以 `--evidence-dir` 指向独立保存的原始快照和镜头表，免重审；与旧回执不符的字节一律拒绝。仅有历史结论不再单独晋级正式交接。

## 1.4.0 — 2026-11-23（角色编辑、接触与逐人审核）

- 修复普通 MOTION 编辑时连带改变其他角色和道具插值的问题。计划生效前核对活动动作、控制骨与通道，共享 Action 按角色隔离。
- 正式审核采用候选绑定的 1.2 协议。Q1 按源片的每名角色、可见状态和事件记录，保留同帧多个结论。工单可跨帧，逐帧观察独立编号。历史清单仍可回读。
- 技术检查支持重复的接触窗口、运动表面参考系与场景起点映射。审核暂存、镜头派工和候选状态具有独立的证据与恢复入口。
- 新增实战/研究参考及对应工程验证。保留 M0、Q0、Q1 的原有视觉职责和用户逐镜签收。

## 1.3.1 — 2026-11-23（海上钢琴师 R1/R2 返修反馈）

- 增加审核前原生栅格/SAR、工具与解释器依赖检查；审核 `prepare` 可显式复用可信 M0 原片 PNG，逐帧核验并独立复制，默认路径和最终视觉职责不变。
- 增加同名几何特征、预留验证帧、接触窗、用户提前预览分支与版本失效的工作例及返修卡。来源分本机实测、制作实践、受控实验和厂商文档；不把实验阈值移植为本片验收标准。
- 修正 README 将旧 AS 路径误称为现行 Q0；不修改验收原件、既有渲染、历史测绘或审核状态。

## 1.3.0 — 2026-11-23（Markdown-first 测绘、双视觉门与 L3 本地优先）

- 将建模前测绘命名为 M0；默认交付关键帧测绘 Markdown、全解码帧索引 Markdown、帧资源目录与 manifest。明确逐帧覆盖、PTS/哈希绑定、分批打开图像以降低 inline-image relay 负载；保留旧 AS JSON/validator 为可选 legacy 路径。
- 将 Q0 定义为环境/相机/几何/资产/光线/阴影/可见性逐帧审核；将 Q1 定义为指定 L3 角色动作逐帧审核。二者由同一独立审核 Agent 分别执行；问题回传对应制作 Agent，局部复查后最终全帧复查。
- 新增 5% 场景量相对误差项目目标与预测继续状态；不要求绝对米制；隐藏/遮挡内容可有依据预测并披露。排除颜色、材质、纹理差异。
- 将旧技术 Q1–Q5 改称 T1–T5，避免与新 Q0/Q1 视觉门重名；`frame_audit.py` 只重命名范围说明，不扩大自动检查能力。
- 将 AI 全帧 review schema/validator 升为 1.1，新增 Q0/Q1 gate、within_tolerance、predicted_continue、needs_repair 状态；保留 v1.0 schema 供旧结果复核。工具验证覆盖/结构/证据身份及已记录相对误差的算术/阈值一致性，不判断视觉真值。
- 将 L3 Motion Adapter 标记并归档为非默认实验工具链；现行路径为指定 L3 上人工/半自动制作，本机 OpenVINO 观测仅作线索。历史 251 帧观测与 3 帧合成烘焙不等同于端到端真实 L3 动作验证。
- 新增 `tools/prepare_measurement_package.py`：按确认镜头表提取全部解码帧、绑定 PTS/哈希、生成两份 Markdown 骨架和逐帧 manifest；不做自动镜头/视觉测量。新增测绘/审核契约、模板和统筹/测绘/场景/角色/审核 Agent 提示词。未运行模型、未下载模型、未上传视频；全量工具包测试 117 passed，含小型合成帧/视频回归、schema 与文档校验；不代表 Blender/L3 真实动作端到端通过。

## 1.2.1 — 2026-11-21（测量失败规则固化）

- 根据 Ocean Piano v04/v05 实际证据新增测量失败台账，覆盖 fragment overlap/gauge、视觉算法边界、逐镜95%分母与 unknown、稀疏遮挡、实例身份、官方 validator 和 UI/Q0 状态分离。
- 新增只读 `tools/measurement_failure_ledger_selfcheck.py`，包含正反例并可核对历史快照；不更改 `as_validate.py`，不覆盖旧版证据。

## 1.2.0 — 2026-11-20（版本对齐发布）

- 将 Skill、Python 工具包和 MCP `serverInfo` 版本统一为 1.2.0。
- 本次为版本发布标记，不宣称新增 L3 端到端能力；既有未解决问题与验证边界见 `references/known-issues-and-research-20261120.md`。

## 1.1.2 — 2026-11-20（L3 数据契约修复与证据对齐）

- `validate_bone_map` 兼容 Rig inspector 实际输出的 `deform_bones` 字符串数组，同时兼容早期对象数组；非法元素显式阻断。新增两种格式的回归用例。
- 以非空真实落盘 Rig 报告（160 个 deform bone name）执行静态函数 smoke；本轮未运行 pytest、Blender 或模型。
- 将 `craft.md` 中 2.315 m/sole/缩放数据限定为 Blender 4.5.16 指定资产的历史例子；当前版本必须重新 inspect。
- 新增 `references/known-issues-and-research-20261120.md`，记录 WeKnora ZIP 去重/版本裁决、问题台账、证据等级、外部研究和未完成事项。

## 1.1.1 — 2026-11-19（L3 研究与验证整合）

- 整理五份交接、两处本机模型目录和真实/代理基准；区分 OpenVINO 逐帧观测、XPU 模块实验、CPU/Blender 几何与 L3 最终验收。明确 L3 身体和接触范围，不要求手指精修，原件/控件保留。
- 修复 Adapter 的源 PTS/time_base 对应，逐帧比较 ffprobe PTS 与 framehash；记录模型/帧/观测/映射哈希；旧观测应重提。审阅不以 1.8 m 先验改写骨架。
- 外部解算导入加强 Rig/映射、每帧身份、尺度与接触、控件和源帧血缘检查。`bake_ready` 仅供技术烘焙，VFR 未有整数帧对等映射时阻断；拒绝覆写源/旧产物。粗 3D 仍不会自动生成 L3 动作。
- 只读 A/B 实测本资产在 5.2.4 的上臂开关 `0=IK、1=FK`；纠正旧文档逆序，已知控件模式不符时拒烘；无须以“上臂链已坏”为默认前提。
- 技术烘焙不等于保存重载 QA、全帧一致性或用户签收。后续实验顺序及证据见 `references/l3-motion-research-20261119.md`。

## 1.1.0 — 2026-11-19（L3 Motion Adapter）

- 新增本机兼容的 `tools/l3_motion_adapter.py`：WSL编排 Windows OpenVINO，默认使用本机 YOLOv10m ONNX + ViTPose Wholebody ONNX；设备支持 CPU/GPU/NPU 探测与编译预检。
- 新增 L3 observations、bone map、motion run 三个 Schema；每个源解码帧必须有观测记录，2D-only明确标记为 candidate，不能伪造3D旋转。
- 新增 `blender_addon/whitebox_video/scripts/l3_motion_bake.py`：只接受已批准的L3语义骨骼映射，拒绝DEF/ORG/MCH，设置Action slot，逐帧烘焙并记录evaluated mesh最低Z。
- 明确本机当前没有已验证的GVHMR/SMPL-X推理模型；Open Model Zoo 3D模型只能在下载、解码器和质量测试完成后接入，不把“编译成功”称作3D动作完成。
- 4个新增adapter测试；全量测试结果以发布前最后一次运行记录为准。

## 1.0.1 — 2026-11-18（正式版审计修订）

### 本片测量与规则依据
- 新增 `asset-dimension-catalog.md`：按建筑/环境资产类别给出测量字段与有出处的地域先验入口；只有正式法规值可按适用地域成为硬标准，其余不编造通用尺寸。
- 新增 `rule-source-registry.json`：AS-01…AS-30 全部标记为研究建议并带文档位置/hash；登记项目原件哈希及33条spec-map候选条款，同时明确原件身份哈希不等于逐条条款映射；当前没有原件条款标记为verified，因此来源未完成的source-hard profile gate会被验证器阻断。
- `as_validate.py` 不再将医院走廊研究中的固定厚度、σ、面积误差、证据像素面积、可见比例或 8px 残差等当普适硬失败；保留 schema/索引/bounds/数学自洽检查。新增相对尺度状态，不能证明米制时可用 `relative_unit`。
- 项目 profile 现在必须传入、绑定输入视频 SHA-256，并为每个 gate 提供观测、比较符、阈值、单位、basis、方法、证据、来源与 warn/block 决策。研究建议只允许 warning；匹配本视频的批准硬门才阻断。

### 双模块全帧制作与一致性验收
- 新增 `production-frame-contract.md` / `production-frames.schema.json` / `production_frames_validate.py`：环境/镜头与 L3 角色各自必须有 0…N−1 每帧状态与 PNG 哈希；L3 每帧绑定获批 Rig/资产 SHA。缺帧、错序、改写证据、错 Rig 或未解决接触状态均阻断。
- AI 全帧审阅中任何 P0/P1/P2 差异或 unknown 均阻断一致性验收；严重度只决定修复排序。
- 允许曲线、关键帧、插值或许可动作迁移生成状态，但不允许省略任何帧的输出和核验。最终整合视频仍须逐帧对照源片；两个制作模块的全帧coverage与最终对照coverage分别报告。

### Scrapling 外部调研
- 使用 Scrapling 抓取 ADA/Access Board 和 GitHub 仓库/API/README/license 元数据；记录保存于 `references/research-evidence-20261118.json`，分析与许可/兼容限制见 `references/research-20261118.md`。
- 建筑尺寸采用法规/地域/类型条件先验，不从医院走廊样例外推；动作迁移只作为指定 L3 的候选生产方法，迁移结果仍须逐帧校正。
- 公开论坛搜索受限/无可靠返回的情况已披露，不将未读帖伪称经验结论。

### 验证
- 新增双模块全帧 manifest 正反向测试；全量 pytest **80 passed**；新增 profile源哈希/阈值来源/PAR校验、非走廊资产schema与双模块全帧PNG证据正反向测试。
- 该版本仅修订 Skill/数据门禁；未宣称新的最终白模样片已完成视觉验收。

## 1.0.0 — 2026-11-18（正式版）

### AI 全帧验收
- 新增 `references/ai-frame-review.md`：规定 AI 必须检查全部解码帧、七类逐帧结果、P0 硬阻断、unknown 阻断AI视觉通过并转人工核查、P1/P2报告发现但不自动P0阻断与 `visual_pass` 用户专属边界。
- 新增 `schemas/ai-frame-reviews.schema.json`：结构化 reviewer、帧索引、镜头、类别、严重度和图像证据契约。
- 新增 `tools/frame_review.py prepare`：回核源/渲染的完整解码帧数、FPS、时间轴；分别按解码序号提取源帧和白模帧，保留原生光栅，不缩放/补边，几何或SAR不一致即阻断；逐帧记录原始解码面板及合成图SHA-256。
- 新增 `tools/frame_review.py validate`：校验 review schema、coverage=100%、帧号/shot/证据哈希、类别状态与 issues 一致、源/白模帧与 comparison PNG 未被改写，且上下panel逐像素对应原始解码面板；只证明审阅记录完整，不证明 AI 视觉判断为真。
- 明确禁止用 contact sheet、代表帧或抽帧冒充逐帧审阅。AI 逐帧完成后仍需用户逐镜最终签收。

### 数据与版本正式化
- 资产 Schema 移除固定媒体参数、固定数量上限以及 40,000 帧记录硬上限。
- 新增 `schemas/as-profile.schema.json` 与 `tests/fixtures/as/as-profile.example.json`。数量/资源门只在项目明确传入 `--profile` 时启用；没有 profile 不虚构通用资产数。
- `as_validate.py` 从源视频校验 W/H/FPS/N；动态 K/镜头范围并验证资产/锚/逐帧记录关系。安装依赖已纳入 pyproject。
- bump skill、MCP server、Python package 为 1.0.0；AS 数据 schema 与 AI review protocol 各自保留独立 schema/protocol 版本。

### 正式版限制（透明声明）
- `frame_review.py` 不调用视觉模型：执行逐图判断的是具备图像能力的 AI reviewer；工具确保输入配对、覆盖与报告契约。
- Q1 场景/相机残差、Q2 姿态/动作数值拟合、Q4 ROI/光源因果及 Q3 脚掌/掌面真实几何仍需要人工、专用求解器或 Blender 网格检查；AI 视频比较不能补出隐藏真值。
- 完整coverage ≠ 完全准确；像素相似度、抽样或AI“无异常”不能代用户签收。

### 验证
- pytest **67 passed**（含全帧准备/元数据/时间轴/原生光栅/证据篡改/coverage/P0与unknown阻断测试）。
- 实际视觉模型尚未对新的最终白模候选执行审阅；1.0.0发布的是协议、工具和门禁，不能表述为已完成某片的AI视觉验收。

## 0.8.1 — 2026-11-18

本地有效性审计：以 251 帧诊断报告为回归依据，并对 0.8.0 的资产测绘链路做通用视频审查。

### 修复
- 移除 Schema 对 3438×1440、251 帧、4 镜和 S1–S4 的硬编码；校验器要求传入源视频，用 `ffprobe -count_frames` 核对实际宽高、FPS 和解码帧数。
- 镜头表按项目 ID 动态定义；校验镜头数、ID 唯一、范围连续覆盖 0…N−1；资产证据帧、帧记录必须引用已声明且范围匹配的镜头。
- 锚点、省略记录、bbox、消失点使用项目元数据范围校验；输入结构错误不再继续访问缺失字段，非法 JSON/NaN/缺少 ffprobe 明确报错。
- 补 300 帧/6 镜/不同分辨率的正向测试，以及错误镜头、帧外引用、范围断档、元数据与源视频不符、非法 JSON 的负向测试。
- 修正文档文件清单：明确 CSV、清单哈希、分割/跟踪流水线和 AC-01…AC-10 QA runner 尚未随插件提供；这些不是已实现的自动门。

### 审计结论
- 0.8.0 的核心 Q0“先测后建”方向成立，但交付的 Schema/契约仍残留示例媒体常数；修后可针对多种 N/W/H/K 校验。
- 对 251 帧诊断的结构/物理问题，本地有相应规则和框架；这不等于那些画面/动作/暗部缺陷已修复。Q1/Q2/Q4 仍靠人工/外部测量，frame_audit 只覆盖 Q3 代理与 Q5 切镜。
- 未重制视频/Blender 工程，未把技术通过解释成视觉签收。

## 0.8.0 — 2026-11-18

第七轮：先测后建。Q0资产测绘门、AS数据契约、测量方法与基础JSON校验器。详见后续0.8.1/1.0.0审计与修复记录。

## 0.7.1 — 2026-11-18

修正 0.7.0 的 6 处缺陷：L3 身高改为逐资产版本实测；区分 Q1–Q5 人工/自动边界；改为逐顶点碰撞、接触窗口最大偏离和切镜声明；补缺少墙/骨骼配置错误；修复变更记录排版。

## 0.7.0 — 2026-11-18

根据 Mobius 251 帧失败诊断加入 Q1–Q5 技术验收框架、残差分类、接触/碰撞脚本与固定案例。报告所列画面/动作/光影问题并未因此自动修复；诊断案例数据仅用于回归。

## 0.6.0 — 2026-11-18

新增场景匹配方法：HFOV、残差与几何一致性、横向尺度锚、世界锁定平面与投影限制。

## 0.5.0 — 2026-11-18

新增运镜、动作调度、灯光动机、美术摄影与构图研究参考；所有经验阈值保留来源等级及适用边界。
