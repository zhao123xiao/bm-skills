"""Executable T3/T5 subset for whitebox frame audits (runs inside Blender).

SCOPE (read this before trusting a pass):
  automated here: T3 wall/floor penetration + contact-proxy drift; T5 cut-jump declaration.
  NOT automated here: T1 scene/camera match, T2 action/limb alignment, T4 lighting/ROI,
  T5 delivery specs/audio. Those stay human/other-tool checks. A pass here is NOT a
  pass of T1-T5.

Usage:
  blender -b <scene.blend> -P tools/frame_audit.py -- --out gate.json \
      [--mesh L3] [--rig rig] [--walls "Wall_-1,Wall_1"] \
      [--inside-point "0,0,1.6"] [--floor-z 0] [--frames 0:250] \
      [--contact "foot_ik.L=180:212,foot_ik.R=180:212"] \
      [--contact-json contact-windows.json] \
      [--cut-index0 "32,98,138"]

Exit codes: 0 scoped pass, or incomplete in explicit --diagnostic mode; 1 a gate failed;
2 configuration/input error; 3 incomplete by default (also with --require-complete).
Read-only; never saves. Only audit_status=pass is a pass for this tool's limited scope.
"""

import argparse
import json
import sys
from pathlib import Path

import bpy
from mathutils import Vector


def fail_config(msg):
    print("CONFIG_ERROR " + msg)
    raise SystemExit(2)


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--require-complete", action="store_true",
                    help="exit 3 when any configured audit gate is unknown")
    ap.add_argument("--diagnostic", action="store_true",
                    help="historical troubleshooting mode: allow incomplete audits to exit 0")
    ap.add_argument("--mesh", default="L3")
    ap.add_argument("--rig", default="rig")
    ap.add_argument("--walls", default="")
    ap.add_argument("--inside-point", default="")
    ap.add_argument("--floor-z", type=float, default=0.0)
    ap.add_argument("--frames", default="")
    ap.add_argument("--contact", default="")
    ap.add_argument("--contact-json", default="")
    ap.add_argument("--cut-index0", default="")
    ap.add_argument("--wall-tol", type=float, default=0.02)
    ap.add_argument("--floor-tol", type=float, default=0.005)
    # B-1（2.1.0 修正）：全局 --contact-tol 不再有默认值。
    # 窗口没写 tolerance_m 且没给 --contact-tol 时，该窗口一律按 unknown 处理，
    # 绝不回退到"全片一个接触容差"（红线 12）。
    ap.add_argument("--contact-tol", type=float, default=None,
                    help="全局接触容差（米）。缺省不给：未写 tolerance_m 的窗口将被判 unknown 而非套用默认值。")
    ap.add_argument("--jump-tol", type=float, default=1.0)
    return ap.parse_args(argv)


def frame_range(scene, spec):
    if not spec:
        return scene.frame_start, scene.frame_end
    parts = spec.split(":")
    if len(parts) != 2:
        fail_config("--frames must be start:end")
    try:
        a, b = (int(part) for part in parts)
    except ValueError:
        fail_config("--frames start and end must be integers")
    if b < a:
        fail_config("--frames end index must be >= start index")
    if a < 0 or scene.frame_start + b > scene.frame_end:
        fail_config(f"--frames range {a}:{b} is outside scene range "
                    f"0:{scene.frame_end - scene.frame_start}")
    return scene.frame_start + a, scene.frame_start + b


def parse_point(text):
    vals = [float(x) for x in text.split(",")]
    if len(vals) != 3:
        fail_config("--inside-point must be x,y,z")
    return Vector(vals)


def evaluated_points(mesh_obj):
    dg = bpy.context.evaluated_depsgraph_get()
    ev = mesh_obj.evaluated_get(dg)
    me = ev.to_mesh()
    pts = [ev.matrix_world @ v.co for v in me.vertices]
    ev.to_mesh_clear()
    return pts


