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

    def test_dirty_tree_aborts_branch_update_without_touching_files(self):
        with tempfile.TemporaryDirectory() as tmp, _env(tmp):
            root = Path(tmp) / "repo"
            _init_repo(root)
            (root / "agent.py").write_text("alteracao local do usuario\n")
            calls = []

            def runner(cmd):
                calls.append(cmd)
                raise AssertionError("não devia buscar/aplicar nada")

            result = updater.apply(True, fetch_json=_fetch_branch,
                                   root=root, runner=runner)
            self.assertEqual(result["state"], "error")
            self.assertIn("não commitadas", result["message"])
            self.assertEqual(calls, [])
            self.assertEqual((root / "agent.py").read_text(),
                             "alteracao local do usuario\n")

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
