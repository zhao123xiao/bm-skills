#!/usr/bin/env python3
"""Build a clean bm-skills ZIP and its in-package VERSION.json stamp."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import stat
import sys
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable


CACHE_DIRS = {"__pycache__", ".pytest_cache"}
VERSION_FILE = "VERSION.json"


def is_runtime_cache(relative: Path) -> bool:
    return bool(CACHE_DIRS.intersection(relative.parts)) or relative.suffix == ".pyc"


def payload_digest(files: dict[str, str]) -> str:
    """Hash sorted UTF-8 path<TAB>file-sha256<LF> records."""
    digest = hashlib.sha256()
    for name, file_hash in sorted(files.items()):
        digest.update(name.encode("utf-8"))
        digest.update(b"\t")
        digest.update(file_hash.encode("ascii"))
        digest.update(b"\n")
    return digest.hexdigest()


def inventory(root: Path) -> dict[str, bytes]:
    files: dict[str, bytes] = {}
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root)
        if is_runtime_cache(relative) or relative.as_posix() == VERSION_FILE:
            continue
        if path.is_symlink():
            raise ValueError(f"release source contains a symlink: {relative.as_posix()}")
        if path.is_file():
            files[relative.as_posix()] = path.read_bytes()
    return files


def _copy_clean_source(source: Path, destination: Path) -> None:
    for path in sorted(source.rglob("*")):
        relative = path.relative_to(source)
        if is_runtime_cache(relative) or relative.as_posix() == VERSION_FILE:
            continue
        if path.is_symlink():
            raise ValueError(f"release source contains a symlink: {relative.as_posix()}")
        target = destination / relative
        if path.is_dir():
            target.mkdir(parents=True, exist_ok=True)
            shutil.copystat(path, target)
        elif path.is_file():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target)


def _validate_timestamp(value: str) -> str:
    if not value.endswith("Z"):
        raise ValueError("build timestamp must be ISO-8601 UTC ending in Z")
    datetime.fromisoformat(value[:-1] + "+00:00")
    return value


def _write_archive(root: Path, output: Path) -> None:
    with output.open("xb") as raw:
        with zipfile.ZipFile(raw, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for path in sorted(root.rglob("*")):
                if not path.is_file():
                    continue
                relative = path.relative_to(root).as_posix()
                info = zipfile.ZipInfo.from_file(path, f"bm-skills/{relative}")
                info.create_system = 3
                info.external_attr = (stat.S_IFREG | 0o644) << 16
                info.compress_type = zipfile.ZIP_DEFLATED
                archive.writestr(info, path.read_bytes())


def build(source: Path, output: Path, version: str, built_at_utc: str) -> dict[str, str]:
    source = source.resolve(strict=True)
    output = output.absolute()
    if not source.is_dir():
        raise ValueError(f"source must be a directory: {source}")
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError("version must use MAJOR.MINOR.PATCH")
    built_at_utc = _validate_timestamp(built_at_utc)
    if output.exists():
        raise FileExistsError(f"refusing to overwrite existing archive: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists():
        raise FileExistsError(f"refusing to overwrite existing archive: {output}")

    with tempfile.TemporaryDirectory(prefix="bm-skills-release-") as temp:
        staged = Path(temp) / "bm-skills"
        staged.mkdir()
        _copy_clean_source(source, staged)
        files = inventory(staged)
        stamp = {
            "version": version,
            "built_at_utc": built_at_utc,
            "payload_sha256": payload_digest(
                {name: hashlib.sha256(content).hexdigest() for name, content in files.items()}
            ),
        }
        (staged / VERSION_FILE).write_text(
            json.dumps(stamp, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n",
            encoding="utf-8",
            newline="\n",
        )

        pending = Path(temp) / "release.zip"
        _write_archive(staged, pending)
        created = False
        try:
            with pending.open("rb") as source_zip, output.open("xb") as final_zip:
                created = True
                shutil.copyfileobj(source_zip, final_zip)
        except BaseException:
            if created and output.exists():
                output.unlink()
            raise
        return stamp


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True, help="bm-skills source directory")
    parser.add_argument("--output", type=Path, required=True, help="new ZIP path; existing files are refused")
    parser.add_argument("--version", required=True)
    parser.add_argument("--built-at-utc", help="ISO-8601 UTC ending in Z (default: current UTC time)")
    args = parser.parse_args(argv)
    timestamp = args.built_at_utc or datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    try:
        stamp = build(args.source, args.output, args.version, timestamp)
    except (OSError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(stamp, ensure_ascii=False, sort_keys=True))
    print(f"Created {args.output.absolute()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
