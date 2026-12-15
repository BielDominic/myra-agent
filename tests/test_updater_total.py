# -*- coding: utf-8 -*-
"""Updater 100%: substituição total verificada por manifest/hash.

Regressão do defeito real: instalada dizia 0.26.44 mas binário Tauri e
desktop.html eram velhos — código novo misturado com interface velha.
Aqui: ficheiro alterado/novo/apagado-obsoleto (raiz e untracked git),
cache velha, dados/config/segredos preservados, falha a meio com
rollback, mesma versão divergente reparada, SHA errado recusado,
empate release/branch, dependências e rebuild verificado (Windows só
conta aplicado com marcador do finalizador).
"""
import hashlib
import importlib.util
import io
import json
import os
import subprocess
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from tasks import updater
from tasks.version import VERSION

ROOT = Path(__file__).resolve().parent.parent


def _env(tmp, channel="branch"):
    return mock.patch.dict(os.environ, {
        "MYRA_DATA_DIR": str(Path(tmp) / "dados"),
        "MYRA_UPDATE_REPO": "dono/myra", "MYRA_UPDATE_BRANCH": "main",
        "MYRA_UPDATE_CHANNEL": channel})


def _write(root, files):
    for rel, content in files.items():
        path = Path(root) / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            path.write_bytes(content)
        else:
            path.write_text(content, encoding="utf-8")


def _zip_bytes(top, files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for rel, content in files.items():
            zf.writestr(f"{top}/{rel}", content)
    return buf.getvalue()


def _download_factory(payload, captured=None):
    def download(url, dest):
        if captured is not None:
            captured.append(url)
        Path(dest).write_bytes(payload)
        return hashlib.sha256(payload).hexdigest()
    return download


def _release_fetch(payload, version="9.9.9", digest=True):
    def fetch(url):
        if "releases/latest" in url:
            asset = {"name": "myra.zip",
                     "browser_download_url": "https://example.invalid/myra.zip"}
            if digest:
                asset["digest"] = "sha256:" + hashlib.sha256(payload).hexdigest()
            return {"tag_name": f"v{version}", "name": f"Myra {version}",
                    "zipball_url": "https://example.invalid/zipball",
                    "assets": [asset], "body": "novidades"}
        raise RuntimeError("sem ref neste teste")
    return fetch


def _branch_fetch(sha):
    def fetch(url):
        if "/branches/" in url:
            return {"commit": {"sha": sha, "commit": {"message": "novo"}}}
        raise RuntimeError("sem release neste teste")
    return fetch


def _git(root, *args):
    subprocess.run(["git", "-C", str(root), *args], check=True,
                   capture_output=True)


def _init_repo(root, files):
    root.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    _write(root, files)
    _git(root, "add", ".")
    _git(root, "-c", "user.email=a@b.c", "-c", "user.name=t",
         "commit", "-qm", "init")
    _git(root, "branch", "-M", "main")
    return subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"],
                          capture_output=True, text=True,
                          check=True).stdout.strip()


class AllowlistTests(unittest.TestCase):
    def test_so_dados_config_segredos_sao_preservados(self):
        for rel in (".env", ".env.local", "config/oauth_apps.json",
                    "workspace/projeto.txt", "notes.txt", "logs/myra.log",
                    "data/estado.json", "venv/lib/x.py", ".git/HEAD",
                    "chrome_profile/Default/Cookies", "meu_token.txt",
                    "chave.key", "cert.pem", "estado.sqlite3",
                    ".telegram_session"):
            self.assertTrue(updater._is_user_path(rel), rel)
        for rel in ("agent.py", "obsoleto_raiz.py", "tasks/updater.py",
                    "tasks/credentials_vault.py", "src/credentials-ui.js",
                    ".env.example", "src/desktop.html", "config/modelo.txt",
                    "requirements.txt", "scripts/finalizar_atualizacao.ps1"):
            self.assertFalse(updater._is_user_path(rel), rel)
            self.assertTrue(updater._is_code_path(rel), rel)


