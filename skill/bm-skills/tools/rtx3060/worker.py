"""Windows portable ComfyUI diagnostic worker. Only loopback; starts/stops its own process.
No shell execution, model downloads, production queue, remote credentials, database writes or production authorization.
"""
import argparse
import json
import os
import platform
import re
import shutil
import socket
import subprocess
import sys
import time
import uuid
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'nodes'/'bm3060'))
import contract as c


def files_at(root):
    return {p.relative_to(root).as_posix():c.sha(p) for p in sorted(root.rglob('*')) if p.is_file() and '__pycache__' not in p.parts and p.suffix!='.pyc'}

def check_install(root):
    pins=c.load(root/'PACKAGE.lock.json');actual={}
    for cur,dirs,files in os.walk(root):
        cur=Path(cur);dirs[:]=[x for x in dirs if x!='__pycache__' and not (cur==root and x in ('runs','returns'))]
        for name in files:
            p=cur/name; key=p.relative_to(root).as_posix()
            if key!='PACKAGE.lock.json' and p.suffix!='.pyc':actual[key]=c.sha(p)
    c.need(pins==actual,'TEST_KIT_DRIFT: extract a clean copy of the ZIP');return len(actual)

def request(port,endpoint,body=None,timeout=8):
    payload=None if body is None else c.encode(body);req=urllib.request.Request(f'http://127.0.0.1:{port}'+endpoint,data=payload,headers={'Content-Type':'application/json'});client=urllib.request.build_opener(urllib.request.ProxyHandler({}));
    with client.open(req,timeout=timeout) as resp:return c.strict(resp.read())

def check_queue_idle(q):c.need(q.get('queue_running')==[] and q.get('queue_pending')==[],'NONEMPTY_ISOLATED_QUEUE')

def model_path(comfy,opt):return (opt if opt else (comfy/'models'/'checkpoints'))/c.MODEL

def admit(port,comp,mode,mp):
    c.need(1024<=port<=65535 and port not in (8188,8189,8197,8198),'PROTECTED_OR_INVALID_PORT');c.need((comp/'main.py').is_file(),'COMFY_MAIN_NOT_FOUND');
    with socket.socket() as s:
        try:s.bind(('127.0.0.1',port))
        except OSError as exc:raise ValueError('ISOLATED_PORT_ALREADY_USED') from exc
    try:import torch, av, numpy, PIL.Image, psutil
    except ImportError as exc:raise ValueError('MISSING_PORTABLE_DEPENDENCY: '+str(exc.name)) from exc
    c.need(psutil.virtual_memory().available>=2*1024**3,'INSUFFICIENT_SYSTEM_RAM_FOR_SERVER')
    pre={'python':platform.python_version(),'torch':str(torch.__version__),'cuda_build':torch.version.cuda,'av':str(av.__version__),'mode':mode}
    if mode=='observe':
        c.need(torch.cuda.is_available() and torch.version.cuda and re.search(r'\bRTX\s+3060\b',torch.cuda.get_device_name(),re.I),'TARGET_CUDA_3060_REQUIRED');c.need(mp.is_file() and mp.stat().st_size==c.MODEL_BYTES and c.sha(mp)==c.MODEL_HASH,'MODEL_MISSING_OR_HASH_MISMATCH');c.need(psutil.virtual_memory().available>=2*1024**3+4*c.MODEL_BYTES,'INSUFFICIENT_SYSTEM_RAM');c.need(torch.cuda.mem_get_info()[0]>=4*1024**3,'INSUFFICIENT_FREE_VRAM')
    return pre

def render_log_error(hist):
    errors=[v for k,v in hist.get('status',{}).get('messages',[]) if k in ('execution_error','execution_interrupted') and isinstance(v,dict)];
    if not errors:return 'NO_SUCCESS_TERMINAL_EVENT'
    e=errors[-1];return ('NODE_FAILURE '+str(e.get('node_type',''))+' '+str(e.get('exception_type',''))+' '+str(e.get('exception_message','')).split('\n')[0])[:260]

