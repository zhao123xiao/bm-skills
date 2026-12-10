"""Regress upgrading a pre-2.6.1 Windows working tree without resetting local edits."""
import importlib.util
import os
from pathlib import Path
import subprocess

import pytest


spec = importlib.util.spec_from_file_location("checkout_installer", Path(__file__).resolve().parents[1] / "scripts/install_whitebox3d.py")
installer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(installer)


@pytest.fixture
def checkout(tmp_path):
    skill = tmp_path / installer.SKILL
    skill.mkdir(parents=True)
    for n, data in [("VERSION.json", b"{}\n"), ("one.py", b"# A\n# B\n"),
                    ("keep.txt", b"unchanged\n"), ("already-crlf.ps1", b"# old\r\n")]:
        (skill / n).write_bytes(data)
    def git(*args):
        subprocess.run(["git", "-c", "core.autocrlf=false", "-c", "core.hooksPath=" + os.devnull,
                        "-c", "user.name=test", "-c", "user.email=fixture@example.invalid",
                        "-c", "commit.gpgsign=false", *args], cwd=tmp_path, check=True, capture_output=True)
    git("init", "-q")
    git("add", ".")
    git("commit", "-qm", "before")
    (skill/"one.py").write_bytes(b"# A\r\n# B\r\n")
    return tmp_path, skill, git


def test_migrate_only_exact_conversions(checkout):
    root, skill, _ = checkout
    edits = installer.plan(root)
    assert [e[0].name for e in edits] == ["one.py"]
    installer.apply(edits)
    assert (skill/"one.py").read_bytes() == b"# A\n# B\n"
    assert (skill/"already-crlf.ps1").read_bytes() == b"# old\r\n"
    assert not installer.plan(root)


@pytest.mark.parametrize("case", ["unstaged", "mixed", "missing", "extra", "staged"])
def test_refuse_dirty_or_incomplete_before_writing(checkout, case):
    root, skill, git = checkout
    p = skill/"keep.txt"
    if case == "unstaged":
        p.write_bytes(b"user changed this\n")
    elif case == "mixed":
        (skill/"one.py").write_bytes(b"# A\r\n# B\n")
    elif case == "missing":
        p.unlink()
    elif case == "extra":
        (skill/"user_notes.txt").write_text("keep me", encoding="utf-8")
    elif case == "staged":
        p.write_bytes(b"staged text")
        git("add", str(p))
    before = {x.name:x.read_bytes() for x in skill.iterdir()}
    with pytest.raises(ValueError):
        installer.plan(root)
    assert before == {x.name:x.read_bytes() for x in skill.iterdir()}


def test_refuse_new_local_edit_after_plan(checkout):
    root, skill, _ = checkout
    edits = installer.plan(root)
    p = skill / "one.py"
    p.write_bytes(b"updated after check\n")
    with pytest.raises(ValueError):
        installer.apply(edits)
    assert p.read_bytes() == b"updated after check\n"
    assert not list(skill.glob(".bm-eol-*"))