class SubstituicaoTotalTests(unittest.TestCase):
    def test_alterado_novo_apagado_cache_e_preservados(self):
        with tempfile.TemporaryDirectory() as tmp, _env(tmp, "release"):
            root = Path(tmp) / "instalacao"
            _write(root, {
                "agent.py": "# velho\n",
                "tasks/version.py": f'VERSION = "{VERSION}"\n',
                "src/desktop.html": "<html>velha</html>",
                "obsoleto_raiz.py": "apagar\n",
                "pasta_velha/x.py": "apagar\n",
                "tasks/__pycache__/updater.cpython.pyc": b"velho",
                ".env": "CHAVE_DO_DONO=1\n",
                "config/oauth_apps.json": '{"local": true}',
                "workspace/projeto.txt": "meu projeto",
                "notes.txt": "notas",
                "logs/myra.log": "log",
                "data/estado.json": "{}",
                "venv/lib.py": "venv",
                "meu_token.txt": "segredo",
            })
            dados = Path(tmp) / "dados"
            _write(dados, {
                "EBWebView/Default/Cache/cache.bin": "ui velha",
                "EBWebView/Default/Code Cache/code.bin": "ui velha",
                "EBWebView/Default/Service Worker/CacheStorage/sw.bin": "x",
                "EBWebView/Default/Local Storage/leveldb/dados": "guardar",
            })
            alvo = {
                "agent.py": "# novo\n",
                "tasks/version.py": 'VERSION = "9.9.9"\n',
                "src/desktop.html": "<html>nova</html>",
                "novo_modulo.py": "novo\n",
                "config/oauth_apps.json": '{"local": false}',
                ".env": "nao-deve-sobrescrever\n",
            }
            payload = _zip_bytes("myra-9.9.9", alvo)
            result = updater.apply(
                True, fetch_json=_release_fetch(payload),
                download=_download_factory(payload), root=root)
            self.assertEqual(result["state"], "applied", result)
            # Alterado + novo iguais ao alvo, hash a hash.
            for rel in ("agent.py", "tasks/version.py", "src/desktop.html",
                        "novo_modulo.py"):
                self.assertEqual((root / rel).read_text(), alvo[rel], rel)
            manifest = {rel: ("sha256", hashlib.sha256(
                alvo[rel].encode()).hexdigest())
                for rel in alvo if updater._is_code_path(rel)}
            self.assertEqual(result["manifest_hash"],
                             updater._manifest_hash(manifest))
            stored = json.loads((dados / "update-manifest.json").read_text())
            self.assertEqual(stored["manifest_hash"], result["manifest_hash"])
            self.assertEqual(
                updater._divergence_total(updater._local_divergence(root)), 0)
            # Apagado/obsoleto fora: raiz, pasta velha e bytecode.
            self.assertFalse((root / "obsoleto_raiz.py").exists())
            self.assertFalse((root / "pasta_velha").exists())
            self.assertFalse((root / "tasks" / "__pycache__").exists())
            # Dados/config/segredos intactos.
            self.assertEqual((root / ".env").read_text(), "CHAVE_DO_DONO=1\n")
            self.assertEqual((root / "config" / "oauth_apps.json").read_text(),
                             '{"local": true}')
            self.assertEqual((root / "workspace" / "projeto.txt").read_text(),
                             "meu projeto")
            self.assertEqual((root / "notes.txt").read_text(), "notas")
            self.assertEqual((root / "venv" / "lib.py").read_text(), "venv")
            self.assertEqual((root / "meu_token.txt").read_text(), "segredo")
            # Cache velha invalidada; Local Storage (dados) preservado.
            self.assertFalse((dados / "EBWebView/Default/Cache").exists())
            self.assertFalse((dados / "EBWebView/Default/Code Cache").exists())
            self.assertFalse((dados / "EBWebView/Default/Service Worker"
                              / "CacheStorage").exists())
            self.assertTrue((dados / "EBWebView/Default/Local Storage"
                             / "leveldb/dados").exists())
            marker = json.loads((dados / "ui-cache-invalidated.json").read_text())
            self.assertEqual(marker["manifest_hash"], result["manifest_hash"])

    def test_sha_errado_recusado_sem_tocar(self):
        with tempfile.TemporaryDirectory() as tmp, _env(tmp, "branch"):
            root = Path(tmp) / "instalacao"
            _write(root, {"agent.py": "# velho\n",
                          "tasks/version.py": f'VERSION = "{VERSION}"\n'})
            sha = "a" * 40
            payload = _zip_bytes("myra-" + "b" * 40, {
                "agent.py": "# de outro commit\n",
                "tasks/version.py": 'VERSION = "9.9.9"\n'})
            urls = []
            with mock.patch.object(updater, "_remote_branch_sha",
                                   return_value=sha):
                result = updater.apply(
                    True, fetch_json=_branch_fetch(sha),
                    fetch_text=lambda url: 'VERSION = "9.9.9"\n',
                    download=_download_factory(payload, urls), root=root)
            self.assertEqual(result["state"], "error", result)
            self.assertIn("SHA", result["message"])
            self.assertEqual((root / "agent.py").read_text(), "# velho\n")
            self.assertTrue(urls and urls[0].endswith("/zip/" + sha), urls)

    def test_release_sem_digest_nem_sha_recusada(self):
        with tempfile.TemporaryDirectory() as tmp, _env(tmp, "release"):
            root = Path(tmp) / "instalacao"
            _write(root, {"agent.py": "# velho\n"})
            payload = _zip_bytes("myra-9.9.9", {
                "agent.py": "# novo\n",
                "tasks/version.py": 'VERSION = "9.9.9"\n'})
            result = updater.apply(
                True, fetch_json=_release_fetch(payload, digest=False),
                download=_download_factory(payload), root=root)
            self.assertEqual(result["state"], "error", result)
            self.assertIn("digest", result["message"])
            self.assertEqual((root / "agent.py").read_text(), "# velho\n")


    def test_logo_fixo_versionado_instala_byte_a_byte(self):
        # Sem gerador de logo no alvo: logo fixo do repo e codigo do
        # manifest, instalado e verificado como qualquer ficheiro.
        with tempfile.TemporaryDirectory() as tmp, _env(tmp, "release"):
            root = Path(tmp) / "instalacao"
            _write(root, {"agent.py": "# velho\n",
                          "src/assets/myra-logo.png": b"logo-velho"})
            payload = _zip_bytes("myra-9.9.9", {
                "agent.py": "# novo\n",
                "tasks/version.py": 'VERSION = "9.9.9"\n',
                "src/assets/myra-logo.png": b"logo-fixo-oficial",
                "src/desktop.html": "<html>nova</html>"})
            result = updater.apply(
                True, fetch_json=_release_fetch(payload),
                download=_download_factory(payload), root=root)
            self.assertEqual(result["state"], "applied", result)
            self.assertEqual(result["icons"], "fixed-logo-in-manifest")
            self.assertEqual((root / "src/assets/myra-logo.png").read_bytes(),
                             b"logo-fixo-oficial")


