"""Main host: pack fixed diagnostic job(s) + ComfyUI graphs, without altering a film KB or enabling formal jobs."""
import argparse
import json
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT/'nodes/bm3060'));import contract as c

def build(jobs,out):
    c.need(jobs and not out.exists(),'OUTPUT_EXISTS_OR_NO_JOBS');seen=set()
    with tempfile.TemporaryDirectory() as tmp:
        target=Path(tmp)/'BM3060-test';target.mkdir()
        # Explicit payload allowlist, never copy host env, arbitrary local logs/weights or Python caches.
        names=['worker.py','run_job.ps1','prepare_model.ps1','START_HERE_先读.md','nodes/bm3060/__init__.py','nodes/bm3060/contract.py','workflows/smoke.api.json','workflows/smoke.ui.json','workflows/observe.api.json','workflows/observe.ui.json'];
        for rel in names:
            src=ROOT/rel;dst=target/rel;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src,dst)
        def cmd(name,mode,job):
            src=(ROOT/'01_smoke.cmd').read_bytes().decode('ascii').replace('-Mode smoke -Job solo',f'-Mode {mode} -Job {job}');(target/name).write_bytes(src.encode('ascii'))
        for jobdir in jobs:
            j,frames=c.decode_video(jobdir);del frames;id=j['job_id'];c.need(id not in seen,'DUPLICATE_JOB');dest=target/'jobs'/id;dest.mkdir(parents=True);shutil.copyfile(jobdir/'job.json',dest/'job.json');shutil.copyfile(jobdir/j['media'],dest/j['media']);c.decode_video(dest);seen.add(id)
        first='solo' if 'solo' in seen else sorted(seen)[0];cmd('01_smoke.cmd','smoke',first)
        for i,id in enumerate(sorted(seen,key=lambda v:(v!=first,v)),2):cmd(f'{i:02d}_observe_{id}.cmd','observe',id)
        files=sorted(p for p in target.rglob('*') if p.is_file());c.write_new(target/'PACKAGE.lock.json',{p.relative_to(target).as_posix():c.sha(p) for p in files});out.parent.mkdir(parents=True,exist_ok=True)
        # 'x' preserves an earlier bundle and snapshots only the validated temp copy.
        with zipfile.ZipFile(out,'x',compression=zipfile.ZIP_DEFLATED) as z:
            for p in sorted(target.rglob('*')):
                if p.is_file():z.write(p,'BM3060-test/'+p.relative_to(target).as_posix())
    print('KIT_SHA256',c.sha(out))
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--job-dir',action='append',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();build(a.job_dir,a.out)
