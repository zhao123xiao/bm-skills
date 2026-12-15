"""Streaming storage for the canonical scene protocol. No Blender dependency."""

import json
import math
import os
import shutil
import socket
import struct
import zlib
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path

from scene_state import PROTOCOL, canonical_bytes, digest, file_digest

MAGIC = b"BMSTATE\x01\n"
BLOCK = struct.Struct(">II32s")
MAX_ROW = 256 * 1024**2


@contextmanager
def exclusive(path):
    """O_EXCL works across Windows/WSL. Never guess whether another host's lock is stale."""
    lock = Path(str(path) + ".lock")
    lock.parent.mkdir(parents=True, exist_ok=True)
    try:
        f = lock.open("x", encoding="utf8")
    except FileExistsError:
        raise ValueError(f"writer lock exists: {lock}. Verify owner before recovering.") from None
    try:
        with f:
            json.dump({"host": socket.gethostname(), "pid": os.getpid()}, f)
        yield
    finally:
        lock.unlink()


def independent_copy(source, target):
    """Prefer a copy-on-write clone. Never share a writable inode with frozen evidence."""
    with source.open("rb") as src, target.open("xb") as out:
        try:
            import fcntl

            fcntl.ioctl(out.fileno(), 0x40049409, src.fileno())  # Linux FICLONE
            return "clone"
        except (ImportError, OSError):
            out.seek(0)
            out.truncate()
            shutil.copyfileobj(src, out, 1024**2)
            return "copy"


def _encode(value):
    raw = canonical_bytes(value)
    body = zlib.compress(raw, 3)
    if max(len(raw), len(body)) > MAX_ROW:
        raise ValueError("scene record exceeds size limit")
    return BLOCK.pack(len(body), len(raw), sha256(body).digest()) + body


def _read(f):
    head = f.read(BLOCK.size)
    if len(head) != BLOCK.size:
        raise EOFError
    size, n, checksum = BLOCK.unpack(head)
    if not 0 < size <= MAX_ROW or not 0 < n <= MAX_ROW:
        raise ValueError("invalid scene block size")
    body = f.read(size)
    if len(body) != size:
        raise EOFError
    if sha256(body).digest() != checksum:
        raise ValueError("scene block checksum mismatch")
    decoder = zlib.decompressobj()
    raw = decoder.decompress(body, n + 1)
    if len(raw) != n or decoder.unused_data or not decoder.eof:
        raise ValueError("invalid scene block")
    value = json.loads(raw)
    if canonical_bytes(value) != raw or not isinstance(value, dict):
        raise ValueError("noncanonical scene block")
    return value


class StreamDigest:
    def __init__(self, meta):
        if meta["protocol"] != PROTOCOL or "frames" in meta or not meta["scope"]["environment_collections"]:
            raise ValueError("invalid scene metadata")
        self.meta = meta
        t = meta["timeline"]
        self.indices = t["frame_indices"]
        if (
            not self.indices
            or t["frame_count"] != len(self.indices)
            or t["frame_step"] <= 0
            or self.indices[-1] != t["frame_end"]
            or any(
                type(v) != int or v != t["frame_start"] + i * t["frame_step"]
                for i, v in enumerate(self.indices)
            )
        ):
            raise ValueError("invalid scene timeline")
        prefix, self.suffix = canonical_bytes(dict(meta, frames=[])).split(b'"frames":[]')
        self.hash = sha256(prefix + b'"frames":[')
        self.suffix = b"]" + self.suffix
        self.exposure = []
        self.camera_rows = []

    def add(self, row, exposure):
        i = len(self.camera_rows)
        if (
            row["frame"] != self.indices[i]
            or not row["camera"]
            or type(exposure) not in (int, float)
            or not math.isfinite(exposure)
            or len(row["objects"]) != self.meta["scope"]["object_count"]
            or not row["objects"]
        ):
            raise ValueError("invalid scene row, camera, exposure or scope")
        if i:
            self.hash.update(b",")
        self.hash.update(canonical_bytes(row))
        self.exposure.append(exposure)
        self.camera_rows.append({"frame": row["frame"], "camera": True})

    def seal(self, identity):
        if len(self.camera_rows) != len(self.indices):
            raise ValueError("missing scene frames")
        h = self.hash.copy()
        h.update(self.suffix)
        return {
            "scene_signature": h.hexdigest(),
            "exposure_sha256": digest(self.exposure),
            "identity_sha256": digest(identity),
        }


