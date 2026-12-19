"""Patch only the existing server block. Keep both the active and startup configurations."""

import argparse
from pathlib import Path
import subprocess

LOCATION = Path(__file__).with_name("nginx-location.conf").read_bytes()
ANCHOR = b"\n    location /api/ {\n"


def insert(raw):
    if raw.count(ANCHOR) != 1 or b"/api/bm-skills/v1/" in raw:
        raise ValueError("unknown or already patched nginx config")
    return raw.replace(ANCHOR, b"\n" + LOCATION + ANCHOR)


def install(args):
    def run(*cmd, raw=None):
        return subprocess.run(
            [args.docker, "exec", "-i", "weknora-frontend", *cmd], input=raw, capture_output=True, check=True
        ).stdout

    def replace(name, raw):
        run("sh", "-ec", 'cat > "$1.bm-new"; chmod 644 "$1.bm-new"; mv "$1.bm-new" "$1"', "sh", name, raw=raw)

    def reload():
        run("nginx", "-t")
        run("nginx", "-s", "reload")

    paths = ["/etc/nginx/conf.d/default.conf", "/etc/nginx/templates/default.conf.template"]
    old = {p: run("cat", p) for p in paths}
    template = args.template.read_bytes()
    if old[paths[1]] != template:
        raise ValueError("startup template diverged, review before proceeding")
    new = {p: insert(old[p]) for p in paths}
    args.backup.mkdir(parents=True, exist_ok=False)
    for p in paths:
        (args.backup / Path(p).name).write_bytes(old[p])
    touched = []
    try:
        for p in paths:
            if run("cat", p) != old[p]:
                raise ValueError("configuration changed")
            replace(p, new[p])
            touched.append(p)
        reload()
        if args.template.read_bytes() != template:
            raise ValueError("startup template changed")
        args.template.write_bytes(new[paths[1]])
    except BaseException:
        for p in touched:
            replace(p, old[p])
        reload()
        raise


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--docker", default="docker")
    p.add_argument("--template", type=Path, required=True)
    p.add_argument("--backup", type=Path, required=True)
    install(p.parse_args())
