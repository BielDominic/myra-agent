# -*- coding: utf-8 -*-
"""Update/rollback endurecidos: zip-slip por prefixo irmão, árvore
suja não é apagada pelo rollback e backup não colide no mesmo segundo.
"""
import os
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from tasks import updater


def _env(tmp):
    return mock.patch.dict(os.environ, {
        "MYRA_DATA_DIR": tmp, "MYRA_UPDATE_REPO": "dono/myra",
        "MYRA_UPDATE_BRANCH": "main", "MYRA_UPDATE_CHANNEL": "branch"})


def _fetch_branch(url):
    return {"commit": {"sha": "f" * 40,
                       "commit": {"message": "novo"}}}


def _init_repo(root):
    root.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    (root / "agent.py").write_text("x=1\n")
    # Logo fixa versionada faz parte do repo/pacote (sem gerador)
    (root / "src" / "assets").mkdir(parents=True)
    (root / "src" / "assets" / "myra-logo.png").write_bytes(b"logo-fixa")
    subprocess.run(["git", "-C", str(root), "add", "."], check=True)
    subprocess.run(["git", "-C", str(root), "-c", "user.email=a@b.c",
                    "-c", "user.name=t", "commit", "-qm", "init"],
                   check=True)


class UpdaterHardeningTests(unittest.TestCase):
    def test_zip_slip_sibling_prefix_rejected(self):
        # "../update-staging-evil/x" tem o prefixo textual do staging
        # (.../update-staging) mas está fora dele: startswith aceitava.
        with tempfile.TemporaryDirectory() as tmp, _env(tmp):
            root = Path(tmp) / "repo"
            root.mkdir()
            (root / "agent.py").write_text("old\n")
            zip_path = Path(tmp) / "evil.zip"
            with zipfile.ZipFile(zip_path, "w") as zf:
                zf.writestr("myra/agent.py", "new\n")
                zf.writestr("../update-staging-evil/pwn.txt", "pwn")
            with self.assertRaisesRegex(ValueError, "fora do destino"):
                updater._apply_zip(zip_path, root)
            self.assertEqual((root / "agent.py").read_text(), "old\n")
            self.assertFalse(
                (Path(tmp) / "update-staging-evil").exists())

    def test_dirty_tree_old_version_updates_and_preserves_local(self):
        # Ponta a ponta (bug 0.26.24): arvore suja por icones gerados
        # abortava e revertia. Agora preserva em stash/patch e aplica.
        with tempfile.TemporaryDirectory() as tmp, _env(tmp):
            bare = Path(tmp) / "remote.git"
            subprocess.run(["git", "init", "-q", "--bare", str(bare)],
                           check=True)
            seed = Path(tmp) / "seed"
            _init_repo(seed)
            (seed / "tasks").mkdir()
            (seed / "tasks" / "version.py").write_text(
                'VERSION = "0.26.24"\n')
            subprocess.run(["git", "-C", str(seed), "add", "."], check=True)
            subprocess.run(["git", "-C", str(seed), "-c",
                            "user.email=a@b.c", "-c", "user.name=t",
                            "commit", "-qm", "old"], check=True)
            subprocess.run(["git", "-C", str(seed), "branch", "-M", "main"],
                           check=True)
            subprocess.run(["git", "-C", str(seed), "push", "-q",
                            str(bare), "main"], check=True)
            subprocess.run(["git", "-C", str(bare), "symbolic-ref",
                            "HEAD", "refs/heads/main"], check=True)
            root = Path(tmp) / "repo"
            subprocess.run(["git", "clone", "-q", str(bare), str(root)],
                           check=True)
            # nova versao no remoto
            (seed / "tasks" / "version.py").write_text(
                'VERSION = "0.26.35"\n')
            (seed / "agent.py").write_text("x=2\n")
            subprocess.run(["git", "-C", str(seed), "add", "."], check=True)
            subprocess.run(["git", "-C", str(seed), "-c",
                            "user.email=a@b.c", "-c", "user.name=t",
                            "commit", "-qm", "new"], check=True)
            subprocess.run(["git", "-C", str(seed), "push", "-q",
                            str(bare), "main"], check=True)
            # sujeira local rastreada (icone gerado/Cargo.lock simulado)
            (root / "agent.py").write_text("icone gerado local\n")
            remote_sha = subprocess.run(
                ["git", "-C", str(seed), "rev-parse", "HEAD"],
                capture_output=True, text=True, check=True).stdout.strip()
            def fetch_real(url):
                return {"commit": {"sha": remote_sha,
                                   "commit": {"message": "novo"}}}
            result = updater.apply(True, fetch_json=fetch_real,
                                   root=root)
            self.assertEqual(result["state"], "applied", result)
            self.assertTrue(result["restart_required"])
            self.assertIn("0.26.35",
                          (root / "tasks" / "version.py").read_text())
            self.assertEqual((root / "agent.py").read_text(), "x=2\n")
            stash = subprocess.run(
                ["git", "-C", str(root), "stash", "list"],
                capture_output=True, text=True).stdout
            self.assertIn("myra-update-backup-", stash)
            patches = list(Path(tmp).glob("myra-update-backup-*.patch"))
            self.assertTrue(patches)
            self.assertIn("icone gerado local",
                          patches[0].read_text(errors="replace"))

    def test_diverged_local_falls_back_to_zip_with_rollback_backup(self):
        with tempfile.TemporaryDirectory() as tmp, _env(tmp):
            root = Path(tmp) / "repo"
            _init_repo(root)
            (root / "tasks").mkdir()
            (root / "tasks" / "version.py").write_text(
                'VERSION = "0.26.24"\n')
            subprocess.run(["git", "-C", str(root), "add", "."], check=True)
            subprocess.run(["git", "-C", str(root), "-c",
                            "user.email=a@b.c", "-c", "user.name=t",
                            "commit", "-qm", "local divergente"], check=True)
            subprocess.run(["git", "-C", str(root), "branch", "-M", "main"],
                           check=True)
            # origin aponta p/ repo sem relacao: ff impossivel
            outro = Path(tmp) / "outro"
            _init_repo(outro)
            subprocess.run(["git", "-C", str(root), "remote", "add",
                            "origin", str(outro)], check=True)

            def download(url, dest):
                with zipfile.ZipFile(dest, "w") as zf:
                    # Pasta raiz do codeload por SHA fixo: repo-<sha>.
                    zf.writestr("myra-" + "f" * 40 + "/agent.py", "x=9\n")
                    zf.writestr("myra-" + "f" * 40 + "/src/assets/myra-logo.png", b"logo-fixa")
                    zf.writestr("myra-" + "f" * 40 + "/tasks/version.py",
                                'VERSION = "0.26.35"\n')
                return "0" * 64

            result = updater.apply(True, fetch_json=_fetch_branch,
                                   root=root, download=download)
            self.assertEqual(result["state"], "applied", result)
            self.assertEqual((root / "agent.py").read_text(), "x=9\n")
            self.assertTrue(list((Path(tmp) / "update-backup").iterdir()))

    def test_backup_dir_unique_within_same_second(self):
        with tempfile.TemporaryDirectory() as tmp, _env(tmp):
            root = Path(tmp) / "repo"
            root.mkdir()
            (root / "agent.py").write_text("x=1\n")
            first = updater._backup_code(root)
            second = updater._backup_code(root)
            self.assertNotEqual(first, second)
            self.assertTrue((first / "agent.py").exists())
            self.assertTrue((second / "agent.py").exists())


if __name__ == "__main__":
    unittest.main()


class SemverTests(unittest.TestCase):
    def test_downgrade_is_not_offered(self):
        self.assertFalse(updater._is_newer("0.1.9", "0.2.0"))
        self.assertFalse(updater._is_newer("0.2.0", "0.2.0"))
        self.assertTrue(updater._is_newer("v0.2.1", "0.2.0"))
        self.assertTrue(updater._is_newer("1.0.0", "0.9.9"))
