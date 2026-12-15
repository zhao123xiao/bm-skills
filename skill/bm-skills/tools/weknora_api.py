"""WeKnora REST and same-origin bm-skills readback. Standard library only."""

import base64
import hashlib
import http.client
import json
import mimetypes
import os
from pathlib import Path
import threading
import urllib.error
import urllib.parse
import urllib.request
import uuid

from frame_write import caption_gate
from frame_write.common import Fault, ident, require, SHA
from wb_env import ConfigError


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise Fault("redirect_refused")


OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())


def file_bytes(path, maximum):
    path = Path(path)
    require(path.is_file() and 0 < path.stat().st_size <= maximum, "file_size_or_path")
    with path.open("rb") as f:
        data = f.read(maximum + 1)
    require(0 < len(data) <= maximum, "file_size_or_path")
    return data


def multipart(raw, name, fields):
    require(name and not any(ch in name for ch in '\r\n"\\/'), "invalid_filename")
    boundary = "wb-" + uuid.uuid4().hex
    mime = mimetypes.guess_type(name)[0] or "application/octet-stream"
    data = [
        (
            f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{name}"\r\n'
            f"Content-Type: {mime}\r\n\r\n"
        ).encode(),
        raw,
        b"\r\n",
    ]
    for key, value in fields.items():
        if value is not None:
            text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, allow_nan=False)
            data.append(
                f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{text}\r\n'.encode()
            )
    data.append(f"--{boundary}--\r\n".encode())
    return b"".join(data), "multipart/form-data; boundary=" + boundary


def unpack_page(obj):
    data = obj.get("data")
    total = obj.get("total")
    if isinstance(data, dict):
        total = data.get("total", total)
        data = data.get("data", data.get("list"))
    require(isinstance(data, list) and all(isinstance(row, dict) for row in data), "invalid_inventory")
    require(total is None or type(total) is int and total >= 0, "invalid_total")
    return data, total


