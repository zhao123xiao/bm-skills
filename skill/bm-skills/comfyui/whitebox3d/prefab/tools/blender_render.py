# -*- coding: utf-8 -*-
"""blender_render.py — 在 Blender 5.2.4 里做最小渲染验收

用途：
1) 验证 prefab 导入后的场景能被 EEVEE / Cycles 渲染
2) 输出真实耗时（供 A 轨排期）与设备信息（所选后端）
3) 打印 bpy.app.version_string（自动化纪律：先锁版本）

用法：
  blender -b -P tools/blender_render.py -- --manifest <out>/manifest.json --outdir <dir> \
      [--engine EEVEE|CYCLES] [--samples 16] [--res WxH]
"""
import argparse, json, os, sys, time
import bpy
from mathutils import Vector


def parse_args():
    argv = sys.argv
    argv = argv[argv.index("--") + 1:] if "--" in argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--engine", default="EEVEE")
    ap.add_argument("--samples", type=int, default=16)
    ap.add_argument("--res", default="960x408")
    ap.add_argument("--import-if-empty", action="store_true")
    ap.add_argument("--blend", default="", help="打开已有 .blend（使用其中相机，不重建）")
    return ap.parse_args(argv)


def import_objs(manifest_path: str):
    m = json.load(open(manifest_path, encoding="utf-8"))
    base = os.path.dirname(os.path.abspath(manifest_path))
    coll = bpy.data.collections.get("WHITEBOX") or bpy.data.collections.new("WHITEBOX")
    if coll.name not in bpy.context.scene.collection.children:
        bpy.context.scene.collection.children.link(coll)
    for a in m["assets"]:
        p = os.path.join(base, a["obj"])
        if not os.path.exists(p):
            raise FileNotFoundError(p)
        before = set(bpy.data.objects)
        bpy.ops.wm.obj_import(filepath=p, forward_axis='Y', up_axis='Z')
        for o in set(bpy.data.objects) - before:
            o.name = f"WB_{a['id']}_{a['prefab']}"
            for c in list(o.users_collection):
                c.objects.unlink(o)
            coll.objects.link(o)
    print("IMPORTED", len([o for o in bpy.data.objects if o.name.startswith("WB_")]))


def scene_bbox():
    mn = Vector((1e9, 1e9, 1e9)); mx = Vector((-1e9, -1e9, -1e9))
    n = 0
    for o in bpy.data.objects:
        if o.type != "MESH":
            continue
        n += 1
        for c in o.bound_box:
            w = o.matrix_world @ Vector(c)
            mn = Vector((min(mn[i], w[i]) for i in range(3)))
            mx = Vector((max(mx[i], w[i]) for i in range(3)))
    return mn, mx, n


def configure_cycles(scene, prefs, requested):
    """Choose only enumerated devices. Explicit backend requests must not become CPU success."""
    requested = requested.strip().upper()
    backends = ("OPTIX", "CUDA", "ONEAPI", "HIP", "METAL")
    if requested not in (*backends, "AUTO", "CPU"):
        raise ValueError(f"Unsupported WHITEBOX3D_CYCLES_DEVICE: {requested}")
    if requested != "CPU":
        for kind in (backends if requested == "AUTO" else (requested,)):
            try:
                prefs.compute_device_type = kind
                prefs.refresh_devices()
            except (TypeError, ValueError, RuntimeError):
                continue  # some backends are not compiled for this platform
            if any(d.type == kind for d in prefs.devices):
                for d in prefs.devices:
                    d.use = (d.type == kind)
                scene.cycles.device = "GPU"
                return kind
        if requested != "AUTO":
            raise RuntimeError(f"Blender Cycles did not enumerate any {requested} device")
    scene.cycles.device = "CPU"
    return "CPU"


