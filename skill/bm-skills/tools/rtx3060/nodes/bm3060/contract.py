"""Portable, strictly diagnostic evidence contract. Pure stdlib except decode_video (PyAV/Pillow).
The return verifier never imports Comfy, runs code from a result, or extracts a returned ZIP.
"""
import hashlib
import io
import json
import math
import re
import zipfile
from fractions import Fraction
from pathlib import Path

WORKER='bm3060-observer/1'
MODEL='sdpose_wholebody_fp16.safetensors'
MODEL_HASH='63d01f9a7494560693b24767f4469d59c9d3266b31ff0a253e74d1e611442721'
MODEL_BYTES=1916645792
LAYOUT={'pose_keypoints_2d':18,'foot_keypoints_2d':6,'face_keypoints_2d':70,'hand_left_keypoints_2d':21,'hand_right_keypoints_2d':21}
LIMITS={'source_motion_3d':False,'identity_automatically_verified':False,'contact_verified':False,'Q0':'not_reviewed','Q1':'not_run','retarget_ready':False,'release':False}

def need(ok,reason):
    if not ok: raise ValueError(reason)

def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for block in iter(lambda:f.read(1<<20),b''):h.update(block)
    return h.hexdigest()

def encode(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf8')
def fp(x):return hashlib.sha256(encode(x)).hexdigest()
def strict(raw):
    def pairs(items):
        d={}
        for k,v in items:
            need(k not in d,'DUPLICATE_KEY');d[k]=v
        return d
    def bad(v):raise ValueError('NONFINITE_JSON')
    return json.loads(raw,object_pairs_hook=pairs,parse_constant=bad)
def load(p):return strict(Path(p).read_bytes())
def write_new(p,j):
    with Path(p).open('xb') as f:f.write(encode(j)+b'\n')
def digest(x):return isinstance(x,str) and re.fullmatch('[0-9a-f]{64}',x) is not None
def uint(x):return type(x) is int and x>=0
def clock(x):
    need(type(x) is str and re.fullmatch(r'[1-9]\d*/[1-9]\d*',x),'INVALID_TIME_BASE');return Fraction(x)

def validate_job(j):
    need(j.get('schema')=='bm3060-job/1' and j.get('worker')==WORKER and j.get('purpose')=='diagnostic_only' and j.get('q0_authorization') is False,'TEST_JOBS_ONLY');need(re.fullmatch('[a-z0-9_-]{1,48}',j['job_id']) and j['media']=='clip.mp4','WRONG_JOB_SOURCE');need(digest(j['source_sha256']) and digest(j['parent_source_sha256']) and digest(j['model_sha256']) and j['model_sha256']==MODEL_HASH,'SOURCE_OR_MODEL_IDENTITY');w,h=j['raster'];pw,ph=j['parent_raster'];need(all(type(x)is int and x>0 for x in (w,h,pw,ph)) and w*h<=1024*1024,'INVALID_DIAGNOSTIC_RASTER');need(j['axis']=='upper_left_xy_pixels' and j['parent_mapping']=='full_raster_resize_no_crop','UNKNOWN_COORDINATES');n=len(j['frames']);need(1<=n<=16 and 1<=len(j['actors'])<=4 and len(set(j['actors']))==len(j['actors']) and all(re.fullmatch('actor_[a-z0-9_]+',a) for a in j['actors']),'JOB_LIMIT_OR_ROSTER');prev=-1;prev_parent=-1;prev_f=-1
    for i,row in enumerate(j['frames']):
        need(set(row)=={'frame','pts','time_base','parent_frame','parent_pts','parent_time_base','shot','boxes'} and type(row['frame']) is int and row['frame']==i and uint(row['pts']) and uint(row['parent_frame']) and uint(row['parent_pts']),'FRAME_IDENTITY');t=row['pts']*clock(row['time_base']);tp=row['parent_pts']*clock(row['parent_time_base']);need(t>prev and tp>prev_parent and row['parent_frame']>prev_f and row['shot'],'NONMONOTONIC_TIME');
        if i==0:offset=tp-t
        need(tp-t==offset,'DERIVATIVE_CLOCK_DRIFT');prev,prev_parent,prev_f=t,tp,row['parent_frame'];need([r['actor'] for r in row['boxes']]==j['actors'],'ROSTER_MISMATCH');
        for r in row['boxes']:
            x,y,bw,bh=r['xywh'];need(all(uint(v) for v in (x,y,bw,bh)) and bw>0 and bh>0 and x+bw<=w and y+bh<=h,'INVALID_NATIVE_ROI')
    return j

def decode_video(job_dir):
    import av
    root=Path(job_dir);j=validate_job(load(root/'job.json'));p=root/j['media'];need(p.is_file() and sha(p)==j['source_sha256'],'SOURCE_HASH_MISMATCH');frames=[]
    with av.open(str(p)) as container:
        need(len(container.streams.video)==1,'STREAM_COUNT');s=container.streams.video[0]
        for i,frame in enumerate(container.decode(s)):
            need(i<len(j['frames']) and [frame.width,frame.height]==j['raster'] and frame.pts is not None and frame.time_base is not None,'DECODE_FRAME_MISMATCH');r=j['frames'][i];need(frame.pts*Fraction(frame.time_base)==r['pts']*clock(r['time_base']),'VIDEO_PTS_MISMATCH');frames.append(frame.to_image().convert('RGB'))
    need(len(frames)==len(j['frames']),'INCOMPLETE_DECODE');return j,frames

def pose_rows(j,frames):
    need(type(frames) is list and len(frames)==len(j['frames']),'PARTIAL_OUTPUT');out=[];w,h=j['raster']
    for r,f in zip(j['frames'],frames):
        need(type(f)is dict and (f.get('canvas_width'),f.get('canvas_height'))==(w,h) and type(f.get('people')) is list and len(f['people'])==len(r['boxes']),'PERSON_COUNT_OR_CANVAS');actors=[]
        for roi,person in zip(r['boxes'],f['people']):
            need(type(person)is dict and set(person)==set(LAYOUT),'UNKNOWN_POSE_LAYOUT')
            for field,n in LAYOUT.items():
                vs=person[field];need(type(vs) is list and len(vs)==3*n,'TRUNCATED_LANDMARKS');need(all(type(v) in (int,float) and math.isfinite(v) for v in vs),'NONFINITE_KEYPOINTS_NO_SUBSTITUTION')
            # Low scores remain evidence. Never encode missing data as a valid skeleton at the origin.
            scores=person['pose_keypoints_2d'][2::3];joint_count=sum(v>=.30 for v in scores);actors.append({'actor':roi['actor'],'evidence':'supplied_roi_order_not_identity_verification','body_joints_score_ge_0_30':joint_count,'observation':'candidate_2d' if joint_count>=3 else 'low_confidence','keypoints':person})
        out.append({**{k:v for k,v in r.items() if k!='boxes'},'actors':actors})
    return out

def verify_result(j,job_hash,r,nonce):
    need(r.get('worker')==WORKER and r.get('job_sha256')==job_hash and r.get('source_sha256')==j['source_sha256'] and r.get('run_id')==nonce and re.fullmatch('[0-9a-f]{32}',nonce) and r.get('claims')==LIMITS,'WRONG_RETURN_SUBJECT'); need(r['raster']==j['raster'] and r['mode'] in ('observe','smoke'),'WRONG_RETURN_MODE');need(isinstance(r.get('device'),dict) and r['device'].get('type') in ('cpu','cuda','xpu','mps','privateuseone'),'DEVICE_UNKNOWN');need(isinstance(r.get('target_3060'),bool),'DEVICE_STATUS');dev=r['device']; tgt=dev['type']=='cuda' and bool(dev.get('cuda_build')) and re.search(r'\bRTX\s+3060\b',str(dev.get('name','')),re.I) is not None;need(r['target_3060']==tgt,'DEVICE_MISLABEL');need(r['frame_bindings']==[{k:v for k,v in row.items() if k!='boxes'} for row in j['frames']],'RETURN_CLOCK_OR_FRAME');
    if r['mode']=='smoke':need(r['state']=='transport_only' and r['observations']==[] and not r.get('model_sha256'),'SMOKE_IS_NOT_MOTION')
    else:
        need(r['target_3060'] and r.get('model_sha256')==MODEL_HASH and digest(r.get('node_source_sha256')) and len(r['observations'])==len(j['frames']),'MISSING_MODEL_OR_OBSERVATIONS');raw=[{'canvas_width':j['raster'][0],'canvas_height':j['raster'][1],'people':[a['keypoints'] for a in row['actors']]} for row in r['observations']];expected=pose_rows(j,raw);need(fp(r['observations'])==fp(expected),'ACTOR_CLOCK_OR_QUALITY_DRIFT');state='diagnostic_2d_observations' if all(a['observation']=='candidate_2d' for row in expected for a in row['actors']) else 'needs_review_low_confidence';need(r['state']==state,'FALSE_QUALITY_PASS')
    return r['state']

def verify_zip(p,job_dir):
    root=Path(job_dir);j=validate_job(load(root/'job.json'));job_hash=sha(root/'job.json');need(sha(root/j['media'])==j['source_sha256'],'ORIGINAL_SOURCE_CHANGED')
    with zipfile.ZipFile(p) as z:
        infos=z.infolist();names=[x.filename for x in infos];need(len(infos)<=9 and len(set(names))==len(names) and all('/' not in n and '\\' not in n and n in {'index.json','run.json','result.json','diagnostics.json','console-tail.txt','prompt.json'} for n in names) and all(i.file_size<=6_000_000 for i in infos),'INVALID_RETURN_MEMBERS');idx=strict(z.read('index.json'));need(set(idx)==set(names)-{'index.json'} and all(hashlib.sha256(z.read(k)).hexdigest()==v for k,v in idx.items()),'RETURN_HASH_DRIFT');run=strict(z.read('run.json'));need(run['job_sha256']==job_hash and run['job_id']==j['job_id'] and re.fullmatch('[0-9a-f]{32}',run['run_id']) and run['claims']==LIMITS and run['mode'] in ('observe','smoke'),'WRONG_RETURN_JOB');
        if run['status']!='completed':need(run['status']=='blocked_or_failed' and 'result.json' not in names and isinstance(run.get('reason'),str) and bool(run['reason']),'INVALID_FAILURE_RECEIPT');return 'blocked_or_failed'
        need({'result.json','prompt.json','diagnostics.json'}<=set(idx) and re.fullmatch(r'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}',str(run.get('prompt_id',''))) and run['prompt_sha256']==hashlib.sha256(z.read('prompt.json')).hexdigest(),'MISSING_TERMINAL_EVIDENCE');expected_graph=load(Path(__file__).resolve().parents[2]/'workflows'/(run['mode']+'.api.json'));need(fp(strict(z.read('prompt.json')))==fp(expected_graph),'WRONG_FROZEN_GRAPH');r=strict(z.read('result.json'));need(run.get('state')==r['state'] and run.get('target_3060') is r['target_3060'] and r['mode']==run['mode'] and run['result_sha256']==idx['result.json'] and r['device']==strict(z.read('diagnostics.json'))['device'],'RUN_AND_RESULT_MISMATCH');return verify_result(j,job_hash,r,run['run_id'])
