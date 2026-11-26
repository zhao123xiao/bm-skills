import hashlib
import json
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "skill" / "bm-skills" / "tools" / "review_evidence.py"


def call(*args):
    return subprocess.run([sys.executable, str(TOOL), *map(str, args)], capture_output=True,
                          text=True, encoding="utf-8", errors="replace")


def freeze(tmp_path):
    source = tmp_path / "annotated frame.png"
    source.write_bytes(b"review input bytes v1")
    out = tmp_path / "bundle"
    result = call("freeze", "--out", out, "--file", f"annotation={source}")
    assert result.returncode == 0, result.stderr
    receipt = json.loads(result.stdout)
    return source, out, receipt


def test_freezes_exact_bytes_and_verifies_against_verdict_manifest_digest(tmp_path):
    source, bundle, receipt = freeze(tmp_path)
    source.write_bytes(b"later working copy")
    result = call("verify", "--bundle", bundle, "--manifest-sha256", receipt["manifest_sha256"])
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["status"] == "verified" and report["items"] == 1
    manifest = json.loads((bundle / "evidence-manifest.json").read_text(encoding="utf-8"))
    item = manifest["items"][0]
    archived = bundle / item["path"]
    assert archived.suffix == ".png"
    assert archived.read_bytes() == b"review input bytes v1"
    assert item["sha256"] == hashlib.sha256(archived.read_bytes()).hexdigest()
    assert item["size_bytes"] == len(b"review input bytes v1")


def test_verification_rejects_wrong_manifest_digest_tampering_and_unlisted_objects(tmp_path):
    _, bundle, receipt = freeze(tmp_path)
    wrong = call("verify", "--bundle", bundle, "--manifest-sha256", "0" * 64)
    assert wrong.returncode == 2 and "manifest SHA-256" in wrong.stderr

    manifest = json.loads((bundle / "evidence-manifest.json").read_text(encoding="utf-8"))
    archived = bundle / manifest["items"][0]["path"]
    archived.write_bytes(archived.read_bytes() + b"tamper")
    tampered = call("verify", "--bundle", bundle, "--manifest-sha256", receipt["manifest_sha256"])
    assert tampered.returncode == 2 and "size or SHA-256 mismatch" in tampered.stderr

    archived.write_bytes(b"review input bytes v1")
    (bundle / "objects" / "unlisted").write_bytes(b"extra")
    extra = call("verify", "--bundle", bundle, "--manifest-sha256", receipt["manifest_sha256"])
    assert extra.returncode == 2 and "unlisted files" in extra.stderr

    (bundle / "objects" / "unlisted").unlink()
    (bundle / "notes.txt").write_text("not part of the frozen manifest", encoding="utf-8")
    extra_root = call("verify", "--bundle", bundle, "--manifest-sha256", receipt["manifest_sha256"])
    assert extra_root.returncode == 2 and "unlisted root files" in extra_root.stderr


def test_freeze_refuses_overwrite_and_duplicate_labels(tmp_path):
    source, bundle, _ = freeze(tmp_path)
    overwrite = call("freeze", "--out", bundle, "--file", f"annotation={source}")
    assert overwrite.returncode == 2 and "refusing to overwrite" in overwrite.stderr
    duplicate = call("freeze", "--out", tmp_path / "other", "--file",
                     f"annotation={source}", "--file", f"annotation={source}")
    assert duplicate.returncode == 2 and "duplicate evidence label" in duplicate.stderr


def _write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def dossier(tmp_path):
    _, bundle, receipt = freeze(tmp_path)
    verdicts = tmp_path / "verdicts"
    verdicts.mkdir()
    manifest = json.loads((bundle / "evidence-manifest.json").read_bytes())
    data = {"protocol": "bm-review-verdict/1.0", "review_id": "s03", "verdict_id": "A",
            "reviewer": "Reviewer A", "reviewed_at": "2026-11-25T11:00:00+08:00",
            "outcome": "无法区分", "rationale": "The sleeve edge is obscured.",
            "evidence_bundle": "bundle", "evidence_manifest_sha256": receipt['manifest_sha256'],
            "cited_inputs": {"annotation": manifest['items'][0]['sha256']}}
    a = _write(verdicts / "a.json", data)
    b = _write(verdicts / "b.json", dict(data, verdict_id="B", reviewer="Reviewer B"))
    return tmp_path / "review-index.json", a, b


def test_index_roundtrip_independent_verdicts_and_append_only_snapshots(tmp_path):
    index, a, b = dossier(tmp_path)
    issued = call('index', '--out', index)
    assert issued.returncode == 0, issued.stderr + issued.stdout
    digest = json.loads(issued.stdout)['index_sha256']
    assert digest == hashlib.sha256(index.read_bytes()).hexdigest()
    rows = json.loads(index.read_bytes())['verdicts']
    assert [r['sha256'] for r in rows] == [hashlib.sha256(p.read_bytes()).hexdigest() for p in (a, b)]
    ok = call('verify-all', '--index', index, '--index-sha256', digest)
    assert ok.returncode == 0 and len(json.loads(ok.stdout)['verdicts']) == 2
    assert call('index', '--out', index).returncode == 2
    bad_pin = call('verify-all', '--index', index, '--index-sha256','0'*64)
    assert bad_pin.returncode == 2 and 'SHA-256' in bad_pin.stderr
    c_data = dict(json.loads(b.read_bytes()), verdict_id='C', supersedes={
        'verdict_id':'A', 'verdict_sha256':rows[0]['sha256'],'reason':'Rechecked crop at source frame 191.'})
    c = _write(a.parent / 'c.json', c_data)
    stale = call('verify-all','--index',index)
    assert stale.returncode == 2 and 'unindexed verdict' in stale.stdout
    newer = call('index','--out',tmp_path / 'review-index-r02.json')
    assert newer.returncode == 0 and hashlib.sha256(index.read_bytes()).hexdigest() == digest
    c_data['supersedes']['verdict_sha256'] = '0'*64
    _write(c,c_data)
    assert call('index','--out',tmp_path/'bad-replacement.json').returncode == 2


