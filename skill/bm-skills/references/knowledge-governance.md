# 知识库治理：让检索面只有一个现行答案

> 2.8.0 自动建库和视频帧回执见 [WeKnora API 接入](weknora-api.md)。下文管理经验文档的替换纪律不适用于自动创建的视频库。API 帧流程保留冲突记录，禁止自动清理和重发。

**为什么需要这一篇**：白模知识现在同时存在于四处——skill 仓库、WeKnora 知识库、各轮验证目录、实拍项目目录。检索面（知识库）里**混着三代口径**，同一个文件名可能返回 0.8.0 的内容。这比没有知识更危险：它会让新 Agent 诚实地执行一个已被废止的方案。

**本文的定位**：规定"哪份文档算数、哪份该删、上传怎么防漂移"。它不新增白膜制作规则；制作规则的唯一现行版本见 `references/decision-register.md`。

**状态**：候选流程（`basis: internal_process_proposal`），需一次实做后由用户批准。

---

## 1. 现状诊断（2026-11-30 全量盘点）

WeKnora「3D白模与预演制作经验库」`cc59c799-a707-4494-b265-a0296b7ec2d5`：

| 指标 | 实测 |
|---|---|
| 文档总数 | **54** |
| 与本地 2.0.2 逐字节相同的 | 6（`art-direction / blender-headless / camera-movement / multicam-edit / shot-grammar` 及其 0.8.1 副本） |
| 与本地 0.8.0 逐字节相同的 | 约 14 |
| **只存在于 KB、磁盘上无对应现行版** | 约 20（含 9 篇 authored 摘要 + 4 篇 manual + 运行记录） |
| `summary_status=failed` | 6（`SKILL.md`、霸主复盘、灯光标定、两点集、几何标定、迁移指南） |

**核心问题：三代同库并列**

| 代 | 证据 | 数量 |
|---|---|---|
| **0.7.0 代** | KB 里标题为 `SKILL.md` 的文档，正文第 10 行写 `> 版本 **0.7.0**` | 1（总纲！） |
| **0.8.0 / 0.8.1 代** | 标题前缀 `bm-skills 0.8.1 / …` 共 19 篇；另有**无版本前缀但内容等于 0.8.0** 的 `craft.md`(15516 字符)、`character-l3.md`(9133)、`lighting.md`(7443)、`scene-match.md`(10189)、`staging-action.md`(5134)、`spec-map.md`(2652)、`pitfalls.md`(8345)、`frame-audit.md`(5978)、`pipeline.md`(4380)、`delivery-checklist.md`(2439) | 19 + 10 |
| **2.0.x 代** | 只有 6 篇与 2.0.2 逐字节相同；其余"看起来同名"的现行版**根本不在库里** | 6 |

**后果举例（都是真实会发生的）**：

- 检索 `craft` → 命中 `craft.md`（0.8.0，15516 字符），而现行 2.0.2 的 `craft.md` 是 27160 字符。丢掉的正是后来新增的 §1.4 L3 实测、§2.8 反求硬门槛、§3.6 打键硬规矩。
- 检索 `SKILL` → 命中 `SKILL.md` = **0.7.0**，它把"Q1–Q5 技术门""Q0 = 资产测绘""门高 2.00 m 解米制"当现行；而现行体系是 `M0 + Q0/Q1 视觉 + T1–T5 技术`。
- 检索"焦距" → 同时命中 `视频到白模几何标定.md`（写"拒绝估计、写 null"）与 0.8.x 的 `scene-match.md`（写"用 VP 求焦距"），**两个相反结论同屏出现**。

---

## 2. 文档分级与处置

**KG-01**：知识库里的每一篇必须能归入下列四类之一，并有明确处置。

| 类 | 判据 | 处置 |
|---|---|---|
| **A 现行（canonical）** | 与 skill 仓库**逐字节相同**的同名 references，或经审计的 authored 摘要 | 保留；每次 skill 发版后重传并回读比对 |
| **B 已被取代（superseded）** | 同名但内容属于旧版本（含全部 `bm-skills 0.8.1 / …`） | **删除**。不允许"留着当历史"——检索不看标题前缀 |
| **C 过程记录（record）** | 某个项目的复盘、台账、审计、清洗报告；本身不是规则 | 保留，但标题必须加 `【历史记录·非现行规则】` 前缀，且正文首行写"本文不构成现行规则，现行见 decision-register" |
| **D 手工笔记（manual）** | 通过 UI 粘贴、磁盘无原件、无法版本化 | **不允许再新增**；存量转为文件后按 A/C 处理 |

**KG-02**：`bm-skills 0.8.1 / …` 这 19 篇（含 `251帧诊断有效性审计.md`）**立即删除**。它们的全部价值已被 2.0.2 的 references 与 `measurement-failure-ledger-20261121.md` 吸收；唯一没有吸收的是 `251帧诊断`，而它的结论已在 `frame-audit.md` 的 8 组回归里。

