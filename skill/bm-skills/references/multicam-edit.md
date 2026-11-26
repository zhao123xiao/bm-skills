# 多 Scene / 多机位：切机位与批渲染（Blender 4.5 本机实测）

2026-11-17 在 Blender 4.5.16 上逐项复现，证据 `D:\3D-test\whitebox-research\20261117d\sub-blender-ops\`（`blender-ops-rules.md`、`out/01-markers.json`、`out/06-blackout.json`）。相机识别一律按**渲染像素**判定（每机位独有色块 → mean-RGB/MAD），不读 `scene.camera`。

## 1 同一 Scene 内切机位（marker）

```python
for f, cam in [(68, cam_a), (83, cam_c)]:
    m = scene.timeline_markers.new(cam.name, frame=f)
    m.camera = cam            # 等价 UI: 选中 marker → Ctrl-B "Bind Camera to Markers"
```

- **切换帧 = marker 所在帧本身**。实测 frame 9→CAM_A、10→CAM_B、20→CAM_C，与参考图 MAD=0.0。
- `bpy.ops.marker.camera_bind()` 在后台**直接 poll 失败**（没有 TIMELINE area）——脚本里一律直接赋 `marker.camera`。
- 三种渲染都会按 marker 自动切：`render(animation=True)`、逐帧 `frame_set + write_still`、CLI `-f N`；三者像素分组一致（CAM_A 1–9 / CAM_B 10–19 / CAM_C 20–24）。
- **审计陷阱**：`render_pre` handler 里读 `scene.camera` **晚一帧**（会记成 CAM_C:1 / CAM_A:2–10），别用它判断"切机位滞后"。以输出图为准。

## 2 逐 Scene 批渲染（最常踩的坑）

只改 `scene.render.filepath` 不切活动 scene → **只渲活动 scene**，多个 scene 只产出一个文件（实测 2 个 scene 只出 1 个）。

```python
# 推荐：scene= 传场景名字符串，不改 context，且用目标 scene 自己的帧范围与 filepath
for sc in bpy.data.scenes:
    sc.render.filepath = f"//renders/{sc.name}/"
    bpy.ops.render.render(scene=sc.name, animation=True)   # 传 Scene 对象会 TypeError

# 次选：
# bpy.context.window.scene = sc   # bpy.context.scene 是只读，赋值会 AttributeError
# bpy.ops.render.render(animation=True)
```

- `scene=` 形参官方说明："Scene to render, current scene if not specified"。
- 单帧 `write_still` **不会自动补帧号**：`filepath="shot_"` 直接写 `shot_.png`；逐帧循环必须自己拼 `f"{f:04d}.png"`。
- 动画渲染会自动补帧号：无 `#` → `plain0001.png`；`##` → `pad_01.png`；`//` 解析到 **.blend 所在目录**。
- 多 scene 共用同一 `filepath` 会**静默覆盖**（帧段重叠时 4 个应变 2 个，后渲的赢）→ 每 scene 一个子目录。
- **CLI**：`-S` 必须写在 `-o` 之前（`-o` 只作用于"解析到它时"的活动 scene，写反会被忽略并写回旧路径）；`-f`/`-a` 永远最后；`-a` 只渲 `-S` 指定的 scene，不会渲全部。

## 3 Action Slot（4.4+）

- `keyframe_insert` 自动建 Action + slot（`identifier="OB"+对象名`），每个对象各一个，所以正常情况下不串。
- 把已有 Action 赋给别的对象而不设 slot → `action_slot=None` → **静默不动**（实测静止值 99.0 一直不变）；只有两个对象共用同一个 slot 才会串（B 被 A 的曲线驱动）。
- 批量脚本里断言：`assert obj.animation_data.action_slot is not None`。
- 复用 Action 给别的对象：`slot = act.slots.new(id_type="OBJECT", name=obj.name)`（这是**实例方法**，`bpy.types.ActionSlots.new` 不存在），再 `ad.action_slot = slot`。
- 多 Scene 共享同一 rig（`scene.copy()` 的常见结果）时，用一条全片 action + 每 Scene 帧区间；逐 Scene 换 action 会互相覆盖（见 `character-l3.md` §3.4）。

## 4 角色尺度修正的三种做法（代价不同）

| 做法 | 效果 | 代价 |
|---|---|---|
| A. 放大场景 | 角色保持原样 | 门/层高/机位全部重算；有原片真实门高时不适用 |
| B. `armature.scale` | 最快，IK 仍锁脚（`foot_to_target_dist` 恒 0） | 独立 IK target 不随 scale 缩放 → 腿被拉长，必须重摆；root 位移按新 scale 换算 |
| C. apply scale | 把 scale 烘进 rest bone；外观高度不变，object scale→1 | 官方 Apply 手册明说 armature **does not affect pose locations** → 已有关键帧的 root motion 世界位移按比例缩小（S=2 时 f10 世界 x 从 1.0→0.5）；"apply 完角色走不到位"的根因 |

- mesh 已 parent 到 armature 时，只选 armature apply 即可（与两者一起选逐项结果相同）。
- previz 原则：**改角色不改场景**（场景承载门高、层高、机位高这些外部真值）；尺度基准用米制、Z-up、脚在 z=0。

## 5 黑场 / 暗场段

- 只把灯 `data.energy` 打到 0 **不够**：world 还在亮，luma 121.5→106.2（几乎没黑）。必须**灯 + world Strength 同时归 0** → luma 0.086（实质全黑，EEVEE 与 Cycles 一致）。
- **最稳是曝光关键帧**：`scene.view_settings.exposure` 打 key，插值设 **CONSTANT** → f5 仍 121.5、f6 瞬间 0.086。默认 BEZIER 会提前变暗（f3 就 19.2）。
- `energy` 必须打在 `light.data` 上（`obj.keyframe_insert("energy")` → TypeError）。
- EEVEE 的"黑"只能到 1/255；4.5 `Object.holdout` **不存在**（`LayerCollection.holdout` 赋值无效），别用它做遮挡黑。
- 白模里推荐"可判读优先"：暗段用 **≥base 0.05 且 8-bit ≥12/255、中间调 ≥12%** 保留轮廓，而不是纯黑（见 `shot-grammar.md` §6）。

## 6 检查清单

- [ ] marker 绑定后，逐帧渲染抽查切点前后各 1 帧，确认相机已换
- [ ] 逐 Scene 渲染用 `scene=` 或先切 `window.scene`；产物目录按 scene 分子目录
- [ ] `assert action_slot is not None`；多 Scene 共享 rig 时确认只有一条 action
- [ ] 改 scale 后重摆腿/脚、重算 root 位移与相机眼高
- [ ] 暗段先渲 3 帧（亮段末、暗段首、暗段中）核对 luma，不用整段渲完才发现
- [ ] 审计看输出像素，不看 handler / `scene.camera` / `Saved:` 日志