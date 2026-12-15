"""Read only. Bind native frame indices to the current WeKnora image-vector and measured text chunks.
No embedding/repair/upload or service configuration changes. Uses the locally installed protected reader.
"""
from pathlib import Path
import argparse,sys,json,uuid,re,hashlib
import numpy as np
from fractions import Fraction
from common import need,hashfile,put,clock as rational


def compare(src, ff, idx, vectors, dbrows, texts, keyframes, dim, cosine=.9999, header_time_base=None):
    n=len(ff);need([r['source_frame_index'] for r in ff]==list(range(n)) and [r['frame'] for r in idx]==list(range(n)),'FRAME_SET');need(vectors.shape==(n,dim) and np.isfinite(vectors).all(),'INVALID_CACHE_MATRIX')
    result=[];ks=set(keyframes);floor=1.
    need(set(texts)<=ks,'TEXT_NOT_ON_SELECTED_KEYFRAME')
    for i,(r,z,a) in enumerate(zip(ff,idx,vectors)):
        origin=z.get('same_as');k=i if origin is None else origin
        need(type(k)==int and 0<=k<=i and ff[k]['frame_sha256']==r['frame_sha256'],'UNPROVEN_ALIAS');need(k in dbrows,'MISSING_IMAGE_VECTOR:'+str(i));doc,vsha,cid,b=dbrows[k];need(doc==idx[k]['knowledge_id'] and vsha==z['sha256']==r['frame_sha256'] and z['shot']==r['shot_id'],'KB_FRAME_IDENTITY');
        need(a.shape==b.shape==(dim,) and np.isfinite(b).all(),'INVALID_KB_VECTOR');norm=float(np.linalg.norm(a)*np.linalg.norm(b));need(norm>0,'ZERO_VECTOR');score=float(np.dot(a,b)/norm);need(np.isfinite(score) and score>=cosine,'CACHE_DB_MISMATCH');floor=min(floor,score);row={'f':i,'pts':r['pts'],'time_base':r.get('time_base',header_time_base),'shot':r['shot_id'],'sha256':vsha,'doc':doc,'vector_chunk':cid,'canonical_frame':k}
        need(z['is_keyframe'] is (i in ks),'KEYFRAME_INDEX_DRIFT')
        # The standard initial commit writes scalar role metadata, not a required survey text.
        if i in ks and i in texts:
            cts,content=texts[i];row.update(text_chunk=cts,content_sha256=hashlib.sha256(content.encode()).hexdigest());match=re.search(r'```json\s*\n(.*?)\n```',content,re.S)
            if match:
                js=json.loads(match[1]);need(js.get('source_sha256',js.get('source_video_sha256'))==src and js.get('frame_index0',js.get('source_index0'))==i,'KB_SURVEY_SOURCE_MISMATCH');need(type(js.get('pts')) is int and type(r.get('pts')) is int and js['pts']*rational(js.get('time_base'))==r['pts']*rational(row['time_base']),'KB_SURVEY_PRESENTATION_MISMATCH');row['measured']=js
        result.append(row)
    need(set(dbrows)=={r['canonical_frame'] for r in result},'EXTRA_OR_MISSING_DB_FRAMES');return result,floor

def snapshot(ing,vc,source,frame_manifest,out):
    if getattr(ing,'remote',None) is not None:
        need(False, 'HOST_ONLY_SURVEY_TEXT_SNAPSHOT')
    # Use the existing skill's protected, already configured client. No re-embedding or writes.
    meta,V,idx=vc.load();b=str(uuid.UUID(ing.kb_id_by_name()));need(b==meta['kb_id'],'WRONG_KB');h,*ff=[json.loads(l) for l in frame_manifest.read_text('utf-8-sig').splitlines()];src=hashfile(source);need(h['source_sha256']==src and len(ff)==meta['total_frames'],'WRONG_FRAME_PACKAGE');vmap={};text={};roles={};
    # Read a consistent snapshot; base64 preserves full text, including newlines, in unaligned psql output.
    import base64
    sql=f'''BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;
 SELECT 'V',k.metadata::jsonb->>'frame',k.id,k.metadata::jsonb->>'sha256',c.id,e.embedding::text FROM public.knowledges k JOIN public.chunks c ON c.knowledge_id=k.id JOIN public.embeddings e ON e.chunk_id::text=c.id::text WHERE k.knowledge_base_id='{b}' AND c.knowledge_base_id='{b}' AND k.deleted_at IS NULL AND c.deleted_at IS NULL AND c.is_enabled AND c.chunk_type='image_vector' AND c.index_status='ready' AND k.parse_status='completed';
 SELECT 'K',k.metadata::jsonb->>'frame',k.id FROM public.knowledges k WHERE k.knowledge_base_id='{b}' AND k.deleted_at IS NULL AND k.custom_metadata::jsonb->>'role'='keyframe';
 SELECT 'T',k.metadata::jsonb->>'frame',c.id,replace(encode(convert_to(c.content,'UTF8'),'base64'),chr(10),'') FROM public.knowledges k JOIN public.chunks c ON c.knowledge_id=k.id WHERE k.knowledge_base_id='{b}' AND c.knowledge_base_id='{b}' AND k.deleted_at IS NULL AND c.deleted_at IS NULL AND c.is_enabled AND c.index_status='ready' AND c.chunk_type='text' AND k.custom_metadata::jsonb->>'role'='keyframe'; COMMIT;'''
    for t,*items in ing.db_rows(sql):
        f=int(items[0]);
        if t=='V':need(f not in vmap,'AMBIGUOUS_IMAGE_VECTOR');vmap[f]=(items[1],items[2],items[3],np.array(json.loads(items[4]),dtype=np.float64))
        elif t=='K':need(f not in roles,'AMBIGUOUS_KEYFRAME_ROLE');roles[f]=items[1]
        elif t=='T':need(f not in text,'AMBIGUOUS_KEYFRAME_TEXT');text[f]=(items[1],base64.b64decode(items[2]).decode())
    need(set(roles)==set(meta['keyframes']) and set(text)<=set(roles) and all(idx[f]['knowledge_id']==doc for f,doc in roles.items()),'KEYFRAME_SET_DRIFT'); rr,s=compare(src,ff,idx,V,vmap,text,meta['keyframes'],meta['dim'],header_time_base=h['time_base']);put(out,{'scope':'live read-only DB vector, selected role and optional survey text; not a new ingest/selection or model inference','source_sha256':src,'frame_manifest_sha256':hashfile(frame_manifest),'kb_id':b,'embedding_model_id':meta['embed_model_id'],'dimension':meta['dim'],'vectors_sha256':meta['vectors_sha256'],'min_cosine':s,'keyframes':meta['keyframes'],'rows':rr});print('LIVE KB',len(rr),'frames',len(text),'keyframe texts','measured',sum('measured' in r for r in rr))
