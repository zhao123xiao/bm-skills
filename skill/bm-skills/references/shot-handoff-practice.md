# 镜头候选交接与续工

`tools/shot_handoff.py <handoff.json>` 只读输入并向 stdout 输出逐镜摘要；不写制作状态，不访问或修改 `.blend` 工程。输入可把回执内嵌，也可在 `receipts.Q0` / `receipts.Q1` 填回执 JSON 路径；相对路径从 `handoff.json` 所在目录解析。

普通盘点调用的退出码只说明摘要是否成功生成；派工和资格必须读取 JSON 中逐镜的 `formal_eligible` 与 `issues`。正式自动化可指定 `--strict-candidate SHOT_ID CANDIDATE_ID`：摘要仍完整输出，但只有该镜该候选正式合格才返回 0；未找到、重复或不合格返回 3，输入/读取异常返回 2。其他候选的通过不能掩盖指定候选失败。

## 输入约定

根对象必须包含 64 位哈希 `source_video_sha256`、`shots_sha256` 和 `shots`。每镜包含 `shot_id`、正整数 `frames_expected`、`m0.status`、`m0.blockers`、`tasks` 和 `candidates`。正式资格只接受显式 `m0.status: "ready"`，缺失状态显示为 `unknown` 并阻断；未解决 blocker 也阻断。阻断项用 `resolved: false` 及明确的 `blocks: [task_id]` 表示；工具只冻结列出的工作，并递归冻结依赖这些工作的任务。未受影响任务仍可派工。任务可写 `owner` 与 `depends_on`。

候选字段为 `candidate_id`、`parent_candidate_id`（可选）、`kind`（`preview` 或 `formal`）、`parent_project`、`scene_file`、`camera_id`、`scene_signature`、`review_render_sha256: {"Q0": ..., "Q1": ...}` 和 `receipts`。两个登记值分别绑定该候选每道审核实际使用的白模视频。`scene_signature` 应由上游对实际场景和实际机位状态共同计算；本工具不打开 Blender，也不自行声称签名真实。仅 Q0 可沿 `parent_candidate_id` 显式父链复用；父候选必须出现在该镜候选清单中，且链上签名必须与当前候选相同。Q1 必须精确属于当前 `candidate_id`，不能复用父候选动作审核，即使场景签名相同。相机变更会改变签名，因此旧机位 Q0 不会被带到新机位候选。预览候选可保留在摘要中，但绝不因此成为正式候选。

正式回执必须完整包含 `protocol="bm-ai-frame-review/1.2"`、`candidate_id`、`scene_signature`、`review_gate`、`verdict`、`hard_block`、`coverage`、`frames_expected`、`frames_reviewed`、`source_video_sha256`、`shots_sha256`、`whitebox_video_sha256`、`manifest_sha256`。Q1 另需 `actor_scope_sha256`。各 SHA-256 必须为 64 位十六进制。两门的源片哈希、镜头表哈希、场景签名、coverage 和帧数必须与输入及彼此一致，且帧数全覆盖。每门回执的 `whitebox_video_sha256` 还必须等于候选在 `review_render_sha256` 中登记的该门哈希；因此相同帧数不能掩盖切点变化或取错渲染版本。两门 render 哈希和 manifest 哈希允许彼此不同。仅 Q0 回执 candidate ID 可匹配当前候选或显式同签名父候选；Q1 必须精确匹配当前候选。Q1 角色范围哈希只作范围身份记录，不由摘要工具解码。

新验证回执必须有 `record_validation: "passed"`、`candidate_evidence_status: "verified"` 和有效 `scene_state_file_sha256`；其 `formal_eligibility` 若明确为 `ineligible`，即使其它字段看似通过也阻断。1.6.0 旧回执仍按旧 `candidate_evidence_verified: true` 及其哈希字段读取。老候选补交锁定的快照和镜头表后重新读取；不修改历史回执。

只有 `pass_within_tolerance` 与 `pass_with_predictions` 可作为单门通过结论。`needs_repair` 会返回 Q0 到场景/机位、Q1 到角色的返修路由，并携带 Q1 的 `actor_scope_sha256`；其余结论保持阻断。单门资格只描述该门的回执；`formal_eligible` 是更后续的候选交接阶段，还要求 M0 ready、候选 kind 为 formal、Q0/Q1 成对且现有身份、签名、哈希和覆盖条件全部一致。旧版回执可读作历史兼容信息，但不升级为正式资格。操作系统退出码不作为审核结果输入或通过条件，严格指定候选调用除外，其退出码 3 仅表示该候选不合格或不存在。

## 公开实践依据

- Blender Studio 的制作流程采用版本化资产、Shot 对资产的引用、任务输出集合、预览发布与后续正式渲染审核；活跃、暂存和沙盒发布有不同可用范围。它还展示了随剪辑更新镜头时长、把新发布放回剪辑上下文检查的流程。来源：[Blender Studio Workflow](https://studio.blender.org/tools/pipeline/workflow)、[Asset Pipeline](https://studio.blender.org/tools/addons/asset_pipeline)、[Expo Manager Shot](https://studio.blender.org/tools/addons/expo-manager/shot)。
- Flamenco 将 Job 与 Task 分层记录，定义 queued/active/completed/failed 等状态；`completed` 只表示任务执行成功。这支持把执行状态与视觉审核结论分开。来源：[Flamenco Jobs, Tasks, and Commands](https://flamenco.blender.org/usage/jobs-tasks-commands/)。
- Kitsu 将预览 revision 与具体任务、评论及任务状态关联，可在一条 revision 上附多个预览文件，并通过评论/状态承接反馈。来源：[Kitsu Publishing](https://kitsu.cg-wire.com/guides/review-publishing/publish/)、[Kitsu Review & Publishing](https://kitsu.cg-wire.com/guides/review-publishing/)。
- OpenTimelineIO 文档记载了 Pixar《Coco》《Incredibles 2》制作中的用例：将动画/VFX 镜头 relink 到最新渲染以便在当前剪辑中预览。来源：[Conform New Renders Into The Cut](https://opentimelineio.readthedocs.io/en/v0.14/use-cases/conform-new-renders-into-cut.html)。

这些一手资料提供可查的流程实例；候选签名共用、双门同候选约束和 M0 按工作范围冻结，是本项目为衔接审核协议而采用的本地规则。
