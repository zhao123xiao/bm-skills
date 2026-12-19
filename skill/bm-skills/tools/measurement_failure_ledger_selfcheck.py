#!/usr/bin/env python3
"""Read-only regression checks for generic measurement evidence."""
import argparse
import sys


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
        {"shot": "S02", "source_index0": 2, "canonical_id": "lamp-A",
         "anchor_id": "top-edge", "part_id": "crystal", "state": "measured",
         "identity_checked": True, "source_evidence": True},
        {"shot": "S02", "source_index0": 2, "canonical_id": "lamp-A",
         "anchor_id": "pendant-tip", "part_id": "gold-pendant", "state": "measured",
         "identity_checked": True, "source_evidence": True},
        {"shot": "S02", "source_index0": 2, "canonical_id": "lamp-A",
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
        {"shot": "S02", "source_index0": 3, "canonical_id": "lamp-B",
         "state": "offscreen", "independent_evidence": True},
        {"shot": "S02", "source_index0": 3, "canonical_id": "lamp-B",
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
    duplicate_tested = [[4, 5], [4, 5], [5, 6]]
    duplicate_visual = [[4, 5], [4, 5]]
    duplicate_holdout = [[4, 5], [4, 5]]
    assert valid_admissible_pairs(12, duplicate_tested, duplicate_visual, duplicate_holdout) == [(4, 5)]
    assert len(valid_admissible_pairs(12, duplicate_tested, duplicate_visual, duplicate_holdout)) == 1
    # Duplicate evidence rows do not make pair_count=1 fail the consistency guard.
    assert valid_admissible_pairs(1, [[1, 2], [1, 2]], [[1, 2], [1, 2]],
                                  [[1, 2], [1, 2]]) == [(1, 2)]
    _must_raise_value_error(valid_admissible_pairs, 1, [[1, 2], [1, 2, 3]], [], [])
    _must_raise_value_error(valid_admissible_pairs, 1, [[True, 2]], [], [])
    _must_raise_value_error(valid_admissible_pairs, True, [[1, 2]], [], [])

    # A large pair enumeration is not a success count; a missing holdout fails.
    assert valid_admissible_pairs(12, [[4, 5]], [[4, 5]], []) == []
    assert valid_admissible_pairs(12, [[4, 5]], [[4, 5]], [[4, 5]]) == [(4, 5)]

    # Negative claim is rejected: overlap cannot be called independent holdout.
    def overlap_is_holdout(shared_frames, explicit_holdout):
        return bool(explicit_holdout) and not set(shared_frames).intersection(explicit_holdout)
    assert not overlap_is_holdout([7, 8, 9], [7, 8])
    assert overlap_is_holdout([7, 8], [10, 11])

    # Non-zero official validator exit always blocks.
    assert release_blocked(1) and not release_blocked(0)
    # Positive/negative state fixtures: input integrity cannot override failed Q0.
    assert q0_pass({"official_as_exit": 0, "technical_pass": True, "Q0_pass": True,
                    "input_integrity": "pass"})
    assert not q0_pass({"official_as_exit": 1, "technical_pass": False, "Q0_pass": False,
                        "input_integrity": "pass", "visual_pass": "pending_user_review"})


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    if sys.flags.optimize:
        raise AssertionError("optimization mode disables assert-based checks; rerun without -O")
    test_fixtures()
    print("PASS: positive/negative fixture checks (no project files read)")


if __name__ == "__main__":
    try:
        main()
    except (AssertionError, KeyError, ValueError, OSError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        raise SystemExit(1)
