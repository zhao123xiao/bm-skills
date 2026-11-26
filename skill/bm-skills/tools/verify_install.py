#!/usr/bin/env python3
"""Verify the contents of an extracted bm-skills release using only stdlib."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path


VERSION_FILE = "VERSION.json"
RUNTIME_CACHE_DIRS = {"__pycache__", ".pytest_cache"}


def payload_digest(files: dict[str, str]) -> str:
    """Hash sorted UTF-8 path<TAB>sha256<LF> records."""
    digest = hashlib.sha256()
    for name, file_hash in sorted(files.items()):
        digest.update(name.encode("utf-8"))
        digest.update(b"\t")
        digest.update(file_hash.encode("ascii"))
        digest.update(b"\n")
    return digest.hexdigest()


def verify(root: Path) -> list[str]:
    stamp_path = root / VERSION_FILE
    if not stamp_path.is_file():
        return [f"missing {VERSION_FILE}: {stamp_path}"]
    try:
        stamp = json.loads(stamp_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        return [f"cannot read {VERSION_FILE}: {exc}"]

    errors: list[str] = []
    if not isinstance(stamp, dict):
        return [f"invalid {VERSION_FILE}: expected a JSON object"]
    version = stamp.get("version")
    built_at = stamp.get("built_at_utc")
    expected_digest = stamp.get("payload_sha256")
    if not isinstance(version, str) or not version:
        errors.append("VERSION.json: version must be a non-empty string")
    if not isinstance(built_at, str) or not built_at.endswith("Z"):
        errors.append("VERSION.json: built_at_utc must be an ISO-8601 UTC string ending in Z")
    else:
        try:
            datetime.fromisoformat(built_at[:-1] + "+00:00")
        except ValueError:
            errors.append("VERSION.json: built_at_utc is not a valid ISO-8601 timestamp")
    if (
        not isinstance(expected_digest, str)
        or len(expected_digest) != 64
        or any(character not in "0123456789abcdef" for character in expected_digest)
    ):
        errors.append("VERSION.json: payload_sha256 must be a SHA-256 hex digest")
        expected_digest = ""

    actual: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        relative_path = path.relative_to(root)
        if path.is_symlink():
            errors.append(f"unexpected symlink: {relative_path.as_posix()}")
        elif path.is_file():
            relative = relative_path.as_posix()
            if relative == VERSION_FILE:
                continue
            if RUNTIME_CACHE_DIRS.intersection(relative_path.parts) or relative_path.suffix == ".pyc":
                continue
            try:
                actual[relative] = hashlib.sha256(path.read_bytes()).hexdigest()
            except OSError as exc:
                errors.append(f"cannot read {relative}: {exc}")

    computed_digest = payload_digest(actual)
    if expected_digest and computed_digest != expected_digest:
        errors.append(
            f"payload digest mismatch: expected {expected_digest}, computed {computed_digest}"
        )

    if errors:
        return errors
    print(f"PASS bm-skills {version}: {len(actual)} payload files; sha256={computed_digest}")
    return []


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "path",
        nargs="?",
        type=Path,
        default=Path(__file__).resolve().parent.parent,
        help="extracted bm-skills directory (default: this file's release root)",
    )
    args = parser.parse_args()
    errors = verify(args.path.resolve())
    for error in errors:
        print(f"FAIL {error}", file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
