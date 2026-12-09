import json
import unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
CFG = ROOT / 'tools' / 'rtx3060' / 'weknora-mcp.example.json'
class MCPExampleTests(unittest.TestCase):
    def test_scoped_remote_server_and_machine_local_secure_helper(self):
        data=json.loads(CFG.read_text(encoding='utf-8'))
        server=data['mcpServers']['bm-skills-weknora-readonly']
        self.assertEqual(server['type'], 'http')
        self.assertEqual(server['url'], 'https://kb.zhaoxiaoxiao.cloud/mcp/3f05aea6-5ae4-4c51-b89b-92f98d449ed2')
        self.assertEqual(server['headers'], {'Authorization':'Bearer ${BM_WEKNORA_READONLY_TOKEN}'})
        self.assertTrue((ROOT / 'tools' / 'rtx3060' / 'Configure-WeKnoraMcp.ps1').is_file())
        self.assertTrue((ROOT / 'tools' / 'rtx3060' / 'Get-WeKnoraHeaders.ps1').is_file())
        self.assertFalse(any(key in json.dumps(data).lower() for key in ('mcp_ab12','sk-','password','secret-value')))
