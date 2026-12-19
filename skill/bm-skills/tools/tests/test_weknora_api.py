"""No network, model, host credentials or third-party packages required."""

import base64
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch, Mock
import urllib.error

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from frame_write.common import Fault
import wb_env
from weknora_api import Client, OPENER, NoRedirect
from wb_kb_ingest_api import VideoAPI

K = "207f81b4-db75-4796-ad05-a05b5f2e611f"
D = "6f72ae48-e240-4ae9-ac1a-f3364bede148"
TEST_KEY = "fixture-not-a-live-key"
ENV = dict(BM_WEKNORA_API_KEY=TEST_KEY, BM_WEKNORA_BASE_URL="https://example.invalid", BM_WEKNORA_MODE="api")


class API(unittest.TestCase):
    def setUp(self):
        system = {k: v for k, v in os.environ.items() if not k.startswith("BM_WEKNORA_")}
        env = patch.dict(os.environ, {**system, **ENV}, clear=True)
        env.start()
        self.addCleanup(env.stop)
        self.env = wb_env.api_env("海边")
        self.c = Client(self.env)

    def test_mode_and_no_host_fallback(self):
        os.environ["WB_ENV"] = "missing.json"
        with patch.object(wb_env, "_read_json", side_effect=AssertionError):
            public, _ = wb_env.load_env("ignored.json")
        self.assertNotIn(TEST_KEY, str(public))
        self.assertFalse(public.keys() & {"embed_url", "weknora_token_file", "db_container"})
        del os.environ["BM_WEKNORA_API_KEY"]
        with self.assertRaisesRegex(wb_env.ConfigError, "BM_WEKNORA_API_KEY"):
            wb_env.load_env()
        with patch.dict(os.environ, {}, clear=True):
            self.assertFalse(wb_env.api_mode())

    def test_validate_config(self):
        for k, v in [
            ("BASE_URL", "http://example.test"),
            ("BASE_URL", "https://a@host.test"),
            ("VECTOR_BASE_URL", "https://other.invalid"),
            ("BASE_URL", "https://localhost/#fragment"),
            ("CONCURRENCY", "3"),
            ("CONCURRENCY", "0"),
            ("HTTP_TIMEOUT_S", "NaN"),
            ("POLL_TIMEOUT_S", "-1"),
            ("KB_AUTO_CREATE", "yes"),
            ("EXPECTED_EMBED_DIM", "1024"),
            ("EXPECTED_IMAGE_PROMPT", "wrong"),
        ]:
            with (
                self.subTest(k=k),
                patch.dict(os.environ, {"BM_WEKNORA_" + k: v}),
                self.assertRaises(wb_env.ConfigError),
            ):
                wb_env.api_env()
        with patch.dict(os.environ, {"BM_WEKNORA_BASE_URL": "http://127.0.0.1:5000"}):
            self.assertEqual(wb_env.api_env()["concurrency"], 1)

    def test_model_identity(self):
        self.assertEqual(
            wb_env.label_model("A 世界-1"),
            "whitebox-label-stub-a-1-" + hashlib.sha256("A 世界-1".encode()).hexdigest()[:8],
        )
        self.assertNotEqual(wb_env.label_model("甲"), wb_env.label_model("乙"))
        self.assertEqual(wb_env.label_model("甲", override="manual"), "manual")

    def test_request_scope(self):
        raw = io.BytesIO(b'{"data":[]}')
        raw.geturl = lambda: "https://example.invalid/api/v1/knowledge-search"
        with patch.object(OPENER, "open", return_value=raw) as send:
            self.c.search_image(K, b"\xff\xd8\xfftest", "optional", 200)
            req = send.call_args.args[0]
            headers = {k.lower(): v for k, v in req.header_items()}
            self.assertEqual(headers["x-api-key"], TEST_KEY)
            self.assertNotIn("authorization", headers)
            payload = json.loads(req.data)
            self.assertEqual(payload["match_count"], 200)
            self.assertEqual(payload["knowledge_base_id"], K)
            self.assertEqual(payload["query"], "optional")
            self.assertTrue(payload["query_image"].startswith("data:image/jpeg;base64,"))
        with self.assertRaises(Fault):
            NoRedirect().redirect_request(None)

    def test_denial_has_no_secret_and_no_retry(self):
        for code in (401, 403, 429, 502):
            err = urllib.error.HTTPError(
                "https://example.invalid", code, TEST_KEY, {}, io.BytesIO(TEST_KEY.encode())
            )
            with patch.object(OPENER, "open", side_effect=err) as send, self.assertRaises(Fault) as caught:
                self.c.list_kbs()
            self.assertEqual(caught.exception.status, code)
            self.assertNotIn(TEST_KEY, str(caught.exception))
            send.assert_called_once()

    def test_no_implicit_selection_or_scope_drift(self):
        with (
            patch.object(self.c, "list_kbs", return_value=[dict(id=K, name="a"), dict(id=D, name="a")]),
            self.assertRaises(Fault),
        ):
            self.c.resolve("a", create=True)
        with (
            patch.object(self.c, "request", return_value=dict(data=dict(id=D, knowledge_base_id=D))),
            self.assertRaises(Fault),
        ):
            self.c.update_custom_metadata(K, D, dict(role="keyframe"))
        with (
            patch.object(self.c, "find_kb_by_name", return_value=None),
            self.assertRaises(wb_env.ConfigError),
        ):
            self.c.resolve("a", create=True)

    def test_creation_policy_and_permission_denial(self):
        self.env["embed_model_id"] = "scoped-id"
        with (
            patch.object(self.c, "request", side_effect=Fault("http_403", 403)) as request,
            self.assertRaisesRegex(Fault, "http_403"),
        ):
            self.c.create_kb("film")
        body = request.call_args.args[2]
        self.assertTrue(body["image_processing_config"]["image_vector_enabled"])
        self.assertNotIn("vlm_config", body)
        self.assertFalse(body["indexing_strategy"]["wiki_enabled"])
        self.assertFalse(body["auto_tag_config"]["enabled"])

    def test_vector_lifecycle(self):
        raw = b"\x00\x00\x80?" * 2048
        row = dict(
            frame=0,
            knowledge_id=D,
            chunk_id=K,
            embedding_f32le_sha256=hashlib.sha256(raw).hexdigest(),
            embedding=base64.b64encode(raw).decode(),
            is_keyframe=False,
        )
        page = dict(total=2, page=1, page_size=1, snapshot="a" * 64, vector_encoding="float32le-base64")
        for delta in [
            dict(snapshot="b" * 64),
            dict(total=3),
            dict(vectors=[]),
            dict(vectors=[dict(row)]),
            dict(vectors=[dict(row, frame=1, embedding="YWJj")]),
        ]:
            a = dict(page, vectors=[dict(row)])
            b = dict(page, page=2, vectors=[dict(row, frame=1)])
            b.update(delta)
            with patch.object(self.c, "compat", side_effect=[a, b]), self.assertRaises(Fault):
                list(self.c.vectors({}, 1))

    def test_pending_is_not_a_pass(self):
        self.env["poll_timeout"] = 0
        api = VideoAPI(self.env, dict(video_name="test"))
        api.client = Mock()
        api.client.get_knowledge.return_value = dict(parse_status="completed")
        api.client.compat.return_value = dict(knowledge_id=D, phase="pending")
        with self.assertRaisesRegex(Fault, "poll_timeout"):
            api.poll(dict(id=K), D, {})
        api.client.upload_file.assert_not_called()

    def test_conflict_does_not_blindly_resubmit(self):
        with tempfile.TemporaryDirectory() as temp:
            self.env.update(out_root=temp, label_url="http://host.docker.internal:3318/v1")
            api = VideoAPI(self.env, dict(video_name="test"))
            api.client = Mock()
            api.client.upload_file.side_effect = Fault("http_409", 409)
            api.client.list_knowledge.return_value = []
            meta = dict(ref_label="test00", source_file="f000000.jpg", label_model="test", shot="S01")
            kb = dict(id=K, tenant_id=3, embedding_model_id="test")
            with (
                patch("wb_kb_ingest_api.jpeg", return_value=b"jpeg"),
                patch("wb_kb_ingest_api.caption_gate.check_kb"),
            ):
                with self.assertRaisesRegex(Fault, "duplicate_content"):
                    api.process(kb, [(meta,)], 0, {}, False)
                with self.assertRaisesRegex(Fault, "unresolved_intent"):
                    api.process(kb, [(meta,)], 0, {}, False)
            api.client.upload_file.assert_called_once()
