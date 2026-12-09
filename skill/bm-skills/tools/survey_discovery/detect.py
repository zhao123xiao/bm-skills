"""All-class detection on native RGB decoded from the source, never on a restored image or a whitebox render."""
from pathlib import Path
from fractions import Fraction
import ast,hashlib,shutil,subprocess as sp,sys
from common import *
C=Path(__file__).resolve().parent
CLASS_MAP_SHA='b9ca6fe72ccab375910ac6369f283c76332c3e310b55f18ab2f9254abe375f21'
def names():
    p=C/'coco80.json';need(hashfile(p)==CLASS_MAP_SHA,'CLASS_MAP_DRIFT');v=read(p);need(len(set(v))==len(v)==80,'WRONG_CLASS_COUNT');return v
def runtime():
    import numpy as np,cv2,onnxruntime as ort
    commands={k:Path(shutil.which(k) or '').resolve() for k in ('ffprobe','ffmpeg')};need(all(v.is_file() for v in commands.values()),'NATIVE_FFMPEG_REQUIRED');return {'numpy':np.__version__,'opencv':cv2.__version__,'onnxruntime':ort.__version__,'python':sys.version.split()[0],'class_map_sha256':CLASS_MAP_SHA,'implementation':{f:hashfile(C/f) for f in ('binding.py','detect.py','common.py')},'native_tools':{k:hashfile(v) for k,v in commands.items()}}
def geometry(w,h):
    r=min(640./w,640./h);rw=max(1,round(w*r));rh=max(1,round(h*r));return rw,rh,(640-rw)//2,(640-rh)//2
def infer(session,img):
    import cv2,numpy as np
    h,w=img.shape[:2];rw,rh,l,t=geometry(w,h);canvas=np.full((640,640,3),114,np.uint8);canvas[t:t+rh,l:l+rw]=cv2.resize(img,(rw,rh),interpolation=cv2.INTER_LINEAR);tensor=np.ascontiguousarray(canvas.transpose(2,0,1)[None],dtype=np.float32)/np.float32(255.);out=session.run(['output0'],{'images':tensor})[0];need(out.shape==(1,300,6) and np.isfinite(out).all(),'INVALID_MODEL_OUTPUT');vs=out[0];need(((vs[:,4]>=0)&(vs[:,4]<=1)).all() and (vs[:,5]==np.floor(vs[:,5])).all() and ((vs[:,5]>=0)&(vs[:,5]<80)).all(),'INVALID_MODEL_SCHEMA');ds=[];lt=lambda v,lim:max(0.,min(lim,float(v)))
    for a,b,c,d,sc,ci in vs:
        if sc<POLICY['capture_floor']:continue
        box=[lt((float(a)-l)*w/rw,w),lt((float(b)-t)*h/rh,h),lt((float(c)-l)*w/rw,w),lt((float(d)-t)*h/rh,h)];
        if box[0]<box[2] and box[1]<box[3]:ds.append({'class_id':int(ci),'score':float(sc),'xyxy_native':box})
    return ds
def decode_table(path,bound):
    info=strict(sp.check_output(['ffprobe','-v','error','-select_streams','v:0','-show_entries','stream=width,height,time_base,nb_frames:frame=best_effort_timestamp','-of','json',str(path)]));need(len(info['streams'])==1,'STREAM_COUNT');s=info['streams'][0];rr=info['frames'];need([s['width'],s['height']]==[bound['width'],bound['height']] and len(rr)==len(bound['frames']),'NATIVE_RASTER_OR_COUNT');
    for r,t in zip(rr,bound['frames']):need(int(r['best_effort_timestamp'])*clock(s['time_base'])==t['pts']*clock(t['time_base']),'DECODE_PTS_MISMATCH');

