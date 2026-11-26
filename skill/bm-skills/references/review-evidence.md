# 独立返修判词与证据索引

用这条流程复查动作、遮挡或灯影的局部试修。统筹冻结审核人实际看到的对照板、标注和裁图。审核人先写判词，统筹锁定判词字节后再解盲。全帧 Q0/Q1 另走 `references/candidate-review.md`。

## 三种记录放在哪里

| 标识 | 文件位置与用途 | 谁校验 |
|---|---|---|
| `bm-review-evidence/1` | 正式候选 `manifest.json` 中的 `review_contract.evidence_bundle` 标记。对应候选包自身的场景快照、镜头表以及 Q1 人物范围 | `frame_review.py validate --require-pass` |
| `bm-review-evidence-bundle/1.0` | 独立返修材料目录中的 `evidence-manifest.json` 和 `objects/`。每一项有标签、对象路径、媒体类型、大小和 SHA-256 | `review_evidence.py verify`。结构规范见 `schemas/review-evidence-bundle.schema.json` |
| `bm-review-verdict/1.0`、`bm-review-index/1.0` | 案卷根目录的 `verdicts/*.json` 保存审核意见和它引用的清单 SHA。根目录的 `review-index.json` 固定每份判词的路径和字节 SHA | `review_evidence.py index` 与 `verify-all`。见 `schemas/review-verdict.schema.json`、`schemas/review-index.schema.json` |

正式逐帧 `reviews.json` 继续使用 `bm-ai-frame-review/1.2` 的五个根字段。把独立返修的 `verdict_id`、`evidence_manifest_sha256` 等写在 `verdicts/`。两个证据协议各有独立入口，名称中的 `1` 与 `1.0` 也分别属于已有格式。

下列示例中 `python` 指装有项目依赖的解释器。本机 Windows PowerShell 可用 `py -3.12` 替代，WSL 可用 `python3.12`。

## 1. 统筹冻结材料

下列命令从 Skill 根目录执行。例中 `case/` 是一个新的返修案卷，`case/verdicts/` 是与 `case/evidence/` 并列的目录。源片或候选包里已冻结的全帧对照可按原协议核对。只给审核人匿名输入和所需的标签对应表，把可辨认版本的工作文件名预先匿名化，把 X/Y 密钥保存在审核人收不到的目录。

```sh
python tools/review_evidence.py freeze --out case/evidence/arm-r01 --file board=board.png --file sleeve=sleeve.png
```

记下输出的 `manifest_sha256`，将它与本次实际交给审核人的封存副本一起移交。工作图随后可以继续编辑。重新裁图、重画边线或更换视频段时，给新材料起新的目录名。

## 2. 审核人保存判词

在 `case/verdicts/` 新建 `arm-r01-a.json`。下面是字段示意，替换其中的大写占位值，使用实际审核时间、身份、判据和观察。“无法区分”是有效结论。

```json
{
  "protocol": "bm-review-verdict/1.0",
  "review_id": "s03-arm",
  "verdict_id": "r01-a",
  "reviewer": "实际审核人标识",
  "reviewed_at": "2026-11-25T10:00:00+08:00",
  "evidence_bundle": "evidence/arm-r01",
  "evidence_manifest_sha256": "FREEZE_MANIFEST_SHA256",
  "cited_inputs": {"sleeve": "SHA256_WRITTEN_BY_REVIEWER"},
  "outcome": "无法区分",
  "rationale": "记录原片位置、版本差异、最坏帧与遮挡的不确定性。"
}
```

`evidence_bundle` 是相对案卷根目录的路径。`cited_inputs` 是可选的“标签 → 审核人引用的对象 SHA”映射。若原判词曾逐项引用 SHA，转录时逐项保留那些值。解盲后重算的同名工作图 SHA 不能用来补旧引用。新判词始终另存，`(review_id, verdict_id)` 在索引中唯一。两份独立意见可以引用同一材料。确有替代决定时，新判词可带 `supersedes`，写被替代的同一 review 下的 `verdict_id`、`verdict_sha256` 与 `reason`。两份原件都留存，申请阶段的 `pending` 文件按当时状态保存。

转录历史 Markdown 时另存原件，并用 `original_verdict` 的 `path`（相对于案卷根）和 `sha256` 绑定原文。如果历史判词只留下日期，可把 `reviewed_at` 写为 `null` 并绑定原件。数字摘要统一写小写。批量核验也会重读该原文的字节。

## 3. 统筹建索引，交接时批量回读

```sh
python tools/review_evidence.py index --out case/review-index.json
python tools/review_evidence.py verify-all --index case/review-index.json --index-sha256 INDEX_SHA256_FROM_ISSUANCE
```

`index` 检查 `verdicts/` 中每一份判词、每个证据清单及其实际对象字节，全部匹配后创建索引。把返回的 `index_sha256` 写到独立的交接回执。解盲记录引用已锁定的判词 SHA。新判词加入后，另存 `review-index-r02.json`。`verify-all` 会检查所选索引是否覆盖案卷当前的全部判词，逐项列出缺件或哈希错误。要回看旧快照当时的完整性，使用当时的案卷副本。

本地排查可省略 `--index-sha256` 以检查文件之间是否一致。正式交接从可信回执取索引 SHA。若只回读一个旧封存包，使用 `verify --bundle case/evidence/arm-r01 --manifest-sha256 FREEZE_MANIFEST_SHA256`。`freeze/verify` 可用 Python 标准库运行，建索引和批量核验需要项目声明的 `jsonschema` 依赖。退出 0 表示所查引用完整，退出 2 时根据输出定位缺件。无胜者的试修同样可以具有完整证据。局部判断由审核人给出，整片 `visual_pass` 由用户签收。

内容摘要和字节数沿用 [OCI descriptor](https://github.com/opencontainers/image-spec/blob/v1.1.0/descriptor.md) 的设计。实体、活动和审核人之间的引用关系可参见 [W3C PROV-DM](https://www.w3.org/TR/prov-dm/)。
