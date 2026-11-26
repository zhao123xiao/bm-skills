"""Turn reviewed observations and explicit editor triage into repair assignments (no visual verdict)."""
import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path

POSE = {'visible_pose', 'motion_timing'}
LIGHT = {'shadow_geometry', 'light_event'}
HOLD = {'unresolved_cause', 'color_only'}


def route(manifest_bytes, review_bytes, decisions):
    m, r = json.loads(manifest_bytes), json.loads(review_bytes)
    if (r.get('protocol') != 'bm-ai-frame-review/1.2' or r.get('manifest_sha256') != sha256(manifest_bytes).hexdigest()
            or r.get('gate') != m.get('gate') or decisions.get('reviews_sha256') != sha256(review_bytes).hexdigest()):
        raise ValueError('manifest, gate or review digest mismatch')
    frames = {f['source_index0']: f for f in m['frames']}; observed = {}; reviewed = {}
    for row in r['records']:
        idx = row['source_index0']; frame = frames.get(idx)
        if idx in reviewed or not frame or (frame['shot_id'], frame['comparison_sha256']) != (row['shot_id'], row['comparison_sha256']):
            raise ValueError('unbound or duplicate review frame')
        reviewed[idx] = row
        for issue in row['issues']:
            oid = issue['observation_id']
            if oid in observed: raise ValueError('duplicate observation_id')
            observed[oid] = (idx, row, issue)
    unknowns=[]
    for row in r['records']:
        scopes=[(a, o['categories']) for a,o in row.get('actors',{}).items()] if r['gate']=='Q1_character' else [(None,row.get('categories',{}))]
        for actor,cats in scopes:
            for cat,v in cats.items():
                if v=='unknown': unknowns.append({'source_index0':row['source_index0'],'actor_id':actor,'category':cat,'basis':row.get('unknown_reason','')})
    groups = defaultdict(list); seen = defaultdict(set); withheld=[]
    for item in decisions['items']:
        oid, kind = item['observation_id'], item['kind']
        if oid not in observed or kind not in POSE | LIGHT | HOLD | {'projection'} or kind in seen.get(oid, ()):
            raise ValueError('unknown observation, unknown kind, or duplicate disposition')
        # Several reasons may describe ONE hold, but a hold and a repair are incompatible.
        if seen[oid] and (kind not in HOLD or not seen[oid].issubset(HOLD)):
            raise ValueError(f'conflicting dispositions for {oid}; resolve or split the observation')
        seen[oid].add(kind); idx,row,issue = observed[oid]; actor = issue.get('actor_id'); shot=row['shot_id']
        def text(key):
            val=item.get(key);return val.strip() if isinstance(val,str) else ''
        if not text('basis'): raise ValueError('observed basis required')
        if kind in HOLD:
            withheld.append(dict(observation_id=oid,source_index0=idx,kind=kind,basis=text('basis')));continue
        compatible={'visible_pose':{'character_pose'},'motion_timing':{'action_timing'},'shadow_geometry':{'lighting_visibility'},'light_event':{'lighting_visibility'},'projection':{'scene_camera','composition_scale'}}
        if issue['category'] not in compatible[kind]:
            raise ValueError('repair classification does not match the observed issue category')
        if kind in POSE and (r['gate']!='Q1_character' or not actor or actor not in row.get('actors',{})):
            raise ValueError('pose/timing requires a reviewed actor')
        if kind in LIGHT | {'projection'} and r['gate']!='Q0_scene':
            raise ValueError('scene repair requires a corresponding Q0 observation; do not dispatch across gates by guesswork')
        if not text('feature') or not text('recheck'): raise ValueError('name the visible feature and the recheck')
        if kind in LIGHT and (not text('receiver') or not text('control') or text('receiver')==text('control')):
            raise ValueError('lighting needs a receiver and an independent control or a controlled comparison')
        window=item.get('window',[idx,idx]);
        if (not isinstance(window,list) or len(window)!=2 or any(type(n) is not int for n in window)
                or not 0<=window[0]<=idx<=window[1]<len(frames) or any(frames.get(i,{}).get('shot_id')!=shot for i in range(window[0],window[1]+1))):
            raise ValueError('evidence window must contain this observation and stay within the shot')
        if kind in {'motion_timing','light_event'}:
            if window[0]==window[1]: raise ValueError('a temporal claim needs adjacent evidence')
            for i in range(window[0],window[1]+1):
                support=reviewed.get(i, {})
                if kind=='motion_timing':
                    subject=support.get('actors',{}).get(actor,{})
                    outcome=subject.get('categories',{}).get('action_timing') if subject.get('visibility') in {'visible','partial'} else None
                else:
                    outcome=support.get('categories',{}).get('lighting_visibility')
                if outcome not in {'aligned','within_tolerance','deviation'}:
                    raise ValueError(f'missing observed temporal evidence for {oid} at frame {i}; review the window before dispatch')
        if kind in POSE and row['actors'][actor]['categories'].get('character_pose' if kind=='visible_pose' else 'action_timing')!='deviation':
            raise ValueError('actor/category has no confirmed deviation; leave uncertain timing or hidden pose unresolved')
        if kind in LIGHT | {'projection'} and row['categories'].get('lighting_visibility' if kind in LIGHT else 'scene_camera')!='deviation' and not (kind=='projection' and row['categories'].get('composition_scale')=='deviation'):
            raise ValueError('no matching confirmed scene observation')
        to='character' if kind in POSE else 'lighting' if kind in LIGHT else 'scene_camera'
        groups[(shot,issue['issue_id'],actor or '',to,kind)].append(dict(item,source_index0=idx,window=window))
    return {'candidate_id':m['review_contract']['candidate_id'],'gate':r['gate'],'reviewed_frames_in_input':len(reviewed),
            'expected_frames':len(frames),'coverage':{'reviewed_frames':len(reviewed),'expected_frames':len(frames),'unreviewed_frames':len(frames)-len(reviewed),'complete':len(reviewed)==len(frames)},'cards':[{'shot_id':k[0],'issue_id':k[1],'actor_id':k[2] or None,'owner':k[3],'kind':k[4],
            'observations':sorted(v,key=lambda x:x['source_index0'])} for k,v in sorted(groups.items())],
            'withheld':withheld,'unknowns':unknowns,'not_triaged':sorted(set(observed)-seen.keys()),
            'notice':'Editorial repair routing only; classifications and source observations are supplied by reviewers. No visual or release decision. not_triaged refers only to submitted observations; consult coverage for frame completeness.'}


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for flag in ('manifest','reviews','decisions'):ap.add_argument('--'+flag,type=Path,required=True)
    args=ap.parse_args()
    try: print(json.dumps(route(args.manifest.read_bytes(),args.reviews.read_bytes(),json.loads(args.decisions.read_bytes())),ensure_ascii=False,indent=2))
    except (OSError,ValueError,KeyError,TypeError) as exc: ap.exit(2,f'ERROR: {exc}\n')


if __name__=='__main__': main()
