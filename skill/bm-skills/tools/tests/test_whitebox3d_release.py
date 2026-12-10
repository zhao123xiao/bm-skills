"""Portable plugin contract checks, no GPU, Blender, network, or model weights required."""
import ast
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

COMFY = Path(__file__).resolve().parents[2] / "comfyui"
PLUGIN = COMFY / "whitebox3d"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


verify = load("whitebox3d_verifier_under_test", COMFY / "verify_whitebox3d.py")


class WhiteboxDistribution(unittest.TestCase):
    def test_registry_matches_shipped_source(self):
        source = ast.parse((PLUGIN / "__init__.py").read_text(encoding="utf-8"))
        classes = {item.name for item in source.body if isinstance(item, ast.ClassDef)}
        assignments = {t.id: node.value for node in source.body if isinstance(node, ast.Assign)
                       for t in node.targets if isinstance(t, ast.Name)}
        mapping = assignments["NODE_CLASS_MAPPINGS"]
        names = {k.value for k in mapping.keys}
        self.assertEqual(20, len(names))
        self.assertEqual(verify.EXPECTED, names)
        self.assertEqual(names, {v.id for v in mapping.values})
        self.assertTrue(names <= classes)
        self.assertEqual(names, {k.value for k in assignments["NODE_DISPLAY_NAME_MAPPINGS"].keys})
        self.assertEqual(verify.MARKER, f"whitebox3d {assignments['__version__'].value}:")

    def test_correct_names_but_wrong_build_or_loader_is_not_an_install(self):
        info = {k: {"python_module": "custom_nodes.whitebox3d", "description": ""} for k in verify.EXPECTED}
        with self.assertRaises(ValueError):
            verify.check_registry(info)
        info["WBSanitizeKeypoints"]["description"] = verify.MARKER + " marker"
        verify.check_registry(info)
        info["WBFramePackage"]["python_module"] = "custom_nodes.another_plugin"
        with self.assertRaises(ValueError):
            verify.check_registry(info)

    def test_synthetic_prefab_helper_is_self_contained(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "with spaces"
            subprocess.run([sys.executable, "-B", str(PLUGIN / "prefab/tools/build_scene.py"),
                            "--scene", str(PLUGIN / "prefab/examples/synthetic-wall.json"), "--out", str(out)],
                           cwd=td, check=True, capture_output=True)
            manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
            self.assertFalse(manifest["errors"])
            self.assertEqual(1, manifest["summary"]["assets"])
            self.assertTrue(manifest["assets"][0]["scale_unverified"])
            self.assertTrue((out / manifest["assets"][0]["obj"]).is_file())

    def test_cycles_backend_selection_does_not_pretend_cpu_is_nvidia(self):
        with patch.dict(sys.modules, {"bpy": SimpleNamespace(), "mathutils": SimpleNamespace(Vector=object)}):
            render = load("whitebox3d_blender_helper_under_test", PLUGIN / "prefab/tools/blender_render.py")
        scene = SimpleNamespace(cycles=SimpleNamespace(device=None))
        cpu = SimpleNamespace(type="CPU", use=False)
        prefs = SimpleNamespace(devices=[cpu], refresh_devices=lambda: None)
        with self.assertRaises(RuntimeError):
            render.configure_cycles(scene, prefs, "CUDA")
        self.assertEqual("CPU", render.configure_cycles(scene, prefs, "AUTO"))
        self.assertEqual("CPU", scene.cycles.device)
        gpu = SimpleNamespace(type="CUDA", use=False)
        prefs.devices.append(gpu)
        self.assertEqual("CUDA", render.configure_cycles(scene, prefs, "auto"))
        self.assertTrue(gpu.use)
        self.assertFalse(cpu.use)
        self.assertEqual("GPU", scene.cycles.device)
        self.assertEqual("CPU", render.configure_cycles(scene, prefs, "cpu"))
        with self.assertRaises(ValueError):
            render.configure_cycles(scene, prefs, "imaginary")


if __name__ == "__main__":
    unittest.main()
