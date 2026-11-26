"""Blender authoring tools for AI-assisted whitebox video reconstruction."""
bl_info = {
    "name": "Whitebox Video Workflow",
    "author": "OpenAI",
    "version": (0, 2, 0),
    "blender": (4, 5, 0),
    "location": "View3D > Sidebar > Whitebox",
    "description": "Build editable L3-based whitebox scenes from shot plans",
    "category": "Animation",
}

import json
import hashlib
import math
import subprocess
from datetime import date
from pathlib import Path

import bpy
from mathutils import Vector


PALETTE = ("#D63E3E", "#2E6BD8", "#2F9E5A", "#D9A013")
ADDON_COLLECTIONS = ("WB_Environment", "WB_Characters", "WB_Cameras", "WB_Lighting")


def _resolve(path):
    return Path(bpy.path.abspath(path)).expanduser().resolve()


def _linear_channel(value):
    channel = int(value, 16) / 255.0
    return channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4


def _color(hex_value):
    return tuple(_linear_channel(hex_value[index:index + 2]) for index in (1, 3, 5)) + (1.0,)


def _get_collection(name):
    collection = bpy.data.collections.get(name)
    if collection is None:
        collection = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(collection)
    return collection


def _set_active_collection(name):
    collection = _get_collection(name)
    layer = bpy.context.view_layer.layer_collection.children.get(collection.name)
    if layer:
        bpy.context.view_layer.active_layer_collection = layer
    return collection


def _look_at(obj, target):
    direction = Vector(target) - obj.location
    obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def _material(name, color, roughness=1.0):
    material = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    material.diffuse_color = color
    material.use_nodes = True
    principled = material.node_tree.nodes.get("Principled BSDF")
    if principled:
        principled.inputs["Base Color"].default_value = color
        principled.inputs["Roughness"].default_value = roughness
    return material


def _save_manifest():
    scene = bpy.context.scene
    project_path = Path(bpy.path.abspath(scene.whitebox_project_file)) if scene.whitebox_project_file else Path(bpy.path.abspath("//"))
    project_dir = project_path.resolve().parent if project_path.suffix else project_path.resolve()
    manifest = {
        "schema_version": "1.0.0",
        "whitebox_source": {
            "mode": "ai",
            "model": "GPT-6.1 Sol (Codex runtime; user-reported)",
            "version": "user-provided runtime",
            "date": date.today().isoformat(),
            "prompt_or_input": bpy.path.abspath(scene.whitebox_source_video),
        },
        "sample": {
            "id": scene.whitebox_sample_id,
            "source_path": bpy.path.abspath(scene.whitebox_source_video),
            "source_sha256": None,
            "fps": scene.render.fps,
            "frame_count": scene.frame_end - scene.frame_start + 1,
            "width": scene.render.resolution_x,
            "height": scene.render.resolution_y,
        },
        "shots": [],
        "characters": [
            {"identity": "character_01", "index": 1, "color_hex": PALETTE[0], "object": "L3", "rig": "rig"}
        ] if bpy.data.objects.get("L3") else [],
        "status": {
            "stage": scene.whitebox_stage,
            "visual_qa": "unverified",
            "reopen_qa": "unverified",
            "final_human_review": "pending",
            "blocked_reason": "awaiting_user_shot_review",
        },
    }
    source_path = Path(bpy.path.abspath(scene.whitebox_source_video))
    if source_path.is_file():
        digest = hashlib.sha256()
        with source_path.open("rb") as source_stream:
            for chunk in iter(lambda: source_stream.read(1024 * 1024), b""):
                digest.update(chunk)
        manifest["sample"]["source_sha256"] = digest.hexdigest()
    markers = sorted(scene.timeline_markers, key=lambda marker: marker.frame)
    if not markers or markers[0].frame > scene.frame_start:
        manifest["shots"].append({"shot_id": "shot_001", "start_frame": scene.frame_start,
                                  "end_frame": markers[0].frame - 1 if markers else scene.frame_end})
    for index, marker in enumerate(markers):
        end_frame = markers[index + 1].frame - 1 if index + 1 < len(markers) else scene.frame_end
        manifest["shots"].append({"shot_id": marker.name, "start_frame": marker.frame, "end_frame": end_frame})
    output = project_dir / "whitebox-handoff.json"
    output.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return output


