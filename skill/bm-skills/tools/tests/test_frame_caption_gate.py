"""FV-03 acceptance/rejection, runnable from the extracted Skill with stdlib only."""
import copy
import http.server
import json
from pathlib import Path
import subprocess
import sys
import threading
import unittest
from unittest.mock import patch

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))
from frame_write import caption_gate as gate, common, one_frame
import wb_label_stub as stub


class CaptionRoute(unittest.TestCase):
    def setUp(self):
        self.label = common.frame_label('synthetic', 1, 133)
        self.doc = '20202020-5555-4000-8111-000000000002'
        self.kb = '20202020-5555-4000-8111-000000000001'
        self.meta = {'ref_label': self.label, 'frame':'1', 'sha256':'a'*64}
        self.kbrec = dict(id=self.kb,name='synthetic',tenant_id=8,type='document',embedding_model_id='real-image-model',
                          indexing_strategy={'wiki_enabled':False,'vector_enabled':True},image_processing_config={'image_vector_enabled':True})
        self.record = dict(id=self.doc,knowledge_base_id=self.kb,tenant_id=8,channel=common.CHANNEL,parse_status='completed',
                           embedding_model_id='real-image-model',metadata={**self.meta,'process_overrides':gate.processing(self.label,gate.LABEL_URL)})
        self.span = dict(name='multimodal.image[0]',attempt=1,knowledge_id=self.doc,status='done',output={
            'vlm_model_id':'legacy_inline','outcome':'done','caption.result':'done','ocr.result':'skipped_disabled',
            'caption.preview':self.label,'caption.chars':len(self.label),'image_vector':'indexed','indexed':True,
            'config':{'default.ocr_enabled':False,'default.caption_enabled':True}})
        self.root = dict(name='knowledge_processing',knowledge_id=self.doc,attempt=1,status='done',children=[self.span],
                         output={k:False for k in ('enqueued_summary','enqueued_wiki','enqueued_question','enqueued_graph','enqueued_auto_tag')})
        self.trace = dict(knowledge_id=self.doc,parse_status='completed',trace=self.root,attempt=1,latest_attempt=1,current_attempt=1)

    def attest(self):
        def read(url, headers):
            self.assertEqual(headers,{'test':'not-a-credential'})
            self.assertTrue(url.startswith('https://example.invalid/api/v1/knowledge/'+self.doc))
            return {'data':self.trace if url.endswith('/spans') else self.record}
        return gate.confirm_caption(read,'https://example.invalid',{'test':'not-a-credential'},self.kb,8,self.doc,
                                    self.label,'real-image-model',common.CHANNEL,self.meta)

    def test_positive_requires_stored_route_and_actual_execution(self):
        a=self.attest();self.assertTrue(a['verified']);self.assertEqual(a['label'],'synthetic白膜参考001');self.assertEqual(a['model'],stub.MODEL)

    def test_cloud_model_id_overrides_inline_name_and_fails(self):
        self.record['metadata']['process_overrides']['vlm_config']['model_id']='real-cloud-vlm'
        self.assertEqual(self.span['output']['image_vector'],'indexed')
        with self.assertRaisesRegex(common.Fault,'wrong_stored_caption_route'):self.attest()

    def test_execution_route_and_exact_caption_are_independent_of_dimension(self):
        for key,value in [('vlm_model_id','cloud-vlm'),('caption.preview','wrong'),('caption.chars',1),('caption.result','failed'),('ocr.result','done'),('image_vector','skipped'),('indexed',False)]:
            with self.subTest(key=key),patch.dict(self.span['output'],{key:value}),self.assertRaises(common.Fault):self.attest()
        with patch.dict(self.span['output']['config'],{'default.ocr_enabled':True}),self.assertRaises(common.Fault):self.attest()

    def test_ambiguous_missing_or_old_attempt_is_not_a_pass(self):
        for children in ([],[self.span,copy.deepcopy(self.span)]):
            with patch.dict(self.root,{'children':children}),self.assertRaises(common.Fault):self.attest()
        for part,change in [(self.trace,{'current_attempt':2}),(self.span,{'knowledge_id':self.kb}),(self.root,{'status':'running'}),(self.record,{'channel':'web'})]:
            with patch.dict(part,change),self.assertRaises(common.Fault):self.attest()

    def test_clean_current_attempt_does_not_erase_an_unknown_prior_attempt(self):
        self.trace.update(attempt=2, latest_attempt=2, current_attempt=2)
        self.root['attempt']=self.span['attempt']=2
        with self.assertRaisesRegex(common.Fault,'earlier_caption_attempt_requires_manual_audit'):self.attest()

    def test_background_model_work_not_a_caption_only_pass(self):
        for key in self.root['output']:
            with self.subTest(key=key),patch.dict(self.root['output'],{key:True}),self.assertRaises(common.Fault):self.attest()
        with patch.dict(self.root,{'output':{}}),self.assertRaises(common.Fault):self.attest()

    def test_preflight_refuses_wiki_autotag_and_wrong_scope(self):
        check=lambda:gate.check_kb(self.kbrec,self.kb,'synthetic',8,'real-image-model')
        check()
        for part,change in [(self.kbrec,{'tenant_id':1}),(self.kbrec,{'auto_tag_config':{'enabled':True}}),(self.kbrec,{'indexing_strategy':{'vector_enabled':True}}),(self.kbrec['indexing_strategy'],{'wiki_enabled':True})]:
            with patch.dict(part,change),self.assertRaises(common.Fault):check()

    def test_no_credential_or_data_in_client_help_and_zip_entrypoints_work(self):
        for script in ('one_frame.py','mcp_stdio.py'):
            p=subprocess.run([sys.executable,'-B',str(TOOLS/'frame_write'/script),'--help'],capture_output=True)
            self.assertEqual(p.returncode,0,p.stderr);self.assertIn(b'--package',p.stdout)

    def test_unknown_url_or_marker_is_rejected_before_post(self):
        for label,url in [('foo', 'https://example.invalid/v1'),('bad<<WB_LABEL:x>>',gate.LABEL_URL),('bad\nlabel',gate.LABEL_URL)]:
            with self.assertRaises(common.Fault):gate.processing(label,url)
        c=gate.processing(self.label,gate.LABEL_URL);self.assertEqual(c['vlm_config']['model_name'],stub.MODEL)
        self.assertFalse(c['question_generation_config']['enabled']);self.assertFalse(c['summary_enabled']);self.assertFalse(c['graph_enabled'])

    def test_real_stub_returns_422_not_fake_generic_caption(self):
        with http.server.ThreadingHTTPServer(('127.0.0.1',0),stub.H) as s:
            s.allowed_labels={self.label};thread=threading.Thread(target=s.serve_forever,daemon=True);thread.start()
            try:
                url='http://127.0.0.1:%d/v1/chat/completions'%s.server_port
                marker='<<WB_LABEL:'+self.label+'>>'
                for txt,status in [(marker,200),('',422),('<<WB_LABEL:wrong>>',422),(marker+' <<WB_LABEL:oops',422),(marker+' <<WB_LABEL:other>>',422)]:
                    data=json.dumps({'messages':[{'role':'user','content':txt}]}).encode();code,b=common.http(url,{'Content-Type':'application/json'},data);self.assertEqual(code,status)
                    if code==200:self.assertEqual(json.loads(b)['choices'][0]['message']['content'],self.label)
                    else:self.assertNotIn('choices',json.loads(b))
            finally:s.shutdown();thread.join(2)

    def test_preflight_failure_or_unknown_endpoint_never_submits(self):
        import tempfile,types
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);args=types.SimpleNamespace(kb=self.kb,package=root/'pkg',out=root/'out',credential_file=None,frame=1,total=133,name='synthetic',apply=True,resume=False,wait=0)
            pre={'ready':True,'kb_id':self.kb,'tenant_id':8,'kb_name':'synthetic','probe_frame':1,'frames':133,'model':common.MODEL,'model_id':'real-image-model','dim':2048,'label_url':gate.LABEL_URL}
            cases=[[common.Fault('unavailable',503)],[{**pre,'label_url':'https://other.invalid/v1'}],[pre,{'data':{**self.kbrec,'auto_tag_config':{'enabled':True}}}]]
            for replies in cases:
                with patch.object(one_frame.wb_env,'api_mode',return_value=False),patch.object(one_frame.wb_env,'load_env',return_value=({'weknora_base':'https://example.invalid'},'fixture')),patch.object(one_frame,'select',return_value=(b'image',{'sha256':'a'*64})),patch.object(one_frame,'auth',return_value={}),patch.object(one_frame,'api_json',side_effect=replies),patch.object(one_frame,'http') as post,self.assertRaises(common.Fault):one_frame.run(args)
                post.assert_not_called();self.assertFalse(args.out.exists())


if __name__=='__main__':unittest.main()
