# 全解码帧制作索引

> 覆盖 `source_frame_index=0…N-1` 每一个解码帧，一帧一行，**只有这一份索引**（不按 shot 拆分片）。
> 帧图是独立文件：全帧 `frames/all-frames/f<n>.jpg`，关键帧 `frames/keyframes/f<n>.png`（原生栅格）。不内嵌图像、不建联系表、不建按镜头分目录的帧图。
> 契约：`references/frame-package.md`；校验：`python tools/prepare_measurement_package.py --verify --out <measurement-dir>`。

## 0. Source lock
- source_file:
- source_sha256:
- decoder_version / ffmpeg_version:
- width / height / SAR:
- frame_rate / time_base:
- decoded_frames_N:
- manifest_path: `manifest.jsonl`
- manifest_sha256:
- frame_index_rule: `source_frame_index = 0-based decoded order`
- 帧集: `frames/keyframes/` = 原生 PNG（测量基准） · `frames/all-frames/` = 全部 N 帧 JPEG q95 4:4:4

## 1. 镜头与场景

| shot_id | scene_id | source_index0_start | source_index0_end | cut/continuity note |
|---|---|---|---:|---:|---|

## 2. 每一解码帧（必填）

| source_frame_index | frame_number1 | PTS | time_base | shot_id | scene_id | keyframe | jpeg_path | jpeg_sha256 | native_png_path | asset states (visible/partial/occluded/out_of_frame/omitted/unknown) | camera/layout/light event | notes |
|---:|---:|---|---|---|---|---|---|---|---|---|---|---|

填写纪律：
- `keyframe` 用 `yes` / `—`；`native_png_path` 仅关键帧填写。
- 事件只在**确实变化**的帧上写；无事件写 `none`。
- 需要指出局部缺陷时不要在这里贴图，去 `issues.md` 写一行「帧路径 + 原生像素 bbox」。
- 行数必须等于 `decoded_frames_N`；`--verify` 会核对。

## 3. 缺帧/解码错误/歧义帧

| source_frame_index | PTS | issue | evidence frame_path | recovery/action |
|---:|---|---|---|---|