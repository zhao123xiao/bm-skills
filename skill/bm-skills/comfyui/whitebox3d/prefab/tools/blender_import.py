# -*- coding: utf-8 -*-
"""blender_import.py — 在 Blender 里批量导入 build_scene 产出的 OBJ

用法（headless）
    blender -b -P tools/blender_import.py -- --manifest <out>/manifest.json --blend <out>/scene.blend

要点（对应 bm-skills 的自动化纪律）
- 先锁定版本：脚本开头打印 bpy.app.version_string
- 顺序：先建集合/单位，再导入 OBJ，最后保存 .blend
- 不写死材质：OBJ 自带 .mtl（白模灰 0.75）
- 只信 $LASTEXITCODE；本脚本不吞异常
"""
import argparse, json, os, sys
try:
    import bpy
except ImportError:                     # 允许在无 Blender 环境下做语法检查
    bpy = None


def parse_args():
    argv = sys.argv
    argv = argv[argv.index("--") + 1:] if "--" in argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--blend", default="")
    ap.add_argument("--collection", default="WHITEBOX")
    return ap.parse_args(argv)


def main():
    args = parse_args()
    if bpy is None:
        raise SystemExit("必须在 Blender 内运行（bpy 不可用）")
    print("BLENDER", bpy.app.version_string)

    m = json.load(open(args.manifest, encoding="utf-8"))
    base = os.path.dirname(os.path.abspath(args.manifest))

    # 场景单位：米
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0

    # This helper builds a new scene under --factory-startup. Don't ship the default cube.
    for obj in list(scene.objects):
        if obj.type == "MESH":
            bpy.data.objects.remove(obj, do_unlink=True)
    coll = bpy.data.collections.get(args.collection) or bpy.data.collections.new(args.collection)
    if coll.name not in scene.collection.children:
        scene.collection.children.link(coll)

    imported = 0
    for a in m["assets"]:
        path = os.path.join(base, a["obj"])
        if not os.path.exists(path):
            raise FileNotFoundError(path)
        before = set(bpy.data.objects)
        bpy.ops.wm.obj_import(filepath=path, forward_axis='Y', up_axis='Z')          # Blender 4.x+ 用 obj_import
        new = [o for o in set(bpy.data.objects) - before]
        for o in new:
            o.name = f"WB_{a['id']}_{a['prefab']}"
            for c in list(o.users_collection):
                c.objects.unlink(o)
            coll.objects.link(o)
        imported += len(new)

    print(f"IMPORTED assets={imported} collection={coll.name}")
    if not imported:
        raise ValueError("No geometry imported")
    if args.blend:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(args.blend))
        print("SAVED", args.blend)


if __name__ == "__main__":
    main()
