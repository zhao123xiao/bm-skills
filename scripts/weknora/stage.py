"""Stage public sources. Provision only the dedicated DB reader on explicit first install."""

import argparse
from pathlib import Path
import secrets
import shutil
import subprocess

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parents[1] / "skill/bm-skills/tools"


def stage(target):
    code = target / "code"
    (code / "frame_write").mkdir(parents=True, exist_ok=True)
    shutil.copyfile(HERE / "compose.yaml", target / "compose.yaml")
    for source in (HERE / "service.py", HERE / "label.py", TOOLS / "wb_label_stub.py"):
        shutil.copyfile(source, code / source.name)
    for name in ("__init__.py", "caption_gate.py", "common.py"):
        shutil.copyfile(TOOLS / "frame_write" / name, code / "frame_write" / name)


def provision(docker):
    """No credentials in CLI arguments, logs, app environment, bind mounts or repository."""
    volume = "bm-skills-reader-v1-db"

    def run(*args, data=None):
        return subprocess.run([docker, *args], input=data, capture_output=True, check=True).stdout.strip()

    image = run("inspect", "--format", "{{.Config.Image}}", "weknora-app").decode()
    if volume.encode() in run("volume", "ls", "--format", "{{.Name}}").splitlines():
        raise SystemExit("reader volume already exists, refusing to overwrite")
    db = [
        "exec",
        "-i",
        "xiaoxiao-paradedb",
        "sh",
        "-c",
        'exec psql -X -w -qAt -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d weknora "$@"',
        "psql",
    ]
    schema = (HERE / "reader.sql").read_bytes()
    run(*db, data=schema.replace(b"COMMIT;", b"ROLLBACK;"))
    run("volume", "create", volume)
    pw = secrets.token_urlsafe(48).encode()
    run(
        "run",
        "--rm",
        "-i",
        "--network",
        "none",
        "-v",
        volume + ":/db",
        "--entrypoint",
        "/bin/sh",
        image,
        "-ec",
        "umask 077; cat > /db/pgpass; chown 1000:1000 /db/pgpass",
        data=b"xiaoxiao-paradedb:5432:weknora:bm_skills_reader:" + pw + b"\n",
    )
    run(*db, data=schema)
    run(*db, "-c", r"\password bm_skills_reader", data=(pw + b"\n") * 2)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", type=Path)
    parser.add_argument("--init-reader", action="store_true")
    parser.add_argument("--docker", default="docker")
    a = parser.parse_args()
    stage(a.target)
    if a.init_reader:
        provision(a.docker)
