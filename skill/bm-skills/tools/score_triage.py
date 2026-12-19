#!/usr/bin/env python3
"""Build a bounded low-score review queue from an encoded-frame score table.

This tool is a production-triage aid. It does not decide visual quality, run a
detector, or promote a candidate. The project provides a mean-review trigger
and a low-frame diagnostic threshold. Mean scores never replace low-run review.
A baseline table is optional, but when provided every newly low frame is queued.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import re
from pathlib import Path

SHA256 = re.compile(r"^[0-9a-f]{64}$")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def read_scores(path: Path, column: str, extra_columns: tuple[str, ...] = ()) -> list[dict]:
    with path.open(newline="", encoding="utf-8-sig") as stream:
        rows = list(csv.DictReader(stream))
    if not rows or not rows[0] or any(name not in rows[0] for name in (column, *extra_columns)):
        raise ValueError("required score column missing")
    result = []
    for ordinal, row in enumerate(rows):
        raw_index = row.get("i", row.get("source_index0", str(ordinal)))
        try:
            index = int(raw_index)
            score = float(row[column])
        except (TypeError, ValueError):
            raise ValueError(f"invalid frame or score at CSV row {ordinal + 2}") from None
        if index != ordinal or not math.isfinite(score):
            raise ValueError(f"frame indices must be contiguous and scores finite at row {ordinal + 2}")
        pts = row.get("pts")
        time_base = row.get("time_base")
        if pts not in (None, ""):
            try:
                pts = int(pts)
            except (TypeError, ValueError):
                raise ValueError(f"invalid PTS at CSV row {ordinal + 2}") from None
        output = {"source_index0": index, "score": score, "shot_id": row.get("shot", row.get("shot_id")),
                  "pts": pts, "time_base": time_base}
        for name in extra_columns:
            raw = row.get(name, "")
            if raw == "":
                output[name] = None
            else:
                try:
                    value = float(raw)
                except (TypeError, ValueError):
                    raise ValueError(f"invalid score column {name} at CSV row {ordinal + 2}") from None
                if not math.isfinite(value):
                    raise ValueError(f"non-finite score column {name} at CSV row {ordinal + 2}")
                output[name] = value
        output["overlay_mask_sha256"] = row.get("overlay_mask_sha256") or None
        result.append(output)
    return result


def segments(rows: list[dict], threshold: float) -> list[dict]:
    found = []
    i = 0
    while i < len(rows):
        if rows[i]["score"] >= threshold:
            i += 1
            continue
        start = i
        shot = rows[start].get("shot_id")
        while i + 1 < len(rows) and rows[i + 1]["score"] < threshold and rows[i + 1].get("shot_id") == shot:
            i += 1
        values = rows[start : i + 1]
        worst = min(values, key=lambda row: (row["score"], row["source_index0"]))
        found.append({
            "start": start,
            "end": i,
            "length": len(values),
            "mean": sum(row["score"] for row in values) / len(values),
            "minimum": worst["score"],
            "worst_frame": worst["source_index0"],
            "shot_id": rows[start].get("shot_id"),
        })
        i += 1
    return found


def review_frames(rows: list[dict], runs: list[dict], low_threshold: float, baseline: list[dict] | None,
                  full_frame_column: str | None = None, overlay_score_column: str | None = None) -> list[dict]:
    selected: dict[int, dict] = {}

    def add(index: int, reason: str, segment: dict | None = None) -> None:
        if not 0 <= index < len(rows):
            return
        selected.setdefault(index, {"source_index0": index, "reasons": [], "shot_id": rows[index].get("shot_id"),
                                    "scene_score": rows[index]["score"],
                                    "full_frame_score": rows[index].get(full_frame_column) if full_frame_column else None,
                                    "overlay_score": rows[index].get(overlay_score_column) if overlay_score_column else None,
                                    "overlay_mask_sha256": rows[index].get("overlay_mask_sha256")})
        if reason not in selected[index]["reasons"]:
            selected[index]["reasons"].append(reason)
        if segment is not None:
            selected[index]["segment"] = {k: segment[k] for k in ("start", "end", "length", "minimum", "mean")}

    for segment in runs:
        start, end = segment["start"], segment["end"]
        worst = segment["worst_frame"]
        for index, reason in ((start, "segment_start"), (end, "segment_end"), (worst, "segment_minimum")):
            add(index, reason, segment)
        for index in (start - 1, start + 1, end - 1, end + 1, worst - 1, worst + 1):
            if index < start or index > end:
                add(index, "segment_neighbor", segment)

    if baseline is not None:
        for row, old in zip(rows, baseline):
            if row["score"] < low_threshold <= old["score"]:
                add(row["source_index0"], "new_low_vs_baseline")

    if rows:
        minimum = min(rows, key=lambda row: (row["score"], row["source_index0"]))
        add(minimum["source_index0"], "global_minimum")

    # One normal control per shot prevents a queue made only of failures.
    by_shot: dict[str, list[dict]] = {}
    for row in rows:
        if row.get("shot_id"):
            by_shot.setdefault(row["shot_id"], []).append(row)
    for shot, shot_rows in by_shot.items():
        normal = [row for row in shot_rows if row["score"] >= low_threshold and row["source_index0"] not in selected]
        if normal:
            add(normal[len(normal) // 2]["source_index0"], "shot_control")
    return [selected[index] for index in sorted(selected)]


def build(args: argparse.Namespace) -> dict:
    if not 0 <= args.low_threshold <= 1 or not 0 <= args.mean_gate <= 1:
        raise ValueError("thresholds must be between 0 and 1")
    for name, value in (("source_sha256", getattr(args, "source_sha256", None)),
                        ("candidate_sha256", getattr(args, "candidate_sha256", None))):
        if value is not None and not SHA256.fullmatch(value):
            raise ValueError(f"{name} must be SHA-256")
    scores = Path(args.scores).resolve()
    auxiliary_columns = tuple(x for x in (getattr(args, "full_frame_score_column", None), getattr(args, "overlay_score_column", None)) if x)
    rows = read_scores(scores, args.score_column, auxiliary_columns)
    overlay_receipt = None
    overlay_receipt_sha = None
    if getattr(args, "overlay_scope_receipt", None):
        receipt_path = Path(args.overlay_scope_receipt).resolve()
        overlay_receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        overlay_receipt_sha = sha256(receipt_path)
        if overlay_receipt.get("protocol") != "bm-overlay-score-scope/1" or overlay_receipt.get("approval_status") != "human_confirmed":
            raise ValueError("overlay score masks require an explicitly human-confirmed scope receipt")
        if overlay_receipt.get("frame_count") != len(rows) or not overlay_receipt.get("source_video_sha256") or not overlay_receipt.get("candidate_video_sha256"):
            raise ValueError("overlay scope must bind source, candidate and frame count")
        masks = overlay_receipt.get("overlays", [])
        project_exception = overlay_receipt.get("project_exception") is True
        if project_exception:
            if not isinstance(overlay_receipt.get("exception_reason"), str) or not overlay_receipt["exception_reason"].strip() or not isinstance(overlay_receipt.get("authorized_by"), str) or not overlay_receipt["authorized_by"].strip():
                raise ValueError("overlay exception requires authorization and reason")
        elif not isinstance(masks, list) or not masks:
            raise ValueError("default overlay exclusion requires approved per-frame masks")
        mask_map = {}
        for item in masks:
            if not isinstance(item, dict) or item.get("decision") != "exclude_from_3d_scene_score" or not item.get("reviewer") or not item.get("reason"):
                raise ValueError("each excluded overlay requires reviewer, reason and explicit decision")
            if item.get("applicability") != "current_project" or item.get("overlay_type") not in {"subtitle", "ui", "sticker", "screen_effect", "other_confirmed_2d"}:
                raise ValueError("overlay scope must explicitly identify a confirmed 2D overlay in the current project")
            i, digest = item.get("source_index0"), item.get("mask_sha256")
            if type(i) is not int or not 0 <= i < len(rows) or not isinstance(digest, str) or not SHA256.fullmatch(digest) or i in mask_map:
                raise ValueError("invalid or duplicate overlay-mask frame")
            mask_map[i] = digest
        for row in rows:
            expected_mask = mask_map.get(row["source_index0"])
            if row["overlay_mask_sha256"] != expected_mask:
                raise ValueError("score table overlay mask does not match scope receipt")
    elif any(row["overlay_mask_sha256"] for row in rows):
        raise ValueError("overlay masks in score table require their human-confirmed scope receipt")
    if getattr(args, "overlay_score_column", None) and not overlay_receipt:
        raise ValueError("overlay score requires the project overlay scope receipt")
    if overlay_receipt and (not getattr(args, "full_frame_score_column", None) or not getattr(args, "overlay_score_column", None)):
        raise ValueError("overlay-aware scoring requires full-frame, scene and overlay score columns")
    if overlay_receipt:
        if not getattr(args, "full_frame_score_column", None) or not getattr(args, "overlay_score_column", None):
            raise ValueError("overlay scoring requires scene, full_frame and overlay score columns")
        if not getattr(args, "source_sha256", None) or not getattr(args, "candidate_sha256", None):
            raise ValueError("overlay scoring must bind current source and candidate video SHA-256")
        if overlay_receipt.get("source_video_sha256") != getattr(args, "source_sha256", None) or overlay_receipt.get("candidate_video_sha256") != getattr(args, "candidate_sha256", None):
            raise ValueError("overlay scope belongs to a different source or candidate")
        if overlay_receipt.get("project_exception") is not True and not overlay_receipt.get("overlays"):
            raise ValueError("default overlay exclusion requires confirmed overlay masks")
        if overlay_receipt.get("project_exception") is True and not str(overlay_receipt.get("exception_reason", "")).strip():
            raise ValueError("project exception requires an explicit reason")
    baseline_rows = read_scores(Path(args.baseline).resolve(), args.baseline_column) if args.baseline else None
    if baseline_rows is not None and len(baseline_rows) != len(rows):
        raise ValueError("baseline frame count differs")
    if baseline_rows is not None:
        for index, (current, baseline) in enumerate(zip(rows, baseline_rows)):
            for field in ("shot_id", "pts", "time_base"):
                if current[field] is not None and baseline[field] is not None and current[field] != baseline[field]:
                    raise ValueError(f"baseline {field} differs at source_frame_index0={index}")
    runs = segments(rows, args.low_threshold)
    queue = review_frames(rows, runs, args.low_threshold, baseline_rows,
                          getattr(args, "full_frame_score_column", None), getattr(args, "overlay_score_column", None))
    mean = sum(row["score"] for row in rows) / len(rows)
    result = {
        "protocol": "bm-score-triage/1",
        "mode": "review_trigger_only",
        "scores_sha256": sha256(scores),
        "baseline_sha256": sha256(Path(args.baseline).resolve()) if args.baseline else None,
        "score_column": args.score_column,
        "baseline_column": args.baseline_column if args.baseline else None,
        "score_scope": "human_confirmed_overlay_excluded_scene" if overlay_receipt else "full_frame",
        "overlay_scope_receipt_sha256": overlay_receipt_sha,
        "overlay_scope_exception": bool(overlay_receipt and overlay_receipt.get("project_exception") is True),
        "source_video_sha256": getattr(args, "source_sha256", None) if overlay_receipt else None,
        "candidate_video_sha256": getattr(args, "candidate_sha256", None) if overlay_receipt else None,
        "frame_count": len(rows),
        "mean": mean,
        "median": (lambda values: (values[(len(values)-1)//2] + values[len(values)//2]) / 2)(sorted(row["score"] for row in rows)),
        "minimum": min(row["score"] for row in rows),
        "full_frame_mean": (sum(row[getattr(args, "full_frame_score_column")] for row in rows) / len(rows)) if getattr(args, "full_frame_score_column", None) else None,
        "overlay_score_mean": (sum(row[getattr(args, "overlay_score_column")] for row in rows if row[getattr(args, "overlay_score_column")] is not None) /
                               max(1, sum(row[getattr(args, "overlay_score_column")] is not None for row in rows))) if getattr(args, "overlay_score_column", None) else None,
        "overlay_score_count": sum(row[getattr(args, "overlay_score_column")] is not None for row in rows) if getattr(args, "overlay_score_column", None) else 0,
        "low_threshold": args.low_threshold,
        "mean_review_trigger": args.mean_gate,
        "mean_triggered": mean < args.mean_gate,
        "review_trigger": mean < args.mean_gate or bool(runs) or bool(baseline_rows and any(row["score"] < args.low_threshold <= old["score"] for row, old in zip(rows, baseline_rows))),
        "low_frame_count": sum(row["score"] < args.low_threshold for row in rows),
        "segments": runs,
        "review_queue": queue,
        "review_queue_count": len(queue),
        "claims": {
            "visual_pass": False,
            "q0_pass": False,
            "q1_pass": False,
            "low_frames_are_review_triggers": True,
            "full_frame_review_required": True,
        },
    }
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scores", type=Path, required=True)
    parser.add_argument("--score-column", "--scene-score-column", dest="score_column", required=True,
                        help="full-frame score or score from applying a human-confirmed scene-scope mask to both source and candidate")
    parser.add_argument("--full-frame-score-column", help="optional independent full-frame score column")
    parser.add_argument("--overlay-score-column", help="optional independently scored overlay-region column")
    parser.add_argument("--overlay-scope-receipt", type=Path,
                        help="human-confirmed paired-mask scope; required for split overlay/scene scoring")
    parser.add_argument("--source-sha256")
    parser.add_argument("--candidate-sha256")
    parser.add_argument("--low-threshold", type=float, required=True)
    parser.add_argument("--mean-gate", type=float, required=True)
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--baseline-column", default="frozen")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        result = build(args)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({k: result[k] for k in ("frame_count", "mean", "mean_review_trigger", "mean_triggered", "low_frame_count", "review_queue_count")}, ensure_ascii=False))
        return 0
    except (OSError, ValueError) as exc:
        print(f"FAIL {exc}")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
