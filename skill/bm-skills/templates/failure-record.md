# 故障记录模板

> 用法：复制本文件到项目目录，每条失败一份（或合并成一份台账，每条一节）。
> 写完必须同步更新 `references/signature-index.json`，否则记录视为未完成。
> 填写要求见 `references/failure-record.md`。**没有哈希的证据不算证据。**

---

## F-YYYYMMDD-NN ＜一句话标题＞

- **domain**：`survey | scene | camera | action | lighting | delivery`
- **signature_key**：`<domain>.<kebab-symptom>`
- **项目 / 源**：`<project>` / 源视频 SHA-256 `<>` / 源帧 `f000000`–`f000000`
- **首次发现**：YYYY-MM-DD
- **recurrence**：1
- **status**：`open | fixed | wontfix | retired`

### Failure signature（看到什么）

> 一句话，可被机器或人据以匹配。写症状，不写原因。避免"可能""疑似"。

### Bad claim（当时说错了什么）

> "…"（引用当时的原话，带出处：哪份报告/哪条消息）

### Required evidence（要说那句话，必须先拿出什么）

1. …
2. …
3. …

### Fail-closed action（拿不出证据时怎么办）

> 标注 `<状态值>`；该维度**不得** pass；`unknown` 不得写成 pass；阻断哪一道门。

### 实际证据

| 路径 | SHA-256 |
|---|---|
| … | … |

### Regression

```bash
py -3.12 <工具> <参数>
```

- 正例：… → 返回 `pass / 拒绝错误结论`
- 反例：… → 返回 `fail / 拦截该 claim`

### Linked rules

- `linked_rules`：`[<rule_id>]`（不存在于 `rule-source-registry.json` 的 id 一律不填）
- `link_status`：`linked | unlinked`

### 备注（可选）

- 与哪条原件条款相关：
- 是否达到升级判据（FR-10）：
- 提议的规则编号与 basis（仅提议，未获批前不改 registry 的 `authoritative_status`）：

---

## 巡检清单（每轮结束时回答）

- [ ] 本轮新增了哪些 `signature_key`？
- [ ] 哪些 key 的 `recurrence` 变了？
- [ ] 有没有 key 达到 `recurrence >= 3` 但还没提议升级？
- [ ] 有没有 `linked_rules` 指向不存在的规则？
- [ ] 索引与台账是否一致（条数、key、项目）？