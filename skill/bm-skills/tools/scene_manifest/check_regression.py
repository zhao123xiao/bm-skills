"""Read-only release regressions: verify each real witness, then reject independent mutated copies."""
import argparse, copy, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import contract


def check(plan, root):
    spec = contract.read(plan)
    verified = contract.validate(spec, root)
    if verified['formal_Q0_pass'] or verified['status'] != 'eligible_for_isolated_preview_only':
        raise ValueError('previsualization wrongly certified')
    def wrong_source(d):
        d['sources'][d['source_ref']]['sha256'] = '0' * 64
    def wrong_pts(d):
        d['timeline']['keyframes'][0]['pts'] += 1
    def missing_motion(d):
        del d['timeline']['motion_check'][0]
    def wrong_shot(d):
        d['timeline']['shots'][0]['source_index0_end'] -= 1
    def duplicate_asset(d):
        d['instances'].append(d['instances'][0])
    def signoff(d):
        d['qa']['visual_pass'] = True
    def broken_lens(d):
        next(a for a in d['instances'] if a['kind']=='camera')['camera']['lens_keys'].pop()
    cases=[(wrong_source,'source hash mismatch'),(wrong_pts,'native keyframe mismatch'),(missing_motion,'all-frame evidence/PTS mismatch'),(wrong_shot,'shot gaps'),(duplicate_asset,'duplicate or empty instance ID'),(signoff,'preview only')]
    if any(a.get('camera',{}).get('lens_keys') for a in spec['instances']): cases.append((broken_lens,'invalid lens track'))
    rejects={}
    for change,expected in cases:
        mutated=copy.deepcopy(spec); change(mutated)
        try: contract.validate(mutated,root)
        except ValueError as e:
            if str(e)!=expected: raise
            rejects[change.__name__]=str(e)
        else: raise RuntimeError(f'bad plan accepted: {change.__name__}')
    return {'plan_sha256':contract.digest(plan),'positive':verified,'rejected':rejects}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',required=True,type=Path);p.add_argument('plans',nargs='+',type=Path);a=p.parse_args();print(json.dumps([check(q,a.root) for q in a.plans],ensure_ascii=False,indent=2))
