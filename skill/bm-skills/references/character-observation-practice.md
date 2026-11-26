# Character Observation in Practice

调研日期：2026-11-23。本文用于把原片中可观察到的逐人动作证据交接给角色 blocking 与 Q1 审核；不是新增审核门，也不是动捕规格。

## 证据等级

- **A — 真实制作/流程记录：**制作团队公开的实际流程或镜头实践，能证明该做法在生产中使用过，不保证普遍适用或质量结果。
- **B — 论文/数据集与发布的标注契约：**支持其明示的标签、身份规则和评估设计，不证明影视动画流程采用该方法。
- **C — 本项目直接画面证据：**原片同一帧与 R2 渲染对照，只支持画面实际可见的结论。
- **D — 本项目技术记录：**脚本、几何或机器测量，只支持被测属性，不证明画面可读性或动作匹配。

不同来源不可拼接升级证据等级。标注 schema 或 rig 测量通过，不等于人物表演通过。

## 真实制作：Blender Studio

**原始来源与证据**

 - Blender Studio, [Animation: Shot Production Artist Guide](https://studio.blender.org/tools/artist-guide/shot-production/animation)（**A**，官方流程）。涵盖表演/意图与 acting beats 沟通、先做 blocking 供导演早期反馈、通过后再细化，以及角色和道具的接触/相交检查。这是流程说明，不是某一镜头的 dailies 审批记录。
- Blender Studio 首席动画师 Rik Schutte，[Sprite Fright: Animation Tips Learned The Hard Way](https://studio.blender.org/blog/sprite-fright-animation-tips-learned-hard-way/)（**A**，一线制作经验）。作者描述镜头开工与表演规划、缩略图和参考、主管/导演/同伴早期反馈、保持 blocking 简洁、用身体姿势和 stepped keys 安排节拍、用简化角色检查表演，并逐帧分析镜头；脸部和手指细节留到故事节拍成立之后。可支持先审核表演与剪影的做法。
- Blender Studio，[Sprite Fright Production Log #30](https://studio.blender.org/projects/sprite-fright/production-logs/2021/jan/) 与 [Production Log #32](https://studio.blender.org/projects/sprite-fright/production-logs/?page=10)（**A**，带日期的制作记录）。搜索索引将 “Rex acting test” 列在 #30，并在 logbridge 镜头记录中列出 “blocking01/02” 与不同表演方案。可直接支持真实制作中留存表演试验和 blocking 版本；部分完整媒体需订阅，不代表公开了完整 dailies 审批链。

**可迁移做法**

先做面向目标摄影机的粗 blocking，确认每个人物的动作节拍和人物关系是否可读，再增加细节。按原片时间顺序查看关键姿势及其转折；在镜头交接中注明人物依赖的身体支撑和道具。把导演/动画师的意图与审核者实际能看到的证据分开。缺少脸或手指细节时可审核剪影，但必须使用目标机位和构图。

**适用边界**

这些是一线从业者经验和真实开放电影制作记录，不是受控研究。它们证明生产中存在粗 blocking、表演备选和早期反馈，不构成通用检查表，也没有公开每一次审批决定。换用其他 rig 后，剪影可读性需要重新核实。

## 多人审核相关标注项目

### AVA Actions

- Gu et al., [AVA: A Video Dataset of Spatio-temporally Localized Atomic Visual Actions](https://arxiv.org/abs/1705.08421), CVPR 2018 (**B**).
- [Official AVA dataset and annotation download/format](https://research.google.com/ava/) · [CSV specification and downloads](https://sites.research.google/gr/ava/download/) (**B**, primary implementation contract).

AVA 在抽样时间点分别标注人物。官方行格式包含视频、中心帧时间戳、归一化人物框、动作标签，以及用于连接相邻帧同一人物框的 person ID；一个人可有多个动作标签。原子动作和单独记录的人际/人物-物体交互，有助于明确“谁对谁/什么做了什么”。官方标注时间点按一秒间隔抽样，不是逐帧事件时间标注。

**可迁移：**使用稳定 `actor_id`；分开记录人物自身动作、同伴交互和道具交互；允许同时发生多个事件标签；保留时间/帧窗及图像依据。本片应把 AVA 的稀疏采样细化为 source index/PTS，并标出事件起止的不确定范围。不要直接把 AVA 动作词表当成本项目的意图词表。

**边界：**AVA 是基于电影片段的人工作动识别数据集，不是动画审批或接触真值数据集。人物框和动作标签不能证明精确肢体姿态、支撑、实体接触、视线或遮挡后身体状态。

### PoseTrack 与 PoseTrack21

- Andriluka et al., [PoseTrack: A Benchmark for Human Pose Estimation and Tracking](https://openaccess.thecvf.com/content_cvpr_2018/html/Andriluka_PoseTrack_A_Benchmark_CVPR_2018_paper.html), CVPR 2018 (**B**).
- Döring et al., [PoseTrack21: A Dataset for Person Search, Multi-Object Tracking and Multi-Person Pose Tracking](https://openaccess.thecvf.com/content/CVPR2022/html/Doring_PoseTrack21_A_Dataset_for_Person_Search_Multi-Object_Tracking_and_Multi-Person_CVPR_2022_paper.html)（**B**）。
- [PoseTrack21 official code/data-layout repository](https://github.com/anDoer/PoseTrack21) · [annotation structure](https://github.com/anDoer/PoseTrack21/blob/main/doc/dataset_structure.md) (**B**, released format and evaluation implementation).

PoseTrack 研究视频中的多人姿态轨迹。与遮挡更相关的是 PoseTrack21：论文记录覆盖被遮挡身体部位的框、人物身份、关键点可见/遮挡/截断状态、关键帧标注、框插值与人工复核。论文定义：坐标为正且 visibility 为 0 表示遮挡；坐标为零且 visibility 为 0 表示截断；visibility 为 1 表示可见。作者说明这些遮挡标记可用于 pose estimation、re-ID 和 tracking 的训练流程。PoseTrack 原论文说明 track ID 按镜头序列分配，切镜后同一人可能获得新 ID；制作语义角色需另由统筹关联。

**可迁移：**将人物身份连续性与身体部位可见性分开；身体一部分被挡时不删除该人物；区分被遮挡与出画/截断；切镜后的身份关联由统筹明确决定；把审核依据关联到人物和帧；允许同一帧中一人待修、另一人未知。身份和难判遮挡可由第二审核者复核。

**边界：**关键点和 track ID 是标注目标，不是遮挡后真值。数据集的人物检索/重识别 ID 及拍摄条件不能直接映射为影片语义角色。track ID 不能替代制作 `actor_id`，角色映射由统筹维护。PoseTrack 估计关键点不能作为 Q1 唯一证据。

### BOP / HOT3D：道具交互标注参考

- Hodaň et al., [BOP: Benchmark for 6D Object Pose Estimation](https://openaccess.thecvf.com/content_ECCV_2018/html/Tomas_Hodan_PESTO_6D_Object_ECCV_2018_paper.html)、[BOP datasets](https://bop.felk.cvut.cz/datasets/) 与 [HOT3D project/data](https://facebookresearch.github.io/hot3d/)（**B**，论文与官方数据/实现入口）。

BOP 核心基准关注刚体物体的 6D 姿态、检测与分割，不是人物动作协议。官方 BOP-H3 数据组包含 HOT3D：以头戴设备同步采集第一人称多视角影像，使用手和物体上的光学标记获取三维姿态，并提供手/物体形状标注。它可参考如何关联手与道具轨迹、区分物体姿态和人物姿态；但不提供影片语义角色/事件词表、单目第三人称求解方案或本项目手部接触真值。仅将其作为手-道具标注先例，不把采集条件或基准分数迁移到 Q1。

## R2 实例：《海上钢琴师11》

### 来源与证据

 - 原片：`D:\3D-test\白模视频\测试题\白膜-海上钢琴师-ET尹希乐-11.mp4`，SHA-256 `728f1962b4bf261a11a7883cfd62283bdaeb54ca3d7f3ad8d0d2e99e03b402ad`；3840x1632、25 fps、230 解码帧、time base 1/25。以下帧号为 0-based，切点在 source index 110 和 190。
- R2 同帧对照：`D:\3D-test\whitebox-skill-work\bm-skills-1.3.1-review-20261123\same-frame.jpg`（110、190、229）及 `same-frame-context.jpg`（34、65、145、208）（**C**）。
- R2 制作/测量记录：`D:\3D-test\whitebox-skill-work\ocean-piano-11\production-20261123\feedback-research\01-海上钢琴师11-R1R2实测复盘.md`；接触和权重证据见 `r2-contact-distances.json`、`r2-l3-weight-topology.json`（**D**）。
- R2 人物渲染帧：`D:\3D-test\whitebox-skill-work\ocean-piano-11\production-20261123\cast-R2\qa\test110.png`、`test145.png`、`test190.png`、`test229.png`。2026-11-23 评审记录将语义角色映射为 pianist 和 companion，并注明 Q1 待审。它们是未签收预览，不是 Q1 结果。

### 四帧可支持的观察

| 源帧 index0 | 原片可观察证据 | R2 审核提示 |
|---:|---|---|
| 110 | 切入 S02。两人都在钢琴沿后方露出上身；同伴前倾并向钢琴方向伸臂。 | 分别记录两人；琴沿遮住下身和接触细节。伸展手臂与躯干关系比简化头形更能作为动作证据。 |
| 145 | 两人仍处于钢琴互动中；同伴向前伸展，钢琴师上身/头部相对同伴的朝向发生变化。 | 结合相邻帧审核变化，不以单帧定论。不能从无五官头形推断具体视线。 |
| 190 | 切入 S03 仰拍；两人举臂进入或超出画幅，部分肢体因画幅边界而截断或受遮挡。 | 保持语义身份，按新镜头记录可见性。出画的手不等于被场景遮挡的手，须区分 `out_of_frame` 与 `occluded`。 |
| 229 | 仰拍段末尾；原片中同伴躯干/头部转向钢琴师，举起的手臂仍有部分超出可读剪影。 | 依据肩、胸、手臂轮廓和时间序列判断人物关系。R2 球形头不能证明视线或面部表演。 |

以上判断仅限所列静帧，不能据此确定精确接触时刻、遮挡肢体姿态或整段审核通过。2026-11-23 评审还抽看了 34、65、208、110、145、190、229；记录指出 65 帧前景遮挡影响钢琴和下身可见性，且所测 L3 候选手掌/手指顶点组没有非零权重。后者是 rig/权重技术观察（**D**），不证明所有手部代理或 Blender 版本都相同。

### 道具、支撑与责任

共享交互只指定一名编辑负责人，同时区分场景与角色职责：

- **钢琴/琴键/琴沿：**场景负责人确认实际表面、机位可见边缘和几何；角色负责人安排躯干、手臂和手相对该表面的动作。只有手部网格和原片证据足够时，才声称触碰了特定琴键。
- **琴凳/座面：**场景负责人提供座面及变换；角色负责人维护骨盆与座面的关系。不能从静态脚底高度或 root 姿势推断坐姿支撑。
- **脚/地面：**逐脚、逐事件窗记录。只有原片可见性支持时才使用地面作为 planted contact 依据；记录相对地面的滑动，不能只报世界空间运动。
- **酒瓶：**一名道具负责人维护同一物体及手持、释放、落定状态；角色负责人维护约定交接点之前的人物动作。R2 制作选用 0–34、35–42、43+ 三个窗口。原片遮挡了准确释放时刻，因此 35–42 是候选范围，不是直接观察到的释放帧。握持锚点重合不等于网格接触或手指闭合。

父级、道具约束、摄影机或支撑面变更时，记录受影响人物和帧窗，以便重开受影响的 Q0/Q1 审核。

## Q1 1.2：逐人审核协议

以下为当前逐人审核协议。旧版 1.1 文档仍可读取；正式输入、逐帧输出和验证使用 Q1 1.2。

### 锁定范围输入

统筹提供角色清单并准备锁定的原片范围。`start` 和 `end` 是包含端点的 0-based 解码帧索引。区间不得跨镜头；空镜区间保留空 `actors` 对象及原帧 `basis`。

```json
{
  "source_video_sha256": "<source sha256>",
  "shots_sha256": "<shot table sha256>",
  "intervals": [
    {
      "shot_id": "S02",
      "start": 110,
      "end": 189,
      "actors": {"A": "visible", "B": "partial"},
      "basis": "原帧观察：110、145及区间邻帧"
    },
    {
      "shot_id": "S03",
      "start": 190,
      "end": 229,
      "actors": {"A": "partial", "B": "partial"},
      "basis": "原帧观察：190、229及区间邻帧"
    }
  ]
}
```

此 scope 片段只展示字段形状，不是 R2 全片锁定范围。正式 scope 必须根据原片生成并覆盖所有要求的源帧。

scope 可见性仅允许 `visible`、`partial`、`occluded`、`out_of_frame`、`uncertain`。无人区间仍须填写 `basis`，例如 `"actors": {}, "basis": "原帧全段复核：镜头内无人出现"`。文件通过 `source_video_sha256` 和 `shots_sha256` 绑定原片与镜头表；审核前应拒绝哈希过期、未知 `shot_id`、无效或倒置区间、跨切区间及非法可见性值。

### 逐帧审核记录

正式逐帧记录的 `actors` 是以稳定 `actor_id` 为键的映射。每个人物条目包含 `visibility`、`basis` 和该人物的 `categories`。三类审核结论只放在人物条目中，不重复填写帧级 `categories`。

```json
{
  "source_index0": 145,
  "frame_number1": 146,
  "shot_id": "S02",
  "actors": {
    "A": {
      "visibility": "visible",
      "basis": "原片与R2配对帧；上身及肩臂轮廓可见，琴沿遮住下身",
      "categories": {
        "character_pose": "aligned",
        "action_timing": "deviation",
        "contact_occlusion": "unknown"
      }
    },
    "B": {
      "visibility": "partial",
      "basis": "前臂可见，手端与琴沿边界重叠",
      "categories": {
        "character_pose": "aligned",
        "action_timing": "aligned",
        "contact_occlusion": "unknown"
      }
    }
  }
}
```

以上是 `records[].actors` 字段示例，不是完整逐帧记录。完整记录还需 schema 要求的 `source_index0`、`frame_number1`、`shot_id`、`comparison_sha256`、帧级 `status`、`confidence` 和 `issues`。人物类别中用 `deviation`；帧级汇总状态使用 `needs_repair`。

锁定范围内的空镜仍须保留帧记录并写 `"actors": {}`；原片范围中的 `basis` 说明空镜依据，帧记录的 `notes` 也须说明该帧为何无人。缺少帧记录不等于空镜。

1. **身份与时间绑定。** 使用统筹提供的稳定 `actor_id` 对照和唯一 source index0/PTS/Blender 帧映射。记录每镜人物入画/出画范围及切镜后的身份关联；角色语义映射由统筹确定。
2. **逐帧逐人审核。** 按锁定 scope 确认每帧应出现的人物，并填写 `visible`、`partial`、`occluded`、`out_of_frame` 或 `uncertain`；在 `basis` 中指出遮挡物或画幅边界。空镜须有 scope 和原帧依据，不能通过漏行表示。
3. **核对资产可表达范围。** 对照机位下的剪影、躯干/肩部朝向、肢体轮廓、屏幕位置/尺度，以及与同伴、道具和支撑面的可读关系。无脸或球形头代理不能用于推断视线/表情。没有可见且有权重的手掌/手指时，只审核实际末端代理及其与表面的间隙；手指闭合或具体琴键动作超出当前证据范围。
4. **复核事件窗和支撑。** 每个事件查看准备、主要姿势、转折/接触、释放/落定及必要邻帧。每项判断引用原片帧和渲染帧。支撑/接触记录人物、身体部位、目标表面、参考坐标、observed/inferred 状态和起止不确定性；重复接触分开记录时间窗。
5. **指定道具负责人。** 记录物体身份、交互表面、状态窗、交接点/区间及唯一编辑负责人。区分场景侧物体几何/变换与角色侧身体动作。交接时刻被遮挡时，保留有界时间范围和预测依据。
6. **分别保留结论。** 每个人物和每个类别各自记录结果。同帧可同时存在一人 `needs_repair`、另一人 `unknown`；运行汇总从逐人结果生成，不覆盖明细。范围内可见人物及类别未审核时，不得记 `aligned`。
7. **如实关闭审核。** 返修后 Q1 仍须覆盖全部解码帧。manifest、验证器通过、rig 点位相符或渲染完成，仅证明覆盖/技术条件。报告未解决的 unknown 和资产无法表达的要求；最终视觉签收由用户完成。

## 适用边界

本协议用于组织原片观察和审核责任，不负责求解相机/世界尺度、还原遮挡真值、从图像重叠证明物理接触、校准 L3 rig 或补充脸/手指几何，也不代表未签收的 R2 渲染已通过 Q1。配合 `templates/keyframe-survey.md`、`templates/agent-prompts.md` 和 `references/l3-local-first.md` 使用；全帧索引仍是逐帧图像证据载体。
