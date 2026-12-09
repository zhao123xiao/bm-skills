"""Minimal ComfyUI adapter. A fresh isolated server owns exactly one job, writes one result and exits."""
import inspect
import os
import re
from pathlib import Path
from . import contract as c

def ctx():
    root=Path(os.environ['BM3060_JOB']);out=Path(os.environ['BM3060_OUT']);nonce=os.environ['BM3060_RUN'];c.need(re.fullmatch('[0-9a-f]{32}',nonce) and out.name==nonce,'MISSING_ISOLATED_CONTEXT');j=c.validate_job(c.load(root/'job.json'));pin=os.environ['BM3060_JOB_SHA'];c.need(c.sha(root/'job.json')==pin and c.sha(root/j['media'])==j['source_sha256'],'INPUT_DRIFT');return root,out,nonce,j,pin

def device():
    import torch, comfy.model_management as mm
    dev=mm.get_torch_device();kind=dev.type;name=torch.cuda.get_device_name(dev) if kind=='cuda' else mm.get_torch_device_name(dev)
    return {'type':kind,'name':str(name),'torch':str(torch.__version__),'cuda_build':torch.version.cuda}

def target(d):return d['type']=='cuda' and bool(d['cuda_build']) and bool(re.search(r'\bRTX\s+3060\b',d['name'],re.I))

class Job:
    @classmethod
    def INPUT_TYPES(cls):return {'required':{}}
    RETURN_TYPES=('IMAGE','BOUNDING_BOX','STRING');RETURN_NAMES=('diagnostic_frames','actor_rois','subject');FUNCTION='load';CATEGORY='bm-skills / 3060'
    @classmethod
    def IS_CHANGED(cls):return float('nan')
    def load(self):
        import numpy as np,torch
        root,out,nonce,j,pin=ctx();_,frames=c.decode_video(root);boxes=[[dict(zip(('x','y','width','height'),a['xywh'])) for a in r['boxes']] for r in j['frames']];arr=np.stack([np.asarray(im,dtype=np.float32)/255 for im in frames]);return (torch.from_numpy(arr),boxes,nonce+':'+pin)

class LockedModel:
    @classmethod
    def INPUT_TYPES(cls):return {'required':{'subject':('STRING',{'forceInput':True})}}
    RETURN_TYPES=('MODEL','VAE');FUNCTION='load';CATEGORY='bm-skills / 3060'
    def load(self,subject):
        import folder_paths, comfy.sd, psutil, torch
        root,out,nonce,j,pin=ctx();c.need(subject==nonce+':'+pin,'WRONG_MODEL_SUBJECT');d=device();c.need(target(d),'TARGET_CUDA_3060_REQUIRED');p=Path(folder_paths.get_full_path_or_raise('checkpoints',c.MODEL)).resolve();c.need(p.stat().st_size==c.MODEL_BYTES and c.sha(p)==c.MODEL_HASH,'MODEL_BYTES_MISMATCH');c.need(psutil.virtual_memory().available>=2*1024**3+4*c.MODEL_BYTES,'INSUFFICIENT_SYSTEM_RAM');c.need(torch.cuda.mem_get_info()[0]>=4*1024**3,'INSUFFICIENT_FREE_VRAM');model,_,vae,*_=comfy.sd.load_checkpoint_guess_config(str(p),output_vae=True,output_clip=False,embedding_directory=folder_paths.get_folder_paths('embeddings'));return (model,vae)

def finish(subject,mode,raw=None):
    root,out,nonce,j,pin=ctx();c.need(subject==nonce+':'+pin,'WRONG_NODE_SUBJECT');d=device();r={'worker':c.WORKER,'run_id':nonce,'job_sha256':pin,'source_sha256':j['source_sha256'],'raster':j['raster'],'frame_bindings':[{k:v for k,v in row.items() if k!='boxes'} for row in j['frames']],'mode':mode,'claims':dict(c.LIMITS),'device':d,'target_3060':target(d),'observations':[],'state':'transport_only'}
    if mode=='observe':
        from comfy_extras.nodes_sdpose import SDPoseKeypointExtractor
        c.need(target(d),'TARGET_CUDA_3060_REQUIRED');r['node_source_sha256']=c.sha(inspect.getfile(SDPoseKeypointExtractor));r['model_sha256']=c.MODEL_HASH;r['observations']=c.pose_rows(j,raw);r['state']='diagnostic_2d_observations' if all(a['observation']=='candidate_2d' for row in r['observations'] for a in row['actors']) else 'needs_review_low_confidence'
    c.verify_result(j,pin,r,nonce);c.write_new(out/'result.json',r);s=c.sha(out/'result.json');return {'ui':{'text':[s]},'result':(s,)}

class Smoke:
    @classmethod
    def INPUT_TYPES(cls):return {'required':{'image':('IMAGE',),'subject':('STRING',{'forceInput':True})}}
    RETURN_TYPES=('STRING',);OUTPUT_NODE=True;FUNCTION='run';CATEGORY='bm-skills / 3060'
    def run(self,image,subject):
        _,_,_,j,_=ctx();c.need(list(image.shape)==[len(j['frames']),j['raster'][1],j['raster'][0],3],'IMAGE_SHAPE');return finish(subject,'smoke')
class Observe:
    @classmethod
    def INPUT_TYPES(cls):return {'required':{'poses':('POSE_KEYPOINT',),'subject':('STRING',{'forceInput':True})}}
    RETURN_TYPES=('STRING',);OUTPUT_NODE=True;FUNCTION='run';CATEGORY='bm-skills / 3060'
    def run(self,poses,subject):return finish(subject,'observe',poses)
NODE_CLASS_MAPPINGS={'BM3060Job':Job,'BM3060LockedModel':LockedModel,'BM3060Smoke':Smoke,'BM3060Result':Observe}
NODE_DISPLAY_NAME_MAPPINGS={k:k.replace('BM3060','BM 3060 · ') for k in NODE_CLASS_MAPPINGS}
