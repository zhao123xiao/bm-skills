import contextlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "skill/bm-skills/tools/shot_handoff.py"
spec = importlib.util.spec_from_file_location("shot_handoff", SCRIPT)
shot_handoff = importlib.util.module_from_spec(spec)
spec.loader.exec_module(shot_handoff)


def receipt(gate, **overrides):
    value = {
        "protocol": "bm-ai-frame-review/1.2",
        "candidate_id": "shot-a-v2",
        "scene_signature": "a" * 64,
        "review_gate": gate,
        "hard_block": False,
        "candidate_evidence_status": "verified",
        "record_validation": "passed",
        "formal_eligibility": "eligible",
        "scene_state_file_sha256": "4" * 64,
        "verdict": "pass_within_tolerance",
        "coverage": 1.0,
        "frames_expected": 10,
        "frames_reviewed": 10,
        "source_video_sha256": "b" * 64,
        "shots_sha256": "1" * 64,
        "whitebox_video_sha256": ("c" if gate == "Q0" else "d") * 64,
        "manifest_sha256": ("e" if gate == "Q0" else "f") * 64,
    }
    if gate == "Q1":
        value["actor_scope_sha256"] = "9" * 64
    value.update(overrides)
    return value


def base_shot():
    return {
        "shot_id": "S01",
        "frames_expected": 10,
        "m0": {"status": "in_progress", "blockers": [{"id": "M0-1", "resolved": False, "blocks": ["camera"]}]},
        "tasks": [
            {"id": "camera", "owner": "scene"},
            {"id": "layout", "owner": "scene", "depends_on": ["camera"]},
            {"id": "prop", "owner": "prop"},
        ],
        "candidates": [{
            "candidate_id": "shot-a-v2", "kind": "formal",
            "parent_project": "scene-v2.blend", "scene_file": "shot-a.blend",
            "camera_id": "Camera", "scene_signature": "a" * 64,
            "review_render_sha256": {"Q0": "c" * 64, "Q1": "d" * 64},
            "actors": ["CHAR-A", "CHAR-B"],
            "receipts": {"Q0": receipt("Q0"), "Q1": receipt("Q1")},
        }],
    }


def input_data(shot):
    return {"source_video_sha256": "b" * 64, "shots_sha256": "1" * 64,
            "shots": [shot]}


