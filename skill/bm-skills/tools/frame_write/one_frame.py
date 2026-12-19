"""Validate, submit or resume ONE manifest-bound original frame. Never selects frames or bulk uploads."""
import argparse
import getpass
import json
import os
import struct
from pathlib import Path
import re
import sys
import time
import uuid
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import wb_env
from frame_write import caption_gate
from frame_write.common import CHANNEL, DIMS, MAX_FRAME, MODEL, PREFIX, SHA, Fault, api_json, frame_label, http, ident, require, sha, valid_vector

ORIGIN = None


def select(pkg, f, total):
    pkg = pkg.resolve(strict=True); p = pkg/'manifest.jsonl'
    require(p.is_file() and p.stat().st_size <= 16*1024*1024 and p.resolve().parent == pkg, 'invalid_manifest')
    rows = [json.loads(x) for x in p.read_text(encoding='utf-8-sig').splitlines() if x.strip()]
    require(len(rows)==total+1 and len(rows)>1 and 0 <= f < total and all(isinstance(r,dict) for r in rows), 'frame_count_or_index_mismatch')
    head,*frames = rows
    require(head.get('record_type')=='package' and head.get('decoded_frames')==total and SHA.fullmatch(str(head.get('source_sha256',''))), 'wrong_package_header')
    require(all(r.get('record_type')=='frame' and type(r.get('source_frame_index')) is int and r['source_frame_index']==i for i,r in enumerate(frames)), 'non_contiguous_frame_manifest')
    r=frames[f]; fn=f'f{f:06d}.jpg'; rel='frames/all-frames/'+fn
    require(r.get('frame_path','').replace('\\','/')==rel, 'not_native_all_frame')
    target=(pkg/rel).resolve(strict=True); require(target==pkg/rel and target.is_file() and 0<target.stat().st_size<=MAX_FRAME, 'wrong_frame_path_or_size')
    raw=target.read_bytes();require(len(raw)==r.get('file_bytes') and raw.startswith(b'\xff\xd8\xff') and raw.endswith(b'\xff\xd9') and sha(raw)==r.get('frame_sha256'), 'frame_bytes_or_sha_mismatch')
    require(type(r.get('pts')) is int and re.fullmatch(r'[1-9]\d*/[1-9]\d*',str(r.get('time_base',''))) and re.fullmatch(r'[A-Za-z0-9_.-]{1,60}',str(r.get('shot_id',''))), 'bad_frame_clock_or_shot')
    if head.get('time_base'):require(head['time_base']==r['time_base'],'time_base_mismatch')
    return raw,dict(frame=str(f),total_frames=str(total),sha256=sha(raw),source_sha256=head['source_sha256'],pts=str(r['pts']),time_base=r['time_base'],shot=r['shot_id'],source_file=fn,role='all-frame',pipeline=CHANNEL)


