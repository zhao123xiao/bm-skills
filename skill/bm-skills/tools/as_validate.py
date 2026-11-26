#!/usr/bin/env python3
"""Validate an AssetSurvey dataset against the actual input video metadata.

Usage: python tools/as_validate.py <as-assets.json> <as-frames.json> --video <source-video> [--profile project-profile.json]
Exit 0 = valid; 1 = data/schema failures; 2 = usage or input/read failure.
"""
import json
import math
import re
import shutil
import subprocess
import sys
from fractions import Fraction
from pathlib import Path

try:
    from jsonschema import Draft202012Validator, FormatChecker
except ImportError:
    print("ERROR AS-00: install project dependencies with `pip install -e .` (jsonschema required)")
    raise SystemExit(2)

HERE = Path(__file__).resolve().parent
ASSETS_SCHEMA = HERE.parent / "schemas" / "as-assets.schema.json"
FRAMES_SCHEMA = HERE.parent / "schemas" / "as-frames.schema.json"
FAMILY_OF_CLASS = {
    "floor": "ARCH", "wall": "ARCH", "ceiling": "ARCH", "column": "ARCH",
    "beam": "ARCH", "door_opening": "ARCH", "door_frame": "ARCH", "door_leaf": "ARCH",
    "window": "ARCH", "glass_partition": "ARCH", "threshold": "ARCH",
    "baseboard": "ARCH", "ceiling_cove": "ARCH", "corridor_junction": "ARCH",
    "luminaire": "FIX", "wall_sign": "FIX", "handrail": "FIX",
    "extinguisher_cabinet": "FIX", "dispenser": "FIX", "socket_switch": "FIX",
    "hvac_diffuser": "FIX", "sprinkler": "FIX", "curtain_track": "FIX",
    "notice_board": "FIX", "gurney": "PROP", "wheelchair": "PROP", "iv_pole": "PROP",
    "bin": "PROP", "chair": "PROP", "bed": "PROP", "cart": "PROP", "monitor": "PROP",
    "plant": "PROP", "mop_bucket": "PROP", "bench": "PROP", "linen_trolley": "PROP",
    "char_proxy": "CHAR", "char_contact": "CHAR", "char_occluder": "CHAR",
    "opening": "ARCH", "partition": "ARCH", "stair": "ARCH", "ramp": "ARCH", "railing": "ARCH",
    "furniture": "PROP", "equipment": "PROP", "vehicle": "PROP", "vegetation": "PROP",
    "terrain": "ARCH", "waterbody": "ARCH", "road": "ARCH", "bridge": "ARCH",
    "generic_prop": "PROP", "display": "FIX", "light_source": "FIX", "signage": "FIX",
}


def _reject_constant(value):
    raise ValueError(f"non-standard JSON numeric constant {value}")


def read_json(path):
    try:
        with Path(path).open(encoding="utf-8") as fh:
            return json.load(fh, parse_constant=_reject_constant)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"{path}: {exc}") from exc


def structural(instance, schema_path, label):
    validator = Draft202012Validator(read_json(schema_path), format_checker=FormatChecker())
    errors = sorted(validator.iter_errors(instance), key=lambda e: (list(map(str, e.absolute_path)), e.message))
    return [("AS-25", f"{label} {'/'.join(map(str, e.absolute_path)) or '<root>'}: {e.message[:180]}")
            for e in errors[:50]]


def hull(points):
    pts = sorted(set((round(p[0], 3), round(p[1], 3)) for p in points))
    if len(pts) < 3:
        return pts

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower, upper = [], []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def poly_area(poly):
    if len(poly) < 3:
        return 0.0
    return abs(sum(poly[i][0] * poly[(i + 1) % len(poly)][1]
                   - poly[(i + 1) % len(poly)][0] * poly[i][1]
                   for i in range(len(poly)))) / 2.0