class ShotHandoffTests(unittest.TestCase):
    def test_m0_freezes_only_named_work_and_dependencies(self):
        result = shot_handoff.summarize(input_data(base_shot()))["shots"][0]
        self.assertEqual(result["frozen_task_ids"], ["camera", "layout"])
        self.assertEqual(result["tasks"][2]["state"], "dispatchable")
        self.assertFalse(result["candidates"][0]["formal_eligible"])

    def test_unsealed_historical_receipt_cannot_promote_a_candidate(self):
        shot=base_shot(); shot['m0']={'status':'ready','blockers':[]}
        shot['candidates'][0]['receipts']['Q0'].pop('candidate_evidence_status')
        shot['candidates'][0]['receipts']['Q0'].pop('record_validation')
        shot['candidates'][0]['receipts']['Q0'].pop('formal_eligibility')
        c=shot_handoff.summarize(input_data(shot))['shots'][0]['candidates'][0]
        self.assertFalse(c['formal_eligible']); self.assertTrue(any('verified scene' in x for x in c['issues']['Q0']))

    def test_160_receipt_shape_remains_compatible(self):
        shot=base_shot(); shot['m0']['status']='ready'; shot['m0']['blockers'][0]['resolved']=True
        for gate in ('Q0','Q1'):
            r=shot['candidates'][0]['receipts'][gate]
            r.pop('record_validation'); r.pop('candidate_evidence_status'); r.pop('formal_eligibility')
            r['candidate_evidence_verified']=True
        c=shot_handoff.summarize(input_data(shot))['shots'][0]['candidates'][0]
        self.assertTrue(c['formal_eligible'], c['issues'])

    def test_explicit_new_ineligible_blocks_pass_shaped_receipt(self):
        shot=base_shot(); shot['m0']['status']='ready'; shot['m0']['blockers'][0]['resolved']=True
        shot['candidates'][0]['receipts']['Q0']['formal_eligibility']='ineligible'
        c=shot_handoff.summarize(input_data(shot))['shots'][0]['candidates'][0]
        self.assertFalse(c['formal_eligible'])
        self.assertIn('Q0 formal_eligibility is explicitly ineligible', c['issues']['Q0'])

    def test_conflicting_old_and_new_verification_can_never_promote(self):
        shot = base_shot()
        shot['m0'] = {'status': 'ready', 'blockers': []}
        for old, new in ((False, 'verified'), (True, 'unverified')):
            with self.subTest(old=old, new=new):
                shot['candidates'][0]['receipts']['Q0'].update(
                    candidate_evidence_verified=old, candidate_evidence_status=new)
                result = shot_handoff.summarize(input_data(shot))['shots'][0]['candidates'][0]
                self.assertFalse(result['formal_eligible'])
                self.assertTrue(any('candidate evidence' in item for item in result['issues']['Q0']))

    def test_matching_formal_gates_allow_distinct_renders(self):
        shot = base_shot()
        shot["m0"]["status"] = "ready"
        shot["m0"]["blockers"][0]["resolved"] = True
        result = shot_handoff.summarize(input_data(shot))["shots"][0]["candidates"][0]
        self.assertTrue(result["formal_eligible"], result["issues"])
        self.assertEqual(result["issues"]["Q0"], [])
        self.assertEqual(result["issues"]["Q1"], [])

    def test_formal_requires_resolved_m0_and_matching_shared_signature(self):
        shot = base_shot()
        shot["m0"]["status"] = "ready"
        shot["m0"]["blockers"][0]["resolved"] = True
        candidate = shot["candidates"][0]
        candidate["receipts"]["Q0"]["scene_signature"] = "e" * 64
        result = shot_handoff.summarize(input_data(shot))["shots"][0]["candidates"][0]
        self.assertFalse(result["formal_eligible"])
        self.assertIn("Q0/Q1 scene_signature differs", result["issues"]["Q1"])

    def test_legacy_receipts_are_visible_but_never_formal(self):
        shot = base_shot()
        shot["m0"]["status"] = "ready"
        shot["m0"]["blockers"][0]["resolved"] = True
        shot["candidates"][0]["receipts"] = {
            "Q0": {"review_gate": "Q0", "verdict": "pass_within_tolerance", "hard_block": False},
            "Q1": {"review_gate": "Q1", "verdict": "pass_within_tolerance", "hard_block": False},
        }
        candidate = shot_handoff.summarize(input_data(shot))["shots"][0]["candidates"][0]
        self.assertFalse(candidate["formal_eligible"])
        self.assertIn("legacy", candidate["issues"]["Q0"][0])

    def test_only_v12_receipts_with_all_required_hashes_are_formal(self):
        shot = base_shot()
        shot["m0"]["status"] = "ready"
        shot["m0"]["blockers"][0]["resolved"] = True
        q1 = shot["candidates"][0]["receipts"]["Q1"]
        q1["protocol"] = "bm-ai-frame-review/1.1"
        q1.pop("manifest_sha256")
        candidate = shot_handoff.summarize(input_data(shot))["shots"][0]["candidates"][0]
        self.assertFalse(candidate["formal_eligible"])
        self.assertIn("legacy", candidate["issues"]["Q1"][0])

    def test_legacy_verdict_is_not_a_v12_pass(self):
        shot = base_shot()
        shot["m0"]["status"] = "ready"
        shot["m0"]["blockers"][0]["resolved"] = True
        shot["candidates"][0]["receipts"]["Q1"]["verdict"] = "ai_frame_review_pass"
        candidate = shot_handoff.summarize(input_data(shot))["shots"][0]["candidates"][0]
        self.assertFalse(candidate["formal_eligible"])
        self.assertIn("Q1 verdict is not an accepted pass", candidate["issues"]["Q1"])

    def test_pair_requires_matching_source_and_frame_coverage(self):
        shot = base_shot()
        shot["m0"]["status"] = "ready"
        shot["m0"]["blockers"][0]["resolved"] = True
        q1 = shot["candidates"][0]["receipts"]["Q1"]
        q1["source_video_sha256"] = "7" * 64
        q1["frames_expected"] = q1["frames_reviewed"] = 9
        candidate = shot_handoff.summarize(input_data(shot))["shots"][0]["candidates"][0]
        self.assertFalse(candidate["formal_eligible"])
        self.assertIn("Q0/Q1 source_video_sha256 differs", candidate["issues"]["Q1"])
        self.assertIn("Q0/Q1 frames_expected differs", candidate["issues"]["Q1"])

    def test_formal_requires_explicit_m0_ready(self):
        shot = base_shot()
        shot["m0"].pop("status")
        shot["m0"]["blockers"][0]["resolved"] = True
        result = shot_handoff.summarize(input_data(shot))["shots"][0]
        self.assertFalse(result["candidates"][0]["formal_eligible"])
        self.assertEqual(result["m0"], "unknown")

    def test_registered_render_shots_hash_and_frame_count_must_match(self):
        shot = base_shot()
        shot["m0"]["status"] = "ready"
        shot["m0"]["blockers"][0]["resolved"] = True
        shot["candidates"][0]["review_render_sha256"]["Q0"] = "8" * 64
        data = input_data(shot)
        data["shots_sha256"] = "2" * 64
        candidate = shot_handoff.summarize(data)["shots"][0]["candidates"][0]
        self.assertFalse(candidate["formal_eligible"])
        self.assertTrue(any("shots_sha256" in issue for issue in candidate["issues"]["Q0"]))
        self.assertIn("Q0 whitebox_video_sha256 differs from candidate review render", candidate["issues"]["Q0"])

        shot["candidates"][0]["review_render_sha256"]["Q0"] = "c" * 64
        shot["frames_expected"] = 11
        candidate = shot_handoff.summarize(input_data(shot))["shots"][0]["candidates"][0]
        self.assertFalse(candidate["formal_eligible"])
        self.assertIn("Q0 frames_expected differs from shot", candidate["issues"]["Q0"])

    def test_repair_routes_by_gate_and_actor_scope(self):
        shot = base_shot()
        shot["m0"]["status"] = "ready"
        shot["candidates"][0]["receipts"]["Q1"] = receipt(
            "Q1", verdict="needs_repair", actor_scope_sha256="8" * 64)
        candidate = shot_handoff.summarize(input_data(shot))["shots"][0]["candidates"][0]
        self.assertEqual(candidate["repair_routes"], [
            {"gate": "Q1", "to": "character", "scope": "8" * 64}])

    def test_exit_code_is_not_a_receipt_and_incomplete_coverage_blocks(self):
        shot = base_shot()
        shot["m0"]["status"] = "ready"
        shot["m0"]["blockers"][0]["resolved"] = True
        shot["candidates"][0]["receipts"]["Q1"] = receipt("Q1", frames_reviewed=9)
        shot["candidates"][0]["exit_code"] = 0
        candidate = shot_handoff.summarize(input_data(shot))["shots"][0]["candidates"][0]
        self.assertFalse(candidate["formal_eligible"])
        self.assertTrue(any("coverage" in issue for issue in candidate["issues"]["Q1"]))

    def test_cli_writes_only_stdout_and_does_not_mutate_input(self):
        shot = base_shot()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "handoff.json"
            original = json.dumps(input_data(shot))
            path.write_text(original, encoding="utf-8")
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(shot_handoff.main([str(path)]), 0)
            self.assertEqual(json.loads(output.getvalue())["protocol"], "bm-shot-handoff/1.0")
            self.assertEqual(path.read_text(encoding="utf-8"), original)

    def test_strict_candidate_returns_three_for_selected_candidate_only(self):
        shot=base_shot(); shot['m0']['status']='ready'; shot['m0']['blockers'][0]['resolved']=True
        other=dict(shot['candidates'][0]); other['candidate_id']='other'
        other['receipts']=dict(shot['candidates'][0]['receipts'])
        other['receipts']['Q0']=receipt('Q0', formal_eligibility='ineligible')
        shot['candidates'].append(other)
        data=input_data(shot)
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'handoff.json'; path.write_text(json.dumps(data),encoding='utf-8')
            output=io.StringIO()
            with contextlib.redirect_stdout(output):
                code=shot_handoff.main([str(path),'--strict-candidate','S01','shot-a-v2'])
            self.assertEqual(code,0)
            with contextlib.redirect_stdout(io.StringIO()):
                code=shot_handoff.main([str(path),'--strict-candidate','S01','other'])
            self.assertEqual(code,3)

    def test_receipts_can_be_loaded_from_separate_json_files(self):
        shot = base_shot()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for gate in ("Q0", "Q1"):
                receipt_path = root / f"{gate}.json"
                receipt_path.write_text(json.dumps(receipt(gate)), encoding="utf-8")
                shot["candidates"][0]["receipts"][gate] = f"{gate}.json"
            shot["m0"]["status"] = "ready"
            input_path = root / "handoff.json"
            input_path.write_text(json.dumps(input_data(shot)), encoding="utf-8")
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(shot_handoff.main([str(input_path)]), 0)
            candidate = json.loads(output.getvalue())["shots"][0]["candidates"][0]
            self.assertTrue(candidate["formal_eligible"], candidate["issues"])

    def test_parent_candidate_receipt_reuse_requires_same_scene_signature(self):
        shot = base_shot()
        shot["m0"]["status"] = "ready"
        shot["m0"]["blockers"][0]["resolved"] = True
        parent = dict(shot["candidates"][0])
        parent["candidate_id"] = "shot-a-v1"
        parent["kind"] = "preview"
        parent["receipts"] = {}
        child = shot["candidates"][0]
        child["parent_candidate_id"] = "shot-a-v1"
        child["receipts"]["Q0"]["candidate_id"] = "shot-a-v1"
        shot["candidates"].insert(0, parent)
        candidate = shot_handoff.summarize(input_data(shot))["shots"][0]["candidates"][1]
        self.assertTrue(candidate["formal_eligible"], candidate["issues"])

        child["receipts"]["Q1"]["candidate_id"] = "shot-a-v1"
        candidate = shot_handoff.summarize(input_data(shot))["shots"][0]["candidates"][1]
        self.assertFalse(candidate["formal_eligible"])
        self.assertTrue(any("Q1 candidate_id" in issue for issue in candidate["issues"]["Q1"]))

        parent["scene_signature"] = "7" * 64
        candidate = shot_handoff.summarize(input_data(shot))["shots"][0]["candidates"][1]
        self.assertFalse(candidate["formal_eligible"])
        self.assertTrue(any("candidate_id" in issue for issue in candidate["issues"]["Q0"]))


if __name__ == "__main__":
    unittest.main()
