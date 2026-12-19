# 项目规范的知识库语义检索

2.9 不把单片经验、固定分数或某台机器的资产规范写进技能默认值。开始制作前，Agent 根据当前任务提出语义问题，从获准的白模经验库检索相关规则、反例和适用边界，再由模型临时综合当前项目的操作口径。

## 运行顺序

1. 先锁定当前项目的源视频、目标范围、角色资产、验收原件和可用运行环境。
2. 对每个需要决策的主题单独检索。主题包括测绘误差、相机解算、角色来源、灯光阈值、接触、交付范围和失败处置。不要用一个泛查询覆盖全部主题。
3. 只采纳带有适用范围、来源说明和失败边界的结果。项目记录、历史样片、研究候选和现行方法分开阅读。
4. 模型输出临时综合结论。必须列出采用的规则、冲突、未决项、假设、需要用户决定的事项和下一步证据。模型可直接比较召回结果，不需要用户指定唯一文档，也不将单篇文档 ID 固定为未来项目规则。不得用检索排名或日期代替适用性判断。
5. 将查询主题、检索时间、结果摘要哈希、模型综合结论和用户决定放进项目回执。正式 Q0/Q1 回执还绑定源视频 SHA-256、镜头表 SHA-256、审核门、每个相对量化指标的名称、容差、单位和依据。正式审核包保存回执原始字节及 SHA-256。文档 ID 可作为审计元数据，但不作为规则选择依据或后续项目输入。
6. 发生冲突、结果不足或无法确认适用范围时停止正式门，写 `unknown` 并向用户提问。准备阶段和验证阶段均以退出码 3 表示这种阻断。知识库不可用则不能生成正式回执，不得用历史缓存规则补位。损坏、篡改或候选身份不匹配使用退出码 2。
7. Q0 的每条相对误差都必须声明指标名称、单位、依据和容差，并与已绑定回执中的同名同单位项目一致。技能不提供默认百分比容差。纯定性或绝对测量观察不需要相对容差。Q1 不套用 Q0 场景指标规则。

## 规则边界

- 语义检索不能改写用户当前明确要求。
- 知识库经验不能替代当前源片测量、原生帧、Blender 复开或 Q0/Q1 审核。
- 评分阈值、平均分门、低分诊断条件和相对基线均须由当前项目的语义检索与用户决定确定。历史项目中的阈值只保留在对应项目知识库，不写入技能文档或新项目默认值。
- 屏幕字幕、UI、贴纸和爆炸字样等二维叠加层默认不建模进 3D 场景，也不计入场景相似评分。只有当前项目语义检索与用户决定明确批准时才作例外。若无法判断画面元素属于世界空间物体还是屏幕叠加，标 `unknown` 并询问，不得自动屏蔽。
- 检索结果不授予 `visual_pass`，也不产生角色、相机、灯光或几何的自动修改。
- 知识库不可用时，不能假装已有项目规范。只执行不依赖规范检索的输入锁定与安全检查，或向用户请求配置。

## 推荐的临时回执字段

```json
{
  "protocol": "bm-policy-retrieval/1",
  "retrieval_state": "complete",
  "query_topics": ["lighting threshold", "delivery scope"],
  "retrieved_at": "<UTC>",
  "retrieval_summary_hashes": ["<sha256>"],
  "synthesis": [{
    "topic": "lighting threshold",
    "applicability": "current project / unknown",
    "decision": "<temporary synthesis>",
    "conflicts": [],
    "assumptions": [],
    "user_decision_required": false
  }],
  "unknowns": [],
  "visual_pass": "user_only",
  "project_binding": {
    "source_video_sha256": "<source SHA-256>",
    "shots_sha256": "<shots.json SHA-256>"
  },
  "gate_decisions": [{
    "gate": "Q0_scene",
    "applicability": "current project",
    "decision": "<temporary synthesized review rule>",
    "conflicts": [],
    "user_decision_required": false,
    "relative_tolerances": [{
      "name": "<measurement name>",
      "tolerance_pct": 0,
      "unit": "<unit>",
      "basis": "<retrieval and synthesis basis>"
    }]
  }]
}
```

正式 Q0/Q1 使用 `frame_review.py prepare --formal --policy-receipt <receipt.json>`。只有 SHA、源片和镜头表均匹配的回执才会被原样纳入候选包。正式验证会再次校验该回执和所有 Q0 相对容差。这里的查询回执服务于当前项目的可追溯性。下一个项目必须重新检索，不得把本回执当成全局配置。语义回执与审核数据均不授予视觉通过。
