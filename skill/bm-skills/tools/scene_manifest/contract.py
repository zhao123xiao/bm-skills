"""Standard-library pre-model gate, shared by the CLI and Blender. No Blender import or scene mutation here."""
import argparse,hashlib,json,math,re
from pathlib import Path
from fractions import Fraction

def req(ok,msg):
    if not ok: raise ValueError(msg)
def read(p):
    def pairs(items):
        d={}
        for k,v in items:
            req(k not in d,'duplicate JSON key '+k);d[k]=v
        return d
    return json.loads(Path(p).read_text(encoding='utf-8-sig'),object_pairs_hook=pairs,parse_constant=lambda x:(_ for _ in ()).throw(ValueError(x)))
def digest(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as fd:
        for b in iter(lambda:fd.read(1024*1024),b''):h.update(b)
    return h.hexdigest()
def resolve(root,name):
    root=Path(root).resolve();q=Path(name);req(not q.is_absolute() and '..' not in q.parts and ':' not in str(q),'not a workspace relative asset');p=(root/q).resolve();req(p.is_relative_to(root) and p.is_file(),'file missing/outside workspace: '+str(name));return p
def vec(v,n):return isinstance(v,list) and len(v)==n and all(type(c) in (int,float) and math.isfinite(c) for c in v)
def validate(d,root):
    req(d['protocol']=='whitebox.scene-manifest/v1' and d['scope']=='isolated_previsualization','protocol/scope');src=d['sources'];paths={k:resolve(root,v['path']) for k,v in src.items()};req(all(digest(paths[k])==v['sha256'] for k,v in src.items()),'source hash mismatch');t=d['timeline'];n=t['count'];seq=list(range(n));req(t['start']==0 and n>0 and Fraction(t['fps'])>0 and Fraction(t['time_base'])>0 and all(type(v)==int and v>0 and v%2==0 for v in t['resolution']) and len(t['resolution'])==2,'timeline');mf=[json.loads(l) for l in paths['frames'].read_text('utf-8-sig').splitlines()];h,*rows=mf;req(h['source_sha256']==src[d['source_ref']]['sha256'] and n==len(rows)==h['decoded_frames'] and t['resolution']==[h['width'],h['height']] and Fraction(t['fps'])==Fraction(h['avg_frame_rate']) and t['time_base']==h['time_base'],'source/manifest mismatch');obs={x['frame']:x for x in t['keyframes']};req(list(obs)==[x['source_frame_index'] for x in rows if x['is_keyframe']] and len(obs)==len(t['keyframes']),'keyframe identities');
    for i,x in obs.items():req(x['pts']==rows[i]['pts'] and x['sha256']==rows[i]['keyframe_sha256']==digest(resolve(root,x['file'])),'native keyframe mismatch')
    motions=[json.loads(l) for l in paths['motion'].read_text('utf-8-sig').splitlines()];req(len(motions)==n and t['motion_check']==[{'f':x['frame_index0'],'pts':x['pts'],'flag':x['flag']} for x in motions] and [r['f'] for r in t['motion_check']]==seq and [r['pts'] for r in t['motion_check']]==[r['pts'] for r in rows], 'all-frame evidence/PTS mismatch');req(t['shots']==read(paths['shots'])['shots'] and [k for sh in t['shots'] for k in range(sh['source_index0_start'],sh['source_index0_end']+1)]==seq,'shot gaps');
    assets=d['instances'];ids={a['id']:a for a in assets};req(len(ids)==len(assets) and len(ids)>0,'duplicate or empty instance ID');req(d['active_camera'] in ids and ids[d['active_camera']]['kind']=='camera','active camera');req(d['render']['engine']=='BLENDER_WORKBENCH' and d['qa']['visual_pass'] is False,'preview only');
    def keys(ks,fields):
        idx=[k['f'] for k in ks];req(bool(ks) and idx==sorted(set(idx)) and all(type(i)==int and i in range(n) for i in idx),'invalid key indices');req(all(vec(k[field],3) for k in ks for field in fields),'invalid keyed transform')
    for a in assets:
        nm=a['id'];req(isinstance(nm,str) and nm and len(nm)<55 and a['class_id'] in d['classes'],'unknown class/invalid name');req(a['observation_refs'] and set(a['observation_refs'])<=src.keys(),'missing evidence: '+nm);req(all(i in obs for i in a['observed_at_source_frames']) and a['placement_status']=='estimated_previsualization','invalid observation/status: '+nm);req(vec(a['location'],3) and vec(a['color_linear'],3) and all(0<=c<=1 for c in a['color_linear']),'invalid transform/color');chain={nm};pr=a['parent'];
        while pr is not None:req(pr in ids and pr not in chain,'missing/cyclic parent');chain.add(pr);pr=ids[pr]['parent']
        kind=a['kind'];req(kind in {'mesh','empty','camera','light','rig'},'unknown primitive container');req(bool(a['parts'])==(kind=='mesh'),'invalid geometry container');
        if a.get('keys'):keys(a['keys'],('loc','rot'))
        if kind=='camera':
            c=a['camera'];keys(c['keys'],('loc','rot'));req([k['f'] for k in c['keys']]==seq and min(c['lens_mm'],c['sensor_width_mm'])>0 and c['track_basis'] in src,'camera track incomplete')
        if kind=='light':
            l=a['light'];req(l['type']=='AREA' and l['energy']>=0 and l['size']>0 and vec(l['aim'],3),'light')
        if kind=='rig':
            g=a['rig'];req(g['source_ref'] in paths and paths[g['source_ref']].suffix.lower()=='.blend' and g['motion_status']=='test_not_mocap' and bool(g['bone_rotations']),'unverified rig or motion');
            for ks in g['bone_rotations'].values():keys(ks,('rot',))
        for p in a['parts']:
            shape=p['shape'];req(shape in {'box','ellipsoid','curve','taper','torus'},'unknown shape');
            if 'tone' in p:req(isinstance(p['tone'],(int,float)) and 0<=p['tone']<=1,'invalid tone')
            if shape in {'box','ellipsoid','torus'}:req(vec(p['xyz'],3),'invalid primitive position')
            if shape in {'box','ellipsoid'}:v=p['size' if shape=='box' else 'radii'];req(vec(v,3) and min(v)>0,'invalid dimensions')
            if shape=='torus':req(p['major']>p['minor']>0 and vec(p['rot'],3),'torus')
            if shape=='curve':req(len(p['points'])>=2 and all(vec(x,4) and x[3]>0 for x in p['points']) and p['radius']>0,'curve')
            if shape=='taper':req(vec(p['a'],3) and vec(p['b'],3) and p['a']!=p['b'] and vec(p['radii'],2) and min(p['radii'])>=0 and max(p['radii'])>0 and 3<=p['segments']<=128,'taper')
    for rel in d['relations']:req(rel['front'] in ids and rel['behind'] in ids and rel['front']!=rel['behind'] and rel['evidence'] in src and all(i in obs for i in rel['frames']),'bad occlusion/identity')
    for a in assets:
        if 'uniform_scale' in a:req(type(a['uniform_scale']) in (int,float) and 0<a['uniform_scale']<=100,'invalid uniform scale')
        if a['kind']=='camera' and 'lens_keys' in a['camera']:
            lk=a['camera']['lens_keys'];req([x['f'] for x in lk]==seq and all(type(x['mm']) in (int,float) and 1<x['mm']<500 for x in lk),'invalid lens track')
    if 'kb_survey' in paths:
        kr=read(paths['kb_survey']); vecsel=read(paths['cache']); kbrows=kr['verified_records'];req(kr['knowledge_base_id']==vecsel['kb_id'] and [v['frame'] for v in kbrows]==vecsel['keyframes'],'knowledge scope or selection mismatch')
        for row in kbrows:
            f=row['frame'];srcrow=row['source_record'];req(row['exact'] and row['index_status']=='ready' and row['doc']==obs[f]['knowledge_id'] and srcrow['native_png_sha256']==obs[f]['sha256'] and srcrow['source_sha256']==src[d['source_ref']]['sha256'] and srcrow['pts']==obs[f]['pts'],'KB/manifest frame mismatch');req(srcrow['appearance']['mean_rgb_code_luma']==next(l['mean'] for l in d['measurements']['luma'] if l['f']==f),'KB lighting mismatch');req([(b['instance'],b['xywh_native_px']) for b in srcrow['visible_asset_boxes']]==[(b['asset_id'],b['visible_bbox_xywh_px']) for b in d['measurements']['visible_boxes'] if b['source_frame_index']==f],'KB asset measurements mismatch')
    if 'measurement_profile' in d:
        req(d['measurement_profile']=='source-survey/1','unknown measurement profile');mm=d['measurements'];raw=lambda k:[json.loads(x) for x in paths[k].read_text('utf-8-sig').splitlines()]
        req(read(paths['survey_lock'])['source_video_sha256']==src[d['source_ref']]['sha256']==read(paths['shots'])['source_video_sha256'],'source identity');boxes=raw('bbox');req(mm['visible_boxes']==boxes and all(b['source_frame_index'] in obs and b['asset_id'] in ids and vec(b['visible_bbox_xywh_px'],4) and min(b['visible_bbox_xywh_px'][2:])>0 for b in boxes),'survey boxes mismatch');req(all(b['source_frame_index'] in ids[b['asset_id']]['observed_at_source_frames'] for b in boxes),'unlinked observation');lighting=raw('appearance');req(len(lighting)==n and mm['luma']==[{'f':i,'mean':lighting[i]['luma_mean']} for i in obs],'luma discrepancy');cm=raw('camera_survey');req(len(cm)==n and all(m['flag']==q['observation_status'] and m['frame_index0']==q['source_index0'] and m['pts']==q['pts'] and m['shot_id']==q['shot_id'] for m,q in zip(motions,cm)),'camera survey mismatch');req([v['source_frame_index'] for v in rows]==seq and all(v['shot_id']==m['shot_id'] for v,m in zip(rows,motions)),'frame order or shot mismatch');req(mm['pendant_boxes']==raw('pendant') and mm['dome_fit']==read(paths['dome_fit']) and mm['light_events']==read(paths['light_events']),'held measurements changed');req(all(v is None for v in d['unknowns'].values()) and set(d['unknowns'])>={'physical_camera_height_m','physical_focal_mm','absolute_scale','hidden_geometry','source_motion'},'unsupported claims');req(all(s['source_index0_start'] in obs and s['source_index0_end'] in obs for s in t['shots']),'missing shot anchors');cache=read(paths['cache']);req(mm['vector_keyframes']==cache['keyframes'] and set(cache['keyframes'])<=set(obs) and cache['total_frames']==n,'vector selection mismatch');return {'status':'eligible_for_isolated_preview_only','frames':n,'keyframes':len(obs),'vector_keyframes':len(cache['keyframes']),'instances':len(ids),'classes':len(d['classes']),'sources_hashed':len(paths),'motion_rows':len(motions),'measured_boxes':len(boxes),'profile':'source-survey/1','formal_Q0_pass':False}
    mm=d['measurements'];lock=read(paths['window_readback']);hand=read(paths['handoff']);w=mm['window'];e=lock['measurement'];req(w['kb']==hand['source'] and w['frame']==hand['data']['source_frame'] and w['groups']==e['assets'] and w['gap_px']==e['intergroup_dark_gap_px'] and w['scan_y']==e['scan_row_y_px'] and w['identity']==e['cross_frame_same_physical_window'] and w['physical_width_m']==e['physical_window_width_m'],'measurement/citation mismatch');measured=[a for a in assets if a.get('measurement_link')];req(len(measured)==len(w['groups']) and {a['measurement_link']['id'] for a in measured}=={g['asset_id'] for g in w['groups']},'calibrated instance mapping');
    for a in measured:
        link=a['measurement_link'];g=next(g for g in w['groups'] if g['asset_id']==link['id']);req(link['span_px']==g['outer_span_px'] and link['side']==g['side'] and link['frame']==w['frame'],'span/calibration mismatch')
    req(all(v is None for v in d['unknowns'].values()) and set(d['unknowns'])>={'physical_window_width_m','physical_camera_height_m','physical_focal_mm','cross_frame_window_identity'},'unsupported metric claims');req({x['frame'] for x in mm['boxes']}==set(obs) and all(vec(b['bbox'],4) and min(b['bbox'][2:])>0 and b['ref'] in src for b in mm['boxes']),'bbox coverage');req([x['frame'] for x in mm['luma_keyframes']]==list(obs) and all(x['sha256']==obs[x['frame']]['sha256'] for x in mm['luma_keyframes']),'luma source mismatch');return {'status':'eligible_for_isolated_preview_only','frames':n,'keyframes':len(obs),'instances':len(ids),'classes':len(d['classes']),'sources_hashed':len(paths),'motion_rows':len(motions),'actual_window_instances':len(measured),'formal_Q0_pass':False}
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('manifest',type=Path);p.add_argument('--root',type=Path,required=True);p.add_argument('--receipt',type=Path);args=p.parse_args();r=validate(read(args.manifest),args.root);r['manifest_sha256']=digest(args.manifest);r['validator_sha256']=digest(Path(__file__));s=json.dumps(r,ensure_ascii=False,indent=2)+'\n';print(s);args.receipt and args.receipt.write_text(s,encoding='utf-8')