class WHITEBOX_OT_create_project(bpy.types.Operator):
    bl_idname = "whitebox.create_project"
    bl_label = "Create Whitebox Project"
    bl_description = "Create a new editable project, import the L3 rig, and set source timing"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        scene = context.scene
        source = _resolve(scene.whitebox_source_video)
        rig_path = _resolve(scene.whitebox_l3_reference)
        output = _resolve(scene.whitebox_project_file)
        if not source.is_file() or not rig_path.is_file():
            self.report({"ERROR"}, "Select an existing source video and L3 reference .blend")
            return {"CANCELLED"}
        if output.suffix.lower() != ".blend" or output in {source, rig_path}:
            self.report({"ERROR"}, "Project output must be a .blend path separate from source media and L3 reference")
            return {"CANCELLED"}
        if output.exists():
            self.report({"ERROR"}, f"Refusing to overwrite existing project: {output}")
            return {"CANCELLED"}
        try:
            probe = subprocess.run(
                [scene.whitebox_ffprobe, "-v", "error", "-count_frames", "-show_streams", "-of", "json", str(source)],
                check=True, capture_output=True, text=True,
            )
            streams = json.loads(probe.stdout).get("streams", [])
            video = next(stream for stream in streams if stream.get("codec_type") == "video")
            fps_text = video.get("avg_frame_rate", "24/1")
            numerator, denominator = (int(part) for part in fps_text.split("/", 1))
            fps = max(1, numerator)
        except (OSError, subprocess.SubprocessError, ValueError, KeyError, StopIteration, json.JSONDecodeError) as error:
            self.report({"ERROR"}, f"Could not inspect source media: {error}")
            return {"CANCELLED"}

        output.parent.mkdir(parents=True, exist_ok=True)
        for obj in list(bpy.data.objects):
            bpy.data.objects.remove(obj, do_unlink=True)
        for collection in ADDON_COLLECTIONS:
            _get_collection(collection)
        scene.render.fps = fps
        scene.render.fps_base = denominator
        scene.render.resolution_x = int(video.get("width", 1920))
        scene.render.resolution_y = int(video.get("height", 1080))
        scene.frame_start = 0
        scene.frame_end = max(1, int(video.get("nb_read_frames", video.get("nb_frames", 250))) - 1)
        scene.render.engine = "CYCLES"
        scene.cycles.samples = 16
        scene.render.film_transparent = False
        scene.world.color = (0.08, 0.08, 0.08)
        scene.whitebox_sample_id = scene.whitebox_sample_id or source.stem[:32]
        scene.whitebox_stage = "init"
        scene.whitebox_source_video = str(source)
        scene.whitebox_l3_reference = str(rig_path)
        scene.whitebox_project_file = str(output)

        camera_data = bpy.data.cameras.new("WB_Camera")
        camera = bpy.data.objects.new("WB_Camera", camera_data)
        _get_collection("WB_Cameras").objects.link(camera)
        camera.location = (0, -8, 2.4)
        _look_at(camera, (0, 0, 1.2))
        scene.camera = camera
        try:
            clip = bpy.data.movieclips.load(str(source), check_existing=True)
            background = camera_data.background_images.new()
            background.source = "MOVIE_CLIP"
            background.clip = clip
            background.display_depth = "BACK"
            background.alpha = 0.5
            background.frame_method = "FIT"
        except RuntimeError:
            pass
        try:
            editor = scene.sequence_editor_create()
            editor.strips.new_sound("WB_Source_Audio", str(source), channel=1, frame_start=0)
        except (AttributeError, RuntimeError):
            pass

        ground_material = _material("WB_Scene_Gray", (0.32, 0.32, 0.32, 1))
        bpy.ops.mesh.primitive_plane_add(size=20, location=(0, 0, 0))
        ground = context.object
        ground.name = "WB_Ground"
        ground.data.materials.append(ground_material)
        for collection in list(ground.users_collection):
            collection.objects.unlink(ground)
        _get_collection("WB_Environment").objects.link(ground)

        light_data = bpy.data.lights.new("WB_Key", type="AREA")
        light_data.energy = 1500
        light_data.shape = "DISK"
        light_data.size = 5
        light = bpy.data.objects.new("WB_Key", light_data)
        _get_collection("WB_Lighting").objects.link(light)
        light.location = (0, -4, 6)
        _look_at(light, (0, 0, 0))

        wanted = []
        with bpy.data.libraries.load(str(rig_path), link=False) as (data_from, data_to):
            wanted = [name for name in data_from.objects if name in {"L3", "rig"} or name.startswith("WGT-")]
            data_to.objects = wanted
        character_collection = _get_collection("WB_Characters")
        for obj in data_to.objects:
            if obj:
                character_collection.objects.link(obj)
        character = bpy.data.objects.get("L3")
        if not character or character.type != "MESH" or not bpy.data.objects.get("rig"):
            self.report({"ERROR"}, "Reference file did not provide the required L3 mesh and rig")
            return {"CANCELLED"}
        character.location = (0, 0, 0)
        l3_digest = hashlib.sha256()
        with rig_path.open("rb") as rig_stream:
            for block in iter(lambda: rig_stream.read(1024 * 1024), b""):
                l3_digest.update(block)
        character["l3_asset_sha256"] = l3_digest.hexdigest()
        bpy.data.objects["rig"]["l3_asset_sha256"] = l3_digest.hexdigest()
        character["whitebox_character_id"] = "character_01"
        character["whitebox_source"] = json.dumps({
            "mode": "ai",
            "model": "GPT-6.1 Sol (Codex runtime; user-reported)",
            "version": "user-provided runtime",
            "date": date.today().isoformat(),
            "input_reference": str(source),
        }, ensure_ascii=False)
        role_material = _material("WB_Role_01_Red", _color(PALETTE[0]))
        character.data.materials.clear()
        character.data.materials.append(role_material)

        bpy.ops.wm.save_as_mainfile(filepath=str(output))
        _save_manifest()
        self.report({"INFO"}, f"Created project: {output}")
        return {"FINISHED"}


