## 2.8.0 — 2026-12-15（WeKnora API Key 与 3060 复测候选）

- 新增基于环境变量的 HTTPS 客户端、逐视频自动建库、按项目命名的标签和绑定清单的写入回执。旧 host 配置和单帧入口保留。
- 新增主机只读向量导出和图像处理验证。客户端按分页快照组装全量缓存，按原算法选帧、回写并回读自定义字段。
- 3060 提供四步 Windows 合成测试，保留现有模型与插件。主机安装文件在 Git 仓库 `scripts/weknora`。实机结论等候 3060 回传。

## 2.7.0 — 2026-12-15（流式场景归档、紧凑审核证据与可复核生产门）

- 保留 bm-scene-state/1.0 JSON 默认协议及确定性签名；新增 BMSTATE/1，逐帧分块压缩/校验、独占写锁、身份检查、磁盘预算、原子完成及损坏尾块续写。打包审核绑定源 Blend、相关工具、链接库与外部图片，并分别摘要逐帧动态曝光。
- Q0/Q1 正式准备与回执共用 legacy JSON/BMSTATE 读取接口。审核工作区检查点验证以后才生成；已冻结审核图与测绘帧使用文件系统克隆或独立复制，不共享可写文件身份。旧版 `bm-ai-frame-review/1.2` 路径和既有三目录审核包保持兼容。
- 新增 opt-in `--compact-frames`：每帧只生成单份上下对照 PNG；持久帧日志绑定媒体/候选/场景/镜头映射，逐帧原子提交并能验证续做；validate 再解码两段视频检查尺寸、数量、原生 RGB、顺序及面板像素。历史证据不自动删，紧凑包只改变未来新包。
- 按四个原生 RGB 栅格的近无压缩容量估算全套帧包，预留空间余量；不够空间或超用户硬预算时中止。D0 不使用复用帧缓存，仍须两次独立渲染。
- 新增只读文件身份/分镜/评分/碰撞回执核验、盲映射与实际图像哈希核对、PNG 内存匿名化、闭合网格点内测试及显式依赖的增量渲染缓存 API。
- 修订摄像机输入状态测试，核对“结构有效，不代表解算通过”的契约，并让 Python/MCP 工具包版本与独立 Skill 版本声明清楚分离。修复仓库全量测试收集对同名 `common.py` 的导入冲突。
- **兼容与边界**：旧签名和审核协议读取不变；压缩归档是 opt-in。存量帧图/审核/生产证据不清理。自动化仅验证字节、时序、结构和被声明的测量范围；不产生 Q0/Q1 或用户视觉签收。

## 2.6.2 — 2026-12-10（FV-03：帧描述路由与单帧复测）

- 把模拟帧描述 / 主机真实图像 embedding 的区别加入步骤 1.5、3060 自适配提示词和启动页；随 Skill ZIP 发布单帧客户端及只读续查。旧 Git 路径保持可用。
- 上传前拒绝未知占位端点、仍开启的 Wiki / 自动打标；每次上传显式关闭 OCR、摘要、图谱、问题生成。主机通用标签服务遇到无标记或相互冲突的标记拒答，不再返回通用假标签。
- 远端回执额外核对 WeKnora 持久化的文档处理参数、本次完成的图像处理轨迹、精确帧标签和未派发富化任务。真实 VLM 产出 2048 维图像向量也不能冒充通过。此版本不改项目权限、不覆盖原帧、不代表 3060 实机或整片已通过。

## 2.6.1 — 2026-12-10（可直接拉取的 ComfyUI 节点）

- 将制作机 whitebox3d 0.3.0 的 20 节点及所调项目内辅助脚本纳入分发，便携版为 0.3.1。去掉主机绝对路径和素材默认值，随包提供合成 prefab 示例，不捆绑二进制、素材或权重。
- Cycles 不再强制 Intel oneAPI：默认按 Blender 枚举选择后端，显式指定 CUDA/OptiX 时无设备即报错。渲染已有 .blend 时保留其相机与光照；生成的 .blend 不写入来源证据。
- Windows 仅建立指向检出的目录联接；拒绝覆盖旧插件。增加本地注册检查和可复现的灯光工作流，区分制作节点与独立的 `bm3060` 诊断节点。未据此认定 RTX 3060、L3、Q0/Q1 或最终画面通过。

# Changelog