def test_batch_reports_failing_and_surviving_verdicts_and_missing_objects(tmp_path):
    index, a, b = dossier(tmp_path)
    assert call('index','--out',index).returncode == 0
    saved = a.read_bytes(); a.write_bytes(saved+b' ')
    result = call('verify-all','--index',index)
    rows = json.loads(result.stdout)['verdicts']
    assert result.returncode == 2 and [r['verified'] for r in rows] == [False, True]
    a.unlink()
    missing = call('verify-all','--index',index)
    assert missing.returncode == 2 and 'missing' in json.loads(missing.stdout)['verdicts'][0]['error']
    a.write_bytes(saved)
    only_object = next((tmp_path/'bundle/objects').iterdir()); only_object.unlink()
    broken = call('verify-all','--index',index)
    assert broken.returncode == 2 and all(not row['verified'] for row in json.loads(broken.stdout)['verdicts'])


def test_historical_citation_and_verdict_source_digest_are_checked(tmp_path):
    index, a, _ = dossier(tmp_path)
    old = tmp_path/'original.md'; old.write_bytes(b'original independent verdict')
    v = json.loads(a.read_bytes()); v.update(reviewed_at=None,original_verdict={'path':'original.md','sha256':hashlib.sha256(old.read_bytes()).hexdigest()})
    v['cited_inputs']['annotation']='9'*64; _write(a,v)
    mismatch=call('index','--out',index)
    assert mismatch.returncode == 2 and not index.exists()
    rows=json.loads(mismatch.stdout)['verdicts']
    assert 'cited input annotation' in rows[0]['error'] and rows[1]['verified']
    del v['cited_inputs'];_write(a,v)
    assert call('index','--out',index).returncode == 0
    old.write_bytes(b'changed original')
    result=call('verify-all','--index',index)
    assert result.returncode == 2 and 'original verdict SHA-256 mismatch' in result.stdout


def test_empty_or_invalid_verdicts_never_publish_an_index(tmp_path):
    index, a, b = dossier(tmp_path)
    v=json.loads(a.read_bytes()); del v['evidence_manifest_sha256']; _write(a,v)
    assert call('index','--out',index).returncode == 2 and not index.exists()
    a.unlink(); b.unlink()
    assert call('index','--out',index).returncode == 2 and not index.exists()


def test_rejects_unsafe_references_even_when_the_expected_bytes_exist(tmp_path):
    index, a, _ = dossier(tmp_path)
    v=json.loads(a.read_bytes())
    for spelling in ('../'+tmp_path.name+'/bundle', 'C:/foo', 'objects\\annotation'):
        _write(a,dict(v,evidence_bundle=spelling))
        invalid=call('index','--out',index)
        assert invalid.returncode == 2 and 'invalid relative path' in invalid.stdout and not index.exists()
    manifest=tmp_path/'bundle/evidence-manifest.json'; data=json.loads(manifest.read_bytes()); data['items'][0]['path']='objects/../objects/'+data['items'][0]['sha256']; _write(manifest,data)
    invalid=call('verify','--bundle',manifest.parent,'--manifest-sha256',hashlib.sha256(manifest.read_bytes()).hexdigest())
    assert invalid.returncode == 2 and 'invalid object path' in invalid.stderr


def test_symlink_manifest_object_and_verdict_are_rejected(tmp_path):
    import pytest
    index, a, _ = dossier(tmp_path)
    manifest=tmp_path/'bundle/evidence-manifest.json'; manifest_sha=hashlib.sha256(manifest.read_bytes()).hexdigest()
    for original in [manifest, next((manifest.parent/'objects').iterdir()), a]:
        other=tmp_path/('external-'+original.name); original.rename(other)
        try:
            original.symlink_to(other)
        except OSError as exc:
            other.rename(original); pytest.skip(f'host cannot create file symlinks: {exc}')
        result=(call('index','--out',index) if original == a else
                call('verify','--bundle',manifest.parent,'--manifest-sha256',manifest_sha))
        assert result.returncode == 2 and 'symlink' in (result.stderr + result.stdout)
        original.unlink(); other.rename(original)


def test_freeze_detects_mutation_between_copy_and_recheck_without_publishing(tmp_path, monkeypatch):
    import importlib.util
    spec=importlib.util.spec_from_file_location('review_evidence_checked',TOOL)
    mod=importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    src=tmp_path/'source'; src.write_bytes(b'old'); out=tmp_path/'archive'
    copy=mod.shutil.copyfileobj
    def changing(source, dest, length):
        copy(source,dest,length)
        src.write_bytes(b'new bytes during copy')
    monkeypatch.setattr(mod.shutil,'copyfileobj',changing)
    assert mod.main(['freeze','--out',str(out),'--file',f'annotation={src}']) == 2
    assert not out.exists() and not list(tmp_path.glob('.bm-freeze-*'))
