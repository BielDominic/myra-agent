# -*- coding: utf-8 -*-
"""Rodapé versão/atualização: plataforma + widget, fonte única."""
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


class UpdateFooterTest(unittest.TestCase):
    def test_footer_present_platform_and_widget(self):
        desktop = read("src/desktop.html")
        widget = read("src/index.html")
        self.assertIn("data-myra-update-footer", desktop)
        self.assertIn("update-footer.js", desktop)
        self.assertIn("data-myra-update-footer", widget)
        self.assertIn("update-footer.js", widget)
        # Rodapé antigo com build inventado saiu; compacto não é tocado.
        self.assertNotIn("LOCAL BUILD 02", desktop)
        self.assertIn('body[data-compact="on"] .settings-footer', read("src/style.css"))

    def test_footer_js_states_pt_en_and_apply(self):
        js = read("src/update-footer.js")
        for text in ("Verificar atualização", "Check for updates",
                     "Atualizar agora", "Update now",
                     "Verificando atualização", "Checking for updates",
                     "versão mais recente", "latest version",
                     "Nova versão", "New version",
                     "Não consegui consultar o GitHub", "Could not reach GitHub",
                     "/update/status", "/update/check", "/update/apply",
                     "confirm: true", "rollback"):
            self.assertIn(text, js)
        # Versão vem do backend (fonte única), nunca hardcoded no JS.
        from tasks.version import VERSION
        self.assertNotIn(VERSION, js)

    def test_footer_contrast_light_dark(self):
        css = read("src/desktop-polish.css")
        self.assertIn('body[data-theme="light"] .update-footer-version', css)
        self.assertIn('body[data-theme="light"] .update-footer-button', css)
        widget_css = read("src/style.css")
        self.assertIn(".settings-footer .update-footer-version", widget_css)

    def test_version_single_source_synced(self):
        from tasks.version import VERSION
        self.assertEqual(json.loads(read("src-tauri/tauri.conf.json"))["version"], VERSION)
        self.assertIn(f'version = "{VERSION}"', read("src-tauri/Cargo.toml"))
        self.assertIn(VERSION, read("README.md"))

    def test_branch_check_reports_remote_version(self):
        from tasks import updater
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            subprocess.run(["git", "init", "-q", str(root)], check=True)
            subprocess.run(["git", "-C", str(root), "-c", "user.email=t@t",
                            "-c", "user.name=t", "commit", "-q",
                            "--allow-empty", "-m", "x"], check=True)

            def fetch(url):
                if "releases" in url:
                    raise RuntimeError("404")
                return {"commit": {"sha": "f" * 40,
                                   "commit": {"message": "nova"}}}

            os.environ["MYRA_UPDATE_CHANNEL"] = "branch"
            try:
                info = updater.check(
                    fetch_json=fetch, root=root,
                    fetch_text=lambda url: 'VERSION = "9.9.9"\n')
            finally:
                os.environ.pop("MYRA_UPDATE_CHANNEL", None)
            self.assertTrue(info["update_available"])
            self.assertEqual(info["latest"]["version"], "9.9.9")
            self.assertIn("9.9.9", info["message"])
            # status() expõe update_available p/ o rodapé ao reabrir.
            self.assertTrue(updater.status()["update_available"])


if __name__ == "__main__":
    unittest.main()
