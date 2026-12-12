# -*- coding: utf-8 -*-
"""Integração MYRA Desktop: rotas de compatibilidade + contrato da UI."""
import io
import json
import re
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"


class PlatformRoutesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import agent
        from fastapi.testclient import TestClient
        from tasks.local_auth import get_or_create_local_token
        cls.client = TestClient(agent.app, raise_server_exceptions=False)
        cls.headers = {"Authorization": "Bearer " + get_or_create_local_token()}

    def get(self, path):
        return self.client.get(path, headers=self.headers)

    def post(self, path, **kw):
        headers = {**self.headers, **kw.pop("headers", {})}
        return self.client.post(path, headers=headers, **kw)

    def test_auth_required(self):
        self.assertEqual(self.client.get("/plugins/catalog").status_code, 401)
        self.assertEqual(self.get("/plugins/catalog").status_code, 200)

    def test_catalog_shape_for_platform(self):
        data = self.get("/plugins/catalog").json()
        self.assertTrue(data["catalog"])
        entry = data["catalog"][0]
        for key in ("name", "title", "category", "description", "scopes",
                    "installed", "enabled", "sha256"):
            self.assertIn(key, entry)

    def test_platform_compat_routes_exist(self):
        for path in ("/setup/status", "/runtime/status", "/runtime/config",
                     "/voice/status", "/images/status", "/models/local",
                     "/integrations/apis", "/files/permissions",
                     "/credentials", "/cognitive/status",
                     "/cognitive/schedules", "/confirmation_status",
                     "/multiagent/plans", "/music/status",
                     "/widget/preferences"):
            r = self.get(path)
            self.assertNotEqual(r.status_code, 404, path)

    def test_credentials_never_return_secret(self):
        r = self.post("/credentials", json={
            "service": "teste-plataforma", "secret": "valor-secreto-teste"})
        self.assertEqual(r.status_code, 200)
        listing = self.get("/credentials").json()
        self.assertNotIn("valor-secreto-teste", json.dumps(listing))
        self.client.delete("/credentials/teste-plataforma",
                           headers=self.headers)

    def test_plugin_zip_validate_and_zip_slip(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("manifest.json", json.dumps(
                {"name": "demo", "version": "1.0.0", "scopes": ["read"]}))
        r = self.post("/plugins/validate", content=buf.getvalue(),
                      headers={**self.headers,
                               "Content-Type": "application/zip"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["id"], "demo")
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("../evil.py", "x")
            zf.writestr("manifest.json", json.dumps(
                {"name": "evil", "version": "1"}))
        r = self.post("/plugins/validate", content=buf.getvalue(),
                      headers={**self.headers,
                               "Content-Type": "application/zip"})
        self.assertEqual(r.status_code, 422)

    def test_api_test_rejects_private_host(self):
        r = self.post("/integrations/apis/test",
                      json={"url": "https://127.0.0.1/admin"})
        self.assertFalse(r.json()["ok"])

    def test_task_start_requires_objective(self):
        self.assertEqual(self.post("/task_start", json={}).status_code, 422)

    def test_images_honest_unavailable(self):
        with patch("tasks.routes_platform.urllib.request.urlopen",
                   side_effect=OSError("down")):
            r = self.post("/images/generate", json={"prompt": "x"})
        self.assertEqual(r.status_code, 503)


class PlatformUiContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = (SRC / "desktop.html").read_text(encoding="utf-8")
        cls.js = (SRC / "desktop.js").read_text(encoding="utf-8")
        cls.platform = (SRC / "desktop-platform.js").read_text(
            encoding="utf-8")

    def test_new_views_and_nav(self):
        for view in ("autonomy", "music", "code"):
            self.assertIn(f'data-view="{view}"', self.html)
            self.assertIn(f'id="view-{view}"', self.html)

    def test_phone_icon_only_no_hey_myra_button(self):
        top = re.search(r'id="top-wake-toggle"[^>]*>(.*?)</button>',
                        self.html, re.S)
        self.assertIsNotNone(top)
        self.assertIn("<svg", top.group(1))
        self.assertNotIn("Hey", top.group(1))
        self.assertNotIn('top.textContent=active?"Hey', self.js)

    def test_auth_injected_before_desktop_js(self):
        self.assertLess(self.html.index("desktop-platform.js"),
                        self.html.index('src="desktop.js"'))
        self.assertIn("get_local_token", self.platform)
        self.assertIn("Authorization", self.platform)

    def test_top_widget_toggle_and_language(self):
        self.assertIn('id="widget-visibility-toggle"', self.html)
        self.assertIn('id="lang-toggle"', self.html)
        self.assertIn("get_widget_visible", self.js)

    def test_every_button_id_has_handler_reference(self):
        ids = re.findall(r'<button[^>]+id="([^"]+)"', self.html)
        # Handlers vivem em varios ficheiros da plataforma
        # (desktop, platform, credentials, terms, integrations...).
        all_js = "".join(p.read_text(encoding="utf-8")
                         for p in sorted(SRC.glob("*.js")))
        missing = [i for i in ids if i not in all_js]
        self.assertEqual(missing, [])

    def test_no_fake_labels(self):
        for text in ("AMBIENTE SIMULADO", "Página simulada", "DPAPI",
                     "myra-app-icon.png"):
            self.assertNotIn(text, self.html)

    def test_tauri_unified_windows(self):
        conf = json.loads((ROOT / "src-tauri/tauri.conf.json")
                          .read_text(encoding="utf-8"))
        labels = [w["label"] for w in conf["app"]["windows"]]
        self.assertEqual(labels, ["desktop", "main", "overlay"])
        desktop = conf["app"]["windows"][0]
        self.assertEqual(desktop["url"], "desktop.html")
        main = conf["app"]["windows"][1]
        self.assertEqual((main["width"], main["height"]), (320, 144))
        self.assertTrue(main["transparent"])
        lib = (ROOT / "src-tauri/src/lib.rs").read_text(encoding="utf-8")
        for cmd in ("set_widget_visible", "get_widget_visible",
                    "open_external_url", "get_local_token"):
            self.assertIn(cmd, lib)


if __name__ == "__main__":
    unittest.main()
