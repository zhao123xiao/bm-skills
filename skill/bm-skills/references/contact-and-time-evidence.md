# Contact and Time Evidence

Status: implementation boundary for `tools/frame_audit.py`. `tests/blender_contact_timeline_case.py` passed in Blender 4.5.16 and 5.2.4; per-version logs and JSON reports are recorded under the validation evidence directory.

## Contact algorithm boundary

The tool is an auditor, not a footskate cleanup solver. Kovar, Schreiner, and Gleicher formulate cleanup as skeletal motion **with annotated footplant constraints**, then solve those constraints while smoothing the motion edits. Their paper and University of Wisconsin C++ release are concrete references for a later correction stage; this audit does not infer plant annotations, solve IK, or alter animation. See the [paper](https://research.cs.wisc.edu/graphics/Papers/Gleicher/Mocap/cleanup.pdf) and the [authors' solver page and source release](https://research.cs.wisc.edu/graphics/Gallery/FootskateSolver/).

For each configured window and each of the selected bone's head and tail proxies, the auditor stores an anchor. With no target object, every later proxy sample is compared to its segment's first world-space anchor. With `target_object`, each segment's first proxy is transformed into target-local coordinates; that local anchor is transformed by the target's evaluated world matrix at each sampled frame. A segment starts at the window start, after a sampling gap, or at a declared cut destination inside the window. This prevents an intentional shot re-localization from being reported as physical foot sliding, while the independent cut-jump gate still fails undeclared jumps. The maximum Euclidean residual over all segments in the inclusive window is compared to that window's `tolerance_m` (or the legacy `--contact-tol` default). Reports expose `continuity_state`, `cut_boundaries_index0`, and `continuity_exempted` so the skipped cross-cut continuity is explicit. This tests rigid object-relative anchoring while allowing a translating or rotating support to carry the contact point.

The moving-target method assumes the contacted material point remains fixed in the target object's local coordinates. It handles target translation, rotation, and object-level scale changes as represented by Blender's world matrix. It does not follow deforming mesh surfaces, changing topology, a sliding contact patch, or a contact point that intentionally rolls; those need a surface-coordinate/mesh correspondence model. Blender defines `Object.matrix_world` as the world-space transform; `Scene.frame_set()` updates evaluated scene objects for each sampled frame ([Blender 4.5 API](https://docs.blender.org/api/4.5/bpy.types.Scene.html), [Object API](https://docs.blender.org/api/current/bpy.types.Object.html)). Distance values are Blender world units labeled as meters, preserving the existing tool contract; interpret them as meters only when one Blender unit equals one meter (`scene.unit_settings.scale_length == 1`).

The endpoint proxies are deliberately weak evidence (骨骼端点代理). Bone head/tail positions do not measure the foot sole, heel/ball, palm plane, normal, contact area, penetration, friction, or whether the annotated interval is semantically a true contact. A pass means only that the supplied proxy remained within the configured residual. Use evaluated contact geometry and visual review where surface contact matters. Empty windows report `contact.status = unknown`; the overall `audit_status` is `incomplete`, never a contact pass.

## Time and cut semantics

This tool's established CLI spans (`--frames A:B`, `--contact bone=A:B`) are **inclusive at both ends** to preserve the existing command contract. The source index `i` maps to Blender frame `scene.frame_start + i`, and reports include both the Blender frame and source index. A cut index denotes the first source frame of the new shot. Thus a jump from source index `i-1` to `i` is declared by `i`; the predecessor is sampled when a cut is on the first inspected index, and cut results are limited to destinations inside the inspection range. Cut indices must fit the scene's source-index range. Contact windows must fit the scene range but may extend outside the inspection range. Their bone/target samples are still evaluated, while wall/floor collision rows remain limited to inspected frames; each contact result says `within_inspection` only when its full window is covered, otherwise `outside_inspection`.

OpenTimelineIO's `TimeRange` instead models a left-closed, right-open interval `[start, end)`; its documentation defines the exclusive endpoint as the first sample outside the range ([OTIO time-range tutorial](https://github.com/AcademySoftwareFoundation/OpenTimelineIO/blob/main/docs/tutorials/time-ranges.md), [API](https://opentimelineio.readthedocs.io/en/latest/api/python/opentimelineio.opentime.html)). That convention is useful for adjacent editorial clips, but is not silently substituted for this tool's inclusive frame-index CLI. Converting an OTIO range requires mapping its exclusive end to the final included sample (typically `end - 1` for integer-rate frame indices), with rate/timecode conversion handled explicitly upstream.

## JSON windows

Use `--contact-json` instead of `--contact` when windows repeat a bone, use a moving support, or need different tolerances:

```json
{
  "windows": [
    {"bone": "foot_ik.L", "start_index0": 180, "end_index0": 212,
     "target_object": "MovingPlatform", "tolerance_m": 0.02},
    {"bone": "foot_ik.L", "start_index0": 230, "end_index0": 244,
     "tolerance_m": 0.01}
  ]
}
```

The target is optional; without it the window is world-locked. JSON windows and the legacy CLI option cannot be combined. Every endpoint result reports its inclusive source range, `range_status` (`within_inspection` or `outside_inspection`), derived `semantic_state` (`world_locked` or `object_relative`), cut continuity state, target, tolerance, maximum deviation, and failure flag. The semantic state describes the coordinate-space check, not an independently verified physical contact label.

## Reproduction evidence

`D:\3D-test\whitebox-skill-work\bm-skills-1.4.0-validation\contact\validation-status.json` records Python and Blender results. Blender 4.5.16 and 5.2.4 reports, logs, scene files, and inputs are stored in version-named subdirectories. The case exercises scene start frame zero and nonzero, first/last sampled indices, a cut at the first inspected frame and its predecessor, fully and partially out-of-subset contact windows, out-of-scene windows and cuts, a translating/rotating target, two windows on one bone, per-window tolerances, declared/undeclared cut results, and an empty contact configuration. The test scene is synthetic and does not constitute production-shot acceptance.
