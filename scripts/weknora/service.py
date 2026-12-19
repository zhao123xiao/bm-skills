"""GET-only, tenant-bound readback for manifest-bound bm-skills original JPEGs."""

import base64
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import threading
from urllib.parse import urlsplit, parse_qs

from frame_write import caption_gate
from frame_write.common import (
    DIMS,
    MODEL,
    PROMPT,
    MAX_FRAME,
    SHA,
    Fault,
    api_json,
    http,
    cosine,
    ident,
    require,
    sha,
    valid_vector,
)

APP = os.environ.get("APP_URL", "http://weknora-app:8080") + "/api/v1"
EMBED = os.environ.get("EMBED_URL", "http://host.docker.internal:3299")
LABEL = os.environ.get("LABEL_URL", "http://host.docker.internal:3318/v1")
LIMIT = threading.BoundedSemaphore(3)
META = (
    "video",
    "frame",
    "total_frames",
    "source_file",
    "pts",
    "time_base",
    "shot",
    "role",
    "pipeline",
    "sha256",
    "source_sha256",
    "ref_label",
    "label_model",
)
SCOPE = "FROM bm_skills_v1.frames WHERE tenant_id=:'tenant'::bigint AND kb=:'kb' AND model_id=:'model'"
PAGE = f"""BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;
SELECT json_build_object('total',count(*),'snapshot',encode(sha256(convert_to(coalesce(string_agg(
 concat_ws(':',frame,knowledge_id,chunk_id,revision),',' ORDER BY frame,knowledge_id,chunk_id),''),'UTF8')),'hex')) {SCOPE};
SELECT row_to_json(f) FROM (SELECT * {SCOPE} ORDER BY frame,knowledge_id,chunk_id LIMIT :'size' OFFSET :'offset') f;
COMMIT;"""
ONE = f"SELECT row_to_json(f) FROM (SELECT * {SCOPE} AND knowledge_id=:'did' LIMIT 2) f;"


def sql(kb, did=None, page=1, size=1):
    args = ["psql", "-X", "-w", "-qAt", "-v", "ON_ERROR_STOP=1"]
    values = dict(
        kb=ident(kb["id"]),
        tenant=kb["tenant_id"],
        model=kb["embedding_model_id"],
        size=size,
        offset=(page - 1) * size,
        did=ident(did) if did else "",
    )
    for k, v in values.items():
        args.extend(["-v", f"{k}={v}"])
    check = "SELECT count(*)=1 FROM bm_skills_v1.image_models WHERE tenant_id=:'tenant'::bigint AND kb=:'kb' AND model_id=:'model';\n"
    result = subprocess.run(
        args, input=check+(ONE if did else PAGE), encoding="utf-8", capture_output=True, timeout=25, check=False
    )
    require(result.returncode == 0 and len(result.stdout) < 8 * 1024**2, "readback_unavailable", 503)
    ok, *lines = result.stdout.splitlines()
    require(ok == 't', 'image_model_or_prompt_mismatch',409)
    return [json.loads(line) for line in lines if line]


def public_vector(row, kb):
    require(
        row["kb"] == kb["id"]
        and row["tenant_id"] == kb["tenant_id"]
        and row["model_id"] == kb["embedding_model_id"]
        and row["dimension"] == DIMS,
        "wrong_persisted_scope",
        409,
    )
    vec = json.loads(row["embedding"])
    require(valid_vector(vec), "bad_stored_vector", 409)
    raw = struct.pack("<2048f", *vec)
    record = {
        k: row[k]
        for k in (
            "frame",
            "knowledge_id",
            "chunk_id",
            "sha256",
            "source_sha256",
            "ref_label",
            "shot",
            "pts",
            "time_base",
            "label_model",
            "is_keyframe",
        )
    }
    record["embedding_f32le_sha256"] = sha(raw)
    return record, raw, vec


def dependencies(kb):
    m = api_json(EMBED + "/health")
    s = api_json(LABEL.removesuffix("/v1") + "/health")
    require(
        m.get("ok") is True
        and m.get("device") == "GPU"
        and m.get("model") == MODEL
        and s.get("ok") is True
        and s.get("marker_policy") == "reject_invalid",
        "dependencies_unready",
        503,
    )
    sql(kb, size=1)
    return dict(ready=True, kb_name=kb["name"], label_url=LABEL, write_test=False)


def direct(raw):
    key = Path("/run/model-token").read_text(encoding="utf-8-sig").strip()
    data = "data:image/jpeg;base64," + base64.b64encode(raw).decode()
    message = dict(
        role="user", content=[dict(type="image_url", image_url={"url": data}), dict(type="text", text=PROMPT)]
    )
    obj = api_json(
        EMBED + "/v1/embeddings",
        {"Content-Type": "application/json", "Authorization": "Bearer " + key},
        json.dumps(dict(model=MODEL, messages=[message])).encode(),
        timeout=85,
    )
    return obj["data"][0]["embedding"]


