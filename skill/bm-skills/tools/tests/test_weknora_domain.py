import unittest
from pathlib import Path
import sys
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from weknora_domain import base_url, RefuseRedirect, ConfigError, resolve_kb, ApiFailure

class DomainSafetyTests(unittest.TestCase):
    def test_https_domain_allowed(self):
        self.assertEqual(base_url('https://kb.example.test/'), 'https://kb.example.test')
        self.assertEqual(base_url('https://kb.zhaoxiaoxiao.cloud'), 'https://kb.zhaoxiaoxiao.cloud')

    def test_local_http_allowed_for_development(self):
        self.assertEqual(base_url('http://127.0.0.1:8080/'), 'http://127.0.0.1:8080')

    def test_remote_plaintext_rejected(self):
        with self.assertRaises(ConfigError):
            base_url('http://kb.example.test')

    def test_embedded_credentials_rejected(self):
        with self.assertRaises(ConfigError):
            base_url('https://user:secret@kb.example.test')

    def test_redirect_fails_closed(self):
        with self.assertRaises(ConfigError):
            RefuseRedirect().redirect_request(None, None, 302, 'Found', {}, 'https://evil.test/')

    def test_target_kb_requires_exact_id_and_optional_name(self):
        env={'weknora_base':'https://kb.example.test'}
        rows=[{'id':'wanted','name':'白模知识库'}]
        with patch('weknora_domain.kb_rows', return_value=rows):
            with self.assertRaises(ApiFailure):
                resolve_kb(env, 'not-a-real-token', 'wrong', '白模知识库')
            self.assertEqual(resolve_kb(env, 'not-a-real-token', 'wanted', '白模知识库')['id'], 'wanted')

if __name__ == '__main__':
    unittest.main(verbosity=2)