**KG-03**：无版本前缀但内容等于 0.8.0 的 10 篇，按现行 2.0.2 原文**整篇替换**（不是追加）。替换清单与来源见 §3。

**KG-04**：`SKILL.md`（0.7.0）整篇替换为 2.2.0 的 `SKILL.md`。**这是全库最优先的一条**——总纲错了，其他都是下游。

**KG-05**：过程记录类（`白模经验第三轮-清洗与反哺`、`调研结果×项目基准对照`、`调研语料索引`、`数据清洗报告-20261118`、`skills-KB对齐审计-20261117`、`反哺清单`、`本地实测-问题与修复`、`previz-rules`、`grammar-rules`、`Ocean Piano 台账`、`海上钢琴师 ×2`、`白模返修实践`、`霸主复盘`）**不删除**，但必须加前缀并在正文首行声明非现行。

> 特别说明 `previz-rules.md` 与 `grammar-rules.md`：这两篇在 2.0.2 的 references 里**没有对应文件**，属于早期待合并的独立规则集。它们的内容要么已被 `shot-grammar.md` / `camera-movement.md` 覆盖，要么是未采纳的调研。**处置：标 C 类封存，逐条比对后再决定是否并入**——不得直接当规则用。

---

## 3. 必须替换的 10 篇（来源明确）

| KB 文档 | 现状 | 替换为 |
|---|---|---|
| `SKILL.md` | 0.7.0 | `SKILL.md`（2.2.0） |
| `craft.md` | 0.8.0（15516） | `references/craft.md`（2.2.0，约 27K） |
| `character-l3.md` | 0.8.0（9133） | `references/character-l3.md` |
| `lighting.md` | 0.8.0（7443） | `references/lighting.md` |
| `scene-match.md` | 0.8.0（10189） | `references/scene-match.md` |
| `staging-action.md` | 0.8.0（5134） | `references/staging-action.md` |
| `spec-map.md` | 0.8.0（2652） | `references/spec-map.md` |
| `pitfalls.md` | 0.8.x（8345） | `references/pitfalls.md`（2.2.0，71 条） |
| `frame-audit.md` | 0.8.x（5978） | `references/frame-audit.md` |
| `pipeline.md` / `delivery-checklist.md` | 0.8.x | 同名 references |

**KG-06**：替换必须"**先删后传**"。`docs_upload.mjs` 用的是 file 上传接口，**只会新增**；不先删会变成两篇同名文档同时可检索。删除用 KB 的 knowledge 删除接口。

---

## 4. 上传纪律（防再次漂移）

**KG-07 三步固定流程**：

```text
改本地 skill → pytest（tests/test_skill_docs.py）
            → 删除 KB 旧同名文档 → 上传新文件
            → /api/v1/knowledge/{id}/preview 回读 → 与本地 SHA-256 比对
```

回读比对是**唯一有效证据**：标题、摘要、`parse_status=completed` 都不能证明内容是新版。

**KG-08**：上传后必须记录一张回执（`kb-upload-receipt.json`），含：`doc_id / title / local_sha256 / kb_sha256 / equality / uploaded_at / skill_version`。没有回执的上传视为未完成。

**KG-09**：`summary_status=failed` 不影响解析与检索，但会让 `description` 回退成全文。**不得**因此判定文档损坏；修法是启动摘要服务后重新触发，与内容一致性无关。

**KG-10**：`manual` 类型（UI 粘贴）**不再新增**。一切知识先进文件、再走上传。理由是 manual 无法哈希、无法版本化、无法审计。

---

## 5. 巡检（可复现）

**KG-11**：每次 skill 发版后跑一次全库盘点，输出四项：

1. 全库文档数、按 `parse_status` / `summary_status` 分组；
2. 每篇与本地现行 skill 的 SHA 比对（相等 / 仅旧版相等 / 都不等）；
3. 含**已废止（作废）数值**的文档清单（`2.898`、`2.1 m 门高`、`Q1–Q5`、`Q1–Q5 技术门`、`门高 2.00 解米制`、`按 shot 分目录`、`overlays/boards/thumbs`）；
4. 同名文档是否成对出现（同 title，不同 id）。

盘点脚本已随本版提供思路：`GET /api/v1/knowledge-bases/{kb}/knowledge` 列目录 → `GET /api/v1/knowledge/{id}/preview` 取原文 → SHA 比对本地 `references/`。

**KG-12**：四项中任一项异常（存在旧版相等 / 存在废止数值 / 同名成对）→ 该次发版**不得标记完成**。

---

## 6. 与 skill 仓库的关系

本节治理的是 **skill 规则与经验知识库**，不规定某部影片的测绘数据要在仓库另建一份。单视频的全帧、关键帧测绘 JSON 和派生资产索引按决策登记册 §5.15 管理。

