import json
import sys
from pathlib import Path

import pytest
from test_candidate_review import call, check, make_reviews_v11, setup_bound
from test_candidate_review import digest as file_hash

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skill/bm-skills/tools"))
from scene_archive import exclusive, read_legacy_stream, verify_archive, write_archive
from scene_state import PROTOCOL, canonical_bytes, digest

META = {
    "protocol": PROTOCOL,
    "scope": {"environment_collections": ["set"], "object_count": 1},
    "timeline": {
        "frame_start": 1,
        "frame_end": 3,
        "frame_step": 1,
        "frame_indices": [1, 2, 3],
        "frame_count": 3,
        "fps_num": 24,
        "fps_den": 1,
    },
}
ID = {"blend_sha256": "a" * 64}
SOURCE = {"decoded_frames": 3, "fps_num": 24, "fps_den": 1}


def sample(i):
    return {"frame": i, "camera": {"name": "a"}, "objects": [{"name": "x", "matrix": [i]}]}, i / 2


def test_signature_resume_and_reuse(tmp_path):
    out = tmp_path / "state.bms"
    other = tmp_path / "other.bms"
    part = tmp_path / "state.bms.part"
    expected = write_archive(other, META, ID, sample)
    frames = [sample(i)[0] for i in [1, 2, 3]]
    state = dict(META, frames=frames)
    assert expected["scene_signature"] == digest(state)
    legacy = tmp_path / "state.json"
    legacy.write_bytes(
        canonical_bytes(dict(protocol=PROTOCOL, scene_signature=digest(state), state=state)) + b"\n"
    )
    assert read_legacy_stream(legacy, SOURCE)["scene_signature"] == expected["scene_signature"]

    def interrupt(i):
        if i == 2:
            raise KeyboardInterrupt
        return sample(i)

    with pytest.raises(KeyboardInterrupt):
        write_archive(out, META, ID, interrupt)
    with pytest.raises(ValueError):
        write_archive(out, META, {"blend_sha256": "b" * 64}, sample, resume=True)
    prefix = part.read_bytes()
    part.write_bytes(prefix + b"torn")
    calls = []
    report = write_archive(out, META, ID, lambda i: calls.append(i) or sample(i), resume=True)
    assert (
        calls == [2, 3]
        and report["reused_frames"] == 1
        and report["written_bytes"] == out.stat().st_size - len(prefix)
    )
    assert other.read_bytes() == out.read_bytes() and not part.exists()
    assert write_archive(out, META, ID, None, resume=True)["written_bytes"] == 0
    assert report["exposure_sha256"] == digest([0.5, 1.0, 1.5])
    with pytest.raises(ValueError):
        verify_archive(out, source=dict(SOURCE, fps_num=25))


def test_archive_rejects_bad_evidence(tmp_path):
    out = tmp_path / "x"
    with exclusive(out), pytest.raises(ValueError, match="lock"):
        write_archive(out, META, ID, sample)
    with pytest.raises(ValueError, match="budget"):
        write_archive(out, META, ID, sample, max_bytes=1)
    assert not out.exists()
    write_archive(out, META, ID, sample, resume=True)
    data = out.read_bytes()
    for bad in [data[:-1], data + b"!", data[:350] + bytes([data[350] ^ 1]) + data[351:]]:
        out.write_bytes(bad)
        with pytest.raises(ValueError):
            verify_archive(out)


def test_formal_stream_and_tamper(tmp_path):
    _, _, args = setup_bound(tmp_path, "Q0_scene")
    out = tmp_path / "stream"
    archive = tmp_path / "scene.bms"
    receipt = write_archive(archive, META, ID, sample)
    args[args.index("--scene-state") + 1] = archive
    r = call(*args, "--out", out)
    assert r.returncode == 0, r.stderr
    manifest = out / "manifest.json"
    data = json.loads(manifest.read_text())
    reviews = make_reviews_v11(data, "Q0_scene")
    reviews["protocol"] = reviews["reviewer"]["prompt_version"] = "bm-ai-frame-review/1.2"
    reviews["manifest_sha256"] = file_hash(manifest)
    proc, report = check(manifest, reviews, True)
    assert proc.returncode == 0, proc.stderr
    assert report["exposure_sha256"] == receipt["exposure_sha256"] and report["candidate_evidence_verified"]
    (out / "scene-state.bms").write_bytes(b"bad")
    assert check(manifest, reviews, True)[0].returncode == 2


def test_compact_evidence_replays_source_and_render(tmp_path):
    from PIL import Image

    _, _, args = setup_bound(tmp_path, "Q0_scene")
    out = tmp_path / "compact"
    r = call(*args, "--out", out, "--compact-frames")
    assert r.returncode == 0, r.stderr
    manifest = out / "manifest.json"
    data = json.loads(manifest.read_text())
    reviews = make_reviews_v11(data, "Q0_scene")
    assert len(list(out.rglob("*.png"))) == 3 and not (out / "source_frames").exists()
    reviews["protocol"] = reviews["reviewer"]["prompt_version"] = "bm-ai-frame-review/1.2"
    reviews["manifest_sha256"] = file_hash(manifest)
    proc, report = check(manifest, reviews, True)
    assert proc.returncode == 0, proc.stderr
    assert report["candidate_evidence_verified"]
    first = out / data["frames"][0]["comparison_image"]
    with Image.open(first) as im:
        im.load()
        im.putpixel((0, 0), (1, 2, 3))
        im.save(first)
    data["frames"][0]["comparison_sha256"] = file_hash(first)
    manifest.write_text(json.dumps(data))
    reviews["manifest_sha256"] = file_hash(manifest)
    reviews["records"][0]["comparison_sha256"] = file_hash(first)
    assert check(manifest, reviews, True)[0].returncode == 2
