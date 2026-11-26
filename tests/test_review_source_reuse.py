import hashlib
import json
import subprocess
import sys
from pathlib import Path

from test_ai_frame_review import make_video, call

TOOLS = Path(__file__).resolve().parents[1] / 'skill/bm-skills/tools'


def case(t):
    src = make_video(t/'s.mp4', colour='gray'); rnd = make_video(t/'r.mp4', colour='white')
    shots = t/'shots.json'; shots.write_text('[{"id":"S1","scene_id":"room","start_frame":0,"end_frame":5}]')
    kf = t/'kf.json'; kf.write_text('{"keyframes":[{"index":0,"reason":"start"},{"index":5,"reason":"end"}]}')
    p = t/'m'; subprocess.run([sys.executable,str(TOOLS/'prepare_measurement_package.py'),'--video',str(src),'--shots',str(shots),'--keyframes',str(kf),'--out',str(p)],check=True)
    return p/'manifest.jsonl', ['prepare','--source',src,'--render',rnd,'--shots',shots,'--gate','Q0_scene']


def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()


def test_locked_source_reuse_equals_native_and_remains_independent(tmp_path):
    """2.0: reuse must be bit-identical to the *locked* JPEG baseline, not to a fresh PNG decode."""
    m, cmd = case(tmp_path); a, b = tmp_path/'a', tmp_path/'b'
    for out, extra in [(a,[]),(b,['--source-package',m,'--source-package-sha256',digest(m)])]:
        v=call(*cmd,'--out',out,*extra); assert v.returncode==0,v.stderr
    native=json.loads((a/'manifest.json').read_text()); reused=json.loads((b/'manifest.json').read_text())
    assert len(native['frames'])==len(reused['frames'])
    assert [r['source_index0'] for r in native['frames']]==[r['source_index0'] for r in reused['frames']]
    assert [r['shot_id'] for r in native['frames']]==[r['shot_id'] for r in reused['frames']]
    assert reused['source_extraction']['mode']=='verified_m0_copy'
    package=[json.loads(line) for line in m.read_text().splitlines()][1:]
    for row, pkg_row in zip(reused['frames'], package):
        assert row['source_frame_sha256']==pkg_row['frame_sha256']
    inp=m.parent/'frames/all-frames/f000000.jpg'; copied=b/reused['frames'][0]['source_frame_image']
    kept=digest(inp); copied.write_bytes(b'x'); assert digest(inp)==kept


def test_mismatch_fails_closed(tmp_path):
    m,cmd=case(tmp_path); out=tmp_path/'bad'; original=m.read_bytes(); locked=digest(m)
    def check(expected):
        res=call(*cmd,'--out',out,'--source-package',m,'--source-package-sha256',expected)
        assert res.returncode!=0 and not out.exists(),res.stderr
    check('0'*64)
    rows=[json.loads(x) for x in original.splitlines()]; rows[2]['pts']+=80; m.write_text('\n'.join(map(json.dumps,rows)));check(digest(m))
    m.write_bytes(original);(m.parent/'frames/all-frames/f000000.jpg').write_bytes(b'bad-cache-frame');check(locked)


def test_prepare_refuses_when_peak_exceeds_budget(tmp_path):
    src = make_video(tmp_path/'s.mp4', colour='gray'); rnd = make_video(tmp_path/'r.mp4', colour='white')
    shots = tmp_path/'shots.json'; shots.write_text('[{"id":"S1","scene_id":"room","start_frame":0,"end_frame":5}]')
    res = call('prepare','--source',src,'--render',rnd,'--shots',shots,'--gate','Q0_scene',
               '--out',tmp_path/'x','--max-peak-gb','0.0000001')
    assert res.returncode != 0 and 'max-peak-gb' in res.stderr, res.stderr
    assert not (tmp_path/'x').exists()


def test_prune_requires_passing_validation(tmp_path):
    root = tmp_path/'run'; (root/'frames').mkdir(parents=True)
    (root/'frames'/'frame_00000000.png').write_bytes(b'x')
    (root/'manifest.json').write_text('{"protocol":"not-a-review-manifest"}', encoding='utf-8')
    (root/'reviews.json').write_text('{}', encoding='utf-8')
    res = call('prune','--manifest',str(root/'manifest.json'),'--reviews',str(root/'reviews.json'))
    assert res.returncode != 0
    assert (root/'frames'/'frame_00000000.png').exists()
    assert not (root/'prune-receipt.json').exists()
