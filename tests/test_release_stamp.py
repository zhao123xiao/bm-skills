import importlib.util
import shutil
import stat
import subprocess
import sys
import zipfile
from pathlib import Path


REPO = Path(__file__).resolve().parents[1]
BUILD_SCRIPT = REPO / "skill/bm-skills/tools/build_skill_release.py"


def load_builder():
    spec = importlib.util.spec_from_file_location("build_release", BUILD_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_payload_digest_is_order_independent_and_path_sensitive():
    builder = load_builder()
    entries = {"a.txt": "a" * 64, "folder/β.json": "b" * 64}
    assert builder.payload_digest(entries) == builder.payload_digest(dict(reversed(list(entries.items()))))
    assert builder.payload_digest(entries) != builder.payload_digest({"b.txt": "a" * 64, "folder/β.json": "b" * 64})


def test_cache_files_are_excluded_from_release_inventory(tmp_path):
    builder = load_builder()
    (tmp_path / "keep.txt").write_text("payload", encoding="utf-8")
    cache = tmp_path / "tools/__pycache__"
    cache.mkdir(parents=True)
    (cache / "module.cpython-312.pyc").write_bytes(b"cache")
    (tmp_path / ".pytest_cache/v/cache").mkdir(parents=True)
    (tmp_path / ".pytest_cache/v/cache/nodeids").write_text("[]", encoding="utf-8")
    assert builder.inventory(tmp_path) == {"keep.txt": b"payload"}


def test_build_extract_and_verify_without_checkout(tmp_path):
    source = tmp_path / "source"
    shutil.copytree(REPO / "skill/bm-skills", source, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    output = tmp_path / "bm-skills-9.8.7.zip"
    builder = load_builder()
    stamp = builder.build(source, output, "9.8.7", "2026-11-25T00:00:00Z")

    extracted_parent = tmp_path / "extracted"
    extracted_parent.mkdir()
    with zipfile.ZipFile(output) as archive:
        archive.extractall(extracted_parent)
    extracted = extracted_parent / "bm-skills"
    result = subprocess.run(
        [sys.executable, str(extracted / "tools/verify_install.py")],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "PASS bm-skills 9.8.7" in result.stdout
    assert stamp["payload_sha256"]
    with zipfile.ZipFile(output) as archive:
        modes = [(info.external_attr >> 16) & 0xFFFF for info in archive.infolist()]
    assert modes and set(modes) == {stat.S_IFREG | 0o644}


def test_build_refuses_existing_archive(tmp_path):
    source = tmp_path / "source"
    shutil.copytree(REPO / "skill/bm-skills", source, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    output = tmp_path / "already-there.zip"
    output.write_bytes(b"preserve me")
    builder = load_builder()
    try:
        builder.build(source, output, "9.8.7", "2026-11-25T00:00:00Z")
    except FileExistsError:
        pass
    else:
        raise AssertionError("build must refuse to overwrite an existing archive")
    assert output.read_bytes() == b"preserve me"


def test_verifier_detects_payload_modification(tmp_path):
    source = tmp_path / "source"
    shutil.copytree(REPO / "skill/bm-skills", source, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    output = tmp_path / "bm-skills-9.8.7.zip"
    load_builder().build(source, output, "9.8.7", "2026-11-25T00:00:00Z")
    with zipfile.ZipFile(output) as archive:
        archive.extractall(tmp_path / "unpacked")
    root = tmp_path / "unpacked/bm-skills"
    (root / "SKILL.md").write_text("tampered", encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(root / "tools/verify_install.py")],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 1
    assert "payload digest mismatch" in result.stderr


def test_verifier_cache_scope_is_relative_to_package_root(tmp_path):
    source = tmp_path / "source"
    shutil.copytree(REPO / "skill/bm-skills", source, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    output = tmp_path / "bm-skills-9.8.7.zip"
    load_builder().build(source, output, "9.8.7", "2026-11-25T00:00:00Z")
    outer = tmp_path / "outer/__pycache__"
    outer.mkdir(parents=True)
    with zipfile.ZipFile(output) as archive:
        archive.extractall(outer)
    root = outer / "bm-skills"
    (root / "tools/__pycache__").mkdir()
    (root / "tools/__pycache__/runtime.pyc").write_bytes(b"runtime cache")
    (root / ".pytest_cache").mkdir()
    (root / ".pytest_cache/state").write_text("runtime cache", encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(root / "tools/verify_install.py")],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "PASS bm-skills 9.8.7" in result.stdout
