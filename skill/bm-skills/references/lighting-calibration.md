# 灯光标定：让白模的光比、黑位与灯位落点对齐原片

> 用途：当用户说"灯光和原片完全不一致"时，把这句话变成可测量的数字，并在 Blender 里按单变量顺序修回来。
> 工具：`tools/light_probe.py`（量图 + 对比 + 一阶建议）。实测案例：`霸主-tar10` S01（见 §6）。
> 相关：`references/lighting.md`（灯位/半影/接收面的创作与诊断）、`references/dynamic-light-events.md`（短时明灭）。

## 1. 先把"不一致"拆成四种

| 表现 | 可测指标 | 常见根因 |
|---|---|---|
| 整体过亮 / 发白 | `p50`（中位亮度）偏高、`p1`（黑位）偏高 | 曝光过高；world 环境光过强；大面积无阴影 fill |
| 对比塌了、像摄影棚 | `p10` 与 `p90` 的间距（对比 stops）偏小 | 无阴影的 bounce/fill 灯过多；AO/GI 关闭；灯间距过密 |
| 灯不"落地"、墙地一片平 | 灯具周围光斑缺失、`p99` 偏低 | 用 POINT/AREA 大范围铺光，没有锥形衰减；灯具能量不足 |
| 方向不对、影子位置错 | 阴影方向与长度、半影宽度 | 灯位/朝向错；把"补光"当主光 |

判断顺序固定：**先黑位与中位（曝光）→ 再对比（fill/世界光/AO）→ 再灯位落点（practical 的能量与形状）**。顺序反了会用一个错误掩盖另一个错误。

## 2. 指标与阈值

`light_probe.py` 输出（0–255，Rec.709 luma）：

| 指标 | 含义 | 项目门槛 |
|---|---|---|
| `black_level_p1` | 1% 分位，黑位 | 与原片差 ≤ 6/255 |
| `median_p50` | 中位亮度，观感亮度 | 区域均值差 ≤ 10% |
| `highlight_p99` | 高光，灯与亮口 | 差 ≤ 8/255 |
| `contrast_stops_p10_p90` | 动态范围 | 差 ≤ 0.5 stop |
| `shadow_to_lit_ratio`（命名区域） | 同一接收面的暗/亮比 | 相对差 ≤ 15% |

**名字里的"门槛"是项目目标，不是物理真值**。它们只在同一接收面、同一构图下成立。

## 3. 标定流程（六步，单变量）

1. **锁帧与构图**：选一个构图最接近原片、且有明确受光面的帧（本项目 S01 `source_frame_index=0`）。用 `measurement/frames/keyframes/f000000.png` 与同一机位的渲染帧。
2. **选可比区域**：必须选**同一物理接收面**（同一面墙、同一段地面、同一盏灯的灯罩）。几何已经不对时，退化为只用全幅分位数，并在报告里写清"几何未对齐，仅分布可比"。
3. **量原片**：`python tools/light_probe.py --image <source-frame> --samples <regions.json> --out src.json`。
4. **量当前渲染**：同尺寸渲染帧跑同一命令，`--source`/`--render` 直接出对比与 `--plan-out` 一阶建议。
5. **按 order 改一个变量**：exposure（黑位/中位）→ world / fill（对比）→ practical 能量与形状（灯斑）。每次只改一类，改完立刻单帧重渲、重量。
6. **全镜验证**：参数定稿后渲整镜，逐帧跑同一指标，输出误差表；验收看的是**逐帧误差分布**，不是单帧。

## 4. 参数映射（EEVEE Next，Blender 4.5 实测）

