# -*- coding: utf-8 -*-
"""Biblioteca real de plugins + conectores gratuitos (sem rede real)."""
import io
import json
import os
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from tasks import connectors_free, plugin_library


class PluginLibraryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        env = {
            "MYRA_FEATURES_DB": str(Path(self.tmp.name) / "features.sqlite3"),
            "MYRA_PLUGINS_DIR": str(Path(self.tmp.name) / "plugins"),
        }
        patcher = mock.patch.dict(os.environ, env)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_catalogo_gratuito_com_hash_e_busca(self):
        items = plugin_library.catalog("rss")
        self.assertEqual([i["name"] for i in items], ["rss-reader"])
        self.assertTrue(all(i["free"] and len(i["sha256"]) == 64
                            for i in plugin_library.catalog()))

    def test_instalar_exige_escopos_e_desinstala(self):
        with self.assertRaises(PermissionError):
            plugin_library.install("rss-reader", [])
        installed = plugin_library.install("rss-reader", ["read"])
        self.assertTrue(installed["enabled"])
        self.assertTrue(plugin_library.catalog("rss")[0]["installed"])
        plugin_library.uninstall("rss-reader")
        self.assertFalse(plugin_library.catalog("rss")[0]["installed"])

    def test_importar_zip_valida_manifest_e_zip_slip(self):
        good = Path(self.tmp.name) / "demo.zip"
        with zipfile.ZipFile(good, "w") as archive:
            archive.writestr("manifest.json", json.dumps({
                "name": "demo", "entrypoint": "demo.py", "scopes": ["read"]}))
            archive.writestr("demo.py", "# plugin demo\n")
        result = plugin_library.import_local(str(good), ["read"])
        self.assertTrue(result["installed"])
        self.assertFalse(result["enabled"])  # não executa/ativa sozinho

        bad = Path(self.tmp.name) / "bad.zip"
        with zipfile.ZipFile(bad, "w") as archive:
            archive.writestr("../evil.py", "x")
            archive.writestr("manifest.json", json.dumps({
                "name": "bad", "entrypoint": "evil.py", "scopes": ["read"]}))
        with self.assertRaises(ValueError):
            plugin_library.import_local(str(bad), ["read"])


class ConnectorsTests(unittest.TestCase):
    def test_rss_parse_sem_rede(self):
        xml = (b'<?xml version="1.0"?><rss><channel><item><title>Oi</title>'
               b'<link>https://example.com</link><pubDate>hoje</pubDate>'
               b'</item></channel></rss>')

        class FakeResponse(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

        opener = mock.Mock()
        opener.open.return_value = FakeResponse(xml)
        with mock.patch("urllib.request.build_opener", return_value=opener), \
                mock.patch.object(connectors_free, "_url_publica_https",
                                  side_effect=lambda u: u):
            items = connectors_free.rss_read("https://example.com/feed")
        self.assertEqual(items[0]["titulo"], "Oi")

    def test_status_reporta_desconectado_sem_fingir(self):
        with mock.patch.dict(os.environ, {}, clear=True), \
                mock.patch.object(connectors_free, "ollama_models",
                                  side_effect=OSError("off")):
            status = connectors_free.connectors_status()
        self.assertFalse(status["ollama"]["conectado"])
        self.assertFalse(status["google_calendar_drive"]["conectado"])
        self.assertTrue(status["rss"]["conectado"])


if __name__ == "__main__":
    unittest.main()
