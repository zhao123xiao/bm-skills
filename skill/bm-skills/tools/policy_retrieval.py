#!/usr/bin/env python3
"""Fail-closed validator for a project's semantic policy retrieval receipt.

The tool does not call a knowledge base. The host Agent performs semantic
retrieval and model synthesis, then this validator checks the bounded receipt.
No fixed document ID is required or accepted as a global policy setting.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
from pathlib import Path

SHA256 = re.compile(r"^[0-9a-fA-F]{64}$")


def validate(data: dict) -> dict:
    if data.get("protocol") != "bm-policy-retrieval/1":
        raise ValueError("unsupported policy retrieval protocol")
    if data.get("retrieval_state") not in {"complete", "partial", "unavailable"}:
        raise ValueError("retrieval_state must be explicit")
    topics = data.get("query_topics")
    if not isinstance(topics, list) or not topics or not all(isinstance(x, str) and x.strip() for x in topics):
        raise ValueError("query_topics must be a non-empty string array")
    if not isinstance(data.get("retrieved_at"), str) or not data["retrieved_at"].strip():
        raise ValueError("retrieved_at is required")
    hashes = data.get("retrieval_summary_hashes")
    if not isinstance(hashes, list) or not all(SHA256.fullmatch(str(x)) for x in hashes):
        raise ValueError("retrieval_summary_hashes must be SHA-256 values when present")
    if data["retrieval_state"] == "complete" and not hashes:
        raise ValueError("complete retrieval requires result summary hashes")
    synthesis = data.get("synthesis")
    if not isinstance(synthesis, list):
        raise ValueError("synthesis must be an array")
    if data["retrieval_state"] == "complete" and not synthesis:
        raise ValueError("complete retrieval requires a synthesis")
    if data["retrieval_state"] != "complete" and not data.get("unknowns"):
        raise ValueError("partial or unavailable retrieval requires explicit unknowns")
    needs_user = False
    for row in synthesis:
        if not isinstance(row, dict) or not isinstance(row.get("topic"), str) or not row["topic"].strip():
            raise ValueError("each synthesis row requires topic")
        if row.get("applicability") not in {"current project", "unknown", "project profile", "not applicable"}:
            raise ValueError("synthesis applicability must be explicit")
        if not isinstance(row.get("decision"), str) or not row["decision"].strip():
            raise ValueError("synthesis decision is required")
        for key in ("conflicts", "assumptions"):
            if not isinstance(row.get(key, []), list):
                raise ValueError(f"{key} must be an array")
        conflicts = row.get("conflicts", [])
        if not all(isinstance(item, str) and item.strip() for item in conflicts):
            raise ValueError("conflicts must contain non-empty descriptions")
        if not isinstance(row.get("user_decision_required"), bool):
            raise ValueError("user_decision_required must be explicit")
        if conflicts and row["applicability"] != "unknown":
            raise ValueError("conflicts must leave applicability unknown")
        if row["applicability"] == "unknown" or conflicts:
            if not row["user_decision_required"]:
                raise ValueError("unknown applicability or conflicts must stop and ask the user")
        needs_user = needs_user or row["user_decision_required"]
    unknowns = data.get("unknowns", [])
    if not isinstance(unknowns, list) or not all(isinstance(item, str) and item.strip() for item in unknowns):
        raise ValueError("unknowns must be an array of non-empty descriptions")
    if needs_user and not unknowns:
        raise ValueError("unresolved policy decisions require explicit unknowns")
    if data.get("visual_pass") != "user_only":
        raise ValueError("policy retrieval cannot assign visual_pass")
    blocked = needs_user or bool(unknowns) or data["retrieval_state"] != "complete"
    return {"protocol": data["protocol"], "topics": len(topics), "synthesis": len(synthesis),
            "valid": True, "blocked_for_user_decision": blocked, "user_decision_required": needs_user or bool(unknowns)}


def validate_formal_binding(data: dict, source_sha256: str, shots_sha256: str, gate: str) -> dict:
    """Validate a temporary synthesis receipt bound to this exact source and shot map."""
    summary = validate(data)
    binding = data.get("project_binding")
    if not isinstance(binding, dict) or binding.get("source_video_sha256") != source_sha256 or binding.get("shots_sha256") != shots_sha256:
        raise ValueError("policy receipt source/shots identity does not match this candidate")
    gates = data.get("gate_decisions")
    if not isinstance(gates, list):
        raise ValueError("formal policy receipt requires gate_decisions")
    matching = [row for row in gates if isinstance(row, dict) and row.get("gate") == gate]
    if len(matching) != 1:
        raise ValueError(f"policy receipt must contain exactly one {gate} decision")
    decision = matching[0]
    if decision.get("applicability") not in {"current project", "unknown", "project profile", "not applicable"}:
        raise ValueError("gate decision applicability must be explicit")
    if not isinstance(decision.get("decision"), str) or not decision["decision"].strip():
        raise ValueError("gate decision requires a synthesis summary")
    conflicts = decision.get("conflicts")
    if not isinstance(conflicts, list) or not all(isinstance(item, str) and item.strip() for item in conflicts):
        raise ValueError("gate conflicts must be an array of non-empty descriptions")
    if not isinstance(decision.get("user_decision_required"), bool):
        raise ValueError("gate decision must explicitly state whether user input is required")
    if conflicts and decision["applicability"] != "unknown":
        raise ValueError("gate conflicts must leave applicability unknown")
    if (decision.get("applicability") == "unknown" or conflicts) and not decision["user_decision_required"]:
        raise ValueError("unknown or conflicting gate rules must stop and ask the user")
    if decision.get("applicability") == "unknown" or conflicts or decision.get("user_decision_required") is True:
        summary["blocked_for_user_decision"] = True
    if decision.get("applicability") != "current project":
        summary["blocked_for_user_decision"] = True
    tolerances = decision.get("relative_tolerances", [])
    if not isinstance(tolerances, list):
        raise ValueError("relative_tolerances must be an array")
    names = set()
    for row in tolerances:
        if not isinstance(row, dict) or not all(isinstance(row.get(k), str) and row[k].strip() for k in ("name", "unit", "basis")):
            raise ValueError("each relative tolerance requires name, unit, and basis")
        if row["name"] in names:
            raise ValueError("relative tolerance names must be unique within a gate")
        names.add(row["name"])
        value = row.get("tolerance_pct")
        if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value) or not 0 <= value <= 100:
            raise ValueError(f"invalid tolerance_pct for {row['name']}")
    return summary


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", type=Path)
    args = parser.parse_args(argv)
    try:
        data = json.loads(args.receipt.read_text(encoding="utf-8"))
        print(json.dumps(validate(data), ensure_ascii=False))
        return 0
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"FAIL {exc}")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
