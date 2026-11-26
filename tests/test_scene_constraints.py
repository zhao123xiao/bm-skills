"""Regression tests for scene_constraints: VP calibration, rectification and metric measurement."""
import argparse
import importlib.util
import json
import math
import sys
from pathlib import Path

import numpy as np
import cv2

TOOLS = Path(__file__).resolve().parents[1] / "skill" / "bm-skills" / "tools"
_spec = importlib.util.spec_from_file_location("scene_constraints", TOOLS / "scene_constraints.py")
sc = importlib.util.module_from_spec(_spec)
assert _spec.loader is not None
_spec.loader.exec_module(sc)

W, H = 640, 360
PRINCIPAL = np.array([320.0, 180.0])
FOCAL = 800.0


def camera():
    k = np.array([[FOCAL, 0, PRINCIPAL[0]], [0, FOCAL, PRINCIPAL[1]], [0, 0, 1]])
    rvec = np.array([0.28, 0.19, 0.11])
    rotation, _ = cv2.Rodrigues(rvec)
    return k, rotation


def project_vp(direction, k, rotation):
    v = k @ (rotation @ direction)
    if abs(v[2]) < 1e-9:
        return np.array([v[0], v[1], 0.0])
    return v / v[2]


def test_focal_and_rotation_recovered_from_orthogonal_vps():
    k, rotation = camera()
    axis = np.eye(3).tolist()
    vps = [project_vp(np.array(d), k, rotation) for d in axis]
    assert all(abs(v[2]) > 1e-6 for v in vps), "test setup must produce finite VPs"

    focal = sc.focal_from_vps(vps, PRINCIPAL, W)
    assert focal["focal_px"] is not None
    assert abs(focal["focal_px"] - FOCAL) / FOCAL < 0.01, focal

    recovered = sc.rotation_from_vps(vps, focal["focal_px"], PRINCIPAL)
    assert np.allclose(recovered @ recovered.T, np.eye(3), atol=1e-6)
    assert abs(np.linalg.det(recovered) - 1.0) < 1e-6


def test_rectification_maps_rectangle_corners_and_center():
    quad = [(100.0, 80.0), (520.0, 120.0), (480.0, 300.0), (60.0, 260.0)]
    homography = sc._homography_from_rectangle(quad, 6.0, 4.0)
    for index, (point, expected) in enumerate(zip(
            quad, [(0.0, 0.0), (6.0, 0.0), (6.0, 4.0), (0.0, 4.0)])):
        got = sc._rectified_point(list(point), homography, {})
        assert math.isclose(got[0], expected[0], abs_tol=1e-6), (index, got)
        assert math.isclose(got[1], expected[1], abs_tol=1e-6), (index, got)


def _synthetic_measurement(tmp_path):
    k, _ = camera()
    rvec = np.zeros(3)
    # camera 1.5 above the y=0 ground, looking down -Z
    tvec = np.array([0.0, 1.5, 0.0])
    ground = np.array([[-3.0, 0.0, -8.0], [3.0, 0.0, -8.0], [3.0, 0.0, -2.0], [-3.0, 0.0, -2.0]])
    base = np.array([0.0, 0.0, -5.0])
    top = np.array([0.0, 2.0, -5.0])
    pa, pb = np.array([-1.0, 0.0, -5.0]), np.array([1.0, 0.0, -5.0])
    projected, _ = cv2.projectPoints(ground, rvec, tvec, k, None)
    quad = [[round(float(v), 2) for v in p] for p in projected.reshape(-1, 2)]
    vproj, _ = cv2.projectPoints(np.array([top, base, pa, pb]), rvec, tvec, k, None)
    vtop, vbase, pa_px, pb_px = [[round(float(v), 2) for v in p] for p in vproj.reshape(-1, 2)]

    constraints = {"protocol": "bm-scene-constraints/1.0", "image": "synthetic",
                   "image_size": [W, H], "principal_point": PRINCIPAL.tolist(),
                   "focal": {"focal_px": FOCAL, "status": "user_supplied"},
                   "rotation_world_to_camera": np.eye(3).tolist()}
    constraints_path = tmp_path / "constraints.json"
    constraints_path.write_text(json.dumps(constraints), encoding="utf-8")
    spec_path = tmp_path / "spec.json"
    spec_path.write_text(json.dumps({
        "ground_quad": quad, "ground_size": [6.0, 6.0], "anchor_status": "observed",
        "probes": {"pa": pa_px, "pb": pb_px},
        "verticals": {"post": {"top": vtop, "bottom": vbase}},
    }), encoding="utf-8")
    return constraints_path, spec_path


def test_measure_recovers_known_height_and_distance(tmp_path):
    constraints_path, spec_path = _synthetic_measurement(tmp_path)
    out = tmp_path / "measure.json"
    args = argparse.Namespace(constraints=str(constraints_path), spec=str(spec_path),
                              ground_quad=None, ground_size=None, anchor_status=None,
                              probe=None, vertical=None, out=str(out), report=None)
    assert sc.mode_measure(args) == 0
    data = json.loads(out.read_text(encoding="utf-8"))
    assert math.isclose(data["ground_plane_camera"]["camera_height"], 1.5, rel_tol=1e-6)
    assert math.isclose(data["verticals"][0]["height"], 2.0, rel_tol=1e-6)
    distance = data["distances"][0]["plane_distance"]
    assert math.isclose(distance, 2.0, rel_tol=1e-6)
    assert data["solvepnp"]["reprojection_rms_px"] < 1e-6


def test_measure_without_focal_is_plane_only(tmp_path):
    constraints_path, spec_path = _synthetic_measurement(tmp_path)
    constraints = json.loads(constraints_path.read_text(encoding="utf-8"))
    constraints["focal"] = {"focal_px": None, "status": "unreliable"}
    constraints_path.write_text(json.dumps(constraints), encoding="utf-8")
    out = tmp_path / "measure-flat.json"
    args = argparse.Namespace(constraints=str(constraints_path), spec=str(spec_path),
                              ground_quad=None, ground_size=None, anchor_status=None,
                              probe=None, vertical=None, out=str(out), report=None)
    assert sc.mode_measure(args) == 0
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["ground_plane_camera"] is None
    assert data["verticals"] == []
    assert math.isclose(data["distances"][0]["plane_distance"], 2.0, rel_tol=1e-6)