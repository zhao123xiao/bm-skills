# L3 Motion Adapter（归档实验工具；非默认生产链）

> **ARCHIVED 2026-11-23**：保留历史契约/工具供研究和后续重新评估。当前生产路径见 `l3-local-first.md`；未经明确授权与真实视频→L3 集成验证，不要在默认制作流程调用此 Adapter。

# L3 Motion Adapter：从视频观测到 L3 动作候选

**当前能力：**Windows OpenVINO 观测、源帧血缘检查、人工观测审阅、Rig/映射结构检查、外部逐帧解算导入、技术烘焙。**不包含**自动人体→L3 求解器、世界相机/尺度恢复、接触求解或最终验收。后端与模型实测读 [本机后端证据](../../references/local-motion-backends-20261119.md)；各动捕方案与样例状态读 [L3 研究决策](../../references/l3-motion-research-20261119.md)；Rigify 操作读 [L3 人物](../../references/character-l3.md)。

## 1. 观测：锁定源片与目标身份

从 `/mnt/d/3D-test/whitebox-plugin` 执行下列命令；`$SOURCE` 为原片、`$RUN` 是新运行目录，Windows 后端所读写的模型/目录必须在 `/mnt/<drive>/`。当前 FFmpeg 要支持 `-enc_time_base demux`。`inspect-models` 只测编译：必须确认每个启用模型的实际设备为 `ok`，不能据此说已完成推理。GPU 是本机首选尝试，若变更设备必须另开 run。不要默认把 XPU venv 当 OpenVINO venv。

```bash
ADAPTER=skill/bm-skills/tools/l3_motion_adapter.py
OMZ=/mnt/d/models/l3-motion-models/human-pose-estimation-3d-0001.xml
python3 "$ADAPTER" inspect-models --device GPU --pose3d "$OMZ"
python3 "$ADAPTER" extract-observations --source "$SOURCE" --out "$RUN" --device GPU --pose3d "$OMZ"
python3 "$ADAPTER" validate-observations --observations "$RUN/observations.json"
```

- 省略 `--pose3d` 为 YOLOv10m + ViTPose-L 2D 基线。可选 3D 解码器只注册上述 OMZ XML/BIN 哈希对；换 checkpoint/IR 须另行验证和登记，不可只换路径。其骨架是相机相对候选，`1.8 m` 只作粗估；不要用作 L3 身高、世界空间 root 或地面真值。热图分数不是校准概率。保留模型哈希、设备、原始观测和 overlay。
- `source_index0` 等于生产表的 `source_frame_index`（均从 0 开始）。记录源视频 SHA-256、第一路视频的解码 PTS/time_base、逐帧解码像素 SHA-256 及 overlay SHA-256。推理缩放图不是源帧。旧观测可能把 framehash 输出时钟的整数配给容器 time_base；**以当前工具从原片重提，禁止手改 PTS 使其通过**。稀疏衍生片和原片各有独立索引/哈希，短片必须另有与原片的对照表才可比较。
- `candidate_2d` / `mixed_3d_2d` / `candidate_3d` 只反映 3D 观测覆盖。验证输出 `validated` 表示血缘/格式检查，不是动作通过。没有检测或多人歧义时先补可复核观测与人物轨迹；当前接口不能只改标签“恢复”检测或选择第二个人。按镜固定 `person_id` 和切点；可见的腕、脚、头等即使某帧检测不到也不能默认为静止。
- `apply-human-review --observations "$RUN/observations.json" --review "$REVIEW" --out "$RUN/reviewed.json"` 使用 `schemas/l3-motion-review.schema.json`。审阅逐帧身份和两脚/两掌的 `verified/not_applicable/unknown`，并保留尺度方法及证据。审阅输出与原 manifest 同目录以保持相对证据路径；不会乘 `height/1.8` 或改写原始 3D。标签不等于接触测量；遮挡、错误身份或看不见的动作不能伪造成真值。

## 2. 映射与求解：先场景和相机，后 L3

先通过场景几何/尺度、地面/交互件和相机门；可并行提取观测，**不可先烘焙世界轨迹再调相机掩盖错误**。用 `inspect-rig --blender "$BLENDER" --blend "$L3_SOURCE" --out "$RUN/rig.json"` 只读盘点指定 `白模视频/骨骼绑定.blend`；按本次 Blender、姿态、scale 重测 evaluated mesh 身高和最低 Z。每条映射在副本做基准/单轴小扰动/代表性组合 → 检查控制骨、约束链、DEF、evaluated mesh、相机轮廓、保存重开；只批准有证据的控制器，记录 Blender/资产哈希、姿态、IK/FK、空间/单位与手臂证据。

