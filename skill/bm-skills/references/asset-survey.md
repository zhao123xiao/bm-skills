# 资产测绘：历史方法参考（默认流程见 measurement-work-package.md）

> **状态（Skill 1.3.0）**：本文件保留单视图/多视图几何方法、历史案例和研究参数，供测绘 Agent 按需参考；它不再是默认 M0/Q0 契约。默认交付为 `keyframe-survey.md` + `full-frame-index.md` + 帧资源/manifest，见 `measurement-work-package.md`。
> 单目视频没有绝对的米制尺度，但当前流程不要求恢复绝对米制。没有尺度锚时可在项目相对单位中建立场景；根据视频推断、标明 `estimated/inferred` 并继续是允许路径。可比较场景量以项目目标 5% 为参考，遮挡/隐藏细节可以预测。
> 本文走廊/门/网格/体素/像素残差和误差例子均为方法/案例，不能自动变成当前项目硬门。旧 `asset-survey-contract.md`、AS Schema 和 `as_validate.py` 是可选历史 JSON 路径，不是默认 Markdown 测绘门。

## 0 这条流程解决什么

上一版门禁能查出"墙穿模 134 帧、脚滑 44.6 cm、切镜跳 18.8 m"，但它查的是**结果**。这一版把问题前移：**建之前先测**，让"大小/位置/体积/面积/站位"变成一张可核对的表，而不是建模师凭感觉摆。

四个失败模式，必须在开工前被判死刑：

| 失败模式 | 症状 | 本流程的拦截 |
|---|---|---|
| 尺度漂移 | 同一扇门在镜头里忽大忽小，非透视原因 | 每镜头独立尺度 + 锚点复算；残差 >2% 报警 |
| 跨镜尺度不一致 | 切镜后同一走廊宽窄变了 | 每镜头锚点比例对比；不一致就报区间，不取平均 |
| 相机/几何互补偿 | 相机拉远 + 场景缩小，投影"看起来对" | 线角/灭点/地平线/尺度比**分别**输出，不许合并 |
| 接触容差拍脑袋 | 脚"差不多贴地" | 按像素/深度/锚/模型四项传播，逐镜算 σ |

## 1 三种"看起来对"必须分开

1. **透视对**：物体沿正确灭点/地平线成像。只说明相机方向对。
2. **比例对**：画面内相对长度对。只说明同一深度层内的比例对。
3. **绝对单位（可选）**：只有需要绝对单位时才使用已知长度锚；没有锚时用项目相对单位/比例并继续，不得伪造绝对米制。

三者不是一回事。灭点差 12 px 仍可能墙顶线差 12.6°；宽度比例对仍可能因为跨深度量宽而错 49%。

## 2 单视图度量：最小可用的四个量

### 2.1 地平线与竖直消失点

- **地平线** `y_h`：所有水平面（地面、顶棚、桌面）消失点的连线。走廊里用地墙线、顶墙线、门顶线求交，稳健拟合。
- **竖直消失点** `v`：所有竖直边（门框、墙缝、灯杆）的消失点。相机无俯仰时在无穷远；有俯仰时是有限点，必须参与计算。
- **焦距** `f`：由两组正交方向的消失点求：`f² = -(v1-cx)·(v2-cy)`（principal point 先取画面中心；有标定则用标定值）。单视图 f 对噪声极敏感，**只作初值**，最终用角点重投影优化。
- **主点** `(cx,cy)`：默认画面中心；真实镜头可能偏 1–3%。偏主点会系统性地把高度算歪。

### 2.2 竖直物体高度（最有用的一条）

相机高 `Hc`，地面点像 y 为 `y_b`，物体顶 y 为 `y_t`，地平线 `y_h`（y 向下）：

```
H / Hc = (y_b - y_t) / (y_b - y_h)
```

所以：

```
Hc = H_ref * (y_b_ref - y_h) / (y_b_ref - y_t_ref)
H  = Hc * (y_b - y_t) / (y_b - y_h)
```

这条式子**不需要距离、不需要焦距**，只要地平线和同一地面上的一个参照高度。门、踢脚线、开关、演员身高都可以当参照。它是"先测再建"的主力。

