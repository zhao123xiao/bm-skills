import importlib.util
import json
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
from types import SimpleNamespace

SCRIPT = Path(__file__).resolve().parents[1] / "skill/bm-skills/tools/review_preflight.py"
spec = importlib.util.spec_from_file_location("review_preflight", SCRIPT)
preflight = importlib.util.module_from_spec(spec)
spec.loader.exec_module(preflight)


class ReviewPreflightTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.source = self.root / "source.mp4"
        self.source.write_bytes(b"header fixture")
        self.shots = self.root / "shots.json"
        self.write_shots([{"id": "s0", "source_index0_start": 0, "source_index0_end": 9}])
        self.ffprobe = self.root / "ffprobe"
        self.write_probe({"codec_name": "h264", "width": 1920, "height": 1080,
                          "sample_aspect_ratio": "1:1", "nb_frames": "10"})
        self.ffmpeg = self.root / "ffmpeg"

    def tearDown(self):
        self.tmp.cleanup()

    def write_shots(self, shots):
        self.shots.write_text(json.dumps(shots), encoding="utf-8")

    def write_probe(self, stream):
        self.probe_output = json.dumps({"streams": [stream]})

    def run_check(self, width=1920, height=1080, sar="1:1"):
        args = SimpleNamespace(source=str(self.source), shots=str(self.shots), review_width=width,
                               review_height=height, review_sar=sar, ffprobe=str(self.ffprobe), ffmpeg=str(self.ffmpeg))
        def which(command):
            return command if command in (args.ffprobe, args.ffmpeg) else None

        def run(command, **kwargs):
            return SimpleNamespace(returncode=0, stdout=self.probe_output, stderr="")

        with patch.object(preflight, "_runtime_imports", return_value=(
                {"PIL.Image": True, "jsonschema.Draft202012Validator": True,
                 "jsonschema.FormatChecker": True}, [])), \
             patch.object(preflight.shutil, "which", side_effect=which), \
             patch.object(preflight.subprocess, "run", side_effect=run):
            return preflight.preflight(args)

    def test_same_aspect_ratio_but_different_raster_fails(self):
        result, code = self.run_check(width=1280, height=720)
        self.assertNotEqual(code, 0)
        self.assertTrue(any("native raster mismatch" in error for error in result["errors"]))

    def test_native_raster_and_sar_positive(self):
        result, code = self.run_check()
        self.assertEqual(code, 0, result)
        self.assertEqual(result["status"], "pass")

    def test_sar_mismatch_and_shot_gap_fail(self):
        self.write_probe({"codec_name": "h264", "width": 1920, "height": 1080,
                          "sample_aspect_ratio": "4:3", "nb_frames": "10"})
        self.write_shots([{"id": "a", "source_index0_start": 0, "source_index0_end": 3},
                          {"id": "b", "source_index0_start": 5, "source_index0_end": 9}])
        result, code = self.run_check(sar="1:1")
        self.assertNotEqual(code, 0)
        self.assertTrue(any("sample aspect ratio mismatch" in error for error in result["errors"]))
        self.assertTrue(any("gap" in error for error in result["errors"]))

    def test_missing_nb_frames_warns_without_claiming_alignment(self):
        self.write_probe({"codec_name": "h264", "width": 1920, "height": 1080,
                          "sample_aspect_ratio": "1:1"})
        self.write_shots([{"id": "s0", "source_index0_start": 0, "source_index0_end": 999}])
        result, code = self.run_check()
        self.assertEqual(code, 0, result)
        self.assertTrue(any("cannot be checked without full decoding" in note for note in result["notes"]))
        self.assertNotIn("aligned", " ".join(result["notes"]).lower())


if __name__ == "__main__":
    unittest.main()