def make_form(raw, meta, label_url):
    # No cloud caption/VLM; the only supported legacy document override is our fixed local label server.
    pc=caption_gate.processing(meta['ref_label'],label_url)
    boundary='wb'+uuid.uuid4().hex; parts=[]
    for name,value in [('file',raw),('fileName',meta['shot']+'/'+meta['source_file']),('metadata',json.dumps(meta,ensure_ascii=False)),('process_config',json.dumps(pc,ensure_ascii=False)),('enable_multimodel','true'),('channel',CHANNEL)]:
        suffix='; filename="'+meta['source_file']+'"\r\nContent-Type: image/jpeg' if name=='file' else ''
        parts += [(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"{suffix}\r\n\r\n').encode(),value if isinstance(value,bytes) else value.encode(),b'\r\n']
    parts.append(f'--{boundary}--\r\n'.encode())
    return b''.join(parts),'multipart/form-data; boundary='+boundary


def auth(args):
    if not args.credential_file and not sys.stdin.isatty():
        raise Fault("credentials_require_interactive_console_or_private_key_file")
    if args.login:
        email=input('WeKnora account (email): ').strip();pw=getpass.getpass('WeKnora password: ')
        j=api_json(ORIGIN+'/api/v1/auth/login',{'Content-Type':'application/json'},json.dumps({'email':email,'password':pw}).encode()); d=j.get('data',j);t=d.get('access_token') or d.get('token')
        require(t,'login_no_access_token');return {'Authorization':'Bearer '+t}
    tok=(args.credential_file.read_text(encoding='utf-8-sig').strip() if args.credential_file else getpass.getpass('Project-scoped WeKnora API key (hidden): ').strip())
    require(tok and '\n' not in tok and '\r' not in tok,'invalid_key');return {'X-API-Key':tok}


def persist(p,doc):
    tmp=p.with_name(p.name+'.'+uuid.uuid4().hex+'.tmp'); p.parent.mkdir(parents=True,exist_ok=True)
    with tmp.open('x',encoding='utf-8') as f:json.dump(doc,f,ensure_ascii=False,allow_nan=False);f.flush();os.fsync(f.fileno())
    os.replace(tmp,p)


def ready_scope(doc,kb,name,frame,total):
    require(doc.get('ready') is True and doc.get('kb_id')==kb and doc.get('kb_name')==name and doc.get('probe_frame')==frame and doc.get('frames')==total and doc.get('model')==MODEL and doc.get('dim')==DIMS,'preflight_scope_or_readiness_mismatch',409)


def match_doc(d,kb,meta):
    m=d.get('metadata') or {}
    return d.get('knowledge_base_id')==kb and d.get('channel')==CHANNEL and isinstance(m,dict) and all(m.get(k)==v for k,v in meta.items())


def scan(kb,h,meta):
    # Small single-frame trial, scan bounded full inventory. Reject conflicting frame and prior untimed web uploads.
    found=[]; seen=set(); base=ORIGIN+'/api/v1/knowledge-bases/'+kb+'/knowledge'; pgsize=100
    for pg in range(1,12):
        row=api_json(base+f'?page={pg}&page_size={pgsize}',h); ds=row.get('data');total=row.get('total')
        require(isinstance(ds,list) and type(total) is int and 0<=total<=1000,'unexpected_inventory_shape')
        for d in ds:
            did=ident(d.get('id'));require(did not in seen and d.get('knowledge_base_id')==kb,'inventory_changed_or_wrong_scope');seen.add(did)
            m=d.get('metadata') or {}; fn=str(d.get('file_name','')).replace('\\','/').split('/')[-1]
            if (isinstance(m,dict) and str(m.get('frame',''))==meta['frame']) or fn==meta['source_file']:
                if not match_doc(d,kb,meta):
                    detail=api_json(ORIGIN+'/api/v1/knowledge/'+did,h).get('data',{})
                    require(match_doc(detail,kb,meta),'existing_frame_conflict_no_upload',409)
                found.append(did)
        if len(seen)==total:break
        require(ds and len(seen)<total,'inventory_changed')
    require(len(seen)==total and len(found)<=1,'inventory_incomplete_or_duplicate');return found[0] if found else None


def run(args):
    global ORIGIN
    if wb_env.api_mode():
        from wb_kb_ingest_api import one_frame
        return one_frame(args)
    host, _ = wb_env.load_env(getattr(args, "env", None), args.name)
    ORIGIN = host["weknora_base"].rstrip("/")
    kb=ident(args.kb); pkg=args.package.resolve(); out=args.out.resolve()
    require(not out.is_relative_to(pkg),'store_receipt_outside_package')
    if args.credential_file:
        secret=args.credential_file.resolve(strict=True); here=Path(__file__).resolve()
        repo=next((p for p in here.parents if (p/'.git').exists()),here.parents[2])
        require(secret.is_file() and 0<secret.stat().st_size<=8192 and not any(secret.is_relative_to(x) for x in (pkg,out,repo)), 'store_credentials_outside_package_checkout_and_receipts')
    raw,meta=select(args.package,args.frame,args.total)
    meta.update(video=args.name,ref_label=frame_label(args.name,args.frame,args.total));h=auth(args)
    pre=api_json(ORIGIN+PREFIX+'/preflight',h); ready_scope(pre,kb,args.name,args.frame,args.total)
    require(pre.get('label_url')==caption_gate.LABEL_URL,'unexpected_label_endpoint',409)
    if not args.resume:
        kb_doc=api_json(ORIGIN+'/api/v1/knowledge-bases/'+kb,h).get('data') or {}
        caption_gate.check_kb(kb_doc,kb,args.name,pre['tenant_id'],pre['model_id'])
    print(f'Preflight OK: {args.total} frames, frame {args.frame}, sha256={meta["sha256"]}, model={MODEL}, dim={DIMS}',flush=True)
    if not args.apply and not args.resume:return
    out.mkdir(parents=True,exist_ok=True)
    suffix=kb+'-'+meta['source_sha256'][:16]+'-f'+meta['frame'];state=out/(suffix+'.state.json');result=out/(suffix+'.receipt.json')
    saved=json.loads(state.read_text(encoding='utf-8')) if state.is_file() else {};key=[kb,meta['source_sha256'],meta['frame'],meta['sha256'],meta['pts'],meta['time_base']]
    require(not saved or saved.get('identity')==key,'local_receipt_mismatch'); docid=saved.get('knowledge_id')
    if not docid:docid=scan(kb,h,meta)
    if not docid:
        require(args.apply and not args.resume and not saved,'no_verified_existing_record_do_not_blindly_retry',409)
        # Recheck shared KB policy immediately before the POST; never change it in this client.
        kb_doc=api_json(ORIGIN+'/api/v1/knowledge-bases/'+kb,h).get('data') or {}
        caption_gate.check_kb(kb_doc,kb,args.name,pre['tenant_id'],pre['model_id'])
        # Exclusive intent file: two simultaneous clients in the same work directory must not both post.
        with state.open('x',encoding='utf-8') as f:json.dump({'identity':key,'status':'submit_attempted'},f)
        body,ct=make_form(raw,meta,pre['label_url']);st,response=http(ORIGIN+'/api/v1/knowledge-bases/'+kb+'/knowledge/file',{**h,'Content-Type':ct},body,timeout=100)
        require(st in (200,201,409),'upload_http_'+str(st)+'_inspect_then_resume',st)
        if st==409:
            docid=scan(kb,h,meta);require(docid,'duplicate_content_not_the_same_frame',409)
        else:
            d=json.loads(response).get('data',{});docid=ident(d.get('id'));require(d.get('knowledge_base_id')==kb,'upload_wrong_kb',409)
    docid=ident(docid);persist(state,{'identity':key,'knowledge_id':docid,'status':'waiting'});print('knowledge_id='+docid,flush=True)
    deadline=time.monotonic()+args.wait
    while True:
        st,body=http(ORIGIN+PREFIX+'/receipt/'+docid,h,timeout=100)
        require(st in (200,202),'receipt_http_'+str(st)+'_do_not_upload_again',st);v=json.loads(body)
        if st==200:
            require(v.get('ok') is True and v.get('kb_id')==kb and v.get('knowledge_id')==docid and v.get('tenant_id')==pre.get('tenant_id') and v.get('metadata')==meta and v.get('model_id')==pre.get('model_id') and v.get('model')==MODEL and v.get('image_prompt')=='Represent this image.' and v.get('parse_status')=='completed' and v.get('chunk_type')=='image_vector' and v.get('dimensions')==DIMS and v.get('original_sha256')==sha(raw) and valid_vector(v.get('embedding')) and v.get('embedding_f32le_sha256')==sha(struct.pack('<2048f',*v['embedding'])) and type(v.get('cosine')) in (float,int) and .9999<=v['cosine']<=1.000001,'receipt_identity_or_vector_mismatch',409)
            v['caption_attestation']=caption_gate.confirm_caption(api_json,ORIGIN,h,kb,pre['tenant_id'],docid,meta['ref_label'],pre['model_id'],CHANNEL,meta)
            print(f"Caption verified: {caption_gate.STUB} -> {meta['ref_label']}",flush=True)
            persist(result,v);persist(state,{'identity':key,'knowledge_id':docid,'status':'verified'});print('PASS: original SHA-256, persisted image_vector[2048], direct cosine=%.8f; receipt=%s'%(v['cosine'],result));return
        if time.monotonic()>=deadline:raise Fault('pending_run_again_with_--resume_not_--apply',202)
        time.sleep(5)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--package',required=True,type=Path,help='directory containing manifest.jsonl');p.add_argument('--kb',required=True);p.add_argument('--name',required=True);p.add_argument('--frame',type=int,default=1);p.add_argument('--total',type=int,default=133);p.add_argument('--out',type=Path,default=Path('bm-frame-receipts'));p.add_argument('--wait',type=int,choices=range(0,1801),default=240,metavar='0..1800')
    p.add_argument('--env',help='machine-local WeKnora host configuration file');mode=p.add_mutually_exclusive_group();mode.add_argument('--apply',action='store_true');mode.add_argument('--resume',action='store_true');a=p.add_mutually_exclusive_group();a.add_argument('--login',action='store_true');a.add_argument('--credential-file',type=Path);args=p.parse_args()
    try:run(args)
    except wb_env.ConfigError as e:sys.exit('STOP: '+str(e))
    except (Fault,ValueError,KeyError,TypeError,OSError) as e:sys.exit('STOP: '+(e.code if isinstance(e,Fault) else type(e).__name__))


if __name__ == '__main__':
    main()