有俯仰/有限竖直消失点时，用 Criminisi 的精确式（`l` 归一化 `a²+b²=1`，`d(l,p)=a·px+b·py+c` 为像素距离，`v` 齐次归一化到 `w=1`）：

```
Z  = κ * ||b - t|| / ( d(l,b) * ||v - t|| )
κ  = Z_ref * d(l,b_ref) * ||v - t_ref|| / ||b_ref - t_ref||
```

`d(l,b)` 必须在**分母**；把它读到分子会错 2–88%。**这里的 `Z` 是物高（到地面），不是深度。** 水平相机（`|v_y| > 50f`，约 2.3° 内）可退化为 `Z/Hc=(y_b-y_t)/(y_b-y_h)`，该式在 pitch=0 时精确；pitch 3° 误差 0.2–1.0%、8° 为 0.4–2.6%、15° 可达 5.2%。**没有把握就点竖直消失点，不要用简化式硬扛。**

### 2.3 地面深度与横向位置

针孔相机、光轴水平：

```
Z = f * Hc / (y_b - y_h)        # 地面点深度
X = (x - cx) * Z / f            # 横向（世界）
```

有俯仰时，`Z` 仍可用地平线形式近似；精确解要用地面单应 `H_ground = K [r1 r2 t]`，把像素映射到 `Z=0` 平面。

**误差放大**：`∂Z/∂y = -Z²/(f Hc)`。远处 1 px 对应几厘米甚至几十厘米；所以"远墙宽度"不能和"近门宽度"用同一个容差。

### 2.4 地面单应（面积/体积的主力）

在 `Z=0` 平面上取 ≥4 个不共线点（门底两角、墙脚、地标），世界坐标已知（至少相对已知），解：

```
[x,y,1]^T ~ H [X,Y,1]^T
```

`H` 一旦定下，地面上的任意多边形面积、站位、走廊宽度都能算；墙面同理（用墙面平面单应）。**面积必须来自单应多边形，不能用屏幕像素面积乘一个系数。**

## 3 多锚：不要用一个门撑全片

可用锚（按可信度排序）：

| 锚 | 假设值 | 系统误差 | 适用 |
|---|---|---|---|
| 现场测绘/激光测距 | 实测 | ±1–2 mm | A |
| 标准门洞高 | 2.00 / 2.10 m | ±5–15 cm（含门框/安装） | B |
| 吊顶板 | 600×600 mm | ±5 mm/块，但拼接累积 | B |
| 踢脚线高 | 100–150 mm | ±20 mm | C |
| 开关中心高 | 1.10–1.20 m | ±50 mm | C |
| 演员身高 | 1.70–1.85 m | ±5 cm，姿态/鞋底影响大 | C |
| 医用床/轮椅 | 标准值 | ±5–10 cm | C |

做法：

1. 每个锚单独算一个尺度 `s_i`（或单独算 `Hc_i`）。
2. 取 robust median（不是均值），算 MAD。
3. `s_i` 偏离 median > 2×MAD 的锚，标 `reject` 并写原因（遮挡/姿态/镜头畸变）。
4. 剩下锚的 min–max 就是**系统区间**；不要把它缩成一个小数点。
5. 若区间宽度 >10%，暂停建模，回到"缺哪个锚/哪个镜头"。

门 2.00 m 在本片是唯一可用的强锚；吊顶板只在少量帧可见。两者若不闭合，报告区间，不强行平均。**重复的门/灯节奏是歧义陷阱**：一排一模一样的门，无法判断哪一扇是锚；本片唯一跨镜唯一标识是 **"720" 门牌**，它比"第 3 扇门"可靠。

## 4 每镜头的尺度与"物体变大"

观众看到物体变大，有三种完全不同的原因：

1. **正常透视**：`s_px = f L / Z`，走近必然变大。用地面深度 `Z` 预测，残差应 <2–3%。
2. **重建尺度漂移**：SfM/相机解算的 `s` 沿轨迹漂；表现为 `s_px` 与 `fL/Z` 的比值单调漂移，或同一物体跨帧的米制尺寸变。
3. **跨镜尺度不一致**：每个 shot 独立解，`s_k` 不同；切镜后同一门突然变高/变矮。

