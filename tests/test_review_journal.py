"""Tests for resumable, candidate-bound review progress staging."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "skill" / "bm-skills" / "tools" / "review_journal.py"


def call(*args):
    return subprocess.run([sys.executable, str(TOOL), *map(str, args)], capture_output=True,
                          text=True, encoding="utf-8", errors="replace")


def setup_case(tmp_path, gate="Q0_scene"):
    image = tmp_path / "comparison.png"
    image.write_bytes(b"immutable comparison evidence")
    digest = hashlib.sha256(image.read_bytes()).hexdigest()
    contract = {"protocol": "bm-ai-frame-review/1.2", "candidate_id": "candidate-A",
                "scene_signature": "b" * 64}
    if gate == "Q1_character":
        contract.update(actor_scope={"actors": ["actor-1"]}, actor_scope_sha256="a" * 64)
    manifest = {"protocol": "bm-frame-review-manifest/1.0", "gate": gate,
                "review_contract": contract, "frames": [
                    {"source_index0": 0, "frame_number1": 1, "shot_id": "S1",
                     "comparison_image": image.name, "comparison_sha256": digest},
                    {"source_index0": 1, "frame_number1": 2, "shot_id": "S1",
                     "comparison_image": image.name, "comparison_sha256": digest},
                ]}
    mp = tmp_path / "manifest.json"
    mp.write_text(json.dumps(manifest), encoding="utf-8")
    journal = tmp_path / "review.jsonl"
    return mp, journal, image, digest


def init(mp, journal, gate="Q0_scene"):
    return call("init", "--manifest", mp, "--journal", journal, "--model", "vision-model",
                "--review-date", "2026-11-23")


def write_record(tmp_path, idx=0, digest=None, shot="S1"):
    item = {"source_index0": idx, "frame_number1": idx + 1, "shot_id": shot,
            "comparison_sha256": digest or ""}
    path = tmp_path / f"record-{idx}.json"
    path.write_text(json.dumps(item), encoding="utf-8")
    return path


def add_record(mp, journal, record_path):
    return call("record", "--manifest", mp, "--journal", journal, "--record", record_path)


def test_progress_resume_export_and_no_overwrite(tmp_path):
    mp, journal, _, image_hash = setup_case(tmp_path)
    assert init(mp, journal).returncode == 0
    rec = write_record(tmp_path, digest=image_hash)
    assert add_record(mp, journal, rec).returncode == 0
    first = json.loads(call("status", "--manifest", mp, "--journal", journal).stdout)
    assert first["trusted_entries"] == [0]
    assert first["pending_source_index0"] == [1]
    assert "does not prove visual inspection" in first["notice"]
    rec1 = write_record(tmp_path, idx=1, digest=image_hash)
    assert add_record(mp, journal, rec1).returncode == 0
    exported = tmp_path / "reviews.json"
    result = call("export", "--manifest", mp, "--journal", journal, "--out", exported)
    assert result.returncode == 0, result.stderr
    data = json.loads(exported.read_text(encoding="utf-8"))
    assert data["protocol"] == "bm-ai-frame-review/1.2"
    assert len(data["manifest_sha256"]) == 64 and len(data["records"]) == 2
    assert call("export", "--manifest", mp, "--journal", journal, "--out", exported).returncode == 2


def test_rejects_old_prepare_without_review_contract_and_q1_without_actor_scope(tmp_path):
    mp, journal, _, _ = setup_case(tmp_path)
    data = json.loads(mp.read_text(encoding="utf-8")); del data["review_contract"]
    mp.write_text(json.dumps(data), encoding="utf-8")
    result = init(mp, journal)
    assert result.returncode == 2 and "re-prepare" in result.stderr
    q1_dir = tmp_path / "q1"
    q1_dir.mkdir()
    mp, journal, _, _ = setup_case(q1_dir, gate="Q1_character")
    data = json.loads(mp.read_text(encoding="utf-8")); del data["review_contract"]["actor_scope"]
    mp.write_text(json.dumps(data), encoding="utf-8")
    assert "actor_scope" in init(mp, journal).stderr


def test_rejects_missing_frame_wrong_image_hash_and_duplicate(tmp_path):
    mp, journal, _, image_hash = setup_case(tmp_path)
    assert init(mp, journal).returncode == 0
    assert "not in the manifest" in add_record(mp, journal, write_record(tmp_path, idx=8, digest=image_hash)).stderr
    assert "binding differs" in add_record(mp, journal, write_record(tmp_path, digest="0" * 64)).stderr
    rec = write_record(tmp_path, digest=image_hash)
    assert add_record(mp, journal, rec).returncode == 0
    assert "duplicate" in add_record(mp, journal, rec).stderr


def test_status_reports_modified_image_and_corrupt_or_interrupted_tail(tmp_path):
    mp, journal, image, image_hash = setup_case(tmp_path)
    assert init(mp, journal).returncode == 0
    rec = write_record(tmp_path, digest=image_hash)
    assert add_record(mp, journal, rec).returncode == 0
    image.write_bytes(b"replaced evidence")
    report = json.loads(call("status", "--manifest", mp, "--journal", journal).stdout)
    assert report["trusted_count"] == 0
    assert "modified" in report["bad_entries"][0]["reason"]
    with journal.open("ab") as stream:
        stream.write(b'{"event":"record","record":')
    report = json.loads(call("status", "--manifest", mp, "--journal", journal).stdout)
    assert any("corrupt journal entry" in row["reason"] for row in report["bad_entries"])
    assert "damaged data" in add_record(mp, journal, rec).stderr


def test_candidate_change_is_reported_stale_and_resume_is_refused(tmp_path):
    mp, journal, _, image_hash = setup_case(tmp_path)
    assert init(mp, journal).returncode == 0
    rec = write_record(tmp_path, digest=image_hash)
    assert add_record(mp, journal, rec).returncode == 0
    data = json.loads(mp.read_text(encoding="utf-8")); data["review_contract"]["candidate_id"] = "candidate-B"
    mp.write_text(json.dumps(data), encoding="utf-8")
    report = json.loads(call("status", "--manifest", mp, "--journal", journal).stdout)
    assert report["candidate_changed"] is True and report["trusted_count"] == 0
    assert "candidate manifest changed" in add_record(mp, journal, rec).stderr


def test_init_never_overwrites_existing_journal(tmp_path):
    mp, journal, _, _ = setup_case(tmp_path)
    assert init(mp, journal).returncode == 0
    before = journal.read_bytes()
    assert init(mp, journal).returncode == 2
    assert journal.read_bytes() == before


def test_existing_final_validator_does_not_accept_protocol_12(tmp_path):
    validator = ROOT / "skill" / "bm-skills" / "tools" / "frame_review.py"
    manifest = tmp_path / "manifest.json"
    manifest_data = {"protocol": "bm-ai-frame-review/1.0", "gate": "Q0_scene",
                     "review_contract": {"protocol": "bm-ai-frame-review/1.2"}}
    manifest.write_text(json.dumps(manifest_data), encoding="utf-8")
    reviews = tmp_path / "reviews.json"
    reviews.write_text(json.dumps({"protocol": "bm-ai-frame-review/1.2", "gate": "Q0_scene",
                                   "manifest_sha256": hashlib.sha256(manifest.read_bytes()).hexdigest(),
                                   "reviewer": {"model": "m", "review_date": "2026-11-23",
                                                "prompt_version": "bm-ai-frame-review/1.2"},
                                   "records": []}), encoding="utf-8")
    result = subprocess.run([sys.executable, str(validator), "validate", "--manifest", str(manifest),
                             "--reviews", str(reviews)], capture_output=True, text=True,
                            encoding="utf-8", errors="replace")
    assert result.returncode == 2 and "source_video is missing" in result.stdout
