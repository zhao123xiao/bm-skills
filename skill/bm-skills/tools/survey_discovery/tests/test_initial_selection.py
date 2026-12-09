"""Pre-survey: independent notions of DB selection, native export, and optional survey content."""
from pathlib import Path
import sys, unittest
C=Path(__file__).resolve().parents[1];sys.path.insert(0,str(C));sys.path.insert(0,str(Path(__file__).resolve().parent))
import numpy as np
from common import clock
from snapshot_reader import compare
from binding import survey_record
from proposals import build_queue
from test_protocol import bound,frame,det
from detect import names

class BeforeSurvey(unittest.TestCase):
 def test_selected_without_text_is_valid(self):
  ff=[{'source_frame_index':0,'frame_sha256':'a'*64,'pts':0,'shot_id':'S01'}];idx=[{'frame':0,'is_keyframe':True,'knowledge_id':'doc','sha256':'a'*64,'shot':'S01'}];v=np.ones((1,2048),dtype=np.float32);db={0:('doc','a'*64,'chunk',v[0])};rows,_=compare('b'*64,ff,idx,v,db,{},[0],2048,header_time_base='1/25');self.assertNotIn('measured',rows[0]);self.assertFalse(survey_record(rows[0],0,'b'*64,'S01',clock('1/25')*0,True));self.assertRaisesRegex(ValueError,'KEYFRAME_INDEX_DRIFT',compare,'b'*64,ff,[dict(idx[0],is_keyframe=False)],v,db,{},[0],2048,header_time_base='1/25')
 def test_export_is_not_selection_and_no_mask_is_a_measurement(self):
  rs=[frame(0,[det(39,1)])];b=bound(rs,[]);b['frames'][0]['package_keyframe']=True;region=build_queue(b,rs,names())['regions'][0];self.assertEqual(region['review_reason'],'not_in_initial_selection_review_native');self.assertFalse(region['representative']['has_bound_survey_record']);self.assertIsNone(region['measurements']);self.assertFalse(region['auto_promote'])
 def test_selected_unmeasured_routes_to_existing_document(self):
  rs=[frame(0,[det(39,1)])];b=bound(rs,[0]);b['frames'][0]['has_bound_survey_record']=False;region=build_queue(b,rs,names())['regions'][0];self.assertEqual(region['review_reason'],'selected_keyframe_check_inventory');self.assertFalse(region['representative']['has_bound_survey_record'])
 def test_survey_must_match_selected_shot_frame_and_time(self):
  r={'measured':{'source_sha256':'b'*64,'shot':'S01','frame_index0':0,'pts':1,'time_base':'1/25'},'text_chunk':'chunk','content_sha256':'c'*64};a=(0,'b'*64,'S01',clock('1/25'));self.assertTrue(survey_record(r,*a,True));self.assertRaisesRegex(ValueError,'WITHOUT_BOUND',survey_record,r,*a,False);self.assertRaisesRegex(ValueError,'WRONG_SURVEY_SUBJECT',survey_record,r,0,'b'*64,'S02',clock('1/25'),True);self.assertRaisesRegex(ValueError,'WRONG_SURVEY_TIME',survey_record,r,0,'b'*64,'S01',clock('1/50'),True)
if __name__=='__main__':unittest.main()