class MesmaVersaoReparacaoTests(unittest.TestCase):
    def test_mesma_versao_divergente_reparada(self):
        with tempfile.TemporaryDirectory() as tmp, _env(tmp, "branch"):
            root = Path(tmp) / "repo"
            sha = _init_repo(root, {
                "agent.py": "x=1\n",
                "tasks/version.py": f'VERSION = "{VERSION}"\n',
                "src/desktop.html": "<html>alvo</html>",
                "src-tauri/Cargo.toml": "[package]\nname='myra'\n",
            })
            # Instalada misturada: alterado, ausente, untracked, exe velho.
            (root / "agent.py").write_text("x=velho-misturado\n")
            (root / "src" / "desktop.html").unlink()
            (root / "obsoleto_untracked.py").write_text("velho\n")
            exe = root / "src-tauri/target/debug/myra-widget"
            exe.parent.mkdir(parents=True)
            exe.write_bytes(b"exe-velho")
            velho = time.time() - 86400 * 3
            os.utime(exe, (velho, velho))
            with mock.patch.object(updater, "_remote_branch_sha",
                                   return_value=sha):
                info = updater.check(
                    fetch_json=_branch_fetch(sha), root=root,
                    fetch_text=lambda url: f'VERSION = "{VERSION}"\n')
                self.assertTrue(info["update_available"], info)
                self.assertTrue(info["repair"], info)
                div = info["divergence"]
                self.assertIn("alterados", div)
                self.assertIn("ausentes", div)
                self.assertIn("obsoletos", div)
                self.assertIn("interface", div)

                def rebuild(r):
                    alvo = Path(r) / "src-tauri/target/debug/myra-widget"
                    alvo.parent.mkdir(parents=True, exist_ok=True)
                    alvo.write_bytes(b"exe-novo"); alvo.with_suffix(".exe").write_bytes(b"exe-novo")
                    return {"frontend_rebuild": "built"}

                result = updater.apply(
                    True, fetch_json=_branch_fetch(sha),
                    fetch_text=lambda url: f'VERSION = "{VERSION}"\n',
                    root=root, rebuild_runner=rebuild)
            self.assertEqual(result["state"], "applied", result)
            self.assertEqual((root / "agent.py").read_text(), "x=1\n")
            self.assertEqual((root / "src/desktop.html").read_text(),
                             "<html>alvo</html>")
            self.assertFalse((root / "obsoleto_untracked.py").exists())
            self.assertEqual(exe.read_bytes(), b"exe-novo")
            stash = subprocess.run(["git", "-C", str(root), "stash", "list"],
                                   capture_output=True, text=True).stdout
            self.assertIn("myra-update-backup-", stash)

    def test_mesma_versao_limpa_e_mais_recente_com_prova(self):
        with tempfile.TemporaryDirectory() as tmp, _env(tmp, "branch"):
            root = Path(tmp) / "repo"
            sha = _init_repo(root, {
                "agent.py": "x=1\n",
                "tasks/version.py": f'VERSION = "{VERSION}"\n',
            })
            with mock.patch.object(updater, "_remote_branch_sha",
                                   return_value=sha):
                info = updater.check(
                    fetch_json=_branch_fetch(sha), root=root,
                    fetch_text=lambda url: f'VERSION = "{VERSION}"\n')
            self.assertFalse(info["update_available"], info)
            self.assertEqual(info["state"], "up_to_date")
            self.assertIn("manifest", info["message"])

    def test_empate_release_branch_nao_esconde_branch(self):
        with tempfile.TemporaryDirectory() as tmp, _env(tmp, "auto"):
            root = Path(tmp) / "repo"
            _init_repo(root, {
                "agent.py": "x=1\n",
                "tasks/version.py": f'VERSION = "{VERSION}"\n',
            })
            sha = "f" * 40

            def fetch(url):
                if "releases/latest" in url:
                    return {"tag_name": f"v{VERSION}", "assets": [],
                            "zipball_url": "https://example.invalid/z"}
                if "/branches/" in url:
                    return {"commit": {"sha": sha}}
                raise RuntimeError("sem ref")

            with mock.patch.object(updater, "_remote_branch_sha",
                                   return_value=sha):
                info = updater.check(
                    fetch_json=fetch, root=root,
                    fetch_text=lambda url: f'VERSION = "{VERSION}"\n')
            self.assertTrue(info["update_available"], info)
            self.assertEqual(info["latest"]["kind"], "branch")
            self.assertEqual(info["latest"]["sha"], sha)


