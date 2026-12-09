"""One-way derived-view register: enhanced pixels can nominate an original frame, never certify its measurements."""
import argparse,sys
from pathlib import Path
from PIL import Image
C=Path(__file__).resolve().parent;sys.path.insert(0,str(C));from common import *

def view(src,src_sha,derived,model_sha,roi,scale,method,frame,video_sha):
    need(src.resolve()!=derived.resolve() and hashfile(src)==src_sha and digest(model_sha) and digest(video_sha) and u(frame),'BAD_IMAGE_LINEAGE');need(method in ('sr','deblur','multiframe','bicubic_control') and real(scale) and scale>=1,'BAD_VIEW_METHOD');need(len(roi)==4 and all(u(i) for i in roi),'ROI_NATIVE_XYWH');x,y,w,h=roi
    with Image.open(src) as im:sw,sh=im.size
    with Image.open(derived) as im:dw,dh=im.size
    need(w>0 and h>0 and x+w<=sw and y+h<=sh and [dw,dh]==[w*scale,h*scale],'VIEW_TRANSFORM_DIMS');return {'schema':'bm-derived-readable-view/1','input_role':'derived_review_aid_only','source_video_sha256':video_sha,'source_frame_index':frame,'source_png_sha256':src_sha,'derived_file_sha256':hashfile(derived),'model_or_control_sha256':model_sha,'transform':{'method':method,'source_roi_xywh':roi,'scale':scale,'size':[dw,dh]},'allowed_actions':['locate_possible_object','request_original_frame_review'],'native_measurement_evidence':False,'independent_votes':0,'may_enter_primary_frame_or_embedding_set':False,'Q0':False}
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);[p.add_argument('--'+n,required=True,type=Path) for n in ('src','derived','out')];[p.add_argument('--'+n,required=True) for n in ('src-sha','model-sha','method','video-sha')];p.add_argument('--roi',required=True,type=int,nargs=4);p.add_argument('--scale',required=True,type=float);p.add_argument('--frame',required=True,type=int);a=p.parse_args();kw=vars(a);dest=kw.pop('out');put(dest,view(**kw))
