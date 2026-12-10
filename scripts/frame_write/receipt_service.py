"""Project-pinned, read-only attestation. No upload, SQL, path or model URL is accepted from a client."""
import base64
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import re
import struct
import subprocess
import threading
import time
import urllib.parse
from common import CHANNEL, DIMS, MAX_FRAME, MODEL, PREFIX, PROMPT, SHA, Fault, api_json, cosine, frame_label, http, ident, require, sha, valid_vector

APP='http://weknora-app:8080/api/v1'
EMBED='http://host.docker.internal:3299'
LABEL='http://host.docker.internal:3317'
SQL='SELECT entry::text FROM bm_frame_probe.results WHERE knowledge_id = :' + "'did' LIMIT 2;"
META=('video','frame','total_frames','pts','time_base','shot','role','source_file','pipeline','ref_label','source_sha256','sha256')
LIMIT=threading.BoundedSemaphore(3)
CACHE={}; LOCK=threading.Lock()


def headers(h):
    a=h.get_all('Authorization') or []; k=h.get_all('X-API-Key') or []
    require(len(a)+len(k)==1,'credentials_required',401)
    value=(a or k)[0]
    require(0<len(value)<=8192 and value.isascii() and all(32<=ord(x)<=126 for x in value) and (not a or value.startswith('Bearer ')),'bad_auth',401)
    return {'Authorization' if a else 'X-API-Key':value}


def scope(config,h):
    # Never switch tenant on behalf of the caller. Authorize both KB and document through upstream WeKnora.
    kb=api_json(APP+'/knowledge-bases/'+config['kb'],h).get('data',{})
    require(kb.get('id')==config['kb'] and kb.get('tenant_id')==config['tenant'] and kb.get('name')==config['name'],'wrong_project',403)
    require(kb.get('type')=='document' and kb.get('embedding_model_id')==config['model_id'] and kb.get('indexing_strategy',{}).get('vector_enabled') is True and kb.get('image_processing_config',{}).get('image_vector_enabled') is True,'wrong_index_configuration',409)
    return kb


def dependencies():
    m=api_json(EMBED+'/health'); s=api_json(LABEL+'/health')
    require(m.get('ok') is True and m.get('model')==MODEL and m.get('device')=='GPU' and s.get('ok') is True and s.get('model')=='whitebox-label-stub','local_dependencies_unready',503)


def dbrows(did):
    ident(did)
    p=subprocess.run(['psql','-X','-w','-qAt','-v','ON_ERROR_STOP=1','-v','did='+did],input=SQL+'\n',capture_output=True,encoding='utf-8',timeout=7)
    require(p.returncode==0,'receipt_store_unavailable',503);return [json.loads(line) for line in p.stdout.splitlines() if line.strip()]


def validate_meta(d,c):
    require(d.get('channel')==CHANNEL,'not_a_probe_document',409)
    m=d.get('metadata');require(isinstance(m,dict) and all(type(m.get(k)) is str for k in META),'missing_frame_identity',409)
    m={k:m[k] for k in META}
    f=c['frame']; tot=c['total'];require(m['frame']==str(f) and m['total_frames']==str(tot) and m['video']==c['name'] and m['role']=='all-frame' and m['pipeline']==CHANNEL and m['ref_label']==frame_label(c['name'],f,tot) and m['source_file']==f'f{f:06d}.jpg' and SHA.fullmatch(m['sha256']) and SHA.fullmatch(m['source_sha256']) and re.fullmatch(r'-?\d{1,20}',m['pts']) and re.fullmatch(r'[1-9]\d{0,10}/[1-9]\d{0,10}',m['time_base']) and re.fullmatch(r'[A-Za-z0-9_.-]{1,60}',m['shot']),'invalid_frame_identity',409)
    return m


def direct(raw):
    secret=Path('/run/secrets/model-token').read_text(encoding='utf-8-sig').strip()
    body={'model':MODEL,'messages':[{'role':'user','content':[{'type':'image_url','image_url':{'url':'data:image/jpeg;base64,'+base64.b64encode(raw).decode()}},{'type':'text','text':PROMPT}]}]}
    r=api_json(EMBED+'/v1/embeddings',{'Content-Type':'application/json','Authorization':'Bearer '+secret},json.dumps(body).encode(),timeout=85)
    v=r['data'][0]['embedding'];require(valid_vector(v),'local_model_invalid_vector',503);return v


