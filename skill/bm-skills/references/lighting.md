# 白模灯光：匹配可观察光影

> 白模交付对照固定为：**上方白模、下方原片**，同一源帧、同一裁切和可比画幅。白模保持灰阶；判的是可见发光体的投影、光落在哪个接收面、遮挡关系、阴影方向和边缘，不是物体颜色或原片色温。
>
> 本文件记录可观察量和本项目的验证方式。固定灯数、瓦数、AgX/曝光和全幅 ROI 阈值不构成交付标准；旧数据只作历史先验，见 §6。

## 1 验收对象

按镜头登记可观察的**发光体—接收面**关系。发光体可以是画内灯具、窗洞、门缝或画外动机光；接收面是该光在原片中留下可辨证据的墙、地面、顶棚、道具或角色灰模表面。每对关系至少记录：

- 同帧画面中的发光体位置、可见轮廓、遮挡和裁切状态；看不见的发光体记为画外/unknown，不根据色温反推其位置。
- 接收面名称及屏幕区域；相邻同材质位置作为局部对照，避免把表面本身的灰度差误认为照明差。
- 阴影方向：在接收面上，从遮挡体落点/投影中心指向阴影质心，或直接量投影主轴；记录图像坐标方向。摄像机/接收面变化时不跨镜头比较世界方向。
- 阴影边缘：在固定接收面截线上，用同一图像亮度域和同一局部暗/亮参考测 10–90% 过渡宽度；同时保留截线位置、像素宽度、像素到接收面尺度换算与不确定性。
- 光池范围/梯度和关键遮挡边界。若看不出可靠接收面或边界，标 `unknown`，不以全画面均值替代。

投影的大小和位置本身是空间线索，半影也是接触/离面距离线索；因此须先匹配投影发生在哪个面、从何处来，再决定软硬。不能通过换色掩盖落点或接触深度错误。

亮度读数要注明来自显示变换后的图像还是线性渲染量；两者不可混算。像素到米的换算仅在接收面平面已知、相机投影/标定可用时报告。无尺度或透视标定时只报像素，不伪造物理距离。

## 2 对照和复核顺序

1. 锁定同一源帧、镜头裁切、画幅和比较显示条件。图版始终白模在上、原片在下；不得翻转、错帧或只展示调好的白模。
2. 先对齐灯具/窗洞/遮挡体在画面里的位置、大小、朝向和可见状态。投影源放错位置时，先修几何/相机，不靠移动接收面上的亮斑伪装。
3. 在同名接收面上对齐投影方向、光池落点、轮廓与半影宽度；从清晰投影到软边都按逐镜可见证据匹配。原片没有可见阴影证据时不新增戏剧性投影。
4. 一次只动一个可解释变量并留 A/B：光源位置/方向用于方向与落点；面积用于角尺寸和半影；遮挡体用于投影轮廓；能量/曝光用于可读性。控制其他变量，保留 before/after 图和测量读数。
5. 灰模使用统一中性材质。色温/色相只记为原片的光源动机，不把墙、灯具或白模染暖来“匹配”。只有明确转入彩色 look-dev/最终合成时，才另行验证光谱/色彩；那不是本白模视觉门。

若同一镜头有多盏灯，只保留解释一项可观察证据所需的灯。三点光不是默认配方，也不以灯数或能量比验收。跨镜头需要空间连续性时，逐镜记录投影方向和接收面关系；必要时制作俯视方向图。Blender Studio 的实际灯光流程同样按 shot 管理灯光集合，并用 Sprite Fright 的 key-light direction chart 维护镜间方向连续性；其 RGB 灯型库服务于彩色制作，不能直接变成灰模着色要求。

## 3 静态投影与半影的边界

有限面积光源从不同发光点看到遮挡体的视角不同，因此接收面上会出现部分可见光源形成的半影带。光源面积、光源到遮挡体距离、遮挡体高度和接收面位置共同决定带宽；只写“soft light”或面积数值不足以保证另一个镜头得到同宽阴影。固定接收面和几何后，面积光变大通常使半影更宽；要让投影变软而不改变投影方向，可先做面积 A/B，并回测落点和局部可读性。

这条规律用于布置验证，不替代画面证据。若画面中的接收面、遮挡体与相机透视不确定，就只比较图像中的边缘/方向；不要把单一角尺寸公式宣称为全场景精确预测。静态 A/B 也不证明运动镜头中阴影时序、接触、GI 或完整光传输正确。

## 4 本地受控 A/B

Blender 4.5.16 灰模实验记录在 `D:\3D-test\whitebox-skill-work\bm-skills-1.5.0-validation\static-light\`。固定一个 1 m 立方遮挡体、同一中性灰漫反射地面接收面、俯视正交相机、灯心/方向、1000 W、Cycles 64 samples、Standard/曝光 0、黑世界和 1280×900 输出；只改方形 Area 的边长：A=`0.2 m`，B=`1.2 m`。在画面中央水平线上，以图像局部暗/亮参考计算右侧阴影边界 10–90% 过渡宽度；接收面映射为 160 px/m。

| 组 | Area 边长 | 阴影边缘 10–90% | 接收面等效宽度 |
|---|---:|---:|---:|
| A | 0.2 m | 7.587 px | 0.04742 m |
| B | 1.2 m | 41.591 px | 0.25995 m |

本场景 PNG 读回边缘带宽约扩大 5.48 倍；截图读图也显示 B 的边缘过渡更宽。该距离是以固定正交相机的渲染像素读出，不是校准光度仪读数。功率未为等照度重标，因此此 A/B 只支持“固定位置和本几何下，扩大光源改变了接收面半影宽度”，不支持曝光等价、通用倍数、电影实拍验收阈值或所有渲染器行为。

运行命令：

```powershell
& 'D:\3D-test\deps\blender-4.5.16\Blender Foundation\Blender 4.5\blender.exe' `
  --background --factory-startup --python-exit-code 1 `
  --python 'D:\3D-test\whitebox-skill-work\bm-skills-1.5.0-validation\static-light\run_static_light_ab.py' -- `
  'D:\3D-test\whitebox-skill-work\bm-skills-1.5.0-validation\static-light'
py -3.12 'D:\3D-test\whitebox-skill-work\bm-skills-1.5.0-validation\static-light\measure_pngs.py' `
  'D:\3D-test\whitebox-skill-work\bm-skills-1.5.0-validation\static-light'