**KG-13**：**skill 仓库是唯一真源；知识库是它的派生检索面。** 任何时候两者冲突，以仓库为准，并把 KB 修到与仓库一致——不允许反向（拿 KB 里的旧文档去改 skill）。

**KG-14**：KB 里允许存在"仓库没有"的内容，只有两类：① 经审计的 authored 摘要（`白模灯光标定` 这类）；② 过程记录。两类都不得包含**与 decision-register 相反**的结论。

**KG-15**：若某条知识只在 KB、不在仓库，**必须在下一个版本前落成文件**，否则视为丢失风险（当前 `previz-rules.md`、`grammar-rules.md` 就是这种状态）。

---

## 7. 分段级有效标志（validity）

**背景**：知识库不能靠"删"来治理——删掉就没有审计链；但旧版本留在库里又会被检索命中。所以采用**保留 + 标记为无效**。

### 7.1 三级标志

| 级 | 位置 | 取值 | 作用 |
|---|---|---|---|
| **库/文档** | `knowledges.enable_status` | `enabled` / `disabled` | 应用层的总开关；`disabled` 的文档不参与检索 |
| **分段** | `chunks.validity`（2.2.1 新增列） | `active` / `snapshot` | 显式语义与审计：这一段属于现行还是历史快照 |
| **分段** | `chunks.is_enabled` | `true` / `false` | 分段级开关；快照一律置 `false` |
| **分段** | `chunks.metadata` | JSONB | 记 `validity_reason`、`superseded_by`、`source_version` |

### 7.2 判定规则

**KG-16**：一个文档只要满足下列任一条件，其**全部分段**判 `snapshot`：

1. 内容属于已被取代的 skill 代次（如 `bm-skills 0.8.1 / …`、0.7.0 的 `SKILL.md`、0.8.0 内容的无前缀同名文档）；
2. 标题或正文自称"历史/已作废/旧版"；
3. 与现行 skill 同名但 SHA 不等，且现行版已在库中或即将上传。

**KG-17**：`snapshot` 的三件事必须同时做，缺一不算标记完成：

```sql
UPDATE chunks SET validity = 'snapshot', is_enabled = false,
       metadata = coalesce(metadata,'{}'::jsonb) || jsonb_build_object(
         'validity_reason', 'superseded_generation',
         'source_version', '<被取代的代次>',
         'superseded_by', '<现行文档 id，若无则 null>',
         'marked_at', now()::text)
 WHERE knowledge_id = ANY($1);
UPDATE knowledges SET enable_status = 'disabled' WHERE id = ANY($1);
```

**KG-18**：`active` 的文档**不得**有 `is_enabled = false` 的分段；出现即视为误标，需回查。

**KG-19**：快照**永不删除**。它们的价值是"当时为什么那样写"的审计链——`previz-rules.md`、`grammar-rules.md` 这类调研原料正是靠这个保留。

### 7.3 检索影响的边界（必须知道）

- `enable_status='disabled'` 是应用层开关，**是唯一能确定影响检索的一层**；
- `chunks.validity` 是**新加列，应用不认识**——它保证"标记可查、可审计"，但**不自动改变检索**；
- `chunks.is_enabled=false` 是否被检索尊重，取决于应用实现，**未验证前不得假设**。

所以：**要让它真的不出现，靠 `enable_status`；要让它可审计，靠 `validity`。两者都做，才算"保留但无效"。**

### 7.4 巡检 SQL

```sql
-- 各库现役/快照分布
SELECT kb.name, c.validity, count(*) AS chunks
FROM chunks c JOIN knowledge_bases kb ON kb.id = c.knowledge_base_id
GROUP BY 1,2 ORDER BY 1,2;

-- 一致性：disabled 文档却有 active 分段（应为 0）
SELECT k.id, k.title, count(*) FILTER (WHERE c.validity = 'active') AS active_chunks
FROM knowledges k JOIN chunks c ON c.knowledge_id = k.id
WHERE k.enable_status = 'disabled'
GROUP BY 1,2 HAVING count(*) FILTER (WHERE c.validity = 'active') > 0;

-- 同标题多代并存（应只剩一个 active）
SELECT title, count(*) AS versions,
       count(*) FILTER (WHERE enable_status = 'enabled') AS active_versions
FROM knowledges WHERE deleted_at IS NULL
GROUP BY 1 HAVING count(*) > 1 ORDER BY 2 DESC;
```

**KG-20**：第三项查询若出现 `active_versions > 1`，该库判"存在多方案并存"，**必须在发版前处理**。

---

## 8. 停止条件

1. 出现同名两篇可检索 → 立即停，先删后传。
2. 上传后没做 SHA 回读 → 该轮不算完成。
3. 有人用 `bm-skills 0.8.1 / …` 作为引用依据 → **引用无效**，改引 2.2.0 同名文件。
4. 用 KB 里的旧结论改 skill → 方向错误，驳回。
5. 新增 `manual` 文档 → 违反 KG-10。