class GitTotalTests(unittest.TestCase):
    def test_git_remove_untracked_e_apagados(self):
        with tempfile.TemporaryDirectory() as tmp, _env(tmp, "branch"):
            bare = Path(tmp) / "remote.git"
            subprocess.run(["git", "init", "-q", "--bare", str(bare)],
                           check=True)
            seed = Path(tmp) / "seed"
            _init_repo(seed, {
                "agent.py": "x=1\n",
                "tasks/version.py": f'VERSION = "{VERSION}"\n',
                "apagado.py": "sai na nova\n",
            })
            _git(seed, "push", "-q", str(bare), "main")
            subprocess.run(["git", "-C", str(bare), "symbolic-ref", "HEAD",
                            "refs/heads/main"], check=True)
            root = Path(tmp) / "repo"
            subprocess.run(["git", "clone", "-q", str(bare), str(root)],
                           check=True)
            (seed / "agent.py").write_text("x=2\n")
            (seed / "novo.py").write_text("novo\n")
            (seed / "tasks" / "version.py").write_text(
                'VERSION = "9.9.9"\n')
            (seed / "apagado.py").unlink()
            _git(seed, "add", "-A")
            _git(seed, "-c", "user.email=a@b.c", "-c", "user.name=t",
                 "commit", "-qm", "nova")
            _git(seed, "push", "-q", str(bare), "main")
            sha = subprocess.run(["git", "-C", str(seed), "rev-parse", "HEAD"],
                                 capture_output=True, text=True,
                                 check=True).stdout.strip()
            (root / "untracked_velho.py").write_text("obsoleto\n")
            (root / ".env").write_text("SEGREDO=1\n")
            with mock.patch.object(updater, "_remote_branch_sha",
                                   return_value=sha):
                result = updater.apply(
                    True, fetch_json=_branch_fetch(sha),
                    fetch_text=lambda url: 'VERSION = "9.9.9"\n', root=root)
            self.assertEqual(result["state"], "applied", result)
            self.assertEqual((root / "agent.py").read_text(), "x=2\n")
            self.assertTrue((root / "novo.py").exists())
            self.assertFalse((root / "apagado.py").exists())
            self.assertFalse((root / "untracked_velho.py").exists())
            self.assertEqual((root / ".env").read_text(), "SEGREDO=1\n")
            head = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"],
                                  capture_output=True, text=True).stdout.strip()
            self.assertEqual(head, sha)


