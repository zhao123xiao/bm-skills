# 测绘失败台账：Ocean Piano v04/v05 的可执行防错规则

- 日期：2026-11-21（Asia/Shanghai）
- 范围：仅把 v04/v05 中真实发生并有落盘证据的问题转成通用操作门；不是视频测量、Q0签收或场景制作。
- 源视频 SHA-256：`728f1962b4bf261a11a7883cfd62283bdaeb54ca3d7f3ad8d0d2e99e03b402ad`。
- 旧版不可变：本记录副本位于 `/mnt/d/3D-test/whitebox-skill-work/ocean-piano-11/measurements-v06/knowledge/measurement-failure-ledger-20261121.md`；不得写回或重建 v02–v05。以下证据路径均为绝对路径，回归命令只读证据。
- 术语：source index 是零基解码帧索引。数字只是该源片的实际观测，不可移作通用阈值。


> **Q0 术语兼容说明（Skill 1.3.0）**：本文中的 `Q0_pass`、M0/validator 状态均是 2026-11-21 历史项目快照的字段语义，用来回归当时测绘失败，不能当作 1.3.0 当前 gate 定义。当前建模前门为 M0；当前 Q0 是建成环境/相机/资产/光影与原视频的逐帧场景审核，见 `q0-q1-review.md`。本台账保留历史证据，不重写。

## 1. 同帧重叠不等于留出验证

- **Failure signature：** 两个 fragment 在同一组注册帧/同一批点上相交；报告把这些公共帧、公共点或其重投影误差当作独立跨片段验证。
- **Bad claim：**“同帧有重叠/同点拟合得好，所以 fragment 已留出验证并可合并。”
- **Required evidence：**按身份分离训练与留出点，且测试视图不得参与注册/解算；记录训练与测试ID、帧、两侧原生像素误差。单独列出共享注册帧只作为连通/候选证据。
- **Fail-closed action：**无真正独立留出则标 `overlap_only`/`not_validated`；不宣称跨片段相机、尺度或几何通过，不据此合并。
- **实际证据：**`measurements-v04/S02/result.json` SHA-256 `eaa0a715e53125a40aff77711776174aee94fcc24a8beade9dab43540d38660d`：S02 fragment 0 与 2 在索引 `[174,176,178,180,182,184,186,188,189]` 有9个共同注册帧，199个共同点观测；报告明确 `same_frame_holdout_validation: none`。两侧 focal 分别约9186.74与23915.80原生像素，相对差1.6033。仅同帧重叠不能作为测试集。v04 独立审计 `measurements-v04/reports/fragment-heldout-audit.json` SHA-256 `4dd8c04ad0ef27b4d77f1dcfd53afe330da7c38d425fab12a3446497d7b2c281`，记录了独立ID/视图切分与留出迁移误差。
- **Regression：**`python3 /mnt/d/3D-test/whitebox-plugin/skill/bm-skills/tools/measurement_failure_ledger_selfcheck.py --project /mnt/d/3D-test/whitebox-skill-work/ocean-piano-11`

## 2. 独立 fragment gauge/K 不可平均，Sim(3) 也不能掩盖

- **Failure signature：**各 fragment 各自解出内参/焦距、相机位姿和任意尺度；用均值、全局缩放或 Sim(3) 对齐训练点后，宣称全片统一空间成立。
- **Bad claim：**“Sim(3) 残差小/平均 focal 后看起来连上，所以统一相机和尺度通过。”
- **Required evidence：**先说明 gauge 可观测条件；用未参加对齐的身份点和视图做跨 fragment transfer；报告平移/旋转/尺度、投影误差分布、正深度及几何留出。K 必须由可识别模型和独立观测支持，不做均值。
- **Fail-closed action：**保留 fragment 独立坐标系及 K，状态 `unresolved_gauge`；禁止平均 focal、任意缩放拼接、把 Sim(3) 训练残差写成验证结论。
- **实际证据：**v04 `measurements-v04/S02/result.json` 同上：9共同注册帧但无同帧留出，focal差1.6033；仅训练诊断 Sim(3) 的残差不能替代留出。v05 `measurements-v05/joint-camera/S01-0to1/result.json`：15训练 ties、2留出 ties；调整后 ties p50=627.98 px、p95=838.78 px，留出 p95=120.23 px。`measurements-v05/gate/room-review.json` SHA-256 `cb169fa0b1bcf737c2936eff03159307af05b57b204663af8057a41f51384d2e` 对 S01/S02 均拒绝 release，并记载 S02 在164→166无 room gauge、只剩两个连通分量。
- **Regression：**同上；自检验证同帧 overlap 不得被算作 held-out、fragment focal 不能平均，且项目快照确有高误差反例。

## 3. LK/光流/SIFT/深度/分割质量不是实体边界或3D真值

