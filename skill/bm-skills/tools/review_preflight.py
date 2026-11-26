#!/usr/bin/env python3
"""Read-only preflight for a native-raster frame review (does not decode frames)."""
from __future__ import annotations

import argparse
import json
from importlib import metadata
import shutil
import subprocess
import sys
from fractions import Fraction
from pathlib import Path


def _sar(value: str) -> Fraction:
    try:
        result = Fraction(value.replace(":", "/"))
    except (ValueError, ZeroDivisionError):
        raise ValueError(f"invalid sample aspect ratio: {value}") from None
    if result <= 0:
        raise ValueError(f"sample aspect ratio must be positive: {value}")
    return result


def _shots(path: Path, nb_frames: int | None) -> tuple[list[dict], list[str]]:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        shots = raw["shots"] if isinstance(raw, dict) else raw
        if not isinstance(shots, list) or not shots:
            raise ValueError("shots must be a non-empty list")
        normalized = []
        for shot in shots:
            if not isinstance(shot, dict):
                raise ValueError("each shot must be an object")
            sid = shot.get("id", shot.get("shot_id"))
            start = shot.get("source_index0_start", shot.get("start_frame"))
            end = shot.get("source_index0_end", shot.get("end_frame"))
            if (not isinstance(sid, str) or not sid or isinstance(start, bool) or
                    not isinstance(start, int) or isinstance(end, bool) or not isinstance(end, int)):
                raise ValueError("each shot requires string id and integer inclusive start/end indices")
            normalized.append({"id": sid, "source_index0_start": start, "source_index0_end": end})
    except (OSError, UnicodeError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        raise ValueError(f"invalid shot map: {exc}") from None

    normalized.sort(key=lambda shot: (shot["source_index0_start"], shot["source_index0_end"]))
    if len({shot["id"] for shot in normalized}) != len(normalized):
        raise ValueError("shot ids must be unique")
    if any(shot["source_index0_start"] < 0 or shot["source_index0_end"] < shot["source_index0_start"]
           for shot in normalized):
        raise ValueError("shot ranges must be non-negative, inclusive, and ordered")
    if normalized[0]["source_index0_start"] != 0:
        raise ValueError("shot map must start at source index 0")
    for previous, current in zip(normalized, normalized[1:]):
        if current["source_index0_start"] != previous["source_index0_end"] + 1:
            raise ValueError(f"shot ranges overlap or have a gap between {previous['id']} and {current['id']}")
    notes = []
    if nb_frames is None:
        notes.append("nb_frames is unavailable; final shot index cannot be checked without full decoding")
    elif normalized[-1]["source_index0_end"] != nb_frames - 1:
        raise ValueError(f"shot map must end at source index {nb_frames - 1} (nb_frames={nb_frames})")
    return normalized, notes


def _runtime_imports() -> tuple[dict, list[str]]:
    imports = {}
    errors = []
    try:
        from PIL import Image  # noqa: F401
        imports["PIL.Image"] = True
    except Exception as exc:
        imports["PIL.Image"] = False
        errors.append(f"current interpreter cannot import PIL.Image: {exc}")
    try:
        from jsonschema import Draft202012Validator, FormatChecker  # noqa: F401
        imports["jsonschema.Draft202012Validator"] = True
        imports["jsonschema.FormatChecker"] = True
    except Exception as exc:
        imports["jsonschema.Draft202012Validator"] = False
        imports["jsonschema.FormatChecker"] = False
        errors.append(f"current interpreter cannot import Draft202012Validator and FormatChecker: {exc}")
    return imports, errors


def preflight(args) -> tuple[dict, int]:
    errors: list[str] = []
    notes: list[str] = []
    result: dict = {"status": "fail", "source": str(Path(args.source).expanduser()),
                    "plan": {"width": args.review_width, "height": args.review_height,
                             "sar": args.review_sar}}
    try:
        plan_sar = _sar(args.review_sar)
        if args.review_width <= 0 or args.review_height <= 0:
            raise ValueError("review width and height must be positive")
    except ValueError as exc:
        errors.append(str(exc))
        plan_sar = Fraction(1)

    ffprobe = shutil.which(args.ffprobe)
    ffmpeg = shutil.which(args.ffmpeg)
    result["executables"] = {"ffprobe": ffprobe, "ffmpeg": ffmpeg}
    result['python'] = {'executable': sys.executable, 'version': sys.version.split()[0], 'packages': {}}
    for name in ('Pillow', 'jsonschema', 'referencing', 'rpds-py'):
        try:
            distribution = metadata.distribution(name)
            result['python']['packages'][name] = {'version': distribution.version, 'location': str(distribution.locate_file(''))}
        except metadata.PackageNotFoundError:
            result['python']['packages'][name] = None
    if not ffprobe:
        errors.append(f"ffprobe executable not found: {args.ffprobe}")
    if not ffmpeg:
        errors.append(f"ffmpeg executable not found: {args.ffmpeg}")
    imports, import_errors = _runtime_imports()
    errors.extend(import_errors)
    result["imports"] = imports

    source = Path(args.source).expanduser()
    if not source.is_file():
        errors.append(f"source video does not exist: {source}")
    elif ffprobe:
        command = [ffprobe, "-v", "error", "-select_streams", "v:0", "-show_entries",
                   "stream=codec_name,width,height,sample_aspect_ratio,nb_frames", "-of", "json", str(source)]
        try:
            proc = subprocess.run(command, capture_output=True, text=True, check=False)
            if proc.returncode:
                raise ValueError(proc.stderr.strip() or f"ffprobe exited {proc.returncode}")
            streams = json.loads(proc.stdout).get("streams", [])
            stream = streams[0]
            width, height = int(stream["width"]), int(stream["height"])
            source_sar_text = stream.get("sample_aspect_ratio") or "1:1"
            source_sar = _sar(source_sar_text)
            nb_text = stream.get("nb_frames")
            nb_frames = int(nb_text) if nb_text not in (None, "", "N/A") else None
            if width <= 0 or height <= 0 or (nb_frames is not None and nb_frames < 1):
                raise ValueError("ffprobe returned invalid raster dimensions or frame count")
            result["source_stream"] = {"codec": stream.get("codec_name"), "width": width, "height": height,
                                       "sar": f"{source_sar.numerator}:{source_sar.denominator}",
                                       "nb_frames": nb_frames}
            if (width, height) != (args.review_width, args.review_height):
                errors.append("native raster mismatch; frame_review.py requires identical source/review width and height "
                              f"(source={width}x{height}, review={args.review_width}x{args.review_height}); no resize is allowed")
            if source_sar != plan_sar:
                errors.append("sample aspect ratio mismatch "
                              f"(source={source_sar.numerator}:{source_sar.denominator}, "
                              f"review={plan_sar.numerator}:{plan_sar.denominator})")
            shots, shot_notes = _shots(Path(args.shots).expanduser(), nb_frames)
            result["shots"] = shots
            notes.extend(shot_notes)
        except (OSError, ValueError, KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
            errors.append(f"source/shot preflight failed: {exc}")

    result["notes"] = notes
    result["errors"] = errors
    if not errors:
        result["status"] = "pass"
    return result, (0 if not errors else 1)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, help="video to inspect; stream header only")
    parser.add_argument("--shots", required=True, help="shot map JSON")
    parser.add_argument("--review-width", required=True, type=int)
    parser.add_argument("--review-height", required=True, type=int)
    parser.add_argument("--review-sar", default="1:1")
    parser.add_argument("--ffprobe", default="ffprobe")
    parser.add_argument("--ffmpeg", default="ffmpeg")
    args = parser.parse_args(argv)
    result, code = preflight(args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