class RollbackTests(unittest.TestCase):
    def test_falha_dependencias_reverte_tudo(self):
        with tempfile.TemporaryDirectory() as tmp, _env(tmp, "release"):
            root = Path(tmp) / "instalacao"
            _write(root, {
                "agent.py": "# velho\n",
                "tasks/version.py": f'VERSION = "{VERSION}"\n',
                "velho.py": "fica no rollback\n",
                "requirements/requirements-core.txt": "fastapi==1\n",
                ".env": "SEGREDO=1\n",
            })
            payload = _zip_bytes("myra-9.9.9", {
                "agent.py": "# novo\n",
                "tasks/version.py": 'VERSION = "9.9.9"\n',
                "requirements/requirements-core.txt": "fastapi==2\n",
            })

            class R:
                returncode = 1
                stderr = "pip boom"
                stdout = ""

            result = updater.apply(
                True, fetch_json=_release_fetch(payload),
                download=_download_factory(payload), root=root,
                pip_runner=lambda cmd: R())
            self.assertEqual(result["state"], "error", result)
            self.assertIn("revertida", result["message"])
            self.assertEqual((root / "agent.py").read_text(), "# velho\n")
            self.assertEqual((root / "velho.py").read_text(),
                             "fica no rollback\n")
            self.assertEqual(
                (root / "requirements/requirements-core.txt").read_text(),
                "fastapi==1\n")
            self.assertEqual((root / ".env").read_text(), "SEGREDO=1\n")

    def test_falha_rebuild_reverte_codigo_e_exe(self):
        with tempfile.TemporaryDirectory() as tmp, _env(tmp, "release"):
            root = Path(tmp) / "instalacao"
            _write(root, {
                "agent.py": "# velho\n",
                "tasks/version.py": f'VERSION = "{VERSION}"\n',
                "src/desktop.html": "<html>velha</html>",
                "src-tauri/Cargo.toml": "[package]\n",
                "src-tauri/target/debug/myra-widget": b"exe-velho",
            })
            payload = _zip_bytes("myra-9.9.9", {
                "agent.py": "# novo\n",
                "tasks/version.py": 'VERSION = "9.9.9"\n',
                "src/desktop.html": "<html>nova</html>",
                "src-tauri/Cargo.toml": "[package]\n",
            })

            def rebuild(r):
                raise RuntimeError("cargo boom")

            result = updater.apply(
                True, fetch_json=_release_fetch(payload),
                download=_download_factory(payload), root=root,
                rebuild_runner=rebuild)
            self.assertEqual(result["state"], "error", result)
            self.assertEqual((root / "agent.py").read_text(), "# velho\n")
            self.assertEqual((root / "src/desktop.html").read_text(),
                             "<html>velha</html>")
            self.assertEqual(
                (root / "src-tauri/target/debug/myra-widget").read_bytes(),
                b"exe-velho")

    def test_rollback_standalone_sem_imports_da_app(self):
        spec = importlib.util.spec_from_file_location(
            "rollback_atualizacao",
            ROOT / "scripts" / "rollback_atualizacao.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as tmp, _env(tmp, "release"):
            root = Path(tmp) / "instalacao"
            _write(root, {"agent.py": "# velho\n", ".env": "S=1\n"})
            backup = updater._backup_code(root)
            _write(root, {"agent.py": "# novo partido\n",
                          "obsoleto.py": "x\n"})
            module.rollback(root, backup)
            self.assertEqual((root / "agent.py").read_text(), "# velho\n")
            self.assertFalse((root / "obsoleto.py").exists())
            self.assertEqual((root / ".env").read_text(), "S=1\n")


class DependenciasTests(unittest.TestCase):
    def test_requirements_mudaram_instala_iguais_verifica(self):
        with tempfile.TemporaryDirectory() as tmp, _env(tmp, "release"):
            root = Path(tmp) / "instalacao"
            _write(root, {"requirements/requirements-core.txt": "fastapi==1\n"})
            calls = []

            class R:
                returncode = 0
                stderr = ""
                stdout = ""

            def pip(cmd):
                calls.append(cmd)
                return R()

            before = updater._requirements_hash(root)
            dados = Path(tmp) / "dados"
            dados.mkdir(parents=True, exist_ok=True)
            (dados / "update-manifest.json").write_text(json.dumps(
                {"requirements_hash": before, "files": {}}))
            result = updater._update_dependencies(root, before, pip_runner=pip)
            self.assertEqual(result["dependencies"], "verified-unchanged")
            self.assertEqual(calls, [])
            (root / "requirements/requirements-core.txt").write_text(
                "fastapi==2\n")
            result = updater._update_dependencies(root, before, pip_runner=pip)
            self.assertEqual(result["dependencies"], "installed-verified")
            self.assertTrue(any("install" in c for c in calls))
            self.assertTrue(any("check" in c for c in calls))


class WindowsRebuildTests(unittest.TestCase):
    def test_applied_so_com_marcador_do_finalizador(self):
        with tempfile.TemporaryDirectory() as tmp, _env(tmp, "release"):
            root = Path(tmp) / "instalacao"
            _write(root, {
                "agent.py": "# velho\n",
                "tasks/version.py": f'VERSION = "{VERSION}"\n',
                "src/desktop.html": "<html>velha</html>",
                "src-tauri/Cargo.toml": "[package]\n",
                "src-tauri/target/debug/myra-widget.exe": b"exe-velho",
            })
            payload = _zip_bytes("myra-9.9.9", {
                "agent.py": "# novo\n",
                "tasks/version.py": 'VERSION = "9.9.9"\n',
                "src/desktop.html": "<html>nova</html>",
                "src-tauri/Cargo.toml": "[package]\n",
                "scripts/finalizar_atualizacao.ps1": "# finalizador\n",
                "scripts/rollback_atualizacao.py": "# rollback\n",
            })
            commands = []
            result = updater.apply(
                True, fetch_json=_release_fetch(payload),
                download=_download_factory(payload), root=root,
                platform_name="nt",
                schedule_runner=lambda cmd: commands.append(cmd))
            # Agendado NÃO é aplicado.
            self.assertEqual(result["state"], "rebuilding", result)
            self.assertFalse(result["restart_required"])
            self.assertTrue(commands and "Hidden" in commands[0])
            self.assertTrue(any("finalizar_atualizacao" in str(c)
                                for c in commands[0]))
            dados = Path(tmp) / "dados"
            pending = json.loads((dados / "update-pending.json").read_text())
            self.assertEqual(pending["manifest_hash"],
                             result["manifest_hash"])
            self.assertTrue(Path(pending["backup"]).is_dir())
            # Finalizador confirma: exe novo presente com o hash.
            exe = root / "src-tauri/target/debug/myra-widget.exe"
            exe.parent.mkdir(parents=True, exist_ok=True)
            exe.write_bytes(b"exe-novo-verificado")
            (dados / "update-result.json").write_text(json.dumps({
                "state": "applied",
                "manifest_hash": result["manifest_hash"],
                "exe_path": str(exe),
                "exe_sha256": hashlib.sha256(
                    b"exe-novo-verificado").hexdigest()}))
            estado = updater.status()
            self.assertEqual(estado["state"], "applied", estado)
            # Marcador de erro (rollback do finalizador) vira erro honesto.
            updater._save_state({**result, "state": "rebuilding"})
            (dados / "update-result.json").write_text(json.dumps({
                "state": "error", "manifest_hash": result["manifest_hash"],
                "error": "cargo falhou (rollback concluido)"}))
            estado = updater.status()
            self.assertEqual(estado["state"], "error", estado)
            self.assertTrue(estado["update_available"])


if __name__ == "__main__":
    unittest.main()
