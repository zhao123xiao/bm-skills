"""Exercise the shipped CLIs against one synthetic-only KB. No changes to the local model stack."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import uuid

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))
from frame_write.common import Fault, require
from frame_write.one_frame import persist
import wb_env
from weknora_api import Client

# Synthetic pagination fixture, independent of any production shot list.
PAGE_SIZE = 100
N = 2 * PAGE_SIZE + 7
CUTS = [N // 3, 2 * N // 3]


def generate(root, name):
    from PIL import Image, ImageDraw

    pkg = root / "package"
    target = pkg / "frames" / "all-frames"
    target.mkdir(parents=True)
    frames = []
    digest = hashlib.sha256()
    for i in range(N):
        shot = "S%02d" % (1 + sum(i >= c for c in CUTS))
        im = Image.new("RGB", (320, 224), (230, 230, 230))
        draw = ImageDraw.Draw(im)
        x = 10 + (i * 3) % 195
        y = 10 + (i * 5) % 95
        draw.rectangle((x, y, x + 100, y + 100), fill=(64, 64, 64))
        draw.text((10, 195), f"{shot} {i:03d}", fill="black")
        path = target / f"f{i:06d}.jpg"
        im.save(path, quality=95, subsampling=0)
        data = path.read_bytes()
        digest.update(data)
        frames.append(
            dict(
                record_type="frame",
                source_frame_index=i,
                pts=i,
                time_base="1/24",
                shot_id=shot,
                frame_path=path.relative_to(pkg).as_posix(),
                file_bytes=len(data),
                frame_sha256=hashlib.sha256(data).hexdigest(),
            )
        )
    require(len({f["frame_sha256"] for f in frames}) == N, "fixture_collision")
    head = dict(
        record_type="package",
        synthetic=True,
        decoded_frames=N,
        time_base="1/24",
        source_sha256=digest.hexdigest(),
    )
    with (pkg / "manifest.jsonl").open("x", encoding="utf-8") as f:
        for row in [head, *frames]:
            f.write(json.dumps(row) + "\n")
    persist(root / "video.json", dict(video_name=name, frame_pkg=str(pkg), cuts=CUTS, total_frames=N))


def read(path):
    with path.open(encoding="utf-8") as stream:
        return json.load(stream)


def summary(shots, assignments):
    raw = [[s["shot"], [[c["frame"], c["covers"]] for c in s["candidates"]]] for s in shots]
    return hashlib.sha256(
        json.dumps([raw, assignments], sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def run(root, phase):
    root = root.resolve()
    config = root / "video.json"
    if phase == "prepare":
        require(not config.exists(), "new_empty_test_directory_required")
        generate(root, "BM28-Synthetic-" + uuid.uuid4().hex)
        print("Prepared synthetic package. No requests sent.")
        return
    require(phase in ("check", "first", "full"), "bad_phase")
    require(wb_env.api_mode(), "api_mode_required")
    cfg, _ = wb_env.load_video(config)
    name = cfg["video_name"]
    require(
        re.fullmatch("BM28-Synthetic-[a-f0-9]{32}", name)
        and cfg["total_frames"] == N
        and cfg["cuts"] == CUTS
        and Path(cfg["frame_pkg"]).resolve() == root / "package",
        "isolated_test_only",
    )
    with (root / "package" / "manifest.jsonl").open(encoding="utf-8") as stream:
        require(json.loads(stream.readline()).get("synthetic") is True, "synthetic_only")
    os.environ["BM_WEKNORA_OUT_ROOT"] = str(root / "out")
    env = wb_env.api_env(name)
    require(
        not env["kb_id"] and not env["kb_name"] and env["auto_create"], "unset_fixed_kb_for_synthetic_test"
    )
    if not env["embed_model_id"] or not env["label_url"]:
        raise wb_env.ConfigError("set BM_WEKNORA_EMBED_MODEL_ID and BM_WEKNORA_LABEL_URL")
    out = root / "out" / name
    current = Client(env).find_kb_by_name(name)
    if current:
        require(
            (out / "kb.json").exists() and read(out / "kb.json")["kb_id"] == current, "unexpected_existing_kb"
        )

    def cli(tool, *args, as_json=False):
        proc = subprocess.run(
            [sys.executable, "-IB", str(TOOLS / (tool + ".py")), *args, "--config", str(config)],
            stdout=subprocess.PIPE if as_json else None,
            encoding="utf-8",
        )
        require(proc.returncode == 0, tool + "_failed")
        if as_json:
            return json.loads(proc.stdout)

    if phase == "check":
        cli("wb_kb_ingest", "--dry-run")
        return
    if phase == "first":
        cli("wb_kb_ingest", "--first-only")
        first = read(out / "single_report.json")
        require(first["pass"] is True and first["verified_originals"] == 1, "first_frame_failed")
        persist(root / "first.json", first)
        return
    first = read(root / "first.json")
    require(
        first["kb_id"] == current and first["scope"] == "one" and first["pass"] is True,
        "run_first_before_full",
    )
    # Re-attest frame zero against the server before expanding the job, even after a restart.
    cli("wb_kb_ingest")
    report = read(out / "report.json")
    require(report["verified_originals"] == N and report["pass"] is True, "incomplete_receipts")
    hit_counts = {}
    for arg in ("--text", "--frame", "--image"):
        q = {
            "--text": "gray square",
            "--frame": "1",
            "--image": str(root / "package/frames/all-frames/f000001.jpg"),
        }[arg]
        result = cli("wb_vec_query", arg, q, "--json", as_json=True)
        require(
            result["kb_id"] == current and result["results"][0]["hits"], "empty_image_vector_results_" + arg
        )
        hit_counts[arg] = len(result["results"][0]["hits"])
    cli("wb_vec_cache", "build")
    cli("wb_vec_cache", "verify")
    cli("wb_keyframe_candidates", "--no-sheets")
    dest = out / "keyframes"
    shots = read(dest / "candidates.json")["shots"]
    selected = [
        dict(frame=f, shot=s["shot"], reason="synthetic shot boundary") for s in shots for f in s["range"]
    ]
    persist(
        dest / "keyframes_selected.json",
        dict(
            video=name,
            selected_by="synthetic-smoke",
            criteria="synthetic boundaries only",
            keyframes=selected,
        ),
    )
    cli("wb_keyframe_commit")
    cli("wb_vec_cache", "verify")
    by_frame = read(dest / "frame_to_keyframe.json")
    require(len(by_frame) == N, "missing_assignment")
    meta = read(out / "vec-cache/cache-meta.json")
    result = dict(
        report,
        synthetic=True,
        cuts=CUTS,
        query_hit_counts=hit_counts,
        candidate_counts=[len(s["candidates"]) for s in shots],
        dimension=meta["dim"],
        keyframes=meta["keyframes"],
        candidate_coverage_sha256=summary(shots, by_frame),
        host_compare="pending",
    )
    persist(root / "handoff.json", result)
    print("Synthetic API checks passed. Return handoff.json for independent host comparison.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("phase", choices=("prepare", "check", "first", "full"))
    p.add_argument("--root", type=Path, required=True)
    args = p.parse_args()
    try:
        run(args.root, args.phase)
    except (Fault, wb_env.ConfigError) as exc:
        sys.exit("STOP: " + str(exc))
    except (ValueError, KeyError, TypeError, OSError, ImportError) as exc:
        sys.exit("STOP: " + type(exc).__name__ + " (check setup and phase order)")
