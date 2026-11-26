#!/usr/bin/env python3
"""Read-only regression checks for the 2026-11-21 Ocean Piano measurement failure ledger."""
import argparse
import json
from pathlib import Path
import sys


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def count_unique_instances(rows):
    """Count canonical physical instances, not component/track rows."""
    return len({row["canonical_id"] for row in rows})


CELL_KEY = ("shot", "source_index0", "canonical_id")
EXCLUDED_STATES = {"offscreen", "fully_occluded", "not_applicable"}


def _cell_key(row, row_index):
    """A denominator/projection unit is exactly one shot-frame-canonical asset."""
    missing = [name for name in CELL_KEY
               if name not in row or row[name] is None or row[name] == ""]
    if missing:
        raise ValueError(f"row {row_index} missing required cell key(s): {', '.join(missing)}")
    shot, source_index0, canonical_id = (row[name] for name in CELL_KEY)
    if not isinstance(shot, str) or not shot.strip():
        raise ValueError(f"row {row_index} shot must be a non-empty string")
    if isinstance(source_index0, bool) or not isinstance(source_index0, int) or source_index0 < 0:
        raise ValueError(f"row {row_index} source_index0 must be a non-negative integer")
    if not isinstance(canonical_id, str) or not canonical_id.strip():
        raise ValueError(f"row {row_index} canonical_id must be a non-empty string")
    # Do not add anchor_id, part_id, track_id, or component_id: they are evidence
    # rows for the same cell, not additional coverage units.
    return (shot.strip(), source_index0, canonical_id.strip())


def _group_cells(rows):
    groups = {}
    for i, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError(f"row {i} must be an object")
        key = _cell_key(row, i)
        groups.setdefault(key, []).append(row)
    return groups


def _state(row):
    return str(row.get("state", "unknown")).strip().lower() or "unknown"


def _confirmed_exclusion_only(cell_rows):
    """Only fully evidenced exclusion-only cells leave the denominator."""
    return bool(cell_rows) and all(
        _state(row) in EXCLUDED_STATES and bool(row.get("independent_evidence"))
        for row in cell_rows
    )


def _has_exclusion_conflict(cell_rows):
    """Any exclusion label mixed with measured evidence fails closed."""
    states = {_state(row) for row in cell_rows}
    return bool(states & EXCLUDED_STATES) and "measured" in states


def eligible_denominator(rows):
    """Count unique cells; unknown stays in, only confirmed exclusion-only cells leave."""
    return sum(not _confirmed_exclusion_only(cell_rows)
               for cell_rows in _group_cells(rows).values())


def accepted_projection_count(rows):
    """Count unique measured cells once; conflict, unknown-only, or weak evidence gets no credit."""
    accepted = 0
    for cell_rows in _group_cells(rows).values():
        if _has_exclusion_conflict(cell_rows):
            continue
        if any(_state(row) == "measured"
               and bool(row.get("identity_checked"))
               and bool(row.get("source_evidence"))
               for row in cell_rows):
            accepted += 1
    return accepted


def _pair_key(pair, label, index):
    if not isinstance(pair, (list, tuple)) or len(pair) != 2:
        raise ValueError(f"{label}[{index}] must be a two-index pair")
    if any(isinstance(x, bool) or not isinstance(x, int) or x < 0 for x in pair):
        raise ValueError(f"{label}[{index}] source indices must be non-negative integers")
    return (pair[0], pair[1])


def _pair_set(pairs, label):
    return {_pair_key(pair, label, i) for i, pair in enumerate(pairs)}


def valid_admissible_pairs(pair_count, tested, visually_admissible, spatial_holdout):
    """Return unique directed pairs present in all three evidence sets.

    pair_count describes the enumerated sequence; it is never used as the
    successful-pair numerator. Exact duplicate directed pairs collapse to one.
    """
    if isinstance(pair_count, bool) or not isinstance(pair_count, int) or pair_count < 0:
        raise ValueError("pair_count must be a non-negative integer")
    tested_set = _pair_set(tested, "tested")
    visual_set = _pair_set(visually_admissible, "visually_admissible")
    holdout_set = _pair_set(spatial_holdout, "spatial_holdout")
    if pair_count < len(tested_set):
        raise ValueError("pair_count is smaller than the unique tested-pair set")
    return sorted(tested_set & visual_set & holdout_set)


def release_blocked(official_exit_code):
    return official_exit_code != 0


