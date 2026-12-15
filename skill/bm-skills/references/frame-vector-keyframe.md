# 拆帧第一步：全帧向量入库 → 关键帧选取（2.4.0 现行默认）

> **2.8.0 远端入口** 按[API 使用说明](weknora-api.md)执行相同选帧流程。API 模式只用服务端检索和全量分页导出，严格核验首帧后再扩展。本文的本地数据库、占位服务、令牌文件及自动修复操作仅适用于旧 host 模式。

> **状态**：现行默认。依据：用户明示（2026-12-02，权威层级第 2 级）+ 本机实测（《白膜-海上钢琴师-ET尹希乐-11》，230 帧，见 §6）。
> **定位**：M0 的第一步。它决定"哪些帧是关键帧"，并把全帧变成可检索、可复用的向量索引，让后续 Agent **先查向量、再按帧号打开少量图**，而不是逐张读图。
> **不改变**：两点集契约（`frame-package.md`）、测量方法与 5% 口径（`measurement-work-package.md`）、Q0/Q1 只能由审核 Agent 判、最终 `visual_pass` 只能由用户确认。

---

## 1. 顺序（固定）

```text
① 全帧点集      prepare_measurement_package.py --keyframes none     → frames/all-frames/（原生 JPEG q95 4:4:4）
② 全帧入库      wb_kb_ingest.py                                     → WeKnora 一视频一库，每帧 1 条 image_vector（2048 维）
③ 向量缓存      wb_vec_cache.py build                               → 本地 vectors + 索引（后续 Agent 的首选入口）
④ 关键帧候选    wb_keyframe_candidates.py                           → candidates.json + 联系表（只读）
⑤ Agent 判定    看联系表 → keyframes_selected.json（帧号 + 镜头 + 理由）
⑥ 回写          wb_keyframe_commit.py                               → custom_metadata.role=keyframe + 覆盖范围
⑦ 关键帧 PNG    prepare_measurement_package.py --add-keyframes      → frames/keyframes/（原生 PNG，测量基准）
⑦b 全帧查漏     survey_discovery/native_stage.py                    → 独立原帧复核队列；若要补选，Agent 审阅新草稿再回⑥、⑦
⑧ 关键帧页      在同一视频库维护该帧的测绘 JSON；按 asset_id 自动汇总全片资产索引（§5.15）
⑨ 建模          全帧 + 关键帧测量数据（全帧仍由向量索引定位）
```

查漏是初选后的原片工具，不建第二个库；初选是否已测过不能靠 PNG 或检测框推断。步骤、默认权重和失败处置见 `survey-discovery.md`。

关键帧**在全帧入库之后**由 Agent 结合向量选出，不在拆帧时预先指定，也不按固定间隔。

---

### 远端写帧（同一规则，上传端与模型端分开）

FV-03 中的“模型”仅是主机的 `whitebox-label-stub` 回显当前帧标签。不得搭配网页默认 VLM、OCR、摘要、Wiki 或自动打标；真实原图计算 `image_vector[2048]` 的仍是主机 Qwen。看到真实 VLM 的执行记录，即使向量存在也不合规。记录了错误路线的旧文档保留作反例，不覆盖。3060 经 [随包单帧客户端](../tools/frame_write/README.md)预检、单帧写入和只读续查；检查 `caption_attestation` 与原图 SHA/向量/余弦。没有标签或证据不足就停止，不偷偷换路线。生产整片仍须 FV-08 的全量和抽样验收。

## 2. 硬约束（FV-01 … FV-14）

