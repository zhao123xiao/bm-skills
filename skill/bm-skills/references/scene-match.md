# 场景匹配：从原片反求相机、尺度与几何

> 适用：3D 白模/预演场景必须与实拍原片"角度、宽度、位置"对得上时。
> 本文件解决四类症状：**墙面角度偏**、**走廊宽窄不对**、**挂画/招牌在任何机位都是矩形**、**投影贴图一推镜就滑**。
> 可信度：**A**=官方文档/标准/厂商原文；**B**=权威二手/高票问答；**C**=工程推算（已注明）。阈值多为 **C**，只作机检提示。
> 证据：2026-11-18 抓取（matchmove 52 条、metrology 35 条、projection 47 条、cases 16 工具/12 案例），原文见 `whitebox-research/20261118b/`。

> **使用范围：** 本文中的地区建筑尺寸、镜头误差和工程百分数是研究时收集的背景先验与示例，不是当前项目实测，也不是默认制作或验收规范。新项目先从 WeKnora 检索适用规则并取得用户确认；实际测量、来源、适用范围或规则冲突不清楚时标记 `unknown` 并询问。不得把表中数值直接写入场景或验收回执。

## 1 三条对齐轴：先解相机，再定尺度，最后砌几何

| 轴 | 要定什么 | 失败症状 | 顺序 |
|---|---|---|---|
| 相机 | 机位 (x,y,z)、朝向 (yaw/pitch/roll)、**HFOV**、主点、畸变 | 视角差一点，整面墙都歪 | 1 |
| 尺度 | 一个**真实长度** + 相机高度 | 走廊宽 2.8 变 2.2、人物巨人 | 2 |
| 几何 | 墙/地/顶的平行与间距、门窗位置 | 灭点不共点、门框错位 | 3 |

铁律：**相机与尺度未定，不要开始砌墙**；砌完再改相机 = 用几何迁就错误机位（`craft.md` §2.7 已有，这里强化为流程门禁）。

## 2 尺度：单视图给不出米，必须给"横向锚点"

- **单视图只解形状+相对比例+视角**；三灭点算出的是**像素焦距**，不是 mm。`fx = W/(2·tan α)`，要 mm 必须知道像元尺寸/传感器宽（B）。
- **相机高度未知 ⇒ 尺度不可定**：同一组灭点在不同机高下是一族等比例解；地平线=眼平在画面里的位置，必须"地平线像素 + 一个真实高度"才解尺度。**这是走廊差 2× 的头号原因**（B）。
- **走廊宽度不能用纵向灭点算**：纵深被透视强压缩，误差沿视线放大；宽度要在**同一深度的横向标尺**上量（A/B）。

### 2.1 室内标尺优先级（中国住宅口径）

| 优先级 | 锚点 | 数值 | 备注 | 级 |
|---|---|---|---|---|
| 1 | 门**洞**宽/高 | 宽 0.70/0.80/0.90/1.00/1.20 m；高 **2.00 m**（不含亮子） | GB50096-2011 表 5.8.7（经百科转述）；门扇小于门洞，量洞不量扇 | B |
| 1' | 美标门 | 36 in × 80 in = **0.914 × 2.032 m** | ADA/美标；80 in = 2032 mm，不是 2000 | A |
| 2 | 踢脚线高 | 60–100 mm（常见 66/70/100/150），厚 5–10 mm | 中国住宅常见 70 mm | B |
| 3 | 地砖边长 | 600/800 mm 常见 | **必须现场实量**，不同批次有差 | C |
| 4 | 插座中心高 | ≈300 mm | 规范原文未取到，仅作粗校 | C |
| 5 | 人身高 | ±5% | 最差锚点，只在无其他参照时用 | C |

> **不要再用"门高 2.1 m"定尺度**：中国门洞是 2.00 m、美标 2.032 m；按 2.1 m 会系统性偏大 4–5%，走廊随之偏宽。

**通用值不是本片实测**：医院/影视布景的门洞可能做到 2.1–2.4 m，踢脚线也可能 150 mm。上表只用于**没有现场数据时的起点**；一旦用于验收，必须标 `assumed`，且不得据此声称"米制一致"。没有摄影机内参、门洞实量或现场尺度时，当前项目只能给"画面比例/角度"，不能给"真实宽度"。