def check_shots(doc):
    errors = []
    video = doc["meta"]["video"]
    n = video["n_frames"]
    shots = doc["shots"]
    if video["shot_count"] != len(shots):
        errors.append(("AS-10", f"shot_count={video['shot_count']} but shots has {len(shots)} entries"))
    seen = set()
    ordered = sorted(shots, key=lambda s: (s["source_index0_start"], s["source_index0_end"]))
    for shot in ordered:
        sid, start, end = shot["id"], shot["source_index0_start"], shot["source_index0_end"]
        if sid in seen:
            errors.append(("AS-10", f"duplicate shot id {sid}"))
        seen.add(sid)
        if end < start:
            errors.append(("AS-10", f"shot {sid} has end before start"))
        if end >= n:
            errors.append(("AS-13", f"shot {sid} ends at source index {end}, outside 0..{n-1}"))
        if shot.get("horizon_y_px") is not None and shot["horizon_y_px"] > video["height"]:
            errors.append(("AS-10", f"shot {sid} horizon_y_px exceeds source height {video['height']}"))
        if shot.get("vp_uv") is not None:
            vx, vy = shot["vp_uv"]
            if not (0 <= vx <= video["width"] and 0 <= vy <= video["height"]):
                errors.append(("AS-10", f"shot {sid} vanishing point lies outside source dimensions"))
    if ordered:
        if ordered[0]["source_index0_start"] != 0:
            errors.append(("AS-10", "shot ranges must start at source index 0"))
        for prev, cur in zip(ordered, ordered[1:]):
            if cur["source_index0_start"] <= prev["source_index0_end"]:
                errors.append(("AS-10", f"shots {prev['id']} and {cur['id']} overlap"))
            elif cur["source_index0_start"] != prev["source_index0_end"] + 1:
                errors.append(("AS-10", f"gap between shots {prev['id']} and {cur['id']}"))
        if ordered[-1]["source_index0_end"] != n - 1:
            errors.append(("AS-10", f"shot ranges end at {ordered[-1]['source_index0_end']}, expected {n-1}"))
    return errors, {s["id"]: s for s in shots}


def check_assets(doc):
    errors = []
    W, H, n = (doc["meta"]["video"][k] for k in ("width", "height", "n_frames"))
    measurement = doc["meta"].get("measurement_basis")
    if not isinstance(measurement, dict) or not measurement.get("scale_status"):
        errors.append(("AS-00", "meta.measurement_basis.scale_status is required; use measured, relative_only, or unknown"))
    elif measurement.get("scale_status") == "measured" and (not measurement.get("anchor_ids") or doc["meta"].get("unit") != "m"):
        errors.append(("AS-08", "measured scale requires unit=m and at least one source-evidenced anchor id"))
    elif measurement.get("scale_status") in ("relative_only", "unknown") and doc["meta"].get("unit") != "relative_unit":
        errors.append(("AS-08", "relative_only/unknown scale must use unit=relative_unit; do not report unsupported metres"))
    shot_errors, shots = check_shots(doc)
    errors.extend(shot_errors)
    anchors = {a["id"]: a for a in doc["anchors"]}
    if len(anchors) != len(doc["anchors"]):
        errors.append(("AS-08", "duplicate anchor id"))
    for anchor in doc["anchors"]:
        for frame in anchor["frames"]:
            if not 1 <= frame <= n:
                errors.append(("AS-13", f"anchor {anchor['id']} frame {frame} outside 1..{n}"))
    assets = doc["assets"]
    for omitted in doc["omitted"]:
        first, last = omitted["frame_range"]
        if not (0 <= first <= last < n):
            errors.append(("AS-13", f"omitted {omitted['id']} range [{first},{last}] outside source indices 0..{n-1}"))
        x, y, w, h = omitted["bbox_xywh_px"]
        if (w <= 0 or h <= 0 or w * h > W * H or x < 0 or y < 0 or
            x + w > W or y + h > H):
            errors.append(("AS-15", f"omitted {omitted['id']} bbox invalid or outside source bounds {W}x{H}"))
    seen = set()
    for a in assets:
        aid = a["id"]
        if aid in seen:
            errors.append(("AS-05", f"duplicate asset id {aid}"))
        seen.add(aid)
        fam = FAMILY_OF_CLASS.get(a["class"])
        if fam and not aid.startswith(fam + "-"):
            errors.append(("AS-01", f"{aid} class {a['class']} belongs to {fam} family"))
        if a["must_appear"] and a["must_not_appear"]:
            errors.append(("AS-11", f"{aid} has must_appear and must_not_appear"))
        d = a["dims_m"]
        if not all(d[k] > 0 for k in "whd"):
            errors.append(("AS-05", f"{aid} dimensions must be positive when metrically measured"))
        vol = a.get("volume")
        if vol and vol["method"] == "box":
            exact = d["w"] * d["h"] * d["d"]
            if not math.isclose(vol["value_m3"], exact, rel_tol=1e-9, abs_tol=1e-12):
                errors.append(("AS-06", f"{aid} box volume must equal w*h*d; measured-method uncertainty belongs in sigma_pct"))
        sa = a.get("surface_area")
        if sa and sa["method"] == "box_sum":
            exact = 2 * (d["w"] * d["h"] + d["w"] * d["d"] + d["h"] * d["d"])
            if not math.isclose(sa["value_m2"], exact, rel_tol=1e-9, abs_tol=1e-12):
                errors.append(("AS-06", f"{aid} box_sum area must equal box arithmetic; measured-method uncertainty belongs in sigma_pct"))
        if a["lod"] != "OMIT_PROXY" and not (vol and sa):
            errors.append(("AS-06", f"{aid} modeled asset lacks volume/surface_area"))
        ra = a.get("reference_anchor_id")
        if a["lod"] != "OMIT_PROXY" and ra is None and measurement.get("scale_status") == "measured":
            errors.append(("AS-08", f"{aid} modeled metric asset has no reference anchor"))
        if ra is not None and ra not in anchors:
            errors.append(("AS-08", f"{aid} references unknown anchor {ra}"))
        ev = a["evidence_frames"]
        roles = {e["role"] for e in ev}
        indices = [e["frame1"] for e in ev]
        if indices != sorted(indices):
            errors.append(("AS-10", f"{aid} evidence frames are not ascending"))
        for e in ev:
            i = e["source_index0"]
            if e["frame1"] != i + 1 or not (0 <= i < n):
                errors.append(("AS-13", f"{aid} evidence frame/index invalid: {i}/{e['frame1']} for N={n}"))
            shot = shots.get(e["shot"])
            if shot is None:
                errors.append(("AS-10", f"{aid} evidence references unknown shot {e['shot']}"))
            elif not (shot["source_index0_start"] <= i <= shot["source_index0_end"]):
                errors.append(("AS-10", f"{aid} frame {e['frame1']} not inside shot {e['shot']}"))
            x, y, w, h = e["bbox_xywh_px"]
            if (w <= 0 or h <= 0 or w * h > W * H or x < 0 or y < 0 or
                x + w > W or y + h > H):
                errors.append(("AS-15", f"{aid} evidence bbox is invalid or outside source bounds {W}x{H}"))
    return errors, shots


