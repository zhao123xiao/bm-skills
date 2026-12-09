# 拆帧包契约（两点集 · 无第三套图）

> **现行默认（版本 2.0.0）**。本文件是拆帧的唯一契约。旧版「按 shot 分目录 + overlays + boards + thumbs + 每轮渲染各存一套帧」的做法**作废**：它把同一个画面存了 9–10 份，一个 472 帧的项目实测占用 16.08 GB，其中 13.57 GB 是 PNG。
>
> **2.4.0 补充**：关键帧改为"全帧入库后由 Agent 结合向量判定"，拆帧分两步（§4.1）；知识库全帧检索副本为正式例外（§1.1）。流程与规则见 `references/frame-vector-keyframe.md`。
>
> 工具：`tools/prepare_measurement_package.py`（生成 + 校验 + 补导关键帧）、`tools/frame_issue_ref.py`（校验问题清单）。
> 测量方法：`references/measurement-work-package.md`。模板：`templates/keyframe-survey.md`、`templates/full-frame-index.md`、`templates/issue-ledger.md`。

## 1. 硬约束（命中即返工）

1. **拆帧只有两个点集**：`frames/keyframes/`（关键帧，原生 PNG）与 `frames/all-frames/`（全帧，原生 JPEG）。不得再出现第三个图像目录。
2. **扁平命名**：`f%06d` = `source_frame_index`（0-based 解码顺序）。不建 `S01/`、`by-shot/`、`overlays/`、`boards/`、`thumbs/`、`crops/`。
3. **原生栅格**：不缩放、不裁切、不改宽高比。全帧就是源片每一个解码帧。
4. **问题不进图**：任何"这一块不对"都写进 `issues.md` 的一行表格（帧路径 + 原生像素 bbox + 描述），**禁止**切一张小图当证据。原因：切片既不可索引、又会与全帧重复，还会在返修后与母版失去对应关系。
5. **不覆盖**：工具拒绝写入已存在的目录。返修产生新包，或显式走迁移流程（§6）。
6. **下游只引用不复制**：场景/角色/审核 Agent 读同一份帧集；不得把帧复制到自己的工作目录或提示词缓存里。

### 1.1 正式例外（2.4.0，依据：用户明示 2026-12-02）

| 例外 | 允许什么 | 仍然禁止 |
|---|---|---|
| WeKnora 每视频知识库的**全帧检索副本** | 与 `all-frames` 同字节上传，显示名按 `S01/f%06d.jpg` 归档，逐帧 `metadata.sha256` 绑定 | 在副本上测量、写 bbox、当审核/交付证据；副本不计入 3 GB 稳态口径，但入库报告须登记体积 |
| 本地**向量缓存** `vec-cache/` | 存 N×D 向量 + 索引，帧路径指回 `all-frames` | 存任何图像 |
| 选帧**联系表** `keyframes/overview.jpg`、`shot_SXX.jpg` | 仅供 Agent 选关键帧时审阅 | 当第三套帧点集、测量或问题证据；选定后可删，结论在 `keyframes.json` |

帧包本身仍然只有两个点集，`--verify` 照常拦截包内任何第三套图像。

## 2. 目录布局

```text
measurement/
├── keyframe-survey.md      # 场景测量正文（唯一的测量叙述）
├── full-frame-index.md     # 每帧一行，A…N 全覆盖
├── issues.md               # 问题清单：帧 + 像素 bbox，不切图
├── manifest.jsonl          # 机器可读：PTS、哈希、尺寸、keyframe 标志
└── frames/
    ├── keyframes/f000000.png …   # 原生 PNG，仅测量基准帧
    └── all-frames/f000000.jpg …  # 原生 JPEG q95 4:4:4，全部 N 帧
```

`manifest.jsonl` 第一行是 `record_type=package`，其后每帧一行 `record_type=frame`。帧行字段：

| 字段 | 含义 |
|---|---|
| `source_frame_index` / `frame_number1` | 0-based 解码索引 / 1-based 显示号 |
| `pts` / `pts_time` / `time_base` | 源时间戳，不靠名义 FPS 推算 |
| `shot_id` / `scene_id` | 统筹确认的镜头/场景归属 |
| `is_keyframe` / `keyframe_path` | 是否关键帧；关键帧 PNG 相对路径 |
| `frame_path` / `frame_sha256` | 全帧 JPEG 相对路径与哈希 |
| `file_bytes` / `width` / `height` | 便于预算与尺寸核对 |
| `asset_states` | 由测绘 Agent 填 `pending_measurement` → 具体状态 |

## 3. 为什么是这两种编码

实测（本项目 5184×2160、8-bit、472 帧）：