def _write(f, data, limit, root):
    required = f.tell() + len(data)
    if (limit is not None and required > limit) or shutil.disk_usage(root).free < len(data) + 1024**2:
        raise ValueError("scene storage budget exceeded, committed blocks retained")
    f.write(data)
    f.flush()
    os.fsync(f.fileno())


def write_archive(path, meta, identity, measure, *, resume=False, max_bytes=None, guard=None):
    """measure(frame) -> (legacy frame dict, evaluated exposure). Skip verified blocks."""
    path = Path(path)
    part = path.with_name(path.name + ".part")
    header = {"identity": identity, "meta": meta}
    acc = StreamDigest(meta)
    with exclusive(path):
        for candidate in (path, part):
            if candidate.is_symlink() or (candidate.exists() and candidate.stat().st_nlink != 1):
                raise ValueError("shared or linked output refused")
        if path.exists():
            if not resume:
                raise FileExistsError(path)
            receipt = verify_archive(path, expected=header)
            if guard:
                guard()
            return {**receipt, "reused_frames": len(acc.indices), "written_bytes": 0}
        if max_bytes is not None and (max_bytes < 1 or (part.exists() and part.stat().st_size > max_bytes)):
            raise ValueError("scene storage budget exceeded")
        if part.exists() and not resume:
            raise FileExistsError(f"{part}: use --resume after checking owner")
        with part.open("r+b" if part.exists() else "x+b") as f:
            written = 0

            def append(data):
                nonlocal written
                _write(f, data, max_bytes, path.parent)
                written += len(data)

            try:
                if f.read(len(MAGIC)) != MAGIC:
                    if f.tell() < len(MAGIC):
                        raise EOFError
                    raise ValueError("wrong scene archive header")
                if digest(_read(f)) != digest(header):
                    raise ValueError("candidate, scope or settings changed")
            except EOFError:
                f.seek(0)
                f.truncate()
                append(MAGIC + _encode(header))

            def existing():
                pos = f.tell()
                try:
                    return _read(f)
                except EOFError:
                    f.seek(pos)
                    f.truncate()
                    return None

            reused = 0
            for frame in acc.indices:
                block = existing()
                if block is None:
                    row, ev = measure(frame)
                    acc.add(row, ev)
                    append(_encode({"row": row, "exposure": ev}))
                else:
                    acc.add(block["row"], block["exposure"])
                    reused += 1
            if guard:
                guard()
            footer = acc.seal(identity)
            old = existing()
            if old is None:
                append(_encode(footer))
            elif old != footer or f.read(1):
                raise ValueError("invalid archive footer")
        receipt = verify_archive(part, expected=header)
        if guard:
            guard()
        if path.exists():
            raise FileExistsError(path)
        os.replace(part, path)
        return {**receipt, "reused_frames": reused, "written_bytes": written}


def verify_archive(path, expected=None, source=None):
    try:
        with Path(path).open("rb") as f:
            if f.read(len(MAGIC)) != MAGIC:
                raise ValueError("wrong archive version")
            header = _read(f)
            if expected is not None and digest(header) != digest(expected):
                raise ValueError("scene identity changed")
            identity = header["identity"]
            acc = StreamDigest(header["meta"])
            for _ in acc.indices:
                block = _read(f)
                acc.add(block["row"], block["exposure"])
            footer = acc.seal(identity)
            if _read(f) != footer or f.read(1):
                raise ValueError("archive signature or length mismatch")
        if source is not None:
            from frame_review_scope import invalid_timeline

            if invalid_timeline(dict(acc.meta, frames=acc.camera_rows), source):
                raise ValueError("scene timeline mismatch")
        return {
            **footer,
            "source_blend_sha256": identity["blend_sha256"],
            "scene_state_file_sha256": file_digest(Path(path)),
        }
    except (EOFError, TypeError, KeyError, IndexError, AttributeError, zlib.error) as exc:
        raise ValueError("invalid or truncated scene archive") from exc