### 2.2 尺度三态（必须分开写）

| 状态 | 含义 | 可宣称 |
|---|---|---|
| `image_alignment` | 只做了画面边线/角点对齐 | 角度、占比、屏幕位置；**不能宣称米制** |
| `scale_evidence` | 有至少一个真实长度（门洞实量/踢脚线实测/地砖/激光） | 可给米制估计 + 误差；仍受相机高度影响 |
| `world_plausibility` | 解算相机 + 尺度 + 几何联合后通过碰撞/遮挡/视差检查 | 可称"空间一致"；仍不等于用户视觉通过 |

- 同一图像 **y 不是同一真实深度**：跨深度的像素宽度比会混入透视缩短，不能直接换米。
- 一个纵向灭点不能唯一解出相机角、FOV 与绝对尺度；必须多约束联合，不能用一个通用门尺寸填补缺失。

### 2.3 走廊宽度算法（横向标尺）

`k = 已知实长(mm) / 该物在画面里的像素长(px)`；`W = 走廊宽像素 × k`。

- 标尺与待测宽度必须**在同一深度附近**（同一面墙/同一门框平面），否则透视比例不同。
- **双锚点互校**：换第二类标尺重算，按本视频推导的互校误差区间内才采信；超出区间 先查"沿视线量宽度"和"像素焦距当 mm"。
- 算例：门洞 900 mm/300 px → k=3.00 mm/px；走廊 420 px → **1.26 m**；踢脚线 70 mm/23 px → k=3.04 → 1.277 m；差 17 mm 合格。
- 记录字段：`reference_object`、`reference_mm`、`k_mm_per_px`、`width_px`、`width_m`、`second_anchor`、`delta_mm`。

### 2.4 设尺度的唯一安全做法（Blender 解算）

1. 解算完成后 `Tracking → Orientation → Set Scale → Distance`，用**两条已知间距的 track**设比例。
2. **禁止**直接缩放已解算相机或其父级空物体：会让底片逐帧抖动/扭曲（官方 bug T91398；论坛流传的"父级空物体缩放"就是错法）。
3. 三点法默认 X 轴距离 = **世界尺寸 20%**，必须换成实测；`World Size` 是**数值条件数**，不是场景尺度。
4. 零权重跟踪点不能做原点/尺度约束；**相机与物体同动**时需**两条独立尺度约束**（前景/背景比例不可分）。

## 3 相机：FOV 优先，残差不是正确性证明

### 3.1 把 HFOV 当主参数

- 官方口径："焦距只有知道实际成像像素宽度时才有意义"；镜头标称 **±5%**，而 4K 像素级要 **0.025%**——差 200 倍。所以 `f=35 mm` + `sensor=36 mm` 只能是假设。
- 记录 `hfov_deg`；`sensor_mm_source ∈ {datasheet, measured, assumed}`；`assumed` 时**禁止声称"像素级一致"**（5% 焦距误差在 2674 宽画面上 ≈ 边缘 60 px）。
- `sensor_fit` 先锁 `HORIZONTAL` 再取 `angle_x`；`AUTO` 按输出分辨率较大边算传感器，**改分辨率就改 FOV**。
- **焦距表只作构图换算参考**，不进入尺度链。

### 3.2 解算质量：三个独立判据

| 判据 | 阈值 | 说明 |
|---|---|---|
| RMS/重投影 | <1 px 达标；<0.5 良好；>1 会滑；Blender 场景 >1/3 px 过高、报错阈值 0.3 | 解算中 RMS 含约束、按"最长镜头宽度"归一，**不可跨镜比较** |
| 几何三检 | 地平线水平、垂线收敛、已知尺寸参照物对得上 | **残差低 ≠ 解算对**：0.4 px 但 3D 点全错、0.7159 px 解成一条直线、同为 0.6 一成一败均有实例 |
| 视差 | 按本片测量噪声归一后的视差置信区间区分纯旋转、近节点和3D运动（旧经验阈值仅供诊断参考） | nearly-nodal 既不够 3D 解、又不该做节点解，官方建议回避 |
| 视差实测 | 关键帧转角 ~100° 量级才可靠（C，单例） | 纯旋转无解；长距离行进易漂，需**分段解算 + 重叠段拼接** |