| 方案 | 单帧 | 472 帧合计 | 用途判断 |
|---|---:|---:|---|
| 全帧 PNG（旧做法） | 1.88 MB | 887 MB | 每轮再存一套 → 膨胀主因 |
| **全帧 JPEG q95 4:4:4** | **0.92 MB** | **434 MB** | 逐帧对照/时序/白模基准，肉眼与 8-bit PNG 无可分辨差异 |
| 全帧 JPEG q90 4:2:0 | 0.46 MB | 217 MB | 更省，但细线与暗部梯度开始劣化，不推荐 |
| 关键帧 PNG（原生） | 1.88 MB | 26 帧 ≈ 49 MB | 测量基准：无损、可做像素级 bbox 与边缘测量 |

选择理由：

- **关键帧要无损**：测线角、算消失点、做平面整流、抠边缘、写像素 bbox，压缩伪影会直接进入测量误差。关键帧数量少（通常每镜 3–8 帧；2.4.0 起按覆盖与几何信息增益定，>8 帧须写理由，见 FV-10），PNG 成本可忽略（实测 22 帧 ≈ 73 MB @3840×1632）。
- **全帧不需要无损**：全帧用于看时序、遮挡起止、动作节拍和逐帧对照；在 M0 还用于按镜头全帧核对运镜（决策登记册 §3.12）。资产局部尺寸仍在关键帧 PNG 上测。q95 4:4:4 在 8-bit 源上保住暗部与细线，同时把体积压到一半。用 `--jpeg-subsampling 0` 保留全色度分辨率，避免砖缝/管线这类高频结构出现色边。
- **允许关键帧与全帧重复**：同帧在两套里各有一份（约 49 MB），这是按用途分工的**必要重复**，不是事故。反过来（只存 PNG、靠硬链接省空间）在跨盘、压缩包、网盘同步后会退化成两份实体文件，更难管。

## 4. 生成

```bash
python tools/prepare_measurement_package.py \
  --video <source.mp4> \
  --shots <confirmed-shots.json> \
  --keyframes <keyframes.json> \
  --out <measurement-dir>
```

- `--keyframes`：逗号索引（`0,30,94`）或 JSON（`{"keyframes":[{"index":0,"reason":"…"}]}`）。**没有固定间隔选项**：关键帧必须由统筹/测绘 Agent 按几何信息增益挑，并在 `keyframe-survey.md` 写选择理由。空理由会在模板里显示 `pending`。
- `--jpeg-quality 95`、`--jpeg-subsampling 0` 为默认；改这两个值等于改契约，必须在项目记录里写明理由。
- 工具先解码到临时 PNG，再写两套并逐帧哈希，最后自校验一遍；失败自动清理，不留半成品。
- 生成时会打印 `projected two-set size ≈ …`，先看预算再决定是否继续。

### 4.1 两步式（2.4.0 现行默认）

```bash
# 第一步：只建全帧点集（keyframe_count=0，keyframe_status=pending_selection；--verify 给 WARN 不报错）
python tools/prepare_measurement_package.py --video <source.mp4> --shots <shots.json> --keyframes none --out <measurement-dir>

#   → wb_kb_ingest → wb_vec_cache build → wb_keyframe_candidates → Agent 判定 → wb_keyframe_commit

# 第二步：补导关键帧 PNG（清单可直接用 keyframes_selected.json / keyframes.json；每帧理由必填）
python tools/prepare_measurement_package.py --add-keyframes <keyframes_selected.json> --video <source.mp4> --out <measurement-dir>
```

`--add-keyframes` 的保护（任一不满足 → exit 2，**包内不做任何改动**）：

1. 包必须是 `--keyframes none` 建的（已有关键帧、`frames/keyframes/` 非空 → 拒绝；不混合两套关键帧）；
2. 每个关键帧理由非空；清单里写了 `shot` 的必须与 manifest 镜头一致；
3. `keyframe-survey.md` / `full-frame-index.md` 必须与生成时逐字节相同（已被测绘 Agent 编辑 → 拒绝，防止覆盖测量正文）；
4. 先 `--verify-hashes` 重算全部全帧 JPEG，再核源片 SHA；
5. 只解码选定帧（ffmpeg `select`），逐帧证明与对应全帧 JPEG 是**同一帧**：重编码字节相同（`exact_jpeg_reencode`），否则像素 MAD ≤ 3 且小于相邻帧（防差一帧）；
6. 写入后再 `--verify --verify-hashes`，失败整体回滚；`issues.md` 永不改写。

manifest 的 package 行新增 `keyframe_status`（`pending_selection | selected`）与 `keyframes_added`（清单路径/哈希/时间/方法/匹配统计）。实测（3840×1632，230 帧）：建全帧 40 s / 239 MB；补导 22 帧 4 s，22/22 `exact_jpeg_reencode`。

