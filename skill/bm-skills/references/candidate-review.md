# 候选绑定的 Q0 / Q1 审核（1.2）

正式审核先锁定候选身份、源片与镜头表、实际环境和机位，再交给独立审核人。准备帧包、暂存记录和出具回执是三步，只有最后一步给出审核结论。

## 1. 锁定场景和人物范围

在 Blender 打开要审核的工程，使用项目的实际集合名。示例中 Environment 包含可影响构图的场景、交互道具及灯；Characters 只含角色。只写新证据目录，不保存原工程。

~~~bash
# 默认 JSON 保持原 bm-scene-state/1.0 字节协议。
blender -b candidate.blend --python-exit-code 1 -P tools/scene_state.py -- --environment Environment --exclude-collection Characters --output scene-state.json --audit scene-source.json
# 可选 BMSTATE/1：严格互斥、验证后续写；不要把 .part 视作完成回执。
blender -b candidate.blend --python-exit-code 1 -P tools/scene_state.py -- --environment Environment --exclude-collection Characters --output scene-state.bms --audit scene-source.json --archive --max-bytes 8000000000
# 仅在确认工程与外部资产哈希未变时，从同一输出续写：加 --resume。
~~~

同一门的场景快照、渲染片和父工程由统筹核对。保存旁证 scene-source.json；它记录工程哈希，和两门之间可比较的环境/机位签名分开。相机、灯具、琴凳或前景遮挡不应被漏出采集范围。签名不证明清单以外的内容，不能替代画面对照。

Q1 的 actor-scope.json 来自测绘时的原片观察，根字段为 source_video_sha256、shots_sha256、intervals。每个连续区间写 shot_id、start、end、actors 和 basis。帧号均为源索引、首尾都算。例：actors 为 {"A":"visible","B":"partial"}，就要分别审 A 和 B。身份或可见性改变时拆段；确实无人时写空对象并给依据。不要从候选片反推源片里应当出现谁。Q0 不加载人物名单。

## 2. 准备原生对照；按帧暂存

~~~bash
python tools/frame_review.py prepare --formal --source original.mp4 --render q0.mp4 --shots shots.json --gate Q0_scene --candidate-id R1 --scene-state scene-state.json --out review/Q0-R1
# 可选紧凑原生画幅审核包：每帧只存一张上下对照图，保留逐帧检查点。
python tools/frame_review.py prepare --formal --source original.mp4 --render q0.mp4 --shots shots.json --gate Q0_scene --candidate-id R1 --scene-state scene-state.bms --compact-frames --max-peak-gb 20 --out review/Q0-R1-compact
# validate 增加 --ffmpeg 若 FFmpeg 不在 PATH；会重新解码两片并核每帧原生 RGB 和上下图像素。
python tools/frame_review.py prepare --formal --source original.mp4 --render q1.mp4 --shots shots.json --gate Q1_character --candidate-id R2 --scene-state scene-state-R2.json --actor-scope actor-scope.json --out review/Q1-R2
~~~

Q0/Q1 各用实际候选和自己的渲染；若 R2 改了机位，它的旧 Q0 不随父工程继承。依各自生成的 AI_REVIEW_INSTRUCTIONS.md 开始看图，按 references/review-journal.md 续审。新候选另起账本。旧帧包可以复核历史，不能产出正式 1.2 回执。

### 快照与镜头表怎样随审核移交

从 1.4.1 起，正式帧包包含创建时的 `scene-state.json`（压缩归档使用 `scene-state.bms`）、`shots.json`，Q1 还包含 `actor-scope.json`。正式验证使用包内原字节，重新核对文件哈希、场景签名、帧数、帧号、帧率、镜头范围。原始 `.blend` 的来源回执单独保留，快照不证明制作人选择的场景范围完整。日后挪动工作目录时注意：本次只封存两项元数据；原片及候选视频仍需可按清单路径读取并匹配哈希。

候选包内证据标记为 `bm-review-evidence/1`；独立返修材料使用 `bm-review-evidence-bundle/1.0`，对应判词与索引见 `references/review-evidence.md`，两种协议可由此互相查阅。