| 编号 | 规则 | 为什么 |
|---|---|---|
| **FV-01** | **一视频一库，库名 = 视频名**（与帧包、交付包同名）。嵌入模型用 WeKnora 全局的 `qwen3-vl-embedding-2b-int8`（2048 维）。 | 跨视频检索与回溯只靠名字；全库同一向量空间才可比 |
| **FV-02** | 全帧**上传原图**（帧包 `all-frames` JPEG 原样）。不缩放、不再压缩。 | 实测：缩到 1756×746 + q85 后与原图入库向量 cos 仅 0.984（§6） |
| **FV-03** | 全帧描述**固定为占位名** `<前缀>NNN`：000 起，位数 = `max(2, len(str(N-1)))`（230 帧 → 000…229）；前缀默认取视频名第二段 + `白膜参考`。由本地 `whitebox-label-stub` 回显，**不调用任何 LLM**；OCR 关、摘要关。 | WeKnora 生成 `image_vector` 前必须先有描述或 OCR 文字（`image_multimodal.go` 846–860），缺了就跳过；画面里没字时 OCR 不留块。远程 VLM 写全帧描述每帧 2.5–3.9 s，还会写错（把本片写成"泰坦尼克号"） |
| **FV-04** | 检索全帧**只用 `chunk_type = image_vector`**。`text` 块（图片引用）与 `image_caption` 块（占位名）也有向量，但与画面无关，必须排除。 | 混入后排序被打乱：试点里 `text` 块恒排第一，分差仅 0.01–0.04 |
| **FV-05** | 本地计算图像向量时，**必须带与 WeKnora 相同的 `image_prompt`**（当前为 `Represent this image.`），图片原样送。 | 不带 prompt 时与库内向量 cos 仅 0.93–0.94；带上后 = 1.0000 |
| **FV-06** | 视频配置（`VIDEO_NAME / TOTAL_FRAMES / FRAME_PKG / CUTS / LABEL_PREFIX`）写在入库脚本开头或 `--config`；帧包实际帧数 ≠ `TOTAL_FRAMES` 或帧号不是 `0..N-1` 连续 → **拒绝运行（exit 2）**。 | 防止配错视频照样入库 |
| **FV-07** | 已入库且 SHA + 占位名一致 → 跳过；视频内完全相同的帧 → 记"同第 N 帧"，不重复上传；**同帧号已有不同内容 → 判冲突，不自动删除**。删除后重传，须等旧行进入 `deleting` 再上传。 | WeKnora 按 `file_hash` 判重（`knowledge.go` 433–452），删除是异步任务 |
| **FV-08** | 入库验收四项全过才算完成：① 每帧有 2048 维 `image_vector` 且内容 = 占位名；② 编号连续不缺；③ stub 统计 `unlabeled = 0`；④ 首/中/尾 3 帧库内向量与直调（FV-05）cos ≥ 0.9999。 | 标题、`parse_status=completed` 都不能证明向量正确 |
| **FV-09** | **关键帧由 Agent 判定**，向量只给候选。每镜必含**首帧与尾帧**（相机解算锚点）；按几何信息增益选（主要资产可见、遮挡少、有墙地线/透视线可测量；机位或遮挡关系变化处补帧）；重复帧与重度模糊帧剔除。 | 向量相似 ≠ 几何信息相同；前景视差会让向量每帧都变 |
| **FV-10** | 单镜关键帧 **> 8 帧必须写理由**；快速横移 / 前景视差 / 运动模糊段**不强凑向量覆盖**，把剩余帧登记为 `transition_frames`（不强凑资产关键帧；这些过渡帧仍纳入运镜、光线时序及适用的非人物动态资产事件的全帧核对）。 | 实测 S01：贪心补到 16 帧仍有 6 帧 > 0.10，逼近"隔帧取帧" |
| **FV-11** | 第⑥步标记选帧时只改 `custom_metadata`，**值只能是标量**（字符串/数字/布尔/null）；覆盖范围写成 `"0-4,7-8"`。写后回读核对 `role=keyframe` 的帧号集合与选定一致。 | WeKnora 拒绝嵌套数组（code 1007） |
| **FV-12** | **资产细节测量只用关键帧原生 PNG**（`frames/keyframes/`）；光线空间分布也在关键帧原生 PNG 上测。**运镜、光线时序和影响布局或遮挡的非人物资产事件须以本地同镜全帧核对**（决策登记册 §3.12、§6.12、§2.15）。知识库里的全帧副本只用于检索与定位，不得拿来测量或当交付证据。 | 两点集契约 §3：测量基准必须无损 |
| **FV-13** | 后续 Agent **先查向量缓存**（`wb_vec_query.py`）拿帧号，只打开真正需要看的帧；不得为"找某个画面"逐张读全帧。此检索规则不能替代 FV-12 的同镜全帧核对。 | 减少图像识别与读取，是本流程的目的 |
| **FV-14** | 向量缓存**以本地文件为准**；Redis 只能作可丢弃的加速层，且**不得写入 WeKnora 的任务队列 Redis**（`noeviction`，写满会让入库任务失败）。缓存元数据必须记录模型 / prompt / 维度 / 帧 SHA，任一变化即失效重建。 | 缓存与库内向量必须同源，否则检索结论不可比 |

