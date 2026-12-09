# 故障记录与反哺：从一次失败到一条规则

**本文解决的问题**：现有台账（`measurement-failure-ledger-20261121.md`）的质量很高，但它**只覆盖测绘域**，而且是**按项目**写的。于是：

1. 场景、相机、动作、光影四个域出了问题，没有同等强度的记录格式；
2. 同一个症状在第二个项目复发时，没有任何地方会告诉你"这以前出过"；
3. 记录了 8 条失败、登记了 30 条规则，但两者**互不连通**——不知道哪条失败该触发哪条规则，也不知道某条规则是否还活着。

本文给出：**统一记录格式 + 跨项目签名索引 + 规则互链 + 生命周期**。它是"反哺回路"的骨架。

**状态**：候选流程（`basis: internal_process_proposal`）。第一次试用前，老台账与老 registry 保持**不可变**——不重写、不迁移、不改判词。新记录只增量追加。

---

## 1 一条记录必须有的十个字段

前六段沿用现有台账的写法（**不要改**，它已经被证明好用）：

| # | 字段 | 要求 |
|---|---|---|
| 1 | **Failure signature** | 可被机器/人匹配的**症状**描述。写"看到什么"，不写"为什么" |
| 2 | **Bad claim** | 当时代错的**结论原话**。必须是能引用的句子，不是转述 |
| 3 | **Required evidence** | 要说出那句话，**必须先拿出什么**。逐条列 |
| 4 | **Fail-closed action** | 拿不出证据时怎么降级/阻断。给状态值，不给"注意一下" |
| 5 | **实际证据** | 路径 + SHA-256。**没有哈希的证据不算证据** |
| 6 | **Regression** | 可执行的回归命令 + 正例 + 反例。没有回归的规则不算规则 |

新增四个横切字段：

| # | 字段 | 取值 | 作用 |
|---|---|---|---|
| 7 | `domain` | `survey / scene / camera / action / lighting / delivery` | 分域检索 |
| 8 | `signature_key` | `<domain>.<kebab-symptom>` | **跨项目聚类的主键** |
| 9 | `linked_rules` | `[AS-24, C-07, …]` | 指向 `rule-source-registry.json` 的 `rule_id` |
| 10 | `status` / `recurrence` / `first_seen` | `open / fixed / wontfix / retired`；整数；日期 | 生命周期 |

---

## 2 `signature_key` 是这套东西能不能用的关键

**FR-01**：`signature_key` 必须是**稳定键名**，不是句子。

```
camera.dolly-zoom-misclassified
action.foot-slide-in-contact-window
scene.scale-hidden-by-camera-move
lighting.shadow-direction-flipped
survey.same-frame-overlap-as-holdout
```

规则：
- 全小写、点分隔、短横连词、**不含数字与版本号**；
- **一个 key 只对应一个症状**。症状不同就换 key，不要"差不多就复用"；
- key 一旦发布**不复用、不改名**（要改名就新建 key，旧 key 标 `retired`）。

**FR-02**：如果两个人对同一症状写出了不同的 key，**判索引错误**，必须合并到一个 key 并在索引里记 `aliases`。放任两套 key = 聚类失效 = 这套机制白做。

---

## 3 索引：`signature-index.json`

索引不是台账的副本，只是**指针 + 计数**：

```json
{
  "index_version": "1.0.0",
  "last_updated": "2026-12-01",
  "signatures": [
    {
      "signature_key": "survey.same-frame-overlap-as-holdout",
      "domain": "survey",
      "canonical_signature": "同一组注册帧/同一批点被当作独立跨片段验证",
      "hits": [
        { "project": "ocean-piano", "ledger": "measurement-failure-ledger-20261121.md", "rule_no": 1, "failure_id": "F-20261121-01" }
      ],
      "recurrence": 1,
      "linked_rules": ["AS-24"],
      "status": "active",
      "promote_candidate": false
    }
  ]
}
```

**FR-03**：索引条目**不得**复制证据路径与哈希（那些在台账里）。索引只回答"这个症状出过几次、都在哪、连到哪条规则"。

**FR-04**：每新增一条台账记录，必须同步更新索引，否则记录视为未完成（禁止"先记着，回头再索引"）。

---

## 4 规则互链与生命周期

### 4.1 链接方向

