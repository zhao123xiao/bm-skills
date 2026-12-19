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

Pass/fail thresholds are supplied by the current project with ``--thresholds``.
Without project thresholds this tool reports measurements and returns an
``unable_to_determine`` verdict. It does not infer an acceptance target.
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
THRESHOLD_KEYS = {
    "region_mean_pct",
    "shadow_to_lit_ratio_pct",
    "black_level_abs",
    "highlight_abs",
    "contrast_stops_abs",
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


def load_thresholds(path: Path | None) -> dict[str, float] | None:
    """Load the current project's thresholds. None means report-only, never pass."""
    if path is None:
        return None
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ProbeError(f"cannot read threshold file: {exc}") from None
    values = document.get("thresholds") if isinstance(document, dict) and "thresholds" in document else document
    if not isinstance(values, dict) or not values:
        raise ProbeError("threshold file must contain a non-empty object of project limits")
    unknown = set(values) - THRESHOLD_KEYS
    if unknown:
        raise ProbeError(f"unknown threshold keys: {sorted(unknown)}")
    normalized = {}
    for name, value in values.items():
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
            raise ProbeError(f"threshold {name} must be a finite non-negative number")
        normalized[name] = float(value)
    return normalized


def compare(source: dict[str, Any], render: dict[str, Any],
            thresholds: dict[str, float] | None = None) -> dict[str, Any]:
    thresholds = dict(thresholds) if thresholds is not None else None
    global_rows = {}
    checks = {}
    unknown = []
    failures = []

    def assess(name: str, metric: float | None, limit_key: str, unit: str) -> str:
        if thresholds is None or limit_key not in thresholds or metric is None:
            unknown.append(name)
            return "unknown"
        limit = thresholds[limit_key]
        if abs(metric) > limit:
            failures.append(f"{name} differs by {metric:+.3f}{unit} (project limit {limit:g}{unit})")
            return "fail"
        return "pass"

    global_limits = {
        "black_level_p1": ("black_level_abs", "/255"),
        "highlight_p99": ("highlight_abs", "/255"),
        "contrast_stops_p10_p90": ("contrast_stops_abs", " stops"),
    }
    for key in ("black_level_p1", "shadow_p10", "median_p50", "highlight_p99", "contrast_stops_p10_p90"):
        reference = source["global"][key]
        value = render["global"][key]
        row = {"source": reference, "render": value, "delta": value - reference,
               "delta_pct": pct_delta(reference, value)}
        if key in global_limits:
            limit_key, unit = global_limits[key]
            row["status"] = assess(key, row["delta"], limit_key, unit)
            checks[key] = row["status"]
        global_rows[key] = row

    region_rows = {}
    for name, source_region in source["regions"].items():
        render_region = render["regions"].get(name)
        if render_region is None:
            region_rows[name] = {"error": "region missing in render", "status": "unknown"}
            checks[f"region:{name}"] = assess(f"region:{name}", None, "region_mean_pct", "%")
            continue
        row = {
            "role": source_region["role"],
            "source_mean": source_region["mean"],
            "render_mean": render_region["mean"],
            "delta": render_region["mean"] - source_region["mean"],
            "delta_pct": pct_delta(source_region["mean"], render_region["mean"]),
        }
        row["status"] = assess(f"region:{name}", row["delta_pct"], "region_mean_pct", "%")
        checks[f"region:{name}"] = row["status"]
        region_rows[name] = row

    ratio = {"source": source.get("shadow_to_lit_ratio"), "render": render.get("shadow_to_lit_ratio")}
    if ratio["source"] is not None and ratio["render"] is not None:
        ratio["delta"] = ratio["render"] - ratio["source"]
        ratio["delta_pct"] = pct_delta(ratio["source"], ratio["render"])
        ratio["status"] = assess("shadow_to_lit_ratio", ratio["delta_pct"],
                                 "shadow_to_lit_ratio_pct", "%")
        checks["shadow_to_lit_ratio"] = ratio["status"]

    verdict = "needs_repair" if failures else "unable_to_determine" if unknown else "pass"
    return {
        "thresholds": thresholds,
        "checks": checks,
        "unjudged_metrics": unknown,
        "global": global_rows,
        "regions": region_rows,
        "shadow_to_lit_ratio": ratio,
        "verdict": verdict,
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
    if comparison.get("thresholds") is not None:
        lines.append("project thresholds: " + json.dumps(comparison["thresholds"], ensure_ascii=False, sort_keys=True))
    if comparison.get("unjudged_metrics"):
        lines.append("unable to determine: " + ", ".join(comparison["unjudged_metrics"]))
    lines.append(f"verdict: {comparison['verdict']}")
    for failure in comparison["failures"]:
        lines.append(f"  FAIL: {failure}")
    return "\n".join(lines)


def batch(args: argparse.Namespace, regions: list[dict[str, Any]],
          thresholds: dict[str, float] | None = None) -> int:
    """Frame-sequence comparison: the unit of lighting acceptance is the whole shot.

    Requires that source and render are already registered frame-by-frame (same
    index, same raster, same camera). This tool does NOT verify registration or that
    the sampled regions cover the same physical surface; it only measures tone.
    """
    source_dir = Path(args.source_dir).expanduser().resolve()
    render_dir = Path(args.render_dir).expanduser().resolve()
    for directory in (source_dir, render_dir):
        if not directory.is_dir():
            raise ProbeError(f"not a directory: {directory}")
    if args.end is None:
        raise ProbeError("batch mode needs --end")
    if args.step < 1:
        raise ProbeError("--step must be >= 1")

    rows = []
    missing = []
    for index in range(args.start, args.end + 1, args.step):
        try:
            source_name = args.source_template % index
        except (TypeError, ValueError) as exc:
            raise ProbeError(f"bad --source-template: {exc}") from None
        try:
            render_name = args.render_template % (index + args.render_offset)
        except (TypeError, ValueError) as exc:
            raise ProbeError(f"bad --render-template: {exc}") from None
        source_path = source_dir / source_name
        render_path = render_dir / render_name
        if not source_path.is_file() or not render_path.is_file():
            missing.append({"index": index, "source": source_path.is_file(), "render": render_path.is_file()})
            continue
        source = measure(source_path, regions)
        render = measure(render_path, regions)
        if (source["width"], source["height"]) != (render["width"], render["height"]):
            raise ProbeError(f"raster mismatch at frame {index}: {source['width']}x{source['height']} vs "
                             f"{render['width']}x{render['height']}")
        comparison = compare(source, render, thresholds)
        rows.append({"index": index, "source": source, "render": render, "comparison": comparison})

    if not rows:
        raise ProbeError("no frame pair found; check templates, offset and range")

    metrics = ("black_level_p1", "shadow_p10", "median_p50", "highlight_p99", "contrast_stops_p10_p90")
    aggregate_metrics = {}
    for key in metrics:
        source_mean = float(np.mean([row["source"]["global"][key] for row in rows]))
        render_mean = float(np.mean([row["render"]["global"][key] for row in rows]))
        aggregate_metrics[key] = {
            "source_mean": source_mean,
            "render_mean": render_mean,
            "delta": render_mean - source_mean,
            "delta_pct": pct_delta(source_mean, render_mean),
            "mae": float(np.mean([abs(row["comparison"]["global"][key]["delta"]) for row in rows])),
        }
    failing = [row["index"] for row in rows if row["comparison"]["verdict"] == "needs_repair"]
    undetermined = [row["index"] for row in rows if row["comparison"]["verdict"] == "unable_to_determine"]
    verdict = "needs_repair" if failing else "unable_to_determine" if undetermined or missing else "pass"
    aggregate = {
        "frames_compared": len(rows),
        "frames_missing": missing,
        "failing_frames": failing,
        "undetermined_frames": undetermined,
        "metrics": aggregate_metrics,
        "verdict": verdict,
        "note": "measurements only where project thresholds are absent; registration, camera and receiving-surface identity are NOT verified here",
    }
    document = {"mode": "batch", "thresholds": thresholds, "aggregate": aggregate,
                "frames": [{"index": row["index"], "comparison": row["comparison"]} for row in rows]}

    if args.csv:
        with Path(args.csv).expanduser().open("w", encoding="utf-8", newline="") as stream:
            stream.write("frame,metric,source,render,delta,delta_pct\n")
            for row in rows:
                for key in metrics:
                    value = row["comparison"]["global"][key]
                    stream.write(f"{row['index']},{key},{value['source']:.4f},{value['render']:.4f},"
                                 f"{value['delta']:.4f},{'' if value['delta_pct'] is None else round(value['delta_pct'], 3)}\n")
    if args.report:
        lines = ["# 整镜灯光对比（frame-sequence）", "",
                 f"- frames compared: {len(rows)}  missing: {len(missing)}",
                 f"- range: {args.start}..{args.end} step {args.step}",
                 "- 比对的是**分布**；机位/几何/接收面是否对齐不由本工具保证。", "",
                 "| 指标 | 原片均值 | 渲染均值 | 误差% | 逐帧绝对误差均值 |", "|---|---:|---:|---:|---:|"]
        for key in metrics:
            value = aggregate_metrics[key]
            pct = "" if value["delta_pct"] is None else f"{value['delta_pct']:+.1f}"
            lines.append(f"| {key} | {value['source_mean']:.2f} | {value['render_mean']:.2f} | {pct} | {value['mae']:.2f} |")
        lines += ["", f"- failing frames: {len(failing)}" + (f" (first: {failing[:8]})" if failing else ""),
                  f"- undetermined frames: {len(undetermined)}",
                  f"- verdict: **{aggregate['verdict']}**"]
        Path(args.report).expanduser().write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"frames compared: {len(rows)}  missing: {len(missing)}")
    print("metric                    source      render      delta%      MAE")
    for key in metrics:
        value = aggregate_metrics[key]
        pct = "" if value["delta_pct"] is None else f"{value['delta_pct']:+.1f}"
        print(f"{key:<24} {value['source_mean']:9.2f} {value['render_mean']:10.2f} {pct:>9} {value['mae']:9.2f}")
    print(f"failing frames: {len(failing)}  undetermined frames: {len(undetermined)}  verdict: {aggregate['verdict']}")
    if missing:
        print(f"WARN: {len(missing)} frame(s) missing; first: {missing[0]}")
    if args.out:
        Path(args.out).expanduser().write_text(json.dumps(document, ensure_ascii=False, indent=1) + "\n",
                                               encoding="utf-8")
        print(f"report: {args.out}")
    return 0 if aggregate["verdict"] == "pass" else 1 if aggregate["verdict"] == "needs_repair" else 3


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--image", help="single image to measure")
    parser.add_argument("--source", help="source frame for compare mode")
    parser.add_argument("--render", help="whitebox render frame for compare mode")
    parser.add_argument("--samples", help="region JSON: {regions:[{name,rect,role}]}")
    parser.add_argument("--thresholds", help="current project threshold JSON; without it, comparison is measurement-only")
    parser.add_argument("--out", help="write JSON report here")
    parser.add_argument("--plan-out", help="with compare: write first-order lighting plan here")
    batch_group = parser.add_argument_group("batch (whole-shot) mode")
    batch_group.add_argument("--source-dir", help="directory of source frames")
    batch_group.add_argument("--render-dir", help="directory of whitebox render frames")
    batch_group.add_argument("--start", type=int, default=0, help="first source_frame_index (default 0)")
    batch_group.add_argument("--end", type=int, help="last source_frame_index (inclusive)")
    batch_group.add_argument("--step", type=int, default=1)
    batch_group.add_argument("--source-template", default="f%06d.jpg", help="printf template for source file names")
    batch_group.add_argument("--render-template", default="%04d.png", help="printf template for render file names")
    batch_group.add_argument("--render-offset", type=int, default=1,
                             help="added to the source index to build the render frame number (default 1)")
    batch_group.add_argument("--csv", help="per-frame metric CSV")
    batch_group.add_argument("--report", help="markdown summary")
    args = parser.parse_args(argv)
    try:
        regions = load_regions(Path(args.samples).expanduser().resolve() if args.samples else None)
        thresholds = load_thresholds(Path(args.thresholds).expanduser().resolve() if args.thresholds else None)
        if args.source_dir or args.render_dir:
            if not (args.source_dir and args.render_dir):
                raise ProbeError("batch mode needs both --source-dir and --render-dir")
            return batch(args, regions, thresholds)
        if args.image:
            document = {"mode": "single", "measurement": measure(Path(args.image).expanduser().resolve(), regions)}
            print(format_single(document["measurement"]))
        elif args.source and args.render:
            source = measure(Path(args.source).expanduser().resolve(), regions)
            render = measure(Path(args.render).expanduser().resolve(), regions)
            if (source["width"], source["height"]) != (render["width"], render["height"]):
                raise ProbeError(f"raster mismatch: source {source['width']}x{source['height']} vs "
                                 f"render {render['width']}x{render['height']}; compare at the same size")
            comparison = compare(source, render, thresholds)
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
        verdict = document.get("comparison", {}).get("verdict", "pass")
        return 0 if verdict == "pass" else 1 if verdict == "needs_repair" else 3
    except ProbeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())