处理：

- **每镜头独立尺度**：不要一条全片 `s` 通吃；每个 shot 用自己的锚，写 `s_k ± σ_k`。
- **固定内参**：同一相机/镜头，`f, cx, cy, k1` 全片共享；不要每镜重估。
- **Sim(3) 规范化**：SfM 的 7-DoF 规范自由度里，尺度不可观；用锚点固定 `s`，再做 bundle adjustment（BA）。
- **闭环/回环**：有回访同一面墙的镜头，用 loop closure 把漂移拉回；某历史示例时长 8 秒、4 镜且没有回环，只能靠锚；当前项目必须以输入视频检测结果为准。
- **物体尺寸恒常约束**：门/吊顶板/开关在 3D 中尺寸不变；把它作为残差项加入优化。
- **验收**：同一门在 3 个不同深度帧，用 `Hc` 公式反算的米制高度，极差应 <2%；否则是地平线/镜头畸变/跟踪问题，不是门真的变了。

## 5 每帧资产表：自动投影 + 人工抽检

"每帧每个资产都手量"不现实，也不是用户要的。正确口径：

1. **自动**：3D 资产（已知 `dims/pose`）+ 相机 → 投影出每帧 `bbox/corners`；与源片跟踪的 `bbox/corners` 比较，输出 `residual_px`。
2. **跟踪**：SAM 2 只做 mask/框传播；CoTracker3 只做身份连续性。二者都**不能定米制**，只能定"是不是同一个东西"。
3. **资产数据spot-check**：按每镜头自适应选取首/中/末及锚点帧，并覆盖全部 `residual > 8 px` / `swap_suspect` / unknown；样本数随镜头长度决定，不设固定总帧数比例。此项校验测绘数据，不代替 `ai-frame-review.md` 的全帧视觉审阅。
4. **接触**：脚底/掌面网格到世界目标，窗口内**最大偏离**，不是首末净位移；容差按 §6 传播。
5. **遮挡**：`visible / partial / occluded / unknown` 四态；unknown 不得算 pass。

## 6 接触容差：逐镜头、逐深度段算

用 MV2 的传播式（输出 cm；`Z` 为深度 m，`f/h` 为像素，`σ_v/σ_u/σ_l` 为 px）：

```
T_contact(Z) = 100 * sqrt(
      (Z²·σ_v/(f·h))²        # 深度（竖直点击）
    + (Z·σ_u/f)²             # 横向点击
    + (ε_a·Z)²               # 锚的相对误差 ε_a = σ_anchor / L_anchor
    + (0.36·(Z/12)·σ_l)²     # 地平线误差（f≈2000 基线）
)
```

`σ_v=0.5 px`（亚像素边）到 `1–2 px`（手点软阴影）；`σ_l` 是地平线拟合误差，通常 1–3 px。**锚项 `ε_a·Z` 在 3 m 外几乎总是主项**：门 2.00 m ±2 cm（1%）时，3 m 处 3.0 cm、8 m 处 8.3 cm、12 m 处 13.0 cm、20 m 处 24.4 cm——不是像素项。

所以：

- 报告格式是 `contact ±13 cm @ 12 m (f2000, anchor 1%)`，**不是一个镜头一个标量**。
- 想要远景 <10 cm，只能把锚收紧到 ±0.5% 或**就近锚定**（在目标同一深度段量参照），不能靠"多放大几倍"。
- 接触点被遮挡（担架/阴影）时，`σ_v` 取遮挡高度的一半，容差会到几十厘米；这是诚实值，不是失败。

本片示例：`f=2455, h=1.72, ε_a=0.05`（门 ±10 cm）时，3 m 处锚项 15 cm，已经大于像素项；**统一 2 cm 在这个锚下不成立**。

## 7 网格：屏幕网格不是米制网格

用户看到的"铺满全屏的网格"通常只是**像素尺**：25 px 一格，换分辨率就失效，不能告诉你门多宽。

正确的三层：

