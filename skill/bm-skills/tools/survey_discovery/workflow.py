"""bm-skills M0 source discovery: create bound job, infer/reuse, produce a sealed review queue, export a reviewed proposal.
No subcommand writes to WeKnora, mutates source frames, measures geometry or approves a scene.
"""
import argparse,datetime,sys,uuid
from pathlib import Path
C=Path(__file__).resolve().parent;sys.path.insert(0,str(C));from common import *
from binding import load_job,make_job
from detect import run_detector,read_detections,names
from proposals import build_queue,emit_handoff

def instant():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def run(job,pin,out,nonce=None,reuse=None,reuse_pin=None):
    need((reuse is None)==(reuse_pin is None),'EXTERNAL_CACHE_PIN_REQUIRED');rid=nonce or uuid.uuid4().hex;need(re.fullmatch('[a-f0-9]{32}',rid),'INVALID_EXECUTION_ID');out=Path(out);out.mkdir(parents=True,exist_ok=False);stage='bind'
    try:
        b=load_job(job,pin);stage='native_detect_or_immutable_reuse'
        if reuse is None:
            detdir=out/'inference';run_detector(b,detdir);receipt=detdir/'inference.json';rp=hashfile(receipt);mode='fresh_inference'
        else:receipt=Path(reuse).resolve();rp=reuse_pin;mode='content_pinned_reuse'
        rr=read_detections(b,receipt,rp);stage='proposal_queue';q=build_queue(b,rr,names());q.update(detector_receipt_sha256=rp,review_payload_policy_sha256=fp(POLICY));qp=out/'supplement-queue.json';put(qp,q);ref={'path':str(receipt.resolve()),'sha256':rp};res={'schema':'bm-yolo-stage-receipt/1','terminal':'complete_review_candidates_only','run_id':rid,'source_sha256':b['source_sha256'],'job_sha256':pin,'kb_id':b['kb_id'],'vector_cache_sha256':b['vector_sha256'],'infer_mode':mode,'detector_receipt':ref,'queue_sha256':hashfile(qp),'queue_semantic_sha256':fp(q),'frame_count':len(rr),'new_proposal_groups':len(q['regions']),'reasons':q['counts_by_reason'],'downstream':'independent_native_frame_review_before_any_commit','claims':CLAIMS,'completed_at':instant()};put(out/'result.json',res);return res
    except (Exception,KeyboardInterrupt) as e:
        put(out/'failed.json',{'schema':'bm-yolo-stage-failure/1','terminal':'failed','stage':stage,'error_class':type(e).__name__,'reason':str(e)[:275],'run_id':rid,'job_sha256':pin,'claims':CLAIMS});raise

def rgb_review(path,expected):
    from PIL import Image
    with Image.open(path) as img:
        need(img.format=='PNG' and getattr(img,'n_frames',1)==1,'USE_NATIVE_SINGLE_FRAME_PNG');rgb=img.convert('RGB');need(hashlib.sha256(rgb.tobytes()).hexdigest()==expected,'NATIVE_PIXEL_CONTENT_DRIFT');return img.size

def reopen_result(b,out,expected):
    rp=out/'result.json';need(hashfile(rp)==expected,'STAGE_RECEIPT_DRIFT');r=read(rp);need(r['terminal']=='complete_review_candidates_only' and r['source_sha256']==b['source_sha256'] and r['job_sha256']==b['job_sha256'] and r['claims']==CLAIMS and r['kb_id']==b['kb_id'],'INVALID_STAGE_RECEIPT');qp=out/'supplement-queue.json';need(hashfile(qp)==r['queue_sha256'],'QUEUE_BYTES_DRIFT');q=read(qp);ref=r['detector_receipt'];rows=read_detections(b,Path(ref['path']),ref['sha256']);expectedq=build_queue(b,rows,names());expectedq.update(detector_receipt_sha256=ref['sha256'],review_payload_policy_sha256=fp(POLICY));need(fp(q)==fp(expectedq)==r['queue_semantic_sha256'],'INVENTED_QUEUE');return r,q

def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='op',required=True);j=sub.add_parser('job',help='Freeze existing native single-film vector/initial-keyframe inputs. Separate JSON never rewrites them.');
    for k in ('source','frame_manifest','cache_dir','kb_snapshot','selected','weights','out'):j.add_argument('--'+k.replace('_','-'),required=True,type=Path)
    r=sub.add_parser('run',help='Detect all native frames or re-use an externally pinned completed run');v=sub.add_parser('verify',help='Verify prior official-stage receipt and rebuild queue without model inference');h=sub.add_parser('review',help='Verify approved reviewer note against native original RGB then export proposal only');
    for a in (r,v,h):a.add_argument('--job',type=Path,required=True);a.add_argument('--job-sha256',required=True)
    r.add_argument('--out',type=Path,required=True);r.add_argument('--nonce');r.add_argument('--reuse',type=Path);r.add_argument('--reuse-sha256');
    for a in (v,h):a.add_argument('--run-dir',type=Path,required=True);a.add_argument('--result-sha256',required=True)
    h.add_argument('--review',type=Path,required=True);h.add_argument('--review-sha256',required=True);h.add_argument('--native-png',required=True,type=Path);h.add_argument('--out',type=Path,required=True);args=p.parse_args()
    if args.op=='job':print(make_job(**{k:v for k,v in vars(args).items() if k!='op'}));return
    if args.op=='run':z=run(args.job,args.job_sha256,args.out,args.nonce,args.reuse,args.reuse_sha256);print(z['terminal'],z['infer_mode'],z['new_proposal_groups'],hashfile(args.out/'result.json'));return
    b=load_job(args.job,args.job_sha256);r,q=reopen_result(b,args.run_dir,args.result_sha256)
    if args.op=='verify':print('VERIFIED_BOUND_REVIEW_QUEUE',r['frame_count'],r['new_proposal_groups']);return
    need(hashfile(args.review)==args.review_sha256,'REVIEW_BYTES_DRIFT');note=read(args.review);size=rgb_review(args.native_png,note['native_rgb_sha256']);need(list(size)==[b['width'],b['height']],'NOT_NATIVE_RASTER');res=emit_handoff(b,q,note);res.update(result_sha256=args.result_sha256,review_sha256=args.review_sha256,native_png_sha256=hashfile(args.native_png));put(args.out,res);print(res['state'])
if __name__=='__main__':
    try:main()
    except (ValueError,KeyError,TypeError,OSError,RuntimeError) as e:print('BLOCKED:',str(e)[:290],file=sys.stderr);sys.exit(2)
