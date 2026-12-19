import csv
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from score_triage import build, segments


class ScoreTriageTests(unittest.TestCase):
    def make_csv(self, root: Path, name: str, values: list[float], column: str = "frozen") -> Path:
        path = root / name
        with path.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=["i", "shot", column])
            writer.writeheader()
            for i, value in enumerate(values):
                writer.writerow({"i": i, "shot": "S01" if i < len(values) // 2 else "S02", column: value})
        return path

    def test_low_run_queue_has_boundaries_worst_and_control(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            scores = self.make_csv(root, "scores.csv", [0.90, 0.70, 0.68, 0.71, 0.90, 0.91, 0.65, 0.66, 0.90, 0.92])
            baseline = self.make_csv(root, "baseline.csv", [0.90] * 10)
            args = type("Args", (), dict(scores=scores, score_column="frozen", low_threshold=0.73,
                                         mean_gate=0.80, baseline=baseline, baseline_column="frozen"))
            result = build(args)
            self.assertTrue(result["mean_triggered"])
            self.assertEqual(5, result["low_frame_count"])
            queue = {row["source_index0"] for row in result["review_queue"]}
            self.assertTrue({1, 2, 3, 6, 7} <= queue)
            self.assertTrue({0, 4, 5, 8} <= queue)  # neighbouring/control frames
            self.assertTrue(any("new_low_vs_baseline" in row["reasons"] for row in result["review_queue"]))
            self.assertTrue(any("shot_control" in row["reasons"] for row in result["review_queue"]))
            self.assertTrue(result["claims"]["full_frame_review_required"])

    def test_mean_pass_does_not_remove_low_run_queue(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            scores = self.make_csv(root, "scores.csv", [0.99, 0.99, 0.99, 0.60, 0.61, 0.62, 0.99, 0.99])
            args = type("Args", (), dict(scores=scores, score_column="frozen", low_threshold=0.73,
                                         mean_gate=0.75, baseline=None, baseline_column="frozen"))
            result = build(args)
            self.assertFalse(result["mean_triggered"])
            self.assertTrue({3, 4, 5} <= {row["source_index0"] for row in result["review_queue"]})
            self.assertTrue(result["claims"]["low_frames_are_review_triggers"])

    def test_confirmed_overlay_masks_keep_full_scene_and_overlay_scores_separate(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); scores=root/"scores.csv"; src="a"*64; cand="c"*64
            with scores.open("w",newline="",encoding="utf-8") as stream:
                writer=csv.DictWriter(stream,fieldnames=["i","shot","scene","full","overlay","overlay_mask_sha256"])
                writer.writeheader()
                for i in range(4):
                    writer.writerow({"i":i,"shot":"S01","scene":.8,"full":.6,"overlay":.4,
                                     "overlay_mask_sha256":"b"*64 if i in (1,2) else ""})
            receipt=root/"scope.json"
            receipt.write_text(json.dumps({"protocol":"bm-overlay-score-scope/1","approval_status":"human_confirmed",
                "source_video_sha256":src,"candidate_video_sha256":cand,"frame_count":4,"project_exception":False,
                "overlays":[{"source_index0":i,"mask_sha256":"b"*64,"decision":"exclude_from_3d_scene_score",
                    "reviewer":"user","reason":"confirmed screen overlay","applicability":"current_project",
                    "overlay_type":"screen_effect"} for i in (1,2)]}),encoding="utf-8")
            args=type("Args",(),dict(scores=scores,score_column="scene",full_frame_score_column="full",
                overlay_score_column="overlay",overlay_scope_receipt=receipt,source_sha256=src,
                candidate_sha256=cand,baseline=None,baseline_column="frozen",low_threshold=.73,mean_gate=.78))
            result=build(args)
            self.assertEqual("human_confirmed_overlay_excluded_scene",result["score_scope"])
            self.assertEqual(.8,result["mean"]);self.assertEqual(.6,result["full_frame_mean"])
            self.assertEqual(.4,result["overlay_score_mean"])
            with self.assertRaisesRegex(ValueError,"different source or candidate"):
                build(type("Args",(),dict(args.__dict__,source_sha256="d"*64)))

    def test_overlay_mask_requires_scope_receipt(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);scores=root/"scores.csv"
            with scores.open("w",newline="",encoding="utf-8") as stream:
                writer=csv.DictWriter(stream,fieldnames=["i","shot","scene","full","overlay","overlay_mask_sha256"])
                writer.writeheader();writer.writerow({"i":0,"shot":"S01","scene":.8,"full":.6,"overlay":.4,"overlay_mask_sha256":"b"*64})
            args=type("Args",(),dict(scores=scores,score_column="scene",full_frame_score_column="full",
                overlay_score_column="overlay",overlay_scope_receipt=None,source_sha256=None,
                candidate_sha256=None,baseline=None,baseline_column="frozen",low_threshold=.73,mean_gate=.78))
            with self.assertRaisesRegex(ValueError,"require their human-confirmed scope receipt"):
                build(args)

    def test_non_contiguous_indices_fail(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "bad.csv"
            path.write_text("i,shot,frozen\n0,S01,0.9\n2,S01,0.8\n", encoding="utf-8")
            args = type("Args", (), dict(scores=path, score_column="frozen", low_threshold=.73,
                                         mean_gate=.78, baseline=None, baseline_column="frozen"))
            with self.assertRaises(ValueError):
                build(args)

    def test_overlay_mask_scope_requires_human_confirmation_and_preserves_three_scores(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            scores = root / "score-table.csv"
            with scores.open("w", newline="", encoding="utf-8") as stream:
                writer = csv.DictWriter(stream, fieldnames=["i", "shot", "scene", "full", "overlay", "overlay_mask_sha256"])
                writer.writeheader()
                for i in range(4):
                    writer.writerow({"i": i, "shot": "S01", "scene": .80, "full": .62, "overlay": .45,
                                     "overlay_mask_sha256": "b" * 64 if i in (1, 2) else ""})
            source, candidate = "a" * 64, "c" * 64
            receipt = root / "overlay-scope.json"
            receipt.write_text(json.dumps({
                "protocol": "bm-overlay-score-scope/1", "approval_status": "human_confirmed",
                "source_video_sha256": source, "candidate_video_sha256": candidate, "frame_count": 4,
                "project_exception": False,
                "overlays": [{"source_index0": i, "mask_sha256": "b" * 64,
                              "decision": "exclude_from_3d_scene_score", "reviewer": "reviewer",
                              "reason": "confirmed 2D screen overlay", "applicability": "current_project",
                              "overlay_type": "screen_effect"} for i in (1, 2)],
            }), encoding="utf-8")
            args = type("Args", (), dict(scores=scores, score_column="scene", full_frame_score_column="full",
                overlay_score_column="overlay", overlay_scope_receipt=receipt, source_sha256=source,
                candidate_sha256=candidate, baseline=None, baseline_column="scene", low_threshold=.73,
                mean_gate=.78))
            result = build(args)
            self.assertEqual("human_confirmed_overlay_excluded_scene", result["score_scope"])
            self.assertEqual(.8, result["mean"])
            self.assertEqual(.62, result["full_frame_mean"])
            self.assertEqual(.45, result["overlay_score_mean"])
            mismatch = dict(args.__dict__, source_sha256="d" * 64)
            with self.assertRaisesRegex(ValueError, "different source or candidate"):
                build(type("Args", (), mismatch))

    def test_scene_scope_overlay_scores_require_human_paired_mask_receipt(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            rows = root / "scores.csv"
            with rows.open("w", newline="", encoding="utf-8") as stream:
                writer = csv.DictWriter(stream, fieldnames=["i", "shot", "scene", "full", "overlay", "overlay_mask_sha256"])
                writer.writeheader()
                for i in range(4):
                    writer.writerow({"i": i, "shot": "S01", "scene": .80, "full": .62,
                                     "overlay": .45, "overlay_mask_sha256": "b"*64 if i in (1,2) else ""})
            receipt = root / "overlay-scope.json"
            source, candidate = "a"*64, "c"*64
            receipt.write_text(json.dumps({
                "protocol": "bm-overlay-score-scope/1", "approval_status": "human_confirmed",
                "source_video_sha256": source, "candidate_video_sha256": candidate, "frame_count": 4,
                "project_exception": False,
                "overlays": [{"source_index0": i, "mask_sha256": "b"*64,
                              "decision": "exclude_from_3d_scene_score", "reviewer": "reviewer",
                              "reason": "confirmed 2D overlay", "applicability": "current_project",
                              "overlay_type": "screen_effect"} for i in (1,2)]
            }), encoding="utf-8")
            args = type("Args", (), dict(scores=rows, score_column="scene", full_frame_score_column="full",
                overlay_score_column="overlay", overlay_scope_receipt=receipt, source_sha256=source,
                candidate_sha256=candidate, baseline=None, baseline_column="scene", low_threshold=.73,
                mean_gate=.78))
            result = build(args)
            self.assertEqual("human_confirmed_overlay_excluded_scene", result["score_scope"])
            self.assertEqual(.8, result["mean"])
            self.assertEqual(.62, result["full_frame_mean"])
            self.assertEqual(.45, result["overlay_score_mean"])
            broken = {key: value for key, value in args.__dict__.items() if not key.startswith("__")}
            broken["source_sha256"] = "d"*64
            with self.assertRaisesRegex(ValueError, "different source or candidate"):
                build(type("Args", (), broken))


if __name__ == "__main__":
    unittest.main()
