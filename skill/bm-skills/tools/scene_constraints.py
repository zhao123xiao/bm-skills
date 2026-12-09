#!/usr/bin/env python3
"""Recover camera, horizon and metric constraints from a single frame (no GPU, no models).

Methods (see ``references/video-to-geometry.md``):
  * line segments            -> OpenCV LSD
  * vanishing points         -> pairwise RANSAC over segment lines, angular inliers
  * focal length + rotation  -> orthogonal-VP calibration (Caprile & Torre; Hartley & Zisserman)
  * horizon / pitch / roll   -> horizon through the two horizontal VPs
  * metric measurements      -> ground-plane homography + ray/plane intersection
  * plane rectification      -> homography from a user-supplied rectangle

Everything is deterministic and runs on CPU with numpy + opencv. The tool never
claims metric truth: any scale comes from an anchor you declare, and the anchor is
written into the output so a reviewer can see whether it was observed or assumed.

Modes
-----
detect   lines -> VPs -> focal -> horizon; writes constraints JSON + report
measure  with --constraints: ground quad -> 3D points, distances, heights
rectify  with 4 corner points + real width/height: metric coordinates in that plane

Examples
--------
python tools/scene_constraints.py detect --image frames/keyframes/f000060.png \
    --out constraints.json --report constraints.md

python tools/scene_constraints.py measure --constraints constraints.json \
    --ground-quad 420,1900 2200,1980 2180,1500 480,1470 --ground-size 300,120 \
    --probe floor_a=900,1800 floor_b=1800,1750 --report measure.md
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

import numpy as np

try:
    import cv2
except ImportError:  # pragma: no cover
    cv2 = None


class ConstraintError(Exception):
    pass


# ---------------------------------------------------------------- line detection


def detect_segments(image_path: Path, roi: tuple[int, int, int, int] | None,
                    min_length: float, max_segments: int) -> tuple[list[dict[str, Any]], tuple[int, int]]:
    if cv2 is None:
        raise ConstraintError("opencv-python is required (cv2 import failed)")
    # cv2.imread cannot open non-ASCII paths on Windows; decode bytes instead.
    try:
        buffer = np.fromfile(str(image_path), dtype=np.uint8)
    except OSError as exc:
        raise ConstraintError(f"cannot read image: {exc}") from None
    image = cv2.imdecode(buffer, cv2.IMREAD_GRAYSCALE)
    if image is None:
        raise ConstraintError(f"cannot decode image: {image_path}")
    height, width = image.shape
    offset_x = offset_y = 0
    if roi:
        x, y, w, h = roi
        if x < 0 or y < 0 or x + w > width or y + h > height:
            raise ConstraintError(f"roi {roi} exceeds image {width}x{height}")
        image = image[y:y + h, x:x + w]
        offset_x, offset_y = x, y

    # Dark, low-texture plates: equalise locally before edge detection.
    clahe = cv2.createCLAHE(clipLimit=3.0, tileGridSize=(8, 8))
    enhanced = clahe.apply(image)
    blurred = cv2.GaussianBlur(enhanced, (5, 5), 0)

    detector = cv2.createLineSegmentDetector(cv2.LSD_REFINE_ADV)
    raw = detector.detect(blurred)[0]
    segments: list[dict[str, Any]] = []
    if raw is None:
        return segments, (width, height)
    for entry in raw.reshape(-1, 4):
        x1, y1, x2, y2 = [float(value) for value in entry]
        x1 += offset_x
        y1 += offset_y
        x2 += offset_x
        y2 += offset_y
        length = math.hypot(x2 - x1, y2 - y1)
        if length < min_length:
            continue
        segments.append({"x1": x1, "y1": y1, "x2": x2, "y2": y2, "length": length,
                         "angle_deg": math.degrees(math.atan2(y2 - y1, x2 - x1))})
    segments.sort(key=lambda item: -item["length"])
    if len(segments) < 40:
        # Dark, low-texture plates produce few long lines; retry with a shorter
        # threshold before giving up, and report the effective one.
        for factor in (0.5, 0.25):
            retry_limit = max(min_length * factor, 8.0)
            detector = cv2.createLineSegmentDetector(cv2.LSD_REFINE_ADV)
            raw = detector.detect(blurred)[0]
            if raw is None:
                break
            candidate = []
            for entry in raw.reshape(-1, 4):
                x1, y1, x2, y2 = [float(value) for value in entry]
                x1 += offset_x
                y1 += offset_y
                x2 += offset_x
                y2 += offset_y
                length = math.hypot(x2 - x1, y2 - y1)
                if length < retry_limit:
                    continue
                candidate.append({"x1": x1, "y1": y1, "x2": x2, "y2": y2, "length": length,
                                  "angle_deg": math.degrees(math.atan2(y2 - y1, x2 - x1))})
            if len(candidate) >= 40:
                candidate.sort(key=lambda item: -item["length"])
                return candidate[:max_segments], (width, height)
    return segments[:max_segments], (width, height)


# ------------------------------------------------------------- vanishing points


def line_homogeneous(segment: dict[str, Any]) -> np.ndarray:
    p1 = np.array([segment["x1"], segment["y1"], 1.0])
    p2 = np.array([segment["x2"], segment["y2"], 1.0])
    line = np.cross(p1, p2)
    norm = np.hypot(line[0], line[1])
    if norm < 1e-9:
        return line
    return line / norm


def vp_from_pair(line_a: np.ndarray, line_b: np.ndarray) -> np.ndarray | None:
    point = np.cross(line_a, line_b)
    if abs(point[2]) < 1e-12:
        # Parallel lines: the direction is the point at infinity.
        direction = np.array([point[0], point[1], 0.0])
        norm = np.linalg.norm(direction)
        if norm < 1e-12:
            return None
        return direction / norm
    return point / point[2]


def angular_inliers(vp: np.ndarray, segments: list[dict[str, Any]], tolerance_deg: float) -> list[int]:
    cos_tol = math.cos(math.radians(tolerance_deg))
    at_infinity = abs(vp[2]) < 1e-9
    vp_direction = None
    if at_infinity:
        norm = math.hypot(vp[0], vp[1])
        if norm < 1e-12:
            return []
        vp_direction = np.array([vp[0], vp[1]]) / norm

    vp_xy = vp[:2]
    inliers = []
    for index, segment in enumerate(segments):
        start = np.array([segment["x1"], segment["y1"]])
        end = np.array([segment["x2"], segment["y2"]])
        direction = end - start
        norm = np.linalg.norm(direction)
        if norm < 1e-9:
            continue
        direction = direction / norm
        if at_infinity:
            if abs(float(np.dot(direction, vp_direction))) >= cos_tol:
                inliers.append(index)
            continue
        to_vp = vp_xy - start
        distance = np.linalg.norm(to_vp)
        if distance < 1e-9:
            continue
        # The VP must lie on the line's own side: the segment points at it.
        cos_angle = float(np.dot(direction, to_vp / distance))
        if abs(cos_angle) >= cos_tol:
            inliers.append(index)
    return inliers


def ransac_vps(segments: list[dict[str, Any]], iterations: int, tolerance_deg: float,
               min_support: int, max_vps: int, seed: int = 7) -> list[dict[str, Any]]:
    lines = [line_homogeneous(segment) for segment in segments]
    remaining = list(range(len(segments)))
    rng = np.random.default_rng(seed)
    found = []
    while len(remaining) >= max(6, min_support) and len(found) < max_vps:
        best: dict[str, Any] | None = None
        for _ in range(iterations):
            if len(remaining) < 2:
                break
            first, second = rng.choice(remaining, size=2, replace=False)
            if abs(segments[first]["angle_deg"] - segments[second]["angle_deg"]) < 3.0:
                continue
            vp = vp_from_pair(lines[first], lines[second])
            if vp is None:
                continue
            subset = [segments[index] for index in remaining]
            inliers_local = angular_inliers(vp, subset, tolerance_deg)
            if best is None or len(inliers_local) > len(best["inliers"]):
                best = {"vp": vp, "inliers": inliers_local}
        if best is None or len(best["inliers"]) < min_support:
            break
        # Refine: least-squares intersection of the supporting lines.
        support_lines = np.array([lines[remaining[index]] for index in best["inliers"]])
        vp_refined = _least_squares_point(support_lines)
        if vp_refined is None:
            break
        subset = [segments[index] for index in remaining]
        refined_inliers = angular_inliers(vp_refined, subset, tolerance_deg)
        if len(refined_inliers) < min_support:
            break
        member_ids = [remaining[index] for index in refined_inliers]
        angles = [segments[index]["angle_deg"] for index in member_ids]
        lengths = [segments[index]["length"] for index in member_ids]
        vertical_votes = sum(1 for index in member_ids if abs(segments[index]["y2"] - segments[index]["y1"])
                             > abs(segments[index]["x2"] - segments[index]["x1"]))
        found.append({
            "vp": [float(vp_refined[0]), float(vp_refined[1]), float(vp_refined[2])],
            "support": len(member_ids),
            "support_total_length_px": float(sum(lengths)),
            "member_indices": member_ids,
            "mean_angle_deg": float(np.mean(angles)),
            "vertical_vote_ratio": vertical_votes / max(len(member_ids), 1),
        })
        ids = set(member_ids)
        remaining = [index for index in remaining if index not in ids]
    return found


def _least_squares_point(lines: np.ndarray) -> np.ndarray | None:
    if len(lines) < 2:
        return None
    try:
        _, _, vt = np.linalg.svd(lines)
    except np.linalg.LinAlgError:
        return None
    point = vt[-1]
    norm = np.linalg.norm(point)
    if norm < 1e-12:
        return None
    point = point / norm
    if abs(point[2]) < 1e-9:
        return np.array([point[0], point[1], 0.0])
    return point / point[2]


# ------------------------------------------------------------------- calibration


FOCAL_MIN_RATIO = 0.35   # f >= 0.35·W  ≈ HFOV ≤ 110°
FOCAL_MAX_RATIO = 6.0    # f <= 6.0·W   ≈ HFOV ≥ 9.5°（2.4.1：原 1.5·W ≈ HFOV 37° 会把电影长焦全判掉，问题 #24）


def focal_from_vps(vps: list[np.ndarray], principal: np.ndarray,
                   image_width: int | None = None,
                   min_ratio: float = FOCAL_MIN_RATIO, max_ratio: float = FOCAL_MAX_RATIO) -> dict[str, Any]:
    """Focal length from mutually orthogonal vanishing points (square pixels).

    For orthogonal directions: (v1-c).(v2-c) + f^2 = 0  =>  f^2 = -(v1-c).(v2-c)
    with v = (x, y, 1) homogeneous image points and c = (cx, cy).

    Far-away vanishing points make this estimate extremely sensitive, so implausible
    values are rejected instead of reported: a 220 mm equivalent on a wide shot is a
    symptom of a bad VP pair, not a lens.
    """
    cx, cy = principal
    estimates = []
    rejected = []
    for i in range(len(vps)):
        for j in range(i + 1, len(vps)):
            a, b = vps[i], vps[j]
            if abs(a[2]) < 1e-6 or abs(b[2]) < 1e-6:
                rejected.append("vanishing point at infinity")
                continue
            ax, ay = a[0] / a[2] - cx, a[1] / a[2] - cy
            bx, by = b[0] / b[2] - cx, b[1] / b[2] - cy
            value = -(ax * bx + ay * by)
            if value <= 0:
                rejected.append("non-positive focal (VP pair not orthogonal)")
                continue
            estimate = math.sqrt(value)
            if image_width and not (min_ratio * image_width <= estimate <= max_ratio * image_width):
                rejected.append(f"implausible focal {estimate:.0f}px for width {image_width} "
                                f"(bounds {min_ratio:g}–{max_ratio:g}·W)")
                continue
            estimates.append(estimate)
    if not estimates:
        return {"focal_px": None, "estimates": [], "status": "unreliable", "rejected": rejected}
    estimates.sort()
    spread = estimates[-1] / estimates[0] if estimates[0] > 0 else float("inf")
    focal = float(np.median(estimates))
    status = "ok" if (spread <= 1.6 and len(estimates) >= 2) else "single_or_inconsistent"
    return {"focal_px": focal, "estimates": estimates, "status": status, "spread": spread, "rejected": rejected}


def rotation_from_vps(vps: list[np.ndarray], focal: float, principal: np.ndarray) -> np.ndarray:
    cx, cy = principal
    axes = []
    for vp in vps:
        if abs(vp[2]) < 1e-9:
            direction = np.array([vp[0], vp[1], 0.0])
        else:
            direction = np.array([vp[0] / vp[2] - cx, vp[1] / vp[2] - cy, focal])
        axes.append(direction / np.linalg.norm(direction))
    while len(axes) < 3:
        axes.append(None)  # type: ignore[arg-type]
    if any(axis is None for axis in axes):
        # Build the missing axis from the cross product of the first two.
        third = np.cross(axes[0], axes[1])
        axes[2] = third / np.linalg.norm(third)
    # Columns of R^T are the world axes in camera coordinates.
    matrix = np.stack([axes[0], axes[1], axes[2]], axis=1)
    u, _, vt = np.linalg.svd(matrix)
    rotation_transpose = u @ vt
    if np.linalg.det(rotation_transpose) < 0:
        rotation_transpose[:, 2] *= -1
    return rotation_transpose.T  # world -> camera


def horizon_from_vps(horizontal_vps: list[np.ndarray]) -> np.ndarray | None:
    if len(horizontal_vps) < 2:
        return None
    line = np.cross(horizontal_vps[0], horizontal_vps[1])
    norm = np.hypot(line[0], line[1])
    if norm < 1e-12:
        return None
    return line / norm


def classify_vps(found: list[dict[str, Any]], segments: list[dict[str, Any]],
                 image_size: tuple[int, int]) -> dict[str, Any]:
    width, height = image_size
    details = []
    for entry in found:
        index = entry["member_indices"]
        angles = [segments[i]["angle_deg"] for i in index]
        # Fold to [0, 180): 0 = horizontal, 90 = vertical.
        folded = [angle % 180.0 for angle in angles]
        median = float(np.median(folded))
        details.append({**{k: v for k, v in entry.items() if k != "member_indices"},
                        "median_angle_deg": median,
                        "vertical_share": float(np.mean([90.0 - 45.0 <= value <= 90.0 + 45.0 for value in folded])),
                        "vp_xy": [entry["vp"][0] / entry["vp"][2] if abs(entry["vp"][2]) > 1e-9 else None,
                                  entry["vp"][1] / entry["vp"][2] if abs(entry["vp"][2]) > 1e-9 else None]})
    vertical = None
    horizontals = []
    for detail in details:
        if 45.0 <= detail["median_angle_deg"] <= 135.0:
            if vertical is None or detail["support"] > vertical["support"]:
                if vertical is not None:
                    # A second vertical-ish cluster is a wall-plane normal, not a
                    # horizontal axis: drop it instead of polluting the horizon.
                    continue
                vertical = detail
            continue
        horizontals.append(detail)
    horizontals.sort(key=lambda item: -item["support"])
    return {"all": details, "vertical": vertical, "horizontals": horizontals}


def pitch_roll_from_horizon(horizon: np.ndarray, focal: float, principal: np.ndarray,
                            image_size: tuple[int, int]) -> dict[str, Any]:
    width, height = image_size
    cx, cy = principal
    line = horizon / max(np.hypot(horizon[0], horizon[1]), 1e-12)
    # Signed distance of image centre to the horizon, in pixels.
    distance = (line[0] * cx + line[1] * cy + line[2])
    pitch = math.atan2(distance, focal)
    roll = math.atan2(-line[0], line[1]) if abs(line[1]) > 1e-12 else 0.0
    return {"horizon_line": [float(value) for value in line],
            "horizon_center_offset_px": float(distance),
            "pitch_deg": math.degrees(pitch),
            "roll_deg": math.degrees(roll)}


# -------------------------------------------------------------------- projection


def intrinsics(focal: float, principal: np.ndarray) -> np.ndarray:
    return np.array([[focal, 0.0, principal[0]], [0.0, focal, principal[1]], [0.0, 0.0, 1.0]])


def world_ray(pixel: tuple[float, float], calibration: dict[str, Any]) -> np.ndarray:
    k = intrinsics(calibration["focal_px"], np.array(calibration["principal_point"]))
    rotation = np.array(calibration["rotation_world_to_camera"])
    camera_direction = np.linalg.solve(k, np.array([pixel[0], pixel[1], 1.0]))
    direction = rotation.T @ camera_direction
    return direction / np.linalg.norm(direction)


def fit_plane(points: np.ndarray) -> tuple[np.ndarray, float]:
    centroid = points.mean(axis=0)
    centered = points - centroid
    _, _, vt = np.linalg.svd(centered)
    normal = vt[-1]
    normal = normal / np.linalg.norm(normal)
    return normal, float(np.dot(normal, centroid))


def project_to_plane(pixel: tuple[float, float], calibration: dict[str, Any],
                     normal: np.ndarray, offset: float) -> np.ndarray:
    ray = world_ray(pixel, calibration)
    denominator = float(np.dot(normal, ray))
    if abs(denominator) < 1e-9:
        raise ConstraintError(f"ray through {pixel} is parallel to the plane")
    depth = offset / denominator
    if depth <= 0:
        raise ConstraintError(f"ray through {pixel} intersects the plane behind the camera")
    return ray * depth


def axis_basis(normal: np.ndarray, rotation: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    up = normal / np.linalg.norm(normal)
    forward_hint = -rotation[2]  # camera view direction in world space
    forward = forward_hint - np.dot(forward_hint, up) * up
    if np.linalg.norm(forward) < 1e-6:
        forward = np.array([0.0, 1.0, 0.0]) - np.dot([0.0, 1.0, 0.0], up) * up
    forward = forward / np.linalg.norm(forward)
    right = np.cross(forward, up)
    right = right / np.linalg.norm(right)
    return right, forward, up


# ------------------------------------------------------------------------ modes


def mode_detect(args: argparse.Namespace) -> int:
    image_path = Path(args.image).expanduser().resolve()
    roi = tuple(int(value) for value in args.roi.split(",")) if args.roi else None
    segments, image_size = detect_segments(image_path, roi, args.min_length, args.max_segments)
    if len(segments) < 6:
        raise ConstraintError(f"only {len(segments)} segments >= {args.min_length}px; lower --min-length or crop")
    found = ransac_vps(segments, args.iterations, args.tolerance, args.min_support, 3)
    if not found:
        raise ConstraintError("no vanishing point found; try a frame with more parallel structure")
    classified = classify_vps(found, segments, image_size)
    width, height = image_size
    principal = np.array([width / 2.0, height / 2.0])
    if args.principal_point:
        principal = np.array([float(value) for value in args.principal_point.split(",")])

    orthogonal = []
    if classified["vertical"]:
        orthogonal.append(np.array(classified["vertical"]["vp"]))
    for entry in classified["horizontals"][:2]:
        orthogonal.append(np.array(entry["vp"]))

    focal = focal_from_vps(orthogonal, principal, width, args.focal_min_ratio, args.focal_max_ratio)
    focal["bounds_ratio"] = [args.focal_min_ratio, args.focal_max_ratio]
    if args.focal_px:
        focal = {"focal_px": float(args.focal_px), "estimates": [float(args.focal_px)],
                 "status": "user_supplied", "source": "user_supplied"}
    focal_px = focal.get("focal_px")
    if focal_px:
        focal["focal_mm"] = focal_px / width * 36.0
        focal["hfov_deg"] = math.degrees(2 * math.atan(36.0 / 2.0 / focal["focal_mm"]))
    else:
        focal["focal_mm"] = None
        focal["hfov_deg"] = None
        print("WARN: vanishing-point focal unreliable on this frame; constraints will carry "
              "focal_px=null. Pass --focal-px if you have a lens/camera-solve value. "
              "Plane rectification still works; heights and camera-space 3D will not.", file=sys.stderr)
    focal["source"] = focal.get("source", "vanishing_points")

    rotation = rotation_from_vps(orthogonal, focal_px, principal) if focal_px else None

    horizon = None
    if len(classified["horizontals"]) >= 2:
        horizon = horizon_from_vps([np.array(classified["horizontals"][0]["vp"]),
                                    np.array(classified["horizontals"][1]["vp"])])
    horizon_info = {}
    if horizon is not None and focal_px:
        horizon_info = pitch_roll_from_horizon(horizon, focal_px, principal, image_size)
        horizon_info["reliable"] = abs(horizon_info["roll_deg"]) <= 20.0
    elif horizon is not None:
        horizon_info = {"horizon_line": [float(value) for value in horizon / max(np.hypot(horizon[0], horizon[1]), 1e-12)],
                        "pitch_deg": None, "roll_deg": None,
                        "reliable": False, "note": "horizon line only; no focal to convert to pitch"}

    document = {
        "protocol": "bm-scene-constraints/1.0",
        "image": str(image_path),
        "image_size": [width, height],
        "roi": roi,
        "principal_point": [float(principal[0]), float(principal[1])],
        "focal": focal,
        "rotation_world_to_camera": rotation.tolist() if rotation is not None else None,
        "vanishing_points": {
            "vertical": classified["vertical"],
            "horizontals": classified["horizontals"],
        },
        "horizon": horizon_info,
        "segments_used": len(segments),
        "method": {
            "lines": "OpenCV LSD (REFINE_ADV) on CLAHE-enhanced grayscale",
            "vps": f"pairwise RANSAC, {args.iterations} iterations, {args.tolerance} deg tolerance",
            "focal": "orthogonal vanishing points, square pixels, principal point given",
            "limits": "assumes square pixels and known principal point; failure modes in references/video-to-geometry.md",
        },
    }
    if args.out:
        Path(args.out).expanduser().write_text(json.dumps(document, ensure_ascii=False, indent=1) + "\n",
                                               encoding="utf-8")
        print(f"constraints: {args.out}")
    if args.report:
        Path(args.report).expanduser().write_text(render_detect_report(document), encoding="utf-8")
        print(f"report: {args.report}")
    print_detect(document)
    return 0


def print_detect(document: dict[str, Any]) -> None:
    focal = document["focal"]
    print(f"image {document['image']}  {document['image_size'][0]}x{document['image_size'][1]}")
    print(f"segments={document['segments_used']}  principal={[round(v, 1) for v in document['principal_point']]}")
    for name in ("vertical",):
        entry = document["vanishing_points"][name]
        if entry:
            print(f"VP {name:<10} support={entry['support']:3d}  angle={entry['median_angle_deg']:+7.2f} deg")
    for index, entry in enumerate(document["vanishing_points"]["horizontals"][:2]):
        print(f"VP horizon{index} support={entry['support']:3d}  angle={entry['median_angle_deg']:+7.2f} deg  "
              f"vertical_share={entry['vertical_share']:.2f}")
    if focal.get("focal_px"):
        print(f"focal_px={focal['focal_px']:.1f}  focal_mm(36mm)={focal['focal_mm']:.2f}  "
              f"hfov={focal['hfov_deg']:.2f} deg  status={focal.get('status')}")
    else:
        print(f"focal: UNRELIABLE (rejected: {focal.get('rejected')})")
    if document["horizon"]:
        horizon = document["horizon"]
        pitch = horizon.get("pitch_deg")
        roll = horizon.get("roll_deg")
        print(f"pitch={'n/a' if pitch is None else f'{pitch:+.2f} deg'}  "
              f"roll={'n/a' if roll is None else f'{roll:+.2f} deg'}  reliable={horizon.get('reliable')}")


def render_detect_report(document: dict[str, Any]) -> str:
    focal = document["focal"]
    rows = [
        "# 单帧几何约束（scene_constraints detect）",
        "",
        f"- image: `{document['image']}` ({document['image_size'][0]}×{document['image_size'][1]})",
        f"- segments used: {document['segments_used']}",
        f"- principal point: {[round(v, 1) for v in document['principal_point']]}",
    ]
    if focal.get("focal_px"):
        rows.append(f"- focal: {focal['focal_px']:.1f} px = {focal['focal_mm']:.2f} mm (36 mm sensor), "
                    f"HFOV {focal['hfov_deg']:.2f}°, source=`{focal['source']}`, status=`{focal.get('status')}`")
    else:
        rows.append(f"- focal: **不可靠/未定**（拒绝原因：{focal.get('rejected')}）；不要拿它当镜头参数")
    rows += [
        "",
        "## 消失点",
        "",
        "| 轴 | 支撑线段 | 线段长度和(px) | 中位线角(°) | 竖直票比 |",
        "|---|---:|---:|---:|---:|",
    ]
    vertical = document["vanishing_points"]["vertical"]
    if vertical:
        rows.append(f"| vertical | {vertical['support']} | {vertical['support_total_length_px']:.0f} | "
                    f"{vertical['median_angle_deg']:+.2f} | {vertical['vertical_vote_ratio']:.2f} |")
    for index, entry in enumerate(document["vanishing_points"]["horizontals"][:2]):
        rows.append(f"| horizontal {index} | {entry['support']} | {entry['support_total_length_px']:.0f} | "
                    f"{entry['median_angle_deg']:+.2f} | {entry['vertical_vote_ratio']:.2f} |")
    if document["horizon"]:
        horizon = document["horizon"]
        rows += ["", "## 地平线与相机姿态", "",
                 f"- horizon: `{ [round(v, 6) for v in horizon['horizon_line']] }`",
                 f"- reliable: {horizon.get('reliable')}"]
        if horizon.get("pitch_deg") is not None:
            rows += [f"- 画面中心到地平线: {horizon['horizon_center_offset_px']:+.1f} px",
                     f"- pitch: {horizon['pitch_deg']:+.2f}°",
                     f"- roll: {horizon['roll_deg']:+.2f}°"]
        else:
            rows += [f"- pitch/roll: 未定（{horizon.get('note', '缺少焦距')}）"]
    rows += ["", "## 方法", ""] + [f"- {key}: {value}" for key, value in document["method"].items()]
    rows += ["", "> 这些是**图像约束**，不是已验证的米制真值；尺度必须由外部锚点给出并标注 observed/assumed。"]
    return "\n".join(rows) + "\n"


def load_constraints(path: Path) -> dict[str, Any]:
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ConstraintError(f"cannot read constraints: {exc}") from None
    if not document.get("focal", {}).get("focal_px"):
        print("WARN: constraints carry no usable focal_px; running in plane-only mode "
              "(no camera-space 3D, no heights).", file=sys.stderr)
    return document


def parse_point_set(tokens: list[str] | str) -> list[dict[str, Any]]:
    """Parse ['name=x,y', ...] (or one whitespace-separated string) into labeled pixels."""
    if isinstance(tokens, str):
        tokens = tokens.split()
    items = []
    for token in tokens:
        if "=" not in token:
            raise ConstraintError(f"expected name=x,y, got {token!r}")
        name, coords = token.split("=", 1)
        x, y = coords.split(",")
        items.append({"name": name, "pixel": [float(x), float(y)]})
    return items


def load_spec(path: Path | None) -> dict[str, Any]:
    """Load a measurement spec JSON (avoids shell quoting of negative pixel coordinates).

    {
      "ground_quad": [[x, y], [x, y], [x, y], [x, y]],
      "ground_size": [w, h],
      "anchor_status": "assumed",
      "probes": {"name": [x, y], ...},
      "verticals": {"name": {"top": [x, y], "bottom": [x, y]}}
    }
    """
    if path is None:
        return {}
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ConstraintError(f"cannot read spec: {exc}") from None
    if not isinstance(document, dict):
        raise ConstraintError("spec must be a JSON object")
    return document


def mode_measure(args: argparse.Namespace) -> int:
    document = load_constraints(Path(args.constraints).expanduser().resolve())
    spec = load_spec(Path(args.spec).expanduser().resolve() if args.spec else None)

    quad_source = args.ground_quad or spec.get("ground_quad")
    if not quad_source:
        raise ConstraintError("measure mode needs --ground-quad or a spec with ground_quad")
    try:
        quad = [tuple(float(value) for value in (token.split(",") if isinstance(token, str) else token))
                for token in quad_source]
    except (TypeError, ValueError) as exc:
        raise ConstraintError(f"ground quad is malformed: {exc}") from None
    if len(quad) != 4:
        raise ConstraintError("ground quad needs 4 points: x1,y1 x2,y2 x3,y3 x4,y4")

    size_source = args.ground_size or spec.get("ground_size")
    if size_source:
        if isinstance(size_source, str):
            real_w, real_h = [float(value) for value in size_source.split(",")]
        else:
            real_w, real_h = [float(value) for value in size_source]
        anchor = {"kind": "ground_rectangle", "declared_width": real_w, "declared_height": real_h,
                  "status": args.anchor_status or spec.get("anchor_status", "assumed")}
        unit = "anchor_unit"
    else:
        real_w, real_h, unit = 1.0, 1.0, "arbitrary"
        anchor = {"kind": "unit_rectangle", "declared_width": 1.0, "declared_height": 1.0,
                  "status": "arbitrary_unit"}

    focal = document["focal"].get("focal_px")
    principal = np.array(document["principal_point"], dtype=float)
    k = intrinsics(focal, principal) if focal else None

    normal = plane_point = None
    camera_height = reprojection = None
    rvec = tvec = None
    if focal:
        object_corners = np.array([[0.0, 0.0, 0.0], [real_w, 0.0, 0.0],
                                   [real_w, real_h, 0.0], [0.0, real_h, 0.0]], dtype=np.float64)
        image_corners = np.array(quad, dtype=np.float64)
        solved, rvec, tvec = cv2.solvePnP(object_corners, image_corners, k, None, flags=cv2.SOLVEPNP_IPPE)
        if not solved:
            raise ConstraintError("solvePnP failed on the ground quad (degenerate or inconsistent points)")
        rotation_plane, _ = cv2.Rodrigues(rvec)
        normal = rotation_plane[:, 2]
        normal = normal / np.linalg.norm(normal)
        # PnP may return the plane normal pointing either way; the ground normal must
        # point away from the camera's up axis (camera up is +Y in camera coordinates).
        if float(np.dot(normal, np.array([0.0, 1.0, 0.0]))) < 0:
            normal = -normal
        plane_point = tvec.reshape(3)
        camera_height = abs(float(np.dot(normal, plane_point)))
        reprojection = _reprojection_error(object_corners, image_corners, rvec, tvec, k)
    else:
        print("WARN: constraints carry no focal; measuring in-plane only (no 3D, no heights, "
              "no camera height).", file=sys.stderr)

    def ground_3d(pixel: list[float]) -> np.ndarray:
        if k is None or normal is None or plane_point is None:
            raise ConstraintError("camera-space 3D needs focal_px in the constraints")
        ray = np.linalg.solve(k, np.array([pixel[0], pixel[1], 1.0]))
        ray = ray / np.linalg.norm(ray)
        denominator = float(np.dot(normal, ray))
        if abs(denominator) < 1e-9:
            raise ConstraintError(f"pixel {pixel} ray is parallel to the ground plane")
        depth = float(np.dot(normal, plane_point)) / denominator
        if depth <= 0:
            raise ConstraintError(f"pixel {pixel} intersects the ground behind the camera")
        return ray * depth

    homography = _homography_from_rectangle(quad, real_w, real_h)
    if spec.get("probes"):
        probe_items = [{"name": name, "pixel": [float(value) for value in coords]}
                       for name, coords in spec["probes"].items()]
    else:
        probe_items = parse_point_set(args.probe or [])
    measured = []
    for probe in probe_items:
        plane_xy = _rectified_point(probe["pixel"], homography, document)
        world = ground_3d(probe["pixel"]) if k is not None else None
        measured.append({"name": probe["name"], "pixel": probe["pixel"],
                         "plane_xy": [float(plane_xy[0]), float(plane_xy[1])],
                         "camera_xyz": [float(value) for value in world] if world is not None else None,
                         "unit": unit})
    distances = []
    for i in range(len(measured)):
        for j in range(i + 1, len(measured)):
            a = np.array(measured[i]["plane_xy"])
            b = np.array(measured[j]["plane_xy"])
            space = None
            if measured[i]["camera_xyz"] and measured[j]["camera_xyz"]:
                space = float(np.linalg.norm(np.array(measured[i]["camera_xyz"])
                                             - np.array(measured[j]["camera_xyz"])))
            distances.append({"a": measured[i]["name"], "b": measured[j]["name"],
                              "plane_distance": float(np.linalg.norm(a - b)),
                              "space_distance": space,
                              "unit": unit})
    angles = []
    for i in range(len(measured)):
        for j in range(i + 1, len(measured)):
            a = np.array(measured[i]["plane_xy"])
            b = np.array(measured[j]["plane_xy"])
            angles.append({"a": measured[i]["name"], "b": measured[j]["name"],
                           "angle_deg": float(math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))),
                           "basis": "in the rectified ground plane"})

    verticals = []
    vertical_items: list[tuple[str, list[float], list[float]]] = []
    if spec.get("verticals"):
        for name, item in spec["verticals"].items():
            vertical_items.append((name, [float(value) for value in item["top"]],
                                   [float(value) for value in item["bottom"]]))
    else:
        vertical_tokens = args.vertical or []
        if isinstance(vertical_tokens, str):
            vertical_tokens = vertical_tokens.split()
        for token in vertical_tokens:
            name, coords = token.split(":", 1)
            values = [float(value) for value in coords.split(",")]
            if len(values) != 4:
                raise ConstraintError(f"--vertical {name} needs top_x,top_y,bottom_x,bottom_y")
            vertical_items.append((name, values[0:2], values[2:4]))
    if k is None and vertical_items:
        print("WARN: verticals ignored because the constraints carry no focal length.", file=sys.stderr)
        vertical_items = []
    for name, top, bottom in vertical_items:
        base = ground_3d(bottom)
        ray = np.linalg.solve(k, np.array([top[0], top[1], 1.0]))
        ray = ray / np.linalg.norm(ray)
        design = np.stack([ray, -normal], axis=1)
        solution, residuals, rank, _ = np.linalg.lstsq(design, base, rcond=None)
        height = float(solution[1])
        # The plane normal has a two-fold sign ambiguity (which side is "up"); resolve it
        # from the image, where an upright object's top is above its base.
        if top[1] < bottom[1]:
            height = abs(height)
        else:
            height = -abs(height)
        verticals.append({
            "name": name,
            "top_pixel": top,
            "bottom_pixel": bottom,
            "height": height,
            "unit": unit,
            "condition": float(rank),
            "sign_resolved_by": "image_top_above_bottom",
            "note": "height along the ground-plane normal; ill-conditioned when the view direction is parallel to it",
        })

    result = {
        "protocol": "bm-scene-measure/1.0",
        "constraints": args.constraints,
        "anchor": anchor,
        "ground_quad": [[float(v) for v in point] for point in quad],
        "homography_ground_to_image": homography.tolist(),
        "solvepnp": None if not focal else {
            "rvec": rvec.flatten().tolist(), "tvec": tvec.flatten().tolist(),
            "reprojection_rms_px": reprojection,
            "reprojection_check": "RMS over the 4 declared corners only; not an independent check"},
        "ground_plane_camera": None if not focal else {
            "normal": normal.tolist(), "point": plane_point.tolist(),
            "camera_height": camera_height, "unit": unit},
        "probes": measured,
        "distances": distances,
        "angles": angles,
        "verticals": verticals,
        "caveat": "Plane coordinates are exact under the declared rectangle and pinhole model; "
                  "if the declared size is an assumption, every length inherits that scale error. "
                  "Four-point PnP reprojection is a consistency check, not a correctness proof.",
    }
    if args.out:
        Path(args.out).expanduser().write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n",
                                               encoding="utf-8")
        print(f"measure: {args.out}")
    print(f"camera height above ground = {camera_height:.4f} {unit}" if camera_height is not None
          else "camera height above ground = n/a (no focal)")
    for row in distances:
        space = "n/a" if row["space_distance"] is None else f"{row['space_distance']:.4f}"
        print(f"distance {row['a']} -> {row['b']}: plane {row['plane_distance']:.4f} {unit}  "
              f"3D {space} {unit}")
    for row in angles:
        print(f"angle    {row['a']} -> {row['b']}: {row['angle_deg']:+.2f}°")
    for row in verticals:
        print(f"height   {row['name']}: {row['height']:.4f} {unit}")
    if args.report:
        Path(args.report).expanduser().write_text(render_measure_report(result), encoding="utf-8")
        print(f"report: {args.report}")
    return 0


def _reprojection_error(object_corners: np.ndarray, image_corners: np.ndarray,
                        rvec: np.ndarray, tvec: np.ndarray, k: np.ndarray) -> float:
    projected, _ = cv2.projectPoints(object_corners, rvec, tvec, k, None)
    residuals = projected.reshape(-1, 2) - image_corners
    return float(np.sqrt(np.mean(np.sum(residuals ** 2, axis=1))))


def _homography_from_rectangle(quad: list[tuple[float, float]], real_w: float,
                               real_h: float) -> np.ndarray:
    source = np.array([[0.0, 0.0], [real_w, 0.0], [real_w, real_h], [0.0, real_h]], dtype=np.float32)
    target = np.array(quad, dtype=np.float32)
    homography, _ = cv2.findHomography(source, target, 0)
    if homography is None:
        raise ConstraintError("degenerate ground quad; corners are collinear")
    return homography


def _rectified_point(pixel: list[float], homography: np.ndarray,
                     document: dict[str, Any]) -> np.ndarray:
    inverse = np.linalg.inv(homography)
    point = inverse @ np.array([pixel[0], pixel[1], 1.0])
    if abs(point[2]) < 1e-12:
        raise ConstraintError(f"pixel {pixel} maps to infinity in the declared plane")
    return point[:2] / point[2]


def render_measure_report(result: dict[str, Any]) -> str:
    unit_key = result["anchor"].get("kind")
    plane = result.get("ground_plane_camera")
    pnp = result.get("solvepnp")
    lines = ["# 平面量测（scene_constraints measure）", "",
             f"- constraints: `{result['constraints']}`",
             f"- anchor: {result['anchor']}",
             f"- 相机离地高度: {plane['camera_height']:.4f} {plane['unit']}" if plane
             else "- 相机离地高度: n/a（约束里没有可用焦距）",
             f"- PnP 四角重投影 RMS: {pnp['reprojection_rms_px']:.3f} px"
             "（只过四点，属一致性检查，不是正确性证明）" if pnp
             else "- PnP: 未执行（无焦距，仅平面量测）",
             f"- unit key: {unit_key}；声明为 assumed 时所有长度都继承同一尺度误差", "",
             "## 探针点", "", "| name | pixel (x,y) | 平面坐标 |", "|---|---|---|"]
    for probe in result["probes"]:
        lines.append(f"| {probe['name']} | {probe['pixel'][0]:.0f},{probe['pixel'][1]:.0f} | "
                     f"{probe['plane_xy'][0]:.4f}, {probe['plane_xy'][1]:.4f} |")
    lines += ["", "## 距离", "", "| a | b | 平面距离 | 三维距离 | 单位 |", "|---|---|---:|---:|---|"]
    for row in result["distances"]:
        space = "n/a" if row["space_distance"] is None else f"{row['space_distance']:.4f}"
        lines.append(f"| {row['a']} | {row['b']} | {row['plane_distance']:.4f} | "
                     f"{space} | {row['unit']} |")
    lines += ["", "## 平面内角度", "", "| a | b | 角度(°) | 依据 |", "|---|---|---:|---|"]
    for row in result["angles"]:
        lines.append(f"| {row['a']} | {row['b']} | {row['angle_deg']:+.2f} | {row['basis']} |")
    if result.get("verticals"):
        lines += ["", "## 垂直高度（沿地面法线）", "", "| name | 顶部像素 | 底部像素 | 高度 | 单位 |", "|---|---|---|---:|---|"]
        for row in result["verticals"]:
            lines.append(f"| {row['name']} | {row['top_pixel'][0]:.0f},{row['top_pixel'][1]:.0f} | "
                         f"{row['bottom_pixel'][0]:.0f},{row['bottom_pixel'][1]:.0f} | "
                         f"{row['height']:.4f} | {row['unit']} |")
    lines += ["", f"> {result['caveat']}"]
    return "\n".join(lines) + "\n"


def mode_rectify(args: argparse.Namespace) -> int:
    quad = [tuple(float(value) for value in token.split(",")) for token in args.quad]
    if len(quad) != 4:
        raise ConstraintError("--quad needs 4 points: x1,y1 x2,y2 x3,y3 x4,y4")
    real_w, real_h = [float(value) for value in args.size.split(",")]
    homography = _homography_from_rectangle(quad, real_w, real_h)
    probes = parse_point_set(args.probe or [])
    document = {
        "protocol": "bm-scene-rectify/1.0",
        "quad": [[float(v) for v in point] for point in quad],
        "declared_size": [real_w, real_h],
        "homography_plane_to_image": homography.tolist(),
        "probes": [{"name": probe["name"], "pixel": probe["pixel"],
                    "plane_xy": [float(v) for v in _rectified_point(probe["pixel"], homography, {})]}
                   for probe in probes],
    }
    if args.out:
        Path(args.out).expanduser().write_text(json.dumps(document, ensure_ascii=False, indent=1) + "\n",
                                               encoding="utf-8")
        print(f"rectify: {args.out}")
    for probe in document["probes"]:
        print(f"{probe['name']}: plane=({probe['plane_xy'][0]:.4f}, {probe['plane_xy'][1]:.4f})")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="mode", required=True)

    detect = sub.add_parser("detect", help="lines -> vanishing points -> focal/horizon")
    detect.add_argument("--image", required=True)
    detect.add_argument("--roi", help="x,y,w,h to restrict line detection")
    detect.add_argument("--min-length", type=float, default=60.0)
    detect.add_argument("--max-segments", type=int, default=400)
    detect.add_argument("--iterations", type=int, default=1500)
    detect.add_argument("--tolerance", type=float, default=1.5, help="angular inlier tolerance in degrees")
    detect.add_argument("--min-support", type=int, default=10)
    detect.add_argument("--principal-point", help="cx,cy; default image centre")
    detect.add_argument("--focal-px", type=float, help="override focal length in pixels")
    detect.add_argument("--focal-min-ratio", type=float, default=FOCAL_MIN_RATIO,
                        help=f"reject VP focal below this × image width (default {FOCAL_MIN_RATIO})")
    detect.add_argument("--focal-max-ratio", type=float, default=FOCAL_MAX_RATIO,
                        help=f"reject VP focal above this × image width (default {FOCAL_MAX_RATIO}; ≈ HFOV 9.5°)")
    detect.add_argument("--out", help="constraints JSON output")
    detect.add_argument("--report", help="markdown report output")

    measure = sub.add_parser("measure", help="ground-plane distances from a declared rectangle")
    measure.add_argument("--constraints", required=True)
    measure.add_argument("--spec", help="JSON spec: ground_quad/ground_size/probes/verticals "
                                        "(avoids shell quoting of negative coordinates)")
    measure.add_argument("--ground-quad", nargs="+", help="x1,y1 x2,y2 x3,y3 x4,y4 in image pixels")
    measure.add_argument("--ground-size", help="W,H in real units (omit for arbitrary units)")
    measure.add_argument("--anchor-status", default=None, choices=["observed", "assumed", "inferred"])
    measure.add_argument("--probe", nargs="*", help="name=x,y ... points to map into the plane")
    measure.add_argument("--vertical", nargs="*", help="name:top_x,top_y,bottom_x,bottom_y ... heights along the plane normal")
    measure.add_argument("--out", help="measurement JSON output")
    measure.add_argument("--report", help="markdown report output")

    rectify = sub.add_parser("rectify", help="homography for one plane")
    rectify.add_argument("--quad", nargs="+", required=True, help="x1,y1 x2,y2 x3,y3 x4,y4")
    rectify.add_argument("--size", required=True, help="W,H of that rectangle")
    rectify.add_argument("--probe", nargs="*", help="name=x,y ...")
    rectify.add_argument("--out")

    args = parser.parse_args(argv)
    try:
        if args.mode == "detect":
            return mode_detect(args)
        if args.mode == "measure":
            return mode_measure(args)
        if args.mode == "rectify":
            return mode_rectify(args)
        raise ConstraintError(f"unknown mode {args.mode}")
    except ConstraintError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())