"""Default M0 substage entry. Use after the initial vector keyframe selection / native extraction.
The adapter uses the existing one-film config and protected skill vector-reader. No data writes to the source KB.
"""
from pathlib import Path
import argparse,os,subprocess,sys
C=Path(__file__).resolve().parent;sys.path.insert(0,str(C));from common import put,need,read,hashfile;from binding import make_job;from snapshot_reader import snapshot;from workflow import run

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--config',type=Path,required=True);p.add_argument('--env',type=Path);p.add_argument('--source',type=Path,required=True);p.add_argument('--frame-manifest',type=Path,required=True);p.add_argument('--selected',type=Path,help='Defaults to verified vector selection in the original film output.');p.add_argument('--weights',type=Path,default=Path(os.environ.get('BM_YOLO_MODEL','D:/models/vision/comfyui/detection/yolov10m.onnx')));p.add_argument('--out',type=Path,required=True);p.add_argument('--prepare-only',action='store_true',help='Only prepare a live-bound job for the Comfy graph; not a completed detection stage.');p.add_argument('--skill-tools',type=Path,help='Development override. Normally the sibling tools/ directory of this installed skill.');a=p.parse_args();tools=(a.skill_tools or C.parent).resolve();need((tools/'wb_kb_ingest.py').is_file() and (tools/'wb_vec_cache.py').is_file(),'EXISTING_BM_TOOLS_REQUIRED');sys.path.insert(0,str(tools));import wb_kb_ingest as ing,wb_vec_cache as vc
 ing.configure(str(a.config),str(a.env) if a.env else None);a.out.mkdir(exist_ok=False,parents=True);stage='live_readonly_snapshot'
 try:
  snap=a.out/'kb-snapshot.json';snapshot(ing,vc,a.source,a.frame_manifest,snap);stage='bind_to_selection';job=a.out/'job.json';pin=make_job(a.source,a.frame_manifest,ing.out_dir()/'vec-cache',snap,a.selected or ing.out_dir()/'keyframes/keyframes_selected.json',a.weights,job);from binding import load_job
  b=load_job(job,pin);put(a.out/'prepared.json',{'state':'prepared_not_executed','job_sha256':pin,'kb_snapshot_sha256':hashfile(snap),'source_sha256':b['source_sha256'],'resolved_kb_id':b['kb_id'],'rows':len(b['frames']),'vector_keyframes':len(b['vector_keyframes']),'db_transaction':'read only','previously_selected_list_changed':False});print('PREPARED',pin,flush=True)
  if not a.prepare_only:stage='full_frame_yolo';q=run(job,pin,a.out/'run');print(q['terminal'],q['new_proposal_groups'])
 except Exception as e:put(a.out/'activity-failed.json',{'stage':stage,'state':'blocked','error_class':type(e).__name__,'reason':str(e)[:300],'kb_write':False});raise
if __name__=='__main__':main()