def check_frames(doc, assets_doc, shots):
    errors = []
    ids = {a["id"] for a in assets_doc["assets"]}
    omits = {o["id"] for o in assets_doc["omitted"]}
    n = assets_doc["meta"]["video"]["n_frames"]
    W, H = assets_doc["meta"]["video"]["width"], assets_doc["meta"]["video"]["height"]
    seen = set()
    for r in doc["records"]:
        key = (r["asset_id"], r["frame1"])
        if key in seen:
            errors.append(("AS-13", f"duplicate frame record {key[0]} @{key[1]}"))
        seen.add(key)
        i = r["source_index0"]
        if r["frame1"] != i + 1 or not (0 <= i < n):
            errors.append(("AS-13", f"{r['asset_id']} frame/index invalid: {i}/{r['frame1']} for N={n}"))
        if r["asset_id"] not in ids and r["asset_id"] not in omits:
            errors.append(("AS-13", f"{r['asset_id']} frame record references unknown asset"))
        shot = shots.get(r["shot"])
        if shot is None:
            errors.append(("AS-10", f"{r['asset_id']} frame {r['frame1']} references unknown shot {r['shot']}"))
        elif not (shot["source_index0_start"] <= i <= shot["source_index0_end"]):
            errors.append(("AS-10", f"{r['asset_id']} frame {r['frame1']} is outside declared shot {r['shot']}"))
        corners = r["corners_px"]
        bx, by, bw, bh = r["bbox_xywh_px"]
        if (bw <= 0 or bh <= 0 or bw * bh > W * H or bx < 0 or by < 0 or
            bx + bw > W or by + bh > H):
            errors.append(("AS-15", f"{r['asset_id']} bbox invalid or outside source bounds {W}x{H}"))
        outs = sum(1 for x, y in corners if x < 0 or x > W or y < 0 or y > H)
        touches_edge = bx <= 1 or by <= 1 or bx + bw >= W - 1 or by + bh >= H - 1
        if outs and r["occlusion"] not in ("offscreen", "unknown") and not touches_edge:
            errors.append(("AS-15", f"{r['asset_id']} has corners outside frame without edge-touching bbox"))
        if r["occlusion"] == "occluded" and not r.get("occluders"):
            errors.append(("AS-16", f"{r['asset_id']} occluded without occluder ids"))
    return errors