class WHITEBOX_OT_apply_plan(bpy.types.Operator):
    bl_idname = "whitebox.apply_plan"
    bl_label = "Apply AI Plan JSON"
    bl_description = "Apply an editable scene, camera, or L3 pose plan generated by Codex"
    bl_options = {"REGISTER", "UNDO"}

    plan_type: bpy.props.EnumProperty(items=[
        ("SCENE", "Scene", "Create simple environment geometry"),
        ("CAMERA", "Camera", "Apply per-shot camera keys"),
        ("MOTION", "Motion", "Keyframe the L3 rig pose bones"),
    ])

    def execute(self, context):
        scene = context.scene
        plan_path = _resolve(scene.whitebox_plan_file)
        try:
            plan = json.loads(plan_path.read_text(encoding="utf-8-sig"))
        except (OSError, json.JSONDecodeError) as error:
            self.report({"ERROR"}, f"Cannot read plan JSON: {error}")
            return {"CANCELLED"}
        if self.plan_type == "SCENE":
            self._apply_scene(context, plan)
            scene.whitebox_stage = "scene"
        elif self.plan_type == "CAMERA":
            self._apply_camera(context, plan)
            scene.whitebox_stage = "camera"
        else:
            error = self._apply_motion(context, plan)
            if error:
                self.report({"ERROR"}, error)
                return {"CANCELLED"}
            scene.whitebox_stage = "action"
        try:
            _save_manifest()
        except OSError as error:
            self.report({"WARNING"}, f"Plan applied; handoff manifest not saved: {error}")
        return {"FINISHED"}

    @staticmethod
    def _apply_scene(context, plan):
        collection = _get_collection("WB_Environment")
        gray = _material("WB_Scene_Gray", (0.32, 0.32, 0.32, 1))
        for entity in plan.get("objects", []):
            shape = entity.get("shape", "cube").upper()
            location = entity.get("location", [0, 0, 1])
            scale = entity.get("scale", [1, 1, 1])
            if shape == "PLANE":
                bpy.ops.mesh.primitive_plane_add(size=1, location=location)
            elif shape == "SPHERE":
                bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=8, location=location)
            elif shape == "CYLINDER":
                bpy.ops.mesh.primitive_cylinder_add(vertices=16, location=location)
            else:
                bpy.ops.mesh.primitive_cube_add(size=1, location=location)
            obj = context.object
            obj.name = str(entity.get("name", "WB_Blockout"))
            obj.scale = scale
            obj.data.materials.append(gray)
            for old_collection in list(obj.users_collection):
                old_collection.objects.unlink(obj)
            collection.objects.link(obj)
        lighting_collection = _get_collection("WB_Lighting")
        for obj in list(lighting_collection.objects):
            if obj.name.startswith("WB_AI_Light_"):
                bpy.data.objects.remove(obj, do_unlink=True)
        for index, light_plan in enumerate(plan.get("lights", []), start=1):
            light_type = str(light_plan.get("type", "AREA")).upper()
            if light_type not in {"AREA", "POINT", "SPOT", "SUN"}:
                continue
            light_data = bpy.data.lights.new(f"WB_AI_Light_{index:02d}", type=light_type)
            light_data.energy = float(light_plan.get("energy", 500))
            if light_type == "AREA":
                light_data.shape = str(light_plan.get("shape", "DISK")).upper()
                light_data.size = float(light_plan.get("size", 2.0))
            elif light_type in {"POINT", "SPOT"}:
                light_data.shadow_soft_size = float(light_plan.get("size", 0.25))
            if light_type == "SPOT":
                light_data.spot_size = math.radians(float(light_plan.get("spot_size_degrees", 45)))
                light_data.spot_blend = float(light_plan.get("spot_blend", 0.2))
            color_hex = light_plan.get("color_hex")
            if color_hex:
                light_data.color = _color(color_hex)[:3]
            light_obj = bpy.data.objects.new(light_data.name, light_data)
            lighting_collection.objects.link(light_obj)
            light_obj.location = light_plan.get("location", [0, -3, 4])
            if "look_at" in light_plan:
                _look_at(light_obj, light_plan["look_at"])

    @staticmethod
    def _apply_camera(context, plan):
        scene = context.scene
        camera = scene.camera or bpy.data.objects.get("WB_Camera")
        if not camera:
            raise RuntimeError("Create a project camera before applying camera plans")
        scene.camera = camera
        for key in plan.get("keys", []):
            frame = int(key["frame"])
            camera.location = key.get("location", camera.location[:])
            if "rotation_euler" in key:
                camera.rotation_euler = key["rotation_euler"]
            elif "look_at" in key:
                _look_at(camera, key["look_at"])
            if "lens_mm" in key:
                camera.data.lens = float(key["lens_mm"])
            for path in ("location", "rotation_euler"):
                camera.keyframe_insert(data_path=path, frame=frame, group="AI Camera Plan")
            if "lens_mm" in key:
                camera.data.keyframe_insert(data_path="lens", frame=frame, group="AI Camera Plan")
        for marker in plan.get("shots", []):
            frame = int(marker["start_frame"])
            name = str(marker.get("shot_id", f"shot_{frame}"))
            if not scene.timeline_markers.get(name):
                scene.timeline_markers.new(name, frame=frame)

    @staticmethod
    def _apply_motion(context, plan):
        if not isinstance(plan, dict):
            return "Motion plan must be a JSON object"
        rig_name = plan.get("rig", "rig")
        if not isinstance(rig_name, str) or not rig_name:
            return "Motion plan rig must be a non-empty object name"
        rig = bpy.data.objects.get(rig_name)
        if not rig or rig.type != "ARMATURE":
            return f"The motion armature '{rig_name}' is not present in this project"
        keys = plan.get("keys")
        if not isinstance(keys, list) or not keys:
            return "Motion plan keys must be a non-empty list"

        supported = {"location": 3, "rotation_euler": 3, "rotation_quaternion": 4}
        writes = []
        for key_index, key in enumerate(keys):
            if not isinstance(key, dict) or set(key) != {"frame", "bones"}:
                return f"Motion key {key_index} must contain only frame and bones"
            frame = key["frame"]
            if isinstance(frame, bool) or not isinstance(frame, int):
                return f"Motion key {key_index} frame must be an integer"
            poses = key["bones"]
            if not isinstance(poses, dict) or not poses:
                return f"Motion key {key_index} bones must be a non-empty object"
            for bone_name, pose in poses.items():
                if not isinstance(bone_name, str) or not bone_name:
                    return f"Motion key {key_index} contains an invalid bone name"
                if bone_name.upper().startswith(("DEF-", "MCH-", "ORG-")):
                    return f"Motion plan cannot target deform/mechanism/organizational bone: {bone_name}"
                bone = rig.pose.bones.get(bone_name)
                if bone is None:
                    return f"Pose bone not found in L3 rig: {bone_name}"
                if not isinstance(pose, dict) or not pose or set(pose) - supported.keys():
                    return f"Motion pose for {bone_name} contains unsupported channels"
                if "rotation_euler" in pose and "rotation_quaternion" in pose:
                    return f"Motion pose for {bone_name} cannot set both Euler and quaternion rotation"
                for channel, size in supported.items():
                    if channel not in pose:
                        continue
                    value = pose[channel]
                    if (not isinstance(value, (list, tuple)) or len(value) != size
                            or any(isinstance(item, bool) or not isinstance(item, (int, float))
                                   or not math.isfinite(item) for item in value)):
                        return f"Motion {channel} for {bone_name} must contain {size} finite numbers"
                    writes.append((bone, channel, tuple(value), frame))

        animation_data = rig.animation_data
        if animation_data and animation_data.action:
            action = animation_data.action
            active_slot = getattr(animation_data, "action_slot", None)
            slots = getattr(action, "slots", None)
            if slots is not None and len(slots):
                if active_slot is None:
                    return "The target armature Action has no active Action Slot"
                if active_slot.target_id_type != "OBJECT":
                    return "The target armature Action Slot must target an Object"
        if animation_data and animation_data.action and animation_data.action.users > 1:
            action = animation_data.action
            old_slot = getattr(animation_data, "action_slot", None)
            slot_identifier = getattr(old_slot, "identifier", None)
            if len(action.slots) and slot_identifier is None:
                return "Cannot isolate a shared Action without an active Action Slot"
            copied = action.copy()
            animation_data.action = copied
            if slot_identifier is not None:
                slot = copied.slots.get(slot_identifier)
                if slot is None:
                    bpy.data.actions.remove(copied)
                    animation_data.action = action
                    return "Cannot preserve the active Action Slot on the shared Action copy"
                animation_data.action_slot = slot

        for bone, channel, value, frame in writes:
            if channel == "rotation_euler":
                bone.rotation_mode = "XYZ"
            elif channel == "rotation_quaternion":
                bone.rotation_mode = "QUATERNION"
            setattr(bone, channel, value)
            bone.keyframe_insert(data_path=channel, frame=frame, group=bone.name)
        rig["whitebox_source"] = json.dumps(plan.get("source", {}), ensure_ascii=False)
        return None