旧 1.2 清单不改写。额外保存过与清单匹配的两个原件时，放在独立目录并命名为 `scene-state.json`、`shots.json`，用 `validate ... --evidence-dir 存档目录 --require-pass` 回读。已封存的新包不能用外部文件覆盖。缺失、改过或只有旧格式的说明，不得补造证据。完整无阻断的历史记录但缺独立证据时，`--require-pass` 退出 3；损坏或不匹配的证据退出 2。1.6.1 回执用 `candidate_evidence_status: "verified"` 表示已核对，同时保留旧布尔字段 `candidate_evidence_verified` 供 1.6.0 读取。若两字段冲突，交接会阻断。

这一做法借鉴 [RFC 8493（BagIt），第 3 节](https://www.rfc-editor.org/rfc/rfc8493.html#section-3) 的完整性与内容校验区分；本工具并非通用 BagIt 实现，也不据此评判画面。

正式包标记 `bm-review-evidence/1` 由本流程核对。独立返修板和审核意见采用 `bm-review-evidence-bundle/1.0` 与判词索引，操作见 `references/review-evidence.md`。

## 3. 每人保留真实观察，再汇总

审核 envelope 为 protocol=bm-ai-frame-review/1.2、gate、manifest_sha256、reviewer、records；reviewer.prompt_version 与 protocol 相同。每帧记 source_index0、frame_number1、shot_id、comparison_sha256、status、confidence、issues。Q0 填七项 categories（人物核心两项不在范围），Q1 只写 actors 映射，避免手抄重复结论。

- Q1 每人写 visibility、basis 和三类结果：character_pose、action_timing、contact_occlusion。头肩可见而手在琴沿后方，可以评价头肩，不把手部当成已确认。not_visible 表示源画面无可见证据，not_in_scope 表示门或交互确实不适用。确切交互待判时写 unknown；看见去向和有依据的遮挡预测是两件事。
- 例：A 的身体朝错方向，B 的腕部接触无法判断。A 的 character_pose=deviation，创建带 actor_id=A 的问题；B 的 contact_occlusion=unknown，在 B 的 basis 解释遮挡并给帧总 unknown_reason。帧状态写 needs_repair，报告的 deviation_frames 和 unknown_frames 均计入这一帧。优先次序为偏差、未知、预测、容差、对齐，不删除较低优先级观察。
- 同一持续缺陷跨帧沿用 issue_id，每个观察使用全报告内唯一 observation_id，证据引用具体画面区域。Q1 问题/预测绑定相应的 actor_id。帧上有预测、量化容差时保留各自说明、方法和证据。模板与字段详见 schemas/ai-frame-reviews-v1.2.schema.json。

### 结构校验后还会检查什么

`validate` 在 schema 校验后按帧执行以下检查，填写人可以据此定位退出码 1。

| 检查对象 | 执行规则 |
|---|---|
| 帧号与覆盖 | `source_index0` 全覆盖且唯一，`frame_number1` 等于索引加一。镜头 ID、对照图摘要须与对应清单行一致。 |
| Q0 与 Q1 范围 | Q0 的 `character_pose`、`action_timing` 填 `not_in_scope`。相机、投影比例、受光可见性中至少一项给出观察或明确的 `unknown`。Q1 按冻结范围覆盖每帧人物并匹配可见性，可见角色要有适用的角色观察。 |
| 帧状态 | `status` 取本帧所有观察的最高优先级，依次为偏差、未知、预测、容差、对齐。其他观察仍逐项保留。 |
| 未知与预测 | 任何 `unknown` 要填非空 `unknown_reason`，每组 `predicted_continue` 的角色与类别须在 `assumptions` 中有对应依据。 |
| 缺陷配对 | `deviation` 的角色与类别须与 `issues` 配对。`observation_id` 全报告唯一，持续缺陷可共用 `issue_id`。 |
| 量化容差 | 按参考值与模型值重算相对误差。超出所填容差会阻断非阻断状态。Q0 声明 `within_tolerance` 要有非零参考值和适用容差。 |

语义错误返回 1，输入、schema 或冻结证据损坏返回 2。两种失败都会在 stderr 最后一行输出 `record_validation="failed"` 和退出码。每次调用指定新的 `--report` 路径并先检查退出码，避免读到前次运行的回执。

## 4. 读取回执，决定返修或交付

~~~bash
python tools/frame_review.py validate --manifest review/Q1-R2/manifest.json --reviews review/Q1-R2/reviews.json --report review/Q1-R2/receipt.json --require-pass
~~~

默认 validate 的退出码 0 只表示本次结构、全帧覆盖和输入证据校验完成，不表示正式交接资格或视觉通过。新回执以 `record_validation: "passed"` 明示结构/覆盖/证据检查已完成，以 `candidate_evidence_status` 明示候选证据核验状态，并由 `formal_eligibility` 单独表达正式资格。历史 1.0/1.1 即使记录完整或含 pass-like verdict，也保持可读但标为 `ineligible`，不会被补字段或升级成 1.2；旧 1.6.0 回执仍可回读。`formal_ineligible_reason` 说明资格不足原因。

正式流程在 `prepare` 加 `--formal`，缺少候选绑定参数会在媒体探测前失败。旧式未绑定准备仍可生成供历史回读的 1.1 包，但会在耗时处理前输出显眼诊断，且 instructions 标明不可正式交接。正式校验加 `--require-pass`：0 表示该绑定门记录有效且无阻断；3 表示记录有效但不具正式交接资格或仍有待修/未知；1/2 表示记录、输入或证据出错。单门准入只判这一份 Q0 或 Q1 回执；`shot_handoff` 的 `formal_eligible` 则是候选交接准入，要求 M0 ready、正式候选、Q0/Q1 都通过且同候选/场景签名/源片/镜头表/覆盖/渲染绑定均一致。需要自动化严格准入时，使用 `shot_handoff.py handoff.json --strict-candidate SHOT_ID CANDIDATE_ID`，只检查指定候选；其他候选通过不能替它通过。读取回执的 `record_validation`、`candidate_evidence_status`、`verdict`、`hard_block`、`formal_eligibility`、coverage、签名和媒体哈希。最终逐镜视觉签收仍只由用户完成。

## 依据与迁移范围

CVAT 的[公开导出实现](https://github.com/cvat-ai/cvat/blob/develop/cvat/apps/dataset_manager/formats/cvat.py)分轨保存可见性，区分遮挡和出画。HOTA [作者论文](https://arxiv.org/abs/2009.07736)和 [TrackEval 实现](https://github.com/JonathonLuiten/TrackEval/blob/master/trackeval/metrics/hota.py)把检出与身份关联分开衡量。本技能借用的是“帧覆盖和人物身份覆盖应当分别核验”的结构，没有采用 HOTA 数值、自动检测或数据集精度作为白模通过标准。多人表演与动作观察实例另见 references/character-observation-practice.md。


## 紧凑帧包和存储回执（2.7.0）

- `scene_state.py --archive` 写入 BMSTATE/1：规范 JSON 每帧单独 zlib 压缩、内容块校验、帧序校验、源 Blend 与外部图片/库身份、工具哈希、动态曝光摘要。其逻辑 `scene_signature` 与旧 JSON 状态对象一致，独立文件校验值另记。旧 JSON 默认路径、协议和哈希保持原样。只有经验证 `.part` 的完整帧块才复用；不完整尾块会在同一受锁归档中重算，不匹配的身份停止。现有 `.partial`、`.writing` 或审核文件由操作者检查，不自动删。
- 正式审核仍自包含候选证据。归档包将 `scene-state.bms` 和 `shots.json` 分块复制/写时复制，按工作空间估算证据和峰值，启用跨进程写锁。审核目录需为空；中断文件不被悄悄抹去。
- `--compact-frames` 是明确 opt-in，仅与绑定候选和原视频解码兼用。每帧只存一份原生上下对照 PNG，并有身份锁定的逐帧日志和原子帧写入。验证会重新解码原片和候选视频，比较两个 RGB 面板、数量和尺寸。准备时核查 PTS，回读时绑定原视频哈希。中断后按已提交帧哈希重用；孤立帧先逐像素核对；身份变更拒绝续接。不得从紧凑包推断它通过视觉审核。
- 空间估算上限按四个 RGB 画面（两张单图和一张双面板）或一份双面板证据的近无压缩容量估算，另要求 15% 可用空间余量。`--max-peak-gb` 限制预估峰值，紧凑模式另对 PNG 和打包附件执行累计预算检查。日志、文件系统开销和元数据应另留余量。额外使用 FFmpeg 解码不改变源视频和审核判词。
- `production_checks.py` 提供冻结文件、盲审映射、哈希、评分时序、碰撞阳性对照与闭合网格点内判断；`render_cache.py` 只有显式逐帧依赖可用时才跨候选复用，D0 始终执行两次独立渲染。