## 2.6.0 — 2026-12-09

- 固化近期用户决策快照：白模简化需保几何、摆位/朝向及原片受光/阴影；预测和增强图边界；拆件/可动部件计数；3060/主机/用户职责；交付和商业训练边界。
- 将尺寸、形状比例与相对间距的可比较逐项误差明确为 `≤5%`，包含 `5.00%`；浮点比较仅容忍机器舍入噪声，禁止用宽松的 1e-6 百分点容差。
- 新增 WeKnora HTTPS 域名 API 工具，支持显式 KB-scoped check/search/list/read/upload；限制远端 HTTPS，拒绝重定向，read 校验文档归属库。令牌只读本机安全文件，拒绝入库/Git。
- 新增 Windows RTX 3060 自动检测入口和端侧自适配提示词，分离 `worker_mode` 与经用户明确授权的 `production_host_mode`，覆盖环境盘点、ComfyUI、本地 Qwen、全流程/Q0、L3、复开、交付和停止条件。
- 新增误差边界和 WeKnora 域名安全单元测试。
- **证据边界**：开放词汇 / SAM、模糊增强仍为隔离实验；未声称未知视频泛化、5% 实片通过、Q0/Q1、3060 真机动作、指定 L3 端到端或用户视觉签收。服务器 API 通过域名登录/库身份实测；远端只读/上传客户端仍按命令标明实际能力，不把它扩成远端本机 embedding/数据库能力。

# bm-skills 变更记录

## 2.5.3 — 2026-12-08（视频测绘查漏）

- 基于正式 2.5.1 独立加入只读原片 YOLO 全帧入口和本地 Comfy 三节点图；区域冲突不拆成多件资产；原帧复核后只导出选帧草稿。分开帧包导出、库内初选、是否有测绘正文。
- 包含可读性增强登记，不分发模型权重、不启用其他调研模型；不安装或放行 2.5.2 R3 渲染候选，不变更 Q0/Q1。

## 2.5.1 — 2026-12-07（3060 动作观测任务包）

- 定义主机 / 3060 / 独立审核三方职责，默认 ComfyUI 离线任务包，禁止把估测二维点或技术回包当作 3D 动作、Q1 或发布签收。
- 新增 `tools/rtx3060/`、包内中文入门、两个图的 UI/API 形式和只读入站核验；技术短片与其源时刻随独立测试 ZIP，不灌入每套全局技能。

## 2.5.0 — 2026-12-05（测绘清单驱动的隔离预演）

- 把建模前编单设为必经步骤，收录 Blender 预演入口、验证器及构建器；区分全帧核对、源片 5%、Q0/Q1、真实动作和签收。
- 新增跨片回归及负例，规定同库 JSON 回读、硬切半帧核对和上下分屏/音轨检查。未更改冻结生产节点或放行历史候选。

- M0 测绘新增决策 §3.12：资产按关键帧测绘，运镜参数按同镜全帧核对。质量优先：本地工具逐帧跟踪固定背景，Agent 看原帧复核关键变化和低可信区间。镜头记录区分工具覆盖、Agent 实看、未核与不可判区间；不改变历史测绘结果，也不表示现有工具已验证运镜。
- M0 光线测绘新增 §6.12：关键帧记录空间光影，同镜全帧跟踪接收面、复核时间变化。仅改规定；已有关键帧亮度读数不是全帧灯光时序证据。
- M0 数据归属新增 §5.15：全帧与关键帧同库维护，全片资产索引从帧级 JSON 自动汇总；不新增资产参数库。本次只修改规范，不迁移历史数据。
- M0 新增 §2.15：非人物动态资产关键帧记状态，全帧核对影响布局与遮挡的事件；不提前进行人物动捕。仅更新规定，历史资料未自动复核。

## 2.4.1 — 2026-12-03（入库静默丢向量修复；相机解算统一 COLMAP）

