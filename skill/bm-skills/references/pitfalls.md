# 已知坑：症状 → 原因 → 做法

| # | 症状 | 原因 | 正确做法 | 条款 |
|---|---|---|---|---|
| 1 | 渲染尺寸 2573×1093，编码器报错或成片变形 | 用 `resolution_percentage` 凑 1080p。3840×1632 的 67% 不是偶数 | 用 `render_size_plan` 得显式尺寸（此例 2560×1088，对比片 2560×2176），再 `apply_render_settings` | C3/C4 |
| 2 | "第 1439 帧"取出来其实是 1438 或 1440 | 用 `frame/fps` 换秒 + `-ss` 快 seek；B 帧/长 GOP 会偏帧 | 用 `view_video_frame`（内部 `select=eq(n,N)`） | A1/A9 |
| 3 | 帧率"一致"却判不一致，或反之 | 直接比较 `"25/1"` 与 `"50/2"` 字符串 | 用 `Fraction` 比较（服务端已按分数归一） | D2 |
| 4 | 机检全绿，交付被退"帧数不一致" | 只跑了 `audit_video_pair`，没查对比片 | 有对比片必须跑 `audit_triplet` | D3/D4 |
| 5 | 白模没声音被打回 | 只给视频轨，漏音轨 | 白模与对比都要 mux 音轨；`audit_triplet` 的 `has_audio` 两条都要过 | D8 |
| 6 | 原片 191.9 kbps 不达 320 kbps | 直接复用原片音轨 | 写**新文件**重编码（320k AAC 立体声 44.1k）；原件只读 | B5 |
| 7 | 音轨比视频长 18 ms，接缝处爆音/静音 | 按各自时长拼接 | 以帧数为准对齐，再 pad/trim 音频 | A9/D4 |
| 8 | 动作越调越抖、出现抽动 | 为了让每帧贴合而逐帧 K | 少量键 + Bezier 插值；误差集中才补键，补完必须回放前后区间 | A5/E8 |
| 9 | 相机对了但场景全歪，或反之 | 混用"搭建顺序"与"排查顺序" | 搭建用 E1（场景→相机）；排查用表 4（相机→场景） | E1/表4 |
| 10 | 人物比例永远差一点 | 用缩放人物补偿相机距离 | 先定机位/焦距，再挪人物；禁止缩放替代位移 | 手册表1 |
| 11 | 长片"看过了"其实没看 | 一张 16 帧接触表代表 60 秒 | 用 `start_frame`/`end_frame` 分段，每段 24–48 帧 | A1 |
| 12 | 包内多一个 meta 文件被判多余 | 沿用旧流程 | C5 规定不生成 meta；只有表格下发的标签文件才打进包 | C5/D6 |
| 13 | 包内混入 `.blend1` / 快捷方式 | 保存时自动备份；桌面快捷方式 | 只留 `.blend`；`audit_package_folder` 已查备份与 reparse point | D5 |
| 14 | 包内塞了自检报告/manifest | 把"记录"当成"交付物" | 报告放包外；包内只 4 个必需文件（+标签） | D6 |
| 15 | 出现方块人或比例怪异的角色 | 误用 `L4(待定)` / `L5(禁用)` | `inspect_l3_rig` 的 `forbidden_objects` 非空即停 | F1 |
| 16 | 相机返工导致动作全废 | 相机没验收就开始做细节 | 相机通过内部镜头检查后才生成 `motion-plan.json` | E3 |
| 17 | 角色"凭空出现" | 入画时才新建对象 | 全程存在，用位置+遮挡表现进出画 | E10 |
| 18 | 露出的手臂在漂 | 该部位没打键 | 可见并承担动作的部位必须有动作 | 手册问题H |
| 19 | `ffmpeg is unavailable` | 依赖 PATH 或写死路径 | 服务端用 `shutil.which`；缺了就报明确错误 | — |
| 20 | Blender 说文件不存在，路径是 `/mnt/d/...` | WSL 路径未映射 | 服务端自动转 `D:\`；仍失败则让用户确认挂载 | — |
| 21 | 打包后画面糊/变小 | 用了 30% 审核版没重渲 | 审核版与交付版分开命名，打包前按最终尺寸重渲 | C1 |
| 22 | 报告写"视觉通过" | 代用户签字 | 终态只能 `awaiting_user_shot_review`；飞书状态不代填 | D11/D12 |
| 23 | 交付视频 4K，渲染时长翻倍 | 默认继承源分辨率 | 步骤 5 先算尺寸再渲染 | C3 |
| 24 | 场景物件该建没建，遮挡关系错 | 没做 A12 判定 | 逐物问"不建是否影响空间/遮挡/交互/透视" | A12 |
| 25 | 渲染画面里出现小方块/箭头/圆圈 | 洁净模式没做：`WGT-*`、空物体、骨骼、辅助线进了渲染集合 | 渲染前逐项排除；WGT 单独集合且不进渲染 | — |
| 26 | 脚本报错但流水线"成功"，产物是旧的 | 没加 `--python-exit-code 1`，也没查 `$LASTEXITCODE` | headless 调用固定加开关并检查退出码 | — |
| 27 | 渲染"完成"但缺帧/黑帧 | 只调 API 不核对产物 | 轮询目录：PNG 数 == 帧数、无 0 字节，再编码 | — |
| 28 | 白模一片灰、边缘看不清 | world 光 >0.10，AO 关 | world 0.02–0.06；开 ray tracing；灰度 std ≥0.12 | — |
| 29 | Workbench 里怎么打灯都没变化 | Workbench **不读场景灯**（官方） | 改 Studio light/Cavity/Shadow/Outline；打灯只在 EEVEE 有意义 | — |
| 30 | 改了输出分辨率，构图/透视跟着变 | `sensor_fit='AUTO'` 按分辨率较大边算传感器 | 先定分辨率，再显式 `HORIZONTAL`/`VERTICAL` + `sensor_width=36` | — |
| 31 | 动作时有时无，或键越打越多 | 用 Auto Key；或混了 IK/FK 两套 | 用 keying set `Available`；`use_keyframe_insert_needed=True`、`available=False` | — |
| 32 | 骨骼动了网格不跟 | Armature 修改器关掉了顶点组/开了 envelopes | `use_vertex_groups=True`、`use_bone_envelopes=False`；查零权重顶点 | — |
| 33 | 重定向后动作抽/翻转 | 逐骨 `Copy Rotation`（roll/rest 不一致） | join + `Copy Transforms`(world) + `Bake Action`(Visual Keying) | — |
| 34 | 角色比例异常/近景构图不符 | 把 `rig` 包围盒当身高，或沿用其它 Blender 版本的历史 mesh 数值 | 用当前 Blender + 当前资产运行 `inspect-rig`，记录 evaluated mesh height/sole Z、asset SHA、姿态和 scale；2.315m/0.114m 仅是 4.5.16 历史样例 | — |
| 35 | 改一个 Scene 的动作，六个镜头一起变 | `scene.copy()` 让多个 Scene **共享同一 rig/L3**（本片 `rig.users=1`，222 个对象跨 6 Scene 共享）；逐 Scene 新建 action 互相覆盖 | 先判共享：共享就写**一条覆盖全片的 action**，各 Scene 用帧区间+相机/灯光区分；要独立角色必须 `rig.copy()` 并重挂 Armature 修改器 | — |
| 36 | 动作已打 key，画面完全不动（Blender 4.4+） | 只设了 `animation_data.action`，`action_slot` 为空，F-Curve 不参与求值 | key 完首帧后 `rig.animation_data.action_slot = act.slots[0]`（L3 的 slot 是 `OBrig`），保存后回读校验 | — |
| 37 | 逐 Scene 批量渲染，21 帧里 19 帧是同一张，日志 `Fra:32` 反复出现 | `bpy.ops.render.render()` 渲染的是**当前活动 scene**；脚本只 `sc.frame_set()` 不切 `window.scene` | 循环里先 `bpy.context.window.scene = sc`，再 `frame_set` + 渲染；用文件数/哈希/帧号校验，不信 stdout | — |
| 38 | 打开文件报 `File written by newer Blender binary (502.45)`，场景引擎名 `BLENDER_EEVEE` 无效 | 文件由 **5.2** 保存，用 4.5 LTS 打开；5.x 的引擎名在 4.5 不存在，静默回落 | 交付统一 Blender 版本并写进 handoff；脚本显式设 `BLENDER_EEVEE_NEXT`，打开后回读 `scene.render.engine` | — |
| 39 | 手臂永远 T 形，像稻草人 | 可能在 IK 模式写了 FK 控件；旧资料把 IK/FK 语义写反 | 指定 L3 + 5.2.4 上臂实测 `0=IK、1=FK`；先核实模式、看 DEF 与 evaluated mesh，再做小扰动和姿态测试；不能靠重构图隐藏与源片的差异 | `character-l3.md` §3.2.1 |
| 40 | 想加"暗场段"，结果整镜头都黑（连亮段也黑） | 给灯 energy 只打了"灭"的关键帧，**首帧之前按第一帧外推** | 暗段前 2 帧补一个"亮"的关键帧，再打灭/亮；或给 `view_settings.exposure` 打关键帧 | — |
| 41 | 暗场段做不出近黑，或全黑被判黑帧 | 一律 0 能量；或没先看源片该帧是否本身近黑 | 先抽查源帧；暗段用 **≥base 0.05 且 8-bit ≥12/255、中间调 ≥12%** 保留轮廓（0 会丢轮廓且易触发黑帧红线），亮段立刻恢复并在日志记录 lightsum | — |
| 42 | 只关灯，画面仍亮，压不到黑 | world 还在亮；灯 energy→0 实测 luma 仅 121.5→106.2 | 灯 + world strength 同时归 0（luma 0.086），或直接给 `view_settings.exposure` 打 key 并设 **CONSTANT** 插值（BEZIER 会提前变暗） | — |
| 43 | marker 切了相机，但渲染没切/切晚一帧 | `render_pre` handler 里读 `scene.camera` 晚一帧；`marker.camera_bind()` 后台 poll 失败 | 直接赋 `marker.camera`；以输出像素（每机位独有色块）核对切点，不看 handler | — |
| 44 | 多 Scene 批渲只出一个文件/互相覆盖 | 只改 `render.filepath` 不切活动 scene；多 scene 共用一个 filepath 静默覆盖 | `bpy.ops.render.render(scene=sc.name, animation=True)`（字符串！）或先 `window.scene=sc`；每 scene 独立子目录；单帧 `write_still` 不自动补帧号 | — |
| 45 | CLI 批渲输出路径不对、写回旧路径 | `-o` 写在 `-S` 前面被忽略；`-a` 只渲 `-S` 指定的 scene | 顺序固定 `-b file -S scene -o dir -f N/-a`；`-a` 不会渲全部 scene | — |
| 46 | `apply scale` 后角色走不到位 | armature 的 apply **不影响 pose location**，root motion 世界位移按比例缩小（S=2 时 1.0→0.5） | 优先放大场景；次选只改 `armature.scale` 并重摆 IK target/腿；避免对已有关键帧的 rig 做 apply | — |
| 47 | 摇镜"太快/发晕"或像甩镜头 | 屏幕速度超过 1 屏/7 秒，或两端没有 run-up/run-out，一开镜就在全速 | 按 `sw=Δyaw/FOV*fps ≤0.143` 降速或换长焦；两端各留 ≥6 帧（建议 12），标 `usable_in/out`；swish 单独标并接受全糊 | 见 `camera-movement.md` §2 |
| 48 | 推镜被当成"把人放大"，或变焦被当成推镜 | 两者都改画面大小，但推镜改透视、变焦只改 FOV | 用背景-主体相对屏幕位移判：<0.5%W 是 zoom，>2%W 是 dolly；dolly zoom 还须 `f/d` 恒定、占高 max/min ≤1.03、FOV 变 ≥10% | CAM-06/07 |
| 49 | 加了运动，但说不清为什么动 | 只写了 dolly/pan，没有动机标签 | 每条运动落 `follow/reveal/pov/omniscient` 之一并写"多知道了什么"；归不进去就改静止 | CAM-31 |
| 50 | 走路滑步、腿在走人没动 | 只改 root 速度，步长/步频没跟着改 | 三件套自洽：`位移/步数=step ±10%`、`v=step×spm/60 ±10%`；L3 原尺度 0.93 m / 105 spm / 13.7 帧每步 | S03/S04 |
| 51 | 全片走路都像赶时间 | 一律 12 帧/步。12 帧是"常速偏快/城市步速"，不是唯一标准 | 散步/室内改 14–15 帧/步；按景别与情绪选档并记录 | Q05 |
| 52 | 打斗读成"预知"或软绵绵 | 反应帧早于命中帧；或攻击真打到身上 | 打空 + knap + 反应；`react−impact ∈ [0,2]`；命中帧躯干距 ≥0.35 m，末端距 0.05–0.20 m | S15 |
| 53 | 机检"手部接触 pass"，画面里手在空气抓 | 只读控制器或标签，没有实际掌面接触证据 | 测 evaluated mesh 掌面距离、法线、漂移与碰撞；未验证走 `unknown`，不得写 pass | `character-l3.md` §3.2.1 |
| 54 | 为提对比把 fill 打到很低，结果"糊" | 把高对比当成不可读；或只加灯不改 world/AO | 8:1 仍可读，但必须有黑参考 + 中间调 ≥12%；先降 world/开 AO，再讲比值（照度比，不是功率比） | 见 `lighting.md` §2.1/§3 |
| 55 | 墙上画/招牌/屏幕在**任何机位都保持矩形**，不随镜头变菱形 | 平面被做成 billboard（Track To/Damped Track 指向相机）、父级链含相机，或相机是 `ORTHO` | 贴墙平面必须世界锁定：法线由墙面决定，禁止指向相机的约束/父级（HUD 除外）；断言 `cam.data.type=='PERSP'`，灭点用 Lens Shift 调 | SMC-01/02/03 |
| 56 | 投影贴图在大平面（墙/地/巨幅）上拉花、错位 | 用 `Project from View` 把当前屏幕位置写成 UV，光栅化对单面线性插值，而透视是非线性 | 细分到面在画面 <50–80 px，或烘焙（Window 坐标，UV 全在 0–1 且不重叠）；不要把"UV 命令选对"当成解决 | SMC-04 |
| 57 | 镜头一推/一移，贴图从边缘滑走或"整张图在动" | 相机投影只在解算机位附近成立，运动超出覆盖范围 | 分层：近景真几何 → 中景投影面（每层一个深度）→ 远景背景板；或限制运动/补几何 | 见 `scene-match.md` §5.2 |
| 58 | 走廊偏宽/偏窄、门框比例不对 | 用纵向灭点推宽度（纵深误差被放大）；门高按 2.1 m；相机高度靠猜 | 按本片测量置信区间进行同深度横向标尺互校；地域/法规门尺寸只能作为标注来源的候选先验，不得当实测；单独记录 `camera_height_m` | SMC-06/10、MT-13 |
| 59 | 墙的角度总差一点，怎么挪相机都不对 | HFOV/传感器是假设值；`sensor_fit='AUTO'` 随分辨率改 FOV；畸变未解或相机没端平 | 先锁 `HORIZONTAL` + 分辨率；记录 `hfov_deg` 与 `sensor_mm_source`；再查畸变、pitch/roll、灭点共点 ≤3 px | SMC-05/09 |
| 60 | 解算残差 0.4 px，场景却对不上；缩放后背景抖动 | 残差不是正确性证明；直接缩放已解算相机/父级空物体破坏了轨迹 | 过几何三检（地平线/垂线/已知尺寸）；设尺度只用 `Set Scale → Distance`（两条已知间距 track），不要缩放相机 | SMC-07/08、MM-24 |
| 61 | 投影在近处/边缘突然不贴，像"相机背后漏了" | `UV Project` 透视投影下相机背后的顶点无法正确映射（官方限制） | 细分相机前的面；投影器必须是实际渲染相机；检查相机背后有无几何 | SMC-04 |
| 62 | 走廊画面宽度比原片窄 10–15%，但模型净宽正好 2.8 m | 把"同一图像 y"当"同一真实深度"；单视图宽度不能直接换米；相机 FOV/横向位置/俯仰与走廊宽需联合解 | 记录 `image_alignment / scale_evidence / world_plausibility` 三态；用同深度横向标尺 + 多锚点联合校准，不单改宽度 | SMC-11/12 |
| 63 | 后跟拍左实墙多出门形凸起 | 把多余门/门框"涂成墙色"或移进墙里，厚度与阴影仍可见；对象未真正删除 | 建 `must_appear` / `must_not_appear` 清单，渲染轮廓+阴影判定；结构错误真删/真改，不靠材质掩盖 | S03、Q1 |
| 64 | 暗段原片仍见人物/弱光，白模近黑 | 用全幅亮度均值归一化驱动所有灯/世界强度；人物占比变化即改变曝光代理 | 分光源、分 ROI 记录事件帧与可见细节；暗场记 `unknown`，不得用均值证明"同黑" | S09、T4、L01 |
| 65 | 角色贴墙、脚"站住"却在滑，越墙 15 cm | 根位置被 ±1.08 m 夹紧当成功；足 IK 目标随 root 移动但高度不变；只查 root.z | 输出 `bound_hit` + 全帧 evaluated mesh 碰撞；脚底/掌面接触窗内世界锁定；滑移超容差即 fail | S06/S07、T3 |
| 66 | 网格铺满全屏，仍不知道门多宽 | 把 25 px 屏幕网格当米制网格；线越密越"精确"的错觉 | 屏幕网格只读像素；米制网格间距依据本片已解尺度和目标可读性配置，线距 <2 px 时降密；精度来自锚/角点，不来自线数 | MV-23/24、AS-23 |
| 67 | 单张图算出"门高 2.03 m"，换镜变 1.87 m | 单视图无绝对尺度；把假设锚当实测；主点/畸变未定 | 写 `anchor_relative` 与系统区间；每镜独立解；用适用的度量模型与独立证据复核；差异阈值由本片测量不确定度推导 | MV-05/11、AS-08 |
| 68 | 走近时角色"变大"被当成比例错，或跨镜大小突变被忽略 | 混淆正常透视 `s=fL/Z`、SfM 尺度漂移、跨镜尺度不一致 | 用深度预测 `s_px` 并算残差；每镜锚定 `s_k`；跨镜比对不取平均，超 5% 报区间 | MD-03/07、MV-19 |
| 69 | 同一块墙在三个镜头面积差 2 倍 | 用屏幕像素面积乘系数；没做地面/墙面单应；跨深度量面积 | `findHomography` ≥4 点、RMS ≤2 px；面积用世界多边形；逐镜重算 | AS-20/21、MV-16 |
| 70 | 近景接触容差 7 cm 被说成"全片 2 cm"，远景穿模判不出 | 全片一个容差；只算像素项，漏锚/Hc/深度/模型项 | 逐镜传播 `σ_contact`，取 2σ；远景更宽；记录 `tolerance_m` 与各项贡献 | MV-27、AS-09 |
| 71 | 把示例视频的帧数/分辨率/镜头数复制到新项目，或只改 `n_frames` 不改帧号/镜头范围校验 | 示例 Schema 把 3438×1440、251 帧和 S1–S4 写成常数，且镜头 ID 不存在时曾被跳过 | 从输入视频完整解码生成 W/H/N、镜头检测生成 K/范围；统一按 N 动态校验所有引用帧与镜头覆盖 | `asset-survey-contract.md`；`as_validate.py`
