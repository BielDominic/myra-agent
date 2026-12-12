# -*- coding: utf-8 -*-
import os
import tempfile
import unittest
from pathlib import Path

from tasks import context_sources


class ContextSourcesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.environ["MYRA_CONTEXT_CONSENT"] = str(Path(self.tmp.name) / "c.json")

    def tearDown(self):
        os.environ.pop("MYRA_CONTEXT_CONSENT", None)
        self.tmp.cleanup()

    def test_default_denied_grant_revoke_expire_cap(self):
        self.assertFalse(context_sources.allowed("tela"))
        with self.assertRaises(PermissionError):
            context_sources.require("tela")
        context_sources.grant("tela", seconds=10**9)  # teto 24h
        self.assertTrue(context_sources.allowed("tela"))
        entry = context_sources.status()["sources"]["tela"]
        self.assertLessEqual(entry["expires_at"] - __import__("time").time(),
                             context_sources.MAX_GRANT_SECONDS)
        context_sources.revoke("tela")
        self.assertFalse(context_sources.allowed("tela"))
        with self.assertRaises(ValueError):
            context_sources.grant("camera-secreta")


if __name__ == "__main__":
    unittest.main()