def terminal(entry,pid,graph):
    pr=entry.get('prompt',[]);c.need(len(pr)>=3 and pr[1]==pid and c.fp({k:{'class_type':v['class_type'],'inputs':v['inputs']} for k,v in pr[2].items()})==c.fp(graph),'HISTORY_PROMPT_MISMATCH');st=entry.get('status',{});c.need(st.get('status_str')=='success' and st.get('completed') is True and any(k=='execution_success' and m.get('prompt_id')==pid for k,m in st.get('messages',[])),render_log_error(entry));c.need(len(entry.get('outputs',{}).get('4',{}).get('text',[]))==1,'OUTPUT_NODE_MISSING');return entry['outputs']['4']['text'][0]

def instance_start(a,dir,root,jhash,nonce,log,mp):
    base=dir/'server';(base/'custom_nodes').mkdir(parents=True);shutil.copytree(ROOT/'nodes'/'bm3060',base/'custom_nodes'/'bm3060',ignore=shutil.ignore_patterns('__pycache__','*.pyc'));c.need(files_at(base/'custom_nodes'/'bm3060')==files_at(ROOT/'nodes'/'bm3060'),'ADAPTER_DRIFT')
    env={**os.environ,'BM3060_JOB':str(root),'BM3060_OUT':str(dir),'BM3060_RUN':nonce,'BM3060_JOB_SHA':jhash,'PYTHONNOUSERSITE':'1','PYTHONDONTWRITEBYTECODE':'1','PYTHONIOENCODING':'utf-8','PYTHONUTF8':'1'}
    cmd=[sys.executable,'-B',str(a.comfy/'main.py'),'--listen','127.0.0.1','--port',str(a.port),'--base-directory',str(base),'--disable-auto-launch','--disable-all-custom-nodes','--whitelist-custom-nodes','bm3060','--preview-method','none']
    if a.mode=='smoke':cmd+=['--cpu']
    else:
        extra=base/'model-paths.yaml';extra.write_text('bm3060:\n  checkpoints: '+json.dumps(mp.parent.as_posix(),ensure_ascii=False)+'\n',encoding='utf8');cmd+=['--extra-model-paths-config',str(extra),'--lowvram'];
    return subprocess.Popen(cmd,cwd=a.comfy,env=env,stdout=log,stderr=subprocess.STDOUT)

def until(proc,maximum,call):
    last=None;end=time.monotonic()+maximum
    while time.monotonic()<end:
        c.need(proc.poll() is None,'ISOLATED_COMFY_EXITED: see local comfy.log')
        try:
            r=call()
            if r is not None:return r
        except urllib.error.HTTPError:raise
        except (urllib.error.URLError,TimeoutError,ConnectionError) as exc:last=exc
        time.sleep(.6)
    raise TimeoutError('ISOLATED_COMFY_TIMEOUT') from last