def receipt(c,h,did):
    d=api_json(APP+'/knowledge/'+ident(did),h).get('data',{})
    require(d.get('id')==did and d.get('knowledge_base_id')==c['kb'] and d.get('tenant_id')==c['tenant'],'wrong_document_scope',403)
    m=validate_meta(d,c); status=d.get('parse_status');require(status not in ('failed','deleting'),'document_parse_failed',409)
    base={'kb_id':c['kb'],'tenant_id':c['tenant'],'knowledge_id':did,'parse_status':status}
    if status!='completed':return 202,{**base,'ok':False,'phase':'pending'}
    require(d.get('embedding_model_id')==c['model_id'],'wrong_document_model',409)
    rows=dbrows(did)
    if not rows:return 202,{**base,'ok':False,'phase':'awaiting_persisted_image_vector'}
    require(len(rows)==1,'duplicate_image_vectors',409); row=rows[0]
    require(row['knowledge_id']==did and row['knowledge_base_id']==c['kb'] and row['tenant_id']==c['tenant'] and row['frame_sha']==m['sha256'] and row['source_sha']==m['source_sha256'] and row['content']==m['ref_label'] and row['dimension']==DIMS and row['chunk_type']=='image_vector' and row['model_id']==c['model_id'],'persisted_vector_binding_mismatch',409)
    vec=row['embedding'];require(valid_vector(vec),'stored_vector_invalid',409)
    fp=sha(struct.pack('<2048f',*vec));token=(did,row['chunk_id'],fp,m['sha256'])
    # Authorize original-file access even on a cache hit; never use this as an access proxy for viewers.
    st,raw=http(APP+'/knowledge/'+did+'/download',h,limit=MAX_FRAME,timeout=30)
    require(st==200 and raw.startswith(b'\xff\xd8\xff') and sha(raw)==m['sha256'],'original_readback_failed_or_forbidden',403 if st in (401,403) else 409)
    with LOCK:
        prev=CACHE.get(token)
        if prev is not None and time.monotonic()-prev[0]<300: cos=prev[1]
        else:
            cos=cosine(vec,direct(raw));require(cos>=.9999,'image_model_cosine_mismatch',409)
            CACHE.clear();CACHE[token]=(time.monotonic(),cos)
    return 200,{**base,'metadata':m,'original_sha256':sha(raw),'chunk_id':row['chunk_id'],'chunk_type':'image_vector','dimensions':DIMS,'model':MODEL,'model_id':c['model_id'],'image_prompt':PROMPT,'embedding_f32le_sha256':fp,'embedding':vec,'cosine':cos,'ok':True}


class Handler(BaseHTTPRequestHandler):
    server_version='BMFrameReadback/1'; sys_version=''
    def log_message(self,*_):pass
    def reply(self,st,obj):
        raw=json.dumps(obj,allow_nan=False,ensure_ascii=False,separators=(',',':')).encode();self.send_response(st);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Cache-Control','private, no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
    def do_GET(self):
        if not LIMIT.acquire(blocking=False):return self.reply(429,{'error':'busy'})
        try:
            c=self.server.cfg;path=urllib.parse.urlsplit(self.path);require(not path.query and not path.fragment and not path.scheme and not path.netloc,'unknown_route',404)
            pre=path.path==PREFIX+'/preflight'; match=re.fullmatch(re.escape(PREFIX)+r'/receipt/([0-9a-f-]{36})',path.path)
            require(pre or match,'unknown_route',404);h=headers(self.headers);scope(c,h)
            if pre:
                dependencies();dbrows('00000000-0000-0000-0000-000000000000');return self.reply(200,{'ready':True,'kb_id':c['kb'],'tenant_id':c['tenant'],'kb_name':c['name'],'model':MODEL,'model_id':c['model_id'],'dim':DIMS,'probe_frame':c['frame'],'frames':c['total'],'label_url':LABEL+'/v1','write_test':'not_performed_by_preflight'})
            st,obj=receipt(c,h,match[1]);self.reply(st,obj)
        except Fault as e:self.reply(e.status,{'error':e.code})
        except (BrokenPipeError,ConnectionResetError):pass
        except Exception:self.reply(503,{'error':'readback_unavailable'})
        finally:LIMIT.release()


if __name__=='__main__':
    cfg=json.loads(Path('/run/secrets/project.json').read_text());ident(cfg['kb']);assert type(cfg['tenant']) is int and type(cfg['frame']) is int and type(cfg['total']) is int and 0<=cfg['frame']<cfg['total']
    srv=ThreadingHTTPServer(('0.0.0.0',8073),Handler);srv.cfg=cfg;srv.serve_forever()
