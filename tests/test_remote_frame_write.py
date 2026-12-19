import builtins
import email
import email.message
import hashlib
import importlib
import json
import math
from pathlib import Path
import struct
import sys
import tempfile
import types
import unittest
from unittest import mock

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'scripts/frame_write'))
# Separate the two standalone scripts named common.py during whole-tree collection.
_previous_common = sys.modules.pop('common', None)
import common as c
import one_frame as cli
import receipt_service as srv
import mcp_stdio as mcp
sys.path.pop(0)
if _previous_common is not None:
    sys.modules['common'] = _previous_common
else:
    sys.modules.pop('common')


class Contract(unittest.TestCase):
    def setUp(self):
        cli.ORIGIN='https://fixture.example.test'
        self.t=tempfile.TemporaryDirectory();self.addCleanup(self.t.cleanup);self.root=Path(self.t.name);self.pkg=self.root/'package'
        self.k='20202020-5555-4000-8111-000000000001';self.doc='20202020-5555-4000-8111-000000000002'
        self.cfg=dict(kb=self.k,name='synthetic',model_id='fixture-model',tenant=3,frame=1,total=2)
        q=self.pkg/'frames/all-frames';q.mkdir(parents=True);head=dict(record_type='package',source_sha256='c'*64,decoded_frames=2,time_base='1/25');self.lines=[head]
        for i in range(2):
            raw=b'\xff\xd8\xff'+bytes([i])*5+b'\xff\xd9';p=q/f'f{i:06d}.jpg';p.write_bytes(raw);self.lines.append(dict(record_type='frame',source_frame_index=i,frame_path=p.relative_to(self.pkg).as_posix(),pts=i,time_base='1/25',frame_sha256=c.sha(raw),shot_id='S01',file_bytes=len(raw)))
        self.manifest();self.raw,self.meta=cli.select(self.pkg,1,2);self.meta.update(video='synthetic',ref_label=c.frame_label('synthetic',1,2));self.v=[1.]+[0.]*2047
        self.d=dict(id=self.doc,channel=c.CHANNEL,knowledge_base_id=self.k,tenant_id=3,embedding_model_id='fixture-model',metadata=self.meta,parse_status='completed',file_name='f000001.jpg');self.row=dict(knowledge_id=self.doc,knowledge_base_id=self.k,tenant_id=3,frame_sha=self.meta['sha256'],source_sha=self.meta['source_sha256'],content=self.meta['ref_label'],dimension=2048,embedding=self.v,chunk_type='image_vector',model_id='fixture-model',chunk_id=self.doc)
        srv.CACHE.clear()
    def manifest(self):(self.pkg/'manifest.jsonl').write_text('\n'.join(json.dumps(r) for r in self.lines),encoding='utf-8')
    def test_manifest_shape_clock_and_identity(self):
        self.assertEqual(self.meta['pts'],'1');self.assertEqual(self.meta['time_base'],'1/25'); self.assertEqual(self.meta['ref_label'],'synthetic白膜参考01')
        for key,val in [('source_frame_index',0),('frame_path','../../local-file'),('frame_sha256','0'*64),('pts','1'),('time_base','1/0'),('shot_id','/S01'),('file_bytes',0)]:
            with self.subTest(key=key):
                old=self.lines[2][key];self.lines[2][key]=val;self.manifest()
                with self.assertRaises(c.Fault):cli.select(self.pkg,1,2)
                self.lines[2][key]=old
    def test_multipart_original_bytes_and_fixed_processing(self):
        from email.parser import BytesParser
        from email import policy
        raw,ct=cli.make_form(self.raw,self.meta,'http://host.docker.internal:3317/v1');msg=BytesParser(policy=policy.default).parsebytes(b'Content-Type: '+ct.encode()+b'\r\n\r\n'+raw);parts={p.get_param('name',header='content-disposition'):p.get_payload(decode=True) for p in msg.iter_parts()};self.assertEqual(parts['file'],self.raw);cfg=json.loads(parts['process_config']);self.assertTrue(cfg['image_vector_enabled']);self.assertFalse(cfg['summary_enabled']);self.assertFalse(cfg['image_pipeline_params']['default.ocr_enabled']);self.assertNotIn('api_key',cfg['vlm_config']);self.assertEqual(json.loads(parts['metadata']),self.meta)
        with self.assertRaises(c.Fault):cli.make_form(self.raw,self.meta,'https://other.invalid/')
    def test_preflight_pins_project(self):
        a=dict(ready=True,kb_id=self.k,kb_name='synthetic',probe_frame=1,frames=2,model=c.MODEL,dim=2048);cli.ready_scope(a,self.k,'synthetic',1,2)
        for key,val in [('ready',False),('dim',1024),('model','other'),('probe_frame',0),('kb_id',self.doc),('frames',3)]:
            with self.subTest(key=key), self.assertRaises(c.Fault):cli.ready_scope({**a,key:val},self.k,'synthetic',1,2)
    def test_duplicate_search_requires_same_identity(self):
        with mock.patch.object(cli,'api_json',return_value={'data':[self.d],'total':1}):self.assertEqual(cli.scan(self.k,{},self.meta),self.doc)
        with mock.patch.object(cli,'api_json',side_effect=[{'data':[{**self.d,'channel':'web'}],'total':1},{'data':{**self.d,'channel':'web'}}]),self.assertRaises(c.Fault):cli.scan(self.k,{},self.meta)
    def test_wrong_document_denied_before_db(self):
        for change in [{'tenant_id':4},{'knowledge_base_id':self.doc},{'id':self.k},{'channel':'web'},{'metadata':{**self.meta,'frame':'0'}}]:
            with mock.patch.object(srv,'api_json',return_value={'data':dict(self.d,**change)}),mock.patch.object(srv,'dbrows') as rows,self.assertRaises(c.Fault):srv.receipt(self.cfg,{},self.doc)
            rows.assert_not_called()
    def test_pending_is_not_verified(self):
        with mock.patch.object(srv,'api_json',return_value={'data':self.d}),mock.patch.object(srv,'dbrows',return_value=[]):
            status,doc=srv.receipt(self.cfg,{},self.doc);self.assertEqual(status,202);self.assertFalse(doc['ok'])
    def test_2048_returned_only_after_actual_original_and_cosine(self):
        with mock.patch.object(srv,'api_json',return_value={'data':self.d}),mock.patch.object(srv,'dbrows',return_value=[self.row]),mock.patch.object(srv,'http',return_value=(200,self.raw)),mock.patch.object(srv,'direct',return_value=self.v):
            status,result=srv.receipt(self.cfg,{},self.doc)
            self.assertEqual(status,200);self.assertEqual(result['embedding'],self.v);self.assertEqual(result['embedding_f32le_sha256'],hashlib.sha256(struct.pack('<2048f',*self.v)).hexdigest());self.assertEqual(result['cosine'],1)
        with mock.patch.object(srv,'api_json',return_value={'data':self.d}),mock.patch.object(srv,'dbrows',return_value=[self.row]),mock.patch.object(srv,'http',return_value=(403,b'')),self.assertRaises(c.Fault):srv.receipt(self.cfg,{},self.doc)
    def test_no_pass_on_wrong_vector_or_copies(self):
        for rows,raw,v in [([self.row,self.row],self.raw,self.v),([{**self.row,'dimension':1024}],self.raw,self.v),([{**self.row,'content':'random OCR'}],self.raw,self.v),([self.row],b'wrong',self.v),([self.row],self.raw,[0.,1.]+[0.]*2046)]:
            with mock.patch.object(srv,'api_json',return_value={'data':self.d}),mock.patch.object(srv,'dbrows',return_value=rows),mock.patch.object(srv,'http',return_value=(200,raw)),mock.patch.object(srv,'direct',return_value=v),self.assertRaises(c.Fault):srv.receipt(self.cfg,{},self.doc)
    def test_credentials_and_vectors_fail_closed(self):
        h=email.message.Message()
        with self.assertRaises(c.Fault):srv.headers(h)
        h['Authorization']='Bearer example';self.assertEqual(srv.headers(h),{'Authorization':'Bearer example'});h['X-API-Key']='other'
        with self.assertRaises(c.Fault):srv.headers(h)
        for vector in [[0.]*2048,[1.]*2047,[float('nan')]*2048,[True]*2048]:self.assertFalse(c.valid_vector(vector))
    def test_stdio_tools_do_not_take_paths_or_kbs(self):
        tools=mcp.handle({'jsonrpc':'2.0','id':1,'method':'tools/list'},None)['result']['tools'];self.assertEqual(len(tools),3);self.assertFalse(next(t for t in tools if t['name']=='write_one_frame')['annotations']['readOnlyHint'])
        with mock.patch.object(mcp,'execute') as ex:
            self.assertIn('error',mcp.handle({'jsonrpc':'2.0','id':1,'method':'tools/call','params':{'name':'write_one_frame','arguments':{'kb':'other'}}},None));ex.assert_not_called()
    def test_stdio_submits_with_explicit_mode_only(self):
        cmdset=types.SimpleNamespace(package=self.pkg,kb=self.k,name='synthetic',frame=1,total=2,out=self.root,credential_file=self.root/'private')
        with mock.patch.object(mcp.subprocess,'run',return_value=types.SimpleNamespace(returncode=0,stdout='ok',stderr='')) as x:
            for k,flag in [('frame_preflight',None),('write_one_frame','--apply'),('resume_frame_receipt','--resume')]:
                mcp.execute(cmdset,k);cmd=x.call_args.args[0];self.assertEqual([s for s in cmd if s in ('--apply','--resume')],[flag] if flag else [])

if __name__=='__main__':unittest.main()