- 纯摇镜使用单应旋转求解。通用平移解算缺乏有效深度。
- **变焦的正面检测**：先按定焦解，若出现突然前推/后拉即证据；Blender 不直接支持变焦解算。
- **rolling shutter**：手机/微单 + 快速横摇必查斜边；`rs_risk ∈ {none, mild, strong}`；开了 RS 补偿就**不能**用 overlay 抖动判质量。
- **畸变分级**：先无畸变解一次 → Refine 开估；二次→三次→四次，每阶必须让残差降"零点几像素"；点数要够、**边缘 25% 区域占比 ≥30%**（C）。
- **下游 5 项对齐清单**：去畸变+padding / 画幅比 / FOV 或焦距+传感器宽 / 轨迹 / 3D 点。

## 4 几何校验：墙面角度与走廊

1. **灭点共点**：同方向平行线应收敛到同一灭点；偏差 >3 px 先查畸变/镜头/相机是否端平。
2. **墙垂直**：墙面法线应水平；`|dot(n, up)| ≤ 0.02`（C）。
3. **地平线在眼高**：眼平高度由人物/门把手/台面交叉验证，不能只靠"猜 1.6 m"。
4. **宽度/层高/长度容差**（C，工程建议）：宽 **±2 cm（±1.5%）**、层高 **±3 cm**、长 **±5 cm（±3%）**；超 10% 判"尺度锚点错"，整场重标。
5. **overlay 验收**：把渲染与原片同帧叠加/差值，看**地标**（门角、踢脚线、灯带端头）而非整体观感；白模阶段判据 "地标重投影 **≤0.3% 画幅宽**"（C）。
6. **相机高度**：`eye_height_m` 必须单独记录；改机高 = 改全部透视，不能用作"微调构图"的手段。

## 5 平面朝向：为什么挂画恒为矩形

### 5.0 三类根因（现象相同，修法不同）

| 根因 | 机理 | 检查 | 修法 |
|---|---|---|---|
| **billboard** | 平面法线逐帧对齐"相机→物体"，灭点被推到无穷远 | 逐帧算 `dot(n_world, normalize(cam−obj))`；恒≈1 即命中 | 删 Track To/Damped Track；改世界锁定平面 |
| **parent/constraint 到相机** | 世界坐标系被钉死在机位上，透视与视差同时消失 | 查祖先链与约束 target 是否为相机 | 解除父级/约束；HUD 才允许 parent 相机 |
| **正交相机** | 平行线不收敛、无灭点 | `cam.data.type == 'ORTHO'` | 换 `PERSP`；Lens Shift 调灭点，不转相机 |

> 合法 parent 到相机的只有屏幕空间元素：HUD、光晕、颗粒、暗角、字幕。**任何参与几何/遮挡/投影的物体都不行。**

### 5.1 贴墙平面必须世界锁定

- 画/招牌/屏幕/门/窗：4 个 3D 角点由场景几何决定，法线≈墙面法线；**不加 Track To/Damped Track**。
- 平面在透视下必然是四边形投影（homography）；"菱形/梯形"是正确结果，矩形只是正对光轴的特例。
- **世界锁定是必要条件，不是通过依据**：无相机父级、无 billboard 仍可能宽度 +49%、上边角差 19°。必须量四角投影、宽高比、面积、中心与逐帧轨迹（见 `frame-audit.md` §2.4）。
- billboard 的机械定义：Z 轴朝相机 + 绕 Z 转到世界上方；副作用是"树站不直、镜头一动绕自身转"。

### 5.2 Project from View / UV Project 的真实限制

- `Project from View` 写的是**当前屏幕位置**的 UV，不是世界投影；光栅化对**单个面线性插值**，真实透视是非线性 → **大四边形必扭曲**（"地上梯子横档近大远小"）。
- 两条正解：**细分**（面在画面 <50–80 px，C）或**烘焙**（Window 坐标烘进 UV；UV 必须全在 0–1 且不重叠，Smart UV Project 即可）。
- `UV Project` 修改器=幻灯机：从控制器 **-Z** 发射，≤10 个投影器，每面按"最近+法线最贴合"自动选；`Aspect/Scale` 只在相机作投影器时生效；**透视下相机背后的顶点无法正确映射**（官方限制）→ 靠细分缓解；投影器必须是实际渲染相机。
- **set extension 分层**：近景真几何 → 中景投影面（每层一个深度）→ 远景背景板；投影只在解算机位附近成立，推/移超出范围就穿帮。