def receipt(kb, headers, did):
    url = APP + "/knowledge/" + ident(did)
    doc = api_json(url, headers)["data"]
    require(
        doc.get("id") == did
        and doc.get("tenant_id") == kb["tenant_id"]
        and doc.get("knowledge_base_id") == kb["id"],
        "document_scope_mismatch",
        403,
    )
    require(doc.get("parse_status") not in ("failed", "deleting"), "parse_failed", 409)
    pending = (202, dict(knowledge_id=did, phase="pending", ok=False))
    if doc.get("parse_status") != "completed":
        return pending
    m = {k: doc["metadata"][k] for k in META}
    require(
        m["pipeline"] == "bm-skills-api-v1"
        and m["video"] == kb["name"]
        and m["role"] == "all-frame"
        and SHA.fullmatch(m["sha256"])
        and SHA.fullmatch(m["source_sha256"])
        and re.fullmatch(r"[A-Za-z0-9_.-]{1,120}", m["label_model"])
        and 0 <= int(m["frame"]) < int(m["total_frames"])
        and m["source_file"] == f"f{int(m['frame']):06d}.jpg"
        and m["ref_label"].endswith(str(m["frame"]).zfill(max(2, len(str(int(m["total_frames"]) - 1))))),
        "bad_frame_identity",
        409,
    )
    caption_gate.check_document(
        doc,
        kb["id"],
        kb["tenant_id"],
        did,
        m["ref_label"],
        kb["embedding_model_id"],
        doc["channel"],
        m,
        model=m["label_model"],
        endpoint=LABEL,
    )
    spans = api_json(url + "/spans", headers)["data"]
    if (spans.get("trace") or {}).get("status") == "running":
        return pending
    att = caption_gate.trace_attestation(spans, m["ref_label"], did, model=m["label_model"])
    rows = sql(kb, did)
    if not rows:
        return pending
    require(len(rows) == 1, "duplicate_persisted_vectors", 409)
    item, _, vec = public_vector(rows[0], kb)
    require(
        item["knowledge_id"] == did
        and all(
            str(item[k]) == m[k]
            for k in (
                "frame",
                "sha256",
                "ref_label",
                "label_model",
                "source_sha256",
                "shot",
                "time_base",
                "pts",
            )
        ),
        "stored_identity_mismatch",
        409,
    )
    status, raw = http(url + "/download", headers, limit=MAX_FRAME, timeout=30)
    require(
        status == 200 and raw.startswith(b"\xff\xd8\xff") and sha(raw) == m["sha256"],
        "original_readback_failed",
        403 if status in (401, 403) else 409,
    )
    score = cosine(vec, direct(raw))
    require(score >= 0.9999, "vector_cosine_mismatch", 409)
    return 200, dict(
        ok=True,
        metadata=m,
        channel=doc["channel"],
        knowledge_id=did,
        parse_status="completed",
        original_sha256=sha(raw),
        chunk_id=item["chunk_id"],
        chunk_type="image_vector",
        cosine=score,
        embedding_f32le_sha256=item["embedding_f32le_sha256"],
        caption_attestation=att,
    )


def authorize(kid, headers):
    keys = headers.get_all("X-API-Key") or []
    require(
        len(keys) == 1 and not headers.get_all("Authorization") and re.fullmatch(r"[!-~]{1,8192}", keys[0]),
        "api_key_required",
        401,
    )
    h = {"X-API-Key": keys[0]}
    kb = api_json(APP + "/knowledge-bases/" + ident(kid), h)["data"]
    require(kb.get("id") == kid and type(kb.get("tenant_id")) is int, "kb_scope_mismatch", 403)
    caption_gate.check_kb(kb, kid, kb["name"], kb["tenant_id"], kb["embedding_model_id"])
    return kb, h


def dispatch(path, headers):
    u = urlsplit(path)
    match = re.fullmatch(
        r"/api/bm-skills/v1/kb/([a-f0-9-]{36})/(preflight|image-vectors|receipt/([a-f0-9-]{36}))", u.path
    )
    require(match and not (u.scheme or u.netloc or u.fragment), "unknown_route", 404)
    kid, route, did = match.groups()
    kb, h = authorize(kid, headers)
    status = 200
    if route == "image-vectors":
        q = parse_qs(u.query, strict_parsing=True, max_num_fields=2)
        require(
            set(q) <= {"page", "page_size"}
            and all(len(v) == 1 and re.fullmatch("[1-9][0-9]{0,5}", v[0]) for v in q.values()),
            "bad_page",
        )
        page, size = int(q.get("page", [1])[0]), int(q.get("page_size", [100])[0])
        require(size <= 100 and page <= 10000, "page_too_large")
        head, *rows = sql(kb, page=page, size=size)
        data = dict(head, page=page, page_size=size, vector_encoding="float32le-base64", vectors=[])
        for row in rows:
            item, raw, _ = public_vector(row, kb)
            data["vectors"].append(dict(item, embedding=base64.b64encode(raw).decode()))
    else:
        require(not u.query, "unexpected_query")
        if did:
            status, data = receipt(kb, h, did)
        else:
            data = dependencies(kb)
    data.update(
        kb_id=kid,
        tenant_id=kb["tenant_id"],
        embedding_model_id=kb["embedding_model_id"],
        dimension=DIMS,
        model=MODEL,
        image_prompt=PROMPT,
    )
    return status, dict(success=True, data=data)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if not LIMIT.acquire(blocking=False):
            return self.reply(429, {"error": "busy"})
        try:
            self.reply(*dispatch(self.path, self.headers))
        except Fault as exc:
            self.reply(exc.status, {"error": exc.code})
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception:
            self.reply(503, {"error": "readback_unavailable"})
        finally:
            LIMIT.release()

    def reply(self, status, obj):
        raw = json.dumps(obj, ensure_ascii=False, allow_nan=False).encode()
        require(len(raw) <= 3 * 1024**2, "response_too_large", 502)
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "private, no-store")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8074), Handler).serve_forever()
