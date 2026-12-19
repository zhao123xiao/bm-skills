"""Synthetic regressions for project-specific video inputs and lighting limits."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))

import light_probe
import wb_env
import wb_kb_ingest
import prepare_measurement_package as measurement


class ProjectInputs(unittest.TestCase):
    def test_video_cli_requires_explicit_config(self):
        parser = __import__("argparse").ArgumentParser()
        wb_env.add_args(parser)
        with self.assertRaises(SystemExit) as raised:
            parser.parse_args([])
        self.assertEqual(2, raised.exception.code)

    def test_ingest_has_no_embedded_project_fallback(self):
        with self.assertRaisesRegex(wb_env.ConfigError, "--config video.json is required"):
            wb_kb_ingest.configure()
        with self.assertRaisesRegex(wb_env.ConfigError, "host mode requires a machine-local environment"):
            wb_env.load_env()

    def test_frame_limit_is_optional_and_project_scoped(self):
        base = dict(video_name="whitebox-demo", total_frames=12, frame_pkg="synthetic/package", cuts=[])
        self.assertIsNone(wb_env.check_video(base)["max_keyframes_per_shot"])
        self.assertEqual(5, wb_env.check_video({**base, "max_keyframes_per_shot": 5})["max_keyframes_per_shot"])
        for value in (0, -1, 13, True, "8"):
            with self.assertRaises(wb_env.ConfigError):
                wb_env.check_video({**base, "max_keyframes_per_shot": value})

    def test_video_template_is_obviously_unconfigured(self):
        template = json.loads((TOOLS.parent / "templates" / "wb-video.example.json").read_text(encoding="utf-8"))
        self.assertEqual("REPLACE_WITH_VIDEO_NAME", template["video_name"])
        self.assertEqual(0, template["total_frames"])
        self.assertIn("REPLACE_WITH", template["frame_pkg"])
        self.assertEqual([], template["cuts"])
        self.assertEqual("", template["label_prefix"])

    def test_default_prefix_uses_current_video_name(self):
        self.assertEqual("project白膜参考", wb_env.default_prefix("whitebox-project-cut-02"))

    def test_lighting_without_thresholds_is_not_a_pass(self):
        source = {
            "global": {"black_level_p1": 8.0, "shadow_p10": 20.0, "median_p50": 100.0,
                       "highlight_p99": 240.0, "contrast_stops_p10_p90": 3.0},
            "regions": {},
        }
        result = light_probe.compare(source, source)
        self.assertEqual("unable_to_determine", result["verdict"])
        self.assertIsNone(result["thresholds"])
        self.assertEqual([], result["failures"])
        self.assertIn("black_level_p1", result["unjudged_metrics"])

    def test_project_thresholds_control_pass_and_failure(self):
        source = {
            "global": {"black_level_p1": 8.0, "shadow_p10": 20.0, "median_p50": 100.0,
                       "highlight_p99": 240.0, "contrast_stops_p10_p90": 3.0},
            "regions": {},
        }
        thresholds = {"black_level_abs": 2, "highlight_abs": 2, "contrast_stops_abs": 0.1}
        same = light_probe.compare(source, source, thresholds)
        self.assertEqual("pass", same["verdict"])
        changed = dict(source)
        changed["global"] = dict(source["global"], black_level_p1=12.0)
        failed = light_probe.compare(source, changed, thresholds)
        self.assertEqual("needs_repair", failed["verdict"])
        self.assertTrue(failed["failures"])
        partial = light_probe.compare(source, source, {"black_level_abs": 2})
        self.assertEqual("unable_to_determine", partial["verdict"])
        self.assertIn("highlight_p99", partial["unjudged_metrics"])

    def test_light_probe_cli_reports_measurements_without_thresholds(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            source = root / "source.png"
            render = root / "render.png"
            report = root / "report.json"
            Image.new("RGB", (16, 16), (100, 100, 100)).save(source)
            Image.new("RGB", (16, 16), (100, 100, 100)).save(render)
            code = light_probe.main(["--source", str(source), "--render", str(render), "--out", str(report)])
            self.assertEqual(3, code)
            document = json.loads(report.read_text(encoding="utf-8"))
            self.assertEqual("unable_to_determine", document["comparison"]["verdict"])
            self.assertIn("black_level_p1", document["comparison"]["unjudged_metrics"])

            thresholds = root / "thresholds.json"
            thresholds.write_text(json.dumps({"black_level_abs": 0, "highlight_abs": 0,
                                             "contrast_stops_abs": 0}), encoding="utf-8")
            code = light_probe.main(["--source", str(source), "--render", str(render),
                                     "--thresholds", str(thresholds), "--out", str(report)])
            self.assertEqual(0, code)
            document = json.loads(report.read_text(encoding="utf-8"))
            self.assertEqual("pass", document["comparison"]["verdict"])
            self.assertEqual({"black_level_abs": 0.0, "highlight_abs": 0.0,
                              "contrast_stops_abs": 0.0}, document["comparison"]["thresholds"])

    def test_comfy_light_probe_exposes_threshold_and_region_inputs(self):
        plugin = (TOOLS.parent / "comfyui" / "whitebox3d" / "__init__.py").read_text(encoding="utf-8")
        self.assertIn('"thresholds_json": ("STRING", {"default": ""})', plugin)
        self.assertIn('"samples_json": ("STRING", {"default": ""})', plugin)
        self.assertIn('["--thresholds", thresholds_json.strip()]', plugin)
        self.assertIn('["--samples", samples_json.strip()]', plugin)

    def test_generated_issue_ledger_has_no_old_project_example(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)
            manifest = out / "manifest.jsonl"
            manifest.write_text("{}\n", encoding="utf-8")
            media = {"width": 16, "height": 16, "sample_aspect_ratio": "1:1",
                     "avg_frame_rate": "30/1", "time_base": "1/30", "decoded_frames": 1,
                     "jpeg_quality": 95}
            row = {"source_frame_index": 0, "frame_number1": 1, "pts": 0, "time_base": "1/30",
                   "shot_id": "S01", "scene_id": "scene-a", "is_keyframe": False,
                   "frame_path": "frames/all-frames/f000000.jpg", "frame_sha256": "a" * 64}
            measurement.write_markdown(out, Path("synthetic.mp4"), "b" * 64, media,
                                       [{"id": "S01", "source_index0_start": 0, "source_index0_end": 0}],
                                       [], [row], manifest)
            issues = (out / "issues.md").read_text(encoding="utf-8")
            self.assertIn("只填写本项目实际观察到的问题", issues)
            self.assertFalse(any(line.startswith("| I-") for line in issues.splitlines()))
            self.assertEqual(1, issues.count("| issue_id |"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