### 5.3 排查顺序（挂画类）

1. 相机是不是 `ORTHO`？
2. 平面祖先链/约束是否指向相机？
3. 逐帧 `dot(n_world, view_dir)` 是否恒≈1？
4. 若朝向正确但贴图"不动/拉花"：是 UV 采样问题 → 细分或烘焙。
5. 若推镜后贴图滑走：投影视差超界 → 分层/补几何。

## 6 记录字段与机检

### 6.1 `scene-plan.json` 增加 `match` 块（可选，向后兼容）

```json
{
  "match": {
    "scale": {"status": "surveyed|estimated|unknown", "reference_object": "door_opening",
              "reference_mm": 900, "width_m": 1.26, "delta_mm": 17, "camera_height_m": 1.52},
    "camera": {"solve": "blender_clip|fspy|external|manual", "hfov_deg": 63.2,
               "sensor_mm": 36, "sensor_mm_source": "assumed", "rms_px": 0.42,
               "freedom": "translation", "distortion": "none|k1|k2|k3", "rs_risk": "none"},
    "planes": {"world_locked": true, "camera_parented_objects": []},
    "tolerances": {"width_m": 0.02, "height_m": 0.03, "landmark_px_ratio": 0.003}
  }
}
```

- `scale.status=unknown` 时**不得**进入验收（交付门禁）。
- `sensor_mm_source=assumed` 时报告里标注"FOV 为假设"。

### 6.2 机检（SMC）

| ID | 检查 | 判据 | 级别 |
|---|---|---|---|
| SMC-01 | 相机是否正交 | `cam.data.type == 'PERSP'` | 硬 |
| SMC-02 | 几何体祖先链/约束是否指向相机 | 命中即错（HUD 白名单除外） | 硬 |
| SMC-03 | 平面法线是否随帧对齐视线 | 逐帧 `dot` 恒 >0.98 → billboard | 硬 |
| SMC-04 | 平面法线与墙面法线一致 | 夹角 ≤2° | 硬 |
| SMC-05 | `sensor_fit` 与分辨率 | 锁定 HORIZONTAL；AUTO 需断言分辨率不变 | 软 |
| SMC-06 | 场景宽度 vs 横向标尺 | 有本片/现场的可靠米制尺度证据，且标尺与场景宽度位于可比较的同深度平面时，`|w−w_ref| ≤ 2 cm` 或 ≤1.5% | 硬；无米制锚点或深度不可比时为 `unknown`，只做画面比例检查 |
| SMC-07 | 层高 | ≤3 cm | 软 |
| SMC-08 | 地标重投影 | ≤0.3% 画幅宽 | 软 |
| SMC-09 | 灭点偏差 | ≤3 px | 软 |
| SMC-10 | 相机高度来源 | 有 `camera_height_m` 与依据；缺则 `scale=unknown` | 硬 |
| SMC-11 | 尺度证据等级 | `image_alignment` / `scale_evidence` / `world_plausibility` 三态分开记录；`image_alignment` 不得给米制 | 硬 |
| SMC-12 | 同深度校验 | 宽度比必须来自同一深度平面；跨深度需标 `depth_mismatch` 并给不确定度 | 软 |
| SMC-13 | 贴墙物四角投影 | 宽/高/面积/中心/上边角与逐帧轨迹可回读；只查 parent 不算 | 硬 |

