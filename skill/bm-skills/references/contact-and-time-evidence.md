# 接触与时间证据

本文定义接触审计工具的实现边界。具体合成 fixture、Blender 版本、运行日志和结果只保存在验证证据目录，不构成任何生产镜头验收。

## 1. 接触算法边界

审计器不是脚滑清理求解器。接触清理通常需要带有脚部支撑约束的骨骼运动编辑和后续平滑。当前审计器不推断 plant 标记、不解 IK、不修改动画。

对每个配置窗口和选定骨骼的头/尾代理保存 anchor。没有目标对象时，后续样本与窗口首个世界空间 anchor 比较。声明目标对象时，将首个代理转换到目标局部坐标，再随目标 evaluated world matrix 变换。窗口起点、采样间隔后或声明切点目的帧都可建立新的 segment anchor。这样能区分有意镜头重定位和接触滑移，但独立的切点跳变门仍检查未声明跳变。

移动目标方法假设被接触的材料点在目标局部坐标中保持固定。它可处理目标平移、旋转和对象级缩放，不处理变形表面、拓扑变化、滚动接触或滑动接触面。后者需表面坐标或网格对应模型。

代理是弱证据。骨骼头尾不代表脚底、掌面、法线、面积、穿透、摩擦或语义接触。通过只表示所给代理残差在配置范围内。涉及真实表面时，须使用 evaluated mesh 和视觉复核。空窗口或缺少配置写 `unknown/incomplete`，不能记接触通过。

## 2. 时间与切点

工具命令的帧区间开闭规则由当前 CLI 契约明确并写入报告。source index 映射到 Blender frame 的关系、PTS、time_base 和 Scene 起始帧必须绑定配置。切点索引表示新镜头的第一帧，前一帧与目的帧均按声明范围检查。OTIO 的左闭右开区间不可无说明地替代工具的帧索引区间。

接触窗口必须适配场景范围。若完整窗口未覆盖检查范围，报告 `within_inspection=false`，不把部分覆盖当整窗通过。碰撞、墙面和地面检查也要说明其覆盖范围。

## 3. 报告要求

每个结果包含测点、目标、坐标系、帧/PTS 范围、阈值来源、残差、切点边界、连续性状态、覆盖状态和 unknown 原因。工具验证成功不代表动作、接触语义或视觉审核通过。

## Contact algorithm boundary

The tool is an auditor, not a footskate cleanup solver. Kovar, Schreiner, and Gleicher formulate cleanup as skeletal motion **with annotated footplant constraints**, then solve those constraints while smoothing the motion edits. Their paper and University of Wisconsin C++ release are concrete references for a later correction stage; this audit does not infer plant annotations, solve IK, or alter animation. See the [paper](https://research.cs.wisc.edu/graphics/Papers/Gleicher/Mocap/cleanup.pdf) and the [authors' solver page and source release](https://research.cs.wisc.edu/graphics/Gallery/FootskateSolver/).

For each configured window and each of the selected bone's head and tail proxies, the auditor stores an anchor. With no target object, every later proxy sample is compared to its segment's first world-space anchor. With `target_object`, each segment's first proxy is transformed into target-local coordinates; that local anchor is transformed by the target's evaluated world matrix at each sampled frame. A segment starts at the window start, after a sampling gap, or at a declared cut destination inside the window. This prevents an intentional shot re-localization from being reported as physical foot sliding, while the independent cut-jump gate still fails undeclared jumps. The maximum Euclidean residual over all segments in the inclusive window is compared to that window's `tolerance_m` (or the legacy `--contact-tol` default). Reports expose `continuity_state`, `cut_boundaries_index0`, and `continuity_exempted` so the skipped cross-cut continuity is explicit. This tests rigid object-relative anchoring while allowing a translating or rotating support to carry the contact point.

The moving-target method assumes the contacted material point remains fixed in the target object's local coordinates. It handles target translation, rotation, and object-level scale changes as represented by Blender's world matrix. It does not follow deforming mesh surfaces, changing topology, a sliding contact patch, or a contact point that intentionally rolls; those need a surface-coordinate/mesh correspondence model. Blender defines `Object.matrix_world` as the world-space transform; `Scene.frame_set()` updates evaluated scene objects for each sampled frame ([Blender 4.5 API](https://docs.blender.org/api/4.5/bpy.types.Scene.html), [Object API](https://docs.blender.org/api/current/bpy.types.Object.html)). Distance values are Blender world units labeled as meters, preserving the existing tool contract; interpret them as meters only when one Blender unit equals one meter (`scene.unit_settings.scale_length == 1`).

The endpoint proxies are deliberately weak evidence (骨骼端点代理). Bone head/tail positions do not measure the foot sole, heel/ball, palm plane, normal, contact area, penetration, friction, or whether the annotated interval is semantically a true contact. A pass means only that the supplied proxy remained within the configured residual. Use evaluated contact geometry and visual review where surface contact matters. Empty windows report `contact.status = unknown`; the overall `audit_status` is `incomplete`, never a contact pass.

## Time and cut semantics

This tool's established CLI spans (`--frames A:B`, `--contact bone=A:B`) are **inclusive at both ends** to preserve the existing command contract. The source index `i` maps to Blender frame `scene.frame_start + i`, and reports include both the Blender frame and source index. A cut index denotes the first source frame of the new shot. Thus a jump from source index `i-1` to `i` is declared by `i`; the predecessor is sampled when a cut is on the first inspected index, and cut results are limited to destinations inside the inspection range. Cut indices must fit the scene's source-index range. Contact windows must fit the scene range but may extend outside the inspection range. Their bone/target samples are still evaluated, while wall/floor collision rows remain limited to inspected frames; each contact result says `within_inspection` only when its full window is covered, otherwise `outside_inspection`.

OpenTimelineIO's `TimeRange` instead models a left-closed, right-open interval `[start, end)`; its documentation defines the exclusive endpoint as the first sample outside the range ([OTIO time-range tutorial](https://github.com/AcademySoftwareFoundation/OpenTimelineIO/blob/main/docs/tutorials/time-ranges.md), [API](https://opentimelineio.readthedocs.io/en/latest/api/python/opentimelineio.opentime.html)). That convention is useful for adjacent editorial clips, but is not silently substituted for this tool's inclusive frame-index CLI. Converting an OTIO range requires mapping its exclusive end to the final included sample (typically `end - 1` for integer-rate frame indices), with rate/timecode conversion handled explicitly upstream.
