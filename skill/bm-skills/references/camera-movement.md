# 运镜：类型、参数、动机与覆盖（3D 预演版）

> 适用：白模/previz 里"相机怎么动、动多快、为什么动、切得顺不顺"。
> 可信度：**A**=官方/一手从业者（ASC、RED、Adobe、ToonBoom、Epic）；**B**=行业媒体/教学；**C**=按语义推的工程默认值（不是原文数字）。
> 每条都能落到 Blender 可测量（`camera.matrix_world`、`data.angle`、`world_to_camera_view`）。

## 1 运镜类型与语义（选型用）

| 运动 | 语义/用途 | 可测特征 | 级别 |
|---|---|---|---|
| 摇 pan | 揭示新信息、跟随角色、加能量；不动的镜头才是"看表演"的第一选择 | 纯旋转，位移 <1% 主体距离 | B |
| 俯仰 tilt | 建立尺度/压迫/敬畏（上摇=awe，下摇=泄气） | pitch 为主，yaw 分量 <20% | B |
| 推 push in | 压缩观众与角色距离：紧张、亲密、"他在想什么"；静场里轻推都显得重大 | 沿视线位移；`d_end/d_start` 与语义绑定 | A |
| 慢推 creep-in | 危机/顿悟，"几乎察觉不到地靠近" | `d_end/d_start ≥0.92`（≤8%）(C) | A |
| 拉 pull out | 揭示环境、制造孤立/抽离 | 背离视线；`d_end/d_start ≥1.15` | B |
| 变焦 zoom | **技术上不是运镜**，只改 FOV、无相对位移，天然"假"，用于惊悚/风格化 | 视差比 <0.5% | B |
| dolly zoom | 主体尺寸不变、背景伸缩；合法用法是让观众感到角色所感（Vertigo/Jaws） | `f/d` 恒定；占高 max/min ≤1.03；FOV 变 ≥10%；`f∈[50,135]` | A |
| 横移 truck | 相机物理穿过空间，前景/背景反向位移是签名 | 位移 >2% 主体距离 | B |
| 环绕 arc | 绕主体转，加动感/不安；可救静态对话 | 距离恒定 ±5%(C)；yaw 累计 ≥60°(C) | B |
| 升降 boom/pedestal | 大升降=规模/史诗；小升降=揭示 | `abs(Δz) > 2*abs(Δxy)` | B |
| 摇臂 crane | 最常用是转场：高处建立缓降入场景；"dolly on steroids" | 单调下降 + 前移；远景→中景 | A |
| 手持 | 即时感/能量/恐慌；过量致晕，"太多失效、太少被忽略" | 角度噪声两层（见 §2.4） | A |
| 斯坦尼康 | 浮动、长距离、360° 摇；walk-and-talk/oner；垂直行程有限 | 允许 roll≠0（传统机型） | A |
| 云台 gimbal | 快而不规则的移动、狭窄空间；比斯坦尼康"紧" | 高频抖动 <0.1°/帧(C) | A |
| 滑轨 slider | ≤8 ft 的小推拉、固定主体、探头式 POV | 位移 ≤2.4 m，单轴 | A |
| 甩镜 whip/swish | 用极快摇在主体间替代切点；**必须几乎全糊** | 角速度 >2× 阈值；18–30 帧 | A/B |
| 长镜头 oner | 把多个"句子"连成一句；要求相机与演员同步编排 | 单镜跨 ≥2 个叙事事件 | A |
| 静止 locked | 对话、正反打、精确构图、看表演；也是推镜的对照组 | 位移 <1 cm、旋转 <0.1° | B |

**选型规则**：先问"这个镜头要让观众获得什么信息/情绪"，再选运动；**一串 cool shot 拼在一起没有意义**（ASC）。没有动机的推拉摇移，优先改回静止或让主体动。

## 2 运动参数（可 K 帧的默认值）

### 2.1 摇镜速度：一屏 / 7 秒（A，RED 官方）

- 判据：**屏幕速度 ≤ 1 屏 / 7 秒 = 0.143 画幅宽/秒**；该规则以"屏幕宽/秒"定义，与镜头/传感器无关。
- 等价角速度：`ω ≤ 该轴 FOV / 7`。换算：50 mm ≈ **5.7°/s**、35 mm ≈ **7.7°/s**、85 mm ≈ **4.1°/s**、20 mm ≈ **12.0°/s**（24 fps、180° 快门基线）。
- 这是"好的起点"不是硬阈值；高能场景可更快，但**必须能说出为什么**。close pass-by（主体贴近镜头掠过）可短暂超速；**swish 豁免**（目标是全糊）。

