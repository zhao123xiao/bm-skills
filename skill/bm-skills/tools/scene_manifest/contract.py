"""Generic, fail-closed pre-model gate for isolated scene previews."""
import argparse
import hashlib
import json
import math
from fractions import Fraction
from pathlib import Path


def req(ok, msg):
    if not ok:
        raise ValueError(msg)


def read(path):
    def unique_pairs(items):
        result = {}
        for key, value in items:
            req(key not in result, "duplicate JSON key " + key)
            result[key] = value
        return result

    return json.loads(
        Path(path).read_text(encoding="utf-8-sig"),
        object_pairs_hook=unique_pairs,
        parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value)),
    )


def digest(path):
    result = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def iter_jsonl(path):
    """Read JSONL incrementally so frame indexes are never split in memory."""
    with Path(path).open("r", encoding="utf-8-sig") as stream:
        for line_number, line in enumerate(stream, 1):
            if not line.strip():
                raise ValueError(f"blank JSONL line at {path}:{line_number}")
            try:
                yield json.loads(
                    line,
                    parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value)),
                )
            except json.JSONDecodeError as error:
                raise ValueError(f"invalid JSONL at {path}:{line_number}: {error.msg}") from None


def resolve(root, name):
    root = Path(root).resolve()
    candidate = Path(name)
    req(
        not candidate.is_absolute() and ".." not in candidate.parts and ":" not in str(candidate),
        "not a workspace relative asset",
    )
    resolved = (root / candidate).resolve()
    req(resolved.is_relative_to(root) and resolved.is_file(), "file missing/outside workspace: " + str(name))
    return resolved


def vec(value, size):
    return (
        isinstance(value, list)
        and len(value) == size
        and all(type(component) in (int, float) and math.isfinite(component) for component in value)
    )


def _validate_project_evidence(project, sources, keyframes, instances):
    req(isinstance(project, dict), "project_evidence must be an object")
    req(isinstance(project.get("project_id"), str) and project["project_id"].strip(), "missing project_id")
    mapping = project.get("mapping")
    req(isinstance(mapping, list) and mapping, "project_evidence.mapping must be non-empty")
    evidence = {}
    for item in mapping:
        req(isinstance(item, dict), "invalid project evidence mapping row")
        evidence_id = item.get("evidence_id")
        source_ref = item.get("source_ref")
        frames = item.get("frames")
        locator = item.get("locator")
        req(isinstance(evidence_id, str) and evidence_id.strip() and evidence_id not in evidence,
            "duplicate or invalid evidence_id")
        req(source_ref in sources, "project evidence references unknown source")
        req(isinstance(locator, str) and locator.strip(), "project evidence requires a locator")
        req(isinstance(frames, list) and frames and all(type(frame) is int and frame in keyframes for frame in frames),
            "project evidence requires native keyframe references")
        req(frames == sorted(set(frames)), "project evidence frames must be unique and ordered")
        evidence[evidence_id] = item

    checks = project.get("applicability")
    req(isinstance(checks, list) and checks, "project_evidence.applicability must be non-empty")
    instance_evidence = project.get("instance_evidence")
    req(isinstance(instance_evidence, dict), "project_evidence.instance_evidence must be an object")
    check_ids = set()
    for check in checks:
        req(isinstance(check, dict), "invalid applicability check")
        check_id = check.get("check_id")
        status = check.get("status")
        rationale = check.get("rationale")
        citations = check.get("evidence_ids", [])
        req(isinstance(check_id, str) and check_id.strip() and check_id not in check_ids,
            "duplicate or invalid applicability check_id")
        check_ids.add(check_id)
        req(status in {"applicable", "not_applicable", "unknown"}, "invalid applicability status")
        req(isinstance(rationale, str) and rationale.strip(), "applicability check requires rationale")
        req(isinstance(citations, list) and all(ref in evidence for ref in citations),
            "applicability check references unknown evidence")
        if status == "applicable":
            req(bool(citations), "applicable check requires evidence mapping")
        if status in {"not_applicable", "unknown"}:
            req(bool(rationale.strip()), "not_applicable/unknown check requires rationale")
        check_frames = check.get("frames", [])
        req(isinstance(check_frames, list) and check_frames == sorted(set(check_frames)),
            "applicability frames must be a unique ordered list")
        for frame in check_frames:
            req(type(frame) is int and frame in keyframes, "applicability check references non-keyframe")
        cited_frames = {frame for ref in citations for frame in evidence[ref]["frames"]}
        req(set(check_frames) <= cited_frames, "applicability frame lacks cited evidence mapping")

    for instance_id, instance in instances.items():
        rows = instance_evidence.get(instance_id)
        req(isinstance(rows, list) and rows, "missing project evidence mapping for instance: " + instance_id)
        for row in rows:
            req(isinstance(row, dict), "invalid instance evidence row: " + instance_id)
            req(row.get("evidence_id") in evidence, "instance references unknown evidence: " + instance_id)
            evidence_row = evidence[row["evidence_id"]]
            req(evidence_row["source_ref"] in instance["observation_refs"],
                "instance evidence source is not declared by instance: " + instance_id)
            req(row.get("property") and isinstance(row["property"], str), "instance evidence requires property")
            req(row.get("status") in {"observed", "estimated", "inferred", "unknown"},
                "invalid instance evidence status")
            req(isinstance(row.get("method"), str) and row["method"].strip(),
                "instance evidence requires method")
            req(isinstance(row.get("unit"), str) and row["unit"].strip(), "instance evidence requires explicit unit")
            req("uncertainty" in row, "instance evidence requires uncertainty or explicit null")
            req("value" in row, "instance evidence requires value or explicit null")
            req(isinstance(row.get("frames"), list) and row["frames"] and all(type(i) is int for i in row["frames"]) and row["frames"] == sorted(set(row["frames"])),
                "instance evidence requires unique ordered frame references")
            source_frames = set(evidence[row["evidence_id"]]["frames"])
            req(set(row["frames"]) <= source_frames, "instance frames exceed cited evidence mapping")
            req(set(row["frames"]) <= set(instance["observed_at_source_frames"]),
                "instance evidence frame is not declared as observed: " + instance_id)
            if row["status"] in {"observed", "estimated"}:
                req(row["value"] is not None, "observed/estimated evidence requires a value")
            if row["status"] == "unknown":
                req(row["value"] is None, "unknown evidence value must be null")
            if row["status"] in {"inferred", "unknown"}:
                req(isinstance(row.get("rationale"), str) and row["rationale"].strip(),
                    "inferred/unknown evidence requires rationale")
    extra = set(project.get("instance_evidence", {})) - set(instances)
    req(not extra, "project evidence maps unknown instances")
    return evidence


