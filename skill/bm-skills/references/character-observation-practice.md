# Character Observation in Practice

本文用于把原片中可观察到的逐人动作证据交接给角色 blocking 与 Q1 审核。它不是新增审核门或动捕规格。

## 证据等级

- **A — 真实制作/流程记录**：公开制作流程或镜头实践，能证明某做法曾在生产中使用，不保证普遍适用或质量结果。
- **B — 论文/数据集与标注契约**：支持其明确的标签、身份规则和评估设计，不证明影视动画流程采用该方法。
- **C — 当前任务直接画面证据**：绑定当前源帧和候选渲染，只支持画面实际可见的结论。
- **D — 当前任务技术记录**：脚本、几何或机器测量，只支持被测属性，不证明画面可读性或动作匹配。

不同来源不能拼接后升级证据等级。Schema 或 rig 测量通过，不等于人物表演通过。

## 真实制作与数据集参考

### Blender Studio 制作流程

Blender Studio 的 [Animation: Shot Production Artist Guide](https://studio.blender.org/tools/artist-guide/shot-production/animation) 描述表演意图、acting beats、先做 blocking、早期反馈、通过后再细化，以及角色和道具的接触检查。Rik Schutte 的 [Sprite Fright: Animation Tips Learned The Hard Way](https://studio.blender.org/blog/sprite-fright-animation-tips-learned-hard-way/) 描述表演规划、参考、blocking 迭代、简化角色检查表演，以及逐帧分析。

可迁移做法是先以目标摄影机做粗 blocking，确认每个人物的动作节拍和关系可读，再增加细节。导演意图与审核者实际可见证据分开记录。简化头部或手部时，审核仍以目标机位下的可见轮廓为准。

这些来源是从业者经验和制作记录，不是受控研究或通用验收阈值。

### AVA Actions

Gu et al., [AVA: A Video Dataset of Spatio-temporally Localized Atomic Visual Actions](https://arxiv.org/abs/1705.08421), CVPR 2018；[官方数据与标注格式](https://research.google.com/ava/)。

AVA 在稀疏时间点按人物标注动作，包含人物框、动作标签和连接相邻观测的人物 ID。可迁移的是稳定 `actor_id`、分开记录人物自身动作与人际/物体交互、允许多标签并绑定时间。AVA 的抽样方式不是逐帧事件时刻，也不能证明精确接触或遮挡后的身体状态。

### PoseTrack / PoseTrack21

Andriluka et al., [PoseTrack](https://openaccess.thecvf.com/content_cvpr_2018/html/Andriluka_PoseTrack_A_Benchmark_CVPR_2018_paper.html)；Döring et al., [PoseTrack21](https://openaccess.thecvf.com/content/CVPR2022/html/Doring_PoseTrack21_A_Dataset_for_Person_Search_Multi-Object_Tracking_and_Multi-Person_CVPR_2022_paper.html)。

可迁移的是按人物记录关键点、可见性、身份和跨帧连续性。跟踪 ID 仍是候选身份线索，不能替代人工身份核对或米制尺度。

### BOP / HOT3D 道具交互

BOP 与 HOT3D 等数据集可参考人物/手部与对象实例、姿态及可见性的分离标注方式。其设备、标定条件和精度不能直接作为当前单目素材的保证。

## 逐人观察与 Q1 交接

按同一 source index0 和 PTS 记录每镜人物入画/出画、可见身体部位、遮挡边界、动作事件窗、支撑参考及交互道具负责人。人物身份由统筹维护的稳定 `actor_id` 表绑定，不以画面左右、颜色或检测器 track ID 代替身份。

人物关系优先核对躯干/肩线方向、肢体轮廓、重心、支撑、动作先后，以及人物和同伴/道具的屏幕空间关系。无脸头部不能证明视线或表情。无掌面/指节网格时，审核范围限定为实际可见的末端代理与目标表面关系。锚点重合不等于表面接触，末端接近不等于按键或抓握。

接触窗需记录目标表面、参考坐标、开始/结束源帧、事件状态和时间不确定性。移动支撑物与身体共同运动时使用相对坐标。遮挡的落座、松手或交接只记录有证据的区间。

动作修改限制到目标 actor、rig、action、slot 和控制通道。双人或带道具场景保存修改前后其他角色、道具约束和无关曲线差异。

## Q1 1.2：逐人审核协议

### 锁定范围输入

范围文件绑定源视频 SHA、镜头表 SHA 和每个镜头内的 inclusive 0-based 帧区间。镜头边界、人物和可见性根据原片生成。区间不得跨镜头。空镜也需写明证据依据。

```json
{
  "source_video_sha256": "<source-sha256>",
  "shots_sha256": "<shots-sha256>",
  "intervals": [
    {
      "shot_id": "<shot-id>",
      "start": "<source-index0>",
      "end": "<source-index0>",
      "actors": {"<actor-id>": "visible"},
      "basis": "绑定源帧索引、PTS 与原帧观察"
    }
  ]
}
```

可见性只使用 `visible`、`partial`、`occluded`、`out_of_frame`、`uncertain`。审核前拒绝哈希过期、未知镜头、倒置/跨切区间和非法可见性。配置为无人区间时保留空 `actors` 对象和原帧依据。

### 逐帧审核记录

每帧的 `actors` 以稳定 `actor_id` 为键。结论分别记录到每个人物和类别，不在帧级汇总中覆盖细节。

```json
{
  "source_index0": "<index>",
  "frame_number1": "<blender-frame>",
  "shot_id": "<shot-id>",
  "actors": {
    "<actor-id>": {
      "visibility": "partial",
      "basis": "指出可见轮廓、遮挡物或画幅边界",
      "categories": {
        "character_pose": "aligned",
        "action_timing": "needs_repair",
        "contact_occlusion": "unknown"
      }
    }
  }
}
```

完整记录还须满足对应 schema，包括 `comparison_sha256`、帧级状态、confidence 和 issues。锁定范围内的空镜仍保留帧记录。缺少记录不等于空镜。

### 逐帧审核步骤

1. 将 actor ID、source index0、PTS 与 Blender 帧一一绑定，并记录切镜后的身份关联。
2. 按锁定范围逐帧记录可见性和证据依据，区分遮挡与出画。
3. 核对剪影、躯干/肩部朝向、肢体轮廓、屏幕位置/尺度，以及与同伴、道具和支撑面的关系。
4. 对每个事件查看准备、主要姿态、转折/接触、释放/落定和必要邻帧。每项判断引用源帧与候选渲染帧。
5. 分开记录人物与道具责任、目标表面、接触区间、预测与观察证据。
6. 逐人逐类保留结论。同帧不同人物可以有不同状态。可见人物和类别未审完时，不得标记为 aligned。
7. 返修后覆盖全部解码帧。Schema、manifest、rig 点位或渲染检查通过只证明各自的技术范围。报告 unknown 和不可表达要求，最终视觉签收由用户完成。

## 适用边界

本文组织原片观察和审核责任，不负责求解相机/世界尺度、还原遮挡真值、从图像重叠证明物理接触、校准 L3 rig 或补充脸/手指几何。配合 `templates/keyframe-survey.md`、`templates/agent-prompts.md` 和 `references/l3-local-first.md` 使用。具体片名、帧号、源路径、人物标签和审核结果只保存在获准知识库。
