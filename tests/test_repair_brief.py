import copy, hashlib, importlib.util, json
from pathlib import Path
import pytest
P=Path(__file__).resolve().parents[1]/'skill/bm-skills/tools/repair_brief.py'
spec=importlib.util.spec_from_file_location('repair_brief',P); mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
b=lambda x:json.dumps(x).encode(); sha=lambda x:hashlib.sha256(x).hexdigest()


def case(gate):
    f=[dict(source_index0=i,shot_id='S' if i<2 else 'T',comparison_sha256=str(i)*64) for i in range(3)]
    m=b({'frames':f,'gate':gate,'review_contract':{'candidate_id':'v1'}})
    r={'protocol':'bm-ai-frame-review/1.2','manifest_sha256':sha(m),'gate':gate,'records':[]}
    for i in (0,1):
        one={**f[i],'status':'needs_repair','unknown_reason':'not in view','issues':[dict(observation_id=f'o{i}',issue_id='P',category='lighting_visibility' if gate=='Q0_scene' else 'character_pose')]}
        if gate=='Q0_scene':one['categories']={'lighting_visibility':'deviation','scene_camera':'unknown'}
        else:
            one['issues'][0]['actor_id']='A';one['actors']={'A':{'categories':{'character_pose':'deviation','action_timing':'unknown'}},'B':{'categories':{'character_pose':'aligned'}}}
        r['records'].append(one)
    r=b(r);return m,r,{'reviews_sha256':sha(r),'items':[]}


def test_color_and_unresolved_are_never_actionable():
    m,r,d=case('Q0_scene');d['items']=[{'observation_id':'o0','kind':k,'basis':'warm palette / unresolved distribution'} for k in ('color_only','unresolved_cause')]; out=mod.route(m,r,d)
    assert not out['cards'] and len(out['withheld'])==2 and out['not_triaged']==['o1'] and len(out['unknowns'])==2


def test_pose_cards_group_only_observed_actor_and_keep_unknowns():
    m,r,d=case('Q1_character');d['items']=[dict(observation_id='o'+str(i),kind='visible_pose',basis='visible arm differs',feature='A silhouette',recheck='adjacent arm contour') for i in (0,1)]; out=mod.route(m,r,d)
    assert len(out['cards'])==1 and out['cards'][0]['actor_id']=='A' and len(out['cards'][0]['observations'])==2
    assert {x['category'] for x in out['unknowns']}=={'action_timing'}
    d['items'][0]['kind']='motion_timing'
    with pytest.raises(ValueError,match='category'):mod.route(m,r,d)


def test_lighting_needs_independent_control_and_temporal_window():
    m,r,d=case('Q0_scene');it=dict(observation_id='o1',kind='light_event',basis='local pulse',feature='light pool',recheck='receiver and control before/after',receiver='panel',control='pillar');d['items']=[it]
    with pytest.raises(ValueError,match='temporal'):mod.route(m,r,d)
    it['window']=[0,2]
    with pytest.raises(ValueError,match='within the shot'):mod.route(m,r,d)
    it['window']=[0,1]; assert mod.route(m,r,d)['cards'][0]['owner']=='lighting';it['control']='panel'
    with pytest.raises(ValueError,match='independent'):mod.route(m,r,d)


def test_stale_candidate_or_review_is_refused():
    m,r,d=case('Q1_character'); d['reviews_sha256']='0'*64
    with pytest.raises(ValueError,match='digest'):mod.route(m,r,d)
    with pytest.raises(ValueError,match='digest'):mod.route(m+b' ',r,{'reviews_sha256':sha(r),'items':[]})


@pytest.mark.parametrize('hold_first', [False, True])
def test_one_observation_cannot_be_held_and_dispatched(hold_first):
    m,r,d=case('Q0_scene'); dispatch=dict(observation_id='o0',kind='shadow_geometry',basis='shadow cast',feature='penumbra',receiver='wall',control='panel',recheck='same projection')
    hold=dict(observation_id='o0',kind='unresolved_cause',basis='unknown origin')
    d['items']=[hold,dispatch] if hold_first else [dispatch,hold]
    with pytest.raises(ValueError,match='conflicting dispositions'): mod.route(m,r,d)