def run_detector(bound,out):
    import cv2,numpy as np,onnxruntime as ort
    out.mkdir(parents=True,exist_ok=False);base=bound['files'];p=base['source'];checks=runtime();labels=names();decode_table(p,bound);opts=ort.SessionOptions();opts.intra_op_num_threads=4;opts.inter_op_num_threads=1;opts.execution_mode=ort.ExecutionMode.ORT_SEQUENTIAL;cv2.setNumThreads(1);sess=ort.InferenceSession(str(base['weights']),sess_options=opts,providers=['CPUExecutionProvider']);need(sess.get_providers()==['CPUExecutionProvider'] and sess.get_inputs()[0].shape==[1,3,640,640] and sess.get_outputs()[0].shape==[1,300,6],'UNSUPPORTED_RUNTIME');meta=sess.get_modelmeta().custom_metadata_map;need(meta.get('task')=='detect' and ast.literal_eval(meta['names'])=={i:str(i) for i in range(len(labels))},'CLASS_HEAD_DRIFT');w,h=bound['width'],bound['height'];N=len(bound['frames']);fout=out/'detections.jsonl';child=sp.Popen(['ffmpeg','-nostdin','-loglevel','error','-threads','2','-i',str(p),'-map','0:v:0','-an','-sn','-dn','-fps_mode','passthrough','-pix_fmt','rgb24','-threads','1','-f','rawvideo','pipe:1'],stdout=sp.PIPE,stderr=sp.DEVNULL,bufsize=1<<20);total=0;raw_pins=0
    try:
        with fout.open('xb') as f:
            for r in bound['frames']:
                buf=child.stdout.read(w*h*3);need(len(buf)==w*h*3,'INCOMPLETE_DECODE');rgb=hashlib.sha256(buf).hexdigest();need(r['rgb_pin'] is None or r['rgb_pin']==rgb,'ORIGINAL_RGB_DRIFT');raw_pins+=int(bool(r['rgb_pin']));ds=infer(sess,np.frombuffer(buf,np.uint8).reshape(h,w,3));row={'source_sha256':bound['source_sha256'],'frame':r['frame'],'pts':r['pts'],'time_base':r['time_base'],'shot':r['shot'],'native_rgb_sha256':rgb,'doc':r['doc'],'detections':ds};f.write(canonical(row)+b'\n');total+=len(ds)
        need(child.stdout.read(1)==b'' and child.wait()==0,'DECODE_TERMINAL_FAILURE')
    finally:
        if child.poll() is None:child.kill();child.wait()
        child.stdout.close()
    need(hashfile(p)==bound['source_sha256'] and hashfile(base['weights'])==MODEL_SHA,'SOURCE_OR_MODEL_CHANGED');r={'schema':'bm-yolo-inference/1','state':'all_native_frames_inferred','input_role':'original_video','job_sha256':bound['job_sha256'],'source_sha256':bound['source_sha256'],'policy_sha256':fp(POLICY),'model_sha256':MODEL_SHA,'runtime':checks,'frame_count':N,'raster':[w,h],'checked_independent_rgb_pins':raw_pins,'raw_boxes':total,'rows_sha256':hashfile(fout),'claims':CLAIMS};put(out/'inference.json',r);return r

def read_detections(bound,receipt,pin):
    need(digest(pin) and hashfile(receipt)==pin,'INFERENCE_RECEIPT_DRIFT');r=read(receipt);need(r.get('schema')=='bm-yolo-inference/1' and r['state']=='all_native_frames_inferred' and r.get('input_role')=='original_video' and r['job_sha256']==bound['job_sha256'] and r['source_sha256']==bound['source_sha256'] and r['policy_sha256']==fp(POLICY) and r['model_sha256']==MODEL_SHA and r['raster']==[bound['width'],bound['height']] and r['claims']==CLAIMS,'DETECT_SUBJECT_OR_POLICY_MISMATCH');need(r['runtime']==runtime(),'EXPLICIT_RUNTIME_CHANGED_RECOMPUTE');p=Path(receipt).parent/'detections.jsonl';need(hashfile(p)==r['rows_sha256'],'DETECTION_BYTES_DRIFT');rr=lines(p);need(r['frame_count']==len(rr)==len(bound['frames']),'PARTIAL_INFERENCE');w,h=r['raster'];tot=0
    for a,b in zip(rr,bound['frames']):
        need(u(a['frame']) and type(a['pts']) is int and a['source_sha256']==r['source_sha256'] and a['frame']==b['frame'] and a['pts']*clock(a['time_base'])==b['pts']*clock(b['time_base']) and a['shot']==b['shot'] and a['doc']==b['doc'] and digest(a['native_rgb_sha256']) and (not b['rgb_pin'] or a['native_rgb_sha256']==b['rgb_pin']),'DETECT_FRAME_DRIFT');ds=a['detections'];need(type(ds)is list and len(ds)<=300,'DETECT_COUNT_INVALID');tot+=len(ds)
        for v in ds:
            box=v['xyxy_native'];need(u(v['class_id']) and v['class_id']<80 and real(v['score']) and POLICY['capture_floor']<=v['score']<=1. and len(box)==4 and all(real(x) for x in box) and 0<=box[0]<box[2]<=w and 0<=box[1]<box[3]<=h,'DETECT_BOX_INVALID')
    need(tot==r['raw_boxes'],'RAW_COUNT_DRIFT');return rr