def read_scene(path, source):
    """One implementation for formal preparation and verification, including legacy JSON."""
    from frame_review_scope import state_digest_invalid

    path = Path(path)
    with path.open("rb") as f:
        if f.read(len(MAGIC)) == MAGIC:
            return verify_archive(path, source=source)
    if path.stat().st_size > 64 * 1024**2:
        return read_legacy_stream(path, source)
    doc = json.loads(path.read_bytes())
    state = doc.get("state") if isinstance(doc, dict) else None
    if (
        not isinstance(state, dict)
        or doc.get("protocol") != PROTOCOL
        or state.get("protocol") != PROTOCOL
        or state_digest_invalid(state, doc, source)
    ):
        raise ValueError("scene-state signature, declared scope or measured timeline does not match source")
    return {"scene_signature": doc["scene_signature"], "scene_state_file_sha256": file_digest(path)}


def _legacy_rows(f, buffer):
    """Decode the large canonical ASCII array one object at a time."""
    decoder = json.JSONDecoder()
    count = 0
    while True:
        if not buffer:
            buffer = f.read(1024**2)
        if buffer.startswith(b"]"):
            tail = buffer + f.read(MAX_ROW + 1)
            if len(tail) > MAX_ROW:
                raise ValueError("oversized legacy trailer")
            yield None, tail
            return
        if count:
            if not buffer.startswith(b","):
                raise ValueError("bad frame separator")
            buffer = buffer[1:]
        while True:
            try:
                row, end = decoder.raw_decode(buffer.decode("ascii"))
                break
            except json.JSONDecodeError:
                more = f.read(max(1024**2, len(buffer)))
                if not more or len(buffer) + len(more) > MAX_ROW:
                    raise ValueError("truncated or oversized legacy frame")
                buffer += more
        if not isinstance(row, dict) or canonical_bytes(row) != buffer[:end]:
            raise ValueError("invalid canonical frame")
        yield row, buffer[:end]
        buffer = buffer[end:]
        count += 1


def read_legacy_stream(path, source):
    """For large outputs produced by the canonical scene_state.py 1.0 writer."""
    from frame_review_scope import invalid_timeline

    marker = b'"frames":['
    with path.open("rb") as f:
        head = b""
        while marker not in head:
            more = f.read(1024**2)
            if not more or len(head) > MAX_ROW:
                raise ValueError("missing canonical frame array")
            head += more
        head, buffer = head.split(marker, 1)
        head += marker
        state_head = head.partition(b'"state":')[2]
        h = sha256(state_head)
        rows = []
        for row, raw in _legacy_rows(f, buffer):
            if row is None:
                tail = raw
                break
            if rows:
                h.update(b",")
            h.update(raw)
            rows.append({"frame": row.get("frame"), "camera": bool(row.get("camera"))})
    doc = json.loads(head + tail)
    state = doc["state"]
    if canonical_bytes(doc) + b"\n" != head + tail or state["frames"] != []:
        raise ValueError("invalid legacy envelope")
    h.update(tail[:-2])
    if (
        doc["protocol"] != PROTOCOL
        or state["protocol"] != PROTOCOL
        or doc["scene_signature"] != h.hexdigest()
        or invalid_timeline(dict(state, frames=rows), source)
    ):
        raise ValueError("legacy signature or timeline mismatch")
    return {"scene_signature": doc["scene_signature"], "scene_state_file_sha256": file_digest(path)}
