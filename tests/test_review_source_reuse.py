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
    p = t/'m'; subprocess.run([sys.executable,str(TOOLS/'prepare_measurement_package.py'),'--video',str(src),'--shots',str(shots),'--out',str(p)],check=True)
    return p/'manifest.jsonl', ['prepare','--source',src,'--render',rnd,'--shots',shots,'--gate','Q0_scene']


def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()


def test_locked_source_reuse_equals_native_and_remains_independent(tmp_path):
    m, cmd = case(tmp_path); a,b = tmp_path/'a',tmp_path/'b'
    for out, extra in [(a,[]),(b,['--source-package',m,'--source-package-sha256',digest(m)])]:
        v=call(*cmd,'--out',out,*extra); assert v.returncode==0,v.stderr
    data=[json.loads((f/'manifest.json').read_text()) for f in (a,b)]
    assert data[0]['frames']==data[1]['frames'] and data[1]['source_extraction']['mode']=='verified_m0_copy'
    inp=m.parent/'frames/S1/f000000.png'; copied=b/data[1]['frames'][0]['source_frame_image']; kept=digest(inp); copied.write_bytes(b'x'); assert digest(inp)==kept


def test_mismatch_fails_closed(tmp_path):
    m,cmd=case(tmp_path); out=tmp_path/'bad'; original=m.read_bytes(); locked=digest(m)
    def check(expected):
        res=call(*cmd,'--out',out,'--source-package',m,'--source-package-sha256',expected)
        assert res.returncode!=0 and not out.exists(),res.stderr
    check('0'*64)
    rows=[json.loads(x) for x in original.splitlines()]; rows[2]['pts']+=80; m.write_text('\n'.join(map(json.dumps,rows)));check(digest(m))
    m.write_bytes(original);(m.parent/'frames/S1/f000000.png').write_bytes(b'bad-cache-frame');check(locked)
