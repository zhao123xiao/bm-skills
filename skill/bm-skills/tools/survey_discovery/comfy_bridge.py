"""Build a sealed, local ComfyUI registry or submit a three-node API graph. Never changes an existing server.
Server operator supplies BM_SURVEY_REGISTRY + SHA on a dedicated locally bound instance only.
"""
import argparse,copy,json,os,re,subprocess as sp,sys,time,uuid,socket,urllib.request,urllib.error
from pathlib import Path
C=Path(__file__).resolve().parent;sys.path.insert(0,str(C));from common import *
from binding import load_job
from detect import read_detections
MODULES=('workflow.py','common.py','detect.py','binding.py','proposals.py','coco80.json')

def seal(jobs,caches,run_root,out,max_seconds=14400):
    need(type(max_seconds)is int and max_seconds>=1 and set(caches)<=set(jobs),'BAD_REGISTRY');records={};run_root=Path(run_root).resolve();run_root.mkdir(parents=True,exist_ok=True)
    for n,(p,pin) in jobs.items():
        need(re.fullmatch('[a-zA-Z0-9_-]{1,64}',n),'INVALID_JOB_NAME');b=load_job(p,pin);records[n]={'job':str(Path(p).resolve()),'pin':pin,'source_sha256':b['source_sha256']};
        if n in caches:
            cache,cpin=caches[n];read_detections(b,Path(cache),cpin);records[n]['known_cache']={'path':str(Path(cache).resolve()),'sha256':cpin}
    reg={'schema':'bm-yolo-queue-registry/1','run_root':str(run_root),'jobs':records,'python':str(Path(sys.executable).resolve()),'python_sha256':hashfile(sys.executable),'tool':str(C/'workflow.py'),'node_sha256':hashfile(C/'comfy/bm_survey_discovery/__init__.py'),'module_sha256':{n:hashfile(C/n) for n in MODULES},'max_seconds':max_seconds,'default_8189':False};put(out,reg);return hashfile(out)

def http(port,endpoint,body=None):
    req=urllib.request.Request(f'http://127.0.0.1:{port}'+endpoint,data=canonical(body) if body is not None else None,headers={'Content-Type':'application/json'});op=urllib.request.build_opener(urllib.request.ProxyHandler({}));
    with op.open(req,timeout=15) as r:return strict(r.read())

def dispatch(port,reg,job,cache_policy,out,*,source_override=None,expected_override=None):
    need(1024<=port<=65535 and port not in (8188,8189,8197,8198,8203) and cache_policy in ('fresh','pinned_reuse'),'PROTECTED_OR_INVALID_PORT');out=Path(out);out.mkdir(exist_ok=False,parents=True);g=read(C/'workflows/discovery.api.json');rid=uuid.uuid4().hex;item=reg['jobs'][job];g['1']['inputs'].update(job=job,source_sha256=source_override or item['source_sha256'],run_id=rid);g['2']['inputs']['cache_policy']=cache_policy;g['3']['inputs']['expected_job']=expected_override or job;put(out/'submitted.json',{'run_id':rid,'graph_sha256':fp(g),'graph':g,'port':port});que=http(port,'/prompt',{'client_id':rid,'prompt':g});pid=que['prompt_id'];need(isinstance(pid,str) and not que.get('node_errors'),'GRAPH_INVALID');put(out/'dispatch.json',{'prompt_id':pid,'run_id':rid});end=time.monotonic()+reg['max_seconds']+120;h=None
    while time.monotonic()<end:
        h=http(port,'/history/'+pid).get(pid)
        if h:break
        time.sleep(.6)
    need(h and len(h.get('prompt',[]))>=3 and h['prompt'][1]==pid,'NONTERMINAL_OR_WRONG_HISTORY');need(fp({k:{'class_type':n['class_type'],'inputs':n['inputs']} for k,n in h['prompt'][2].items()})==fp(g),'HISTORY_GRAPH_DRIFT');tt=h['status'];msgs=[(k,v) for k,v in tt['messages'] if v.get('prompt_id')==pid];ok=tt['status_str']=='success' and tt['completed'] is True and any(k=='execution_success' for k,v in msgs);v=None;reason=None
    if ok:
        v=strict(h['outputs']['3']['text'][0]);p=Path(reg['run_root'])/rid/'result.json';s=read(p);need(hashfile(p)==v['result_sha256'] and s['source_sha256']==item['source_sha256'] and s['run_id']==rid and s['claims']==CLAIMS and v['queue_sha256']==s['queue_sha256'] and v['infer_mode']==s['infer_mode'] and s['job_sha256']==item['pin'],'MISSING_BOUND_WORKER');
    else:
        reason=[str(m.get('exception_message','')).strip()[:300] for k,m in msgs if k in ('execution_error','execution_interrupted')];need(reason,'NO_TERMINAL_ERROR_EVENT')
    r={'state':'complete_review_candidates_only' if ok else 'failed','run_id':rid,'prompt_id':pid,'graph_sha256':fp(g),'reason':reason,'worker':v,'next_stage_enabled':bool(ok),'eligible_for_KB_write':False,'eligible_for_Q0':False};put(out/'result.json',r);return r
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);subs=p.add_subparsers(dest='op',required=True);a=subs.add_parser('seal');a.add_argument('--job',nargs=3,action='append',metavar=('KEY','FILE','EXTERNALLY_PINNED_SHA'),required=True);a.add_argument('--cache',nargs=3,action='append',metavar=('KEY','FILE','EXTERNALLY_PINNED_SHA'),default=[]);a.add_argument('--run-root',required=True,type=Path);a.add_argument('--out',required=True,type=Path);b=subs.add_parser('submit');b.add_argument('--port',type=int,default=8204);b.add_argument('--registry',required=True,type=Path);b.add_argument('--registry-sha256',required=True);b.add_argument('--job',required=True);b.add_argument('--cache-policy',choices=['pinned_reuse','fresh'],default='fresh');b.add_argument('--out',required=True,type=Path);o=p.parse_args()
 if o.op=='seal':
    need(len({x[0] for x in o.job})==len(o.job) and len({x[0] for x in o.cache})==len(o.cache),'DUPLICATE_REGISTRATION');print(seal({k:(Path(v),s) for k,v,s in o.job},{k:(Path(v),s) for k,v,s in o.cache},o.run_root,o.out))
 else:
    need(hashfile(o.registry)==o.registry_sha256,'EXTERNAL_REGISTRY_PIN');r=dispatch(o.port,read(o.registry),o.job,o.cache_policy,o.out);print(r['state'],r['prompt_id']);sys.exit(0 if r['next_stage_enabled'] else 2)