class Client:
    def __init__(self, env):
        self.env = env
        self._key = os.environ["BM_WEKNORA_API_KEY"]
        self._limit = threading.BoundedSemaphore(env["concurrency"])

    def request(self, route, method="GET", body=None, *, compat=False, binary=False, upload=False):
        url = (self.env["compat"] if compat else self.env["weknora_base"] + "/api/v1") + route
        headers = {"X-API-Key": self._key, "Accept": "*/*" if binary else "application/json"}
        if upload:
            body, headers["Content-Type"] = body
        elif body is not None:
            body = json.dumps(body, ensure_ascii=False, allow_nan=False).encode()
            headers["Content-Type"] = "application/json"
        timeout = self.env["upload_timeout" if upload else "timeout"]
        if compat and "/receipt/" in route:
            timeout = max(timeout, 135)
        maximum = 16 * 1024**2
        try:
            req = urllib.request.Request(url, body, headers, method=method)
            with self._limit, OPENER.open(req, timeout=timeout) as resp:
                require(resp.geturl() == url, "origin_changed")
                raw = resp.read(maximum + 1)
                require(len(raw) <= maximum, "response_too_large")
                if binary:
                    return raw
                obj = json.loads(raw or b"{}")
                require(isinstance(obj, dict) and obj.get("success") is not False, "api_rejected")
                require(self._key not in json.dumps(obj, ensure_ascii=False), "credential_echo_refused")
                return obj
        except urllib.error.HTTPError as exc:
            status = exc.code
            reason = "http_" + str(status)
            if compat:
                try:
                    code = json.loads(exc.read(1024)).get("error")
                    if code in (
                        "wrong_caption_document",
                        "caption_document_binding_mismatch",
                        "wrong_stored_caption_route",
                        "missing_completed_caption_attempt",
                        "earlier_caption_attempt_requires_manual_audit",
                        "unexpected_or_unknown_enrichment",
                        "unbound_caption_trace",
                        "invalid_trace_children",
                        "missing_or_ambiguous_image_trace",
                        "caption_trace_not_exact_local_label",
                        "bad_frame_identity",
                        "stored_identity_mismatch",
                        "original_readback_failed",
                        "vector_cosine_mismatch",
                        "wrong_persisted_scope",
                        "bad_stored_vector",
                        "duplicate_persisted_vectors",
                        "readback_unavailable",
                        "dependencies_unready",
                        "image_model_or_prompt_mismatch",
                        "document_scope_mismatch",
                        "api_key_required",
                    ):
                        reason += "_" + code
                except (ValueError, OSError, AttributeError):
                    pass
            exc.close()
            raise Fault(reason, status) from None
        except (OSError, http.client.HTTPException, ValueError):
            raise Fault("network_tls_or_invalid_response", 502) from None

    def _all(self, path):
        seen = set()
        expected = None
        for page in range(1, 10001):
            rows, total = unpack_page(self.request(f"{path}?page={page}&page_size=100"))
            if page == 1:
                expected = total
            require(expected == total, "inventory_changed")
            for row in rows:
                i = ident(row.get("id"))
                require(i not in seen, "inventory_changed_or_duplicate")
                seen.add(i)
                yield row
            # The KB collection on 0.9 returns one unpaginated list without total.
            if total is None:
                require(path == "/knowledge-bases", "missing_document_total")
                return
            if len(seen) == total:
                return
            require(rows and len(seen) < total, "inventory_changed")
        raise Fault("inventory_over_limit")

    def list_kbs(self):
        return list(self._all("/knowledge-bases"))

    def find_kb_by_name(self, name):
        found = [kb for kb in self.list_kbs() if kb.get("name") == name]
        require(len(found) <= 1, "ambiguous_kb_name", 409)
        return found[0]["id"] if found else None

    def get_kb(self, kb, name=None):
        d = self.request("/knowledge-bases/" + ident(kb))["data"]
        require(
            d.get("id") == kb
            and type(d.get("tenant_id")) is int
            and (not name or d.get("name") == name)
            and (not self.env["kb_id"] or kb == self.env["kb_id"])
            and (not self.env["kb_name"] or d.get("name") == self.env["kb_name"])
            and self.env["tenant_id"] in (None, d["tenant_id"]),
            "kb_or_tenant_mismatch",
            403,
        )
        return d

    def create_kb(self, name):
        e = self.env
        if not e["embed_model_id"]:
            raise ConfigError("missing BM_WEKNORA_EMBED_MODEL_ID")
        body = dict(
            name=name,
            type="document",
            embedding_model_id=e["embed_model_id"],
            chunking_config=dict(chunk_size=1000, chunk_overlap=100),
            image_processing_config=dict(
                image_pipeline="default",
                image_vector_enabled=True,
                image_pipeline_params={"default.ocr_enabled": False, "default.caption_enabled": True},
            ),
            indexing_strategy=dict(
                vector_enabled=True, keyword_enabled=True, wiki_enabled=False, graph_enabled=False
            ),
            wiki_config={"auto_generate": False},
            extract_config={"enabled": False},
            auto_tag_config={"enabled": False},
            question_generation_config={"enabled": False},
        )
        if e["vlm_id"]:
            body["vlm_config"] = dict(enabled=True, model_id=e["vlm_id"])
            body["image_processing_config"]["model_id"] = e["vlm_id"]
        return ident(self.request("/knowledge-bases", "POST", body)["data"]["id"])

    def resolve(self, name, *, create=False, allow_missing=False):
        e = self.env
        require(not e["kb_name"] or e["kb_name"] == name, "video_kb_name_mismatch")
        kb = e["kb_id"] or self.find_kb_by_name(name)
        if not kb and create and e["auto_create"]:
            kb = self.create_kb(name)
            require(self.find_kb_by_name(name) == kb, "new_kb_not_uniquely_visible", 403)
        if not kb and allow_missing:
            return None
        require(kb, "kb_not_found", 404)
        d = self.get_kb(kb, name)
        model = e["embed_model_id"] or d.get("embedding_model_id")
        caption_gate.check_kb(d, kb, name, d["tenant_id"], model)
        require(
            d["indexing_strategy"].get("graph_enabled", False) is False
            and not (d.get("extract_config") or {}).get("enabled"),
            "graph_enabled",
            409,
        )
        return d

    def list_knowledge(self, kb):
        for d in self._all("/knowledge-bases/" + ident(kb) + "/knowledge"):
            require(d.get("knowledge_base_id") == kb, "inventory_scope_mismatch")
            yield d

    def get_knowledge(self, kb, did):
        d = self.request("/knowledge/" + ident(did))["data"]
        require(d.get("id") == did and d.get("knowledge_base_id") == kb, "document_scope_mismatch", 403)
        return d

    def get_spans(self, kb, did):
        self.get_knowledge(kb, did)
        return self.request("/knowledge/" + ident(did) + "/spans")["data"]

    def upload_file(
        self, kb, raw, name, *, metadata=None, process_config=None, file_name=None, title=None, channel=None
    ):
        require(0 < len(raw) <= self.env["max_bytes"], "upload_size_limit")
        fields = dict(
            metadata=metadata,
            process_config=process_config,
            fileName=file_name or name,
            title=title,
            channel=channel or self.env["channel"],
            enable_multimodel="true" if process_config else None,
        )
        obj = self.request(
            "/knowledge-bases/" + ident(kb) + "/knowledge/file",
            "POST",
            multipart(raw, name, fields),
            upload=True,
        )
        d = obj["data"]
        require(d.get("knowledge_base_id") == kb, "upload_scope_mismatch", 409)
        return ident(d.get("id"))

    def update_custom_metadata(self, kb, did, values):
        d = self.get_knowledge(kb, did)
        merged = {**(d.get("custom_metadata") or {}), **values}
        self.request("/knowledge/" + ident(did), "PUT", {"custom_metadata": merged})
        actual = self.get_knowledge(kb, did).get("custom_metadata") or {}
        require(all(actual.get(k) == v for k, v in merged.items()), "metadata_readback_mismatch", 409)

    def delete_knowledge(self, kb, did):
        self.get_knowledge(kb, did)
        self.request("/knowledge/" + ident(did), "DELETE")

    def _search(self, kb, limit, **query):
        require(1 <= limit <= 200, "match_count_out_of_range")
        obj = self.request(
            "/knowledge-search", "POST", dict(knowledge_base_id=ident(kb), match_count=limit, **query)
        )
        hits = obj.get("data")
        require(
            isinstance(hits, list)
            and all(isinstance(h, dict) and h.get("knowledge_base_id", kb) == kb for h in hits),
            "bad_search_scope",
        )
        return hits

    def search_text(self, kb, text, limit=10):
        return self._search(kb, limit, query=text)

    def search_image(self, kb, image, query="", limit=10):
        raw = image if isinstance(image, bytes) else file_bytes(image, self.env["max_bytes"])
        require(0 < len(raw) <= self.env["max_bytes"], "image_size_limit")
        mime = (
            "jpeg"
            if raw.startswith(b"\xff\xd8\xff")
            else "png"
            if raw.startswith(b"\x89PNG\r\n\x1a\n")
            else ""
        )
        require(mime, "expected_jpeg_or_png")
        image_data = f"data:image/{mime};base64," + base64.b64encode(raw).decode()
        return self._search(kb, limit, query_image=image_data, **({"query": query} if query else {}))

    def compat(self, kb, resource):
        data = self.request("/kb/" + ident(kb["id"]) + "/" + resource, compat=True)["data"]
        require(
            data.get("kb_id") == kb["id"]
            and data.get("tenant_id") == kb["tenant_id"]
            and data.get("embedding_model_id") == kb["embedding_model_id"]
            and data.get("dimension") == self.env["embed_dim"]
            and data.get("model") == self.env["embed_model_name"]
            and data.get("image_prompt") == self.env["image_prompt"],
            "compat_identity_mismatch",
            409,
        )
        return data

    def preflight(self, kb):
        data = self.compat(kb, "preflight")
        require(
            data.get("ready") is True
            and data.get("kb_name") == kb["name"]
            and data.get("label_url") == self.env["label_url"],
            "label_or_preflight_mismatch",
            409,
        )
        return data

    def vectors(self, kb, size=100):
        version = total = None
        seen = set()
        for page in range(1, 10001):
            d = self.compat(kb, f"image-vectors?page={page}&page_size={size}")
            if page == 1:
                total, version = d.get("total"), d.get("snapshot")
                require(
                    type(total) is int and total >= 0 and isinstance(version, str) and SHA.fullmatch(version),
                    "bad_snapshot",
                )
            rows = d["vectors"]
            require(
                d["total"] == total
                and d["page"] == page
                and d["page_size"] == size
                and d["snapshot"] == version
                and d["vector_encoding"] == "float32le-base64"
                and len(rows) == min(total - (page - 1) * size, size),
                "incomplete_or_changed_export",
            )
            for row in rows:
                f = row["frame"]
                require(
                    type(f) is int and f >= 0 and f not in seen and type(row["is_keyframe"]) is bool,
                    "duplicate_or_invalid_frame",
                )
                seen.add(f)
                ident(row["knowledge_id"])
                ident(row["chunk_id"])
                raw = base64.b64decode(row.pop("embedding"), validate=True)
                require(
                    len(raw) == 4 * self.env["embed_dim"]
                    and hashlib.sha256(raw).hexdigest() == row["embedding_f32le_sha256"],
                    "bad_vector_bytes",
                )
                yield row, raw
            if len(seen) == total:
                return
        raise Fault("export_over_limit")
