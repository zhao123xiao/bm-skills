"""Offline controls. Synthetic keypoints exercise schema/binding, not inference on a 3060."""
import copy, hashlib, json, math, sys, tempfile, unittest, uuid, zipfile
from pathlib import Path
B=Path(__file__).resolve().parents[1];sys.path[:0]=[str(B),str(B/'nodes/bm3060')];import contract as c;import worker

def job():
    return {'schema':'bm3060-job/1','worker':c.WORKER,'job_id':'duo','purpose':'diagnostic_only','q0_authorization':False,'media':'clip.mp4','raster':[64,32],'parent_raster':[128,64],'parent_mapping':'full_raster_resize_no_crop','axis':'upper_left_xy_pixels','actors':['actor_a','actor_b'],'source_sha256':'a'*64,'parent_source_sha256':'b'*64,'model_sha256':c.MODEL_HASH,'frames':[{'frame':i,'pts':i*2,'time_base':'1/50','parent_frame':i+7,'parent_pts':7+i,'parent_time_base':'1/25','shot':'S01','boxes':[{'actor':'actor_a','xywh':[1,1,20,20]},{'actor':'actor_b','xywh':[30,0,20,25]}]} for i in range(2)]}
def poses(j):
    return [{'canvas_width':64,'canvas_height':32,'people':[{k:[float(x),9.,0.8]*v for k,v in c.LAYOUT.items()} for x in (4,33)]} for _ in j['frames']]
def result(j,n,pin):
    return {'mode':'observe','state':'diagnostic_2d_observations','worker':c.WORKER,'job_sha256':pin,'source_sha256':j['source_sha256'],'run_id':n,'claims':dict(c.LIMITS),'raster':j['raster'],'device':{'type':'cuda','name':'NVIDIA GeForce RTX 3060 Laptop GPU','cuda_build':'test-only'},'target_3060':True,'frame_bindings':[{k:v for k,v in r.items() if k!='boxes'} for r in j['frames']],'observations':c.pose_rows(j,poses(j)),'model_sha256':c.MODEL_HASH,'node_source_sha256':'d'*64}
class Contract(unittest.TestCase):
    def setUp(self):self.j=job();self.pin='0'*64;self.n=uuid.uuid4().hex
    def test_valid_timeline(self):self.assertIs(c.validate_job(self.j),self.j)
    def test_purpose_formal(self):self.j['purpose']='production';self.assertRaisesRegex(ValueError,'TEST_JOBS_ONLY',c.validate_job,self.j)
    def test_clip_pts(self):self.j['frames'][1]['pts']+=1;self.assertRaisesRegex(ValueError,'CLOCK_DRIFT',c.validate_job,self.j)
    def test_parent_sequence(self):self.j['frames'][1]['parent_frame']=7;self.assertRaisesRegex(ValueError,'NONMONOTONIC',c.validate_job,self.j)
    def test_roi_bounds(self):self.j['frames'][1]['boxes'][0]['xywh']=[64,0,1,1];self.assertRaisesRegex(ValueError,'INVALID_NATIVE_ROI',c.validate_job,self.j)
    def test_roi_id(self):self.j['frames'][0]['boxes'].reverse();self.assertRaisesRegex(ValueError,'ROSTER',c.validate_job,self.j)
    def test_no_nonfinite(self):
        for v in (math.inf,math.nan):
            f=poses(self.j);f[0]['people'][0]['hand_left_keypoints_2d'][1]=v;self.assertRaisesRegex(ValueError,'NONFINITE',c.pose_rows,self.j,f)
    def test_truncated(self):f=poses(self.j);f[0]['people'][1]['pose_keypoints_2d'].pop();self.assertRaisesRegex(ValueError,'TRUNCATED',c.pose_rows,self.j,f)
    def test_missing_actor_or_frame(self):
        f=poses(self.j);self.assertRaisesRegex(ValueError,'PARTIAL',c.pose_rows,self.j,f[:1]);f[0]['people'].pop();self.assertRaisesRegex(ValueError,'PERSON_COUNT',c.pose_rows,self.j,f)
    def test_one_measured_per_actor(self):r=result(self.j,self.n,self.pin);self.assertEqual(c.verify_result(self.j,self.pin,r,self.n),'diagnostic_2d_observations');self.assertNotEqual(r['observations'][0]['actors'][0]['keypoints'],r['observations'][0]['actors'][1]['keypoints'])
    def test_confidence_not_quality_pass(self):f=poses(self.j);f[0]['people'][0]['pose_keypoints_2d']=[0.,0.,0.]*18;r=result(self.j,self.n,self.pin);r['observations']=c.pose_rows(self.j,f);self.assertRaisesRegex(ValueError,'FALSE_QUALITY',c.verify_result,self.j,self.pin,r,self.n);r['state']='needs_review_low_confidence';self.assertEqual(c.verify_result(self.j,self.pin,r,self.n),r['state'])
    def test_other_device(self):r=result(self.j,self.n,self.pin);r['device']['type']='xpu';self.assertRaisesRegex(ValueError,'DEVICE_MISLABEL',c.verify_result,self.j,self.pin,r,self.n);r['target_3060']=False;self.assertRaisesRegex(ValueError,'MISSING_MODEL',c.verify_result,self.j,self.pin,r,self.n)
    def test_stale_nonce_and_pts(self):r=result(self.j,self.n,self.pin);self.assertRaisesRegex(ValueError,'WRONG_RETURN',c.verify_result,self.j,self.pin,r,'b'*32);r['frame_bindings'][0]['parent_pts']+=1;self.assertRaisesRegex(ValueError,'CLOCK_OR_FRAME',c.verify_result,self.j,self.pin,r,self.n)
    def test_no_q1_promotion(self):r=result(self.j,self.n,self.pin);r['claims']['Q1']='pass';self.assertRaisesRegex(ValueError,'WRONG_RETURN',c.verify_result,self.j,self.pin,r,self.n)
    def test_actor_swap(self):r=result(self.j,self.n,self.pin);r['observations'][0]['actors'].reverse();self.assertRaisesRegex(ValueError,'QUALITY_DRIFT',c.verify_result,self.j,self.pin,r,self.n)
    def test_input_types(self):self.j['frames'][0]['pts']=False;self.assertRaisesRegex(ValueError,'FRAME_IDENTITY',c.validate_job,self.j);self.assertRaises(ValueError,c.strict,'{"q":1,"q":2}')
    def test_uncorrelated_history(self):
        g=c.load(B/'workflows/observe.api.json');p=str(uuid.uuid4());h={'prompt':[0,p,g],'status':{'status_str':'success','completed':True,'messages':[['execution_success',{'prompt_id':p}]]},'outputs':{'4':{'text':['dummy']}}};self.assertEqual(worker.terminal(h,p,g),'dummy');h['status']['messages']=[];self.assertRaises(ValueError,worker.terminal,h,p,g)
    def test_ui_api_edges(self):
        for mode in ('smoke','observe'):
            a=c.load(B/'workflows'/(mode+'.api.json'));u=c.load(B/'workflows'/(mode+'.ui.json'));nd={n['id']:n for n in u['nodes']};self.assertEqual({str(i):n['type'] for i,n in nd.items()},{n:x['class_type'] for n,x in a.items()});seen=set()
            for lid,src,i,dst,j,typ in u['links']:
                d=nd[dst]['inputs'][j];self.assertEqual(d['link'],lid);self.assertEqual(d['type'],typ);self.assertEqual(a[str(dst)]['inputs'][d['name']],[str(src),i]);seen.add((str(dst),d['name']))
            self.assertEqual(seen,{(n,k) for n,x in a.items() for k,v in x['inputs'].items() if isinstance(v,list)});
            if mode=='observe':self.assertEqual(a['3']['inputs']['batch_size'],nd[3]['widgets_values'][0])