def validate(data, root):
    req(data.get("protocol") == "whitebox.scene-manifest/v1", "unsupported protocol")
    req(data.get("scope") == "isolated_previsualization", "only isolated_previsualization is allowed")
    if "measurement_profile" in data or "measurements" in data:
        raise ValueError("legacy sample-specific manifest profile is frozen; use its frozen validator for historical review")

    sources = data.get("sources")
    req(isinstance(sources, dict) and sources, "sources must be non-empty")
    paths = {key: resolve(root, value["path"]) for key, value in sources.items()}
    req(all(digest(paths[key]) == value["sha256"] for key, value in sources.items()), "source hash mismatch")
    source_ref = data.get("source_ref")
    req(source_ref in sources, "source_ref is missing or unknown")

    timeline = data["timeline"]
    count = timeline["count"]
    sequence = list(range(count))
    req(
        timeline["start"] == 0
        and count > 0
        and Fraction(timeline["fps"]) > 0
        and Fraction(timeline["time_base"]) > 0
        and len(timeline["resolution"]) == 2
        and all(type(value) is int and value > 0 and value % 2 == 0 for value in timeline["resolution"]),
        "invalid timeline",
    )
    frame_rows = iter_jsonl(paths["frames"])
    try:
        header = next(frame_rows)
    except StopIteration:
        raise ValueError("empty frame index") from None
    rows = list(frame_rows)
    req(
        header["source_sha256"] == sources[source_ref]["sha256"]
        and count == len(rows) == header["decoded_frames"]
        and timeline["resolution"] == [header["width"], header["height"]]
        and Fraction(timeline["fps"]) == Fraction(header["avg_frame_rate"])
        and timeline["time_base"] == header["time_base"],
        "source/manifest mismatch",
    )
    req([row.get("source_frame_index") for row in rows] == sequence, "frame index gaps or reorder")
    keyframes = {item["frame"]: item for item in timeline["keyframes"]}
    req(
        list(keyframes) == [row["source_frame_index"] for row in rows if row["is_keyframe"]]
        and len(keyframes) == len(timeline["keyframes"]),
        "keyframe identities",
    )
    for frame, item in keyframes.items():
        req(
            item["pts"] == rows[frame]["pts"]
            and item["sha256"] == rows[frame]["keyframe_sha256"] == digest(resolve(root, item["file"])),
            "native keyframe mismatch",
        )

    motions = list(iter_jsonl(paths["motion"]))
    req(
        len(motions) == count
        and timeline["motion_check"] == [
            {"f": item["frame_index0"], "pts": item["pts"], "flag": item["flag"]} for item in motions
        ]
        and [item["f"] for item in timeline["motion_check"]] == sequence
        and [item["pts"] for item in timeline["motion_check"]] == [row["pts"] for row in rows],
        "all-frame evidence/PTS mismatch",
    )
    shots = read(paths["shots"])["shots"]
    shot_ids = []
    frame_to_shot = {}
    for shot in shots:
        shot_id = shot.get("shot_id", shot.get("id"))
        req(isinstance(shot_id, str) and shot_id.strip() and shot_id not in shot_ids,
            "shot mapping requires unique shot_id or id")
        shot_ids.append(shot_id)
        start = shot["source_index0_start"]
        end = shot["source_index0_end"]
        req(type(start) is int and type(end) is int and 0 <= start <= end < count, "invalid shot range")
        for frame in range(start, end + 1):
            frame_to_shot[frame] = shot_id
    req(
        timeline["shots"] == shots
        and [frame for shot in shots for frame in range(shot["source_index0_start"], shot["source_index0_end"] + 1)] == sequence,
        "shot gaps",
    )
    row_shot_ids = [row.get("shot_id") for row in rows]
    req(all(row_shot_ids[frame] == frame_to_shot[frame] for frame in sequence), "frame shot mapping mismatch")

    req(isinstance(data.get("scene_name"), str) and data["scene_name"].strip(), "missing scene_name")
    req(isinstance(data.get("coordinate_system"), dict), "missing coordinate_system")
    assets = data["instances"]
    ids = {asset["id"]: asset for asset in assets}
    req(len(ids) == len(assets) and len(ids) > 0, "duplicate or empty instance ID")
    req(data["active_camera"] in ids and ids[data["active_camera"]]["kind"] == "camera", "active camera missing")
    render = data["render"]
    req(render["engine"] == "BLENDER_WORKBENCH", "only Workbench isolated previews are allowed")
    req(type(render["jpeg_quality"]) is int and 1 <= render["jpeg_quality"] <= 100, "invalid JPEG quality")
    aa = render["aa"]
    req(
        (type(aa) is int and aa in {0, 5, 8, 11, 16, 32})
        or (isinstance(aa, str) and aa in {"OFF", "FXAA", "5", "8", "11", "16", "32"}),
        "invalid anti-aliasing setting",
    )
    req(type(render["studio"]) is bool and type(render["shadow"]) is bool and type(render["cavity"]) is bool,
        "invalid Workbench display settings")
    req(vec(render["background"], 3) and all(0 <= component <= 1 for component in render["background"]),
        "invalid preview background")
    req(isinstance(data["qa"].get("scene_status"), str) and data["qa"]["scene_status"].strip(),
        "missing scene_status")
    req(data["qa"]["visual_pass"] is False, "preview only")
    req(data["qa"].get("motion_test_frames") and all(frame in range(count) for frame in data["qa"]["motion_test_frames"]),
        "invalid motion test frames")

    def validate_keys(keys, fields):
        indices = [item["f"] for item in keys]
        req(bool(keys) and indices == sorted(set(indices)) and all(type(index) is int and index in range(count) for index in indices),
            "invalid key indices")
        req(all(vec(item[field], 3) for item in keys for field in fields), "invalid keyed transform")

    classes = data["classes"]
    for asset in assets:
        name = asset["id"]
        req(isinstance(name, str) and name and len(name) < 55 and asset["class_id"] in classes,
            "unknown class/invalid name")
        req(asset.get("observation_refs") and set(asset["observation_refs"]) <= sources.keys(), "missing evidence: " + name)
        req(all(type(frame) is int and frame in keyframes for frame in asset["observed_at_source_frames"])
            and asset["placement_status"] == "estimated_previsualization", "invalid observation/status: " + name)
        req(vec(asset["location"], 3) and vec(asset["color_linear"], 3)
            and all(0 <= component <= 1 for component in asset["color_linear"]), "invalid transform/color")
        parent = asset["parent"]
        chain = {name}
        while parent is not None:
            req(parent in ids and parent not in chain, "missing/cyclic parent")
            chain.add(parent)
            parent = ids[parent]["parent"]

        kind = asset["kind"]
        req(kind in {"mesh", "empty", "camera", "light", "rig"}, "unknown primitive container")
        req(bool(asset["parts"]) == (kind == "mesh"), "invalid geometry container")
        if asset.get("keys"):
            validate_keys(asset["keys"], ("loc", "rot"))
        if kind == "camera":
            camera = asset["camera"]
            validate_keys(camera["keys"], ("loc", "rot"))
            req([item["f"] for item in camera["keys"]] == sequence, "camera track incomplete")
            req(min(camera["lens_mm"], camera["sensor_width_mm"]) > 0 and camera["track_basis"] in sources,
                "invalid camera basis")
        if kind == "light":
            light = asset["light"]
            req(light["type"] in {"AREA", "POINT", "SPOT", "SUN"}
                and light["energy"] >= 0 and light["size"] > 0 and vec(light["aim"], 3), "invalid light")
        if kind == "rig":
            rig = asset["rig"]
            req(rig["source_ref"] in paths and paths[rig["source_ref"]].suffix.lower() == ".blend"
                and rig["motion_status"] == "test_not_mocap" and bool(rig["bone_rotations"]), "unverified rig or motion")
            for bone_keys in rig["bone_rotations"].values():
                validate_keys(bone_keys, ("rot",))
        for part in asset["parts"]:
            shape = part["shape"]
            req(shape in {"box", "ellipsoid", "curve", "taper", "torus"}, "unknown shape")
            if "tone" in part:
                req(isinstance(part["tone"], (int, float)) and 0 <= part["tone"] <= 1, "invalid tone")
            if shape in {"box", "ellipsoid", "torus"}:
                req(vec(part["xyz"], 3), "invalid primitive position")
            if shape in {"box", "ellipsoid"}:
                dimensions = part["size"] if shape == "box" else part["radii"]
                req(vec(dimensions, 3) and min(dimensions) > 0, "invalid dimensions")
            if shape == "torus":
                req(part["major"] > part["minor"] > 0 and vec(part["rot"], 3), "invalid torus")
            if shape == "curve":
                req(len(part["points"]) >= 2 and all(vec(point, 4) and point[3] > 0 for point in part["points"])
                    and part["radius"] > 0, "invalid curve")
            if shape == "taper":
                req(vec(part["a"], 3) and vec(part["b"], 3) and part["a"] != part["b"]
                    and vec(part["radii"], 2) and min(part["radii"]) >= 0 and max(part["radii"]) > 0
                    and 3 <= part["segments"] <= 128, "invalid taper")

    for relation in data["relations"]:
        req(relation["front"] in ids and relation["behind"] in ids and relation["front"] != relation["behind"]
            and relation["evidence"] in sources and all(frame in keyframes for frame in relation["frames"]),
            "bad occlusion/identity")
    for asset in assets:
        if "uniform_scale" in asset:
            req(type(asset["uniform_scale"]) in (int, float) and 0 < asset["uniform_scale"] <= 100,
                "invalid uniform scale")
        if asset["kind"] == "camera" and "lens_keys" in asset["camera"]:
            lens_keys = asset["camera"]["lens_keys"]
            req([item["f"] for item in lens_keys] == sequence
                and all(type(item["mm"]) in (int, float) and 1 < item["mm"] < 500 for item in lens_keys),
                "invalid lens track")

    _validate_project_evidence(data.get("project_evidence"), sources, keyframes, ids)
    return {
        "status": "eligible_for_isolated_preview_only",
        "frames": count,
        "keyframes": len(keyframes),
        "instances": len(ids),
        "classes": len(classes),
        "sources_hashed": len(paths),
        "motion_rows": len(motions),
        "formal_Q0_pass": False,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--receipt", type=Path)
    args = parser.parse_args()
    result = validate(read(args.manifest), args.root)
    result["manifest_sha256"] = digest(args.manifest)
    result["validator_sha256"] = digest(Path(__file__))
    output = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    print(output)
    if args.receipt:
        args.receipt.write_text(output, encoding="utf-8")
