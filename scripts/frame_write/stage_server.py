"""Make an offline, source-only sidecar bundle; never copy credentials or alter running services."""
import argparse
from pathlib import Path
import shutil


def stage(out):
    root = Path(__file__).resolve().parent
    shared = root.parents[1]/"skill"/"bm-skills"/"tools"/"frame_write"/"common.py"
    out.mkdir(parents=True, exist_ok=False)
    for path in [shared, *(root/name for name in ("receipt_service.py", "label_service.py", "receipt_view.sql", "nginx-location.conf"))]:
        shutil.copyfile(path, out/path.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path, help="new, empty staging path; no services are restarted")
    stage(parser.parse_args().out)
