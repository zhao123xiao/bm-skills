import importlib.util
import json
import unittest
from pathlib import Path

NODE = Path(__file__).resolve().parents[2] / "comfyui" / "bm_score_diagnostic" / "node.py"
spec = importlib.util.spec_from_file_location("bm_score_diagnostic_node", NODE)
node = importlib.util.module_from_spec(spec)
spec.loader.exec_module(node)


class ScoreDiagnosticQueueTests(unittest.TestCase):
    def test_accepts_project_queue_contract_and_optional_prompt_boxes(self):
        queue = {
            "scores_sha256": "a" * 64,
            "frame_count": 100,
            "segments": [{"start": 10, "end": 12, "worst_frame": 11, "shot_id": "S01"}],
            "review_queue": [{
                "source_index0": 11, "pts": 5632, "shot_id": "S01", "reasons": ["segment_minimum"],
                "time_base": "1/512", "prompt_boxes": [[1, 2, 10, 20]],
            }],
        }
        self.assertEqual(node.validate_queue(queue), queue["review_queue"])

    def test_accepts_triage_rows_without_pts_and_time_base(self):
        queue = {
            "scores_sha256": "e" * 64,
            "frame_count": 100,
            "segments": [{"start": 10, "end": 12, "worst_frame": 11, "shot_id": "S01"}],
            "mean_trigger": True,
            "review_trigger": True,
            "low_threshold": 0.73,
            "mean_gate": 0.78,
            "review_queue": [{
                "source_index0": 11, "shot_id": "S01", "reasons": ["segment_minimum"],
                "segment": {"start": 10, "end": 12, "length": 3, "minimum": 0.4, "mean": 0.5},
            }],
        }
        self.assertEqual(node.validate_queue(queue), queue["review_queue"])

    def test_rejects_duplicate_frames(self):
        row = {"source_index0": 11, "pts": 5632, "shot_id": "S01", "reasons": ["x"], "time_base": "1/512"}
        queue = {"scores_sha256": "b" * 64, "frame_count": 100, "segments": [], "review_queue": [row, dict(row)]}
        with self.assertRaisesRegex(ValueError, "DUPLICATE_QUEUE_FRAME"):
            node.validate_queue(queue)

    def test_rejects_invalid_pts_and_out_of_range_segment(self):
        base = {"scores_sha256": "c" * 64, "frame_count": 100, "segments": [], "review_queue": []}
        row = {"source_index0": 11, "pts": "5632", "shot_id": "S01", "reasons": ["x"], "time_base": "1/512"}
        base["review_queue"] = [row]
        with self.assertRaisesRegex(ValueError, "QUEUE_PTS_INVALID"):
            node.validate_queue(base)
        base["review_queue"] = [{"source_index0": 11, "pts": 5632, "shot_id": "S01", "reasons": ["x"], "time_base": "1/512"}]
        base["segments"] = [{"start": 101, "end": 102}]
        with self.assertRaisesRegex(ValueError, "SEGMENT_BOUNDS_INVALID"):
            node.validate_queue(base)

    def test_rejects_empty_queue(self):
        queue = {"scores_sha256": "d" * 64, "frame_count": 10, "segments": [], "review_queue": []}
        with self.assertRaisesRegex(ValueError, "REVIEW_QUEUE_EMPTY"):
            node.validate_queue(queue)


if __name__ == "__main__":
    unittest.main()