- **`tools/wb_kb_ingest.py` 修复"completed 但没有图像向量"**：WeKnora 的 `multimodal` 任务首次失败即归档、不重试，收尾时仍把文档标 `completed`，图像向量被静默丢掉（5 片 1512 帧里 6 帧，≈0.4%；根因是容器访问 `host.docker.internal` 偶发超时）。现在计划阶段除 SHA + 占位名外，还核对**是否有 2048 维 `image_vector`** 和**镜头号是否一致**；不满足判 `repair`（先删残缺文档、等进入 deleting、再重传）；验收后对仍缺向量的独立帧**自动重试最多 2 轮**，记录写进报告 `auto_retry`。WeKnora 自身配置（重试次数、占位服务地址）未改，待用户决定。
- **相机解算统一用 COLMAP**（`references/decision-register.md` §12.6/12.7/12.7a/12.7b/12.A，§3.6 同步；用户决定 2026-12-03）：有视差镜头 `global_mapper` + `SIMPLE_PINHOLE`、隔 1 帧取 1 帧、实片先缩到宽 1920；**纯旋转镜头**用 COLMAP 同一份特征和两视图单应做确定性旋转求解，不进 `global_mapper`（后者在纯旋转上不可复现）；分流用"旋转拟合代价 + 焦距锐度"，灰区两法都跑交 Agent；静止/纯平移镜头焦距标 `unknown` + 区间，外部给定后固定。**废止**：Blender Tripod 作为纯旋转镜头的现行工具；MapAnything 弃用、不作初值；增量 `mapper` 不作默认。
- **依据**：A 组合成真值 13 段（Blender 5.2.4，2.35:1 HFOV 21/31/60° × 横移/摇/推 + 16:9 + 纯横移对照）——COLMAP 有视差焦距误差 0.01–0.76%、旋转 ≤0.014°、轨迹 ≤0.06%；旋转求解纯摇焦距误差 ≤0.08%、旋转 ≤0.02°；MapAnything 焦距误差 140–300%。**阈值只有合成数据依据，实片未校准**（B/C 组按用户决定取消）。
- **实测（关键帧两步式）**：5 片新视频全部跑通"演练提交 → 正式写库 → 缓存核对 → 备份 → `--add-keyframes` → 校验 → 查询"，关键帧 adam 20 / baishe 24 / bawang 31 / mobius 25 / tar10 13，全部 PNG 与全帧 JPEG 逐字节一致。
- **已知问题（未修，见 `D:\3D-test\out-comfy\kb_ingest\问题清单-拆帧第一步多视频实测-20261203.md` #13–#37）**：`--verify-deep` 在测绘前必然 FAIL（#20）；提交工具强制首尾帧、不允许闪白/黑场替换（#30）；候选多时联系表缩得看不清（#31）；`pipeline_lock.py` 不在 skill 包里（#34）、锁已漂移待重生成（#35）；纯旋转求解尚在 tmp、待转正式工具 `wb_rotonly_solve.py`。

## 2.4.0 — 2026-12-03（拆帧第一步：全帧向量入库 → 关键帧选取；测绘工具链锁定）

> **版本说明**：同日另有一份 2.3.0（ComfyUI 候选执行通道，见下一节，曾单独装在一处安装目录）。两者内容不同，用户 2026-12-03 裁定本工作定为 **2.4.0**；2.4.0 包含 2.3.0 的全部内容，三处安装统一到 2.4.0。

- **测绘工具链锁定**（`references/decision-register.md` §12，用户确认 2026-12-03）：每项测量只认一个工具/模型（SAM 3.1、MoGe-2、`scene_constraints`、COLMAP 4.2.1、`light_probe`、SDPose），备选模型不进锁、不并跑取平均。
- **ComfyUI 通道更正**（`SKILL.md` §7.5、`references/comfyui-pipeline.md`）：节点包真实路径与节点数（18）；`WBKeyframes` 被拆帧第一步取代，不进生产。
- **文档测试**：修掉 2.2.1 起就失败的 4 项（`ai-geometry-research` 链接日期、该文件未被 SKILL 引用、`knowledge-governance.md` 旧数值缺更正语境、对比片旧排列措辞），`test_skill_docs.py` 内容类 24 项通过。

**动因**：用户明示（2026-12-02）——关键帧数量随视频长度变化、不能预先固定，应在全帧入库后由 Agent 结合向量选出；全帧只要向量 + 索引，关键帧才写描述；向量写进缓存，尽量减少 Agent 的图片识别与读取。本机实测基于《白膜-海上钢琴师-ET尹希乐-11》（3840×1632，230 帧，切点 110/190）。