def q0_pass(state):
    return (state.get("official_as_exit") == 0 and state.get("technical_pass") is True
            and state.get("Q0_pass") is True)


def _must_raise_value_error(fn, *args):
    try:
        fn(*args)
    except ValueError:
        return
    raise AssertionError(f"expected {fn.__name__} to reject malformed input")


def test_fixtures():
    # Positive: repeated anchors and multiple parts are evidence rows for one cell.
    multi_anchor_parts = [
        {"shot": "S02", "source_index0": 131, "canonical_id": "lamp-A",
         "anchor_id": "top-edge", "part_id": "crystal", "state": "measured",
         "identity_checked": True, "source_evidence": True},
        {"shot": "S02", "source_index0": 131, "canonical_id": "lamp-A",
         "anchor_id": "pendant-tip", "part_id": "gold-pendant", "state": "measured",
         "identity_checked": True, "source_evidence": True},
        {"shot": "S02", "source_index0": 131, "canonical_id": "lamp-A",
         "anchor_id": "second-reviewer", "part_id": "crystal", "state": "measured",
         "identity_checked": True, "source_evidence": True},
    ]
    assert eligible_denominator(multi_anchor_parts) == 1
    assert accepted_projection_count(multi_anchor_parts) == 1

    # Positive: shot and source frame are part of the unit key; unknown remains.
    mixed_cells = [
        {"shot": "S01", "source_index0": 10, "canonical_id": "chair-A",
         "state": "measured", "identity_checked": True, "source_evidence": True},
        {"shot": "S01", "source_index0": 10, "canonical_id": "chair-A",
         "anchor_id": "second-anchor", "state": "measured", "identity_checked": True,
         "source_evidence": True},
        {"shot": "S01", "source_index0": 11, "canonical_id": "chair-A", "state": "unknown"},
        {"shot": "S02", "source_index0": 10, "canonical_id": "chair-A", "state": "unknown"},
        {"shot": "S01", "source_index0": 12, "canonical_id": "chair-A",
         "state": "offscreen", "independent_evidence": True},
        {"shot": "S01", "source_index0": 13, "canonical_id": "chair-A",
         "state": "offscreen", "independent_evidence": False},
    ]
    assert eligible_denominator(mixed_cells) == 4
    assert accepted_projection_count(mixed_cells) == 1

    # Fail closed: known offscreen + measured evidence for the same cell neither
    # removes that cell nor gives it numerator credit.
    contradictory = [
        {"shot": "S02", "source_index0": 175, "canonical_id": "lamp-B",
         "state": "offscreen", "independent_evidence": True},
        {"shot": "S02", "source_index0": 175, "canonical_id": "lamp-B",
         "anchor_id": "bright-edge", "state": "measured", "identity_checked": True,
         "source_evidence": True},
    ]
    assert eligible_denominator(contradictory) == 1
    assert accepted_projection_count(contradictory) == 0

    # Negative: missing any part of the unique cell key is rejected, never counted.
    valid_cell = {"shot": "S02", "source_index0": 1, "canonical_id": "chair-A",
                  "state": "unknown"}
    for missing_key in CELL_KEY:
        missing_cell_key = dict(valid_cell)
        del missing_cell_key[missing_key]
        _must_raise_value_error(eligible_denominator, [missing_cell_key])
        _must_raise_value_error(accepted_projection_count, [missing_cell_key])

    # Positive/negative: exact duplicate adjacent pairs across evidence sets collapse.
    duplicate_tested = [[202, 203], [202, 203], [203, 204]]
    duplicate_visual = [[202, 203], [202, 203]]
    duplicate_holdout = [[202, 203], [202, 203]]
    assert valid_admissible_pairs(39, duplicate_tested, duplicate_visual, duplicate_holdout) == [(202, 203)]
    assert len(valid_admissible_pairs(39, duplicate_tested, duplicate_visual, duplicate_holdout)) == 1
    # Duplicate evidence rows do not make pair_count=1 fail the consistency guard.
    assert valid_admissible_pairs(1, [[1, 2], [1, 2]], [[1, 2], [1, 2]],
                                  [[1, 2], [1, 2]]) == [(1, 2)]
    _must_raise_value_error(valid_admissible_pairs, 1, [[1, 2], [1, 2, 3]], [], [])
    _must_raise_value_error(valid_admissible_pairs, 1, [[True, 2]], [], [])
    _must_raise_value_error(valid_admissible_pairs, True, [[1, 2]], [], [])

    # A large pair enumeration is not a success count; a missing holdout fails.
    assert valid_admissible_pairs(39, [[202, 203]], [[202, 203]], []) == []
    assert valid_admissible_pairs(39, [[202, 203]], [[202, 203]], [[202, 203]]) == [(202, 203)]

    # Negative claim is rejected: overlap cannot be called independent holdout.
    def overlap_is_holdout(shared_frames, explicit_holdout):
        return bool(explicit_holdout) and not set(shared_frames).intersection(explicit_holdout)
    assert not overlap_is_holdout([174, 176, 178], [174, 176])
    assert overlap_is_holdout([174, 176], [180, 182])

    # Non-zero official validator exit always blocks.
    assert release_blocked(1) and not release_blocked(0)
    # Positive/negative state fixtures: input integrity cannot override failed Q0.
    assert q0_pass({"official_as_exit": 0, "technical_pass": True, "Q0_pass": True,
                    "input_integrity": "pass"})
    assert not q0_pass({"official_as_exit": 1, "technical_pass": False, "Q0_pass": False,
                        "input_integrity": "pass", "visual_pass": "pending_user_review"})