---

## 3. 与两点集契约的关系（正式例外）

`frame-package.md` §1 第 2、6 条要求"扁平命名""下游只引用不复制"。本流程在知识库里多存一份全帧 JPEG（按 `S01/` 归档显示名），**这是正式例外**，与 `decision-register.md` §5.5 的多机位子目录同级处理：

1. 知识库副本**只用于检索**，逐帧绑定 `metadata.sha256`，与 `all-frames` 同字节；
2. 不得在知识库副本上测量、写 bbox、做审核证据；
3. 帧包仍然只有两个点集；知识库不计入项目 3 GB 稳态口径，但须在入库报告里登记体积（本片 230 帧约 270 MB）。

**一视频一套数据（决策登记册 §5.15）。** 全帧已在本片 WeKnora 库；某帧被选中或补选时，仍用同一源片 SHA、`source_index0`、PTS 和镜头号定位其帧记录，不另开关键帧库，不为资产汇总再传图片或算向量。原生 PNG 是测量依据；在对应关键帧文档维护本帧测绘 JSON。选帧的标量元数据（FV-11）不承载嵌套资产数组，也不覆盖图像向量的占位描述。

全片资产索引只从现行帧级 JSON 派生：每个确认的 `asset_id` 一项，`class_id` 共享；字段带回来源帧、观测状态和证据引用。无法确定同一实物时分开记录，不能因同类或数值相近而合并。补选或改观测时只维护对应帧的现行记录，再刷新索引。本地帧包、向量缓存、导出文件和历史回执不是第二套可编辑测绘参数。此处规定数据归属；仅 `role=keyframe` 回读成功不等于测绘 JSON 已写入。

关键帧 PNG 从源视频无损解码导出；导出时**重算对应全帧 JPEG 的 SHA 并与 manifest 比对**，不一致则拒绝（防止入库后帧包被改）。

---

## 4. 工具与命令

| 工具 | 作用 | 读/写 |
|---|---|---|
| `tools/wb_env.py` + `templates/wb-env.example.json` | 本机环境（WeKnora 地址/租户、嵌入模型 id、stub 端口、数据库容器、输出根目录）；不含令牌，令牌只从本机文件读 | — |
| `tools/wb_label_stub.py` | 占位视觉模型（OpenAI chat 兼容，回显 `<<WB_LABEL:…>>`，0 token） | 本机服务 |
| `tools/wb_kb_ingest.py` | 全帧入库（FV-01…FV-08），`--dry-run` / `--verify-only` | 写 WeKnora |
| `tools/wb_vec_cache.py` | 从库内读 `image_vector` 建本地缓存；`verify` 抽检与库内一致 | 只读 WeKnora |
| `tools/wb_vec_query.py` | 文本→帧（带 FV-05 prompt）、帧→相似帧、按镜头过滤 | 只读 |
| `tools/wb_keyframe_candidates.py` | 每镜候选 + 联系表（只读） | 只读 |
| `tools/wb_keyframe_commit.py` | 校验选定清单、算覆盖、回写 `custom_metadata`，`--dry-run` | 写 WeKnora |
| `tools/prepare_measurement_package.py` | 新增 `--keyframes none`（只建全帧点集）与 `--add-keyframes`（补导关键帧 PNG 并更新 manifest） | 写帧包 |

