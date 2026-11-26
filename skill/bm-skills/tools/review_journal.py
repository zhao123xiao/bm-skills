#!/usr/bin/env python3
"""Append-only staging journal for bound bm-ai-frame-review/1.2 records.

The journal tracks record coverage and evidence identity. It is not a visual
review or the final frame_review.py validation.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
from datetime import date
from pathlib import Path

PROTOCOL = "bm-ai-frame-review/1.2"
JOURNAL_PROTOCOL = "bm-ai-review-journal/1.0"
PROMPT_VERSION = PROTOCOL
REQUIRED_RECORD_FIELDS = {"source_index0", "frame_number1", "shot_id", "comparison_sha256"}


class JournalError(Exception):
    pass


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_manifest(path: Path) -> tuple[dict, str]:
    path = path.expanduser().resolve()
    try:
        raw = path.read_bytes()
        manifest = json.loads(raw)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise JournalError(f"cannot read manifest: {exc}") from None
    contract = manifest.get("review_contract") if isinstance(manifest, dict) else None
    if not isinstance(contract, dict) or contract.get("protocol") != PROTOCOL:
        raise JournalError("manifest has no bm-ai-frame-review/1.2 review_contract; re-prepare under the new protocol")
    for key in ("candidate_id", "scene_signature"):
        if not isinstance(contract.get(key), str) or not contract[key].strip():
            raise JournalError(f"manifest review_contract.{key} is required")
    signature = contract["scene_signature"]
    if len(signature) != 64 or any(c not in "0123456789abcdef" for c in signature):
        raise JournalError("manifest review_contract.scene_signature must be a lowercase SHA-256")
    gate = manifest.get("gate")
    if gate not in ("Q0_scene", "Q1_character"):
        raise JournalError("manifest gate must be Q0_scene or Q1_character")
    if gate == "Q1_character":
        if not isinstance(contract.get("actor_scope"), dict) or not contract["actor_scope"]:
            raise JournalError("Q1 review_contract.actor_scope must be a non-empty object")
        value = contract.get("actor_scope_sha256")
        if not isinstance(value, str) or len(value) != 64 or any(c not in "0123456789abcdef" for c in value):
            raise JournalError("Q1 review_contract.actor_scope_sha256 must be a lowercase SHA-256")
    if not isinstance(manifest.get("frames"), list) or not manifest["frames"]:
        raise JournalError("manifest frames must be a non-empty array")
    return manifest, hashlib.sha256(raw).hexdigest()


def reviewer_data(model: str, review_date: str) -> dict:
    if not model.strip():
        raise JournalError("reviewer model must not be empty")
    try:
        date.fromisoformat(review_date)
    except ValueError:
        raise JournalError("review_date must be an ISO date YYYY-MM-DD") from None
    return {"model": model, "review_date": review_date, "prompt_version": PROMPT_VERSION}


def _journal_lines(path: Path) -> tuple[dict, list[dict], list[dict]]:
    try:
        lines = path.read_bytes().splitlines()
    except OSError as exc:
        raise JournalError(f"cannot read journal: {exc}") from None
    if not lines:
        raise JournalError("journal is empty")
    try:
        header = json.loads(lines[0])
    except (UnicodeError, json.JSONDecodeError):
        raise JournalError("journal header is corrupt") from None
    if not isinstance(header, dict):
        raise JournalError("journal header must be an object")
    entries, bad = [], []
    for pos, line in enumerate(lines[1:], 2):
        try:
            item = json.loads(line)
            if not isinstance(item, dict) or item.get("event") != "record":
                raise ValueError("expected record event object")
            entries.append(item)
        except (UnicodeError, json.JSONDecodeError, ValueError) as exc:
            bad.append({"line": pos, "reason": f"corrupt journal entry: {exc}"})
    return header, entries, bad


def _manifest_rows(manifest: dict) -> dict[int, dict]:
    rows = {}
    for row in manifest["frames"]:
        if not isinstance(row, dict) or type(row.get("source_index0")) is not int:
            raise JournalError("manifest contains an invalid frame row")
        idx = row["source_index0"]
        if idx in rows:
            raise JournalError(f"manifest has duplicate source_index0={idx}")
        rows[idx] = row
    return rows


def init(args) -> int:
    manifest_path = Path(args.manifest)
    manifest, digest = read_manifest(manifest_path)
    reviewer = reviewer_data(args.model, args.review_date)
    journal = Path(args.journal).expanduser().resolve()
    header = {"journal_protocol": JOURNAL_PROTOCOL, "protocol": PROTOCOL,
              "gate": manifest["gate"], "manifest_sha256": digest,
              "reviewer": reviewer}
    journal.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=f".{journal.name}.", suffix=".tmp", dir=journal.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(json.dumps(header, ensure_ascii=False, separators=(",", ":")) + "\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temp_name, journal)
    except FileExistsError:
        raise JournalError(f"journal already exists; refusing to overwrite: {journal}") from None
    finally:
        try:
            os.unlink(temp_name)
        except FileNotFoundError:
            pass
    print(json.dumps({"journal": str(journal), "manifest_sha256": digest, "gate": manifest["gate"]}, ensure_ascii=False))
    return 0


def _load_bound(args):
    manifest, digest = read_manifest(Path(args.manifest))
    journal = Path(args.journal).expanduser().resolve()
    header, entries, bad = _journal_lines(journal)
    if header.get("journal_protocol") != JOURNAL_PROTOCOL or header.get("protocol") != PROTOCOL:
        raise JournalError("unsupported journal protocol")
    if header.get("manifest_sha256") != digest:
        raise JournalError("candidate manifest changed since init; refusing to continue this journal")
    if header.get("gate") != manifest["gate"]:
        raise JournalError("journal gate does not match manifest")
    reviewer = header.get("reviewer")
    if (not isinstance(reviewer, dict) or reviewer.get("prompt_version") != PROMPT_VERSION or
        not reviewer.get("model") or not reviewer.get("review_date")):
        raise JournalError("journal reviewer binding is invalid")
    return manifest, digest, journal, header, entries, bad


def record(args) -> int:
    manifest, digest, journal, header, entries, bad = _load_bound(args)
    if bad:
        raise JournalError("journal has a corrupt entry; refusing to append after damaged data")
    try:
        supplied = json.loads(Path(args.record).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise JournalError(f"cannot read record JSON: {exc}") from None
    if not isinstance(supplied, dict) or REQUIRED_RECORD_FIELDS - supplied.keys():
        raise JournalError(f"record requires fields: {sorted(REQUIRED_RECORD_FIELDS)}")
    idx = supplied.get("source_index0")
    if type(idx) is not int:
        raise JournalError("source_index0 must be an integer")
    if any(isinstance(e.get("record"), dict) and e["record"].get("source_index0") == idx for e in entries):
        raise JournalError(f"duplicate journal record for source_index0={idx}")
    rows = _manifest_rows(manifest)
    expected = rows.get(idx)
    if expected is None:
        raise JournalError(f"source_index0={idx} is not in the manifest")
    if (supplied.get("frame_number1") != idx + 1 or supplied.get("shot_id") != expected.get("shot_id") or
        supplied.get("comparison_sha256") != expected.get("comparison_sha256")):
        raise JournalError(f"record binding differs from manifest at source_index0={idx}")
    image = (Path(args.manifest).expanduser().resolve().parent / str(expected.get("comparison_image", ""))).resolve()
    root = Path(args.manifest).expanduser().resolve().parent
    if not image.is_relative_to(root) or not image.is_file() or sha256(image) != expected.get("comparison_sha256"):
        raise JournalError(f"manifest comparison image is missing or changed at source_index0={idx}")
    event = {"event": "record", "manifest_sha256": digest,
             "reviewer": header["reviewer"], "record": supplied}
    with journal.open("ab") as stream:
        stream.write((json.dumps(event, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8"))
        stream.flush()
        os.fsync(stream.fileno())
    print(f"RECORDED source_index0={idx}; this is staged progress, not visual review or final validation")
    return 0


def inspect(args) -> dict:
    manifest, digest = read_manifest(Path(args.manifest))
    journal = Path(args.journal).expanduser().resolve()
    header, entries, bad = _journal_lines(journal)
    if header.get("journal_protocol") != JOURNAL_PROTOCOL or header.get("protocol") != PROTOCOL:
        raise JournalError("unsupported journal protocol")
    expected = _manifest_rows(manifest)
    if header.get("manifest_sha256") != digest:
        return {"protocol": PROTOCOL, "gate": manifest["gate"], "manifest_sha256": digest,
                "trusted_entries": [], "trusted_count": 0, "expected_count": len(expected),
                "pending_source_index0": sorted(expected),
                "bad_entries": [{"reason": "candidate manifest changed since journal init; all staged entries are stale"}],
                "candidate_changed": True,
                "notice": "staged progress does not prove visual inspection and is not final frame_review.py validation"}
    if header.get("gate") != manifest["gate"]:
        raise JournalError("journal gate does not match manifest")
    reviewer = header.get("reviewer")
    if (not isinstance(reviewer, dict) or reviewer.get("prompt_version") != PROMPT_VERSION or
        not isinstance(reviewer.get("model"), str) or not reviewer["model"].strip()):
        raise JournalError("journal reviewer binding is invalid")
    try:
        date.fromisoformat(reviewer.get("review_date", ""))
    except (TypeError, ValueError):
        raise JournalError("journal reviewer date binding is invalid") from None
    seen: dict[int, dict] = {}
    trusted, rejected = [], list(bad)
    root = Path(args.manifest).expanduser().resolve().parent
    for pos, event in enumerate(entries, 2):
        rec = event.get("record")
        idx = rec.get("source_index0") if isinstance(rec, dict) else None
        reason = None
        if event.get("manifest_sha256") != digest or event.get("reviewer") != header.get("reviewer"):
            reason = "entry manifest/reviewer binding differs from journal header"
        elif type(idx) is not int or idx not in expected:
            reason = "unexpected source_index0"
        elif idx in seen:
            reason = f"duplicate source_index0={idx}"
        else:
            row = expected[idx]
            if (rec.get("frame_number1") != idx + 1 or rec.get("shot_id") != row.get("shot_id") or
                rec.get("comparison_sha256") != row.get("comparison_sha256")):
                reason = "frame/shot/comparison binding mismatch"
            else:
                image = (root / str(row.get("comparison_image", ""))).resolve()
                if not image.is_relative_to(root) or not image.is_file() or sha256(image) != row.get("comparison_sha256"):
                    reason = "comparison image missing or modified"
        if reason:
            rejected.append({"line": pos, "source_index0": idx, "reason": reason})
        else:
            seen[idx] = event
            trusted.append(idx)
    pending = sorted(set(expected) - set(trusted))
    return {"protocol": PROTOCOL, "gate": header["gate"], "manifest_sha256": digest,
            "reviewer": header["reviewer"], "trusted_entries": sorted(trusted),
            "trusted_count": len(trusted), "expected_count": len(expected),
            "pending_source_index0": pending, "bad_entries": rejected,
            "candidate_changed": False,
            "notice": "staged progress does not prove visual inspection and is not final frame_review.py validation"}


def status(args) -> int:
    print(json.dumps(inspect(args), ensure_ascii=False, indent=2))
    return 0


def export(args) -> int:
    report = inspect(args)
    if report["bad_entries"]:
        raise JournalError("cannot export: journal contains bad entries")
    _, _, _, header, entries, _ = _load_bound(args)
    payload = {"protocol": PROTOCOL, "gate": header["gate"],
               "manifest_sha256": report["manifest_sha256"], "reviewer": header["reviewer"],
               "records": [e["record"] for e in entries]}
    out = Path(args.out).expanduser().resolve()
    if out.exists():
        raise JournalError(f"refusing to overwrite export: {out}")
    out.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=f".{out.name}.", suffix=".tmp", dir=out.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            json.dump(payload, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temp_name, out)
    except FileExistsError:
        raise JournalError(f"refusing to overwrite export: {out}") from None
    finally:
        try:
            os.unlink(temp_name)
        except FileNotFoundError:
            pass
    print(json.dumps({"export": str(out), "records": len(payload["records"]),
                      "pending": report["pending_source_index0"],
                      "notice": report["notice"]}, ensure_ascii=False))
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("init", help="create a new, non-overwriting journal")
    p.add_argument("--manifest", required=True); p.add_argument("--journal", required=True)
    p.add_argument("--model", required=True); p.add_argument("--review-date", required=True)
    p.set_defaults(func=init)
    p = sub.add_parser("record", help="append one manifest-bound record JSON object")
    p.add_argument("--manifest", required=True); p.add_argument("--journal", required=True); p.add_argument("--record", required=True)
    p.set_defaults(func=record)
    p = sub.add_parser("status", help="report trusted, pending, and damaged records")
    p.add_argument("--manifest", required=True); p.add_argument("--journal", required=True)
    p.set_defaults(func=status)
    p = sub.add_parser("export", help="write a new 1.2 reviews JSON without overwriting")
    p.add_argument("--manifest", required=True); p.add_argument("--journal", required=True); p.add_argument("--out", required=True)
    p.set_defaults(func=export)
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (JournalError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
