# 关键帧场景测绘报告

## 0. 视频/解码绑定
- source_file:
- source_sha256:
- video_stream_id:
- decoder_version:
- width / height / SAR:
- average_frame_rate / time_base:
- decoded_frames_N:
- frame_index_rule: `source_frame_index=0-based decoded order`
- coordinate_rule: `pixel origin top-left; x right; y down`
- package_manifest_sha256:

## 1. 镜头与场景总览
| shot_id | first_index0 / PTS | last_index0 / PTS | cut evidence | scene_id | camera/parallax | continuity links | unresolved |
|---|---|---|---|---|---|---|---|

## 2. 全片资产索引（同库关键帧 JSON 按 `asset_id` 自动生成；只读）
| asset_id | class_id | 关联镜头与已观察帧 | 参数名 → 关键帧文档及观测位置 | 未知项 / 身份待核 |
|---|---|---|---|---|

## 3. 关键帧选择索引
| keyframe_id | shot_id | source_frame_index | PTS/time_base | selection reason | measurements enabled |
|---|---|---:|---|---|---|

## 4. Shot <shot_id>

### 本镜运镜记录（决策登记册 §3.12；每镜只填一次）
- `camera_motion_ref`（本镜记录的唯一引用）/ `shot_id` / 源片与 manifest SHA-256：
- `source_index0` 首末（含端点）/ PTS 首末 / `time_base` / 应核帧数：
- `coverage_status`: `not_started`；已核不同帧区间与数目 / 未核区间 / 已核但不可判区间及原因：
- 质量复核：本地跟踪使用的固定背景及轨迹引用 / 异常帧段和原因 / Agent 实看原帧及邻帧范围 / 交叉参照、是否扩大复核及结论（未复核或仍 `unknown` 须明示）：
- 分段记录：起止源帧与 PTS、固定参照、画面运动方向/转折/停顿/速度及证据；物理解释、参数/单位、依据或 `unknown`：

### 本镜光线时序（决策登记册 §6.12；与单帧空间测量分开）
- 本镜源帧及 PTS 范围 / 工具已查、未查区间 / 接收面身份、跟踪依据及不可比区间与原因：
- 候选事件起止帧与 PTS / 同一接收面的观测变化 / Agent 复看的前、中、后帧 / 归因及依据或 `unknown`：

### 本镜动态资产（如有；决策登记册 §2.15）
- `asset_id` / `class_id` / 可动部件与固定参照 / 来源关键帧及状态：
- 事件起止帧与 PTS/time_base（确切或区间） / 可见方向、停顿、转折与遮挡变化 / Agent 实看证据：
- 已核、未核及不可判区间 / 与运镜能否区分 / 可验证参数及单位或 `unknown`：

### Keyframe <keyframe_id> — source index <n>, PTS <value>
- keyframe raster: `frames/keyframes/f<n>.png`（原生 PNG，**测量基准**；禁止用缩略图）
- full frame cross-ref: `frames/all-frames/f<n>.jpg`
- view/scene purpose:
- `camera_motion_ref`（关键帧 JSON 同字段，引用本镜记录）；本帧仅记与之对应的可见证据：
- 消失点/地平线/垂线证据（线段端点像素坐标 + 线角，不用"看着像"）:
- asset observations（若为可动部件，记本帧状态并引用本镜相应事件）：

| asset_id / class_id | visibility | bbox_px (x,y,w,h 原生像素) | contour/corners | projected width×height/area (px) | shape/ratio estimate | relative position/distance | method/evidence | confidence/state |
|---|---|---|---|---|---|---|---|

- occlusion order and boundary:
- 本帧光线空间分布：亮区、暗区、接收面、阴影方向/轮廓/范围/硬度；关联本镜时序事件（如有）：
- measurements/estimates:

| metric | reference value/interval | unit or relative basis | method | model comparison | relative error | project target / receipt reference | confidence |
|---|---|---|---|---|---:|---|---|

- 该帧发现的具体缺陷 → 不在这里切图，去 `issues.md` 写行并回填 issue_id:
- inferred details and assumptions:
- cannot be observed from this frame:
- scene-agent instructions:

## 4A. 人物观察字段（并入本报告与全帧索引，不另建重复表）

- 逐人目标字段：`actor_id`、`shot_id`、source index0 事件窗、可见动作/剪影、`visibility`、遮挡物或画幅边界、支撑表面、交互道具及状态窗、单一编辑负责人、证据帧、观察状态/不确定性。
- `actor_id` 由统筹角色清单映射；清单未下发时使用稳定语义名，不用颜色、画面左右或临时检测编号代替身份。事件和可见性沿用已有 shot/frame 记录，只注明发生变化的帧与证据。
- Q1 scope 依照 `references/character-observation-practice.md` 的 1.2 字段生成：`source_video_sha256`、`shots_sha256`、`intervals[{shot_id,start,end,actors,basis}]`。区间端点包含；跨切拆分；空镜仍保留 `actors: {}` 和原帧 `basis`。
- 接触/支撑指向具体表面或代理，注明源帧、参考坐标及 observed / inferred；不从单帧重叠推断接触。持有、交接、释放、落定按事件窗交接，单一负责人维护共享道具。

## 5. Cross-shot shared asset / geometry checks
| anchor or asset | shots | shared identity evidence | ratio/projection comparison | conflict | decision |
|---|---|---|---|---|---|

## 6. Assumptions, predictions, and unresolved items
| item_id | shot/frame | assumption/prediction | visible evidence | confidence | impact if wrong | proceed/follow-up |
|---|---|---|---|---|---|---|

## 7. Measurement method and source notes
| method | used for | input assumptions | evidence frames | limitations |
|---|---|---|---|---|
