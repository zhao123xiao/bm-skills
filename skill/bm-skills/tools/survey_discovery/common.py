"""Content-bound, UTF-8, append-only workflow files. Source-space proposals are not measured objects."""
from pathlib import Path
from fractions import Fraction
import hashlib,json,math,re

STAGE='bm-yolo-gap-review/1'
MODEL_SHA='89b526498a6d55f869a6ab52e3a2eb20ad45b3711c1f7de3dd9ca0b399dfd6d7'
POLICY={'model_hash':MODEL_SHA,'input':'letterbox-rgb-640-bilinear','provider':'CPUExecutionProvider','capture_floor':0.25,'primary':0.25,'input_role':'original_video','role':'asset_and_missing_keyframe_proposals_only','cross_label_conflict_iou':0.90,'max_group_frames':12,'temporal_association_iou':0.25,'minimum_cluster_evidence':'none; any single native frame can still be a candidate','tiles':'off_in_default_full_frame_stage','runtime_contract':'onnx-fixed-1-3-640-640--1-300-6/v1'}
CLAIMS={'automatic_keyframes':0,'new_confirmed_assets':0,'measured_3d':False,'physical_scale':None,'Q0':'not_reviewed','KB_write':False,'visual_pass':False}

def need(x,why):
    if not x:raise ValueError(why)
def digest(s):return type(s)is str and re.fullmatch(r'[a-f0-9]{64}',s) is not None
def canonical(d):return json.dumps(d,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def fp(d):return hashlib.sha256(canonical(d)).hexdigest()
def hashfile(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for b in iter(lambda:f.read(1048576),b''):h.update(b)
    return h.hexdigest()
def strict(raw):
    def pairs(items):
        d={}
        for k,v in items:need(k not in d,'DUPLICATE_JSON_KEY');d[k]=v
        return d
    def reject(s):raise ValueError('NONFINITE_JSON')
    return json.loads(raw,object_pairs_hook=pairs,parse_constant=reject)
def read(p):return strict(Path(p).read_text(encoding='utf-8-sig'))
def lines(p):
    with Path(p).open(encoding='utf-8-sig') as f:return [strict(l) for l in f if l.strip()]
def put(p,d):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('xb') as f:f.write(json.dumps(d,ensure_ascii=False,indent=2,allow_nan=False).encode()+b'\n')
def u(v):return type(v)is int and v>=0
def real(v):return type(v) in (float,int) and math.isfinite(v)
def clock(s):
    need(type(s)is str and re.fullmatch(r'[1-9]\d*/[1-9]\d*',s),'INVALID_TIME_BASE');return Fraction(s)
def iou(a,b):
    w=max(0.,min(a[2],b[2])-max(a[0],b[0]));h=max(0.,min(a[3],b[3])-max(a[1],b[1]));i=w*h;total=(a[2]-a[0])*(a[3]-a[1])+(b[2]-b[0])*(b[3]-b[1])-i;return i/total if total>0 else 0.