- **Failure signature：**跟踪器 forward-backward error 小、特征匹配/重投影好、深度图完整、分割 mask 稳定，便直接把像素边缘当实体轮廓、把局部轨迹当建筑控制网或把相对深度当米制真值。
- **Bad claim：**“模型质量/跟踪质量很高，因此轮廓/身份/深度/体积正确。”
- **Required evidence：**逐项说明语义身份及遮挡；原生分辨率人工/独立标注边界、独立视角和留出几何；深度模型/权重、投影设置、有效区域与尺度属性；区分可见表面和被遮挡实体。
- **Fail-closed action：**这些结果只作候选、可见表面先验或局部一致性诊断。不得自动晋升为实体外边界、稳定3D轨迹、米制尺寸或体积；未知处保留 null。
- **实际证据：**v05 `measurements-v05/S03/adjacent-mask-audit/result.json`：39个相邻对中，只有10对实际有逐帧建筑种子，视觉可采纳仅202→203（1/39），满足空间留出规则0/39；例如 S03 210→211 的 LK forward-backward error 为0.01 px，但只用于短段局部一致性；这不能证明实体语义、被遮挡结构或稳定全镜3D轨迹。`measurements-v05/depth-fields/result.json` 记录 MoGe2 使用 `apply_metric_scale=false`、每帧独立；S01/S02/S03 预测 HFOV 中位数约51.17°/59.91°/70.19°，不是相机/米制真值。`measurements-v05/reports/mask-triage-summary.json` SHA-256 `4ff084735332bea2e8333913bf0705728ac9f47603b397ca93d41eafb04c76df`：种子分类为粗可见 footprint 15、可见部件49、拒用31；钢琴 bounded masks 为粗 footprint 33、局部12、拒用35。v04 的 fragment 留出审计 SHA-256见规则1；图像特征质量不能替代语义独立留出。
- **Regression：**同上；S03 `pair_count=39` 必须与 `visually_admissible_seed_pairs=1`、空间留出通过=0分开核验。

## 4. 95% 分母逐镜去重；unknown 不等于 offscreen

- **Failure signature：**用检测/轨迹行数作资产数；每个角点、身体部位或重复轨迹重复计实例；把 unknown 当不存在/离屏并从分母删掉；跨镜汇总让容易镜头补偿困难镜头。
- **Bad claim：**“覆盖率达到95%，因为表里有95%的行/点；未看到的都算离屏。”
- **Required evidence：**每镜独立建立 canonical instance ID 与 legacy alias/组件映射，按物理实例去重；列出帧×适用资产投影候选分母、去重规则、逐项排除理由和证据。仅独立证实不适用、offscreen 或完全遮挡可从适用分母排除；unknown 必须留在分母且不进分子。时间、空间、投影三种分母分别报，95%按每镜整数 ceil，镜间不互补。
- **Fail-closed action：**unknown 留 null，留在候选分母并阻断该维度通过；不得把缺失观测重标 offscreen，不得用高行数/同资产多轨迹补覆盖率。
- **实际证据：**`measurements-v05/gate/policy-95.json` SHA-256 `350bea7b0dfe4df74394501a251c0e640277752a728c52f51bb5115629e780bb`：明确每镜至少95%、整数 ceil；空间按实例计而非头角/轨迹；投影初始为所有候选对，只有独立证据的 non-applicable/offscreen/fully occluded 才可排除，unknown 不删不计。S02 `measurements-v05/assets-S02/result.json` 报80帧中400个资产-帧对 unknown、其他资产存在/投影复核0；这不是“400个离屏”。
- **Regression：**自检含正反例：同镜重复 alias/track 只计一个实例；明确 unknown 留分母；只有带证据的 offscreen 才排除；跨镜不得聚合。运行命令同规则1。

## 5. S03 遮挡种子稀疏：39个相邻对不是39次通过

- **Failure signature：**把窗口枚举得到的相邻对数量当作成功几何估计数量或全镜轨迹连续性。
- **Bad claim：**“S03有39相邻对，因此39对都验证通过/可用作建筑轨迹。”
- **Required evidence：**逐对记录是否有该帧可见建筑种子、身份复核、遮挡、特征点/空间留出是否满足及失败原因；报告分子/分母和可采纳样本帧号。
- **Fail-closed action：**只能把通过身份与独立空间留出的对子计入成功。稀疏时标 coverage-limited，不拟合全镜房间轨迹，不外推到无种子帧。
- **实际证据：**`measurements-v05/S03/adjacent-mask-audit/result.json`（项目路径）：39对；有帧特定建筑种子10对；视觉可采纳202→203仅1对；满足 unchanged spatial holdout 的0对。S03汇总 `measurements-v05/gate/room-review.json` SHA-256见规则2，结论 `no_validated_room_trajectory`。
- **Regression：**自检断言 `pair_count == 39`、`seed_test == 10`、`admissible == [[202,203]]`、`spatial_holdout == []`；无论循环枚举多少对，成功数都来自 admissible/holdout 列表而非 pair_count。

## 6. S02 f175 的另一盏灯不接到 f131–164 主吊灯