def test_distinct_actions_are_not_two_dispositions_for_one_observation():
    m,r,d=case('Q0_scene'); it=dict(observation_id='o0',kind='shadow_geometry',basis='evidence',feature='edge',receiver='wall',control='board',recheck='replay',window=[0,1]);d['items']=[it,dict(it,kind='light_event')]
    with pytest.raises(ValueError,match='conflicting dispositions'): mod.route(m,r,d)


@pytest.mark.parametrize('gate,kind,neighbor,valid',[
    ('Q0_scene','light_event','missing',False), ('Q1_character','motion_timing','missing',False),
    ('Q0_scene','light_event','unknown',False), ('Q0_scene','light_event','predicted_continue',False),
    ('Q1_character','motion_timing','other_actor',False), ('Q1_character','motion_timing','occluded',False),
    ('Q1_character','motion_timing','not_visible',False), ('Q1_character','motion_timing','unknown',False),
    ('Q1_character','motion_timing','aligned',True), ('Q0_scene','light_event','within_tolerance',True),
])
def test_time_window_needs_each_observed_frame_for_the_same_subject(gate,kind,neighbor,valid):
    m,r,d=case(gate); review=json.loads(r); first,second=review['records']; category='action_timing' if gate=='Q1_character' else 'lighting_visibility'; first['issues'][0]['category']=category
    if gate=='Q1_character':
        for row in (first,second): row['actors']['A']['visibility']='partial';row['actors']['A']['categories'][category]='deviation'
        if neighbor=='other_actor': second['actors']['B']=second['actors'].pop('A')
        elif neighbor=='occluded': second['actors']['A']['visibility']='occluded'
        else: second['actors']['A']['categories'][category]=neighbor
    else: second['categories'][category]=neighbor
    if neighbor=='missing': review['records']=[first]
    r=b(review);d['reviews_sha256']=sha(r);d['items']=[dict(observation_id='o0',kind=kind,basis='confirmed anchor',feature='signed event',recheck='same shot',receiver='wall',control='pillar',window=[0,1])]
    if valid: assert mod.route(m,r,d)['cards'][0]['observations'][0]['window']==[0,1]
    else:
        with pytest.raises(ValueError,match='temporal evidence'): mod.route(m,r,d)

def test_coverage_is_distinct_from_observation_disposition_coverage():
    m,r,d=case('Q0_scene');d['items']=[{'observation_id':'o0','kind':'unresolved_cause','basis':'not enough evidence'},{'observation_id':'o1','kind':'unresolved_cause','basis':'not enough evidence'}]
    out=mod.route(m,r,d)
    assert out['not_triaged']==[]
    assert out['coverage']=={'reviewed_frames':2,'expected_frames':3,'unreviewed_frames':1,'complete':False}
    assert 'coverage' in out['notice']


def test_full_review_coverage_is_reported_only_when_every_manifest_frame_is_present():
    m,r,d=case('Q0_scene'); review=json.loads(r);frame=json.loads(m)['frames'][2]
    review['records'].append({**frame,'status':'aligned','categories':{'lighting_visibility':'aligned','scene_camera':'aligned'},'issues':[]})
    r=b(review);d['reviews_sha256']=sha(r);out=mod.route(m,r,d)
    assert out['coverage']=={'reviewed_frames':3,'expected_frames':3,'unreviewed_frames':0,'complete':True}


def test_coverage_fields_are_defined_in_repair_template():
    template = Path(__file__).resolve().parents[1] / "skill" / "bm-skills" / "templates" / "repair-card.md"
    text = template.read_text(encoding="utf-8")
    for token in ("reviewed_frames", "expected_frames", "unreviewed_frames", "complete",
                  "不代表判断正确", "not_triaged=[]"):
        assert token in text

