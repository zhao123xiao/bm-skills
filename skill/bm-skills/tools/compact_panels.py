"""One lossless comparison per frame. Replay both bound videos when validating."""

import json
import os
import shutil
import subprocess
from contextlib import contextmanager
from hashlib import sha256
from io import BytesIO
from pathlib import Path

from PIL import Image
from scene_state import canonical_bytes, file_digest


@contextmanager
def _rgb(ffmpeg, video):
    with subprocess.Popen(
        [
            ffmpeg,
            "-nostdin",
            "-v",
            "error",
            "-noautorotate",
            "-i",
            video["path"],
            "-map",
            "0:v:0",
            "-fps_mode",
            "passthrough",
            "-pix_fmt",
            "rgb24",
            "-threads",
            "1",
            "-f",
            "rawvideo",
            "pipe:1",
        ],
        stdout=subprocess.PIPE,
    ) as p:
        try:
            yield p.stdout
            if p.stdout.read(1) or p.wait() != 0:
                raise ValueError("extra frames or decoder failed")
        finally:
            if p.poll() is None:
                p.kill()


def compact_pairs(
    ffmpeg, source, render, directory, *, check=None, max_bytes=None, checkpoint=None, identity=None
):
    w, h = source["width"], source["height"]
    size = w * h * 3
    count = source["decoded_frames"]
    if not ffmpeg or (check is not None and len(check) != count):
        raise ValueError("compact evidence requires FFmpeg and exact coverage")
    result = []
    used = 0
    journal = Path(checkpoint) if checkpoint else None
    records = []
    prior = {}
    if journal:
        if identity is None:
            raise ValueError("checkpoint requires a locked video identity")
        if journal.exists():
            if journal.is_symlink() or journal.stat().st_nlink != 1:
                raise ValueError("checkpoint symlink")
            lines = journal.read_bytes().splitlines()
            if not lines or json.loads(lines[0]) != {
                "identity": identity,
                "protocol": "bm-compact-panels/1",
            }:
                raise ValueError("partial review identity changed")
            for i, line in enumerate(lines[1:]):
                row = json.loads(line)
                if row.get("i") != i:
                    raise ValueError("partial review frame sequence changed")
                if i >= count:
                    raise ValueError("extra checkpoint frame")
                prior[i] = row
        else:
            with journal.open("xb") as f:
                f.write(canonical_bytes({"protocol": "bm-compact-panels/1", "identity": identity}) + b"\n")
                f.flush()
                os.fsync(f.fileno())
    with _rgb(ffmpeg, source) as bottom, _rgb(ffmpeg, render) as top:
        for i in range(count):
            a, b = top.read(size), bottom.read(size)
            if len(a) != size or len(b) != size:
                raise ValueError(f"compact native decode incomplete at {i}")
            target = directory / f"frame_{i:08d}.png"
            if target.is_symlink():
                raise ValueError("linked panel")
            hashes = {
                "whitebox_rgb_sha256": sha256(a).hexdigest(),
                "source_rgb_sha256": sha256(b).hexdigest(),
            }
            if check is None:
                if shutil.disk_usage(directory).free < size * 2 + 1024**2:
                    raise ValueError("low space while preparing panels")
                sha = file_digest(target) if target.is_file() else None
                record = prior.get(i)
                if record:
                    if record["native"] != hashes or record["comparison_sha256"] != sha or sha is None:
                        raise ValueError(f"partial review frame changed at {i}")
                    with Image.open(target) as im:
                        if im.size != (w, h * 2) or im.mode != "RGB" or im.tobytes() != a + b:
                            raise ValueError(f"partial review pixels changed at {i}")
                else:
                    if sha is not None:
                        with Image.open(target) as im:
                            if im.size != (w, h * 2) or im.mode != "RGB" or im.tobytes() != a + b:
                                raise ValueError(f"orphan frame differs at {i}")
                    else:
                        encoded = BytesIO()
                        Image.frombytes("RGB", (w, h * 2), a + b).save(encoded, format="PNG")
                        payload = encoded.getvalue()
                        if max_bytes is not None and used + len(payload) > max_bytes:
                            raise ValueError("compact PNG budget exceeded before commit")
                        temp = target.with_name(target.name + f".{os.getpid()}.writing")
                        if list(directory.glob(target.name + ".*.writing")):
                            raise ValueError(f"stale partial image requires inspection at {i}")
                        try:
                            with temp.open("xb") as f:
                                f.write(payload)
                                f.flush()
                                os.fsync(f.fileno())
                            os.replace(temp, target)
                        finally:
                            temp.unlink(missing_ok=True)
                    sha = file_digest(target)
                    record = {"i": i, "native": hashes, "comparison_sha256": sha}
                    if journal:
                        with journal.open("ab") as f:
                            f.write(canonical_bytes(record) + b"\n")
                            f.flush()
                            os.fsync(f.fileno())
                used += target.stat().st_size
                if max_bytes is not None and used > max_bytes:
                    raise ValueError("compact PNG budget exceeded")
                if journal:
                    records.append(record)
            else:
                row = check[i]
                if (
                    not isinstance(row, dict)
                    or row.get("source_index0") != i
                    or target.is_symlink()
                    or row.get("comparison_image") != str(target.relative_to(directory.parent))
                    or any(row.get(k) != v for k, v in hashes.items())
                ):
                    raise ValueError("compact panel mapping or native hash mismatch")
                with Image.open(target) as im:
                    if im.size != (w, h * 2) or im.mode != "RGB" or im.tobytes() != a + b:
                        raise ValueError("compact pixel identity mismatch")
            result.append(hashes)
    if journal and check is None:
        return dict(frames=result, records=records, checkpoint_sha256=file_digest(journal), bytes=used)
    return result
