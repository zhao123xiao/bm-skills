# 问题清单模板（帧 + 像素 bbox，不切图）

> 一个项目一份，路径 `measurement/issues.md`。工具会解析这张表并校验每一行；**表外的任何图像文件都会被判为违规**（`tools/frame_issue_ref.py`、`prepare_measurement_package.py --verify`）。
> 为什么不用截图：切片脱离帧索引，返修后无法确认仍指向同一物理位置；一张切片只能表达一个框，而一个缺陷常常要跨帧、跨镜比较。bbox + 帧路径可以被任何 Agent 机械还原，也能在 Blender 里按相机反投影成同一组射线。

## 1. 表格（唯一格式）

| issue_id | shot | frame | frame_path | bbox_px | region | severity | observation | evidence | status |
|---|---|---|---|---|---|---|---|---|---|
| I-001 | S01 | 0 | `frames/all-frames/f000000.jpg` | 4200,300,600,900 | 右侧砖墙凹槽 | major | 白模把内凹暗槽做成外凸悬空层板，原片为砖墙内的凹陷 | 同帧对比 + 白模 b000001 | open |

## 2. 列的含义

| 列 | 允许值 / 格式 | 说明 |
|---|---|---|
| `issue_id` | `I-001` 递增 | 全局唯一；返修后同一问题**保持原 id**，只改 `status` 与 `evidence` |
| `shot` | `S01`… | 统筹确认的镜头号 |
| `frame` | 整数 | `source_frame_index`，必须与文件名数字一致 |
| `frame_path` | 相对路径 | `frames/all-frames/f%06d.jpg` 或 `frames/keyframes/f%06d.png`；必须是已存在的文件 |
| `bbox_px` | `x,y,w,h` 整数 | 原生像素，原点左上；整帧问题写 `0,0,<W>,<H>`；越界即校验失败 |
| `region` | 自由文本 | 人话区域名，便于检索（"右侧砖墙凹槽"） |
| `severity` | `blocker` / `major` / `minor` / `note` | `blocker`=红线（穿模/漂浮/缺帧）；`major`=几何/位置/角度/光影明显不符；`minor`=细节偏差；`note`=观察记录 |
| `observation` | 自由文本 | 看到什么、与什么不符。禁止"感觉不对""不够真实" |
| `evidence` | 自由文本 | 对照依据：白模帧号、对比片时间码、测量值、工具输出文件名 |
| `status` | `open` / `fixed` / `accepted` / `unknown` | `fixed` 必须附返修后证据；`accepted` 表示用户已接受，不代签 |

## 3. 严重度判定

- `blocker`：人物漂浮/穿模/抽动、片尾黑帧、帧数或切点不符、缺音轨 —— 属于交付红线，不得以 `note` 降级。
- `major`：可比较的场景尺寸/形状比例/相对间距超 5%；遮挡起止时点错；镜头方向/俯仰/焦距明显不符；光比或黑位与原片明显不符。
- `minor`：小于 5% 的比例偏差、边角细节、砖缝/分缝数量差异，不改变空间判断。
- `note`：推断项、待复核项、非缺陷观察。

## 4. 三类常见写错

1. **写成整帧 bbox 但其实是局部**：会让返修者以为整帧都错。局部问题必须收紧 bbox。
2. **帧号与文件名不一致**：例如 `frame=144` 却引用 `f000143.jpg`。校验器会直接报错。
3. **用 `status=fixed` 但没有证据**：返修证据必须写进 `evidence`（新渲染帧号/对比片时间码/工具 JSON），否则视为未修。

## 5. 与审核的关系

`issues.md` 是**制作侧**的缺陷台账，不替代 Q0/Q1 逐帧审核结论。审核 Agent 的判定写在审核报告/回执里；两者通过 `frame` + `bbox_px` 对齐，同一问题可以同时出现在两处，但**结论不互相改写**。