def run_project(project):
    v04 = project / "measurements-v04"
    v05 = project / "measurements-v05"
    overlap = load_json(v04 / "S02/result.json")["registered_overlap"]
    assert overlap["count"] == 9, "historical overlap count changed"
    assert overlap["same_frame_holdout_validation"] == "none; shared registered images/points are not independent checks."
    assert overlap["relative_focal_difference"] > 1.0

    adjacent = load_json(v05 / "S03/adjacent-mask-audit/result.json")
    summary = adjacent["results_summary"]
    assert adjacent["pair_count"] == 39
    assert summary["pairs_with_frame_specific_arch_seed_test"] == 10
    assert summary["visually_admissible_seed_pairs"] == [[202, 203]]
    assert summary["pairs_meeting_unchanged_spatial_holdout_rule"] == []
    assert valid_admissible_pairs(adjacent["pair_count"],
                                  summary["tested_pairs"],
                                  summary["visually_admissible_seed_pairs"],
                                  summary["pairs_meeting_unchanged_spatial_holdout_rule"]) == []

    chandelier_dir = v05 / "assets-S02/chandelier"
    lamp = load_json(chandelier_dir / "result.json")
    assert lamp["first_visible_directly_in_contact"] == 131
    assert lamp["last_visible_directly_in_contact"] == 164
    assert "f175" in lamp["not_same_instance_after_exit"]
    frame_rows = [json.loads(line) for line in (chandelier_dir / "per_frame.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    assert all("f175" in row.get("identity_note", "") for row in frame_rows)

    official = load_json(v05 / "reports/official-validator.json")
    q0 = load_json(v05 / "reports/q0-status.json")
    assert official["process_exit_code"] == 1
    assert release_blocked(official["process_exit_code"])
    assert official["release_allowed"] is False
    assert q0["Q0_pass"] is False and q0["technical_pass"] is False
    assert q0["input_integrity"] == "pass"
    assert q0["visual_pass"] == "pending_user_review"

    policy = load_json(v05 / "gate/policy-95.json")
    projection_rule = policy["criteria"]["projection"].lower()
    assert "unknown not removed or credited" in projection_rule
    print("PASS: denominator/pair dedup positive-negative fixtures + v04/v05 evidence snapshots")
    print("PASS: overlap=9 (not holdout); S03 pairs=39, seeds=10, admissible=1, spatial-holdout=0")
    print("PASS: S02 chandelier identity=131..164; f175 excluded")
    print("PASS: official as_validate exit=1 blocks; input integrity pass does not override Q0/visual state")
    print("PASS: cells dedupe by (shot,source_index0,canonical_id); unknown retained; contradictions fail closed")
    print("PASS: duplicate adjacent-pair evidence deduplicates; missing keys rejected")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, help="Ocean Piano project root; enables read-only evidence checks")
    args = parser.parse_args()
    if sys.flags.optimize:
        raise AssertionError("optimization mode disables assert-based checks; rerun without -O")
    test_fixtures()
    if args.project:
        run_project(args.project)
    else:
        print("PASS: positive/negative fixture checks (no project files read)")


if __name__ == "__main__":
    try:
        main()
    except (AssertionError, KeyError, ValueError, OSError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        raise SystemExit(1)