class WHITEBOX_OT_render_preview(bpy.types.Operator):
    bl_idname = "whitebox.render_preview"
    bl_label = "Render Current Frame Preview"
    bl_options = {"REGISTER"}

    def execute(self, context):
        scene = context.scene
        scene.render.resolution_percentage = 30
        scene.render.image_settings.file_format = "PNG"
        scene.render.filepath = bpy.path.abspath("//preview/frame_")
        try:
            bpy.ops.render.render(write_still=True)
            scene.whitebox_stage = "render"
            self.report({"INFO"}, "Preview rendered; compare against the matching source frame")
            return {"FINISHED"}
        except RuntimeError as error:
            self.report({"ERROR"}, f"Preview render failed: {error}")
            return {"CANCELLED"}


class WHITEBOX_OT_render_delivery(bpy.types.Operator):
    bl_idname = "whitebox.render_delivery"
    bl_label = "Render Final H.264 Delivery"
    bl_description = "Render a standards-oriented H.264/AAC MP4 copy without replacing source media"
    bl_options = {"REGISTER"}

    def execute(self, context):
        scene = context.scene
        source = _resolve(scene.whitebox_source_video)
        project = _resolve(scene.whitebox_project_file) if scene.whitebox_project_file else Path(bpy.data.filepath)
        if not source.is_file() or not project.suffix:
            self.report({"ERROR"}, "Save the project and select an existing source video first")
            return {"CANCELLED"}
        if min(scene.render.resolution_x, scene.render.resolution_y) < 1080:
            self.report({"ERROR"}, "Configured output short edge is below 1080; resolve any source/spec conflict first")
            return {"CANCELLED"}
        output_dir = project.parent / "delivery"
        output_dir.mkdir(parents=True, exist_ok=True)
        output = output_dir / f"{scene.whitebox_sample_id}_whitebox.mp4"
        if output.exists():
            self.report({"ERROR"}, f"Refusing to overwrite existing output: {output}")
            return {"CANCELLED"}
        old = {
            "percentage": scene.render.resolution_percentage,
            "file_format": scene.render.image_settings.file_format,
            "format": scene.render.ffmpeg.format,
            "codec": scene.render.ffmpeg.codec,
            "crf": scene.render.ffmpeg.constant_rate_factor,
            "audio_codec": scene.render.ffmpeg.audio_codec,
            "audio_bitrate": scene.render.ffmpeg.audio_bitrate,
            "audio_channels": scene.render.ffmpeg.audio_channels,
            "audio_mixrate": scene.render.ffmpeg.audio_mixrate,
            "filepath": scene.render.filepath,
            "use_sequencer": scene.render.use_sequencer,
        }
        try:
            scene.render.resolution_percentage = 100
            scene.render.image_settings.file_format = "FFMPEG"
            scene.render.ffmpeg.format = "MPEG4"
            scene.render.ffmpeg.codec = "H264"
            scene.render.ffmpeg.constant_rate_factor = "HIGH"
            scene.render.ffmpeg.audio_codec = "AAC"
            scene.render.ffmpeg.audio_bitrate = 320
            scene.render.ffmpeg.audio_channels = "STEREO"
            scene.render.ffmpeg.audio_mixrate = 44100
            scene.render.use_sequencer = True
            scene.render.filepath = str(output)
            bpy.ops.render.render(animation=True)
        except (RuntimeError, AttributeError) as error:
            self.report({"ERROR"}, f"Final render failed: {error}")
            return {"CANCELLED"}
        finally:
            scene.render.resolution_percentage = old["percentage"]
            scene.render.image_settings.file_format = old["file_format"]
            scene.render.ffmpeg.format = old["format"]
            scene.render.ffmpeg.codec = old["codec"]
            scene.render.ffmpeg.constant_rate_factor = old["crf"]
            scene.render.ffmpeg.audio_codec = old["audio_codec"]
            scene.render.ffmpeg.audio_bitrate = old["audio_bitrate"]
            scene.render.ffmpeg.audio_channels = old["audio_channels"]
            scene.render.ffmpeg.audio_mixrate = old["audio_mixrate"]
            scene.render.filepath = old["filepath"]
            scene.render.use_sequencer = old["use_sequencer"]
        scene.whitebox_stage = "render"
        self.report({"INFO"}, f"Rendered {output}; run media checks and compare to source")
        return {"FINISHED"}