def probe_source_video(path):
    source = Path(path).expanduser().resolve()
    if not source.is_file():
        raise ValueError(f"source video does not exist: {source}")
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        raise ValueError("ffprobe is required to verify source video metadata")
    command = [ffprobe, "-v", "error", "-count_frames", "-select_streams", "v:0",
               "-show_entries", "stream=width,height,avg_frame_rate,nb_read_frames,sample_aspect_ratio,time_base",
               "-of", "json", str(source)]
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.returncode:
        raise ValueError(f"ffprobe failed: {result.stderr.strip()[-500:]}")
    data = json.loads(result.stdout)
    streams = data.get("streams", [])
    if not streams or not streams[0].get("nb_read_frames"):
        raise ValueError("ffprobe did not return decoded nb_read_frames")
    stream = streams[0]
    sar_text = stream.get("sample_aspect_ratio") or "1:1"
    try:
        sar = float(Fraction(sar_text.replace(":", "/")))
    except (ValueError, ZeroDivisionError):
        raise ValueError(f"invalid source sample_aspect_ratio: {sar_text}") from None
    return {"width": int(stream["width"]), "height": int(stream["height"]),
            "n_frames": int(stream["nb_read_frames"]), "fps": stream.get("avg_frame_rate"),
            "pixel_aspect": sar, "time_base": stream.get("time_base")}


def profile_errors(profile, assets, frames):
    counts = profile.get("counts", {})
    errors, warnings = [], []
    values = {
        "assets_min": len(assets["assets"]), "assets_max": len(assets["assets"]),
        "omitted_min": len(assets["omitted"]), "omitted_max": len(assets["omitted"]),
        "must_appear_min": sum(bool(a["must_appear"]) for a in assets["assets"]),
        "frame_records_max": len(frames["records"]),
    }
    for key, actual in values.items():
        if key not in counts:
            continue
        expected = counts[key]
        failed = actual < expected if key.endswith("_min") else actual > expected
        if failed:
            errors.append(("AS-27", f"profile {profile['profile_id']}: {key}={expected}, actual={actual}"))
    for low, high in (("assets_min", "assets_max"), ("omitted_min", "omitted_max"),
                      ("contact_episodes_min", "contact_episodes_max")):
        if low in counts and high in counts and counts[low] > counts[high]:
            errors.append(("AS-27", f"profile range invalid: {low} exceeds {high}"))
    if "contact_episodes_min" in counts or "contact_episodes_max" in counts:
        runs = {}
        for record in frames["records"]:
            if record["contact"] in ("none", "unknown"):
                continue
            runs.setdefault((record["asset_id"], record["contact"]), []).append(record["frame1"])
        episodes = 0
        for seq in runs.values():
            seq = sorted(set(seq))
            episodes += 1 + sum(cur - prev > 1 for prev, cur in zip(seq, seq[1:]))
        if episodes < counts.get("contact_episodes_min", 0) or episodes > counts.get("contact_episodes_max", math.inf):
            errors.append(("AS-27", f"profile {profile['profile_id']}: contact episodes outside configured range; actual={episodes}"))
    for gate_id, gate in profile.get("measurement_gates", {}).items():
        actual, threshold, op = gate["value"], gate["threshold"], gate["operator"]
        try:
            failed = {"eq": lambda: actual != threshold, "lte": lambda: actual > threshold,
                      "gte": lambda: actual < threshold, "abs_lte": lambda: abs(actual) > threshold,
                      "between": lambda: not (threshold[0] <= actual <= threshold[1])}[op]()
        except (TypeError, ValueError, IndexError, KeyError):
            errors.append(("AS-00", f"measurement gate {gate_id} has incompatible value/operator/threshold"))
            continue
        if failed:
            row = ("AS-28", f"gate {gate_id} failed: observed={actual} {op} {threshold} {gate['unit']}; basis={gate['basis']}; source={gate['source']}")
            (warnings if gate["decision"] == "warn" else errors).append(row)
    return errors, warnings


