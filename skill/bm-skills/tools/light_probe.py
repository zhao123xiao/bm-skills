#!/usr/bin/env python3
"""Measure a frame's lighting signature and compare a whitebox render against the source.

The point of this tool is that "灯光和原片完全不一致" becomes numbers: black level,
lit/shadow ratio, contrast range, and per-region luminance deltas. It does not guess
a lamp position from the picture; it measures what a renderer can be held to.

Modes
-----
single   measure one image (global signature + optional named regions)
compare  measure source and render, report per-region deltas and a verdict
plan     with compare, additionally propose first-order render adjustments

Sample file (JSON) for named regions, coordinates in native pixels::

    {"regions": [
      {"name": "left_wall_lit",   "rect": [300, 700, 1200, 800], "role": "lit"},
      {"name": "right_brick_dark","rect": [3600, 760, 1400, 420], "role": "shadow"},
      {"name": "lamp_pool",       "rect": [1200, 120, 600, 200],  "role": "highlight"}
    ]}

Roles: ``lit``, ``shadow``, ``mid``, ``highlight``, ``black``. One ``lit`` and one
``shadow`` region are enough to compute ``shadow_to_lit_ratio``.

Project thresholds (documented in ``references/lighting-calibration.md``):
region mean luminance |delta| <= 10%, shadow/lit ratio |delta| <= 15% relative,
black level |delta| <= 6/255, highlight |delta| <= 8/255. These are project targets,
not a physical measurement of the original lighting rig.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

ROLES = ("lit", "shadow", "mid", "highlight", "black")
THRESHOLDS = {
    "region_mean_pct": 10.0,
    "shadow_to_lit_ratio_pct": 15.0,
    "black_level_abs": 6.0,
    "highlight_abs": 8.0,
    "contrast_stops_abs": 0.5,
}


class ProbeError(Exception):
    pass


def luma(image: Image.Image) -> np.ndarray:
    array = np.asarray(image.convert("RGB"), dtype=np.float32) / 255.0
    # Rec.709 luma on gamma-encoded values; adequate for relative comparisons.
    return (0.2126 * array[:, :, 0] + 0.7152 * array[:, :, 1] + 0.0722 * array[:, :, 2]) * 255.0


def load(path: Path) -> tuple[np.ndarray, int, int]:
    try:
        with Image.open(path) as image:
            data = luma(image)
            return data, image.size[0], image.size[1]
    except (OSError, ValueError) as exc:
        raise ProbeError(f"cannot read image {path}: {exc}") from None


def load_regions(path: Path | None) -> list[dict[str, Any]]:
    if path is None:
        return []
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ProbeError(f"cannot read samples file: {exc}") from None
    regions = document.get("regions") if isinstance(document, dict) else document
    if not isinstance(regions, list) or not regions:
        raise ProbeError("samples file must contain a non-empty regions array")
    normalized = []
    for position, region in enumerate(regions):
        if not isinstance(region, dict):
            raise ProbeError(f"region {position} must be an object")
        name = region.get("name")
        rect = region.get("rect")
        role = region.get("role", "mid")
        if not isinstance(name, str) or not name:
            raise ProbeError(f"region {position} needs a non-empty name")
        if not isinstance(rect, list) or len(rect) != 4 or not all(isinstance(v, (int, float)) for v in rect):
            raise ProbeError(f"region {name} needs rect=[x,y,w,h]")
        if role not in ROLES:
            raise ProbeError(f"region {name} has unknown role {role!r}; expected one of {ROLES}")
        normalized.append({"name": name, "rect": [int(v) for v in rect], "role": role})
    return normalized


def region_stats(data: np.ndarray, rect: list[int]) -> dict[str, Any]:
    height, width = data.shape
    x, y, w, h = rect
    if w <= 0 or h <= 0:
        raise ProbeError(f"rect {rect} must have positive size")
    if x < 0 or y < 0 or x + w > width or y + h > height:
        raise ProbeError(f"rect {rect} exceeds image {width}x{height}")
    patch = data[y:y + h, x:x + w]
    return {
        "mean": float(patch.mean()),
        "median": float(np.median(patch)),
        "p10": float(np.percentile(patch, 10)),
        "p90": float(np.percentile(patch, 90)),
        "std": float(patch.std()),
    }


def global_stats(data: np.ndarray) -> dict[str, Any]:
    percentiles = {p: float(np.percentile(data, p)) for p in (1, 5, 10, 25, 50, 75, 90, 95, 99)}
    return {
        "percentiles": percentiles,
        "black_level_p1": percentiles[1],
        "shadow_p10": percentiles[10],
        "median_p50": percentiles[50],
        "highlight_p99": percentiles[99],
        "contrast_stops_p10_p90": math.log2((percentiles[90] + 1.0) / (percentiles[10] + 1.0)),
        "shadow_to_lit_p10_p90": (percentiles[10] + 1.0) / (percentiles[90] + 1.0),
        "clipped_black_pct": float((data <= 2).mean() * 100.0),
        "clipped_white_pct": float((data >= 253).mean() * 100.0),
    }


def measure(path: Path, regions: list[dict[str, Any]]) -> dict[str, Any]:
    data, width, height = load(path)
    document = {
        "path": str(path),
        "width": width,
        "height": height,
        "global": global_stats(data),
        "regions": {},
    }
    for region in regions:
        document["regions"][region["name"]] = {"role": region["role"], "rect": region["rect"],
                                               **region_stats(data, region["rect"])}
    lit = [value["mean"] for value in document["regions"].values() if value["role"] == "lit"]
    shadow = [value["mean"] for value in document["regions"].values() if value["role"] == "shadow"]
    if lit and shadow:
        document["shadow_to_lit_ratio"] = float(np.mean(shadow) / max(np.mean(lit), 1e-6))
    return document


def pct_delta(reference: float, value: float) -> float | None:
    if abs(reference) < 1e-6:
        return None
    return (value - reference) / reference * 100.0


def compare(source: dict[str, Any], render: dict[str, Any]) -> dict[str, Any]:
    global_rows = {}
    for key in ("black_level_p1", "shadow_p10", "median_p50", "highlight_p99", "contrast_stops_p10_p90"):
        reference = source["global"][key]
        value = render["global"][key]
        global_rows[key] = {
            "source": reference,
            "render": value,
            "delta": value - reference,
            "delta_pct": pct_delta(reference, value),
        }
    region_rows = {}
    for name, source_region in source["regions"].items():
        render_region = render["regions"].get(name)
        if render_region is None:
            region_rows[name] = {"error": "region missing in render"}
            continue
        region_rows[name] = {
            "role": source_region["role"],
            "source_mean": source_region["mean"],
            "render_mean": render_region["mean"],
            "delta": render_region["mean"] - source_region["mean"],
            "delta_pct": pct_delta(source_region["mean"], render_region["mean"]),
        }
    ratio = {
        "source": source.get("shadow_to_lit_ratio"),
        "render": render.get("shadow_to_lit_ratio"),
    }
    if ratio["source"] is not None and ratio["render"] is not None:
        ratio["delta"] = ratio["render"] - ratio["source"]
        ratio["delta_pct"] = pct_delta(ratio["source"], ratio["render"])

    failures = []
    if abs(global_rows["black_level_p1"]["delta"]) > THRESHOLDS["black_level_abs"]:
        failures.append(f"black level differs by {global_rows['black_level_p1']['delta']:+.1f}/255 "
                        f"(limit {THRESHOLDS['black_level_abs']})")
    if abs(global_rows["highlight_p99"]["delta"]) > THRESHOLDS["highlight_abs"]:
        failures.append(f"highlight differs by {global_rows['highlight_p99']['delta']:+.1f}/255 "
                        f"(limit {THRESHOLDS['highlight_abs']})")
    if abs(global_rows["contrast_stops_p10_p90"]["delta"]) > THRESHOLDS["contrast_stops_abs"]:
        failures.append(f"contrast differs by {global_rows['contrast_stops_p10_p90']['delta']:+.2f} stops "
                        f"(limit {THRESHOLDS['contrast_stops_abs']})")
    if ratio.get("delta_pct") is not None and abs(ratio["delta_pct"]) > THRESHOLDS["shadow_to_lit_ratio_pct"]:
        failures.append(f"shadow/lit ratio differs by {ratio['delta_pct']:+.1f}% "
                        f"(limit {THRESHOLDS['shadow_to_lit_ratio_pct']}%)")
    for name, row in region_rows.items():
        if row.get("delta_pct") is not None and abs(row["delta_pct"]) > THRESHOLDS["region_mean_pct"]:
            failures.append(f"region {name} differs by {row['delta_pct']:+.1f}% "
                            f"(limit {THRESHOLDS['region_mean_pct']}%)")
    return {
        "thresholds": THRESHOLDS,
        "global": global_rows,
        "regions": region_rows,
        "shadow_to_lit_ratio": ratio,
        "verdict": "pass" if not failures else "needs_repair",
        "failures": failures,
    }


def plan(source: dict[str, Any], render: dict[str, Any], comparison: dict[str, Any]) -> dict[str, Any]:
    """First-order render adjustments. Always iterate with a real render."""
    source_median = max(source["global"]["median_p50"], 1e-6)
    render_median = max(render["global"]["median_p50"], 1e-6)
    exposure_ev = math.log2(source_median / render_median)
    ratio_source = source.get("shadow_to_lit_ratio")
    ratio_render = render.get("shadow_to_lit_ratio")
    fill_scale = None
    if ratio_source and ratio_render:
        fill_scale = min(max(ratio_render / ratio_source, 0.02), 50.0)
    return {
        "stage": "first_order_estimate",
        "targets": {
            "black_level_p1": source["global"]["black_level_p1"],
            "median_p50": source["global"]["median_p50"],
            "highlight_p99": source["global"]["highlight_p99"],
            "contrast_stops_p10_p90": source["global"]["contrast_stops_p10_p90"],
            "shadow_to_lit_ratio": ratio_source,
        },
        "current": {
            "black_level_p1": render["global"]["black_level_p1"],
            "median_p50": render["global"]["median_p50"],
            "highlight_p99": render["global"]["highlight_p99"],
            "contrast_stops_p10_p90": render["global"]["contrast_stops_p10_p90"],
            "shadow_to_lit_ratio": ratio_render,
        },
        "suggested": {
            "view_settings.exposure_ev_delta": round(exposure_ev, 3),
            "fill_and_bounce_energy_scale": None if fill_scale is None else round(fill_scale, 4),
            "world_strength_scale": None if fill_scale is None else round(fill_scale, 4),
            "note": "exposure first, then fill/bounce and world; re-render 1 frame before scaling to the shot",
        },
        "failures_before": comparison["failures"],
    }


def format_single(document: dict[str, Any]) -> str:
    glob = document["global"]
    lines = [
        f"image: {document['path']} ({document['width']}x{document['height']})",
        f"  black p1={glob['black_level_p1']:.1f}  p10={glob['shadow_p10']:.1f}  "
        f"median={glob['median_p50']:.1f}  p90={glob['percentiles'][90]:.1f}  p99={glob['highlight_p99']:.1f}",
        f"  contrast={glob['contrast_stops_p10_p90']:.2f} stops  shadow/lit(p10/p90)={glob['shadow_to_lit_p10_p90']:.3f}",
    ]
    for name, region in document["regions"].items():
        lines.append(f"  region {name:<22} role={region['role']:<9} mean={region['mean']:6.1f} "
                     f"p10={region['p10']:5.1f} p90={region['p90']:5.1f} std={region['std']:5.1f}")
    if "shadow_to_lit_ratio" in document:
        lines.append(f"  shadow/lit ratio (named regions) = {document['shadow_to_lit_ratio']:.3f}")
    return "\n".join(lines)


def format_compare(comparison: dict[str, Any]) -> str:
    lines = ["metric                    source      render      delta     delta%"]
    for key, row in comparison["global"].items():
        delta_pct = "" if row["delta_pct"] is None else f"{row['delta_pct']:+.1f}"
        lines.append(f"{key:<24} {row['source']:9.3f} {row['render']:10.3f} {row['delta']:+9.3f} {delta_pct:>9}")
    for name, row in comparison["regions"].items():
        if "error" in row:
            lines.append(f"{name:<24} {row['error']}")
            continue
        delta_pct = "" if row["delta_pct"] is None else f"{row['delta_pct']:+.1f}"
        lines.append(f"{name:<24} {row['source_mean']:9.1f} {row['render_mean']:10.1f} {row['delta']:+9.1f} {delta_pct:>9}")
    ratio = comparison["shadow_to_lit_ratio"]
    if ratio.get("delta_pct") is not None:
        lines.append(f"{'shadow/lit ratio':<24} {ratio['source']:9.3f} {ratio['render']:10.3f} "
                     f"{ratio['delta']:+9.3f} {ratio['delta_pct']:+9.1f}")
    lines.append(f"verdict: {comparison['verdict']}")
    for failure in comparison["failures"]:
        lines.append(f"  FAIL: {failure}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--image", help="single image to measure")
    parser.add_argument("--source", help="source frame for compare mode")
    parser.add_argument("--render", help="whitebox render frame for compare mode")
    parser.add_argument("--samples", help="region JSON: {regions:[{name,rect,role}]}")
    parser.add_argument("--out", help="write JSON report here")
    parser.add_argument("--plan-out", help="with compare: write first-order lighting plan here")
    args = parser.parse_args(argv)
    try:
        regions = load_regions(Path(args.samples).expanduser().resolve() if args.samples else None)
        if args.image:
            document = {"mode": "single", "measurement": measure(Path(args.image).expanduser().resolve(), regions)}
            print(format_single(document["measurement"]))
        elif args.source and args.render:
            source = measure(Path(args.source).expanduser().resolve(), regions)
            render = measure(Path(args.render).expanduser().resolve(), regions)
            if (source["width"], source["height"]) != (render["width"], render["height"]):
                raise ProbeError(f"raster mismatch: source {source['width']}x{source['height']} vs "
                                 f"render {render['width']}x{render['height']}; compare at the same size")
            comparison = compare(source, render)
            document = {"mode": "compare", "source": source, "render": render, "comparison": comparison}
            print(format_compare(comparison))
            if args.plan_out:
                lighting_plan = plan(source, render, comparison)
                Path(args.plan_out).expanduser().write_text(
                    json.dumps(lighting_plan, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
                print(f"plan: {args.plan_out}")
        else:
            raise ProbeError("pass --image, or both --source and --render")
        if args.out:
            Path(args.out).expanduser().write_text(
                json.dumps(document, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
            print(f"report: {args.out}")
        return 0 if document.get("comparison", {}).get("verdict", "pass") == "pass" else 1
    except ProbeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())