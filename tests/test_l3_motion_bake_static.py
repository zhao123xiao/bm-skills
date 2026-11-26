import importlib.util
import json
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'blender_addon/whitebox_video/scripts/l3_motion_bake.py'


def load_bake_module(monkeypatch):
    bpy = types.ModuleType('bpy')
    mathutils = types.ModuleType('mathutils')
    mathutils.Quaternion = lambda value: tuple(value)
    monkeypatch.setitem(sys.modules, 'bpy', bpy)
    monkeypatch.setitem(sys.modules, 'mathutils', mathutils)
    spec = importlib.util.spec_from_file_location('l3_motion_bake_test_module', SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def sample_run():
    return {
        'protocol': 'bm-l3-motion-run/1.0',
        'status': 'bake_ready',
        'blocking_reasons': [],
        'bone_map_sha256': 'c' * 64,
        'observations_sha256': 'd' * 64,
        'l3_asset_sha256': 'a' * 64,
        'source_video': {'decoded_frames': 1, 'sha256': 'b' * 64, 'time_base': '1/15360'},
        'frames': [{
            'source_index0': 0, 'status': 'candidate', 'source_pts': 0, 'source_frame_sha256': 'e' * 64,
            'bones': {'pelvis': {'target': 'CTRL-pelvis', 'channel': 'root_translation', 'value': [0, 0, 0]}},
            'contacts': dict.fromkeys(('left_foot','right_foot','left_palm','right_palm'), 'not_applicable'),
        }],
    }


def sample_map():
    return {
        'protocol': 'bm-l3-bone-map/1.0',
        'l3_asset_sha256': 'a' * 64,
        'semantic_map': {'pelvis': {'target': 'CTRL-pelvis', 'channel': 'root_translation', 'approved': True}},
    }


def test_bake_script_keeps_slot_and_evaluated_mesh_checks():
    text = SCRIPT.read_text(encoding='utf-8')
    assert 'action_slot' in text
    assert 'evaluated_get' in text and 'mesh_min_z' in text
    assert 'technical_bake_only' in text
    assert 'pending_user_review' in text


def test_rejects_candidate_run_as_formal_bake_input(monkeypatch):
    bake = load_bake_module(monkeypatch)
    run = sample_run()
    run['status'] = 'candidate'
    with pytest.raises(RuntimeError, match='status must be bake_ready'):
        bake.validate_run_and_mapping(run, sample_map())


def test_accepts_complete_bake_ready_run(monkeypatch):
    bake = load_bake_module(monkeypatch)
    bake.validate_run_and_mapping(sample_run(), sample_map())


@pytest.mark.parametrize('value', [[0, 0], [0, float('nan'), 0], [0, float('inf'), 0], ['0', 0, 0]])
def test_rejects_bad_numeric_values_or_lengths(monkeypatch, value):
    bake = load_bake_module(monkeypatch)
    run = sample_run()
    run['frames'][0]['bones']['pelvis']['value'] = value
    with pytest.raises(RuntimeError):
        bake.validate_run_and_mapping(run, sample_map())


def test_rejects_unapproved_or_deform_targets(monkeypatch):
    bake = load_bake_module(monkeypatch)
    mapping = sample_map()
    mapping['semantic_map']['pelvis']['target'] = 'DEF-pelvis'
    with pytest.raises(RuntimeError, match='deform/organizational'):
        bake.validate_run_and_mapping(sample_run(), mapping)


def test_rejects_target_channel_disagreement(monkeypatch):
    bake = load_bake_module(monkeypatch)
    run = sample_run()
    run['frames'][0]['bones']['pelvis']['channel'] = 'ik_target'
    with pytest.raises(RuntimeError, match='target/channel disagrees'):
        bake.validate_run_and_mapping(run, sample_map())


def test_rejects_conflicting_location_channels_on_same_target(monkeypatch):
    bake = load_bake_module(monkeypatch)
    mapping = sample_map()
    mapping['semantic_map']['left_hand'] = {
        'target': 'CTRL-pelvis', 'channel': 'ik_target', 'approved': True,
    }
    with pytest.raises(RuntimeError, match='conflicting location channels'):
        bake.validate_run_and_mapping(sample_run(), mapping)


def test_outputs_must_be_new_and_distinct_from_current_blend_or_inputs(tmp_path, monkeypatch):
    bake = load_bake_module(monkeypatch)
    source = tmp_path / 'run.json'
    source.write_text('{}')
    out, report = tmp_path / 'new.blend', tmp_path / 'new-report.json'
    assert bake.validate_outputs(out, report, (source,), tmp_path / 'current.blend') == (out, report)
    with pytest.raises(RuntimeError, match='overwrite'):
        bake.validate_outputs(source, tmp_path / 'report.json', (source,), None)
    out.touch()
    with pytest.raises(RuntimeError, match='existing output'):
        bake.validate_outputs(out, report, (source,), None)
    with pytest.raises(RuntimeError, match='different'):
        bake.validate_outputs(tmp_path / 'same', tmp_path / 'same', (source,), None)


def test_optional_bone_map_hash_is_verified_when_present(tmp_path, monkeypatch):
    import hashlib

    bake = load_bake_module(monkeypatch)
    map_path = tmp_path / 'bone-map.json'
    map_path.write_text(json.dumps(sample_map()), encoding='utf-8')
    run = sample_run()
    run['bone_map_sha256'] = hashlib.sha256(map_path.read_bytes()).hexdigest()
    assert run['bone_map_sha256'] == bake.sha256(map_path)
    run['bone_map_sha256'] = '0' * 64
    assert run['bone_map_sha256'] != bake.sha256(map_path)


def test_report_source_provenance_fields_are_wired():
    text = SCRIPT.read_text(encoding='utf-8')
    assert "'time_base':run['source_video'].get('time_base')" in text
    assert "'observations_sha256':run.get('observations_sha256')" in text
    assert "'source_pts':row.get('source_pts')" in text
    assert "'source_frame_sha256':row.get('source_frame_sha256')" in text


def test_rejects_vfr_for_integer_bake(monkeypatch):
    import copy
    bake = load_bake_module(monkeypatch)
    run = sample_run()
    run['source_video']['decoded_frames'] = 3
    for i, pts in enumerate((512, 1536), 1):
        row = copy.deepcopy(run['frames'][0])
        row.update(source_index0=i, source_pts=pts)
        run['frames'].append(row)
    with pytest.raises(RuntimeError, match='non-uniform'):
        bake.validate_run_and_mapping(run, sample_map())


@pytest.mark.parametrize(('target', 'expected'), [('upper_arm_fk.L', 1.), ('hand_ik.R', 0.)])
def test_probed_arm_mode_is_not_inverted(monkeypatch, target, expected):
    bake = load_bake_module(monkeypatch)
    side = target[-1]
    props = {'IK_FK': expected}
    rig = types.SimpleNamespace(pose=types.SimpleNamespace(bones={f'upper_arm_parent.{side}': props}))
    bake.validate_probed_arm_mode(rig, target, bake.PROBED_L3_HASH, '5.2.4 LTS')
    props['IK_FK'] = 1. - expected
    with pytest.raises(RuntimeError, match='requires IK_FK'):
        bake.validate_probed_arm_mode(rig, target, bake.PROBED_L3_HASH, '5.2.4 LTS')


def test_diagnostic_bake_retains_unknowns_and_requires_opt_in(monkeypatch):
    bake = load_bake_module(monkeypatch)
    run = sample_run()
    run.update(status='diagnostic_bake_ready', blocking_reasons=['unobserved blackout pose'])
    run['frames'][0]['contacts']['right_palm'] = 'unknown'
    with pytest.raises(RuntimeError, match='status must be bake_ready'):
        bake.validate_run_and_mapping(run, sample_map())
    with pytest.raises(RuntimeError, match='missing diagnostic notes'):
        bake.validate_run_and_mapping(run, sample_map(), diagnostic=True)
    run['frames'][0]['diagnostic_notes'] = ['source pose not observable; continuity prior only']
    bake.validate_run_and_mapping(run, sample_map(), diagnostic=True)
