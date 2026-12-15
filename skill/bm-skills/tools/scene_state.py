#!/usr/bin/env python3
"""Create a deterministic, explicitly scoped Blender scene/camera signature.

Run with Blender 4.x: blender -b scene.blend --python scene_state.py -- ...
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from fractions import Fraction
from pathlib import Path


PROTOCOL = "bm-scene-state/1.0"


def canonical_bytes(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"),
                      allow_nan=False).encode("utf-8")


def digest(value: object) -> str:
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


def file_digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _float(value: float) -> float:
    value = float(value)
    if not math.isfinite(value):
        raise ValueError("scene contains a non-finite numeric value")
    return round(value, 9)


def _value(value):
    if isinstance(value, (bool, int, str)) or value is None:
        return value
    if isinstance(value, float):
        return _float(value)
    try:
        return [_value(item) for item in value]
    except TypeError:
        return str(value)


def _matrix(matrix):
    return [[_float(component) for component in row] for row in matrix]


def _collection_objects(collection):
    objects = set(collection.objects)
    for child in collection.children:
        objects.update(_collection_objects(child))
    return objects


def _external_path(bpy, raw: str) -> Path:
    return Path(bpy.path.abspath(raw, library=None)).resolve()


def _image_digest(bpy, image) -> str:
    packed = image.packed_file
    if packed:
        return hashlib.sha256(bytes(packed.data)).hexdigest()
    if image.source in {"GENERATED", "VIEWER"}:
        return digest({"size": list(image.size), "pixels": [_float(v) for v in image.pixels]})
    path = _external_path(bpy, image.filepath)
    if not path.is_file():
        raise ValueError(f"missing in-scope image asset: {image.name}")
    return file_digest(path)


def _node_tree(bpy, tree, seen=None):
    if tree is None:
        return None
    seen = seen or set()
    if tree.as_pointer() in seen:
        return {"cycle": tree.bl_idname}
    seen.add(tree.as_pointer())
    nodes = []
    for node in sorted(tree.nodes, key=lambda item: (item.name, item.bl_idname)):
        row = {"name": node.name, "type": node.bl_idname,
               "inputs": [[socket.identifier, _value(socket.default_value)]
                          for socket in node.inputs if hasattr(socket, "default_value")],
               "properties": []}
        if node.type == "TEX_IMAGE" and node.image:
            row["image_sha256"] = _image_digest(bpy, node.image)
        for prop in ("blend_type", "operation", "interpolation", "projection", "distribution",
                     "subsurface_method", "use_clamp", "mute"):
            if hasattr(node, prop):
                row["properties"].append([prop, _value(getattr(node, prop))])
        if node.type == "GROUP" and node.node_tree:
            row["group"] = _node_tree(bpy, node.node_tree, seen)
        nodes.append(row)
    links = sorted((link.from_node.name, link.from_socket.identifier,
                    link.to_node.name, link.to_socket.identifier) for link in tree.links)
    seen.remove(tree.as_pointer())
    return {"nodes": nodes, "links": links}


def _material_state(bpy, materials):
    result = []
    for material in sorted({item for item in materials if item}, key=lambda item: item.name):
        result.append({"name": material.name, "use_nodes": material.use_nodes,
                       "diffuse_color": _value(material.diffuse_color),
                       "roughness": _value(material.roughness), "metallic": _value(material.metallic),
                       "nodes": _node_tree(bpy, material.node_tree) if material.use_nodes else None})
    return result


def _camera_state(camera):
    if camera is None or camera.type != "CAMERA":
        raise ValueError("scene has no active camera for at least one frame")
    data = camera.data
    optical = {name: _value(getattr(data, name)) for name in (
        "type", "lens", "sensor_fit", "sensor_width", "sensor_height", "shift_x", "shift_y",
        "clip_start", "clip_end", "ortho_scale", "lens_unit", "dof.use_dof") if hasattr(data, name)}
    optical["dof"] = {"use_dof": data.dof.use_dof, "focus_distance": _value(data.dof.focus_distance),
                      "f_stop": _value(data.dof.aperture_fstop),
                      "focus_object": data.dof.focus_object.name if data.dof.focus_object else None}
    return {"name": camera.name, "matrix_world": _matrix(camera.matrix_world), "optics": optical}


def _light_state(obj):
    data = obj.data
    names = ("type", "color", "energy", "use_shadow", "shape", "size", "size_y",
             "spot_size", "spot_blend", "cutoff_distance", "angle", "spread")
    result = {name: _value(getattr(data, name)) for name in names if hasattr(data, name)}
    if getattr(data, "use_nodes", False):
        import bpy
        result["nodes"] = _node_tree(bpy, data.node_tree)
    return result


def _geometry_state(obj, depsgraph):
    evaluated = obj.evaluated_get(depsgraph)
    mesh = evaluated.to_mesh(preserve_all_data_layers=False, depsgraph=depsgraph)
    if mesh is None:
        return None
    try:
        vertices = [_value(vertex.co) for vertex in mesh.vertices]
        polygons = [[list(poly.vertices), poly.material_index] for poly in mesh.polygons]
        geometry = {"vertices": vertices, "polygons": polygons}
        return {"vertex_count": len(vertices), "polygon_count": len(polygons),
                "sha256": digest(geometry),
                "materials": [material.name if material else None for material in evaluated.material_slots]}
    finally:
        evaluated.to_mesh_clear()


def scene_plan(bpy, environment_names: list[str], excluded_names: list[str]):
    scene = bpy.context.scene
    collections = {collection.name: collection for collection in bpy.data.collections}
    missing = sorted(set(environment_names + excluded_names) - collections.keys())
    if missing:
        raise ValueError("declared collection not found: " + ", ".join(missing))
    included = set()
    for name in environment_names:
        included.update(_collection_objects(collections[name]))
    excluded = set()
    for name in excluded_names:
        excluded.update(_collection_objects(collections[name]))
    objects = sorted((obj for obj in included - excluded if obj.type != "CAMERA"), key=lambda obj: obj.name)
    if not objects:
        raise ValueError("environment allowlist resolved to no objects")

    # Reject missing linked libraries used by the declared environment.
    used_libraries = {obj.library for obj in objects if obj.library}
    for library in used_libraries:
        if not _external_path(bpy, library.filepath).is_file():
            raise ValueError(f"missing linked environment asset: {library.name}")

    render = scene.render
    world = scene.world
    scene_settings = {
        "unit_system": scene.unit_settings.system,
        "scale_length": _float(scene.unit_settings.scale_length),
        "coordinates": "Blender world coordinates: right-handed XYZ, scene units; no axis/unit conversion",
        "resolution": [render.resolution_x, render.resolution_y, _float(render.resolution_percentage)],
        "pixel_aspect": [_float(render.pixel_aspect_x), _float(render.pixel_aspect_y)],
        "render_engine": render.engine,
        "film_transparent": render.film_transparent,
        "crop": {name: _value(getattr(render, name)) for name in (
            "use_border", "use_crop_to_border", "border_min_x", "border_max_x",
            "border_min_y", "border_max_y") if hasattr(render, name)},
        "view_transform": scene.view_settings.view_transform,
        "look": scene.view_settings.look,
        "exposure": _float(scene.view_settings.exposure),
        "gamma": _float(scene.view_settings.gamma),
        "display_device": scene.display_settings.display_device,
        "world": {"name": world.name, "color": _value(world.color),
                  "use_nodes": world.use_nodes,
                  "nodes": _node_tree(bpy, world.node_tree) if world.use_nodes else None} if world else None,
    }
    markers = sorted(scene.timeline_markers, key=lambda item: (item.frame, item.name))
    cuts = [{"frame": marker.frame, "name": marker.name,
             "camera": marker.camera.name if marker.camera else None} for marker in markers]

    frame_indices = list(range(scene.frame_start, scene.frame_end + 1, scene.frame_step))
    frame_rate = Fraction(scene.render.fps, 1) / Fraction(str(scene.render.fps_base))
    timeline = {"frame_start": scene.frame_start, "frame_end": scene.frame_end,
                "frame_step": scene.frame_step, "frame_count": len(frame_indices),
                "fps_num": frame_rate.numerator, "fps_den": frame_rate.denominator,
                "frame_indices": frame_indices}
    def measure(frame):
        scene.frame_set(frame)
        depsgraph = bpy.context.evaluated_depsgraph_get()
        camera_markers = [marker for marker in markers if marker.frame <= frame and marker.camera]
        active_camera = camera_markers[-1].camera if camera_markers else scene.camera
        camera_eval = active_camera.evaluated_get(depsgraph) if active_camera else None
        frame_objects = []
        for obj in objects:
            evaluated = obj.evaluated_get(depsgraph)
            row = {"name": obj.name, "type": obj.type, "matrix_world": _matrix(evaluated.matrix_world),
                   "hide_render": bool(evaluated.hide_render),
                   "visible_in_view_layer": bool(evaluated.visible_get())}
            if obj.type in {"MESH", "CURVE", "SURFACE", "FONT", "META"}:
                row["evaluated_geometry"] = _geometry_state(obj, depsgraph)
                row["materials"] = _material_state(bpy, evaluated.data.materials)
            elif obj.type == "LIGHT":
                row["light"] = _light_state(evaluated)
            elif obj.type == "EMPTY":
                row["display_type"] = obj.empty_display_type
                row["display_size"] = _float(obj.empty_display_size)
            frame_objects.append(row)
        return {"frame": frame,
                       "camera": _camera_state(camera_eval),
                       "objects": frame_objects}, _float(scene.view_settings.exposure)
    return {"protocol": PROTOCOL, "scope": {"environment_collections": sorted(environment_names),
                                               "excluded_collections": sorted(excluded_names),
                                               "object_count": len(objects)},
            "timeline": timeline, "scene": scene_settings, "camera_cuts": cuts}, measure


def build_scene_state(bpy, environment_names, excluded_names):
    meta, measure = scene_plan(bpy, environment_names, excluded_names)
    return dict(meta, frames=[measure(i)[0] for i in meta['timeline']['frame_indices']])


def archive_scene(bpy, source, args):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from scene_archive import write_archive
    def inputs():
        external = {}
        for lib in bpy.data.libraries:
            external['lib:' + lib.name] = file_digest(_external_path(bpy, lib.filepath))
        for image in bpy.data.images:
            if image.source == 'FILE' and image.filepath and not image.packed_file:
                external['image:' + image.name] = _image_digest(bpy,image)
        return {'blend_sha256':file_digest(source), 'blender':bpy.app.version_string,
                'external':external,'tool':file_digest(Path(__file__)),
                'storage':file_digest(Path(__file__).with_name('scene_archive.py'))}
    identity = inputs()
    def guard():
        if identity != inputs():
            raise ValueError('candidate or dependencies changed during evaluation')
    meta, measure = scene_plan(bpy, args.environment, args.exclude_collection)
    scene = bpy.context.scene
    initial = scene.frame_current
    try:
        result = write_archive(args.output, meta, identity, measure, resume=args.resume,
                               max_bytes=args.max_bytes,guard=guard)
    finally:
        scene.frame_set(initial)
    audit = dict(result,protocol='bm-scene-state-source-audit/1.0',source_blend=str(source),
                 scope=meta['scope'],storage='BMSTATE/1',frames=meta['timeline']['frame_count'])
    if args.audit.exists():
        prior=json.loads(args.audit.read_bytes())
        if not args.resume or any(prior.get(k)!=v for k,v in audit.items() if k not in ('written_bytes','reused_frames')):
            raise ValueError('different audit already exists')
    else:
        args.audit.parent.mkdir(parents=True,exist_ok=True)
        with args.audit.open('xb') as f:
            f.write(canonical_bytes(audit)+b'\n')
    print(json.dumps(result,sort_keys=True))
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path, help="deterministic scene-state JSON")
    parser.add_argument("--audit", required=True, type=Path, help="source and signature binding JSON")
    parser.add_argument("--environment", action="append", required=True, metavar="COLLECTION",
                        help="explicit environment collection; repeat as needed")
    parser.add_argument("--exclude-collection", action="append", default=[], metavar="COLLECTION",
                        help="explicitly excluded collection; repeat as needed")
    parser.add_argument('--archive', action='store_true',help='write a compressed, verifiable scene archive')
    parser.add_argument('--resume',action='store_true',help='verify committed frames and continue an archive')
    parser.add_argument('--max-bytes',type=int,help='hard archive size limit, including resumed data')
    args = parser.parse_args(argv if argv is not None else sys.argv[sys.argv.index("--") + 1:])
    try:
        import bpy

        source = Path(bpy.data.filepath).resolve()
        if not source.is_file():
            raise ValueError("Blender must open a saved candidate .blend file")
        if len({source,args.output.resolve(),args.audit.resolve()}) != 3:
            raise ValueError('source, archive and audit must be distinct')
        if args.archive:
            if args.audit.exists() and not args.resume:
                raise FileExistsError(args.audit)
            return archive_scene(bpy, source, args)
        if args.resume or args.max_bytes is not None:
            raise ValueError('--resume and --max-bytes require --archive')
        state = build_scene_state(bpy, args.environment, args.exclude_collection)
        signature = digest(state)
        document = {"protocol": PROTOCOL, "scene_signature": signature, "state": state}
        state_bytes = canonical_bytes(document) + b"\n"
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.audit.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_bytes(state_bytes)
        source_hash = file_digest(source)
        audit = {"protocol": "bm-scene-state-source-audit/1.0",
                 "source_blend": str(source), "source_blend_sha256": source_hash,
                 "scene_state_file_sha256": hashlib.sha256(state_bytes).hexdigest(),
                 "scene_signature": signature,
                 "scope": state["scope"],
                 "limitation": "SHA256 binds these bytes only; it does not prove completeness or truth of the declared scope, excluded content, or external runtime behavior."}
        args.audit.write_bytes(canonical_bytes(audit) + b"\n")
        print(f"SCENE_SIGNATURE {signature}")
        print(f"SCENE_STATE_SHA256 {hashlib.sha256(state_bytes).hexdigest()}")
        print(f"SOURCE_BLEND_SHA256 {source_hash}")
        print(f"OBJECTS {state['scope']['object_count']} FRAMES {len(state['frames'])}")
        return 0
    except (ValueError, OSError, RuntimeError, IndexError) as exc:
        print(f"scene_state: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