def wall_plane(ob, inside_world):
    """Return a world-space slab descriptor (rotation-safe).

    Thin axis is chosen from world thickness (local extent * scale). The inner
    face is the face closer to inside_world; outward normal points away from
    the interior. Penetration = how far a vertex goes behind that inner face.
    """
    if ob.type != "MESH":
        fail_config(f"wall {ob.name} is not a MESH")
    local = [Vector(c) for c in ob.bound_box]
    lo = Vector((min(p.x for p in local), min(p.y for p in local), min(p.z for p in local)))
    hi = Vector((max(p.x for p in local), max(p.y for p in local), max(p.z for p in local)))
    local_ext = hi - lo
    scale = Vector((abs(ob.scale.x), abs(ob.scale.y), abs(ob.scale.z)))
    world_ext = [local_ext[i] * scale[i] for i in range(3)]
    axis = min(range(3), key=lambda i: world_ext[i])
    if world_ext[axis] <= 1e-4:
        fail_config(f"wall {ob.name} has zero world thickness on its thin axis")

    M = ob.matrix_world
    M3 = M.to_3x3()
    axis_unit = Vector((0, 0, 0))
    axis_unit[axis] = 1.0
    center_local = (lo + hi) / 2
    center_world = M @ center_local
    half_local = local_ext[axis] / 2

    side = (M3 @ axis_unit).normalized()
    interior_sign = 1.0 if (inside_world - center_world).dot(side) > 0 else -1.0
    face_center = M @ (center_local + axis_unit * half_local * interior_sign)
    outward = (M3 @ (axis_unit * -interior_sign)).normalized()

    if (inside_world - face_center).dot(outward) > -world_ext[axis] + 1e-4:
        fail_config(f"inside point is not outside wall {ob.name} (inside the slab or on the wrong side)")
    return {"name": ob.name, "axis": axis, "face_center": face_center,
            "outward": outward, "thickness": world_ext[axis]}


def penetration(points, wall):
    """Max depth of any vertex inside the wall slab (between its two faces).

    Interior room points are behind the inner face by more than the slab
    thickness and are NOT collisions; only points within the slab are.
    """
    worst = 0.0
    t = wall["thickness"]
    for p in points:
        d = (p - wall["face_center"]).dot(wall["outward"])
        if -t < d < 0:
            worst = max(worst, -d)
    return worst


def parse_contacts(text):
    out = []
    for item in filter(None, text.split(",")):
        if "=" not in item:
            fail_config(f"bad --contact item: {item}")
        bone, span = item.split("=", 1)
        if ":" not in span:
            fail_config(f"bad --contact span: {item}")
        a, b = span.split(":")
        out.append({"bone": bone, "start_index0": int(a), "end_index0": int(b),
                    "target_object": "", "tolerance_m": None})
    return out


def contact_windows(args, scene):
    if args.contact and args.contact_json:
        fail_config("use either --contact or --contact-json, not both")
    if args.contact_json:
        try:
            data = json.loads(Path(args.contact_json).read_text(encoding="utf-8"))
            windows = data["windows"]
            if not isinstance(windows, list):
                raise ValueError("windows must be a list")
            out = []
            for i, item in enumerate(windows):
                if not isinstance(item, dict):
                    raise ValueError(f"windows[{i}] must be an object")
                out.append({
                    "bone": str(item["bone"]),
                    "start_index0": int(item["start_index0"]),
                    "end_index0": int(item["end_index0"]),
                    "target_object": str(item.get("target_object", "")),
                    "tolerance_m": float(item["tolerance_m"]) if "tolerance_m" in item else None,
                })
        except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
            fail_config(f"invalid --contact-json: {exc}")
    else:
        out = parse_contacts(args.contact)

    lo = scene.frame_start
    hi = scene.frame_end
    for i, w in enumerate(out):
        a, b = w["start_index0"], w["end_index0"]
        if not w["bone"] or b < a:
            fail_config(f"contact window {i} has an empty bone or reversed range")
        first, last = scene.frame_start + a, scene.frame_start + b
        if a < 0 or first < lo or last > hi:
            fail_config(f"contact window {i} source range {a}:{b} is outside scene range "
                        f"{lo - scene.frame_start}:{hi - scene.frame_start}")
        if w["tolerance_m"] is not None and w["tolerance_m"] < 0:
            fail_config(f"contact window {i} tolerance_m must be non-negative")
    return out


