import hashlib, json, shutil, subprocess, sys
from pathlib import Path
from PIL import Image
ROOT=Path(__file__).resolve().parents[1]
TOOL=ROOT/'skill/bm-skills/tools/production_frames_validate.py'

def fixture(tmp):
    ff=shutil.which('ffmpeg'); assert ff
    video=tmp/'source.mp4'
    subprocess.run([ff,'-v','error','-f','lavfi','-i','color=c=gray:s=64x48:r=24:d=0.125','-frames:v','3','-an','-c:v','libx264','-pix_fmt','yuv420p','-y',str(video)],check=True)
    n=3; root=tmp/'run';root.mkdir(); modules={}
    for module in ('environment_camera','character_l3'):
        rows=[]
        for i in range(n):
            img=root/f'{module}_{i}.png';Image.new('RGB',(8,8),(i*20,0,0)).save(img)
            row={'source_index0':i,'state_ref':f'{module}/frame/{i}','generation_method':'interpolated_then_baked','evidence_png':img.name,'evidence_sha256':hashlib.sha256(img.read_bytes()).hexdigest()}
            if module=='character_l3': row.update(asset_sha256='a'*64,approved_rig_id='L3-rig-approved',contact_status='verified')
            rows.append(row)
        modules[module]={'frames':rows}
    doc={'protocol':'bm-production-frames/1.0','source_video':{'path':str(video),'sha256':hashlib.sha256(video.read_bytes()).hexdigest()},'frame_count':n,'modules':modules}
    manifest=root/'production.json';manifest.write_text(json.dumps(doc))
    return video,manifest,doc

def invoke(video,manifest):
    return subprocess.run([sys.executable,str(TOOL),'--manifest',str(manifest),'--source',str(video),'--approved-l3-sha256','a'*64,'--approved-rig-id','L3-rig-approved'],capture_output=True,text=True)

def test_both_modules_require_all_source_frames(tmp_path):
    v,m,_=fixture(tmp_path);p=invoke(v,m);assert p.returncode==0,p.stderr

def test_missing_middle_frame_blocks(tmp_path):
    v,m,d=fixture(tmp_path);d['modules']['environment_camera']['frames'].pop(1);m.write_text(json.dumps(d));p=invoke(v,m);assert p.returncode==2 and 'coverage/order' in p.stderr

def test_character_rig_must_be_approved(tmp_path):
    v,m,d=fixture(tmp_path);d['modules']['character_l3']['frames'][0]['approved_rig_id']='other';m.write_text(json.dumps(d));p=invoke(v,m);assert p.returncode==2 and 'approved L3' in p.stderr

def test_modified_module_frame_evidence_blocks(tmp_path):
    v,m,d=fixture(tmp_path);(m.parent/d['modules']['environment_camera']['frames'][0]['evidence_png']).write_bytes(b'tamper');p=invoke(v,m);assert p.returncode==2 and 'missing/modified' in p.stderr

def test_evidence_bytes_must_be_valid_png(tmp_path):
    v,m,d=fixture(tmp_path)
    evidence=m.parent/d['modules']['character_l3']['frames'][0]['evidence_png']
    evidence.write_bytes(b'not-a-png')
    d['modules']['character_l3']['frames'][0]['evidence_sha256']=hashlib.sha256(evidence.read_bytes()).hexdigest()
    m.write_text(json.dumps(d))
    p=invoke(v,m)
    assert p.returncode==2 and 'not a valid PNG' in p.stderr
