"""Loopback REST fixture + real reader/CLIs. Synthetic vectors, no Docker, DB or model calls."""

import base64
import contextlib
from email.parser import BytesParser
from email.policy import default
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit
import uuid

import numpy as np

REPO = Path(__file__).resolve().parents[1]
TOOLS = REPO / "skill/bm-skills/tools"
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(REPO / "scripts/weknora"))
import service
import compare
from rtx3060.weknora_smoke import N, read
from frame_write.common import Fault, sha

K = "10000000-0000-4000-b000-000000000001"
SECRET = "offline-fixture-value-only"


def trace(did, label):
    node = dict(knowledge_id=did, status="done", attempt=1)
    m = dict(
        node,
        name="multimodal.image[0]",
        output={
            "vlm_model_id": "legacy_inline",
            "outcome": "done",
            "caption.result": "done",
            "ocr.result": "skipped_disabled",
            "caption.preview": label,
            "caption.chars": len(label),
            "image_vector": "indexed",
            "indexed": True,
            "config": {"default.ocr_enabled": False, "default.caption_enabled": True},
        },
    )
    post = {"enqueued_" + k: False for k in ["summary", "wiki", "question", "graph", "auto_tag"]}
    return dict(
        knowledge_id=did,
        parse_status="completed",
        attempt=1,
        current_attempt=1,
        latest_attempt=1,
        trace=dict(node, name="knowledge_processing", output=post, children=[m]),
    )


