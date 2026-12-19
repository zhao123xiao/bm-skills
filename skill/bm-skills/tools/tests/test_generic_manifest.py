"""Synthetic regressions for the generic isolated-previsualization manifest gate."""
import copy
import hashlib
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
CONTRACT_PATH = ROOT / "tools" / "scene_manifest" / "contract.py"
SPEC = importlib.util.spec_from_file_location("scene_manifest_contract", CONTRACT_PATH)
contract = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(contract)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class GenericManifestTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.data = self.make_manifest()

    def tearDown(self):
        self.temp.cleanup()

    def write(self, rel, value):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value, encoding="utf-8")
        return path

    def source(self, rel, content):
        path = self.write(rel, content)
        return {"path": rel, "sha256": sha(path)}

    def make_manifest(self):
        video = self.source("source/clip.bin", "synthetic-video")
        image0 = self.write("frames/keyframe-0.bin", "native-frame-zero")
        image2 = self.write("frames/keyframe-2.bin", "native-frame-two")
        frame_rows = [
            {"source_frame_index": i, "pts": i, "shot_id": "shot-a", "is_keyframe": i in (0, 2),
             "keyframe_sha256": sha(image0 if i == 0 else image2) if i in (0, 2) else None}
            for i in range(3)
        ]
        frames_text = "\n".join(json.dumps(row) for row in [
                {"source_sha256": video["sha256"], "decoded_frames": 3, "width": 640, "height": 360,
             "avg_frame_rate": "24/1", "time_base": "1/24"}, *frame_rows
        ]) + "\n"
        sources = {
            "video": video,
            "frames": self.source("index/frames.jsonl", frames_text),
            "motion": self.source("index/motion.jsonl", "\n".join(json.dumps(
                {"frame_index0": i, "pts": i, "flag": "tracked"}) for i in range(3)) + "\n"),
            "shots": self.source("index/shots.json", json.dumps({"shots": [
                {"id": "shot-a", "source_index0_start": 0, "source_index0_end": 2}
            ]})),
        }
        keyframes = [
            {"frame": i, "pts": i, "sha256": sha(path), "file": str(path.relative_to(self.root))}
            for i, path in ((0, image0), (2, image2))
        ]
        camera = {
            "id": "camera-main", "class_id": "camera", "kind": "camera", "parent": None,
            "observation_refs": ["video"], "observed_at_source_frames": [0, 2],
            "placement_status": "estimated_previsualization", "location": [0, 0, 0],
            "color_linear": [0.5, 0.5, 0.5], "parts": [],
            "camera": {"keys": [{"f": i, "loc": [0, 0, 0], "rot": [0, 0, 0]} for i in range(3)],
                       "lens_mm": 35, "sensor_width_mm": 36, "track_basis": "video", "lens_status": "unknown"},
        }
        object_instance = {
            "id": "asset-001", "class_id": "environment", "kind": "mesh", "parent": None,
            "observation_refs": ["video"], "observed_at_source_frames": [0, 2],
            "placement_status": "estimated_previsualization", "location": [0, 0, 0],
            "color_linear": [0.5, 0.5, 0.5], "parts": [
                {"shape": "box", "xyz": [0, 0, 0], "size": [1, 2, 1]}
            ],
        }
        timeline = {
            "start": 0, "count": 3, "fps": "24/1", "time_base": "1/24", "resolution": [640, 360],
            "keyframes": keyframes,
            "motion_check": [{"f": i, "pts": i, "flag": "tracked"} for i in range(3)],
            "shots": [{"id": "shot-a", "source_index0_start": 0, "source_index0_end": 2}],
        }
        evidence_mapping = [
            {"evidence_id": "survey-frame-0", "source_ref": "video", "frames": [0],
             "locator": "synthetic survey record / frame 0"},
            {"evidence_id": "survey-frame-2", "source_ref": "video", "frames": [2],
             "locator": "synthetic survey record / frame 2"},
        ]
        instance_evidence = {
            "camera-main": [{"evidence_id": "survey-frame-0", "property": "camera pose",
                             "value": [0, 0, 0], "unit": "relative_unit", "status": "estimated",
                             "method": "synthetic fixture", "uncertainty": None, "frames": [0]}],
            "asset-001": [{"evidence_id": "survey-frame-2", "property": "visible width",
                           "value": 1.0, "unit": "relative_unit", "status": "observed",
                           "method": "synthetic fixture", "uncertainty": {"range": [0.9, 1.1]}, "frames": [2]}],
        }
        return {
            "protocol": "whitebox.scene-manifest/v1", "scope": "isolated_previsualization",
            "scene_name": "Synthetic Generic Scene", "source_ref": "video", "sources": sources,
            "timeline": timeline, "classes": ["camera", "environment"],
            "instances": [camera, object_instance], "active_camera": "camera-main", "relations": [],
            "coordinate_system": {"units": "relative_unit", "basis": "synthetic"},
            "render": {"engine": "BLENDER_WORKBENCH", "jpeg_quality": 90, "aa": 8,
                       "studio": True, "shadow": True, "cavity": True, "background": [0.05, 0.05, 0.05]},
            "qa": {"visual_pass": False, "scene_status": "preview_only", "motion_test_frames": [0, 2]},
            "project_evidence": {
                "project_id": "synthetic-project",
                "mapping": evidence_mapping,
                "applicability": [
                    {"check_id": "visible-asset-geometry", "status": "applicable",
                     "rationale": "Synthetic example asset is visible.", "evidence_ids": ["survey-frame-2"],
                     "frames": [2]},
                    {"check_id": "ceiling-fixtures", "status": "not_applicable",
                     "rationale": "The synthetic clip contains no ceiling fixture.", "evidence_ids": [], "frames": []},
                ],
                "instance_evidence": instance_evidence,
            },
        }

    def test_accepts_generic_instances_and_applicability(self):
        receipt = contract.validate(self.data, self.root)
        self.assertEqual(receipt["status"], "eligible_for_isolated_preview_only")
        self.assertFalse(receipt["formal_Q0_pass"])
        self.assertEqual(receipt["instances"], 2)

    def test_rejects_frozen_sample_profiles_with_clear_message(self):
        changed = copy.deepcopy(self.data)
        changed["measurement_profile"] = "source-survey/1"
        with self.assertRaisesRegex(ValueError, "legacy sample-specific manifest profile is frozen"):
            contract.validate(changed, self.root)

    def test_rejects_unmapped_instance_observation(self):
        changed = copy.deepcopy(self.data)
        changed["project_evidence"]["instance_evidence"].pop("asset-001")
        with self.assertRaisesRegex(ValueError, "missing project evidence mapping for instance"):
            contract.validate(changed, self.root)

    def test_rejects_applicable_check_without_evidence(self):
        changed = copy.deepcopy(self.data)
        changed["project_evidence"]["applicability"][0]["evidence_ids"] = []
        with self.assertRaisesRegex(ValueError, "applicable check requires evidence mapping"):
            contract.validate(changed, self.root)

    def test_rejects_unknown_claim_with_non_null_value(self):
        changed = copy.deepcopy(self.data)
        row = changed["project_evidence"]["instance_evidence"]["asset-001"][0]
        row.update({"status": "unknown", "value": 1.0})
        with self.assertRaisesRegex(ValueError, "unknown evidence value must be null"):
            contract.validate(changed, self.root)

    def test_rejects_gapped_shot_timeline(self):
        changed = copy.deepcopy(self.data)
        changed["timeline"]["shots"][0]["source_index0_end"] = 1
        with self.assertRaisesRegex(ValueError, "shot gaps"):
            contract.validate(changed, self.root)

    def test_requires_all_builder_render_inputs(self):
        changed = copy.deepcopy(self.data)
        del changed["render"]["jpeg_quality"]
        with self.assertRaisesRegex(KeyError, "jpeg_quality"):
            contract.validate(changed, self.root)

    def test_accepts_both_legacy_id_and_explicit_shot_id_mapping(self):
        changed = copy.deepcopy(self.data)
        shot_path = self.root / "index" / "shots.json"
        shot_doc = json.loads(shot_path.read_text(encoding="utf-8"))
        shot = shot_doc["shots"][0]
        shot["shot_id"] = shot.pop("id")
        shot_path.write_text(json.dumps(shot_doc), encoding="utf-8")
        changed["sources"]["shots"]["sha256"] = sha(shot_path)
        changed["timeline"]["shots"] = shot_doc["shots"]
        self.assertEqual(contract.validate(changed, self.root)["status"],
                         "eligible_for_isolated_preview_only")

    def test_rejects_frame_shot_mapping_mismatch(self):
        changed = copy.deepcopy(self.data)
        frames = self.root / "index" / "frames.jsonl"
        with frames.open(encoding="utf-8") as stream:
            lines = [line.rstrip("\n") for line in stream]
        row = json.loads(lines[2])
        row["shot_id"] = "wrong-shot"
        lines[2] = json.dumps(row)
        frames.write_text("\n".join(lines) + "\n", encoding="utf-8")
        changed["sources"]["frames"]["sha256"] = sha(frames)
        with self.assertRaisesRegex(ValueError, "frame shot mapping mismatch"):
            contract.validate(changed, self.root)


if __name__ == "__main__":
    unittest.main()
