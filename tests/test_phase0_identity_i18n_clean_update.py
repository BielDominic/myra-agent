# -*- coding: utf-8 -*-
"""Fase 0: identidade canônica, i18n, usuário novo, boas-vindas, atualização."""
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent


class TestIdentity(unittest.TestCase):
    def test_deterministic_answers_pt_en(self):
        from tasks import identity
        for q in ("quem é você?", "se apresente", "o que você sabe fazer?"):
            answer = identity.identity_answer(q)
            self.assertIn("Myra", answer, q)
            self.assertIn("local", answer.lower(), q)
        for q in ("who are you?", "introduce yourself", "what can you do?"):
            answer = identity.identity_answer(q)
            self.assertIn("Myra", answer, q)
            self.assertIn("local-first", answer, q)
        self.assertIn("Funções reais", identity.identity_answer("o que você sabe fazer?"))
        self.assertIn("real functions", identity.identity_answer("what can you do?"))

    def test_no_invented_creator_or_model_confusion(self):
        from tasks import identity
        creator = identity.identity_answer("quem te criou?")
        self.assertIn("Não invento", creator)
        model = identity.identity_answer("are you ChatGPT?")
        self.assertIn("I'm Myra", model)
        self.assertIsNone(identity.identity_answer("qual a capital da França?"))

    def test_system_prompt_consistent_all_surfaces(self):
        from tasks import identity
        for surface in ("chat", "planner", "remira", "telegram", "overlay", "webui"):
            prompt = identity.system_prompt("pt-BR", surface)
            self.assertIn("Você é a Myra", prompt, surface)
            self.assertIn("local-first", prompt, surface)
            self.assertIn("salvaguardas", prompt, surface)
            prompt_en = identity.system_prompt("en", surface)
            self.assertIn("You are Myra", prompt_en, surface)

    def test_registry_unique_and_welcome_complete(self):
        from tasks import identity
        ids = [c["id"] for c in identity.CAPABILITY_REGISTRY]
        self.assertEqual(len(ids), len(set(ids)))
        for name in ("WELCOME.md", "WELCOME.en.md"):
            doc = (ROOT / "docs" / name).read_text(encoding="utf-8")
            self.assertIn(identity.VERSION, doc)
            for cap_id in ids:
                self.assertIn(f"`{cap_id}`", doc, f"{name} sem {cap_id}")

    def test_welcome_generator_check(self):
        result = subprocess.run(
            [os.sys.executable, "scripts/generate_welcome.py", "--check"],
            cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_planner_and_telegram_identity(self):
        from tasks.simple_task import executar_task
        result = executar_task("quem é você?", persistir=False)
        self.assertEqual(result["status"], "ok")
        self.assertIn("Myra", result["resultado_final"])
        from tasks.telegram_bot import TelegramBot
        bot = TelegramBot.__new__(TelegramBot)
        sent = []
        bot._remember_chat_turn = lambda *a: None
        bot._send_message = lambda chat_id, text, **k: sent.append(text)
        bot._route_text_message("1", "what can you do?")
        self.assertIn("real functions", sent[0])


class TestI18n(unittest.TestCase):
    def test_ui_wiring(self):
        html = (ROOT / "src/index.html").read_text(encoding="utf-8")
        for element_id in ("btn-language", "btn-onboarding-finish", "btn-onboarding-skip",
                           "btn-welcome", "btn-update-check", "btn-update-apply",
                           "btn-data-export", "btn-data-reset"):
            self.assertIn(f'id="{element_id}"', html, element_id)
        self.assertIn('src="i18n.js"', html)
        self.assertIn('src="first-run.js"', html)
        agent = (ROOT / "agent.py").read_text(encoding="utf-8") + (ROOT / "tasks/routes_identity.py").read_text(encoding="utf-8")
        for route in ("/identity", "/welcome", "/onboarding/status", "/onboarding/complete",
                      "/settings", "/user_data/export", "/user_data/reset",
                      "/update/status", "/update/check", "/update/apply"):
            self.assertIn(f'"{route}"', agent, route)

    @unittest.skipUnless(shutil.which("node"), "node indisponível")
    def test_language_switch_persists_and_translates(self):
        script = r"""
const fs = require("fs");
const store = {};
global.localStorage = { getItem: k => store[k] ?? null, setItem: (k,v)=>{store[k]=v;} };
global.document = { documentElement: {}, addEventListener(){}, dispatchEvent(){},
  getElementById: () => null, body: null };
global.CustomEvent = class { constructor(n,o){ this.type=n; this.detail=o.detail; } };
global.window = global;
eval(fs.readFileSync("src/i18n.js", "utf8"));
const assert = require("assert");
assert.equal(window.MyraI18n.current(), "pt-BR");
assert.equal(window.MyraI18n.t("Configurações e funções"), "Configurações e funções");
window.MyraI18n.setLanguage("en", false);
assert.equal(store["myra-lang"], "en");
assert.equal(window.MyraI18n.t("Configurações e funções"), "Settings and functions");
assert.equal(window.MyraI18n.t("Erro: backend da Myra não respondeu — verifique se ele está ligado"),
             "Error: Myra's backend did not respond — check that it is running");
assert.equal(window.MyraI18n.greeting(), "Hi. I'm listening.");
window.MyraI18n.toggle();
assert.equal(window.MyraI18n.current(), "pt-BR");
console.log("i18n-ok");
"""
        result = subprocess.run(["node", "-e", script], cwd=ROOT,
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("i18n-ok", result.stdout)


class TestCleanInstall(unittest.TestCase):
    def test_new_user_without_any_credentials(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = {"MYRA_DATA_DIR": tmp}
            # Nenhuma credencial de outra pessoa no ambiente simulado.
            clean = {k: v for k, v in os.environ.items()
                     if not re.search(r"TOKEN|PASSWORD|API_KEY|GMAIL|TELEGRAM", k)}
            clean.update(env)
            with mock.patch.dict(os.environ, clean, clear=True):
                from tasks import connectors_free, user_data
                status = user_data.onboarding_status()
                self.assertFalse(status["completed"])
                self.assertEqual(user_data.load_settings(), {})
                done = user_data.complete_onboarding(
                    {"skip": True, "language": "en", "user_name": "Alex", "user_age": 30, "api_key": "should-not-save"})
                self.assertTrue(done["completed"] and done["skipped"])
                self.assertEqual(done["language"], "en")
                self.assertNotIn("api_key", user_data.load_settings())
                exported = user_data.export_user_data()
                self.assertNotIn("should-not-save", json.dumps(exported))
                connectors = connectors_free.connectors_status()
                for name in ("gmail", "telegram", "google_calendar_drive"):
                    self.assertFalse(connectors[name]["conectado"], name)
                    self.assertIn("setup_pt", connectors[name], name)
                    self.assertIn("setup_en", connectors[name], name)
                removed = user_data.reset_user_data(True)
                self.assertIn("settings.json", removed["removed"])
                self.assertFalse(user_data.onboarding_status()["completed"])
                with self.assertRaises(ValueError):
                    user_data.reset_user_data(False)

    def test_no_personal_data_in_runtime(self):
        runtime = [ROOT / "agent.py", ROOT / "start.ps1", ROOT / "README.md"]
        runtime += list((ROOT / "tasks").glob("*.py"))
        runtime += list((ROOT / "src").glob("*.js"))
        runtime += list((ROOT / "scripts").glob("*"))
        for path in runtime:
            if not path.is_file() or "__pycache__" in path.parts:
                continue
            if path.name == "user_data.py":
                continue  # fallback legado documentado, só se já existir
            text = path.read_text(encoding="utf-8", errors="ignore")
            for needle in ("Gabriel", "Tarmonbarry", "computer-agent", "jacoboski"):
                self.assertNotIn(needle, text, f"{path} contém {needle}")

    def test_env_example_names_only(self):
        for line in (ROOT / ".env.example").read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                self.assertRegex(line, r"^[A-Z0-9_]+=$", line)

    def test_no_tracked_user_state(self):
        tracked = subprocess.run(["git", "ls-files"], cwd=ROOT,
                                 capture_output=True, text=True).stdout.splitlines()
        for name in tracked:
            self.assertNotRegex(name, r"\.telegram_|notes\.txt$|\.sqlite3$|local_token", name)


class TestUpdater(unittest.TestCase):
    def _env(self, tmp):
        return mock.patch.dict(os.environ, {"MYRA_DATA_DIR": tmp,
                                            "MYRA_UPDATE_REPO": "dono/myra",
                                            "MYRA_UPDATE_BRANCH": "main",
                                            "MYRA_UPDATE_CHANNEL": "auto"})

    def test_no_release_falls_back_to_branch_honestly(self):
        from tasks import updater
        with tempfile.TemporaryDirectory() as tmp, self._env(tmp):
            def fetch(url):
                if "releases" in url:
                    raise RuntimeError("404")
                return {"commit": {"sha": "f" * 40, "commit": {"message": "novidades"}}}
            info = updater.check(fetch_json=fetch, root=Path(tmp))
            self.assertEqual(info["latest"]["kind"], "branch")
            # Sem .git aplica o zip do SHA fixo; sem manifest guardado
            # oferece verificacao/reparacao honesta, nao "mais recente".
            self.assertTrue(info["update_available"], info)
            self.assertTrue(info["repair"], info)
            self.assertTrue(info["latest"]["zipball_url"].endswith("/" + "f" * 40))

    def test_branch_apply_and_rollback_on_failure(self):
        from tasks import updater
        with tempfile.TemporaryDirectory() as tmp, self._env(tmp):
            root = Path(tmp) / "repo"; root.mkdir()
            subprocess.run(["git", "init", "-q", str(root)], check=True)
            (root / "agent.py").write_text("x=1\n")
            subprocess.run(["git", "-C", str(root), "add", "."], check=True)
            subprocess.run(["git", "-C", str(root), "-c", "user.email=a@b.c",
                            "-c", "user.name=t", "commit", "-qm", "init"], check=True)

            def fetch(url):
                if "releases" in url:
                    raise RuntimeError("404")
                return {"commit": {"sha": "f" * 40, "commit": {"message": "novo"}}}

            class R:  # runner falso: fetch ok, merge falha -> rollback
                def __init__(self, rc): self.returncode = rc; self.stderr = "boom"
            calls = []
            def runner(cmd):
                calls.append(cmd)
                return R(0 if "fetch" in cmd or "reset" in cmd else 1)
            result = updater.apply(True, fetch_json=fetch, root=root, runner=runner)
            self.assertEqual(result["state"], "error")
            self.assertIn("revertida", result["message"])
            self.assertTrue(any("reset" in c for c in calls))

    def test_release_zip_apply_preserves_user_files(self):
        from tasks import updater
        with tempfile.TemporaryDirectory() as tmp, self._env(tmp):
            root = Path(tmp) / "repo"; root.mkdir()
            (root / "agent.py").write_text("old\n")
            (root / ".env").write_text("MYRA_LOCAL_TOKEN=do-usuario\n")
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w") as zf:
                zf.writestr("myra-9.9.9/agent.py", "new\n")
                zf.writestr("myra-9.9.9/tasks/version.py",
                            'VERSION = "9.9.9"\n')
                zf.writestr("myra-9.9.9/src/assets/myra-logo.png", b"logo-fixa")
                zf.writestr("myra-9.9.9/.env", "nao-deve-sobrescrever\n")
            payload = buf.getvalue()
            import hashlib
            digest = "sha256:" + hashlib.sha256(payload).hexdigest()

            def fetch(url):
                return {"tag_name": "v9.9.9", "name": "Myra 9.9.9", "body": "novidades",
                        "zipball_url": "https://example.invalid/z.zip",
                        "assets": [{"name": "myra.zip", "browser_download_url": "https://example.invalid/myra.zip",
                                    "digest": digest}]}
            def download(url, dest):
                Path(dest).write_bytes(payload)
                return hashlib.sha256(payload).hexdigest()
            result = updater.apply(True, fetch_json=fetch, download=download, root=root)
            self.assertEqual(result["state"], "applied", result)
            self.assertTrue(result["restart_required"])
            self.assertEqual((root / "agent.py").read_text(), "new\n")
            self.assertIn("do-usuario", (root / ".env").read_text())

    def test_integrity_failure_applies_nothing(self):
        from tasks import updater
        with tempfile.TemporaryDirectory() as tmp, self._env(tmp):
            root = Path(tmp) / "repo"; root.mkdir()
            (root / "agent.py").write_text("old\n")
            def fetch(url):
                return {"tag_name": "v9.9.9", "body": "", "zipball_url": "u",
                        "assets": [{"name": "m.zip", "browser_download_url": "u",
                                    "digest": "sha256:" + "0" * 64}]}
            def download(url, dest):
                Path(dest).write_bytes(b"zip-falso")
                return "f" * 64
            result = updater.apply(True, fetch_json=fetch, download=download, root=root)
            self.assertEqual(result["state"], "error")
            self.assertIn("integridade", result["message"])
            self.assertEqual((root / "agent.py").read_text(), "old\n")


if __name__ == "__main__":
    unittest.main()