## 5. 校验

```bash
# 结构 + 计数 + 索引行数 + 问题清单（不重算哈希，秒级）
python tools/prepare_measurement_package.py --verify --out <measurement-dir>

# 逐帧哈希：JPEG 与关键帧 PNG 都重算（关键帧是测量基准，必须覆盖）
python tools/prepare_measurement_package.py --verify --out <measurement-dir> \
  --video <source.mp4> --verify-hashes --check-source

# 深度校验：索引逐行对 manifest（帧号/路径/哈希），关键帧理由不得为 pending
python tools/prepare_measurement_package.py --verify --out <measurement-dir> --verify-deep

# 只校验问题清单
python tools/frame_issue_ref.py --package <measurement-dir> --strict
```

三层含义必须分清：

| 命令 | 回答的问题 | 不能回答 |
|---|---|---|
| `--verify` | 包的结构、计数、命名、图像是否只有两个点集 | 图像有没有被换过、索引行是否对得上 |
| `--verify-hashes` | 每个 JPEG / 每个关键帧 PNG 的字节是否与 manifest 一致 | 人有没有真的测量 |
| `--verify-deep` | 索引逐行与 manifest 一致；关键帧理由/测量范围已填 | 测量结论对不对 |

**"包校验通过" ≠ "M0 测绘就绪"**。M0 还需要 `--verify-deep` 通过 + `frame_issue_ref --strict` 通过 + 测绘 Agent 本人签的结论（本工具不替人判断测量质量）。

校验会拦下：帧数不符、索引断号、文件名不合规、关键帧缺失、关键帧哈希缺失或不符、索引行与 manifest 不一致、关键帧理由为空、`full-frame-index.md` 行数不等于解码帧数、**两个点集之外任何图像文件**、问题清单指向包外/不存在的帧、越界或非整数 bbox。

## 6. 问题清单 `issues.md`

一行一个问题，指向**已存在**的帧；`bbox_px` 是原生像素，原点左上。

| 列 | 要求 |
|---|---|
| `issue_id` | `I-001` 递增，全局唯一 |
| `shot` | `S01`… |
| `frame` | `source_frame_index`，必须是整数、在解码帧范围内，且与文件名数字一致 |
| `frame_path` | 只允许 `frames/all-frames/f%06d.jpg` 或 `frames/keyframes/f%06d.png`；必须是包内相对 posix 路径，禁止 `..`、绝对路径、反斜杠 |
| `bbox_px` | **四个非负整数** `x,y,w,h`（逗号分隔，不接受小数/空格分隔）；必须落在帧尺寸内；整帧写 `0,0,<W>,<H>` |
| `region` | 人话描述区域，如"右侧砖墙凹槽" |
| `severity` | **必填**，`blocker / major / minor / note` |
| `observation` | 看到什么、与什么不符（不写"感觉不对"） |
| `evidence` | 对照依据：白模帧号/mp4 时间码/测量值 |
| `status` | **必填**，`open / fixed / accepted / unknown` |

校验器会拒绝：`../outside.jpg` 这类穿出包外的路径、绝对路径、扩展名与点集不符（keyframes 只能是 .png，all-frames 只能是 .jpg）、空 severity/status、`0.9,0,2,2` 这类小数 bbox、帧号越界、id 不符合 `I-001` 形式。这些都是**硬错误**，`--strict` 与 `prepare --verify` 都会失败。

**为什么不用切片图**：切图会脱离原帧索引，返修后无法判断是否仍指向同一物理位置；一张切片只能表达一个框，而一个问题常常要跨帧比较。bbox + 帧路径可以被任何 Agent 机械还原成同一条视线，也可以在 Blender 里反投影成同一组射线。

**允许的附加图像**：无。若确实需要看放大细节，在读取端按 bbox 临时放大（内存里做），不要落盘。

## 7. 渲染与审核的存储规则（同一病根）

16 GB 里另一大块是渲染帧被存了 5 套（原生、交付、审核、对比、终版），每套 472 张 PNG、单张 8.3 MB。规则：

1. **一个镜头只保留一个交付尺寸的渲染序列**；中间轮次覆盖写入同一路径，靠 `diagnostics.jsonl` 记录版本，不另开 `renders/r2/`、`renders/r3/`。
2. **对比片一律编码成 mp4**（`上白模/下原片`），不保留对比 PNG。审核看 mp4 或按帧号临时解码。
3. **冻结证据帧上限 2 帧/镜**，放在 `evidence/<shot_id>/`，文件名带 `source_frame_index`，并在 `issues.md` 或审核报告里登记哈希；其余临时帧用完即删。
4. **原生栅格渲染只在交付需要时存在**；原生帧仅用于 Q0 像素级核对，核完即删，且删前确认交付尺寸序列与成片已生成。
5. 每阶段结束打印目录体积；单项目超过 3 GB 必须有书面理由。