```
台账记录（某项目某次失败）
      │  linked_rules
      ▼
rule-source-registry.json 的 rule_id
      │  status
      ▼
正文（SKILL.md）/ references
```

**FR-05**：`linked_rules` 里的每个 id 必须**真实存在**于 registry。指向不存在的规则 = 记录无效。

**FR-06**：反向也要能查：registry 每条规则新增 `linked_failures`。两边不一致时以台账为准（台账有哈希，registry 没有）。

### 4.2 规则状态机

| 状态 | 含义 | 允许出现在正文？ |
|---|---|---|
| `active` | 有效，且在正文里展开 | 是 |
| `dormant` | 保留但正文不展开，只在 references 里 | 否（正文只留索引） |
| `retired` | 已废弃，保留历史 | 否 |

**FR-07**：`active → dormant` 的判据：**连续 5 个项目未触发，且没有新证据**。
**FR-08**：`dormant → retired` 的判据：原件条款被修订，或出现反例证明规则本身错。
**FR-09**：任何 `active → dormant` / `dormant → retired` 都必须**写理由 + 日期 + 依据**。禁止无痕删除。

**为什么必须有退役机制**：skill 只会越用越厚。没有退役，三十条规则会变三百条，最后没人敢删、也没人看得完——那时它就不再是 skill，而是档案。

---

## 5 什么时候一条失败可以升成规则

这是反哺的核心判断。现在的做法靠人记忆，容易两个极端：要么什么都升（条款膨胀），要么什么都不升（同样的错犯三次）。

**FR-10 升级判据**（满足任一即可**提议**，但不能自行生效）：

1. `recurrence >= 3`（同一 `signature_key` 在三个及以上项目/三次独立轮次出现）；
2. 该失败曾导致**交付被退**或**红线被触碰**；
3. 该失败在当前岗位上**无法被现有门禁发现**（即"漏检"而非"漏做"）。

**FR-11 升级必须走四件套**，缺一不可：

```json
{
  "rule_id": "<域前缀>-<编号>",
  "title": "<一句话>",
  "basis": "source_clause | internal_research_contract | external_implementation | internal_process_proposal | observed_failure",
  "source": { "kind": "...", "file": "...", "locator": "...", "sha256": "..." },
  "authoritative_status": "project_acceptance_rule | not_a_project_acceptance_rule | candidate_pending_user_approval",
  "project_activation": "always | requires_source_hard_clause_or_approved_video_profile | requires_user_approval"
}
```

**FR-12**：`basis` 不是 `source_clause` 的规则，`authoritative_status` **不得**是 `project_acceptance_rule`。即：**调研、外部实现、流程建议都不能自己变成验收条款**——这条只是把现有纪律（"调研只解释为什么，不构成要求"）写成了字段完整性约束。

**FR-13**：升级请求必须由**人**批准后才改 `authoritative_status`。代理可以提出、可以附证据、可以写 diff，**不得**自行把 `candidate` 改成 `project_acceptance_rule`。

---

## 6 与老台账的关系（不可变原则）

**FR-14**：`measurement-failure-ledger-20261121.md` 及其所有历史副本**保持字节不变**。新模板**不重写**它。

**FR-15**：老台账的 8 条要在索引里以 `hits` 形式登记（指向 `ledger` + `rule_no`），**不复制正文**。这样老台账仍是唯一证据源，索引只做导航。

**FR-16**：老台账里的历史字段语义（如 `Q0_pass`）保留其当时的定义，不因现在门禁改名而改写——沿用它的 Q0 术语兼容说明。

---

## 7 落地检查

**FR-17**：一轮工作结束时，必须能回答四个问题：

1. 本轮新增了哪些 `signature_key`？
2. 哪些 key 的 `recurrence` 变了？
3. 有没有 key 达到 `recurrence >= 3` 却还没被提议升级？
4. 有没有 `linked_rules` 指向不存在的规则？

四个问题任一答不上来，本轮的反哺**未完成**，不得标"流程走完"。

---

## 8 停止条件

1. 用散文写失败、没有 `signature_key` → 记录无效。
2. 记录了失败但没有回归命令 → 不算记录，只是抱怨。
3. 索引与台账不一致且未说明 → 索引作废，重建。
4. 代理自行把 `candidate` 升为 `project_acceptance_rule` → **违规**，回退并复核。
5. 为了让"规则数看起来够"而把一次性个案升成规则 → 条款膨胀，禁止。