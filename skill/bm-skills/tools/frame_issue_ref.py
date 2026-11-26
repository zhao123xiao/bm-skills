#!/usr/bin/env python3
"""Validate the issue ledger of a v2 measurement package.

An issue is a claim about an existing frame plus a bounding box in native pixels.
This tool proves that every row points at a real frame, that the box fits inside
that frame, and that no cropped/annotated derivative image was invented as
evidence. It never writes an image.

Usage:
    python tools/frame_issue_ref.py --package <measurement-dir>
    python tools/frame_issue_ref.py --package <measurement-dir> --json
    python tools/frame_issue_ref.py --package <measurement-dir> --strict
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from prepare_measurement_package import PackageError, validate_issues


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--package", required=True, help="measurement package directory")
    parser.add_argument("--json", action="store_true", help="machine-readable summary on stdout")
    parser.add_argument("--json-out", help="also write the summary to this file")
    parser.add_argument("--strict", action="store_true", help="treat warnings (missing bbox/severity) as failures")
    args = parser.parse_args(argv)

    package = Path(args.package).expanduser().resolve()
    if not package.is_dir():
        print(f"ERROR: package directory does not exist: {package}", file=sys.stderr)
        return 2
    try:
        result = validate_issues(package, strict=True)
    except PackageError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    errors = list(result["errors"])
    warnings = list(result["warnings"])
    if args.strict:
        errors.extend(f"strict: {message}" for message in warnings)
        warnings = []

    summary = {
        "package": str(package),
        "issues": len(result["issues"]),
        "errors": errors,
        "warnings": warnings,
        "by_severity": {},
        "by_status": {},
    }
    for issue in result["issues"]:
        summary["by_severity"][issue.get("severity", "")] = summary["by_severity"].get(issue.get("severity", ""), 0) + 1
        summary["by_status"][issue.get("status", "")] = summary["by_status"].get(issue.get("status", ""), 0) + 1

    payload = json.dumps(summary, ensure_ascii=False, indent=1)
    if args.json_out:
        Path(args.json_out).expanduser().write_text(payload + "\n", encoding="utf-8")
    if args.json:
        print(payload)
    else:
        print(f"issue ledger: {result['path']}")
        print(f"issues: {summary['issues']}  severity={summary['by_severity']}  status={summary['by_status']}")
        for message in warnings:
            print(f"WARN: {message}")
        for message in errors:
            print(f"FAIL: {message}", file=sys.stderr)
    if errors:
        print(f"ISSUE LEDGER INVALID: {len(errors)} error(s)", file=sys.stderr)
        return 1
    print("ISSUE LEDGER OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())