- **Failure signature：**同类亮灯具在主吊灯离画后出现，按视觉类别/近邻位置把实例轨迹跨出画边界接续。
- **Bad claim：**“f175 的灯就是 f131–164 那盏吊灯的延续。”
- **Required evidence：**帧绑定的实例身份线索、原生像素对照、运动/遮挡拓扑连续性；出画后的重复实例默认新候选，必须有独立身份依据才能合并。
- **Fail-closed action：**保持不同 canonical instance/未关联状态。不得将 f175 的面积、轨迹或可见性回填给 `FIX-CHANDELIER-S02-001`。
- **实际证据：**`measurements-v05/assets-S02/chandelier/result.json`：主实例直接接触可见范围131–164，165已由左边缘出画；明示 f166–169/f175 右侧灯具不分配为同一实例。`per_frame.jsonl` 哈希绑定本帧源图且 identity_note 明确排除 f175；131行的 asset ID 为 `FIX-CHANDELIER-S02-001`。
- **Regression：**自检读取 result 与 per-frame JSONL，检查范围131–164以及 `f175` exclusion 文本；正例保持主实例，反例禁止因类别相同自动接轨。

## 7. 官方 as_validate 结构失败不能由 project gate 覆盖

- **Failure signature：**项目自定义比例/门禁结果看起来满足，便忽略官方 Schema/结构校验非零退出码；或者把 profile 自身有效误写成资产数据通过。
- **Bad claim：**“自定义95% gate通过，所以官方 validator exit=1 可以忽略。”
- **Required evidence：**保存准确命令、退出码、validator SHA、所有输入 SHA、原始日志；分别报告 profile schema、资产/帧结构、独立项目门禁。确认 CLI 提前失败与 project_gate 并行检查的语义。
- **Fail-closed action：**官方 validator 非零即阻断相应发布/门禁；项目 gate 不能豁免结构错误。修正数据或契约后重跑官方命令；不得改 validator 或静默吞错。
- **实际证据：**`measurements-v05/reports/official-validator.json` SHA-256 `5393a793ae18821cb4f0b3ba5b66bb020f36dba853081cc541e11b854701132d`：官方 `as_validate.py` exit=1；validator SHA `1f62d52d499b962b48140fe4f024adca6c7be65151c63c5da51839ccaf65662f`；profile schema error为0，但 assets 中 null 的 confidence/dims/pose/area/volume及空 evidence_frames 触发结构问题；另有9项 AS-28 项目门失败，observed均为0，release_allowed=false。`official-as-validate.log` 是原始日志。不能以 profile schema pass 覆盖资产结构失败。
- **Regression：**自检正例要求 exit 0 才无此阻断；反例使用本次记录的 exit 1 必须返回“blocked”。不会调用/修改 as_validate，只读取其记录。

## 8. UI、工作台图、哈希完整性与Q0视觉/空间状态分开

- **Failure signature：**工作台页面可打开、截图/图集生成成功、帧哈希一致或视频帧数完整，就宣布资产边界、房间尺度、Q0/视觉通过。
- **Bad claim：**“UI/build/hash pass ⇒ Q0 spatial/visual pass。”
- **Required evidence：**分别保存 source/frame lineage 与像素/hash完整性、逐资产原生边界/身份/误差、统一空间坐标与独立验证、官方 validator、Q0状态、AI最终源片-渲染全帧审阅和用户视觉签收；不得跨维度代替。
- **Fail-closed action：**将 UI/帧完整性记为完整性或工具可用性子项；Q0/技术门/最终视觉状态独立读取。任何缺少空间证据均不得晋升；未知状态保留 `not_started`/`pending`。
- **实际证据：**`measurements-v05/reports/ui-build.log` SHA-256 `f3861936374367c0ea7b365f6d7ad59ec7ee022a9b65c796f49107c2e646c11d` 仅记 `rendered 230 record/overlay/depth pairs`。`/mnt/d/3D-test/whitebox-skill-work/ocean-piano-11/measurements-v05/reports/q0-status.json` 显示 input integrity/profile schema pass，但 `Q0_pass=false`、technical_pass=false、may_proceed=false、环境未建、最终逐帧review未开始、visual pass pending user review。源完整性不是空间真实性。
- **Regression：**自检验证这些状态字段互不覆盖；即使 `input_integrity=pass`，`Q0_pass=false`、`technical_pass=false`、`visual_pass=pending_user_review` 必须保留。

## 最小回归命令

```bash
python3 /mnt/d/3D-test/whitebox-plugin/skill/bm-skills/tools/measurement_failure_ledger_selfcheck.py \
  --project /mnt/d/3D-test/whitebox-skill-work/ocean-piano-11
```

脚本包含纯内存正反例，并只读所列 JSON/日志快照；不执行视频测量、不更改 `as_validate.py`、不生成项目工件。正例验证规则拒绝错误结论；反例验证有问题的 claim 会被拦截。任何历史证据路径或数值发生变化都应先复核源 SHA，再更新台账，不要静默改写历史结论。