### 2.2 匀速与起收（A）

- 匀速段速度变异系数 **CV ≤0.15**；除 swish 外不得有 >2× 均值的单帧尖峰。
- **两端留 run-up/run-out ≥6 帧（建议 12 帧）**：在目标起止点之前就开始/结束，多余部分剪辑时剪掉；在 plan 里标 `usable_in/out`。
- 停顿/急停是语法：静止→运动→静止；硬停（`L_out=0`）只在冲击/打断时用。

### 2.3 缓动以帧计（A，ToonBoom）

- 缓入/缓出是**帧长度**参数（`L_in/L_out`），越长越平滑；默认（无缓动）= 匀速后急停。
- 建议 `L_in/L_out ≥6 帧`、且 ≤40% 镜长(C)；极值/转折处 K，**不要按"每 10–20 帧一个 key"**——该说法无来源。

### 2.4 手持/抖动（A 结构，C 数值）

两层：低频漂移 **0.2–0.7 Hz / 0.2–0.8°**；高频抖 **2–6 Hz / 0.02–0.1°**；两层都要 `blend_in/out ≥0.5 s`。用**角度量**记录，不用屏幕像素（像素不是相机状态，跨分辨率不可复用）。

### 2.5 推镜 vs 变焦 vs dolly zoom（A）

- **推镜改透视**（背景相对膨胀），**变焦只改 FOV**；判据：背景-主体相对屏幕位移 **<0.5%W 判 zoom，>2%W 判 dolly**（C 阈值）。
- **dolly zoom 不变量 `f/d = 常数`**：焦距与距离同比例反向；主体占高逐帧 max/min **≤1.03**；FOV 变化 **≥10%**；`f∈[50,135] mm`；必须有背景纵深、主体与背景可分离。没有这些条件就不要用——多数成片只把它当 trick shot。

## 3 动机：四类标签 + 一条禁令（B/A）

每条运动必须落到一类：

1. **follow**：跟随主体动作/走位（要能对上具体动作事件）。
2. **reveal**：揭示空间/信息（摇出门口、拉出环境）。
3. **pov**：主观视角（角色看到什么）。
4. **omniscient**：第三人称独立视角（叙事者带路）。

**禁令：相机不许指挥走位**。相机只应跟随 blocking 或提供独立视角；如果相机运动要求演员走到某点，场景会不自然（PremiumBeat）。反过来，走位也不许为了"救相机"而改——先改机位，再谈调度。

## 4 覆盖、轴线与剪辑衔接

| 项 | 规则 | 机检/记录 |
|---|---|---|
| 180° 轴 | 全场只在一侧拍。**合法重置只有三种**：①中性机位（相机落在轴线上，如正对脸/后脑）；②一个镜头内**看得见地**穿越轴线；③切到无方向镜头（cutaway） | 相机到双人轴的有符号垂距；翻转时必须有上述豁免之一 |
| 30° 规则 | 只管**同一主体的相邻两镜**，且三选一：变角 ≥30° / **HFOV 相对变化 ≥20%**（或主体占高比 ≥1.5×）/ 景别跨一档 | 相邻镜元数据做差；不要用"焦距差 20 mm"，它对传感器敏感 |
| 同场景屏幕方向 | 相邻镜主体屏幕 x 速度符号应一致（左→右后接右→左会"jarring"）；反向必须标 `intentional` | 主体中心 x 序列符号 |
| match on action | 切点落在动作中段、切到更近景别、速度方向连续；**过度使用会把强调切没** | 切点帧 ±动作峰值帧 |
| 覆盖最小集 | master + 每个主角干净单人 + 脏过肩；允许 `coverage_mode=limited`（幽闭/动量/困惑/聚焦） | setups 清单 |
| 反打 | **默认同景别（头高比）+ 同眼线高度**；焦距/距离/高度允许有理由的不一致（需记录） | 头高比、眼线高度、理由字段 |
| 出画 | 只发生在镜末或明确"离开"事件；出画帧 = 预设 ±1；出画前 ≥6 帧眼线在画内（工程约定） | 投影越界帧 |

## 5 3D 里怎么落（相机动画配方）

1. **相机只 K 位置/旋转（或 target 空物体）**；不要 K 传感器/FOV 除非做 zoom/dolly zoom。
2. 用 `TRACK_TO` 或 `Track To` 约束对准 target 空物体；target 可独立 K，做"摇+跟"。
3. 镜头焦距先按 `shot-grammar.md` §4 反解（锁距离/头高），再决定运动幅度。
4. 运动路径用 Bezier；**极值处 K**，两端加 run-up/out；缓动长度以帧计。
5. 逐帧导出相机世界矩阵与目标屏幕坐标，跑 §6 的 G-C 检查；不通过先改路径，不要改演员。
6. 多机位同场：所有机位共用同一份走位关键帧与地面坐标（见 `staging-action.md`）。

