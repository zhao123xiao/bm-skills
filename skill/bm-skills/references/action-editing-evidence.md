# Blender Action Editing Evidence

## Core rule

An action edit must be scoped to the named armature, its bound Action, active Action Slot, validated pose bone, requested channel and requested frame. Do not iterate over every Action to change interpolation or apply a normal character motion plan.

## First-party references

- Blender 4.4 Python API release notes document Action Slots, slot-specific channelbags and legacy compatibility APIs.
- Blender 5.0 Python API release notes document slot-specific curve access and removal of legacy `action.fcurves`, `action.groups` and `action.id_root` properties.
- Blender Python API documentation describes `Action`, `ActionSlot` and `ActionChannelbag`. A channelbag contains curves for one slot.
- Blender API migration guidance recommends a stable slot/identifier over an unstable numeric handle.

## Application and boundaries

- Resolve curves through `rig.animation_data.action`, `rig.animation_data.action_slot`, each Action layer/strip, and `strip.channelbag(slot)`. Do not use `action.fcurves` as a cross-slot view.
- Use `PoseBone.keyframe_insert` for validated target channels so Blender resolves the bound Action Slot. Verify that the slot targets an Object. If an Action is shared, isolate the target binding before inserting keys.
- Validate the complete plan before changing pose properties, metadata or animation curves. Unknown bones, structural bones, unsupported channels, malformed values and invalid rotations reject the whole plan.
- Inserting a key at an existing frame updates that target channel value. The existing interpolation is not reset. New points use Blender's insertion behavior. This does not promise to preserve handles if a caller later edits them.
- Drivers, constraints, NLA strips, linked/read-only Actions, library overrides and versions before the slot API need separate handling.

## Required regression coverage

A version-specific Blender integration fixture should load a disposable project without saving and check whole-plan rejection before writes, insertion into the intended slot, shared-Action isolation, unchanged unrelated object/scene Actions and preservation of existing interpolation. Record the fixture source revision, Blender version, input/output hashes and validation result. Test evidence belongs in the task evidence store, not in this reusable reference.