| 改什么 | 影响 | 经验 |
|---|---|---|
| `view_settings.exposure` | 整体平移 | 1 EV ≈ 中位亮度 ×2（AgX 有肩部，高光会先饱和） |
| `world` Background Strength | 黑位与 p25 | 关掉 ray-tracing/GI 时，world 只从开口进入室内，**抬不动封闭房间的暗部**；这也是"调了 world 却没反应"的原因 |
| `use_gtao` | 接触阴影、墙角 | 必须开；否则墙地交界发灰 |
| `use_raytracing` + `use_fast_gi` | 间接光与暗部过渡 | 开 `fast_gi` 让反弹光进来，但只影响约 1 档，不能当主光 |
| `use_shadow=False` 的 AREA 灯 | 对比（最大杀手） | 本项目 18 盏「bounce/fill」全部无阴影，缩到 5–10% 才拿回对比 |
| POINT → SPOT（`spot_size≈100°`, `blend≈0.4`） | 灯斑与暗区间隔 | 长走廊每 2–3 m 一盏 POINT 会互相填平；改锥形后才有明暗节奏 |
| `taa_render_samples` | 噪声/阴影颗粒 | 灰模 16 足够；出现噪点再升 |

**只改灯光**：不要为了"变亮/变暗"去动相机曝光以外的场景（不改几何、不挪灯位、不换材质）。灯位本身错了要单独记为几何/布光缺陷，不在标定里偷偷修。

## 5. 一阶建议怎么用

`light_probe.py --plan-out` 给的是**一阶估计**：

```json
{"suggested": {"view_settings.exposure_ev_delta": -3.09,
               "fill_and_bounce_energy_scale": 0.12,
               "world_strength_scale": 0.12}}
```

用法：先按 `exposure_ev_delta` 改曝光、渲 1 帧重量；然后把 fill/bounce 与 world 同乘一个系数再渲 1 帧；两轮内没收敛就说明主因不是这两项（去查灯位/几何）。**不要一次性把三个系数同时乘上去**。

### 整镜批量（frame-sequence）

单帧只够定位问题，整镜才是验收单位：

```bash
python tools/light_probe.py \
  --source-dir measurement/frames/all-frames --source-template "f%06d.jpg" \
  --render-dir renders/s01 --render-template "%04d.png" --render-offset 1 \
  --start 0 --end 143 \
  --out s01-comparison.json --csv s01-comparison.csv --report s01-comparison.md
```

- `--render-offset 1` 对应"Blender 第 1 帧 = 源索引 0"的常见对位；编号不同就改 template/offset。
- 输出：整镜均值、逐帧误差、失败帧列表；退出码 0=全过、1=需要返修。
- **能力边界**：它只比较两边的亮度分布，**不验证机位、几何、接收面是否真的对齐**。同栅格 ≠ 同表面。几何/相机未对齐时，结论只能写"分布对比"，不能写"逐像素光一致"。

## 6. 本项目实测（霸主-tar10，S01，交付栅格 2592×1080，144 帧均值）

同一 `.blend`、同一机位、**只改灯光**，前后各渲 144 帧，与原片同帧索引比分布（逐像素比无意义，见下文"几何未对齐"）：

| 指标 | 原片均值 | 修正前 | 修正后 | 前误差 | 后误差 |
|---|---:|---:|---:|---:|---:|
| `p1` 黑位 | 3.56 | 37.44 | 1.35 | +952% | −62% |
| `p10` | 5.71 | 104.97 | 4.02 | +1737% | −30% |
| `p25` | 9.02 | 129.37 | 7.32 | +1334% | −19% |
| `p50` 中位 | 16.64 | 152.06 | 15.38 | +814% | **−7.5%** |
| `p90` | 55.17 | 189.33 | 44.41 | +243% | −19.5% |
| `p99` 高光 | 129.28 | 227.33 | 104.29 | +76% | −19.3% |
| 对比（p25–p90） | 2.54 stop | **0.57 stop** | 2.39 stop | −78% | **−6%** |

采用的参数（可复现）：