def main():
    args = parse_args()
    print("BLENDER", bpy.app.version_string)
    os.makedirs(args.outdir, exist_ok=True)
    if args.blend:
        if not os.path.isfile(args.blend):
            raise FileNotFoundError(args.blend)
        bpy.ops.wm.open_mainfile(filepath=os.path.abspath(args.blend))
        if bpy.context.scene.camera is None:
            raise ValueError("Provided .blend has no active camera; apply a camera plan, or omit blend for a diagnostic preview.")
        print("USE_EXISTING_CAMERA", bpy.context.scene.camera.name)
    elif args.import_if_empty:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        import_objs(args.manifest)

    mn, mx, n = scene_bbox()
    print("MESH_OBJECTS", n)
    print("BBOX", [round(v, 3) for v in mn], [round(v, 3) for v in mx])

    if not n:
        raise ValueError("No mesh found; refusing to render an empty scene")
    sc = bpy.context.scene
    # Never replace an existing project's camera, lights, units or world.
    if not args.blend:
        # 单位：米
        sc.unit_settings.system = "METRIC"
        sc.unit_settings.scale_length = 1.0

        # 清理已有相机/灯，重建
        for o in [o for o in bpy.data.objects if o.type in ("CAMERA", "LIGHT")]:
            bpy.data.objects.remove(o, do_unlink=True)
        center = (mn + mx) / 2
        size = (mx - mn)
        cam_data = bpy.data.cameras.new("WB_CAM"); cam = bpy.data.objects.new("WB_CAM", cam_data)
        bpy.context.scene.collection.objects.link(cam)
        # 室内机位：放在房间内部靠后、平视中心（否则会被近墙挡住）
        eye = Vector((center.x - size.x * 0.06,
                      center.y - size.y * 0.34,
                      mn.z + size.z * 0.42))
        target = Vector((center.x, center.y + size.y * 0.05, mn.z + size.z * 0.38))
        cam.location = eye
        d = target - eye
        cam.rotation_euler = (d.to_track_quat("-Z", "Y").to_euler())
        cam_data.lens = 22
        cam_data.clip_start = 0.05
        cam_data.clip_end = 200.0
        sc.camera = cam

        sun = bpy.data.objects.new("WB_SUN", bpy.data.lights.new("WB_SUN", type="SUN"))
        bpy.context.scene.collection.objects.link(sun)
        sun.data.energy = 3.0
        sun.rotation_euler = (0.9, 0.2, 0.6)
        area = bpy.data.objects.new("WB_FILL", bpy.data.lights.new("WB_FILL", type="AREA"))
        bpy.context.scene.collection.objects.link(area)
        area.data.energy = 400; area.data.size = max(size.x, size.y)
        area.location = (center.x, center.y - max(size.x, size.y) * 0.8, center.z + size.z * 0.8)

        # world：纯灰背景（白模）
        world = bpy.data.worlds.get("WHITEBOX") or bpy.data.worlds.new("WHITEBOX")
        sc.world = world
        world.use_nodes = True
        bg = world.node_tree.nodes.get("Background")
        if bg:
            bg.inputs[0].default_value = (0.05, 0.05, 0.05, 1.0)
            bg.inputs[1].default_value = 1.0

    w, h = [int(x) for x in args.res.lower().split("x")]
    sc.render.resolution_x, sc.render.resolution_y = w, h
    sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = "PNG"
    sc.render.filepath = os.path.join(args.outdir, f"render_{args.engine}_{w}x{h}.png")

    backend = None
    t_setup = time.time()
    if args.engine.upper().startswith("CYC"):
        sc.render.engine = "CYCLES"
        backend = configure_cycles(sc, bpy.context.preferences.addons["cycles"].preferences,
                                   os.environ.get("WHITEBOX3D_CYCLES_DEVICE", "AUTO"))
        sc.cycles.samples = args.samples
    else:
        # Blender 4.2+ / 5.x 的 EEVEE 引擎 id
        for eid in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
            try:
                sc.render.engine = eid; break
            except Exception:
                continue
        try:
            sc.eevee.taa_render_samples = args.samples
        except Exception:
            pass
    print("ENGINE", sc.render.engine, "samples", args.samples, "res", w, h)
    print("SETUP_SEC", round(time.time() - t_setup, 2))

    t0 = time.time()
    bpy.ops.render.render(write_still=True)
    dt = time.time() - t0
    print("RENDER_SEC", round(dt, 3))
    if backend:
        print("CYCLES_BACKEND", backend)
    print("OUT", sc.render.filepath, "exists=", os.path.exists(sc.render.filepath))


if __name__ == "__main__":
    main()