- **新增 `references/frame-vector-keyframe.md`**（现行默认，FV-01…FV-14）：固定 9 步顺序；一视频一库（库名 = 视频名，Qwen3-VL-Embedding-2B int8，2048 维）；全帧上传原图、描述固定为占位名 `<前缀>NNN`（本地 `whitebox-label-stub` 回显，0 token）；检索只用 `image_vector`；本地向量必须带同一 `image_prompt`；关键帧由 Agent 判定、每镜含首尾、>8 帧写理由 + `transition_frames`；`custom_metadata` 只写标量；测量只用关键帧原生 PNG；后续 Agent 先查向量缓存。
- **新增工具**（`tools/`）：`wb_env.py`（本机环境与视频配置，未知键拒绝，令牌只记文件路径）、`wb_label_stub.py`、`wb_kb_ingest.py`（全帧入库，验收四项）、`wb_vec_cache.py`（`build/verify/refresh-index/info`）、`wb_vec_query.py`（以文搜帧、以帧搜帧、按镜头/只关键帧过滤、`--json`）、`wb_keyframe_candidates.py`（优先读缓存，附切点复核）、`wb_keyframe_commit.py`（回写后自动刷新缓存索引）；模板 `templates/wb-env.example.json`、`templates/wb-video.example.json`。
- **`prepare_measurement_package.py` 两种新模式**：`--keyframes none`（只建全帧点集，`keyframe_status=pending_selection`，`--verify` 只给 WARN）；`--add-keyframes <清单>`（只填 `none` 包；先校验全帧哈希与源片 SHA、survey/index 未被编辑；只解码选定帧并逐帧证明与全帧 JPEG 同帧；写后全量校验，失败回滚；`issues.md` 不改写）。旧一步式用法不变，`--verify/--verify-hashes/--verify-deep` 照常通过。
- **契约调整**：`frame-package.md` 新增 §1.1 正式例外（知识库全帧检索副本、本地向量缓存、选帧联系表）与 §4.1 两步式；"每镜 3–8 帧"改为按覆盖与几何信息增益定。`decision-register.md` §5 新增 5.10–5.14。`SKILL.md` §0 第 5 条、步骤 1.5、红线 13、§8 同步。
- **实测基线**：全帧入库 ≈1.8 s/帧（230 帧 400 s，几乎全是图像向量计算）；入库验收 230/230、stub `unlabeled=0`、首中尾直调 cos 1.0；向量缓存 230×2048 建库 2 s、1.9 MB，`verify` 全量最小 cos 1.000000；查询 3 个文本 0.5 s；向量切点复核 Top-2 = 109→110（0.391）、189→190（0.212），与 SIFT 一致；关键帧 22 帧（S01 镜内最远帧距离 0.182 / S02 0.060 / S03 0.082）；两步式建包 40 s / 239 MB，补导 22 帧 4 s、22/22 重编码逐字节一致，与旧包重叠的 6 帧 PNG 字节相同。
- **未改动**：两点集契约、5% 口径、Q0/Q1 由审核 Agent 判、`visual_pass` 只能由用户确认、L3 唯一来源。向量分数只用于排序和分流，不作测量依据。

## 2.3.0 — 2026-12-02（ComfyUI 候选执行通道 + 不能接入清单）

**动因**：本机把白模流程主干搬进 ComfyUI（`custom_nodes\whitebox3d`，17 个「3D白膜节点」），需要把这条通道写进 skill，明确"能跑什么/不能跑什么/证据与复现要求"，同时防止有人把节点成功当验收通过。

**新增**：
- `references/comfyui-pipeline.md`：候选通道说明（边界、17 节点清单、启用命令、锁版本与证据要求、已知坑）。
- `SKILL.md` §7.5「ComfyUI 执行通道（候选，2.3 提案）」与 §8 参考文件条目。
- 配套盘点与边界清单（工作区文档）：`bm-skills迁移盘点-ComfyUI-20261202.md`、`不能接入ComfyUI的模块清单-20261202.md`。

**不改变**：任何验收原件、红线 1–15、Q0/Q1 职责、`visual_pass` 归属。节点输出一律视为机检证据（红线 8/15）。

**实测**：整链 25 节点 104.7 s；相机+校验 9 节点 10.1 s；关键帧 230→14；COLMAP(CPU) 28 帧→16 registered / 647 points / 1.087 px。

**已知坑**：`OUTPUT_NODE=True`（否则静默不执行）；字符串传路径不建序（需 IMAGE 依赖边）；`light_probe` compare 用 exit 1 表示判定不通过；Blender 5.x slotted action 无 `action.fcurves`。

