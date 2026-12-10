"""Verify the git checkout and optionally link whitebox3d into a local Windows ComfyUI.

--repair-git-eol is an explicit one-time migration for pre-2.6.1 core.autocrlf clones.
Never use git reset/restore/clean on the user's tree. No network requests.
"""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile

SKILL = "skill/bm-skills"


def git(root, *args):
    return subprocess.check_output(["git", "--no-optional-locks", "-C", str(root), *args])


def blob(data, oid):
    # Compare working bytes to the indexed Git blob; release SHA-256 is independently verified next.
    h = hashlib.new({40: "sha1", 64: "sha256"}[len(oid)])
    h.update(b"blob " + str(len(data)).encode("ascii") + b"\0")
    h.update(data)
    return h.hexdigest()


def plain(path):
    st = path.lstat()
    if stat.S_ISLNK(st.st_mode) or getattr(st, "st_file_attributes", 0) & 0x400:
        raise ValueError(f"Refusing a link or reparse point in the skill tree: {path}")
    return st


def plan(root):
    if git(root, "diff", "--cached", "--no-ext-diff", "--name-only", "-z", "HEAD", "--", SKILL, ".gitattributes"):
        raise ValueError("Staged skill/attributes changes present; use a separate clean clone.")
    tree = git(root, "ls-tree", "-rz", "--full-tree", "HEAD", "--", SKILL)
    expected = {}
    for entry in tree.split(b"\0"):
        if not entry:
            continue
        meta, raw = entry.split(b"\t", 1)
        mode, kind, oid = meta.decode("ascii").split()
        if mode not in {"100644", "100755"} or kind != "blob":
            raise ValueError("Not a regular file in the published skill")
        expected[raw.decode("utf-8")] = oid
    if SKILL + "/VERSION.json" not in expected:
        raise ValueError("Not a bm-skills source checkout")
    plain(root / "skill")
    plain(root / SKILL)
    stack = [root / SKILL]
    seen, edits = set(), []
    while stack:
        for p in stack.pop().iterdir():
            if p.name in {"__pycache__", ".pytest_cache"} or p.suffix == ".pyc":
                continue
            st = plain(p)
            if stat.S_ISDIR(st.st_mode):
                stack.append(p)
                continue
            name = p.relative_to(root).as_posix()
            if not stat.S_ISREG(st.st_mode) or name not in expected:
                raise ValueError(f"Unexpected skill file; left untouched: {name}")
            seen.add(name)
            raw = p.read_bytes()
            if blob(raw, expected[name]) == expected[name]:
                continue
            lf = raw.replace(b"\r\n", b"\n")
            if (not raw or b"\0" in raw or b"\r" in lf or raw != lf.replace(b"\n", b"\r\n")
                    or blob(lf, expected[name]) != expected[name] or st.st_nlink != 1
                    or not st.st_mode & stat.S_IWUSR):
                raise ValueError(f"Not a plain Git LF-to-CRLF conversion; refusing to change: {name}")
            edits.append((p, raw, lf, st))
    if seen != expected.keys():
        raise ValueError("Missing tracked skill files; use a separate clean clone.")
    return edits


def apply(edits):
    for p, raw, lf, st in edits:
        tmp = None
        try:
            with tempfile.NamedTemporaryFile(dir=p.parent, prefix=".bm-eol-", delete=False) as f:
                tmp = Path(f.name)
                f.write(lf)
            os.chmod(tmp, stat.S_IMODE(st.st_mode))
            if not os.path.samestat(st, plain(p)) or p.read_bytes() != raw:
                raise ValueError(f"File changed during migration; stopped: {p}")
            os.replace(tmp, p)
        finally:
            if tmp is not None:
                tmp.unlink(missing_ok=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--repair-git-eol", action="store_true", help="restore only a clean checkout's exact Git line endings")
    ap.add_argument("--comfy-root", type=Path, help="after verifying, create the Windows junction (otherwise verify only)")
    args = ap.parse_args()
    root = Path(__file__).resolve().parents[1]
    skill = root / SKILL
    if args.comfy_root and os.name != "nt":
        ap.error("Windows junction install requires Windows Python")
    try:
        edits = plan(root)
        if edits and not args.repair_git_eol:
            raise ValueError(f"{len(edits)} file(s) have only legacy Git CRLF conversions; rerun with --repair-git-eol or clone anew.")
        if edits:
            apply(edits)
            print(f"Restored exact Git bytes for {len(edits)} previously CRLF-converted file(s).", flush=True)
        subprocess.run([sys.executable, "-I", "-B", str(skill / "tools/verify_install.py"), str(skill)], check=True)
        if args.comfy_root:
            ps = shutil.which("powershell.exe")
            if not ps:
                raise ValueError("Windows PowerShell not found")
            subprocess.run([ps, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File",
                            str(skill / "comfyui/Install-Whitebox3d.ps1"), "-ComfyRoot", str(args.comfy_root.resolve())], check=True)
    except (ValueError, OSError, subprocess.CalledProcessError) as e:
        ap.exit(1, f"STOP: {e}\n")


if __name__ == "__main__":
    main()