class WHITEBOX_PT_panel(bpy.types.Panel):
    bl_label = "Whitebox Video"
    bl_idname = "WHITEBOX_PT_video"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Whitebox"

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        layout.prop(scene, "whitebox_sample_id")
        layout.prop(scene, "whitebox_source_video")
        layout.prop(scene, "whitebox_l3_reference")
        layout.prop(scene, "whitebox_project_file")
        layout.prop(scene, "whitebox_ffprobe")
        layout.operator("whitebox.create_project", icon="FILE_BLEND")
        layout.separator()
        layout.prop(scene, "whitebox_plan_file")
        for plan_type, label in (("SCENE", "Apply Scene"), ("CAMERA", "Apply Camera"), ("MOTION", "Apply L3 Motion")):
            operator = layout.operator("whitebox.apply_plan", text=label)
            operator.plan_type = plan_type
        layout.operator("whitebox.render_preview", icon="RENDER_STILL")
        layout.operator("whitebox.render_delivery", icon="RENDER_ANIMATION")
        layout.prop(scene, "whitebox_stage", text="Stage")
        layout.label(text="Final shot-by-shot review: user-owned", icon="INFO")


CLASSES = (
    WHITEBOX_OT_create_project,
    WHITEBOX_OT_apply_plan,
    WHITEBOX_OT_render_preview,
    WHITEBOX_OT_render_delivery,
    WHITEBOX_PT_panel,
)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.whitebox_sample_id = bpy.props.StringProperty(name="Sample ID")
    bpy.types.Scene.whitebox_source_video = bpy.props.StringProperty(name="Source Video", subtype="FILE_PATH")
    bpy.types.Scene.whitebox_l3_reference = bpy.props.StringProperty(name="L3 Reference Blend", subtype="FILE_PATH")
    bpy.types.Scene.whitebox_project_file = bpy.props.StringProperty(name="Project File", subtype="FILE_PATH")
    bpy.types.Scene.whitebox_plan_file = bpy.props.StringProperty(name="AI Plan JSON", subtype="FILE_PATH")
    bpy.types.Scene.whitebox_ffprobe = bpy.props.StringProperty(name="ffprobe", default="ffprobe")
    bpy.types.Scene.whitebox_stage = bpy.props.StringProperty(name="Stage", default="init")


def unregister():
    for name in (
        "whitebox_sample_id", "whitebox_source_video", "whitebox_l3_reference",
        "whitebox_project_file", "whitebox_plan_file", "whitebox_ffprobe", "whitebox_stage",
    ):
        if hasattr(bpy.types.Scene, name):
            delattr(bpy.types.Scene, name)
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)


if __name__ == "__main__":
    register()