## 2.2.1 — 2026-11-30（七项裁决结案 + 知识库分段有效标志）

**动因**：2.2.0 把约 90 条议题收敛成"唯一现行答案"，但仍留下 7 项需要人判断的未决项；同时知识库（WeKnora，64 库 / 1236 文档 / 63294 分段）里旧代内容与现行并存，仅靠"删"无法兼顾审计。

- **7 项裁决全部结案**（`references/decision-register.md` §10，逐项含裁决与理由）：D-1 尺度参照**升为硬性前置**（1 m 网格 + 非人形标尺 + 必录 `camera_height_m`）；D-2 `previz-rules`/`grammar-rules` **不并入、判 C 类历史封存**（已逐词核查：夜戏/黑场/面部/动机光/曝光在 2.2.0 中均有覆盖；"多段镜头""白模光照"由 multicam-edit/lighting 承载；两者是自带"冲突/未取到/抓取清单"的调研原料）；D-3 Adapter **保持归档不移动**（`archive/l3-motion-adapter/` 已有 README + adapter-reference）；D-4 **不改历史 README**，以冻结盲审判词为准、勘误写进登记册 §4.14；D-5 四色**不升格**（G1/G3 仍 `blocked_until_exact_locator`，升格等于伪造条款出处），操作层按四色执行；D-6 `craft.md` 的 2.315 m **保留**（该段已明写"不得作为当前默认值"，删掉会失去追溯链）；D-7 多机位子目录由"合法例外"升为**正式例外**（须在报告登记子目录与体积）。
- **知识库分段级有效标志**（`references/knowledge-governance.md` §7 新增）：`chunks` 增加 `validity ∈ {active, snapshot}`；快照必须同时满足三件事——`validity='snapshot'`、`is_enabled=false`、`metadata.validity_reason/source_version/superseded_by`，并把所属 `knowledges.enable_status` 置 `disabled`。明确三者边界：**`enable_status` 是唯一能确定影响检索的一层**；`validity` 保证可审计；`is_enabled` 是否被检索尊重**未验证前不得假设**。
- 新增巡检 SQL 三条（现役/快照分布、disabled 文档却有 active 分段、同标题多代并存），第三项出现 `active_versions > 1` 判"存在多方案并存"，发版前必须处理。

## 2.2.0 — 2026-11-30（反哺回路、D0 确定性门、接触代理、AI 几何通道）

> 2.1.0 为**未发布草稿**（同日），其内容（决策登记册、知识库治理、7 处缺陷修复）全部并入本版，不单独发行。


**动因**：反哺机制在 2.0.2 已有骨架（`measurement-failure-ledger-20261121.md` 的六段式 + `rule-source-registry.json` 的 30 条 + `selfcheck.py` 正反例），但存在三个空洞：① 台账按项目写，同一症状在第二个项目复发时无任何信号；② 30 条规则与 8 条失败互不连通，也无"规则是否仍有效"的状态；③ 六段式模板只在测绘域用过，场景/相机/动作/光影四个域没有同强度格式。同时，下一阶段要支持"文字/图片 → 白模几何"，而该类产物的两个固有属性（**没有真实尺度**、**不能保证同 seed 同输出**）在现有流程里没有任何位置被记录。

**本版新增的全部是候选规则**（`authoritative_status = candidate_pending_user_approval`，`project_activation = requires_user_approval`），不覆盖任何验收原件。未获批准前，违反它们不构成红线。

