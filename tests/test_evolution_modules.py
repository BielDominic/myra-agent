import os,tempfile,unittest
from pathlib import Path
from unittest import mock
from tasks.structured_logging import redact,error_payload
from tasks import structured_memory,mcp_server

class EvolutionTests(unittest.TestCase):
    def test_redaction(self):
        self.assertNotIn('abc123',redact('token=abc123'))
        self.assertNotIn('xyz',redact('Authorization: Bearer xyz'))
        self.assertEqual(error_payload('token=abc')['status'],'erro')
    def test_memory_roundtrip_and_search(self):
        with tempfile.TemporaryDirectory() as tmp:
            env={'MYRA_STRUCTURED_MEMORY_DB':str(Path(tmp)/'m.sqlite3')}
            with mock.patch.dict(os.environ,env):
                item=structured_memory.remember('preferencia','Idioma','Português do Brasil','teste')
                self.assertEqual(item['kind'],'preferencia')
                self.assertEqual(len(structured_memory.search('Português')),1)
                self.assertTrue(structured_memory.context_for('responder em português'))
    def test_mcp_list_and_permission_gate(self):
        listed=mcp_server.handle({'jsonrpc':'2.0','id':1,'method':'tools/list'})
        names={t['name'] for t in listed['result']['tools']}
        self.assertIn('myra_task_status',names)
        denied=mcp_server.handle({'jsonrpc':'2.0','id':2,'method':'tools/call','params':{'name':'myra_run_task','arguments':{'objetivo':'x'}}})
        self.assertIn('error',denied)
    def test_hey_myra_widget_contract(self):
        root=Path(__file__).resolve().parents[1]
        html=(root/'src'/'index.html').read_text(encoding='utf-8')
        js=(root/'src'/'main.js').read_text(encoding='utf-8')
        self.assertIn('id="btn-hey-myra"',html)
        self.assertIn('/hey-myra/stream',js)
        self.assertIn('_silenceTimer',js)
        self.assertIn('SpeechRecognition',js)
        self.assertIn('speechSynthesis',js)
        self.assertIn('getUserMedia',js)
if __name__=='__main__': unittest.main()
