# -*- coding: utf-8 -*-
"""0.26.23: barra de prompt, modelos Ollama, update, topo/sidebar."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent


def read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


class PromptBarTest(unittest.TestCase):
    def test_no_manual_modes_or_english_tools(self):
        html, js = read("src/desktop.html"), read("src/desktop.js")
        for gone in ("chat-agent", "mode-toggle", "Programador", "Pesquisador",
                     ">Tools", "LOCAL INTELLIGENCE", "brand-version"):
            self.assertNotIn(gone, html)
        self.assertNotIn("executionMode", js)
        for kept in ("attach-files-main", "Ferramentas", "composer-model",
                     "composer-model-refresh", "composer-call", "send-button",
                     "composer-plugins-list", "composer-task-progress",
                     "attach-image", "edit-image", "generate-image",
                     "improve-prompt", "voice-input", "skill-chip"):
            self.assertIn(kept, html)
        self.assertIn('agent_id:"auto"', js)
        self.assertIn("plugins_off", js)
        self.assertIn("toolsOff", js)
        self.assertIn("isExplicitActionRequest(displayContent)&&!images.length", js)

    def test_sidebar_single_brand_pt(self):
        html = read("src/desktop.html")
        self.assertIn("Inteligência local", html)
        self.assertIn("<title>MYRA</title>", html)
        self.assertNotIn("topbar-logo", html)
        self.assertIn('"Inteligência local": "Local intelligence"', read("src/i18n.js"))
        self.assertIn('set_title("MYRA")', read("src-tauri/src/lib.rs"))
        self.assertIn('"title": "MYRA"', read("src-tauri/tauri.conf.json"))


class ModelsTest(unittest.TestCase):
    def test_ollama_host_normalized(self):
        from tasks import local_models as lm
        self.assertEqual(lm._normalize_base("0.0.0.0:11434", "x"),
                         "http://127.0.0.1:11434")
        self.assertEqual(lm._normalize_base("127.0.0.1:11434", "x"),
                         "http://127.0.0.1:11434")
        with mock.patch.dict(os.environ, {"OLLAMA_HOST": "0.0.0.0:11434"}):
            self.assertEqual(lm.ollama_base(), "http://127.0.0.1:11434")

    def test_downloaded_models_from_manifests(self):
        from tasks import local_models as lm
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "manifests" / "registry.ollama.ai" / "library"
            for name, tag in [("qwen2.5", "3b"), ("llama3.1", "latest"),
                              ("gemma3", "4b")]:
                f = base / name / tag
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_text("{}")
            with mock.patch.dict(os.environ, {"OLLAMA_MODELS": tmp}):
                models = lm._ollama_manifest_models()
            names = {m["name"] for m in models}
            # manifests do HOME real podem somar; os do fixture têm de estar
            self.assertTrue({"qwen2.5:3b", "llama3.1", "gemma3:4b"} <= names)

    def test_plugins_route_exists(self):
        self.assertIn('@app.get("/plugins")', read("agent.py"))  # rota unica, sem duplicar no router


class UpdaterTest(unittest.TestCase):
    def _env(self, tmp):
        return mock.patch.dict(os.environ, {
            "MYRA_DATA_DIR": tmp, "MYRA_UPDATE_REPO": "dono/myra",
            "MYRA_UPDATE_BRANCH": "main", "MYRA_UPDATE_CHANNEL": "auto"})

    def test_old_release_does_not_hide_newer_branch(self):
        from tasks import updater
        with tempfile.TemporaryDirectory() as tmp, self._env(tmp):
            def fetch(url):
                if "releases" in url:
                    return {"tag_name": "v0.26.19", "zipball_url": "u",
                            "assets": []}
                return {"commit": {"sha": "f" * 40,
                                   "commit": {"message": "nova"}}}
            info = updater.check(
                fetch_json=fetch, root=Path(tmp),
                fetch_text=lambda url: 'VERSION = "9.9.9"\n')
            self.assertTrue(info["update_available"], info)
            self.assertEqual(info["latest"]["kind"], "branch")
            self.assertEqual(info["latest"]["version"], "9.9.9")

    def test_no_downgrade_when_local_ahead(self):
        from tasks import updater
        with tempfile.TemporaryDirectory() as tmp, self._env(tmp):
            def fetch(url):
                if "releases" in url:
                    return {"tag_name": "v0.1.0", "zipball_url": "u",
                            "assets": []}
                return {"commit": {"sha": "f" * 40,
                                   "commit": {"message": "velha"}}}
            info = updater.check(
                fetch_json=fetch, root=Path(tmp),
                fetch_text=lambda url: 'VERSION = "0.1.0"\n')
            self.assertFalse(info["update_available"], info)
            self.assertEqual(info["state"], "up_to_date")

    def test_footer_fallback_without_backend(self):
        js = read("src/update-footer.js")
        self.assertIn("checkWithoutBackend", js)
        self.assertIn("raw.githubusercontent.com", js)
        self.assertIn('cache: "no-store"', js)


if __name__ == "__main__":
    unittest.main()


class HealthTest(unittest.TestCase):
    def test_health_route_and_sidebar_states(self):
        self.assertIn('@router.get("/health")', read("tasks/routes_platform.py"))
        js, html = read("src/desktop.js"), read("src/desktop.html")
        self.assertIn('API+"/health"', js)
        self.assertIn("MYRA degradada", js)
        self.assertIn("service-reconnect", html)
        self.assertIn("ensure_backend", js)
        self.assertNotIn("MYRA conectada", js)
