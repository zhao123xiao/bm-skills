"""Source-only optional supplementary measurement stage; no subprocess tool/args supplied by the graph author."""
from pathlib import Path
import hashlib,json,os,re,subprocess as sp,uuid

def sha(p):
 h=hashlib.sha256()
 with Path(p).open('rb') as f:
  for data in iter(lambda:f.read(1<<20),b''):h.update(data)
 return h.hexdigest()
def check(ok,why):
 if not ok:raise ValueError(why)
def registry():
 p=Path(os.environ['BM_SURVEY_REGISTRY']).resolve();check(sha(p)==os.environ['BM_SURVEY_REGISTRY_SHA256'],'SURVEY_REGISTRY_DRIFT');r=json.loads(p.read_text('utf8'));check(r['schema']=='bm-yolo-queue-registry/1' and sha(__file__)==r['node_sha256'],'REGISTRY_OR_NODE_DRIFT');return r
class Bind:
 @classmethod
 def INPUT_TYPES(cls):return {'required':{'job':('STRING',{'default':''}),'source_sha256':('STRING',{'default':''}),'run_id':('STRING',{'default':''})}}
 RETURN_TYPES=('STRING',);FUNCTION='run';CATEGORY='bm-skills / survey';
 @classmethod
 def IS_CHANGED(cls,**kwargs):return float('nan')
 def run(self,job,source_sha256,run_id):
  r=registry();check(re.fullmatch('[0-9a-f]{32}',run_id) and job in r['jobs'],'NO_REGISTERED_JOB');j=r['jobs'][job];check(j['source_sha256']==source_sha256 and sha(j['job'])==j['pin'],'WRONG_SOURCE_OR_JOB');return (json.dumps({'job':job,'sha':source_sha256,'run_id':run_id,'registry':os.environ['BM_SURVEY_REGISTRY_SHA256']}),)
class Detect:
 @classmethod
 def INPUT_TYPES(cls):return {'required':{'subject':('STRING',{'forceInput':True}),'cache_policy':(['fresh','pinned_reuse'],)}}
 RETURN_TYPES=('STRING',);FUNCTION='run';CATEGORY='bm-skills / survey'
 @classmethod
 def IS_CHANGED(cls,**kwargs):return float('nan')
 def run(self,subject,cache_policy):
  r=registry();s=json.loads(subject);check(s['registry']==os.environ['BM_SURVEY_REGISTRY_SHA256'] and s['job'] in r['jobs'] and re.fullmatch('[0-9a-f]{32}',s['run_id']),'SUBJECT_MISMATCH');j=r['jobs'][s['job']];check(s['sha']==j['source_sha256'] and sha(j['job'])==j['pin'],'SUBJECT_DRIFT');tool=Path(r['tool']).resolve();check(sha(r['python'])==r['python_sha256'] and all(sha(tool.parent/n)==v for n,v in r['module_sha256'].items()) and tool.name=='workflow.py','WORKER_DRIFT');root=Path(r['run_root']).resolve();out=root/s['run_id'];check(out.parent==root and not out.exists(),'DUPLICATE_RUN');argv=[r['python'],'-B',str(tool),'run','--job',j['job'],'--job-sha256',j['pin'],'--out',str(out),'--nonce',s['run_id']];
  if cache_policy=='pinned_reuse':
   ref=j.get('known_cache');check(ref and sha(ref['path'])==ref['sha256'],'CACHE_NOT_REGISTERED_OR_CHANGED');argv+=['--reuse',ref['path'],'--reuse-sha256',ref['sha256']]
  else:check(cache_policy=='fresh','INVALID_CACHE_MODE')
  res=sp.run(argv,capture_output=True,text=True,encoding='utf8',errors='replace',timeout=r['max_seconds'],env={**os.environ,'PYTHONUTF8':'1','PYTHONDONTWRITEBYTECODE':'1'});check(res.returncode==0,'YOLO_STAGE_FAILED:'+res.stderr[-280:]);rp=out/'result.json';v=json.loads(rp.read_text('utf8'));check(v['terminal']=='complete_review_candidates_only' and v['run_id']==s['run_id'] and v['job_sha256']==j['pin'] and v['source_sha256']==s['sha'] and sha(out/'supplement-queue.json')==v['queue_sha256'],'UNBOUND_TERMINAL');return (json.dumps({'subject':s,'result_sha256':sha(rp)}),)
class ReviewQueue:
 @classmethod
 def INPUT_TYPES(cls):return {'required':{'stage':('STRING',{'forceInput':True}),'expected_job':('STRING',{'default':''})}}
 RETURN_TYPES=('STRING',);FUNCTION='run';CATEGORY='bm-skills / survey';OUTPUT_NODE=True
 def run(self,stage,expected_job):
  r=registry();b=json.loads(stage);s=b['subject'];check(s['job']==expected_job and s['registry']==os.environ['BM_SURVEY_REGISTRY_SHA256'] and re.fullmatch('[0-9a-f]{32}',s['run_id']),'CROSS_FILM_OR_RUN');out=Path(r['run_root'])/s['run_id'];p=out/'result.json';check(sha(p)==b['result_sha256'],'STAGE_BYTES_DRIFT');j=json.loads(p.read_text('utf8'));check(j['run_id']==s['run_id'] and j['source_sha256']==s['sha'] and j['job_sha256']==r['jobs'][s['job']]['pin'] and sha(out/'supplement-queue.json')==j['queue_sha256'] and j['claims']['KB_write'] is False and j['claims']['automatic_keyframes']==0 and j['claims']['measured_3d'] is False,'BAD_M0_HANDOFF');res=json.dumps({**j,'result_sha256':b['result_sha256'],'result_path':str(p)},ensure_ascii=False);return {'ui':{'text':[res]},'result':(res,)}
NODE_CLASS_MAPPINGS={'BMYoloSourceBind':Bind,'BMYoloGapDetect':Detect,'BMYoloReviewQueue':ReviewQueue}