```text
view_settings.exposure            = -4.40    (原 -0.3)
world Background Strength        = 1.0      (原 0.3；靠 world 颜色 0.19 的灰穹顶抬黑位)
fill/bounce AREA energy scale    = 0.10     (原 1.0，且全部 use_shadow=False)
practical energy scale           = 2.6
Tunnel 系列 POINT → SPOT          spot_size=100°, blend=0.4, 能量 ×0.6
use_gtao=True, use_raytracing=True, use_fast_gi=True
taa_render_samples=16 (原 8)
```

**修正前**的 16.08 GB 项目里，渲染 PNG 的实测分布是 `p1=12, p50=145, 对比 1.38 stop`（`renders/q0-native-r4/b000001.png`），与上表"修正前"一致：这不是单帧偶然，而是整套工程系统性偏平偏亮。

### 仍然存在的差异（必须如实写）

- **上段整体 −19%**（p90/p99）：工程走廊的灯是每 2–3 m 一盏，原片可见的灯更少、暗区间隔更长——这是**布光布局**差异，靠曝光补不了；再抬曝光会把已经对齐的 p50 推高。
- **黑位 −62%**：原片是调过色的成片，黑位被人为抬起；白模按规范不做 grade，AgX 在低曝光处会把黑压到接近 0。
- **几何/相机未对齐**：S01 相机在原工程里是静止的（只有 `lens` 有 f-curve），原片是手持跟拍；门洞位置、砖墙凹槽形态也不对。这些会让任何逐像素光比对失效，必须先在几何/相机上返修，再回来做区域级光度对齐。
- 逐帧全量数据在项目 `work/light-validation/s01-comparison.{md,csv}`；单帧标定（f000000）只是起点，**判定必须看整镜分布**。

## 7. 失败模式

| 现象 | 根因 | 处理 |
|---|---|---|
| 调 world 没反应 | 室内封闭 + 未开 GI/raytracing，world 只从开口进入 | 先开 `use_raytracing`/`use_fast_gi`，再把 world 当"穹顶环境"用 |
| 一开 AO 就出现黑边 | 网格法线/重叠面 | 修几何，别用 AO 距离去掩盖 |
| 灯斑边缘有硬边 | SPOT `blend` 太小、阴影分辨率低 | `blend` 0.3–0.6；提 `shadow_resolution_scale` |
| 全镜逐帧闪烁 | 低采样 + 无阴影灯 | 提采样；把无阴影灯改成有阴影或删除 |
| 单帧对上了、整镜不对 | 只标定了一帧 | 跑 §3 第 6 步的逐帧误差表 |
| 把曝光当万能 | 对比塌/灯位错被曝光掩盖 | 回到 §1 的判断顺序 |

## 8. 来源

| 来源 | 类型 | 采纳内容 | 限制 |
|---|---|---|---|
| [Blender 4.5 Manual — EEVEE Lighting](https://docs.blender.org/manual/en/4.5/render/eevee/lighting.html) | 官方文档 | 灯类型、阴影、世界光与间接光的行为 | 版本相关；4.2 前后 EEVEE Next 参数不同 |
| [Blender 4.5 Manual — EEVEE Ray-tracing](https://docs.blender.org/manual/en/4.5/render/eevee/raytracing.html) | 官方文档 | screen-space ray-tracing / fast GI 的适用范围与限制 | 屏幕空间方法对画面外信息无解 |
| [Blender Manual — Color Management / AgX](https://docs.blender.org/manual/en/4.5/render/color_management.html) | 官方文档 | AgX 的高光肩部与低段压缩，解释"调曝光到不了原片黑位" | 不是胶片模拟的等价物 |
| [Inverse-square law（Wikipedia）](https://en.wikipedia.org/wiki/Inverse-square_law) | 百科 | 点光源照度随距离平方衰减，解释长走廊灯间距决定明暗节奏 | 理想点光源；实际灯具带柔光罩 |
| [ASC — Practical lighting](https://theasc.com/) 及摄影教材通行定义 | 行业用法 | "practical"＝画面内可见灯具作为光源 | 术语用法，非量化标准 |

> 上述来源只解释机制；本文件的阈值与参数是**本机实测**结果，换工程必须重测。