### 7.1 Q0/Q1 审核临时工作集的峰值

`frame_review.py prepare` 为了逐帧像素核验，会在**原生栅格**写三套 PNG：`source_frames/`、`whitebox_frames/`、`frames/`（上下拼接）。峰值近似：

```text
peak ≈ N × W × H × 0.25 × 3
```

本项目（5184×2160、472 帧）估计约 **4.0 GB**，实测 3.5–5 GB——这是拆帧瘦身后仍会短暂出现的最大峰值。

规则：

- `prepare` 会打印 `PEAK ESTIMATE`、检查输出盘剩余空间；不足时**拒绝**，除非显式 `--allow-tight-space`。
- `--max-peak-gb <GB>` 给硬上限，超了直接失败。
- 审核完成、`validate` 通过后，运行
  ```bash
  python tools/frame_review.py prune --manifest <run>/manifest.json --reviews <run>/reviews.json
  ```
  它先重新验证；默认**只接受正式资格为 `eligible` 的审核**。审核被阻断（`needs_repair`/`unknown`/未绑定）时 `prune` 返回 3 并**保留全部证据**；确需归档阻断轮次时才加 `--allow-blocked`，回执会记 `allowed_blocked=true`，之后正式回读永远不返回 0。
- 回执 `prune-receipt.json` 同时绑定 **`manifest_sha256` + `reviews_sha256` + 当时的 verdict / formal_eligibility / hard_block**。删除后再改判词（哪怕只是把 `needs_repair` 改成 `aligned`），`validate` 会因 reviews 字节哈希不符而**拒绝回读（exit 2）**，要求重建原生证据或开一轮新复审。
- 回执也留在 `prune-validation-report.json`，作为"删证据时看到的是什么结论"的现场记录。
- 不要把 `prepare` 产物当交付物或长期证据；审核结论是 `reviews.json`，不是那几套 PNG。

## 8. 从 v1 迁移

v1 包（`frames/<shot_id>/`、`overlays/`、`boards/`、`thumbs/`、`renders/*/` 多套）迁移步骤：

1. 用源片重新生成 v2 包到 `<project>/measurement-v2/`（不要就地改名，避免半成品）。
2. `--verify --verify-hashes --check-source` 通过。
3. 把旧 `measurement/keyframe-survey.md` 的正文并入新 `keyframe-survey.md`（保留原结论与未决项，标明"基于缩略图，待原生帧复核"）。
4. 把旧问题改写成 `issues.md` 行；引用旧缩略图坐标的，按 `×8`（648→5184）换算成原生像素并注明来源。
5. 旧 `measurement/`、`analysis/thumbs/`、`analysis/boards/`、`review/*frames/`、`renders/*/` 的重复帧移入删除清单，逐目录记录"文件数 + 体积 + 保留理由/删除理由"，核对后再删。
6. 最终项目里只应存在：`measurement/`（v2 两点集）、交付物、最终工程、报告与日志。

## 9. 失败模式

| 现象 | 根因 | 处理 |
|---|---|---|
| 体积又回到 GB 级 | 又按 shot 建目录 / 每轮渲染另存 | 跑 §5 校验，它会报"两个点集之外的图像" |
| 全帧看不清暗部 | 用了 q90 4:2:0 或缩到半分辨率 | 回到 q95 4:4:4 原生栅格 |
| 关键帧不够做测量 | 挑了"代表性画面"而非几何信息增益帧 | 补帧：墙地线、拱顶、门洞、遮挡开始/结束帧 |
| bbox 对不上 | 用了缩略图坐标 | 用 `manifest.jsonl` 的 `width/height` 换算并重写 |
| 找不到某帧 | 索引断号或起始 1-based | `--verify` 会报断号；统一 0-based |

## 10. 与其他文件的关系

- 拆帧第一步（全帧向量入库、关键帧选取、向量缓存与查询、正式例外的来由）→ `references/frame-vector-keyframe.md`。

- 测量方法、5% 口径、可执行测量步骤 → `references/measurement-work-package.md`。
- 几何/位置/角度的精细化求解（消失点、单视图度量、平面整流、尺度锚点）→ `references/video-to-geometry.md` + `tools/scene_constraints.py`。
- 光影标定 → `references/lighting-calibration.md` + `tools/light_probe.py`。
- Q0/Q1 逐帧审核 → `references/q0-q1-review.md`、`tools/frame_review.py`（审核产物是 mp4/回执，不再是逐帧 PNG 副本）。