from pathlib import Path
import sys,unittest,tempfile,copy,hashlib,math,json
C=Path(__file__).resolve().parents[1];sys.path.insert(0,str(C));from common import *;from proposals import regions,build_queue,emit_handoff;from detect import names,geometry,read_detections;from workflow import rgb_review;from derived_view import view

def det(k,x,s=.7):return {'class_id':k,'xyxy_native':[x,2,x+10,14],'score':s}
def frame(i,ds,shot='S01'):return {'source_sha256':'a'*64,'frame':i,'pts':i*2,'time_base':'1/50','shot':shot,'native_rgb_sha256':fp('frame'+str(i)),'doc':'doc'+str(i),'detections':ds}
def bound(rs,kf):return {'frames':[{'frame':i,'is_vector_keyframe':i in kf,'package_keyframe':i in kf,'has_bound_survey_record':i in kf} for i in range(len(rs))],'job_sha256':'0'*64,'source_sha256':'a'*64,'kb_id':'smoke','vector_keyframes':kf}
class R(unittest.TestCase):
 def test_blank_means_no_proposal_not_no_asset(self):rs=[frame(0,[])];q=build_queue(bound(rs,[0]),rs,names());self.assertEqual(q['regions'],[]);self.assertEqual(q['missing_detections_not_absence_count'],1);self.assertFalse(q['claims']['measured_3d']);self.assertEqual(q['claims']['new_confirmed_assets'],0)
 def test_same_region_conflicting_labels(self):r=regions([det(16,1),det(15,1)],names());self.assertEqual(len(r),1);self.assertEqual(r[0]['class_candidates'],[15,16]);self.assertTrue(r[0]['unresolved_label_conflict'])
 def test_different_same_class_stay_separate(self):rs=[frame(i,[det(56,10+i),det(56,50+i)]) for i in range(3)];q=build_queue(bound(rs,[]),rs,names());self.assertEqual(len(q['regions']),2);self.assertTrue(all(x['frames']==[0,1,2] and x['physical_instance_id'] is None for x in q['regions']))
 def test_never_links_across_cut(self):rs=[frame(0,[det(39,1)]),frame(1,[det(39,2)],'S02')];self.assertEqual(len(build_queue(bound(rs,[0]),rs,names())['regions']),2)
 def test_gap_does_not_fill_detections(self):rs=[frame(0,[det(39,2)]),frame(1,[]),frame(2,[det(39,3)])];self.assertEqual([v['frames'] for v in build_queue(bound(rs,[]),rs,names())['regions']],[[0],[2]])
 def test_no_new_frame_if_already_keyframe(self):rs=[frame(0,[det(39,2,.75)]),frame(1,[det(39,3,.45)])];k=build_queue(bound(rs,[1]),rs,names())['regions'][0];self.assertEqual(k['representative']['frame'],1);self.assertEqual(k['review_reason'],'selected_keyframe_check_inventory')
 def test_single_short_occurrence_retained(self):rs=[frame(0,[]),frame(1,[det(27,2)]),frame(2,[])];q=build_queue(bound(rs,[0,2]),rs,names());self.assertEqual(q['regions'][0]['representative']['frame'],1);self.assertEqual(q['regions'][0]['independent_votes'],0)
 def test_long_chain_bounded(self):rs=[frame(i,[det(39,2)]) for i in range(14)];self.assertEqual([len(v['frames'])for v in build_queue(bound(rs,[]),rs,names())['regions']],[12,2])
 def test_threshold_not_authorization(self):rs=[frame(0,[det(39,1,.24),det(16,2,.70)])];q=build_queue(bound(rs,[]),rs,names());self.assertEqual(q['regions'][0]['class_candidates'],[16]);self.assertFalse(q['regions'][0]['auto_promote']);self.assertEqual(q['claims']['Q0'],'not_reviewed')
 def test_explicit_sha_external(self):b=bound([],[]);self.assertRaisesRegex(ValueError,'RECEIPT_DRIFT',read_detections,b,Path('not-found'),'junk')
 def test_time_denominator_zero(self):self.assertRaisesRegex(ValueError,'INVALID_TIME_BASE',clock,'1/0');self.assertEqual(clock('2/50'),clock('1/25'))
 def test_known_native_conflict_cannot_promote(self):
  rs=[frame(0,[det(15,2),det(16,2)])];b=bound(rs,[]);q=build_queue(b,rs,names());k=q['regions'][0];e={'region':k['clip_local_region_id'],'queue_sha256':fp(q),'source_sha256':b['source_sha256'],'frame':0,'pts':0,'time_base':'1/50','shot':'S01','source_kind':'original_native_frame','native_rgb_sha256':rs[0]['native_rgb_sha256'],'independent_of_detector':True,'reviewer':'fixture','native_observation':'unidentified shape','decision':'propose_supplement'};self.assertRaisesRegex(ValueError,'RESOLVE_WITH',emit_handoff,b,q,e);e['decision']='unknown';self.assertEqual(emit_handoff(b,q,e)['state'],'unknown');e['derived_sources']=['super-resolved view'];self.assertRaisesRegex(ValueError,'ORIGINAL_EVIDENCE',emit_handoff,b,q,e)
 def test_derived_path_bounds_and_no_votes(self):
  from PIL import Image
  with tempfile.TemporaryDirectory() as td:
   t=Path(td);a=t/'original.png';b=t/'restored.png';Image.new('RGB',(16,12)).save(a);Image.new('RGB',(16,12),'white').save(b);j=view(a,hashfile(a),b,'0'*64,[0,0,8,6],2,'sr',1,'b'*64);self.assertIs(j['native_measurement_evidence'],False);self.assertEqual(j['independent_votes'],0);self.assertRaisesRegex(ValueError,'VIEW_TRANSFORM_DIMS',view,a,hashfile(a),b,'0'*64,[0,0,7,6],2,'sr',1,'b'*64);self.assertRaisesRegex(ValueError,'NATIVE_PIXEL_CONTENT_DRIFT',rgb_review,b,hashlib.sha256(Image.open(a).tobytes()).hexdigest())
 def test_finite_json_and_duplicate(self):self.assertRaises(ValueError,strict,'{"a":NaN}');self.assertRaises(ValueError,strict,'{"a":1,"a":2}')
if __name__=='__main__':unittest.main(verbosity=2)