```python
# Blender 内跑：SMC-01/02/03 一次过
import bpy, mathutils
sc = bpy.context.scene
cam = sc.camera
assert cam.data.type == 'PERSP', 'SMC-01: 相机是 ORTHO'
bad = []
for ob in sc.objects:
    p = ob.parent
    while p:
        if p.type == 'CAMERA':
            bad.append((ob.name, 'parent->camera')); break
        p = p.parent
    for c in ob.constraints:
        t = getattr(c, 'target', None)
        if t and t.type == 'CAMERA' and c.type in {'TRACK_TO', 'DAMPED_TRACK', 'LOCKED_TRACK'}:
            bad.append((ob.name, f'constraint {c.type}'))
print('SMC-02 相机锁定命中:', bad)

# SMC-03：贴墙平面的法线是否逐帧被拉向相机（恒 >0.98 即 billboard）
for ob in [o for o in sc.objects if o.type == 'MESH' and 'Art' in o.name]:
    vals = []
    step = max(1, (sc.frame_end - sc.frame_start) // 12)
    for f in range(sc.frame_start, sc.frame_end + 1, step):
        sc.frame_set(f)
        n = (ob.matrix_world.to_3x3() @ mathutils.Vector((0, 0, 1))).normalized()  # 按实际贴图轴改
        v = (cam.matrix_world.translation - ob.matrix_world.translation).normalized()
        vals.append(round(n.dot(v), 3))
    print(ob.name, 'dot 范围', min(vals), max(vals))
```

## 7 故障表

| 症状 | 根因 | 修法 |
|---|---|---|
| 挂画/招牌任何机位都是矩形 | billboard / parent 相机 / 正交相机 | 世界锁定平面 + `PERSP` + Lens Shift 调灭点 |
| 平面朝向对，但贴图拉花/错位 | `Project from View` 单面线性插值 | 细分（面 <50–80 px）或烘焙（Window，UV 0–1 不重叠） |
| 推镜后贴图从边缘滑走 | 投影只在解算机位成立 | 分层/补真几何/限制运动范围 |
| 走廊偏宽或偏窄 | 用纵向灭点算宽 / 门高按 2.1 m / 相机高度错 | 横向标尺 + 双锚点互校 + 单独记 `camera_height_m` |
| 墙的角度总差一点 | HFOV/传感器假设错、镜头畸变未解、相机没端平 | 先查 `sensor_fit` 与分辨率 → 再查畸变 → 再查 pitch/roll |
| 解算残差很低但场景对不上 | 残差不是正确性证明；尺度/轴系被手动改过 | 几何三检 + 检查是否直接缩放相机 |
| 缩放相机后背景抖动 | 缩放已解算相机破坏解算 | 解除缩放，改用 `Set Scale → Distance` |
| 长镜头越走越偏 | 单段解算覆盖不了长距离 | 分段解算 + 重叠段拼接 |

## 8 未取到 / 被否

**未取到**：中国住宅走廊净宽条文原文（百科 0B）；插座 300 mm 规范原文；摄影测量 scale bar/GCP 一手规范（Agisoft 页 404）；LiDAR 房间扫描精度数值；rolling shutter 量化规范；PFTrack 文档（超时）；docs.blender.org 相关页（Cloudflare 403）。

**被否掉**：单张图能给出绝对米数；门高按 2.1 m；走廊宽度用纵向灭点算；直接缩放已解算相机来"调尺度"；`World Size` 当场景尺度；挂画用 billboard 让它"永远看得清"； `Project from View` 贴大平面不用细分/烘焙。

## 9 来源（A/B，节选）

- fSpy basics（灭点/参考距离/四类不适用图像）<https://fspy.io/basics/>
- fSpy-Blender 官方导入 <https://github.com/perarnia/fSpy-Blender>
- Blender 文档镜像（parent / UV / camera）<https://github.com/dfelinto/blender-manual>
- StackExchange：billboard 定义 <https://blender.stackexchange.com/questions/243305/geometry-nodes-billboards-similar-to-track-to-constraint>；相机锁定用途 <https://blender.stackexchange.com/questions/329355/how-to-stick-an-object-to-camera-lens-regardless-of-focal-length>；缩放解算相机抖动 <https://blenderartists.org/t/scaling-tracked-camera-causes-background-image-to-jitter-and-distort/1329511>
- COLMAP 教程/FAQ <https://colmap.github.io/tutorial.html>
- ADA 通行净宽（915 mm/局部 815、门净宽 815、头顶 2030）<https://www.access-board.gov/ada/>
- 门洞尺寸（GB50096 转述）<https://baike.baidu.com/item/%E9%97%A8%E6%B4%9E>
- 完整 56+34+41+43 个 URL 见 `20261118b/sub-*/raw/` 与四份 `*-rules.md`。
