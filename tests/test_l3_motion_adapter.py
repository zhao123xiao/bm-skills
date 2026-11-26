import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path
from pathlib import PurePosixPath
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / 'skill/bm-skills'
TOOL = SKILL / 'tools/l3_motion_adapter.py'
spec = importlib.util.spec_from_file_location('l3_motion_adapter', TOOL)
adapter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(adapter)


def cli(cmd, **kwargs):
    argv = [arg for key, val in kwargs.items() for arg in ('--' + key.replace('_', '-'), str(val))]
    return subprocess.run([sys.executable, str(TOOL), cmd, *argv], capture_output=True, text=True)


def dump(path, doc):
    path.write_text(json.dumps(doc), encoding='utf-8')
    return path


@pytest.fixture
def evidence(tmp_path):
    if not (shutil.which('ffprobe') and shutil.which('ffmpeg')):
        pytest.skip('requires ffmpeg and ffprobe')
    source = tmp_path / 'source.mp4'
    subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-f', 'lavfi', '-i', 'color=c=gray:s=32x32:r=30',
                    '-vf', 'select=not(eq(n\\,1))', '-frames:v', '3', '-fps_mode', 'passthrough',
                    '-video_track_timescale', '15360', '-c:v', 'mpeg4', str(source)], check=True)
    meta = adapter.probe_video(source)
    rows = meta.pop('frame_hashes')
    img = tmp_path / 'evidence.png'
    subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-i', str(source), '-frames:v', '1', str(img)], check=True)
    doc = {
        'protocol': 'bm-l3-motion-observations/1.0', 'source_video': meta,
        'backend': {'runtime': 'openvino', 'device': 'GPU', 'detector': 'yolo', 'pose2d': 'vitpose', 'pose3d': None},
        'frames': [{'source_index0': i, 'source_pts': r['pts'], 'source_frame_sha256': r['sha256'],
                    'person_id': 'person_001', 'person_count': 1, 'identity_status': 'single_person_unverified',
                    'bbox_xyxy': [0, 0, 31, 31], 'keypoints2d_133': [{'x': 10., 'y': 10., 'score': .9}] * 133,
                    'skeleton3d_coarse': None, 'root_candidate': None,
                    'contacts': dict.fromkeys(adapter.CONTACTS, 'unknown'), 'visibility': 'visible', 'confidence': .9,
                    'evidence_frame': img.name, 'evidence_sha256': adapter.sha256(img), 'status': 'observed_2d'}
                   for i, r in enumerate(rows)]}
    return dump(tmp_path / 'obs.json', doc), doc


@pytest.fixture
def mapping(tmp_path):
    common = {'rig_id': 'rig', 'l3_asset_sha256': 'b' * 64, 'blender_version': '5.2.4'}
    bone = {'protocol': 'bm-l3-bone-map/1.0', 'mapping_version': 'test', **common,
            'semantic_map': {'pelvis': {'target': 'root', 'channel': 'root_translation', 'approved': True}}}
    rig = {**common, 'pose_bones': [{'name': 'root'}], 'deform_bones': []}
    return dump(tmp_path / 'map.json', bone), dump(tmp_path / 'rig.json', rig)


def test_l3_schemas_parse_and_validate(evidence):
    from jsonschema import Draft202012Validator
    for p in SKILL.glob('schemas/l3-*.schema.json'):
        Draft202012Validator.check_schema(json.loads(p.read_text()))
    adapter.schema_validate(evidence[1], adapter.OBS_SCHEMA, 'obs')


def test_validate_observations_preserves_vfr_pts_but_blocks_unverified_pose(evidence):
    path, doc = evidence
    assert doc['source_video']['time_base'] == '1/15360'
    assert [row['source_pts'] for row in doc['frames']] == [0, 1024, 1536]
    r = cli('validate-observations', observations=path)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout)['final_acceptance'] == 'blocked'


@pytest.mark.parametrize('damage', ['time_base', 'frame_order', 'overlay'])
def test_rejects_wrong_time_base_order_or_overlay(evidence, damage):
    p, doc = evidence
    if damage == 'time_base':
        doc['source_video']['time_base'] = '1/30'
    elif damage == 'frame_order':
        doc['frames'].reverse()
    else:
        (p.parent / doc['frames'][0]['evidence_frame']).write_text('changed')
    r = cli('validate-observations', observations=dump(p, doc))
    assert r.returncode == 2
    assert {'time_base': 'time_base', 'frame_order': 'coverage/order', 'overlay': 'evidence missing/modified'}[damage] in r.stderr


def test_make_motion_plan_blocks_2d_only_without_inventing_3d(tmp_path, evidence, mapping):
    obs, _ = evidence
    out = tmp_path / 'run.json'
    r = cli('make-motion-plan', observations=obs, bone_map=mapping[0], out=out)
    assert r.returncode == 0, r.stderr
    result = json.loads(out.read_text())
    assert result['status'] == 'blocked' and '2D-only' in result['blocking_reasons'][0]
    assert result['frames'][1]['source_pts'] == 1024
    r = cli('make-motion-plan', observations=obs, bone_map=mapping[0], out=obs)
    assert r.returncode == 2 and 'File exists' in r.stderr


