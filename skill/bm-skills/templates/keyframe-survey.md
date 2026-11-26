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

## 2. 全片资产表
| asset_id | name/class | shot_ids | first/last visible | visible/occluded frames | shape hypothesis | relative dimensions/position | state observed/estimated/inferred | confidence | build decision |
|---|---|---|---|---|---|---|---|---|---|

## 3. 关键帧选择索引
| keyframe_id | shot_id | source_frame_index | PTS/time_base | selection reason | measurements enabled |
|---|---|---:|---|---|---|

## 4. Shot <shot_id>

### Keyframe <keyframe_id> — source index <n>, PTS <value>
- keyframe raster: `frames/keyframes/f<n>.png`（原生 PNG，**测量基准**；禁止用缩略图）
- full frame cross-ref: `frames/all-frames/f<n>.jpg`
- view/scene purpose:
- camera model/motion hypothesis:
- 消失点/地平线/垂线证据（线段端点像素坐标 + 线角，不用"看着像"）:
- asset observations:

| asset_id | visibility | bbox_px (x,y,w,h 原生像素) | contour/corners | projected width×height/area (px) | shape/ratio estimate | relative position/distance | method/evidence | confidence/state |
|---|---|---|---|---|---|---|---|

- occlusion order and boundary:
- light direction / shadow direction, contour, extent, hardness:
- measurements/estimates:

| metric | reference value/interval | unit or relative basis | method | model comparison | relative error % | 5% target applies? | confidence |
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
