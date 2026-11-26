#!/usr/bin/env python3
"""Freeze supplementary review materials and verify verdicts against their original bytes."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from functools import lru_cache
import hashlib
import json
import mimetypes
import os
from pathlib import Path
import re
import shutil
import stat
import sys
import tempfile

PROTOCOL = "bm-review-evidence-bundle/1.0"
INDEX_PROTOCOL = "bm-review-index/1.0"
LABEL_RE = re.compile(r"[a-z0-9][a-z0-9_-]*")
SHA256_RE = re.compile(r"[0-9a-f]{64}")
SCHEMAS = Path(__file__).resolve().parents[1] / "schemas"


class EvidenceError(ValueError):
    pass


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def reject_link(path: Path) -> Path:
    info = path.lstat()
    if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise EvidenceError(f"symlink or reparse point is not a stored input: {path}")
    return path


def member(root: Path, relative: str) -> Path:
    """Resolve a portable dossier-relative path, checking each component before reading."""
    parts = relative.split("/")
    if "\\" in relative or ":" in relative or any(p in ("", ".", "..") for p in parts):
        raise EvidenceError(f"invalid relative path: {relative}")
    path = reject_link(root)
    for part in parts:
        path = reject_link(path / part)
    return path


def parse_files(values: list[str]) -> list[tuple[str, Path]]:
    result = {}
    for value in values:
        label, separator, filename = value.partition("=")
        if not separator or not LABEL_RE.fullmatch(label) or not filename:
            raise EvidenceError("use --file LABEL=PATH with a lowercase label")
        if label in result:
            raise EvidenceError(f"duplicate evidence label: {label}")
        path = reject_link(Path(filename).expanduser().absolute())
        if not path.is_file():
            raise EvidenceError(f"evidence input is not a file: {path}")
        result[label] = path
    return list(result.items())


def store_object(source: Path, objects: Path) -> dict:
    before = source.stat()
    with tempfile.NamedTemporaryFile(dir=objects, delete=False) as dst, source.open("rb") as src:
        shutil.copyfileobj(src, dst, length=1024 * 1024)
        dst.flush()
        os.fsync(dst.fileno())
        temp = Path(dst.name)
    # The temporary directory is privately owned by freeze; no incomplete copy is published.
    sha = sha256_file(temp)
    after = source.stat()
    if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns) or sha256_file(source) != sha:
        raise EvidenceError(f"source changed while being frozen: {source.name}")
    suffix = source.suffix.lower() if re.fullmatch(r"\.[a-zA-Z0-9]{1,10}", source.suffix) else ""
    dest = objects / (sha + suffix)
    if dest.exists():
        if sha256_file(dest) != sha:
            raise EvidenceError(f"stored object changed: {dest.name}")
        temp.unlink()
    else:
        temp.rename(dest)
    return {"source_name": source.name, "media_type": mimetypes.guess_type(source.name)[0] or "application/octet-stream",
            "path": f"objects/{dest.name}", "sha256": sha, "size_bytes": dest.stat().st_size}


def json_bytes(value: dict) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def freeze(args) -> int:
    output = Path(args.out).expanduser().absolute()
    if os.path.lexists(output):
        raise EvidenceError(f"refusing to overwrite existing evidence bundle: {output}")
    files = parse_files(args.file)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".bm-freeze-", dir=output.parent) as scratch:
        stage = Path(scratch)
        objects = stage / "objects"
        objects.mkdir()
        items = [{"label": label, **store_object(source, objects)} for label, source in files]
        raw = json_bytes({"protocol": PROTOCOL, "created_at": datetime.now(timezone.utc).isoformat(), "items": items})
        manifest = stage / "evidence-manifest.json"
        manifest.write_bytes(raw)
        # Exclusive reservation prevents a concurrent freeze from replacing a new or even empty directory.
        output.mkdir(exist_ok=False)
        try:
            objects.rename(output / "objects")
            manifest.rename(output / manifest.name)  # Publish the manifest last.
        except OSError:
            if not objects.exists() and (output / "objects").is_dir():
                (output / "objects").rename(objects)
            output.rmdir()
            raise
    print(json.dumps({"bundle": str(output), "manifest": str(output / manifest.name),
                      "manifest_sha256": hashlib.sha256(raw).hexdigest(), "items": len(items)}, ensure_ascii=False))
    return 0


def unique_fields(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise EvidenceError(f"duplicate JSON field: {key}")
        result[key] = value
    return result


def load_document(path: Path, expected_sha: str | None = None) -> tuple[dict, str]:
    raw = reject_link(path).read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    if expected_sha is not None and expected_sha != sha:
        raise EvidenceError(f"{path.name}: SHA-256 mismatch (expected {expected_sha}, found {sha})")
    data = json.loads(raw, object_pairs_hook=unique_fields)
    if not isinstance(data, dict):
        raise EvidenceError(f"{path.name}: expected a JSON object")
    return data, sha


@lru_cache(maxsize=3)
def validator(name: str):
    try:
        from jsonschema import Draft202012Validator, FormatChecker
    except ImportError as exc:
        raise EvidenceError("index/verify-all requires the project's jsonschema dependency") from exc
    schema = json.loads((SCHEMAS / f"{name}.schema.json").read_bytes())
    return Draft202012Validator(schema, format_checker=FormatChecker())


def check_schema(data: dict, name: str) -> None:
    error = next(validator(name).iter_errors(data), None)
    if error:
        raise EvidenceError(f"{name} {error.json_path}: {error.message}")


def check_bundle(root: Path, expected_sha: str, *, schema_check=False) -> dict[str, str]:
    manifest_path = member(root, "evidence-manifest.json")
    try:
        manifest, _ = load_document(manifest_path, expected_sha)
    except EvidenceError as exc:
        raise EvidenceError(f"evidence manifest SHA-256 or content invalid: {exc}") from None
    if manifest.get("protocol") != PROTOCOL:
        raise EvidenceError("unsupported evidence manifest protocol")
    if schema_check:
        check_schema(manifest, "review-evidence-bundle")
    if {p.name for p in root.iterdir()} != {manifest_path.name, "objects"}:
        raise EvidenceError("evidence bundle contains missing or unlisted root files")
    objects = member(root, "objects")
    if not objects.is_dir():
        raise EvidenceError("evidence objects must be a directory")
    items = manifest.get("items")
    if not isinstance(items, list) or not items:
        raise EvidenceError("expected non-empty evidence items")
    labels, names = {}, set()
    for item in items:
        if not isinstance(item, dict):
            raise EvidenceError("expected an evidence item object")
        label, sha, path, size = (item.get(k) for k in ("label", "sha256", "path", "size_bytes"))
        if not isinstance(label, str) or not LABEL_RE.fullmatch(label) or label in labels:
            raise EvidenceError(f"invalid or duplicate evidence label: {label}")
        if not isinstance(sha, str) or not SHA256_RE.fullmatch(sha) or not isinstance(path, str) or not re.fullmatch(
                r"objects/" + sha + r"(?:\.[A-Za-z0-9]{1,10})?", path):
            raise EvidenceError(f"invalid object path for {label}: {path}")
        file = member(root, path)
        if not file.is_file() or type(size) is not int or file.stat().st_size != size or sha256_file(file) != sha:
            raise EvidenceError(f"evidence object size or SHA-256 mismatch: {path}")
        labels[label] = sha
        names.add(file.name)
    if {reject_link(p).name for p in objects.iterdir()} != names:
        raise EvidenceError("evidence objects contain missing or unlisted files")
    return labels


def verify(args) -> int:
    root = Path(args.bundle).expanduser().absolute()
    labels = check_bundle(root, args.manifest_sha256)
    print(json.dumps({"status": "verified", "bundle": str(root), "manifest_sha256": args.manifest_sha256,
                      "items": len(labels)}, ensure_ascii=False))
    return 0


def verdict_paths(root: Path) -> list[str]:
    directory = member(root, "verdicts")
    paths = []
    for path in sorted(directory.iterdir()):
        if not reject_link(path).is_file() or path.suffix.lower() != ".json":
            raise EvidenceError(f"verdicts/ accepts only individual verdict JSON files: {path.name}")
        paths.append(path.relative_to(root).as_posix())
    return paths


def examine(root: Path, entries: list[dict], paths: list[str]) -> dict:
    report = {"errors": [], "verdicts": []}
    registered = [row["path"] for row in entries]
    for path in sorted(set(paths) - set(registered)):
        report["errors"].append(f"unindexed verdict: {path}")
    identities = {(e['review_id'], e['verdict_id']): e['sha256'] for e in entries}
    if len(identities) != len(entries) or len(set(registered)) != len(entries):
        report["errors"].append("duplicate verdict identity or path in index")
    cache = {}  # Shared boards are hashed once per batch, scoped to the exact path AND manifest digest.
    for entry in entries:
        result = {**entry, "verified": False}
        report['verdicts'].append(result)
        try:
            if entry['path'] not in paths:
                raise EvidenceError(f"verdict missing from verdicts/: {entry['path']}")
            verdict, _ = load_document(member(root, entry['path']), entry['sha256'])
            check_schema(verdict, 'review-verdict')
            if any(verdict[k] != entry[k] for k in ('review_id','verdict_id')):
                raise EvidenceError("indexed identities differ from frozen verdict")
            original = verdict.get('original_verdict')
            if original and sha256_file(member(root, original['path'])) != original['sha256']:
                raise EvidenceError(f"original verdict SHA-256 mismatch: {original['path']}")
            replacement = verdict.get('supersedes')
            if replacement:
                key = (verdict['review_id'], replacement['verdict_id'])
                if key[1] == verdict['verdict_id'] or identities.get(key) != replacement['verdict_sha256']:
                    raise EvidenceError("supersedes must name another exact indexed verdict from this review")
            bundle = member(root, verdict['evidence_bundle'])
            key = (bundle, verdict['evidence_manifest_sha256'])
            if key not in cache:
                cache[key] = check_bundle(*key, schema_check=True)
            for label, expected in verdict.get('cited_inputs', {}).items():
                observed = cache[key].get(label)
                if observed != expected:
                    raise EvidenceError(f"cited input {label}: expected {expected}, found {observed}")
            result['verified'] = True
        except (ValueError, OSError) as exc:
            result['error'] = str(exc)
    report['verified'] = not report['errors'] and all(r['verified'] for r in report['verdicts'])
    return report


def publish_new(path: Path, raw: bytes) -> None:
    # A fully flushed temporary file + a no-clobber hard link, as in review_journal.export.
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix='.bm-index-', delete=False) as stream:
        temp = Path(stream.name)
        try:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        except BaseException:
            stream.close()
            temp.unlink()
            raise
    try:
        os.link(temp, path)
    finally:
        temp.unlink()


def index_command(args) -> int:
    create = args.command == 'index'
    path = Path(args.out if create else args.index).expanduser().absolute()
    if create and os.path.lexists(path):
        raise EvidenceError(f"refusing to overwrite index: {path}")
    paths = verdict_paths(path.parent)
    if create:
        entries = []
        for relative in paths:
            verdict, sha = load_document(member(path.parent, relative))
            check_schema(verdict, 'review-verdict')
            entries.append({'review_id': verdict['review_id'], 'verdict_id': verdict['verdict_id'],
                            'path': relative, 'sha256': sha})
        index = {'protocol': INDEX_PROTOCOL, 'verdicts': entries}
        raw = json_bytes(index)
        sha = hashlib.sha256(raw).hexdigest()
    else:
        index, sha = load_document(path, args.index_sha256)
    check_schema(index, 'review-index')
    result = examine(path.parent, index['verdicts'], paths)
    if create and result['verified']:
        publish_new(path, raw)
    result['index_sha256'] = sha
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result['verified'] else 2


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    p = sub.add_parser('freeze', help='copy review inputs into a new evidence bundle')
    p.add_argument('--out', required=True)
    p.add_argument('--file', action='append', required=True, metavar='LABEL=PATH')
    p.set_defaults(func=freeze)
    p = sub.add_parser('verify', help='check one bundle against the digest supplied by its reviewer')
    p.add_argument('--bundle', required=True)
    p.add_argument('--manifest-sha256', required=True)
    p.set_defaults(func=verify)
    p = sub.add_parser('index', help='verify all verdicts/*.json and write a new sibling index snapshot')
    p.add_argument('--out', required=True)
    p.set_defaults(func=index_command)
    p = sub.add_parser('verify-all', help='read back every indexed verdict, bundle, and cited object')
    p.add_argument('--index', required=True)
    p.add_argument('--index-sha256', help='digest from the issuance or handoff receipt')
    p.set_defaults(func=index_command)
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (ValueError, OSError) as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