class Archive(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.d=Path(self.tmp.name);self.j=job();(self.d/'clip.mp4').write_bytes(b'contract-only fake video');self.j['source_sha256']=c.sha(self.d/'clip.mp4');c.write_new(self.d/'job.json',self.j);self.pin=c.sha(self.d/'job.json');self.n=uuid.uuid4().hex;self.run={'worker':c.WORKER,'job_id':'duo','job_sha256':self.pin,'run_id':self.n,'mode':'observe','claims':dict(c.LIMITS),'status':'blocked_or_failed','reason':'guard refused'}
    def pack(self,data):
        z=self.d/(uuid.uuid4().hex+'.zip');m={k:c.encode(v) for k,v in data.items()};
        with zipfile.ZipFile(z,'w') as f:
            for k,v in m.items():f.writestr(k,v)
            f.writestr('index.json',c.encode({k:hashlib.sha256(v).hexdigest() for k,v in m.items()}))
        return z
    def test_failed_return_is_not_motion(self):self.assertEqual(c.verify_zip(self.pack({'run.json':self.run}),self.d),'blocked_or_failed')
    def test_failure_with_data(self):self.assertRaisesRegex(ValueError,'INVALID_FAILURE',c.verify_zip,self.pack({'run.json':self.run,'result.json':{}}),self.d)
    def test_unsafe_member(self):self.assertRaisesRegex(ValueError,'INVALID_RETURN_MEMBERS',c.verify_zip,self.pack({'run.json':self.run,'../other':{}}),self.d)
    def test_wrong_job(self):self.run['job_sha256']='c'*64;self.assertRaisesRegex(ValueError,'WRONG_RETURN_JOB',c.verify_zip,self.pack({'run.json':self.run}),self.d)
    def test_source_changed(self):z=self.pack({'run.json':self.run});(self.d/'clip.mp4').write_bytes(b'changed');self.assertRaisesRegex(ValueError,'ORIGINAL_SOURCE',c.verify_zip,z,self.d)
    def test_hash_drift(self):
        z=self.d/'bad.zip';
        with zipfile.ZipFile(z,'w') as f:f.writestr('run.json',c.encode(self.run));f.writestr('index.json',c.encode({'run.json':'f'*64}))
        self.assertRaisesRegex(ValueError,'RETURN_HASH_DRIFT',c.verify_zip,z,self.d)
if __name__=='__main__':unittest.main(verbosity=2)