def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser(description="Validate an AssetSurvey dataset against its exact source video.")
    parser.add_argument("assets")
    parser.add_argument("frames")
    parser.add_argument("--video", required=True)
    parser.add_argument("--profile", help="required video-specific measurement/provenance gate profile")
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    try:
        assets, frames = read_json(args.assets), read_json(args.frames)
        profile = read_json(args.profile) if args.profile else None
        source = probe_source_video(args.video)
        if profile is None:
            raise ValueError("project-specific --profile is required; universal measurement thresholds are not applied")
    except (ValueError, OSError, json.JSONDecodeError, subprocess.SubprocessError) as exc:
        print(f"ERROR AS-00: {exc}")
        return 2
    structural_errors = structural(assets, ASSETS_SCHEMA, "assets") + structural(frames, FRAMES_SCHEMA, "frames")
    structural_errors += structural(profile, HERE.parent / "schemas" / "as-profile.schema.json", "profile")
    import hashlib
    source_sha = hashlib.sha256(Path(args.video).read_bytes()).hexdigest()
    if profile.get("source_video_sha256") != source_sha:
        structural_errors.append(("AS-00", "profile source_video_sha256 does not match exact input video"))
    if not profile.get("measurement_gates"):
        structural_errors.append(("AS-00", "profile requires traceable measurement_gates; empty gates are not an approval"))
    registry_path = HERE.parent / "references" / "rule-source-registry.json"
    try:
        registry = read_json(registry_path)
        verified_rule_ids = {row["rule_id"] for row in registry.get("rules", []) if row.get("verified") is True}
        verified_rule_ids.update(row["rule_id"] for row in registry.get("spec_map_candidate_rules", []) if row.get("verified") is True)
    except (ValueError, OSError, KeyError, TypeError):
        verified_rule_ids = set()
        structural_errors.append(("AS-00", "rule-source registry is missing or invalid"))
    for gate_id, gate in profile.get("measurement_gates", {}).items():
        if gate.get("basis") == "source_hard_requirement":
            source_ref = gate.get("source", "")
            if not source_ref.startswith("registry:") or source_ref.removeprefix("registry:") not in verified_rule_ids:
                structural_errors.append(("AS-00", f"source-hard gate {gate_id} cites no verified exact source rule in rule-source-registry.json"))
        if gate.get("basis") == "research_warning" and gate.get("decision", "warn") != "warn":
            structural_errors.append(("AS-00", f"research-only gate {gate_id} cannot be promoted to a blocking threshold without a source-hard rule or project approval"))
        if gate.get("basis") == "source_hard_requirement" and gate.get("decision", "block") != "block":
            structural_errors.append(("AS-00", f"source-hard gate {gate_id} must be explicitly blocking"))
    gate_warnings = []
    if structural_errors:
        errors = structural_errors
    else:
        declared = assets["meta"]["video"]
        errors = []
        for key in ("width", "height", "n_frames"):
            if int(declared[key]) != source[key]:
                errors.append(("AS-26", f"declared video {key}={declared[key]} but source decodes as {source[key]}"))
        if not math.isclose(float(declared["pixel_aspect"]), source["pixel_aspect"], rel_tol=0, abs_tol=1e-9):
            errors.append(("AS-26", f"declared pixel_aspect={declared['pixel_aspect']} but source decodes as {source['pixel_aspect']}"))
        source_fps = source["fps"]
        if source_fps and source_fps != "0/0":
            try:
                actual_fps = float(Fraction(source_fps))
                if abs(float(declared["fps"]) - actual_fps) > 1e-6:
                    errors.append(("AS-26", f"declared video fps={declared['fps']} but source is {source_fps}"))
            except (ValueError, ZeroDivisionError, TypeError):
                errors.append(("AS-26", f"invalid FPS metadata: declared={declared['fps']} source={source_fps}"))
        if not errors:
            errors, shots = check_assets(assets)
            errors += check_frames(frames, assets, shots)
            if profile is not None:
                gate_errors, gate_warnings = profile_errors(profile, assets, frames)
                errors += gate_errors
    if errors:
        for code, message in errors:
            print(f"FAIL {code}: {message}")
        print(f"\n{len(errors)} failure(s)")
        return 1
    profile_name = profile["profile_id"]
    for code, message in gate_warnings:
        print(f"WARN {code}: {message}")
    print(f"PASS assets={len(assets['assets'])} omitted={len(assets['omitted'])} records={len(frames['records'])} frames={assets['meta']['video']['n_frames']} shots={len(assets['shots'])} profile={profile_name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