def test_apply_review_does_not_rescale_raw_model_data(tmp_path, evidence):
    obs, doc = evidence
    doc['backend']['pose3d'] = 'omz'
    doc['frames'][0].update(skeleton3d_coarse=[1.2] * 57, root_candidate=[1.2] * 3, scale_basis='assumed_height_prior')
    dump(obs, doc)
    review = {'protocol': 'bm-l3-motion-review/1.0', 'source_video_sha256': doc['source_video']['sha256'],
              'reviewer': 'test only', 'evidence': 'fixture',
              'scale': {'status': 'project_approved', 'known_height_m': 2.4, 'method': 'test', 'evidence': 'fixture scale'},
              'frames': [{'source_index0': f['source_index0'], 'identity_status': 'manually_verified',
                          'identity_review': 'fixture', 'contacts': dict.fromkeys(adapter.CONTACTS, 'verified')} for f in doc['frames']]}
    out = tmp_path / 'reviewed.json'
    r = cli('apply-human-review', observations=obs, review=dump(tmp_path / 'review.json', review), out=out)
    assert r.returncode == 0, r.stderr
    result = json.loads(out.read_text())
    assert result['frames'][0]['skeleton3d_coarse'] == doc['frames'][0]['skeleton3d_coarse']
    assert result['frames'][0]['scale_basis'] == 'assumed_height_prior'
    assert result['applied_review']['scale_evidence'] == 'fixture scale'


@pytest.mark.parametrize('case', ['unreviewed', 'empty_controls', 'wrong_pts', 'corrected_cadence'])
def test_import_solved_requires_review_controls_and_frame_provenance(tmp_path, evidence, mapping, case):
    obs, doc = evidence
    if case == 'corrected_cadence':
        # Use an independent CFR fixture for the eligible path; the VFR test is deliberately not bakeable.
        src = tmp_path / 'cfr.mp4'
        subprocess.run(['ffmpeg','-nostdin','-v','error','-f','lavfi','-i','color=c=gray:s=32x32:r=30',
                        '-frames:v','3','-c:v','mpeg4',str(src)],check=True)
        meta = adapter.probe_video(src)
        for row, ref in zip(doc['frames'], meta.pop('frame_hashes')):
            row.update(source_pts=ref['pts'], source_frame_sha256=ref['sha256'])
        doc['source_video'] = meta
    else:
        src = Path(doc['source_video']['path'])
    contacts = dict.fromkeys(adapter.CONTACTS, 'not_applicable')
    if case != 'unreviewed':
        for row in doc['frames']:
            row.update(identity_status='manually_verified', identity_review='synthetic fixture', contacts=contacts)
        doc['applied_review'] = {'reviewer':'test only','evidence':'fixture','scale_status':'project_approved','scale_evidence':'fixture'}
        dump(obs, doc)
    mpath, rig = mapping
    solved = {'protocol':'bm-l3-solved-motion/1.0', 'source_video_sha256': adapter.sha256(src),
              'l3_asset_sha256':'b'*64, 'bone_map_sha256':adapter.sha256(mpath),'observations_sha256':adapter.sha256(obs),
              'time_base':doc['source_video']['time_base'],
              'frames':[{**adapter.source_frame_ref(row), 'contacts':contacts,
                         'bones':{} if case == 'empty_controls' else {'pelvis':{'target':'root','channel':'root_translation','value':[0,0,0]}}}
                        for row in doc['frames']]}
    if case == 'wrong_pts':
        solved['frames'][1]['source_pts'] += 1
    out = tmp_path / 'out.json'
    r = cli('import-solved-motion', observations=obs, bone_map=mpath, rig_report=rig,
            solved=dump(tmp_path / 'solved.json', solved), out=out)
    if case == 'wrong_pts':
        assert r.returncode == 2 and 'PTS/hash' in r.stderr and not out.exists()
    else:
        assert r.returncode == 0, r.stderr
        assert json.loads(out.read_text())['status'] == ('bake_ready' if case == 'corrected_cadence' else 'blocked')


def test_unregistered_3d_ir_never_reaches_backend(tmp_path):
    fake = tmp_path / '3d.xml'
    fake.write_text('<net/>')
    with pytest.raises(ValueError, match='registered OMZ'):
        adapter.validate_pose3d_model(fake)


def test_windows_path_boundary(tmp_path):
    # Model the WSL input syntax independently of the host OS path flavor.
    wsl_path = SimpleNamespace(resolve=lambda: PurePosixPath('/mnt/d/test/asset.xml'))
    assert adapter.win_path(wsl_path) == r'D:\test\asset.xml'
    with pytest.raises(ValueError, match='mounted Windows drive'):
        adapter.win_path(tmp_path / 'asset.xml')


@pytest.mark.parametrize('deform_bones', [
    ['DEF-spine', 'DEF-spine.001'],
    [{'name': 'DEF-spine'}, {'name': 'DEF-spine.001'}],
])
def test_validate_bone_map_accepts_inspector_deform_bone_shapes(mapping, deform_bones):
    bone_path, rig_path = mapping
    bone_map = json.loads(bone_path.read_text(encoding='utf-8'))
    rig = json.loads(rig_path.read_text(encoding='utf-8'))
    rig['deform_bones'] = deform_bones

    adapter.validate_bone_map(rig, bone_map)