```

验证包包含可运行渲染脚本、PNG 读数脚本、保存的灰模 `.blend`、A/B PNG、测量 JSON 和逐项报告；读数直接从交付用 8-bit PNG 得出，并记录 Blender build、源文件哈希、运行命令、指标和未测边界。未加载原片、生产 blend 或安装副本。

## 5 R1 三帧处置

1.4.1 R1-native 的 S03 `source_index0=190, 208, 229` 均为 Q0 `needs_repair`。白模在上、原片在下的三帧对照可见：穹顶/吊灯的屏幕位置和尺度不对；原片有暖色局部灯与较强局部明暗，而灰模受光更均匀。灯光可见性偏差仍是有效问题，但应拆成**发光体/遮挡投影与接收面明暗模式**去修；几何/相机投影偏差另修。暖色本身不是灰模必须复制的验收目标，不涂暖灰模，不据此要求引入暖色灯。此处只修正判定含义，不代表 R1 已返修或通过。

## 6 旧数值的处置

旧称 2:1 的照度比，指同一接收面上明确标出的亮侧和暗侧，不等于两盏灯的功率比，也不是本片必须达到的数值。显示变换后的像素比不能直接当作物理照度比。

以下数值来自既有 lighting.md、本地经验或行业泛论，不沿用作本节交付判据：`260/70/160 W` 三点灯、`world 0.02–0.06`、灰度 `std ≥0.12`、AgX/曝光 `−1.0`、key/fill 比、`≤800 K` 动机色差、全幅亮度/通用 ROI 阈值。它们依赖材质、距离、视图变换、渲染器和画面构成；最多作为旧项目起始先验，不能替代同帧接收面测量。`art-direction.md` 的暖冷色彩规则服务于彩色美术/风格连续性，不得解释成灰模物体应带色或白模因未复制暖色而 fail。

Workbench 不使用场景灯；Workbench 预览不可拿来证明灯光投影已匹配。交付图如用 Workbench，应将其明确标作构图/几何检查；光影对照使用实际受光的渲染输出，并固定显示条件。这里不重复色彩管理、通用 ROI 或曝光建议；它们不回答本页的发光体—接收面问题。

## 7 一手依据与未复现项

- [PBRT v4: Area Lights](https://www.pbr-book.org/4ed/Light_Sources/Area_Lights) 与作者维护的 [`pbrt-v4/src/pbrt/lights.cpp`](https://github.com/mmp/pbrt-v4/blob/master/src/pbrt/lights.cpp)：可读正文和实现把 diffuse area light 关联到实际 Shape，并在 `DiffuseAreaLight::SampleLi` 对 Shape 采样点来评估照明。借鉴边界：光源的空间范围参与光照计算；PBRT 代码本身不是本文 A/B 半影测量，也未在本机运行。
- Wyman 与 Hansen 的作者论文 [Penumbra Maps: Approximate Soft Shadows in Real-Time](https://cwyman.org/papers/egsr03_PenumbraMaps.pdf)：正文说明半影图以光源中心视角的 silhouette edges 近似接收面半影，指出阴影大小/位置/方向会改变物体的表观位置或尺寸、软阴影提供接触线索；也明确该近似在大面积光/umbra 缩小、遮挡体离接收面更远时会退化。借鉴边界：阴影轮廓、接收面距离和半影宽度都应保留为可见指标；其实时近似算法不适合被当作本项目当前 Blender 路径或精确物理模型。本文未实现/复现该论文算法。
- [Blender Studio Artist Guide: Lighting](https://studio.blender.org/tools/pipeline-overview/shot-production/lighting)、[Sprite Fright Workflow: Lighting & Set Dressing](https://studio.blender.org/blog/sprite-fright-workflow-lighting-set-dressing/) 与 [Sprite Fright Lighting & Rendering Master Class](https://studio.blender.org/blog/Sprite-Fright-Master-Class-Lighting-Rendering/)：guide 说明按 shot 建 `{shot}.lighting` 集合并用 key-light direction chart 维护镜间方向；workflow 展示逐镜核对光值/角度；master class 用 blocker 在地面投叶影，并将 lights/blockers 分集合管理。借鉴边界：按镜隔离灯/挡光体、检查接收面投影；其彩色风格和角色三点光不是灰模要求。本地未重建该 Studio pipeline 或 Sprite Fright 场景。
- 本页唯一重新本地实测项是 §4 的 Blender 4.5.16/Cycles 合成 A/B；它不复现上面两个外部实现/项目，也不包含光度校准或源片返修。
