#!/usr/bin/env python3
"""Validate exhaustive per-decoded-frame production evidence for both modules."""
import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path
from jsonschema import Draft202012Validator, FormatChecker
from PIL import Image

SCHEMA = Path(__file__).resolve().parents[1] / "schemas" / "production-frames.schema.json"
MODULES = ("environment_camera", "character_l3")


def sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def decode_count(video):
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        raise ValueError("ffprobe is required")
    p = subprocess.run([ffprobe, "-v", "error", "-count_frames", "-select_streams", "v:0",
                        "-show_entries", "stream=nb_read_frames", "-of", "json", str(video)],
                       capture_output=True, text=True)
    if p.returncode:
        raise ValueError(p.stderr[-1000:])
    streams = json.loads(p.stdout).get("streams", [])
    if not streams:
        raise ValueError("source video has no video stream")
    return int(streams[0]["nb_read_frames"])


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--source", required=True)
    ap.add_argument("--approved-l3-sha256", required=True)
    ap.add_argument("--approved-rig-id", required=True)
    args = ap.parse_args()
    manifest_path, source = Path(args.manifest).resolve(), Path(args.source).resolve()
    try:
        doc = json.loads(manifest_path.read_text(encoding="utf-8"))
        schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
        errors = sorted(Draft202012Validator(schema, format_checker=FormatChecker()).iter_errors(doc),
                        key=lambda e: (list(map(str, e.absolute_path)), e.message))
        if errors:
            e = errors[0]
            raise ValueError(f"schema error at {'/'.join(map(str,e.absolute_path))}: {e.message}")
        n = decode_count(source)
        source_hash = sha256(source)
        if doc["frame_count"] != n:
            raise ValueError(f"manifest frame_count={doc['frame_count']} but decoded source has {n}")
        if Path(doc["source_video"]["path"]).resolve() != source or doc["source_video"]["sha256"] != source_hash:
            raise ValueError("source video identity/hash does not match manifest")
        root = manifest_path.parent
        for module in MODULES:
            rows = doc["modules"][module]["frames"]
            indices = [row["source_index0"] for row in rows]
            if indices != list(range(n)):
                raise ValueError(f"{module} coverage/order must be exactly 0..{n-1}; got {len(indices)} rows")
            for row in rows:
                evidence = (root / row["evidence_png"]).resolve()
                if not evidence.is_relative_to(root) or not evidence.is_file() or sha256(evidence) != row["evidence_sha256"]:
                    raise ValueError(f"{module} frame {row['source_index0']} evidence missing/modified")
                try:
                    with Image.open(evidence) as image:
                        if image.format != "PNG":
                            raise ValueError("evidence must be PNG")
                        image.verify()
                except Exception as exc:
                    raise ValueError(f"{module} frame {row['source_index0']} evidence is not a valid PNG: {exc}") from None
                if module == "character_l3":
                    if row.get("asset_sha256") != args.approved_l3_sha256 or row.get("approved_rig_id") != args.approved_rig_id:
                        raise ValueError(f"character_l3 frame {row['source_index0']} is not bound to approved L3 asset/rig")
                    if row.get("contact_status") == "unknown":
                        raise ValueError(f"character_l3 frame {row['source_index0']} has unresolved contact status")
        print(json.dumps({"status":"complete","source_video_sha256":source_hash,"frame_count":n,
                          "coverage":{"environment_camera":1.0,"character_l3":1.0},"visual_match":"not_evaluated_here"},ensure_ascii=False))
        return 0
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as e:
        print(f"BLOCKED: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
