# Blender headless 纪律（跑批前必读）

> 来源：Blender 官方 CLI/手册 + 子代理对 16 页技能/MCP 文档的整理（`20261117c\sub-skills\skills-rules.md`）。
> 目的：让"自动化跑 Blender"**失败可见、结果可核、过程可复现**。白模流程里所有 `-b` 调用都按本文件。

## 1 命令行顺序（最常见的静默失败）

Blender 的官方反例（同一台机器、同一文件）：

| 写法 | 结果 |
|---|---|
| `blender -b f.blend -f 1 -o /tmp` | **不生效**：先渲染，后设输出路径 |
| `blender -b -o /tmp f.blend -f 1` | **不生效**：加载 .blend 会覆盖输出设置 |
| `blender -b f.blend -o //out/frame_#### -F PNG -f 1` | 正确：先开文件 → 再设输出 → 最后渲染 |

规则：**加载文件在前，所有输出/渲染参数在文件之后**。脚本模式同理：`-b file.blend -P script.py -- 参数`。

## 2 让失败变成非零退出码

默认情况下 Python 异常**不会**改变 Blender 退出码，自动化会"假成功"。

```powershell
& $env:WHITEBOX_BLENDER -b 'scene.blend' --python-exit-code 1 -P build.py -- --shot S03 --out 'D:\out'
if ($LASTEXITCODE -ne 0) { throw "blender failed: $LASTEXITCODE" }
```

- `--python-exit-code 1` 只对命令行脚本生效（0–255）。
- 只信 `$LASTEXITCODE`，不信 stdout 里的 "ok"。

## 3 版本与环境保护

1. 开工先写版本：`bpy.app.version` → 报告和 `.blend` 自定义属性；MCP 侧用 `get_addon_status`（Blender 版本 + addon 版本 + 已启用库），不靠文件名猜。
2. **`--factory-startup`**：忽略用户偏好与启动文件，保证同一脚本在不同机器一致。
3. 需要执行文件内脚本（如 `rig_ui.py`）时，显式允许；否则默认 **跳过**（本项目的 L3 就会打印 `scripts disabled ... skipping 'rig_ui.py'`）。
4. 长脚本用 `-P file.py`，**不要** `--python-expr`（平台参数长度限制会截断）。

## 4 渲染要"提交 + 核对"，不要"调用 + 相信"

渲染分钟级，MCP/HTTP 会超时；超时不等于失败。

固定流程：
1. 设 `filepath` 帧模板（如 `//out/frame_####`）与 `-F PNG`；
2. `bpy.ops.render.render(animation=True)` 或逐帧 `-f`；
3. **轮询产物目录**，直到帧数齐；
4. 核对：`frame_end - frame_start + 1 == PNG 数`，且无 0 字节；
5. 再用 ffmpeg 编码（5.x 已无 FFMPEG 输出格式，PNG 序列是唯一稳妥路径）。

**多 Scene 批渲染的唯一正确姿势**：`bpy.ops.render.render()` 只渲染**当前活动 scene**；对非活动 scene 调 `frame_set()` 不起作用（日志里 `Fra:` 会一直是上一个 scene 的帧）。

```python
for sname, frames in plan.items():
    sc = bpy.data.scenes[sname]
    bpy.context.window.scene = sc          # ← 缺这一行，全部渲成同一帧
    for f in frames:
        sc.frame_set(f)
        sc.render.filepath = out + f"/{sname}_f{f:05d}.png"
        bpy.ops.render.render(write_still=True)
```

实测：缺这行时 21 次渲染有 19 次写进同一个文件；补上后 21 个文件各不相同。渲染后必须核对文件数与哈希，不要看 `Saved:` 日志条数。

```powershell
$expected = $end - $start + 1
$got = (Get-ChildItem $outDir -Filter '*.png' | Where-Object Length -gt 0).Count
if ($got -ne $expected) { throw "render incomplete: $got/$expected" }
```

## 5 脚本纪律

- **分阶段落盘**：每阶段 `bpy.ops.wm.save_as_mainfile(copy=True)` 存序号副本；Blender 崩溃是进程消失，没有异常栈。
- **算子 poll 失败不是 bug**：`poll() failed, context is incorrect` → 用 `bpy.types.Context.temp_override(...)` 或直接调 `bpy.data`，不要重试三次。
- **Edit Mode 引用失效会直接崩**：退出编辑模式后不要再访问 `edit_bone`。
- 工具/插件当黑盒：先看 `--help`/工具描述探活，报错看返回值，不把整个源码读进上下文。

## 6 诊断只落盘，不自动修

借 CloudRig 的原则：**检测错误并给建议，绝不静默修补后照常交付**。

每阶段追加 `diagnostics.jsonl`：

```json
{"stage":"camera","code":"CAM_PARALLAX_ZERO","symptom":"纯旋转但用了通用解算","evidence":"tracks=6 parallax=0.02","suggested_fix":"Tripod 模式或手摆机位","auto_fixable":false}
```

- `auto_fixable` 恒为 `false`；修复必须由代理显式执行并留下前后对比。
- 诊断日志与报告一起交付；缺失视为"无证据"。

## 7 版本差异哨兵（4.x vs 5.x）

| 项 | 4.5 LTS（本项目） | 5.x |
|---|---|---|
| 渲染引擎名 | `BLENDER_EEVEE_NEXT` | 同名（`BLENDER_EEVEE` 已不可用） |
| 视频输出 | 支持 FFMPEG 容器 | **无 FFMPEG 输出**，走 PNG 序列 + 外部编码 |
| glTF 文档位置 | `addons/io_scene_gltf2` | 移到 `addons/scene_gltf2` |
| Action | 4.4+ 有 slot | 同左 |

未登记的版本 → 标 `unknown`，先跑"版本/引擎/输出/单位"四连探测再继续。

**反向兼容坑（实测）**：5.2 保存的 `.blend` 在 4.5 LTS 打开会报 `File written by newer Blender binary (502.45)`，且文件里存的引擎名 `BLENDER_EEVEE` 在 4.5 不存在（每个 scene 报一次 `Engine 'BLENDER_EEVEE' not available`），静默回落到别的引擎。做法：交付前**统一版本**并写进 handoff；脚本打开后立刻显式设 `scene.render.engine = "BLENDER_EEVEE_NEXT"` 并回读校验；不要假设"能打开就等于能正确渲染"。

## 8 检查清单

- [ ] 命令顺序：文件 → 输出/渲染参数；脚本用 `-P`
- [ ] `--python-exit-code 1` 已加，且检查了 `$LASTEXITCODE`
- [ ] `--factory-startup`（或明确记录为何不用）
- [ ] 版本号已写入报告与 `.blend`
- [ ] 渲染后核对了 PNG 帧数与 0 字节
- [ ] 关键阶段有 `.blend` 副本
- [ ] `diagnostics.jsonl` 存在且 `auto_fixable=false`