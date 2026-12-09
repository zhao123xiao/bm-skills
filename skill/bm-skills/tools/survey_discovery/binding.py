"""Bind the existing one-film vector/keyframe data to native video before reading any detections."""
from pathlib import Path
from fractions import Fraction
import hashlib
from common import *

FILES=('source','frame_manifest','vectors','vector_index','cache_meta','kb_snapshot','selected','weights')
def survey_record(row,index,source,shot,timestamp,selected):
    # A keyframe PNG or placeholder text is not a measurement. Even an actual
    # source-bound record proves only that a record exists, not coverage of this object.
    record=row.get('measured')
    if record is None:return False
    need(selected and isinstance(record,dict) and row.get('text_chunk') and digest(row.get('content_sha256')), 'SURVEY_WITHOUT_BOUND_SELECTED_TEXT')
    frame=record.get('frame_index0',record.get('source_index0'))
    need(record.get('source_sha256',record.get('source_video_sha256'))==source and u(frame) and frame==index and record.get('shot',shot)==shot, 'WRONG_SURVEY_SUBJECT')
    pts=record.get('pts');need(type(pts) is int and pts*clock(record.get('time_base'))==timestamp,'WRONG_SURVEY_TIME')
    return True

def load_job(path,pin):
    path=Path(path);need(digest(pin) and hashfile(path)==pin,'JOB_DIGEST_MISMATCH');j=read(path);need(j.get('schema')=='bm-yolo-survey-job/1' and j.get('purpose')=='discovery_only' and j.get('input_role')=='original_video' and j.get('kb_posture')=='read_only','SOURCE_ONLY_DISCOVERY_REQUIRED');need(set(j['inputs'])==set(FILES),'JOB_REFS_INCOMPLETE');files={}
    for k in FILES:
        ref=j['inputs'][k];raw=Path(ref['path']);p=(raw if raw.is_absolute() else path.parent/raw).resolve();need(digest(ref['sha256']) and p.is_file() and hashfile(p)==ref['sha256'],'DRIFT:'+k);files[k]=p
    need(j['inputs']['weights']['sha256']==MODEL_SHA,'UNRECOGNIZED_MODEL');d=read(files['cache_meta']);kb=read(files['kb_snapshot']);sel=read(files['selected']);hdr,*seq=lines(files['frame_manifest']);idx=lines(files['vector_index']);N=len(seq);need(N>0 and hdr.get('record_type')=='package' and j['inputs']['source']['sha256']==hdr['source_sha256']==kb['source_sha256'],'WRONG_SOURCE');need(kb['frame_manifest_sha256']==j['inputs']['frame_manifest']['sha256'],'WRONG_FRAME_MANIFEST');need(len(idx)==len(kb['rows'])==kb.get('rows_count',N)==d['total_frames']==hdr['decoded_frames']==N,'FRAME_COUNT');need(d['kb_id']==kb['kb_id']==j['kb_id'] and d['embed_model_id']==kb['embedding_model_id'] and d['dim']==kb['dimension']==2048 and d['video']==sel['video'],'KB_ID_OR_VECTOR_PROFILE');need(d['vectors_sha256']==kb['vectors_sha256']==j['inputs']['vectors']['sha256'],'VECTOR_BLOB_DRIFT');ks=d['keyframes'];need(type(ks)is list and all(u(i) and i<N for i in ks) and ks==sorted(set(ks)) and ks and kb['keyframes']==ks,'KEYFRAME_SELECTION');need([r['frame'] for r in sel['keyframes']]==ks and all(u(r['frame']) for r in sel['keyframes']),'STALE_SELECTION');import numpy as np
    v=np.load(files['vectors'],mmap_mode='r',allow_pickle=False);need(v.shape==(N,2048) and v.dtype==np.float32,'INVALID_VECTOR_MATRIX');
    for k in range(0,N,256):
        group=v[k:k+256];norm=np.linalg.norm(group,axis=1);need(np.isfinite(group).all() and np.allclose(norm,1.,atol=1e-3,rtol=0),'NONFINITE_OR_UNNORMALIZED_VECTOR')
    summary=[];dsh=hashlib.sha256();old=None;seen_shots=set();current=None;w,h=hdr['width'],hdr['height'];need(all(u(x) and x>0 for x in (w,h)),'INVALID_RASTER');cuts=[]
    for i,(a,b,z) in enumerate(zip(seq,idx,kb['rows'])):
        pts=a['pts'];tb=a.get('time_base',hdr['time_base']);t=pts*clock(tb);need(u(a['source_frame_index']) and u(b['frame']) and u(z['f']) and a['source_frame_index']==b['frame']==z['f']==i and type(pts)is int and type(z['pts']) is int and t==z['pts']*clock(z['time_base']) and (old is None or t>old),'TIME_OR_FRAME_IDENTITY');old=t;shot=a['shot_id'];sha=a['frame_sha256'];need(isinstance(shot,str) and shot and shot==b['shot']==z['shot'] and digest(sha) and sha==b['sha256']==z['sha256'],'PIXEL_OR_SHOT_IDENTITY');
        if shot!=current:
            need(shot not in seen_shots,'NONCONTIGUOUS_SHOT');seen_shots.add(shot);current=shot
            if i:cuts.append(i)
        can=b.get('same_as');can=i if can is None else can;need(u(can) and can<=i and can==z['canonical_frame'] and seq[can]['frame_sha256']==sha and isinstance(z['doc'],str) and z['doc'] and z['doc']==idx[can]['knowledge_id'] and z.get('vector_chunk'),'KB_ROW_DRIFT');need(b['is_keyframe'] is (i in ks) and type(a['is_keyframe']) is bool and (i not in ks or a['is_keyframe']),'KEYFRAME_SET_DRIFT');dsh.update(f'{i}:{sha}\n'.encode());rgb=a.get('decoded_rgb_sha256',a.get('rgb24_sha256'));need(rgb is None or digest(rgb),'INVALID_RGB_DIGEST');summary.append({'frame':i,'pts':pts,'time_base':tb,'shot':shot,'package_frame_sha256':sha,'rgb_pin':rgb,'doc':z['doc'],'is_vector_keyframe':i in ks,'package_keyframe':a['is_keyframe'],'has_bound_survey_record':survey_record(z,i,hdr['source_sha256'],shot,t,i in ks)});
    need(dsh.hexdigest()==d['frames_sha256'] and cuts==d['cuts'],'VECTOR_INDEX_FINGERPRINT_OR_CUTS');need(all(s['shot']==summary[s['frame']]['shot'] for s in sel['keyframes']),'SELECTION_WRONG_SHOT');return {'job_sha256':pin,'schema':'bm-yolo-bound/1','source_sha256':hdr['source_sha256'],'kb_id':kb['kb_id'],'vector_sha256':d['vectors_sha256'],'vector_keyframes':ks,'width':w,'height':h,'frames':summary,'files':files,'job':j}

def make_job(source,frame_manifest,cache_dir,kb_snapshot,selected,weights,out):
    cd=Path(cache_dir);paths={'source':source,'frame_manifest':frame_manifest,'vectors':cd/'vectors.f32.npy','vector_index':cd/'vector-index.jsonl','cache_meta':cd/'cache-meta.json','kb_snapshot':kb_snapshot,'selected':selected,'weights':weights};k=read(kb_snapshot);put(out,{'schema':'bm-yolo-survey-job/1','purpose':'discovery_only','input_role':'original_video','kb_posture':'read_only','kb_id':k['kb_id'],'inputs':{key:{'path':str(Path(value).resolve()),'sha256':hashfile(value)} for key,value in paths.items()}});return hashfile(out)
