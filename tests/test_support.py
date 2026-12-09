# -*- coding: utf-8 -*-
"""Suporte GitHub: diagnóstico sem segredos, nada enviado automaticamente."""
import unittest

from tasks import support


class SupportTest(unittest.TestCase):
    def test_redact_removes_secrets_email_and_paths(self):
        text = ("token=abc123segredo email eu@exemplo.com "
                "pasta /home/gabriel/projeto senha: xyz")
        out = support.redact(text)
        for leaked in ("abc123segredo", "eu@exemplo.com", "/home/gabriel", "xyz"):
            self.assertNotIn(leaked, out)

    def test_diagnostic_never_sends_and_has_version(self):
        report = support.diagnostic_report("travou ao abrir token=segredo123")
        self.assertFalse(report["sent"])
        self.assertIn(report["version"], report["markdown"])
        self.assertNotIn("segredo123", report["markdown"])

    def test_issue_url_validates_repo_and_redacts(self):
        url = support.issue_url("dono/myra-agent", "Bug token=segredo123", "corpo")
        self.assertTrue(url.startswith("https://github.com/dono/myra-agent/issues/new?"))
        self.assertNotIn("segredo123", url)
        with self.assertRaises(ValueError):
            support.issue_url("https://evil.example/x", "t", "b")


if __name__ == "__main__":
    unittest.main()
