"""Regression cases for independent receipts and per-project limits."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from shot_handoff import summarize
from tolerance import valid_scene_limit


class LocalGates(unittest.TestCase):
    def test_scene_relative_boundary(self):
        self.assertTrue(valid_scene_limit(5))
        self.assertTrue(valid_scene_limit(3))
        self.assertFalse(valid_scene_limit(10))
        self.assertFalse(valid_scene_limit(None))

    def test_file_receipts_respect_pending_tasks(self):
        with tempfile.TemporaryDirectory() as td:
            directory = Path(td)
            src = dict(shots_sha256="1"*64, source_video_sha256="2"*64)
            candidate = dict(candidate_id="synthetic", kind="formal", scene_signature="3"*64,
                             receipts={}, review_render_sha256={})
            for gate, key in (("Q0","4"), ("Q1","5")):
                receipt = dict(**src, protocol="bm-ai-frame-review/1.2", review_gate=gate,
                    candidate_id="synthetic", scene_signature="3"*64, hard_block=False,
                    record_validation="passed", formal_eligibility="eligible",
                    candidate_evidence_status="verified", scene_state_file_sha256="6"*64,
                    whitebox_video_sha256=key*64, manifest_sha256="7"*64, coverage=1,
                    verdict="pass_within_tolerance", frames_reviewed=3, frames_expected=3)
                if gate=="Q1":
                    receipt["actor_scope_sha256"]="8"*64
                file = directory/(gate+".json")
                file.write_text(json.dumps(receipt),encoding="utf-8")
                candidate["receipts"][gate] = file.name
                candidate["review_render_sha256"][gate] = key*64
            block = dict(resolved=False, blocks=["camera"])
            shot = dict(shot_id="s", frames_expected=3, candidates=[candidate],
                        tasks=[dict(id="camera"), dict(id="layout",depends_on=["camera"]),dict(id="prop")],
                        m0=dict(status="ready",blockers=[block]))
            for resolved in (False,True):
                block["resolved"] = resolved
                result = summarize(dict(**src,shots=[shot]), directory)["shots"][0]
                self.assertEqual(result["frozen_task_ids"], [] if resolved else ["camera","layout"])
                self.assertIs(result["candidates"][0]["formal_eligible"], resolved)
