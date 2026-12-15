"""Render driver for deterministic local frames. Explicit dependencies only for cross-candidate reuse."""

import json
import os
import shutil
from pathlib import Path

from scene_archive import exclusive
from scene_state import canonical_bytes, digest, file_digest


def render_frames(
    root, indices, settings, blend_sha256, render, *, dependencies=None, max_bytes=None, guard=None
):
    """render(i,temp_png) must write a full native frame. Returns a verified ordered file list."""
    root = Path(root)
    indices = list(indices)
    if not indices or len(set(indices)) != len(indices) or any(type(i) != int or i < 0 for i in indices):
        raise ValueError("bad indices")
    if not settings or not blend_sha256:
        raise ValueError("missing render identity")
    complete = dependencies is not None and all(
        isinstance(dependencies.get(i), str) and len(dependencies[i]) == 64 for i in indices
    )
    with exclusive(root):
        root.mkdir(exist_ok=True)
        rows = []
        written = reused = 0
        for i in indices:
            key = digest([settings, i, dependencies[i] if complete else blend_sha256])
            image = root / (key + ".png")
            receipt = root / (key + ".json")
            if image.is_symlink() or receipt.is_symlink():
                raise ValueError("linked cache entry")
            if receipt.exists():
                row = json.loads(receipt.read_bytes())
                if row["i"] != i or row["key"] != key or file_digest(image) != row["sha256"]:
                    raise ValueError("cache corruption")
                reused += image.stat().st_size
            else:
                if image.exists():
                    raise ValueError("orphan cache image, inspect before retry")
                tmp = root / (key + ".part.png")
                side = root / (key + ".part.json")
                if tmp.exists() or side.exists() or tmp.is_symlink() or side.is_symlink():
                    raise ValueError("inspect unfinished render")
                estimate = settings.get("frame_budget", 0)
                if (max_bytes is not None and written + estimate > max_bytes) or shutil.disk_usage(
                    root
                ).free < estimate + 1024**2:
                    raise ValueError("render budget exceeded")
                try:
                    render(i, tmp)
                    if guard:
                        guard()
                    with tmp.open("rb") as f:
                        if f.read(8) != b"\x89PNG\r\n\x1a\n":
                            raise ValueError("expected PNG")
                        f.seek(-12, 2)
                        if f.read() != bytes.fromhex("0000000049454e44ae426082"):
                            raise ValueError("truncated PNG")
                    row = dict(i=i, key=key, sha256=file_digest(tmp), origin=blend_sha256)
                    data = canonical_bytes(row)
                    written += tmp.stat().st_size + len(data)
                    if max_bytes is not None and written > max_bytes:
                        raise ValueError("render budget exceeded")
                    side.write_bytes(data)
                    os.replace(tmp, image)
                    os.replace(side, receipt)
                finally:
                    tmp.unlink(missing_ok=True)
                    side.unlink(missing_ok=True)
            rows.append({**row, "path": str(image.resolve())})
        if guard:
            guard()
        return dict(
            blend_sha256=blend_sha256,
            settings=settings,
            rows=rows,
            written_bytes=written,
            reused_bytes=reused,
            scope="explicit" if complete else "candidate",
        )


def compare_d0(indices, render_pixels):
    """Two independent calls per frozen index, never reuse the render cache for D0."""
    from hashlib import sha256

    indices = list(indices)
    if not indices or len(set(indices)) != len(indices):
        raise ValueError("invalid D0 scope")
    for i in indices:
        first = bytes(render_pixels(i))
        second = bytes(render_pixels(i))
        if not first or len(first) != len(second):
            raise ValueError("different D0 raster sizes")
        diff = 0 if first == second else max(abs(a - b) for a, b in zip(first, second))
        yield dict(
            i=i,
            pixel_sha256=sha256(first).hexdigest(),
            repeat_pixel_sha256=sha256(second).hexdigest(),
            max_diff=diff,
        )
