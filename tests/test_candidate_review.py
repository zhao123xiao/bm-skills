"""Production regressions: actor coverage, mixed observations, and candidate identity."""
import copy
import hashlib
import json
from pathlib import Path
import pytest
from test_ai_frame_review import call, make_reviews_v11, make_video


def dump(p, data):
    p.write_text(json.dumps(data), encoding='utf-8')
    return p


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def setup_bound(p, gate='Q1_character'):
    source = make_video(p/'src.mp4', frames=3)
    render = make_video(p/'render.mp4', frames=3, colour='white')
    shots = dump(p/'shots.json', [{'id':'S1','start_frame':0,'end_frame':2}])
    scope = {'source_video_sha256':digest(source),'shots_sha256':digest(shots),'intervals':[
        {'shot_id':'S1','start':0,'end':1,'actors':{'A':'visible','B':'partial'},'basis':'source two-shot'},
        {'shot_id':'S1','start':2,'end':2,'actors':{},'basis':'empty plate after both exit'}]}
    state_data = {'protocol':'bm-scene-state/1.0','scope':{'environment_collections':['fixture']},'timeline':{
        'frame_start':1,'frame_end':3,'frame_step':1,'frame_count':3,'frame_indices':[1,2,3],'fps_num':24,'fps_den':1},
        'frames':[{'frame':i,'camera':{'name':'fixture'}} for i in (1,2,3)]}
    signature=hashlib.sha256(json.dumps(state_data,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    state = dump(p/'state.json',{'protocol':'bm-scene-state/1.0','state':state_data,'scene_signature':signature})
    policy = dump(p/'policy.json', {'protocol':'bm-policy-retrieval/1','retrieval_state':'complete',
        'query_topics':['Q0/Q1 formal review tolerance'],'retrieved_at':'2026-12-19T00:00:00Z',
        'retrieval_summary_hashes':['a'*64], 'synthesis':[{'topic':'Q0/Q1 formal review tolerance',
        'applicability':'current project','decision':'Temporary review policy synthesized for this fixture.',
        'conflicts':[],'assumptions':[],'user_decision_required':False}], 'unknowns':[],
        'visual_pass':'user_only', 'project_binding':{'source_video_sha256':digest(source),'shots_sha256':digest(shots)},
        'gate_decisions':[{'gate':gate,'applicability':'current project','decision':'Use evidence-based qualitative review.',
        'conflicts':[],'user_decision_required':False,'relative_tolerances':([{'name':'camera distance','tolerance_pct':5,'unit':'m','basis':'temporary project measurement rule'}] if gate == 'Q0_scene' else [])}]})
    args = ['prepare','--source',source,'--render',render,'--shots',shots,'--gate',gate,'--candidate-id','R-test',
            '--scene-state',state,'--policy-receipt',policy]
    if gate=='Q0_scene':
        args.append('--formal')
    if gate=='Q1_character':
        args.extend(['--actor-scope',dump(p/'scope.json',scope)])
    out=p/'paired'; proc=call(*args,'--out',out); assert proc.returncode==0,proc.stderr
    manifest=out/'manifest.json'; manifest_data=json.loads(manifest.read_text()); reviews=make_reviews_v11(manifest_data,gate)
    reviews['protocol']=reviews['reviewer']['prompt_version']='bm-ai-frame-review/1.2'; reviews['manifest_sha256']=digest(manifest)
    if gate=='Q1_character':
        for row in reviews['records']:
            del row['categories']; row['actors']={}
            if row['source_index0']==2:
                row['notes']='Source plate is empty after both leave.'; continue
            for actor,vis in [('A','visible'),('B','partial')]:
                row['actors'][actor]={'visibility':vis,'basis':'silhouette and relative shoulder direction', 'categories':{
                    'character_pose':'aligned','action_timing':'aligned','contact_occlusion':'not_visible'}}
    return manifest,reviews,args


def check(manifest,reviews,require=False):
    dest=manifest.parent.parent/'result.json'; dest.unlink(missing_ok=True)
    r=call('validate','--manifest',manifest,'--reviews',dump(manifest.parent.parent/'submission.json',reviews),'--report',dest,
           *(['--require-pass'] if require else []))
    return r,json.loads(dest.read_text()) if dest.exists() else None


def test_bound_q1_requires_people_and_preserves_mixed_observations(tmp_path):
    m,base,args=setup_bound(tmp_path)
    def run(data,code,needle):
        r,v=check(m,data,True); assert r.returncode==code,(r.stdout,r.stderr); assert needle in r.stdout; return v
    valid=run(base,0,'pass_within_tolerance'); assert valid['actor_observations']==4 and valid['candidate_id']=='R-test'
    skipped=copy.deepcopy(base); skipped['records'][0]['actors']={}; run(skipped,1,'missing/unexpected actors')
    disclaimed=copy.deepcopy(base); cats=disclaimed['records'][0]['actors']['A']['categories']; cats.update(dict.fromkeys(cats,'not_in_scope'));run(disclaimed,1,'visible actor A requires')
    mixed=copy.deepcopy(base)
    for i,row in enumerate(mixed['records'][:2]):
        row['status']='needs_repair'; row['actors']['A']['categories']['character_pose']='deviation'; row['actors']['B']['categories']['contact_occlusion']='unknown'
        row['unknown_reason']='B wrist is behind the piano rim'; row['issues']=[{'issue_id':'POSTURE-A','observation_id':f'S1-A-{i}', 'actor_id':'A','category':'character_pose','severity':'P1','description':'A leans toward the wrong side','evidence':{'panel':'whitebox','bbox_norm':[.1,.2,.5,.7]}}]
    v=run(mixed,3,'needs_repair'); assert v['hard_block'] and v['unknown_frames']==2 and v['deviation_frames']==2
    assert v['record_validation']=='passed' and v['formal_ineligible_reason']=='review_has_blocking_findings'
    assert v['candidate_evidence_verified'] is True and v['candidate_evidence_status']=='verified'
    wrong=copy.deepcopy(mixed);wrong['records'][0]['issues'][0]['actor_id']='B';run(wrong,1,'matching issue')
    wrong=copy.deepcopy(mixed);wrong['records'][1]['issues'][0]['observation_id']='S1-A-0';run(wrong,1,'duplicate')
    old=make_reviews_v11(json.loads(m.read_text()),gate='Q1_character');run(old,2,'candidate-bound')
    another=copy.deepcopy(base); another['manifest_sha256']='0'*64;run(another,2,'frozen candidate')
    change=json.loads((m.parent/'actor-scope.json').read_text());change['intervals'][0]['basis']='changed';dump(m.parent/'actor-scope.json',change);run(base,2,'changed')


def test_bound_q0_and_historical_returns(tmp_path):
    m,data,args=setup_bound(tmp_path,'Q0_scene'); r,report=check(m,data,True); assert r.returncode==0,r.stdout; assert report['scene_signature']==json.loads((tmp_path/'state.json').read_text())['scene_signature']
    assert report['record_validation']=='passed' and 'record_valid' not in report
    assert report['formal_eligibility']=='eligible' and report['candidate_evidence_status']=='verified'
    assert report['formal_ineligible_reason'] is None
    bad=copy.deepcopy(data);c=bad['records'][0]['categories'];c.update(dict.fromkeys(c,'not_in_scope'));r,_=check(m,bad);assert r.returncode==1
    bad=copy.deepcopy(data);bad['records'][0]['categories']['character_pose']='aligned';r,_=check(m,bad);assert r.returncode==1


def test_bad_submission_or_manifest_emits_machine_readable_failure(tmp_path):
    manifest, good, _ = setup_bound(tmp_path, 'Q0_scene')
    incomplete = copy.deepcopy(good)
    incomplete['records'].pop()
    for submission, code in ((incomplete, 1), ({'records': []}, 2)):
        proc, report = check(manifest, submission, True)
        assert report is None and proc.returncode == code
        assert json.loads(proc.stderr.splitlines()[-1]) == {
            'record_validation': 'failed', 'formal_eligibility': 'ineligible', 'exit_code': code}
    for broken in ([], {'protocol': 'invalid'}):
        dump(manifest, broken)
        proc, report = check(manifest, good, True)
        assert report is None and proc.returncode == 2
        assert json.loads(proc.stderr.splitlines()[-1])['record_validation'] == 'failed'


def test_scope_lock_rejects_gap_wrong_source_and_no_cast_file(tmp_path):
    _,_,args=setup_bound(tmp_path); p=tmp_path/'scope.json'; scope=json.loads(p.read_text()); missing=copy.deepcopy(scope);missing['intervals'].pop();dump(p,missing)
    r=call(*args,'--out',tmp_path/'bad');assert r.returncode==2 and 'every source frame' in r.stderr and not (tmp_path/'bad').exists()
    scope['source_video_sha256']='0'*64;dump(p,scope);r=call(*args,'--out',tmp_path/'wrong');assert r.returncode==2 and 'different source' in r.stderr
    r=call(*args[:-2],'--out',tmp_path/'noscope');assert r.returncode==2 and 'requires --actor-scope' in r.stderr


def test_packaged_inputs_survive_external_move_detect_internal_change(tmp_path):
    m, reviews, _ = setup_bound(tmp_path, 'Q0_scene')
    for filename, packed in [('state.json','scene-state.json'),('shots.json','shots.json')]:
        src = tmp_path/filename
        assert (m.parent/packed).read_bytes() == src.read_bytes()
        src.rename(tmp_path/('moved-'+filename))
    ok, out = check(m, reviews, True)
    assert ok.returncode == 0 and out['candidate_evidence_status']=='verified'
    assert out['candidate_evidence_source']=='packaged'
    for name in ('scene-state.json','shots.json'):
        f=m.parent/name; orig=f.read_bytes(); f.write_bytes(orig+b' ')
        bad,out=check(m,reviews,True); assert bad.returncode==2 and out is None and name in bad.stdout
        f.write_bytes(orig)
        f.unlink(); bad,out=check(m,reviews,True); assert bad.returncode==2 and out is None
        f.write_bytes(orig)
    r=call('validate','--manifest',m,'--reviews',dump(tmp_path/'r.json',reviews),'--evidence-dir',tmp_path)
    assert r.returncode==2 and 'own evidence' in r.stdout


def test_historical_bound_review_needs_matching_detached_documents(tmp_path):
    m, reviews, _ = setup_bound(tmp_path,'Q0_scene')
    data=json.loads(m.read_text()); del data['review_contract']['evidence_bundle'];dump(m,data)
    reviews['manifest_sha256']=digest(m)
    detached=tmp_path/'archived-m0';detached.mkdir()
    for name in ('scene-state.json','shots.json'):(m.parent/name).rename(detached/name)
    r,v=check(m,reviews,True); assert r.returncode==3 and v['candidate_evidence_status']=='unverified'
    args=['validate','--manifest',m,'--reviews',dump(tmp_path/'r.json',reviews),'--require-pass','--evidence-dir',detached,'--report',tmp_path/'historical.json']
    r=call(*args); assert r.returncode==0,r.stdout+r.stderr
    v=json.loads((tmp_path/'historical.json').read_text()); assert v['candidate_evidence_source']=='verified_detached'
    original=(detached/'scene-state.json').read_bytes();(detached/'scene-state.json').write_text('{}');r=call(*args);assert r.returncode==2
    (detached/'scene-state.json').write_bytes(original); (detached/'shots.json').write_bytes(b'[]'); assert call(*args).returncode==2


def test_formal_policy_receipt_is_candidate_bound_and_fail_closed(tmp_path):
    manifest, reviews, args = setup_bound(tmp_path, 'Q0_scene')
    # The original receipt is copied byte-for-byte and its digest is sealed by the manifest.
    receipt = json.loads((manifest.parent/'policy-receipt.json').read_text())
    assert receipt['project_binding']['source_video_sha256'] == json.loads(manifest.read_text())['source_video']['sha256']
    assert json.dumps(receipt, sort_keys=True) == json.dumps(json.loads(Path(args[args.index('--policy-receipt')+1]).read_text()), sort_keys=True)
    good = copy.deepcopy(reviews)
    good['records'][0]['metrics'] = [{'name':'camera distance','reference_value':10,'model_value':10.4,
        'unit_or_basis':'m','relative_error_pct':4,'tolerance_pct':5}]
    proc, report = check(manifest, good, True)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    mismatched = copy.deepcopy(good)
    mismatched['records'][0]['metrics'][0]['tolerance_pct'] = 4
    proc, _ = check(manifest, mismatched, True)
    assert proc.returncode == 1 and 'does not match policy receipt' in proc.stdout
    unknown = copy.deepcopy(receipt)
    unknown['gate_decisions'][0].update(applicability='unknown', conflicts=['retrieved rules conflict'], user_decision_required=True)
    unknown['unknowns'] = ['Q0 tolerance unresolved']
    dump(manifest.parent/'policy-receipt.json', unknown)
    proc, report = check(manifest, reviews, True)
    assert proc.returncode == 2 and report is None and 'SHA-256 mismatch' in proc.stdout


def test_prepare_blocks_unresolved_policy_and_rejects_wrong_candidate_identity(tmp_path):
    _, _, args = setup_bound(tmp_path, 'Q0_scene')
    receipt_path = Path(args[args.index('--policy-receipt')+1])
    data = json.loads(receipt_path.read_text())
    data['gate_decisions'][0].update(applicability='unknown', conflicts=['unresolved conflict'], user_decision_required=True)
    data['unknowns'] = ['resolve Q0 applicability']
    dump(receipt_path, data)
    blocked = call(*args, '--out', tmp_path/'blocked')
    assert blocked.returncode == 3 and 'BLOCKED' in blocked.stderr and not (tmp_path/'blocked').exists()
    data['gate_decisions'][0].update(applicability='current project', conflicts=[], user_decision_required=False)
    data['unknowns'] = []
    data['project_binding']['source_video_sha256'] = '0' * 64
    dump(receipt_path, data)
    mismatch = call(*args, '--out', tmp_path/'mismatch')
    assert mismatch.returncode == 2 and 'identity does not match' in mismatch.stderr and not (tmp_path/'mismatch').exists()