所有脚本用 `-I` 运行时自行把标准输出设为 UTF-8（Windows 控制台默认 GBK，`-I` 会忽略 `PYTHONIOENCODING`）。

最短命令序列（PowerShell，`$py` = 项目解释器）：

```powershell
& $py -I tools\prepare_measurement_package.py --video <源片> --shots <shots.json> --keyframes none --out <measurement>
& $py -I tools\wb_kb_ingest.py --config <video.json> --dry-run
& $py -I tools\wb_kb_ingest.py --config <video.json>
& $py -I tools\wb_vec_cache.py build --config <video.json>
& $py -I tools\wb_keyframe_candidates.py --config <video.json>
#   Agent 看 keyframes\overview.jpg 与 shot_SXX.jpg → 写 keyframes_selected.json
& $py -I tools\wb_keyframe_commit.py --config <video.json> --dry-run
& $py -I tools\wb_keyframe_commit.py --config <video.json>
& $py -I tools\prepare_measurement_package.py --add-keyframes <keyframes.json> --video <源片> --out <measurement>
& $py -I tools\prepare_measurement_package.py --verify --verify-hashes --out <measurement>
```

---

## 5. 候选规则（`wb_keyframe_candidates.py`）

每个镜头内取以下帧作为**候选**（不是结论）：

| 规则 | 选法 |
|---|---|
| `shot_start` / `shot_end` | 镜头首尾帧 |
| `medoid` | 与镜头内其他帧平均余弦距离最小的帧 |
| `change_peak` | 相邻帧距离局部峰值（≥ 镜头内 p90 且 ≥ 3× 中位数）之后那一帧 |
| `coverage` | k-center 补点，直到镜头内每帧到最近候选距离 ≤ `tau`（默认 0.06） |

同时输出全片相邻距离 Top-6 作为**切点复核第二路**：SIFT 仍是最终裁决，向量只交叉验证；排第 3 以后的峰值（人物走过、快速运镜）列为可疑帧交给统筹 Agent，不自动当切点。

---

## 6. 实测基线（《白膜-海上钢琴师-ET尹希乐-11》，2026-12-02）

| 项 | 数值 |
|---|---|
| 源片 / 帧数 / 切点 | 3840×1632 · 25 fps · 230 帧 · 切点 110 / 190 |
| 嵌入服务 | OpenVINO int8，B370 iGPU，单线程串行 |
| 入库耗时（stub 占位） | 220 帧 393.6 s，总计 400.4 s ≈ **1.8 s/帧**（几乎全是图像向量计算） |
| 远程 VLM 占位（对照） | 每帧描述 2.5–3.9 s、约 1200 token；10 帧 81.9 s |
| 本地 stub 占位 | 描述平均 85 ms、最大 165 ms、0 token；10 帧 23 s |
| 入库验收 | 230/230 有 2048 维 `image_vector`；stub `labeled=220, unlabeled=0`；抽检 f0/f115/f229 cos = 1.0 |
| 切点复核（向量） | Top-2 = 109→110（0.391）、189→190（0.212），与 SIFT 一致；第 3 名 30→31（0.183） |
| 候选数 | S01 37 / S02 9 / S03 7（S01 因沿椅子横移的前景视差，候选过多） |
| Agent 选定关键帧 | **22 帧**：S01 12（0,12,20,25,31,40,45,53,59,72,97,109）· S02 6（110,120,136,152,166,189）· S03 4（190,204,218,229） |
| 镜头内最远帧到关键帧距离 | S01 0.182 · S02 0.060 · S03 0.082 |
| S01 过渡帧（全帧覆盖） | 6–8, 13–16, 22, 29–30, 33–39, 42, 52, 56 |
| 文本查帧（余弦，图像向量） | 11 个查询 8 个排对：`三角钢琴/piano→110`、`仰拍天花板/low-angle→190`、`室内大厅宽景/柱子→0`；单字词"钢琴"与"两个人/门框"分不开 |
| 本地 prompt 一致性 | 带 `Represent this image.` cos = 1.0000；不带 0.93–0.94 |
| 缩图影响 | 1280 宽 0.973–0.983；960 宽 0.955–0.970；640 宽 0.890–0.934（区分度降到约四成）；1756×746 q85 + prompt 0.984 |
| 知识库存储 | 原图约 270 MB / 230 帧 |