```python
# 摇镜屏幕速度（画幅宽/秒）
import bpy, math
cam = bpy.data.objects["Camera"]
fps = bpy.context.scene.render.fps
prev = None
for f in range(f0, f1 + 1):
    bpy.context.scene.frame_set(f)
    m = cam.matrix_world
    yaw = math.degrees(m.to_euler().z)
    if prev is not None:
        d_yaw = abs((yaw - prev + 180) % 360 - 180)
        assert cam.data.sensor_fit == 'HORIZONTAL', '先锁 HORIZONTAL 再读 angle_x'
        fov = cam.data.angle_x  # AUTO 会随分辨率改 FOV；不要用
        sw = d_yaw / math.degrees(fov) * fps      # 画幅宽/秒
    prev = yaw
```

## 6 机检项（G-C，可直接落脚本）

| ID | 检什么 | 判据 |
|---|---|---|
| G-C01 | 纯旋转 vs 位移 | 位移 <1% 主体距离 → pan/tilt；否则 tracking |
| G-C02 | 摇镜太快 | 任意连续 7 秒窗口内屏幕位移 ≤1 画幅宽（swish/pass-by 豁免） |
| G-C03 | 摇镜不匀 | 匀速段 CV ≤0.15；无 >2× 均值尖峰 |
| G-C04 | 起收不足 | 首末可用帧外各有 ≥6 帧 run-up/out（或显式标 `no_runup`） |
| G-C05 | 缓动缺失 | 有位移的镜头 `L_in+L_out ≥6 帧`，除非标"硬停" |
| G-C06 | 推/变焦混淆 | 背景-主体相对位移 <0.5%W=zoom；>2%W=dolly；与 `motion_type` 不符即报 |
| G-C07 | dolly zoom 不成立 | `f/d` 偏差 >2%，或主体占高 max/min >1.03，或 FOV 变化 <10% |
| G-C08 | 运动无动机 | 每条 move 有 `motivation∈{follow,reveal,pov,omniscient}` 且 follow 能对上主体事件帧 |
| G-C09 | 相机指挥走位 | 走位关键点的变更由相机需求触发（而非剧本/调度）→ 报 |
| G-C10 | 越轴 | 相邻镜相机-轴线有符号垂距翻转，且无三种合法重置之一 |
| G-C11 | 30° 不足 | 同主体相邻镜：角度差 <30° 且 HFOV 相对变化 <20% 且景别无跨档（焦距差按传感器换算，不直接比 mm） |
| G-C12 | 屏幕方向反转 | 相邻镜主体 x 速度符号相反且未标 `intentional` |
| G-C13 | match on action 失败 | 切点不在动作中段 ±2 帧，或切后景别更远 |
| G-C14 | 覆盖不足 | 缺 master / 缺主角干净单人 / 缺脏过肩（`limited` 模式需写明理由） |
| G-C15 | 手持过量 | 角度噪声 RMS >1.0° 或高频段能量 >低频段 2 倍 → 提示"致晕风险" |
| G-C16 | 起止构图不成立 | 首/末帧未过 `shot-grammar.md` G01–G04 |
| G-C17 | 出画突然 | 越界帧 ≠ 预设 ±1，或出画前 <6 帧眼线已不可见 |
| G-C18 | 甩镜不糊 | swish 段中间帧清晰度（梯度能量）>静止帧 50% → 不成立 |
| G-C19 | 长镜头信息丢失 | 关键信息物可见帧覆盖率 <100% |
| G-C20 | 多机位运动不一致 | 同场各机位的主体屏幕速度符号/量级不一致（未标 `intentional`） |

## 7 与旧条款的差异（已按本轮证据裁决）