class Fixture(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def reply(self, data, status=200, **more):
        raw = data if isinstance(data, bytes) else json.dumps(dict(success=True, data=data, **more)).encode()
        self.send_response(status)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        assert self.headers["X-API-Key"] == SECRET and not self.headers.get("Authorization")
        u = urlsplit(self.path)
        route = u.path.removeprefix("/api/v1/")
        s = self.server
        if route == "knowledge-bases":
            return self.reply([s.kb] if s.kb else [])
        if route == "knowledge-bases/" + K:
            return self.reply(s.kb)
        if route == f"knowledge-bases/{K}/knowledge":
            start = (int(parse_qs(u.query)["page"][0]) - 1) * 100
            return self.reply(list(s.docs.values())[start : start + 100], total=len(s.docs))
        if route.startswith("knowledge/"):
            did = route.split("/")[1]
            if route.endswith("/download"):
                return self.reply(s.files[did])
            if route.endswith("/spans"):
                return self.reply(trace(did, s.docs[did]["metadata"]["ref_label"]))
            return self.reply(s.docs[did])
        self.reply({}, 404)

    def do_POST(self):
        assert self.headers["X-API-Key"] == SECRET and not self.headers.get("Authorization")
        raw = self.rfile.read(int(self.headers["Content-Length"]))
        route = self.path.removeprefix("/api/v1/")
        s = self.server
        if route == "knowledge-bases":
            assert not s.kb
            s.kb = dict(json.loads(raw), id=K, tenant_id=8)
            return self.reply(s.kb, 201)
        if route == f"knowledge-bases/{K}/knowledge/file":
            msg = BytesParser(policy=default).parsebytes(
                b"Content-Type: " + self.headers["Content-Type"].encode() + b"\r\n\r\n" + raw
            )
            parts = {
                p.get_param("name", header="content-disposition"): p.get_payload(decode=True)
                for p in msg.iter_parts()
            }
            meta = json.loads(parts["metadata"])
            assert sha(parts["file"]) == meta["sha256"] and parts["enable_multimodel"] == b"true"
            assert parts["fileName"].decode() == meta["shot"] + "/" + meta["source_file"]
            assert int(meta["frame"]) == len(s.docs)
            did = str(uuid.uuid4())
            s.files[did] = parts["file"]
            s.chunks[did] = str(uuid.uuid4())
            s.docs[did] = dict(
                id=did,
                knowledge_base_id=K,
                tenant_id=8,
                embedding_model_id=s.kb["embedding_model_id"],
                metadata=dict(meta, process_overrides=json.loads(parts["process_config"])),
                parse_status="completed",
                channel=parts["channel"].decode(),
                custom_metadata={"keep": "ok"},
            )
            return self.reply(s.docs[did], 201)
        obj = json.loads(raw)
        if route == "knowledge-search":
            assert obj["match_count"] == 200 and obj["knowledge_base_id"] == K
            if "query_image" in obj:
                assert base64.b64decode(obj["query_image"].split(",")[1]) == list(s.files.values())[1]
            else:
                assert obj["query"] == "gray square"
            return self.reply(
                [dict(chunk_type="text")]
                + [
                    dict(chunk_type="image_vector", knowledge_id=i, score=0.7, knowledge_base_id=K)
                    for i in list(s.docs)[:15]
                ]
            )
        assert self.command == "PUT" and route.startswith("knowledge/")
        assert obj["custom_metadata"]["keep"] == "ok"
        s.docs[route.split("/")[1]].update(obj)
        self.reply({})

    do_PUT = do_POST


@contextlib.contextmanager
def serve(handler):
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        server.url = f"http://127.0.0.1:{server.server_port}"
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield server
        finally:
            server.shutdown()
            thread.join()


class OfflineFlow(unittest.TestCase):
    def setUp(self):
        ctx = contextlib.ExitStack()
        self.addCleanup(ctx.close)
        self.root = Path(ctx.enter_context(tempfile.TemporaryDirectory()))
        s = self.s = ctx.enter_context(serve(Fixture))
        s.kb, s.files, s.docs, s.chunks, s.sizes = None, {}, {}, {}, set()
        s.vec = np.random.default_rng(8).normal(size=(N, 2048)).astype(np.float32)
        s.vec /= np.linalg.norm(s.vec, axis=1, keepdims=True)
        ctx.enter_context(patch.object(service, "APP", s.url + "/api/v1"))
        ctx.enter_context(
            patch.object(
                service,
                "dependencies",
                lambda kb: dict(ready=True, kb_name=kb["name"], label_url=service.LABEL),
            )
        )
        ctx.enter_context(patch.object(service, "sql", self.sql))
        ctx.enter_context(
            patch.object(service, "direct", lambda raw: s.vec[list(s.files.values()).index(raw)].tolist())
        )
        # Keep production transport and the same-origin rule, route compat via the same HTTP listener.
        orig = Fixture.do_GET

        def forward(h):
            if not h.path.startswith("/api/bm-skills/"):
                return orig(h)
            try:
                status, obj = service.dispatch(h.path, h.headers)
                h.reply(obj["data"], status)
            except Fault as e:
                h.reply({}, e.status)

        ctx.enter_context(patch.object(Fixture, "do_GET", forward))
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("BM_WEKNORA_")}
        self.env.update(
            BM_WEKNORA_MODE="api",
            BM_WEKNORA_BASE_URL=s.url,
            BM_WEKNORA_API_KEY=SECRET,
            BM_WEKNORA_LABEL_URL=service.LABEL,
            BM_WEKNORA_EMBED_MODEL_ID="test-model",
            WB_ENV="this-file-must-never-be-read",
            OPENBLAS_NUM_THREADS="1",
        )

    def sql(self, kb, did=None, page=1, size=100):
        s = self.s

        def row(key):
            d = s.docs[key]
            m = d["metadata"]
            i = int(m["frame"])
            return dict(
                m,
                kb=K,
                knowledge_id=key,
                frame=i,
                chunk_id=s.chunks[key],
                dimension=2048,
                tenant_id=8,
                model_id="test-model",
                is_keyframe=d["custom_metadata"].get("role") == "keyframe",
                embedding=json.dumps(s.vec[i].tolist()),
            )

        if did:
            return [row(did)]
        s.sizes.add(page)
        return [dict(snapshot="a" * 64, total=len(s.docs))] + [
            row(k) for k in list(s.docs)[(page - 1) * size : page * size]
        ]

    def cli(self, phase, ok=True):
        p = subprocess.run(
            [sys.executable, "-IB", str(TOOLS / "rtx3060/weknora_smoke.py"), phase, "--root", str(self.root)],
            env=self.env,
            capture_output=True,
            text=True,
            timeout=120,
        )
        self.assertNotIn(SECRET, p.stdout + p.stderr)
        self.assertEqual(p.returncode == 0, ok, p.stdout[-600:] + p.stderr[-900:])

    def test_full(self):
        self.cli("prepare")
        self.cli("check")
        self.assertIsNone(self.s.kb)
        self.cli("first")
        self.assertEqual(len(self.s.docs), 1)
        self.cli("full")
        self.assertEqual(len(self.s.docs), N)
        self.assertEqual(self.s.sizes, {1, 2, 3})
        handoff = read(self.root / "handoff.json")
        self.assertEqual(handoff["keyframes"], [0, N // 3 - 1, N // 3, 2 * N // 3 - 1, 2 * N // 3, N - 1])
        with (
            patch.object(compare.ing, "kb_id_by_name", return_value=K),
            patch.object(
                compare.ing,
                "db_rows",
                side_effect=[
                    [
                        (str(i), did, "", "", json.dumps(self.s.vec[i].tolist()))
                        for i, did in enumerate(self.s.docs)
                    ],
                    [(str(f), "x") for f in handoff["keyframes"]],
                ],
            ),
            patch.object(compare.ing.wbenv, "api_mode", return_value=False),
            patch.object(compare.ing.wbenv, "load_env", return_value=(
                {**compare.ing.wbenv.DEFAULT_ENV, "tenant_id": "synthetic-tenant",
                 "weknora_token_file": "synthetic-token", "embed_token_file": "synthetic-embedding-token",
                 "embed_model_id": "synthetic-model", "embed_model_name": "synthetic-model",
                 "embed_dim": 2048, "app_container": "synthetic-app", "db_container": "synthetic-db",
                 "db_name": "synthetic-db", "out_root": str(self.root / "host-output")},
                "synthetic fixture")),
        ):
            compare.ing.configure(str(self.root / "video.json"))
            compare.compare(handoff)
        for f in self.root.rglob("*.json*"):
            self.assertNotIn(SECRET, f.read_text())

    def test_refuse_cross_kb_and_missing_or_mixed_auth(self):
        from email.message import Message
        from frame_write.common import Fault

        headers = Message()
        for auth in (False, True):
            if auth:
                headers["Authorization"] = "Bearer fixture"
                headers["X-API-Key"] = SECRET
            with self.assertRaises(Fault) as caught:
                service.authorize(K, headers)
            self.assertEqual(caught.exception.status, 401)
        other = str(uuid.uuid4())
        doc = dict(id=other, knowledge_base_id=other, tenant_id=8)
        with (
            patch.object(service, "api_json", return_value={"data": doc}),
            patch.object(service, "sql") as sql,
        ):
            with self.assertRaises(Fault) as caught:
                service.receipt(dict(id=K, tenant_id=8), {}, other)
            self.assertEqual(caught.exception.status, 403)
            sql.assert_not_called()

    def test_cache_refuses_tampered_receipt_and_distinguishes_alias(self):
        self.cli("prepare")
        cfg = read(self.root / "video.json")
        cfg.update(total_frames=2, cuts=[])
        pkg = self.root / "package"
        manifest = pkg / "manifest.jsonl"
        with manifest.open() as stream:
            header, first, second = [json.loads(next(stream)) for _ in range(3)]
        header["decoded_frames"] = 2
        second.update(frame_sha256=first["frame_sha256"], file_bytes=first["file_bytes"])
        import shutil

        shutil.copyfile(pkg / first["frame_path"], pkg / second["frame_path"])
        manifest.write_text("".join(json.dumps(r) + "\n" for r in (header, first, second)))
        for i in range(2, N):
            (pkg / "frames/all-frames" / f"f{i:06d}.jpg").unlink()
        from wb_kb_ingest_api import VideoAPI
        import wb_env

        with patch.dict(os.environ, self.env, clear=True):
            env = wb_env.api_env(cfg["video_name"])
            env["out_root"] = str(self.root / "out")
            video = VideoAPI(env, wb_env.check_video(cfg))
            video.ingest()
            self.assertEqual(len(self.s.docs), 1)
            _, V, info = video.export()
            self.assertEqual(video.aliases, {1: 0})
            np.testing.assert_array_equal(V[0], V[1])
            receipt = next((video.out / "receipts").glob("*.json"))
            data = read(receipt)
            data["cosine"] = 0.95
            receipt.write_text(json.dumps(data))
            with self.assertRaisesRegex(Fault, "strict_receipt_failed"):
                video.export()

    def test_first_failure_stops_and_resume_does_not_resubmit(self):
        self.cli("prepare")
        with patch.object(service, "direct", lambda raw: self.s.vec[1].tolist()):
            self.cli("first", False)
            self.cli("full", False)
        self.assertEqual(len(self.s.docs), 1)
        self.cli("first")
        self.assertEqual(len(self.s.docs), 1)


if __name__ == "__main__":
    unittest.main()