- **反哺回路统一**：新增 `references/failure-record.md`（六段 + `domain`/`signature_key`/`linked_rules`/`status`/`recurrence`）、`templates/failure-record.md`（填空模板）、`references/signature-index.json`（用现有 8 条台账记录建立初始索引，条目 `link_status` 全为 `unlinked`，不推测规则映射）。明确三件事：`signature_key` 必须稳定且不复用；索引只做指针不复制证据；**代理不得自行把 `candidate` 升为 `project_acceptance_rule`**（FR-13）。
- **规则生命周期**：registry 升到 `1.1.0`，追加 17 条候选规则（`D-01…D-03`、`CP-01…CP-02`、`AG-01…AG-12`），各带 `source.file` + `locator` + `sha256`；新增 `status`（active/dormant/retired）与退役判据（FR-07/FR-08/FR-09）。既有 30 条**未改写**，`lifecycle_note` 说明其有效性仍以 `authoritative_status` 与 `project_activation` 为准。
- **D0 确定性门**：新增 `references/determinism-gate.md` + `tools/render_determinism_check.py` + `SKILL.md` 步骤 5.4。只查三类帧（每镜首/尾/事件帧），`--max-diff` 默认 0，放宽须 `--allow-relaxed` 且上限 1。**D0 通过只证明可复现，不证明正确**（D0-07，对应红线 8）。
- **接触代理与 lift 双通道**：新增 `references/contact-proxy-and-lift.md` + `SKILL.md` 步骤 4 挂钩。把红线 7 的"支撑脚滑移"钉到 13 个固定 `WB_CONTACT_*` 标记上，`root_xz` 与 `lift` 拆成两条通道，给出接地/滑移/腾空三条可机检断言。**不新增任何容差**，仍用 `contact-and-time-evidence.md` 与逐镜 `2σ`。
- **AI 几何生产**：新增 `references/ai-geometry-production.md`（AG-01…AG-12）+ 背景 `references/ai-geometry-research-20261201.md` + `SKILL.md` 步骤 2.5 与开工检查第 9 条。核心四件：比例归一（记 `scale_source`）、溯源（`whitebox_source` 两处一致）、许可闸（先填许可卡）、冻结（不能保证确定性就只生成一次）。角色仍只能来自 L3。
- **红线新增两条**：14（AI 几何缺溯源/`relative_only` 写进米制/许可证 `deny` 仍用）、15（用"可复现"冒充"正确"，或差异不归因直接重渲覆盖）。
**知识整合（同日第二轮）**：起因是"同一个问题在不同材料里有不同方案"。全量盘点后确认知识分布在四处：skill 仓库（references 41 篇 md + 3 json）、WeKnora「3D白模与预演制作经验库」（**54 篇，混着 0.7.0 / 0.8.x / 2.0.x 三代**）、各轮验证目录、实拍项目目录；其中知识库标题为 `SKILL.md` 的那篇实际是 **0.7.0**，而 10 篇"无版本前缀"的同名文档内容等于 **0.8.0**。

- **新增 `references/decision-register.md`**：11 节、约 90 条议题，每条给"现行唯一答案 / 依据 / 废止项"。含 §0 权威层级（原件 > 用户明示 > 本机实测 > CHANGELOG > 内部调研 > 外部二手 > 推断）、§7 编号消歧（`A12/A16/A17/AS-03` 多义、`5%` 六义、`95%` 两义、`2 cm` 三义、`null` vs `"unknown"`、四套帧字段名）、§8 既存缺陷表、§10 未决 7 项、§11 废止速查。
- **新增 `references/knowledge-governance.md`**：文档四级分类（现行/已取代/过程记录/手工笔记）、必须删除的 19 篇 `bm-skills 0.8.1 / …`、必须整篇替换的 10 篇、**先删后传**（`docs_upload.mjs` 只会新增）、上传后 SHA 回读四项巡检。
- **修掉 7 处既存缺陷**（缺陷非新规则，直接修）：`frame_audit.py --contact-tol` 去掉默认 0.02（缺容差改判 `unknown` 并阻断，否则默认运行即撞红线 12）；`camera_plan_check.py` 的 `pass_with_unknowns` 改名 `structurally_valid_with_unknowns`（原名含 pass 且 exit 0，会被读成门通过）；`pitfalls.md` #64/#65 的 `Q4/Q3` 回改为 `T4/T3`；红线 7 的"三者"改为"四者（5 mm/CV 5%/循环 ±5%/2σ）"；`spec_frame_number` 是幽灵字段（schema 里不存在）改为 `frame_number1`；`SKILL §2` 的"纯灰白模"加限定（只约束环境与打光，角色按色板四色 `#D63E3E` 等）；恢复 0.8.x 被误删的"先立尺度参照"，但**改用非人形几何**（"1.8 m 灰人形占位"触红线 1 且身高不符），并强制记录 `camera_height_m`。
- **开工检查新增第 0 条**："先查决策台账"，并声明裸引用 `A12/A16/AS-03/Q3/Q5` 视为无效。

- **未改动**：Q0/Q1 视觉签收责任、L3 唯一来源、5% 是项目目标而非米制保证、存储纪律、老台账与其历史副本（保持字节不变，FR-14）。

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
