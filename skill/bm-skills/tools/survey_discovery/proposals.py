"""Native 2D proposals only. Incompatible labels on one region are never two assets or two independent votes."""
from common import *
from collections import Counter

def regions(ds,labels):
    groups=[]
    for det in sorted(ds,key=lambda v:-v['score']):
        if det['score']<POLICY['primary']:continue
        # Complete linkage, not transitive chaining that merges two separate instances.
        hit=next((g for g in groups if all(iou(det['xyxy_native'],z['xyxy_native'])>=POLICY['cross_label_conflict_iou'] for z in g)),None)
        if hit is None:groups.append([det])
        else:hit.append(det)
    out=[]
    for g in groups:
        ids=sorted({x['class_id'] for x in g});out.append({'class_candidates':ids,'label_hypotheses_COCO80':[labels[i] for i in ids],'unresolved_label_conflict':len(ids)>1,'representative_box_xyxy_native':g[0]['xyxy_native'],'score':g[0]['score'],'raw_proposals':g})
    return out

def build_queue(bound,rows,labels):
    groups=[];active=[];direction=POLICY['temporal_association_iou'];prior=None
    for r in rows:
        n=r['frame'];stage=bound['frames'][n];rr=regions(r['detections'],labels);eligible=[ix for ix in active if groups[ix]['shot']==r['shot'] and groups[ix]['seen'][-1]['frame']==n-1 and len(groups[ix]['seen'])<POLICY['max_group_frames']];pairs=[]
        for k,p in enumerate(rr):
            for ix in eligible:
                g=groups[ix];v=iou(p['representative_box_xyxy_native'],g['seen'][-1]['representative_box_xyxy_native']);
                if p['class_candidates']==g['class_candidates'] and v>=direction:pairs.append((-v,ix,k))
        match={};used=set();new=[]
        for nv,ix,k in sorted(pairs):
            if ix not in used and k not in match:match[k]=ix;used.add(ix)
        for k,obs in enumerate(rr):
            ix=match.get(k)
            if ix is None:
                ix=len(groups);groups.append({'clip_local_region_id':f'candidate-{ix:06d}','shot':r['shot'],'class_candidates':obs['class_candidates'],'label_hypotheses_COCO80':obs['label_hypotheses_COCO80'],'unresolved_label_conflict':obs['unresolved_label_conflict'],'seen':[]})
            groups[ix]['seen'].append({'frame':n,'pts':r['pts'],'time_base':r['time_base'],'doc':r['doc'],'native_rgb_sha256':r['native_rgb_sha256'],'is_vector_keyframe':stage['is_vector_keyframe'],'package_keyframe':stage['package_keyframe'],'has_bound_survey_record':stage['has_bound_survey_record'],**{k:obs[k] for k in ('representative_box_xyxy_native','score','raw_proposals')}});new.append(ix)
        active=new
    candidates=[]
    for g in groups:
        obs=g.pop('seen');g['frames']=[r['frame'] for r in obs];selected=[r for r in obs if r['is_vector_keyframe']];rep=sorted(selected or obs,key=lambda r:(not r['has_bound_survey_record'],-r['score'],r['frame']))[0];conflict=g['unresolved_label_conflict'];reason='unresolved_label_conflict' if conflict else 'selected_keyframe_check_inventory' if selected else 'not_in_initial_selection_review_native';g.update(start=obs[0]['frame'],end=obs[-1]['frame'],representative=rep,review_reason=reason,measurements=None,physical_instance_id=None,evidence_kind='yolo_2d_proposal_not_a_native_measurement',state='pending_independent_native_review',independent_votes=0,auto_promote=False,scope='adjacent image-space region within one shot; not physical or cross-frame identity');candidates.append(g)
    return {'schema':'bm-m0-supplement-queue/2','stage':STAGE,'job_sha256':bound['job_sha256'],'source_sha256':bound['source_sha256'],'kb_id':bound['kb_id'],'initial_keyframes':bound['vector_keyframes'],'decoded_frames':len(rows),'missing_detections_not_absence_count':sum(not r['detections'] for r in rows),'counts_by_reason':dict(Counter(q['review_reason'] for q in candidates)),'regions':candidates,'claims':CLAIMS,'scope':'review shortlist only, may contain redundant tracks/missed items; no global asset identity, no geometry, no rewrite of existing frame selection'}

def emit_handoff(bound,queue,original_review):
    # A reviewed supplemental keyframe proposal is not authorization to change field measurements, insert a new KB, or self-sign Q0.
    from pathlib import Path
    ids={v['clip_local_region_id']:v for v in queue['regions']};q=original_review;r=ids.get(q.get('region'));need(r is not None and q['queue_sha256']==fp(queue) and q['source_sha256']==bound['source_sha256'],'WRONG_REVIEW_SUBJECT');native=r['representative'];need(q['frame']==native['frame'] and q['shot']==r['shot'] and q['pts']*clock(q['time_base'])==native['pts']*clock(native['time_base']),'REVIEW_FRAME_DRIFT');need(q['source_kind']=='original_native_frame' and q['native_rgb_sha256']==native['native_rgb_sha256'] and not q.get('derived_sources') and q['independent_of_detector'] is True,'ORIGINAL_EVIDENCE_REQUIRED');need(isinstance(q.get('reviewer'),str) and q['reviewer'].strip() and isinstance(q.get('native_observation'),str) and q['native_observation'].strip() and q['decision'] in ('propose_supplement','reject','unknown'),'NO_REVIEW');need(not r['unresolved_label_conflict'] or q['decision']!='propose_supplement','RESOLVE_WITH_INDEPENDENT_ORIGINAL_ARBITRATION_FIRST');need(q['decision']!='propose_supplement' or not native['is_vector_keyframe'],'FRAME_ALREADY_SELECTED');return {'schema':'bm-gap-reviewed-handoff/1','state':'ready_for_existing_keyframe_commit_review' if q['decision']=='propose_supplement' else q['decision'],'source_sha256':bound['source_sha256'],'kb_id':bound['kb_id'],'frame':q['frame'],'doc':native['doc'],'pts':native['pts'],'time_base':native['time_base'],'shot':r['shot'],'queue_region':r['clip_local_region_id'],'native_observation':q['native_observation'],'existing_selection_preserved':True,'claims':CLAIMS}
