# -*- coding: utf-8 -*-
import os, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("MYRA_DATA_DIR", tempfile.mkdtemp(prefix="myra-sec-"))
from tasks import agenda, connectors_free, local_auth  # noqa: E402

class SegurancaNovasTests(unittest.TestCase):
    def test_rss_ssrf_bloqueado(self):
        for url in ("file:///etc/passwd", "http://127.0.0.1:8000/health",
                    "https://127.0.0.1/feed", "https://169.254.169.254/latest",
                    "ftp://example.com/feed", "https://user:pass@example.com/feed"):
            with self.assertRaises(ValueError, msg=url):
                connectors_free._url_publica_https(url)

    def test_escopos_sensiveis(self):
        self.assertEqual(local_auth.required_scope("POST", "/daily-briefing/settings"), "execute")
        self.assertEqual(local_auth.required_scope("POST", "/agenda/import-email-invites"), "execute")
        self.assertEqual(local_auth.required_scope("POST", "/agenda/meetings/abc/send-invite"), "execute")
        self.assertEqual(local_auth.required_scope("POST", "/daily-briefing"), "write")
        self.assertEqual(local_auth.required_scope("GET", "/daily-briefing/settings"), "write")
        self.assertEqual(local_auth.required_scope("GET", "/agenda/history"), "write")
        self.assertEqual(local_auth.required_scope("POST", "/gps/route"), "read")

    def test_link_e_contatos_validados(self):
        for mau in ("javascript:alert(1)", "http://meet.jit.si/x",
                    "https://x' onclick='alert(1)"):
            with self.assertRaises(ValueError):
                agenda.create({"titulo": "x", "data": "2027-01-01", "link": mau})
        with self.assertRaises(ValueError):
            agenda._valid_contatos(["a@b.com, c@d.com"])
        with self.assertRaises(ValueError):
            agenda._valid_contatos([f"u{i}@ex.com" for i in range(21)])
        r = agenda.create_meeting({"titulo": "Teste", "data": "2027-01-01",
                                   "contatos": "ana@ex.com"})
        # sala Jitsi com entropia alta (32 hex), não 8
        self.assertGreaterEqual(len(r["link"].rsplit("-", 1)[-1]), 32)

if __name__ == "__main__":
    unittest.main()
