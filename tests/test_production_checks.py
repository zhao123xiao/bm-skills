import sys
from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image, PngImagePlugin

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skill/bm-skills/tools"))
import production_checks as pc
from render_cache import compare_d0, render_frames


def test_frozen_and_blind(tmp_path):
    sets = []
    for tag in ["old", "new"]:
        d = tmp_path / tag
        d.mkdir()
        image = d / "f000000.png"
        meta = PngImagePlugin.PngInfo()
        meta.add_text("File", tag + ".blend")
        Image.new("RGB", (5, 5), "white" if tag == "old" else "black").save(image, pnginfo=meta)
        sha = pc.file_digest(image)
        sets.append({0: {"sha256": sha}})
        assert pc.verify_inputs(tmp_path, {f"{tag}/f000000.png": sha}) == 1
    keys = pc.blind_mapping(*sets, [0])
    vote = [{"i": 0, "choice": keys[0]["new"]}]
    for i, pair in pc.blind_pairs(keys, tmp_path / "old", tmp_path / "new"):
        for k, raw in pair.items():
            assert b".blend" not in raw and not Image.open(BytesIO(raw)).info
            assert Image.open(BytesIO(raw)).getpixel((0, 0))[0] == (0 if k == vote[0]["choice"] else 255)
    assert pc.tally(keys, vote, *sets)["counts"] == {"new": 1}
    with pytest.raises(ValueError):
        pc.tally(keys, vote * 2, *sets)
    with pytest.raises(ValueError):
        pc.tally(keys, [], *sets)
    with pytest.raises(ValueError):
        pc.verify_inputs(tmp_path, {"new/f000000.png": "0" * 64})
    keys[0]["new_sha"] = "0" * 64
    with pytest.raises(ValueError):
        pc.tally(keys, vote, *sets)


def test_contact_and_control():
    a, b, c, d = (0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1)
    tris = [(a, b, c), (a, d, b), (a, c, d), (b, d, c)]
    assert pc.inside_closed_mesh([(0.1, 0.1, 0.1), (2, 2, 2)], tris) == [True, False]
    with pytest.raises(ValueError):
        pc.inside_closed_mesh([a], tris)
    with pytest.raises(ValueError):
        pc.inside_closed_mesh([a], tris[:-1])
    pair = "x | y | z | fog"
    data = dict(
        scene="a", parts={"x": ["z"], "y": ["fog"]}, samples=[[0, [pair]]], summary={pair: [0, 0, 1]}
    )
    kw = dict(required_parts=["x", "y"], times=[0], positive=True)
    assert pc.collision_summary(data, "a", **kw)["solid_hits"] == 1
    with pytest.raises(ValueError):
        pc.collision_summary(data, "a", volumes=["fog"], **kw)
    data["parts"]["x"] = []
    with pytest.raises(ValueError):
        pc.collision_summary(data, "a", **kw)


def test_scores_and_cuts():
    rows = [
        dict(i=i, pts=i, shot=str(i), previous=0.8, frozen=b, frozen_flag=b < 0.73)
        for i, b in enumerate([0.7299999999, 0.72, 0.73])
    ]
    old = [dict(r, frozen=0.8) for r in rows]
    r = pc.regression(rows, old, 0.73, 3)
    assert r["runs"] == 1 and len(r["segments"]) == 2 and r["regressed"] == [0, 1]
    old[1]["pts"] = 300
    with pytest.raises(ValueError):
        pc.regression(rows, old, 0.73, 3)


def test_incremental(tmp_path):
    calls = []

    def run(i, p):
        calls.append(i)
        Image.new("RGB", (8, 8)).save(p)

    def job(blend, deps):
        return render_frames(tmp_path / "cache", [0, 1], {"fps": 30}, blend, run, dependencies=deps)

    deps = {0: "0" * 64, 1: "1" * 64}
    a = job("a", deps)
    assert a["written_bytes"] > 0
    assert job("a", deps)["written_bytes"] == 0
    deps[0] = "2" * 64
    job("b", deps)
    assert calls == [0, 1, 0]
    job("c", {})
    assert calls == [0, 1, 0, 0, 1]
    Path(a["rows"][1]["path"]).write_bytes(b"changed")
    with pytest.raises(ValueError):
        job("d", deps)
    assert list(compare_d0([0], lambda i: b"\x11"))[0]["max_diff"] == 0
    samples = iter([b"\x00", b"\xff"])
    assert list(compare_d0([0], lambda i: next(samples)))[0]["max_diff"] == 255


def test_compact_checkpoint_resume_after_image_commit(tmp_path):
    from compact_panels import compact_pairs
    from scene_archive import file_digest
    from test_ai_frame_review import make_video

    source = make_video(tmp_path / "source.mp4", frames=4)
    render = make_video(tmp_path / "render.mp4", frames=4, colour="white")
    from frame_review import probe

    src = probe(source, "ffprobe")
    rnd = probe(render, "ffprobe")
    frames = tmp_path / "frames"
    frames.mkdir()
    cp = tmp_path / "checkpoint.jsonl"
    identity = {"source_sha256": src["sha256"], "render_sha256": rnd["sha256"], "candidate_id": "R-test"}
    packed = compact_pairs("ffmpeg", src, rnd, frames, checkpoint=cp, identity=identity)
    rows = cp.read_bytes().splitlines()
    rows.pop()
    cp.write_bytes(b"\n".join(rows) + b"\n")
    image = frames / "frame_00000003.png"
    mtime = image.stat().st_mtime_ns
    resumed = compact_pairs("ffmpeg", src, rnd, frames, checkpoint=cp, identity=identity)
    assert len(resumed["frames"]) == 4 and image.stat().st_mtime_ns == mtime
    assert len(cp.read_bytes().splitlines()) == 5
    assert packed["checkpoint_sha256"] == resumed["checkpoint_sha256"]
    with pytest.raises(ValueError):
        compact_pairs(
            "ffmpeg", src, rnd, frames, checkpoint=cp, identity={**identity, "candidate_id": "other"}
        )
    receipt = frames / "frame_00000000.png"
    before = file_digest(receipt)
    with pytest.raises(ValueError, match="budget"):
        compact_pairs("ffmpeg", src, rnd, frames, checkpoint=cp, identity=identity, max_bytes=1)
    assert file_digest(receipt) == before
