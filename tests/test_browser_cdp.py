# -*- coding: utf-8 -*-
"""Navegador via CDP sem extensão: perfil da Myra padrão, pessoal opcional."""
from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tasks import browser_cdp, user_data


class BrowserCDPTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        env = {
            "MYRA_DATA_DIR": self.tmp.name,
            "MYRA_BROWSER_PROFILE": str(Path(self.tmp.name) / "perfil-myra"),
            "MYRA_USER_CHROME_PROFILE": str(Path(self.tmp.name) / "perfil-usuario"),
        }
        patcher = mock.patch.dict(os.environ, env, clear=False)
        patcher.start()
        self.addCleanup(patcher.stop)
        os.environ.pop("MYRA_BROWSER_PROFILE_MODE", None)

    def test_padrao_e_perfil_proprio_persistente_sem_extensao(self):
        status = browser_cdp.status()
        self.assertEqual(status["profile_mode"], "myra")
        self.assertEqual(status["transport"], "cdp")
        self.assertIs(status["extension_required"], False)
        self.assertTrue(status["profile_dir"].endswith("perfil-myra"))
        self.assertIn("login uma vez", status["login_hint"])

    def test_modo_pessoal_persiste_com_limitacao_honesta(self):
        browser_cdp.set_profile_mode("user")
        self.assertEqual(user_data.load_settings()["browser_profile_mode"], "user")
        status = browser_cdp.status()
        self.assertEqual(status["profile_mode"], "user")
        self.assertIn("pode recusar", status["limitation"])
        with self.assertRaises(ValueError):
            browser_cdp.set_profile_mode("extensao")

    def test_launch_args_cdp_so_local_e_perfil_escolhido(self):
        args = browser_cdp.launch_args(
            Path("/chrome"), Path(self.tmp.name) / "perfil-myra")
        self.assertIn("--remote-debugging-address=127.0.0.1", args)
        self.assertIn("--remote-debugging-port=0", args)
        self.assertTrue(any(a.startswith("--user-data-dir=") and
                            a.endswith("perfil-myra") for a in args))
        self.assertFalse(any("extension" in a.lower() for a in args))

    def _playwright_fake(self):
        page = mock.Mock()
        page.url = "about:blank"
        context = mock.Mock()
        context.pages = [page]
        browser = mock.Mock()
        browser.contexts = [context]
        playwright = mock.Mock()
        playwright.chromium.connect_over_cdp.return_value = browser
        playwright.chromium.executable_path = ""
        return playwright, browser, context, page

    def test_connect_lanca_chrome_e_conecta_over_cdp(self):
        playwright, browser, context, page = self._playwright_fake()
        processo = mock.Mock()
        processo.poll.return_value = None
        profile = Path(self.tmp.name) / "perfil-myra"

        def fake_popen(args, **kwargs):
            profile.mkdir(parents=True, exist_ok=True)
            (profile / "DevToolsActivePort").write_text(
                "9222\n/devtools/browser/x\n", encoding="utf-8")
            return processo

        with mock.patch.object(browser_cdp, "find_executable",
                               return_value=Path("/chrome")), \
             mock.patch.object(browser_cdp.subprocess, "Popen",
                               side_effect=fake_popen) as popen, \
             mock.patch.object(browser_cdp, "_endpoint_alive",
                               side_effect=[False, True]):
            sessao = browser_cdp.connect(playwright)
        args = popen.call_args.args[0]
        self.assertIn("--remote-debugging-address=127.0.0.1", args)
        playwright.chromium.connect_over_cdp.assert_called_once_with(
            "http://127.0.0.1:9222")
        self.assertIs(sessao["page"], page)
        self.assertIs(sessao["process"], processo)
        self.assertFalse(sessao["attached_existing"])
        self.assertIs(sessao["extension_required"], False)

    def test_connect_anexa_existente_sem_lancar_outro(self):
        playwright, *_ = self._playwright_fake()
        profile = Path(self.tmp.name) / "perfil-myra"
        profile.mkdir(parents=True)
        (profile / "DevToolsActivePort").write_text("9333\n/x\n", encoding="utf-8")
        with mock.patch.object(browser_cdp, "_endpoint_alive", return_value=True), \
             mock.patch.object(browser_cdp.subprocess, "Popen") as popen:
            sessao = browser_cdp.connect(playwright)
        popen.assert_not_called()
        self.assertTrue(sessao["attached_existing"])
        self.assertIsNone(sessao["process"])

    def test_perfil_pessoal_recusado_nao_cai_escondido_no_da_myra(self):
        browser_cdp.set_profile_mode("user")
        playwright, *_ = self._playwright_fake()
        processo = mock.Mock()
        processo.poll.return_value = 1
        with mock.patch.object(browser_cdp, "find_executable",
                               return_value=Path("/chrome")), \
             mock.patch.object(browser_cdp.subprocess, "Popen",
                               return_value=processo), \
             mock.patch.object(browser_cdp, "_endpoint_alive", return_value=False):
            with self.assertRaises(browser_cdp.BrowserCDPError) as ctx:
                browser_cdp.connect(playwright, timeout_seconds=3)
        self.assertIn("seu perfil do Chrome", str(ctx.exception))
        playwright.chromium.connect_over_cdp.assert_not_called()

    def test_sem_chrome_erro_honesto(self):
        playwright, *_ = self._playwright_fake()
        with mock.patch.object(browser_cdp, "find_executable", return_value=None), \
             mock.patch.object(browser_cdp, "_endpoint_alive", return_value=False):
            with self.assertRaises(browser_cdp.BrowserCDPError) as ctx:
                browser_cdp.connect(playwright)
        self.assertIn("Instale o Google Chrome", str(ctx.exception))

    def test_ui_e_rotas_sem_extensao(self):
        root = Path(__file__).resolve().parent.parent
        html = (root / "src/desktop.html").read_text(encoding="utf-8")
        js = (root / "src/desktop.js").read_text(encoding="utf-8")
        agent = (root / "agent.py").read_text(encoding="utf-8")
        self.assertIn('data-settings-panel="browser"', html)
        self.assertIn('id="browser-profile-mode"', html)
        self.assertIn("Perfil da Myra (recomendado)", html)
        self.assertIn("Meu perfil do Chrome", html)
        for rota in ("/browser/status", "/browser/profile-mode", "/browser/open"):
            self.assertIn(rota, js)
            self.assertIn(rota, agent)
        self.assertNotIn("browser_bridge", agent)
        self.assertFalse((root / "clients/browser-extension").exists())
        self.assertFalse((root / "tasks/browser_bridge.py").exists())


if __name__ == "__main__":
    unittest.main()