1. **屏幕像素网格（审查用）**：25 px，1 px 线，30% 透明度，每 100 px 标签；只用于读像素坐标，不参与米制。
2. **地面米制网格（建模用）**：由 `H_ground` 投影，0.25 m 一格，1 m 主线；近处 2 px 线，远处线距 <2 px 时自动降密到 0.5/1 m，不能硬画。
3. **3D 竖直网格（高度用）**：每个地面交点画 1 m 竖线，帮助定墙高/门高；竖线同样受像素分辨率限制。

标注规则：标签 ≥18 px；不要用高对比纯白，避免污染原片；**永远不在原片上烘焙网格**，只输出 overlay PNG/视频，源片保持干净。

"精度更高"不等于线更多：线距小于 2 px 时，增加线只会产生摩尔纹和假精度。真正的精度来自锚、镜头解和角点，不来自网格密度。

## 8 工具链：各自能做什么，不能做什么

| 工具 | 能做（已核到哪一层） | 不能做 |
|---|---|---|
| **Blender Movie Clip** | `Orientation → Floor/Wall/Set Origin/Set X,Y Axis/Set Scale/Apply Scale/Distance`；`Set Scale` 用两条有 bundle 的 track 间距；`Refine` 可只开 Focal Length/Optical Center/畸变；Tripod 模式处理纯旋转。**文档站 403，菜单来自 manual 源 + C++ operator 字符串，上手需在 app 内复核。** | 运动镜头精度弱于专用工具；纯旋转不能喂通用解算器；直接缩放已解算相机会抖 |
| **PFTrack** | `Orient Camera` 用两 tracker 固定距离或相机到 tracker 距离定尺度；`Position Box`/`Draw Axes` 需 ≥2 非平行轴；`Camera Solver` 有 Distance/Uncertainty、min/max、残差图；官方 worked log（帧 22/119、focal 26.71 mm、error 0.318843） | 无参考时不给绝对米制；需人工点 |
| **Nuke CameraTracker** | `Scene` 页 scale constraints：把已知距离约束到两个已解点；`Delete Constraints`；`Match selection position/orientation/size`；focal `Known/Unknown Constant/Unknown Varying` | 其他按钮标签未逐一核；仍需已知距离 |
| **AE 3D Camera Tracker** | `Animation → Track Camera`；`Target Size`；`Create Camera`；`Average Error` 为 px | 不解决米制；ground plane 要手动 |
| **SynthEyes** | 产品页能力：手动重定位/缩放、survey 距离约束、相对尺度、sliding 教程；运动镜头监督跟踪 | **无公开手册；不写菜单路径**；所有 UI 说法标 C |
| **fSpy** | 静态单帧 1/2 点透视，反求焦距/相机姿态，导出 Blender；站点/repo 存在 | 距离 UI 是 JS，**未核**；无米制，除非输入已知距离；运动镜头不行 |
| **COLMAP / GLOMAP** | 稀疏/稠密重建、已知内参、BA、相似变换 geo-registration；≥3 点可解 Sim(3) | 单目尺度不可观；动态场景失败；CLI 米制 flag 未逐条核 |
| **Meshroom** | 自动 SfM/MVS | 同上；电影镜头/运动模糊易失败；`SfMTransform` 参数未核 |
| **OpenCV** | `calibrateCamera`、`solvePnP`、`findHomography`；单应 RMS ≤2 px | 需要棋盘格/已知点；单图仍缺尺度 |
| **Depth Anything V2 / UniDepth / Metric3D / Depth Pro** | 单目深度先验、相对/米制深度、焦距估计；DA-V2 metric 室内最大深度 20 m | 数据集偏置、远景饱和、边缘/透明/暗场差；**只能做先验/排序，不能当尺寸真值** |

**推荐组合（针对无现场测量、含暗场的历史示例；每个新项目先探测自己的时长、镜头数与帧数）**：

