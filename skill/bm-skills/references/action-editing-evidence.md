# Blender Action Editing Evidence

## Findings

The 1.3.1 `_apply_motion` loop was not scoped to the edited armature. It walked every Action and rewrote every discovered keyframe's interpolation to `BEZIER`. That changes unrelated character, prop, camera, and scene animation, including the R2 companion's 132 `LINEAR` keys and the bottle's 18 `CONSTANT` keys. A motion plan must instead write only through its named armature's `animation_data`, bound Action, and active Action Slot. `keyframe_insert` on the validated pose bone writes the requested channels and frames; existing keys and interpolation outside those writes are left alone.

## First-party references

- Blender 4.4 Python API release notes: [Action Slots](https://projects.blender.org/blender/blender-developer-docs/src/branch/main/docs/release_notes/4.4/python_api.md#action-slots). They state that `action.fcurves` and `action.groups` are legacy compatibility APIs that operate only on the first slot, give the slot-specific channelbag replacement, and state those legacy properties were removed in Blender 5.0.
- Blender 5.0 Python API release notes: [Action API changes](https://projects.blender.org/blender/blender-developer-docs/src/branch/main/docs/release_notes/5.0/python_api.md). They document `action_ensure_channelbag_for_slot(action, slot)`, slot-specific curve access, and the removal of `action.fcurves`, `action.groups`, and `action.id_root`.
- Blender 4.5 Python API: [Action](https://docs.blender.org/api/4.5/bpy.types.Action.html), [ActionSlot](https://docs.blender.org/api/4.5/bpy.types.ActionSlot.html), and [ActionChannelbag](https://docs.blender.org/api/4.5/bpy.types.ActionChannelbag.html). The slot carries `target_id_type`; a channelbag contains curves for one slot.
- Blender animation API repair commit [226486aa91](https://projects.blender.org/blender/blender/commit/226486aa91): renamed `ActionKeyframeStrip.channels()` to `channelbag()`, changed the argument from a numeric slot handle to an `ActionSlot`, and explicitly recommends using the slot or its stable identifier rather than a handle. This is an API migration repair, not a fix for this add-on's global interpolation loop.
- Blender 4.4 official API migration examples also include the armature/object `keyframe_insert` path that creates the Action, layer, strip, channelbag, slot, and binding when animation data is absent.

## Application and boundaries

- Blender 4.5.16 and 5.2.4 use the layered Action model. Resolve curves through `rig.animation_data.action`, `rig.animation_data.action_slot`, each Action layer/strip, and `strip.channelbag(slot)`. Do not iterate `bpy.data.actions` when applying a normal character motion plan. Do not use `action.fcurves` as a cross-slot view: in 4.4/4.5 it exposes only the first slot, and it is removed in 5.0+.
- The add-on uses `PoseBone.keyframe_insert` for the requested target channels, which lets Blender resolve the bound Action Slot. The active slot must target an Object. If the Action is shared, copy it and restore the same slot identifier before inserting keys; other users keep the source Action.
- The complete plan is checked before pose properties, source metadata, or animation curves are changed. Unknown bones, `DEF-`/`MCH-`/`ORG-` targets, unsupported channels, malformed values, and invalid rotations cancel the whole plan.
- Inserting at a frame that already has a key necessarily updates that target channel's value. The add-on does not reset that point's interpolation; interpolation on new points is Blender's normal insertion default. This is not a retiming, interpolation conversion, NLA bake, or a promise to preserve modifiers/handles if a caller later explicitly edits them.
- Shared Action copying is scoped to the target object binding. Drivers, constraints, NLA strips, linked/read-only Actions, library overrides, and Blender versions before the slot API require separate handling and are not claimed by this validation.

## R2 validation

The integration case is `tests/blender_motion_isolation_case.py`. It loads the R2 `.blend` without saving, registers this add-on, and invokes `bpy.ops.whitebox.apply_plan(plan_type="MOTION")`. It checks whole-plan rejection before writes, target-slot insertion, shared-Action isolation, unchanged pianist and bottle Actions, and retention of existing interpolation. The run record belongs outside the project at `D:/3D-test/whitebox-skill-work/bm-skills-1.4.0-validation/animation/`.
