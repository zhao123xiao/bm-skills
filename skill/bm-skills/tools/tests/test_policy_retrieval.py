import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from policy_retrieval import validate, validate_formal_binding


class PolicyRetrievalTests(unittest.TestCase):
    def receipt(self):
        return {
            "protocol": "bm-policy-retrieval/1",
            "retrieval_state": "complete",
            "query_topics": ["lighting threshold"],
            "retrieved_at": "2026-12-19T00:00:00Z",
            "retrieval_summary_hashes": ["a" * 64],
            "synthesis": [{"topic": "lighting threshold", "applicability": "unknown",
                           "decision": "measure only until the project provides a threshold",
                           "conflicts": [], "assumptions": [], "user_decision_required": True}],
            "unknowns": ["threshold source"],
            "visual_pass": "user_only",
        }


    def formal_receipt(self):
        value = self.receipt()
        value.update(retrieval_state="complete", unknowns=[], synthesis=[{
            "topic":"Q0 tolerance", "applicability":"current project", "decision":"temporary rule",
            "conflicts":[], "assumptions":[], "user_decision_required":False}],
            project_binding={"source_video_sha256":"a"*64,"shots_sha256":"b"*64},
            gate_decisions=[{"gate":"Q0_scene","applicability":"current project","decision":"per metric",
                "conflicts":[],"user_decision_required":False,"relative_tolerances":[
                    {"name":"camera distance","tolerance_pct":3.25,"unit":"m","basis":"current project retrieval"}]}])
        return value

    def test_formal_gate_receipt_binds_candidate_and_named_tolerance(self):
        value = self.formal_receipt()
        from jsonschema import Draft202012Validator, FormatChecker
        schema_path = Path(__file__).resolve().parents[2] / "schemas/policy-retrieval-receipt.schema.json"
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
        self.assertEqual(list(Draft202012Validator(schema, format_checker=FormatChecker()).iter_errors(value)), [])
        result = validate_formal_binding(value, "a"*64, "b"*64, "Q0_scene")
        self.assertFalse(result["blocked_for_user_decision"])
        with self.assertRaisesRegex(ValueError, "identity does not match"):
            validate_formal_binding(value, "c"*64, "b"*64, "Q0_scene")
        value["gate_decisions"][0]["relative_tolerances"][0]["basis"] = ""
        with self.assertRaisesRegex(ValueError, "name, unit, and basis"):
            validate_formal_binding(value, "a"*64, "b"*64, "Q0_scene")

    def test_formal_gate_conflict_requires_unknown_and_user_decision(self):
        value = self.formal_receipt()
        row = value["gate_decisions"][0]
        row.update(applicability="unknown", conflicts=["rules disagree"], user_decision_required=True)
        value["unknowns"] = ["resolve Q0 rule"]
        self.assertTrue(validate_formal_binding(value, "a"*64, "b"*64, "Q0_scene")["blocked_for_user_decision"])
        row["user_decision_required"] = False
        with self.assertRaisesRegex(ValueError, "must stop and ask"):
            validate_formal_binding(value, "a"*64, "b"*64, "Q0_scene")

    def test_valid_receipt_with_unknown_is_blocked_for_user_decision(self):
        result = validate(self.receipt())
        self.assertTrue(result["valid"])
        self.assertTrue(result["blocked_for_user_decision"])

    def test_fixed_document_id_is_not_required(self):
        value = self.receipt()
        value["synthesis"][0].pop("document_id", None)
        value["synthesis"][0]["decision"] = "temporary semantic synthesis without a global document id"
        self.assertTrue(validate(value)["valid"])

    def test_conflict_must_be_unknown_and_ask_user(self):
        value = self.receipt()
        row = value["synthesis"][0]
        row.update(applicability="current project", conflicts=["retrieved rules disagree"],
                   user_decision_required=True)
        with self.assertRaisesRegex(ValueError, "conflicts must leave applicability unknown"):
            validate(value)

    def test_unknown_without_user_question_is_rejected(self):
        value = self.receipt()
        value["synthesis"][0]["user_decision_required"] = False
        with self.assertRaisesRegex(ValueError, "must stop and ask"):
            validate(value)

    def test_user_decision_without_unknown_description_is_rejected(self):
        value = self.receipt()
        value["unknowns"] = []
        with self.assertRaisesRegex(ValueError, "explicit unknowns"):
            validate(value)

    def test_project_decision_docs_do_not_contain_project_thresholds(self):
        docs = Path(__file__).resolve().parents[2] / "references"
        for name in ("decision-register.md", "pitfalls.md", "project-decisions-20261209.md", "knowledge-governance.md", "policy-retrieval.md"):
            text = (docs / name).read_text(encoding="utf-8")
            for token in ("0.73", "0.78", "≤5%", "5.00%", "#D63E3E", "#2E6BD8"):
                self.assertNotIn(token, text, f"{name} contains project-specific value {token}")

    def test_knowledge_governance_requires_incremental_stage_archive(self):
        text = (Path(__file__).resolve().parents[2] / "references/knowledge-governance.md").read_text(encoding="utf-8")
        self.assertIn("每个制作阶段完成或停止时", text)
        self.assertIn("项目原始证据", text)

    def test_skill_uses_retrieved_project_thresholds_and_delivery_scope(self):
        skill = (Path(__file__).resolve().parents[2] / "SKILL.md").read_text(encoding="utf-8")
        for token in ("0.73", "0.78", "5%项目目标", "5% 为项目目标", "L3 唯一合法角色", "上白模下原片的对比视频"):
            self.assertNotIn(token, skill)
        self.assertIn("WeKnora 白模经验库语义检索", skill)

    def test_visual_pass_is_rejected(self):
        value = self.receipt()
        value["visual_pass"] = True
        with self.assertRaises(ValueError):
            validate(value)

    def test_missing_summary_hash_is_rejected(self):
        value = self.receipt()
        value["retrieval_summary_hashes"] = []
        with self.assertRaises(ValueError):
            validate(value)

    def test_unavailable_retrieval_requires_unknown_and_cannot_claim_rule(self):
        value = self.receipt()
        value.update(retrieval_state="unavailable", retrieval_summary_hashes=[], synthesis=[],
                     unknowns=["knowledge base unavailable"])
        self.assertTrue(validate(value)["valid"])
        self.assertTrue(validate(value)["user_decision_required"])

    def test_unavailable_retrieval_without_unknown_is_rejected(self):
        value = self.receipt()
        value.update(retrieval_state="unavailable", retrieval_summary_hashes=[], synthesis=[], unknowns=[])
        with self.assertRaises(ValueError):
            validate(value)