def run(a):
    pack=a.root.resolve();root=pack/'jobs'/a.job;nonce=uuid.uuid4().hex;d=pack/'runs'/nonce;d.mkdir(parents=True,exist_ok=False);(pack/'returns').mkdir(exist_ok=True);zpath=pack/'returns'/f'{a.job}-{a.mode}-{nonce}.zip';pin=c.sha(root/'job.json');receipt={'worker':c.WORKER,'job_id':a.job,'job_sha256':pin,'run_id':nonce,'mode':a.mode,'status':'blocked_or_failed','claims':dict(c.LIMITS)};mp=model_path(a.comfy,a.checkpoints);proc=None;log=None;stage='preflight'
    try:
        check_install(pack);j=c.validate_job(c.load(root/'job.json'));c.need(j['job_id']==a.job and c.sha(root/j['media'])==j['source_sha256'],'PACKAGE_SOURCE_MISMATCH');pre=admit(a.port,a.comfy,a.mode,mp);c.decode_video(root);graph=c.load(ROOT/'workflows'/(a.mode+'.api.json'));c.write_new(d/'prompt.json',graph);receipt['prompt_sha256']=c.sha(d/'prompt.json');stage='start';log=(d/'comfy.log').open('xb');proc=instance_start(a,d,root,pin,nonce,log,mp);stats=until(proc,150,lambda:request(a.port,'/system_stats',timeout=2));s=stats['system'];dev=stats['devices'][0];diag={'python':pre['python'],'comfy_version':s.get('comfyui_version'),'torch':pre['torch'],'reported_device':{k:dev.get(k) for k in ('name','type','vram_total','vram_free')},'ram_free':s.get('ram_free'),'port':a.port,'job_id':a.job,'run_id':nonce};c.need((dev['type']=='cpu' if a.mode=='smoke' else dev['type']=='cuda' and re.search(r'\bRTX\s+3060\b',dev['name'],re.I)),'SERVER_DEVICE_MISMATCH');check_queue_idle(request(a.port,'/queue'))
        for typ in {v['class_type'] for v in graph.values()}:
            q=request(a.port,'/object_info/'+typ);c.need(typ in q,'COMFY_NODE_MISSING:'+typ)
            if typ=='SDPoseKeypointExtractor':c.need('bboxes' in q[typ]['input'].get('optional',{}),'SDPOSE_ROI_UNSUPPORTED')
        stage='queue';queued=request(a.port,'/prompt',{'client_id':nonce,'prompt':graph});pid=queued['prompt_id'];c.need(isinstance(pid,str) and not queued.get('node_errors'),'PROMPT_REJECTED');receipt['prompt_id']=pid
        stage='execute';h=until(proc,720 if a.mode=='observe' else 120,lambda:request(a.port,'/history/'+pid,timeout=4).get(pid));observed=terminal(h,pid,graph);c.need((d/'result.json').is_file() and c.sha(d/'result.json')==observed,'UNCORRELATED_OUTPUT');r=c.load(d/'result.json');state=c.verify_result(j,pin,r,nonce);c.need(r['device']['type']==dev['type'] and r['mode']==a.mode and (a.mode=='smoke' or r['target_3060']),'WRONG_RUNTIME_OR_GRAPH');diag['device']=r['device'];c.write_new(d/'diagnostics.json',diag);receipt.update(status='completed',state=state,result_sha256=observed,target_3060=r['target_3060']);print('Completed:',state,flush=True)
    except (Exception,KeyboardInterrupt) as e:
        # A failure never contains partial pose data. Preserve any partial node output locally only.
        msg=str(e).replace(str(pack),'<KIT>').replace(str(a.comfy),'<COMFY>');receipt.update(status='blocked_or_failed',stage=stage,reason=(type(e).__name__+': '+msg)[:400]);print(receipt['reason'],flush=True)
    finally:
        if proc is not None and proc.poll() is None:
            proc.terminate()
            try:proc.wait(12)
            except subprocess.TimeoutExpired:proc.kill();proc.wait(10)
        if log:log.close()
    c.write_new(d/'run.json',receipt);paths=[d/'run.json'];
    if (d/'prompt.json').exists():paths.append(d/'prompt.json')
    if receipt['status']=='completed':paths.extend([d/'diagnostics.json',d/'result.json'])
    # Do not send console dumps, local paths, environment variables, user files or credentials.
    with zipfile.ZipFile(zpath,'x',compression=zipfile.ZIP_DEFLATED) as z:
        for p in paths:z.write(p,p.name)
        z.writestr('index.json',c.encode({p.name:c.sha(p) for p in paths}))
    print('RETURN ZIP:',zpath,flush=True);return 0 if receipt['status']=='completed' else 2

def main():
    pa=argparse.ArgumentParser(description=__doc__);su=pa.add_subparsers(dest='op',required=True);tr=su.add_parser('run');tr.add_argument('--comfy',required=True,type=Path);tr.add_argument('--mode',choices=['smoke','observe'],required=True);tr.add_argument('--job',default='solo');tr.add_argument('--port',default=8217,type=int);tr.add_argument('--checkpoints',type=Path);tr.add_argument('--root',default=ROOT,type=Path);vr=su.add_parser('verify');vr.add_argument('--job-dir',type=Path,required=True);vr.add_argument('--return-zip',type=Path,required=True);a=pa.parse_args();
    if a.op=='verify':print(c.verify_zip(a.return_zip,a.job_dir));return 0
    c.need(re.fullmatch('[a-z0-9_-]{1,48}',a.job),'INVALID_JOB_ID');a.comfy=a.comfy.resolve();return run(a)
if __name__=='__main__':sys.exit(main())