`validate-bone-map --rig-report "$RUN/rig.json" --bone-map "$MAP"` 检查 Rig ID、资产哈希、Blender 版本和映射结构，**不能证明控件驱动正确**。L3 范围为 root、躯干/头、肩臂、腕/手整体、腿脚、支撑/必要手接触；不驱动手指，但保留所有原有骨架/权重/控件/WGT。未证实的可见手臂必须 `unknown/blocked`，不得用只做腿躯干的预览冒充通过。

外部或人工求解先输出逐镜相机/世界变换及不确定度，再按 L3 的 rest pose/比例求 root、关节和世界锁定的接触目标；检查 IK 极向/可达域/翻转、足底补偿、物体接触及根轨迹。IK 世界目标必须经目标 Blender 工程和父空间变换转换成可写 `pose_bone.location`，不能把世界 XYZ 直接写进去；`fk_rotation` 为本地 XYZ 欧拉弧度或已归一化 WXYZ 四元数，同一路全片使用同一表示；不以比较 PNG 哈希替代变形/轨迹度量。跨镜不平滑掩盖关系错误，也不把明确断切的位置差当成同一世界的跳帧，除非两镜的空间连续性成立。

- `make-motion-plan --observations … --bone-map … --out …` 是**阻断说明**：即使已有粗 3D，仍没有 L3 求解器，不能使它自动返回可烘焙动作。
- `import-solved-motion --observations "$RUN/reviewed.json" --rig-report "$RUN/rig.json" --bone-map "$MAP" --solved "$SOLVED" --out "$RUN/motion-run.json"` 验证外部结果。`$SOLVED` 顶层为 `protocol=bm-l3-solved-motion/1.0`、`source_video_sha256`、`l3_asset_sha256`、`observations_sha256`、`bone_map_sha256`、`time_base`、`frames`。每帧携带 `source_index0/source_pts/source_frame_sha256`、与审阅一致的两脚两掌 `contacts`、与获批 motion map 完整对应的 `bones`（每项 `{target,channel,value}`）。`bake_ready` 只是技术准入；`blocked` 不得手改成 `bake_ready`。旧 run 缺帧血缘，不直接接受，须重导。JSON 输出路径必须是新文件。

## 3. 技术烘焙：只在派生工程

在已集成 L3 的**副本**上执行 `blender -b <派生工程.blend> --python-exit-code 2 --python <blender_addon/whitebox_video/scripts/l3_motion_bake.py> -- --motion-run <新run> --bone-map <map> --out <新.blend> --report <新.json>`；Windows Blender 要用 Windows 可见路径。`rig['l3_asset_sha256']` 由可信导入流程写入；脚本还查实际绑定，但属性本身不能证明网格/权重没改。现阶段整数帧 `source_index0 + 1` 只支持等距且严格递增的源 PTS，并要求场景 FPS 匹配；VFR 需单独设计和验证原时间映射，不得转 CFR 后冒充原片。Action Slot、F-curves、每帧 evaluated mesh 最低 Z 与源帧血缘仅构成技术烘焙记录，不能证明姿态、支撑和碰撞通过。

## 4. 验收：保存重载、技术 QA、最终逐帧视觉

- 保存后重新打开，回读 Action 与 Slot、控制骨曲线、偏移/帧段和逐帧 evaluated mesh。按项目批准 profile 做 root/躯干/头/肩肘腕/腿脚重投影与轮廓、身体比例/角色站位、区间内支撑滑移与足底间隙、必要手部对目标资产表面的漂移、身体/墙面/道具穿透、遮挡和切点连续性。采用本片分辨率、时间与空间单位、观测不确定度设门；别套调研中的固定像素/毫米阈值。每项记录 `pass/fail/unknown`、数值/单位、证据与失败帧。
- 生成两份 [双模块逐帧记录](../../references/production-frame-contract.md)，包含环境/相机与 L3 模块的逐帧 PNG 和哈希，再按 [逐帧视觉审阅](../../references/ai-frame-review.md) 对最终集成画面全解码帧比较。抽样只用于快速定位，不能代替验收；**任何确认差异、未知、证据缺失、未批准映射或错误 Rig 都阻断一致性**。技术通过、逐帧视觉结论、用户签收与训练使用许可各自报告。
