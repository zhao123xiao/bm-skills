"""Compare API candidate coverage with a fresh, read-only host DB export of the same synthetic KB."""

import sys
import json
import re
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[2] / "skill/bm-skills/tools"
sys.path.insert(0, str(TOOLS))
from rtx3060.weknora_smoke import N, CUTS, summary
from frame_write.common import require
import wb_kb_ingest as ing
import wb_vec_cache as cache
from wb_keyframe_candidates import pick


def compare(doc):
    require(
        not ing.wbenv.api_mode()
        and doc["synthetic"] is True
        and doc["frames"] == N
        and doc["cuts"] == CUTS
        and re.fullmatch("BM28-Synthetic-[a-f0-9]{32}", doc["video"]),
        "host_and_synthetic_only",
    )
    ing.VIDEO_NAME, ing.TOTAL_FRAMES, ing.CUTS = doc["video"], N, CUTS
    ing.EMBED_MODEL_ID = doc["model_id"]
    require(ing.kb_id_by_name() == doc["kb_id"], "wrong_target")
    kb, V, _ = cache.load_kb_vectors()
    keys = cache.kb_keyframes(kb)
    require(keys == doc["keyframes"] and V.shape == (N, 2048), "keyframes_or_shape_mismatch")
    shots = []
    for sid, s, e in ing.shot_bounds():
        selected, _, coverage, _, _ = pick(V, s, e, 0.06, 0.9)
        shots.append(dict(shot=sid, candidates=[dict(frame=i, covers=coverage[i]) for i in selected]))
    assignments = {str(f): dict(keyframe=k, dist=d) for f, (k, d) in cache.keyframe_assign(V, keys).items()}
    digest = summary(shots, assignments)
    require(digest == doc["candidate_coverage_sha256"], "candidate_or_coverage_mismatch")
    print(json.dumps(dict(kb_id=kb, host_compare="passed", candidate_coverage_sha256=digest)))


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8") as file:
        compare(json.load(file))