| 旧写法 | 新写法 | 依据 |
|---|---|---|
| `shot-grammar.md` §7"摇镜角速度定量标准未取到" | **删除**；写 7 秒规则 + 换算表 | RED 官方（A） |
| "摇镜三错：太快/不匀/无目的"（定性） | 拆成 G-C02/C03/C08 三条机检 | RED + PremiumBeat |
| 摇镜只查主体 x 漂移 ±0.15W | 补"距离变化 ≤5%/镜"与 close pass-by 豁免 | RED（A） |
| "一镜一主运镜" | 改"**一主 + 至多一个同拍辅助**，辅助须写功能"；dolly zoom/crane 是合法例外 | ASC/Adobe |
| "相机 hint：每 10–20 帧一个 key" | **无来源，删除**；改"极值处 K + 缓动以帧计" | ToonBoom（A） |
| "手持 amplitude≈25 px / frequency≈1" | 量纲错；改角度两层 + blend in/out（C） | Epic（A 语义） |
| "顺序：镜头/构图→机位→走位→运动" | 改"**走位草稿→机位→构图→运动**"（迭代，不冻结） | ASC/PremiumBeat |
| 反打"同焦距同距离" | 改"同景别+同眼线高度必须；焦距/距离可不同但记录" | ASC/Adobe |
| 180°"跨轴必须让观众看见移动"（一种） | 补全三种合法重置 | StudioBinder |
| 30°"≥30° 或 ≥20 mm" | 补"或景别跨一档"+"仅同主体"；mm 差改 HFOV 相对变化（传感器无关） | Filmmakers Academy |

## 8 未取到 / 被否掉

**未取到**：镜头时长规范（最短/最长秒数）；"每 10–20 帧一个 key"；"出画前 6 帧"（工程约定）；dolly zoom 焦距上下限的硬规范（Adobe 50–135 是商业建议）；无人机空镜速度规范；镜头"呼吸"去除的量化标准。

**被否掉**：
- "推镜就是把人拍大"——推镜改透视，变大是变焦。
- "越轴一定错"——三种合法重置。
- "zoom 是一种运镜"——它只改 FOV。
- "甩镜也要守 7 秒"——swish 豁免。
- "30° 是通用构图规则"——只针对同主体相邻镜。
- "dolly zoom 很酷就用"——没有背景纵深/主体尺寸不变量就是炫技。
- "手持越猛越有能量"——过量致晕、且会失效。
- "previz 必须物理准确"——行业明文"cheats are encouraged"，底线是可拍摄性 + 屏幕方向。

## 9 来源（20 个 URL，2026-11-18 抓取）

A 级：ASC《Shot Craft: Tools for Camera Movement》<https://theasc.com/article/shot-craft-camera-movement/>；ASC《Where Do You Put the Camera?》<https://theasc.com/article/shot-craft-where-do-you-put-the-camera/>；RED 101《Panning Speed》<https://www.reddigitalcinema.com/red-101/camera-panning-speed>；Adobe《Dolly zoom》<https://www.adobe.com/creativecloud/video/production/cinematography/camera-shots-and-angles/dolly-zoom-shot.html>；ToonBoom《Adding Ease-In/Out to Camera Animation》<https://docs.toonboom.com/help/storyboard-pro-20/storyboard/camera/add-ease.html>；Epic《Camera Shakes》<https://dev.epicgames.com/documentation/unreal-engine/camera-shakes-in-unreal-engine>；Film Secession《Forms of Camera Movement》<https://www.filmsecession.com/exhibition/darius-khondji/room/room-3-cinematography-and-movement/media/forms-of-camera-movement/details>。

B 级：StudioBinder《Types of Camera Movements》<https://www.studiobinder.com/blog/different-types-of-camera-movements-in-film/>；《180 Degree Rule》<https://www.studiobinder.com/blog/what-is-the-180-degree-rule-film/>；《Match on Action》<https://www.studiobinder.com/blog/what-is-a-match-on-action-cut/>；《Screen Direction》<https://www.studiobinder.com/blog/what-is-screen-direction-in-film/>；《Shot Reverse Shot / Coverage》<https://www.studiobinder.com/blog/shot-reverse-shot-cutaways-coverage/>；PremiumBeat《Motivated Camera Movement》<https://www.premiumbeat.com/blog/cinematography-tip-motivated-camera-movement/>；PremiumBeat《Whip Pan》<https://www.premiumbeat.com/blog/create-seamless-transitons-whip-pan/>；Filmmakers Academy《30 Degree Rule》<https://www.filmmakersacademy.com/glossary/30-degree-rule/>；Animation Mentor《Previsualization》<https://www.animationmentor.com/blog/7-things-you-should-know-about-previsualization/>；VashiVisuals《Evolution of the Dolly Zoom》<https://vashivisuals.com/evolution-dolly-zoom/>；LensVid《Motivated and Unmotivated Camera Movement》<https://lensvid.com/technique/tips-motivated-unmotivated-camera-movement/>；B&H《10 Creative Camera Movements》（弱证据）<https://www.bhphotovideo.com/explora/videos/video/10-creative-camera-movements-to-spice-up-your-next-film>。

抓取失败：NoFilmSchool 180°/match-on-action（导航壳）、docs.blender.org 相机手册（Cloudflare 403）、studio.blender.org shot-production 索引（重定向超限）。