def parse_cuts(text):
    cuts = set()
    for item in filter(None, text.split(",")):
        cuts.add(int(item))
    return cuts


def main():
    args = parse_args()
    if args.diagnostic and args.require_complete:
        fail_config("--diagnostic and --require-complete are mutually exclusive")
    scene = bpy.context.scene
    mesh = bpy.data.objects.get(args.mesh)
    if mesh is None or mesh.type != "MESH":
        fail_config(f"mesh object not found: {args.mesh}")

    wall_names = [n for n in args.walls.split(",") if n.strip()]
    if not wall_names:
        fail_config("--walls is empty; pass the wall object names explicitly (no sample defaults)")
    missing_walls = [n for n in wall_names if n not in bpy.data.objects]
    if missing_walls:
        fail_config("wall objects missing: " + ", ".join(missing_walls))

    if args.inside_point:
        inside_world = parse_point(args.inside_point)
    else:
        # corridor/room interior = centroid of the specified wall slabs.
        # Do NOT default to the camera: frame 1 may start in an adjacent room.
        centers = []
        for n in wall_names:
            ob = bpy.data.objects[n]
            local = [Vector(c) for c in ob.bound_box]
            lo = Vector((min(p.x for p in local), min(p.y for p in local), min(p.z for p in local)))
            hi = Vector((max(p.x for p in local), max(p.y for p in local), max(p.z for p in local)))
            centers.append(ob.matrix_world @ ((lo + hi) / 2))
        inside_world = sum(centers, Vector((0, 0, 0))) / len(centers)

    walls = [wall_plane(bpy.data.objects[n], inside_world) for n in wall_names]
    start, end = frame_range(scene, args.frames)
    windows = contact_windows(args, scene)
    cuts = parse_cuts(args.cut_index0)
    source_start, source_end = start - scene.frame_start, end - scene.frame_start
    max_source_index0 = scene.frame_end - scene.frame_start
    invalid_cuts = sorted(cut for cut in cuts if cut < 0 or cut > max_source_index0)
    if invalid_cuts:
        fail_config(f"cut indices outside scene source range 0:{max_source_index0}: "
                    + ", ".join(map(str, invalid_cuts)))
    checked_frames = set(range(start, end + 1))
    sample_frames = set(checked_frames)
    for window in windows:
        sample_frames.update(range(scene.frame_start + window["start_index0"],
                                   scene.frame_start + window["end_index0"] + 1))
    for cut in range(source_start, source_end + 1):
        previous_frame = scene.frame_start + cut - 1
        if previous_frame >= scene.frame_start:
            sample_frames.add(previous_frame)

    rig = bpy.data.objects.get(args.rig)
    if windows and (rig is None or rig.type != "ARMATURE"):
        fail_config(f"contact requested but rig not found/not armature: {args.rig}")
    if rig is not None and rig.type == "ARMATURE":
        missing_bones = sorted({w["bone"] for w in windows if w["bone"] not in rig.pose.bones})
        if missing_bones:
            fail_config("contact bones missing: " + ", ".join(missing_bones))
        if cuts and "root" not in rig.pose.bones:
            fail_config("rig has no 'root' pose bone; cut-jump gate cannot run")
    elif cuts:
        fail_config("--cut-index0 requested but no usable rig/root bone")

    track = {b: [] for b in {w["bone"] for w in windows}}
    root_track = []
    frames = []
    wall_hits = []
    for f in sorted(sample_frames):
        scene.frame_set(f)
        bpy.context.view_layer.update()
        if f in checked_frames:
            pts = evaluated_points(mesh)
            wall_violation = 0.0
            wall_full = False
            for wall in walls:
                v = penetration(pts, wall)
                if v > 0:
                    wall_violation = max(wall_violation, v)
                    wall_hits.append({"frame": f, "wall": wall["name"], "violation_m": round(v, 4)})
                if wall["thickness"] > 0 and v >= wall["thickness"] * 0.999:
                    wall_full = True
            floor_violation = max(0.0, args.floor_z - min(p.z for p in pts))
            frames.append({"frame": f, "source_index0": f - scene.frame_start,
                           "wall_violation_m": round(wall_violation, 4),
                           "wall_full_thickness": wall_full,
                           "floor_violation_m": round(floor_violation, 4)})
        if rig is not None and rig.type == "ARMATURE":
            if "root" in rig.pose.bones:
                root = rig.matrix_world @ rig.pose.bones["root"].head
                root_track.append((f, root.copy()))
            for bone in track:
                pb = rig.pose.bones[bone]
                # both endpoints: bone origin alone is a weak contact proxy
                track[bone].append((f, rig.matrix_world @ pb.head, rig.matrix_world @ pb.tail))

    wall_fail = [x for x in frames if x["wall_violation_m"] > args.wall_tol]
    floor_fail = [x for x in frames if x["floor_violation_m"] > args.floor_tol]

    jumps = []
    for (f0, p0), (f1, p1) in zip(root_track, root_track[1:]):
        index0 = f1 - scene.frame_start
        if f1 != f0 + 1 or not source_start <= index0 <= source_end:
            continue
        d = (p1 - p0).length
        if d > args.jump_tol:
            jumps.append({"between": [f0 - scene.frame_start, index0], "to_index0": index0,
                          "distance_m": round(d, 3), "declared_cut": index0 in cuts})
    undeclared = [j for j in jumps if not j["declared_cut"]]
    declared_without_jump = sorted(cuts - {j["to_index0"] for j in jumps})

    drift = []
    for window_i, window in enumerate(windows):
        bone = window["bone"]
        a = scene.frame_start + window["start_index0"]
        b = scene.frame_start + window["end_index0"]
        samples = [(f, h, t) for f, h, t in track[bone] if a <= f <= b]
        if len(samples) < 2:
            fail_config(f"contact window {window_i} for {bone} has fewer than 2 frames")
        target = bpy.data.objects.get(window["target_object"]) if window["target_object"] else None
        if window["target_object"] and target is None:
            fail_config(f"contact target object not found: {window['target_object']}")
        target_matrices = {}
        if target:
            for f, _, _ in samples:
                scene.frame_set(f)
                bpy.context.view_layer.update()
                depsgraph = bpy.context.evaluated_depsgraph_get()
                target_matrices[f] = target.evaluated_get(depsgraph).matrix_world.copy()
        tolerance = window["tolerance_m"] if window["tolerance_m"] is not None else args.contact_tol
        tolerance_source = ("window" if window["tolerance_m"] is not None
                            else "global_flag" if args.contact_tol is not None else "missing")
        window_cuts = sorted(c for c in cuts if window["start_index0"] < c <= window["end_index0"])
        segments = []
        for sample_i, sample in enumerate(samples):
            starts_segment = (sample_i == 0 or sample[0] != samples[sample_i - 1][0] + 1 or
                              sample[0] - scene.frame_start in window_cuts)
            if starts_segment:
                segments.append([])
            segments[-1].append(sample)
        for label, idx in (("head", 1), ("tail", 2)):
            pts = [s[idx] for s in samples]
            segment_deviations = []
            segment_paths = []
            segment_nets = []
            for segment in segments:
                segment_pts = [sample[idx] for sample in segment]
                anchor_local = (target_matrices[segment[0][0]].inverted() @ segment_pts[0]
                                if target else None)
                expected = [(target_matrices[f] @ anchor_local) if target else segment_pts[0]
                            for f, _, _ in segment]
                segment_deviations.extend((p - q).length for p, q in zip(segment_pts, expected))
                segment_paths.append(sum((segment_pts[i] - segment_pts[i - 1]).length
                                         for i in range(1, len(segment_pts))))
                segment_nets.append((segment_pts[-1] - segment_pts[0]).length)
            max_dev = max(segment_deviations, default=0.0)
            path = sum(segment_paths)
            net = max(segment_nets, default=0.0)
            zs = [p.z for p in pts]
            drift.append({"window": window_i, "bone": bone, "endpoint": label,
                          "span_index0": [window["start_index0"], window["end_index0"]],
                          "range_status": ("within_inspection" if start <= a and b <= end
                                           else "outside_inspection"),
                          "semantic_state": "object_relative" if target else "world_locked",
                          "continuity_state": "cut_segmented" if window_cuts else "continuous",
                          "cut_boundaries_index0": window_cuts,
                          "continuity_exempted": bool(window_cuts),
                          "target_object": window["target_object"] or None,
                          "tolerance_m": tolerance,
                          "tolerance_source": tolerance_source,
                          "max_deviation_m": round(max_dev, 4),
                          "net_displacement_m": round(net, 4),
                          "path_length_m": round(path, 4),
                          "z_range_m": [round(min(zs), 4), round(max(zs), 4)],
                          # tolerance 缺失时 fail 记 null（unknown），不默认 False。
                          "fail": (None if tolerance is None else max_dev > tolerance)})

    gates = {
        "wall": {"status": "fail" if wall_fail else "pass",
                 "mode": "evaluated mesh vertices vs world-space wall inner face",
                 "tolerance_m": args.wall_tol, "frames": len(wall_fail),
                 "max_m": round(max((x["wall_violation_m"] for x in frames), default=0.0), 4),
                 "capped_by_wall_thickness": True,
                 "full_thickness_frames": sum(1 for x in frames if x["wall_full_thickness"]),
                 "note": "depth is measured inside the slab; a vertex that pierces the whole wall stops at wall thickness"},
        "floor": {"status": "fail" if floor_fail else "pass",
                  "mode": "evaluated mesh min vertex z",
                  "tolerance_m": args.floor_tol, "frames": len(floor_fail),
                  "max_m": round(max((x["floor_violation_m"] for x in frames), default=0.0), 4)},
        "contact": {"status": ("unknown" if (not windows or any(x["tolerance_m"] is None for x in drift))
                                else "fail" if any(x["fail"] for x in drift) else "pass"),
                    "mode": "bone head+tail proxy against world anchor or target-object transform",
                    "global_tolerance_m": args.contact_tol,
                    "tolerance_missing_windows": sorted({x["window"] for x in drift if x["tolerance_m"] is None}),
                    "note": "no global default: windows without tolerance_m are unknown, never silently defaulted",
                    "items": drift,
                    "configured_windows": len(windows)},
        "cut_jumps": {"status": ("unknown" if not root_track else "fail" if undeclared else "pass"),
                      "mode": "root displacement between frames; cuts must be declared",
                      "tolerance_m": args.jump_tol, "items": jumps,
                      "declared_cut_index0": sorted(cuts),
                      "declared_without_jump": declared_without_jump},
    }
    failed = any(g["status"] == "fail" for g in gates.values())
    incomplete = any(g["status"] == "unknown" for g in gates.values())
    exit_code = 1 if failed else 3 if incomplete and not args.diagnostic else 0
    report = {
        "source_blend": bpy.data.filepath,
        "read_only": True,
        "blender_version": bpy.app.version_string,
        "scope": "automated T3 wall/floor/contact-proxy and T5 cut-jump only; "
                 "T1 scene/camera, T2 action, T4 lighting, T5 delivery specs are NOT evaluated",
        "frame_range": [start, end],
        "source_index0_range": [source_start, source_end],
        "audit_status": "fail" if failed else "incomplete" if incomplete else "pass",
        "completion_policy": "diagnostic" if args.diagnostic else "strict",
        "inside_point": [round(x, 4) for x in inside_world],
        "wall_slabs": [{"name": w["name"], "axis": "xyz"[w["axis"]],
                        "thickness_m": round(w["thickness"], 4),
                        "face_center": [round(v, 4) for v in w["face_center"]],
                        "outward": [round(v, 4) for v in w["outward"]]} for w in walls],
        "gates": gates,
        "exit_code": exit_code,
        "frames": frames,
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("FRAME_AUDIT " + json.dumps(gates, ensure_ascii=False))
    raise SystemExit(exit_code)


if __name__ == "__main__":
    main()