**检索提示**：给 Agent 的检索词要具体（"三角钢琴""仰视天花板""wide shot of a hall with pillars"），单字或泛化词（"钢琴""两个人"）在同场景多帧间没有区分度。

---

## 7. 失败模式（本次实测踩过的）

| 现象 | 根因 | 处理 |
|---|---|---|
| 建库返回 201 被判失败 | 只把 200 当成功 | 200/201 都算成功 |
| 全帧只开 OCR，结果 0 个 `image_vector` | 画面无字 → OCR 不留块 → `indexImageVector` 跳过 | 用 stub 占位描述（FV-03） |
| 删除后马上重传报 409 `duplicate_file` | 删除是异步任务，旧行尚未进入 `deleting` | 等旧行进入 `deleting` 再传（FV-07） |
| 本地向量与库内 cos 只有 0.92–0.94 | 库内向量带 `image_prompt`，本地没带 | FV-05 |
| `custom_metadata` 写入 500（code 1007） | 值是嵌套数组 | 只写标量（FV-11） |
| `-I` 运行时打印 `✓` 崩溃（GBK） | `-I` 忽略 `PYTHONIOENCODING` | 脚本启动时 `reconfigure(encoding="utf-8")` |
| 日志里中文视频名乱码 | 控制台编码，不是库名坏了 | 用十六进制比对库名字节 |
| 远程 VLM 描述写错片名 | 生成式描述不可控 | 全帧不写描述（FV-03）；关键帧描述由 Agent 写进关键帧页 |
| 某镜候选几十个 | 前景视差 / 运动模糊使向量每帧都变 | Agent 看图去重，登记 `transition_frames`（FV-10） |
| 两个 `server.py` 进程 | venv 的 `python.exe` 是转发器（父子进程） | 以监听端口的 PID 为准 |

---

## 8. 输出目录

```text
<OUT_ROOT>/<视频名>/
├── ingest_report.md / ingest_report_<时间>.json / frames.jsonl   # 入库报告（每帧：占位名、镜头、SHA、知识库 id、验收）
├── vec-cache/
│   ├── vectors.f32.npy        # N × 2048，行号 = source_frame_index
│   ├── vector-index.jsonl     # 帧号 / SHA / 镜头 / 占位名 / knowledge_id / is_keyframe / 所属关键帧 / 距离
│   └── cache-meta.json        # 模型 / prompt / 维度 / 帧数 / vectors SHA / 来源库 id / 生成时间
└── keyframes/
    ├── candidates.json / overview.jpg / shot_SXX.jpg   # 候选与联系表（审阅用，不是帧点集）
    ├── keyframes_selected.json                         # Agent 选定清单（含 transition_frames）
    ├── keyframes.json                                  # 回写结果（理由、覆盖范围、knowledge_id）
    └── frame_to_keyframe.json                          # 每帧 → 最近关键帧 + 距离
```

联系表只供选帧时审阅，**不是第三套帧点集**，也不得用于测量或问题证据；选定后可删除，`keyframes.json` 才是结论。
