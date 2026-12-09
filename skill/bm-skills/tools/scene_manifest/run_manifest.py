"""Mandatory pre-model gate -> independent Blender construction. Run from the workstation with paths native to that OS. No fallback to arbitrary pure-Python shot builders; never overwrite an existing blend."""
import argparse,json,subprocess as sp,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent));import contract

def run(plan,root,out,receipt,blender,check=False):
    root,plan,out,receipt=map(lambda v:Path(v).resolve(),(root,plan,out,receipt));builder=Path(__file__).with_name('build_from_manifest.py').resolve();rules=Path(contract.__file__);spec=contract.read(plan);gate=contract.validate(spec,root);mh=contract.digest(plan);bh=contract.digest(builder);vh=contract.digest(rules)
    if out.suffix.lower()!='.blend' or out==receipt or plan in (out,receipt) or any(q in {contract.resolve(root,v['path']) for v in spec['sources'].values()} for q in (out,receipt)):raise ValueError('unsafe output path')
    if out.exists() or receipt.exists():
        if not out.is_file() or not receipt.is_file():raise ValueError('partial previous output; choose a fresh revision path')
        old=contract.read(receipt);match=old.get('manifest_sha256')==mh and old.get('builder_sha256')==bh and old.get('validator_sha256')==vh and old.get('blend_sha256')==contract.digest(out) and old.get('gate')==gate
        if not match:raise ValueError('plan, code or editable project changed; choose a fresh revision path')
        return {'action':'verified existing build','manifest_sha256':mh,'gate':gate,'out':str(out)}
    if check:return {'action':'valid, build not executed','manifest_sha256':mh,'gate':gate}
    out.parent.mkdir(parents=True,exist_ok=True);receipt.parent.mkdir(parents=True,exist_ok=True)
    sp.run([str(blender),'-b','--factory-startup','--disable-autoexec','--python-exit-code','9','-P',str(builder),'--','--manifest',str(plan),'--root',str(root),'--out',str(out),'--receipt',str(receipt)],check=True)
    fresh=contract.read(receipt);contract.req(fresh['manifest_sha256']==mh and fresh['builder_sha256']==bh and fresh['validator_sha256']==vh and fresh['blend_sha256']==contract.digest(out) and fresh['gate']==gate,'post-build mismatch');return {'action':'built from validated manifest','manifest_sha256':mh,'gate':gate,'out':str(out)}
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--manifest',required=True);p.add_argument('--root',required=True);p.add_argument('--out',required=True);p.add_argument('--receipt',required=True);p.add_argument('--blender',default='blender');p.add_argument('--check',action='store_true');a=p.parse_args();print(json.dumps(run(a.manifest,a.root,a.out,a.receipt,a.blender,a.check),ensure_ascii=False))