1. 选每镜 1 张"锚帧"（门/开关/吊顶板最完整、运动模糊最小）。
2. 用 fSpy 或 SynthEyes 解 `f/cx/cy/roll/tilt`；有运动镜头用 SynthEyes 监督跟踪。
3. 用 §2.2 的门高公式独立算 `Hc`，与 fSpy/SynthEyes 的相机高对比；差 >5% 回查角点。
4. 用 §2.4 地面单应算走廊宽/门宽/站位；每项至少 2 个独立锚。
5. 默认资产测绘落 `measurement-work-package.md` 的 Markdown；旧 JSON Schema 是可选兼容路径。按 Q0/Q1 协议执行逐帧审核，资产表自身的 spot-check 不能代替全帧覆盖。
6. 用 `tools/as_validate.py` 跑结构/算术/计数门；`frame_audit.py` 跑碰撞/接触/切镜。

## 9 历史 JSON 交付示例（当前默认改用 Markdown 工作包）

| 文件 | 内容 |
|---|---|
| `corr01-as-v1.assets.json` | 每个资产：id/class/dims/volume/area/pose/anchor/σ/confidence/evidence/positive-negative list |
| `corr01-as-v1.frames.jsonl` / `.csv` | 每帧每资产：bbox/corners/vis/occlusion/contact/residual；CSV 17 列 |
| `corr01-as-v1.omitted.json` | 看得见但不建的东西 + 原因 + 帧段 + bbox |
| `corr01-as-v1.manifest.json` | sha256 + 计数 + unknown 数 |
| `*-as-overlay.png` | 资产编号/尺寸/锚线/地平线/0.25 m 地面网格（审查用，不烘焙） |
| `*-as-report.md` | 锚假设、每镜尺度、闭合残差、未知项、置信等级 |

**可选 legacy 机器校验**：运行 `python tools/as_validate.py assets.json frames.json --video <本次输入视频> --profile <本项目批准的 profile.json>`（依赖由项目 `pyproject.toml` 声明；安装 `pip install -e .`；0=给定契约通过，1=数据/Schema/profile gate 不通过，2=缺少 profile、用法/输入/ffprobe 错误）。该 validator 仅在显式运行时使用，且要求 profile 绑定本次视频 SHA-256 并包含可追溯 gate；没有已批准 profile 时跳过这条 legacy 校验，不得临时编造 profile。它会用 ffprobe 回核视频宽、高、FPS 和解码帧数。数量/记录上限不是通用默认值；25–120 资产/40,000 记录只是历史走廊 profile，不得照搬。

## 10 验收红线

1. 把无锚预测写成已实测绝对米制 → fail；相对单位/有依据的预测允许继续。
2. 用屏幕像素面积当真实面积 → fail。
3. 跨镜头尺度不一致却取平均 → fail。
4. 测量/预测不记录依据和置信度 → 返补记录；默认不强制旧 JSON 的 `σ` 字段。
5. 接触容差全片一个数 → fail（必须逐镜）。
6. 只给 pass，不列预测、未知和未建资产/理由 → 返补记录；有依据预测允许按 Q0 继续。
7. 资产表与投影对不上（bottom face 落不到地面/接触线）→ fail。
8. 网格线距 <2 px 还继续加密 → 假精度，fail。

## 11 参考

- Criminisi, Reid, Zisserman, *Single View Metrology*, IJCV 2000, DOI 10.1023/A:1008183708815.
- Hartley & Zisserman, *Multiple View Geometry*, 2nd ed., camera model / homography / vanishing points.
- COLMAP FAQ（尺度不可观、已知内参、BA）: https://colmap.github.io/faq.html
- OpenCV `findHomography` / `calibrateCamera` / `solvePnP` 文档.
- fSpy: https://fspy.io/ ；Blender 导入: https://github.com/stuffmatic/fSpy-Blender
- SynthEyes 文档: https://www.ssontech.com/docs/
- Depth Anything V2: https://github.com/DepthAnything/Depth-Anything-V2
- UniDepth: https://arxiv.org/abs/2404.04324
- Metric3D v2: https://arxiv.org/abs/2404.15506
- Depth Pro: https://arxiv.org/abs/2410.02073
- DUSt3R / MASt3R / VGGT: 见 `asset-survey-contract.md` §10 与第七轮报告来源表.
- 具体规则编号与数值门：`asset-survey-contract.md`（AS-01…AS-30）。
