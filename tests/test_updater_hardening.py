# -*- coding: utf-8 -*-
"""Update/rollback endurecidos: zip-slip por prefixo irmão, árvore
suja não é apagada pelo rollback e backup não colide no mesmo segundo.
"""
import hashlib, io, os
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

    def _release(self, files, version="9.9.9"):
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,"w") as zf:
            for rel,content in files.items(): zf.writestr(f"myra-{version}/{rel}",content)
        payload=buf.getvalue(); digest="sha256:"+hashlib.sha256(payload).hexdigest()
        fetch=lambda url: {"tag_name":f"v{version}","assets":[{"name":"myra.zip","browser_download_url":"https://example.invalid/myra.zip","digest":digest}]}
        def download(url,dest): Path(dest).write_bytes(payload); return hashlib.sha256(payload).hexdigest()
        return fetch,download

    def test_dirty_tree_release_updates_and_preserves_local(self):
        with tempfile.TemporaryDirectory() as tmp, _env(tmp):
            root=Path(tmp)/"repo"; _init_repo(root)
            (root/"tasks").mkdir(exist_ok=True); (root/"tasks/version.py").write_text('VERSION="0.26.24"\n')
            subprocess.run(["git","-C",str(root),"add","."],check=True)
            subprocess.run(["git","-C",str(root),"-c","user.email=a@b.c","-c","user.name=t","commit","-qm","old"],check=True)
            (root/"agent.py").write_text("icone gerado local\n")
            fetch,download=self._release({"agent.py":"x=2\n","tasks/version.py":'VERSION="9.9.9"\n',"src/assets/myra-logo.png":b"logo-fixa"})
            result=updater.apply(True,fetch_json=fetch,download=download,root=root)
            self.assertEqual(result["state"],"applied",result); self.assertTrue(result["restart_required"])
            self.assertIn("9.9.9",(root/"tasks/version.py").read_text()); self.assertEqual((root/"agent.py").read_text(),"x=2\n")
            stash=subprocess.run(["git","-C",str(root),"stash","list"],capture_output=True,text=True).stdout
            self.assertIn("myra-update-backup-",stash)
            patches=list(Path(tmp).glob("myra-update-backup-*.patch")); self.assertTrue(patches)
            self.assertIn("icone gerado local",patches[0].read_text(errors="replace"))

    def test_diverged_local_release_zip_with_rollback_backup(self):
        with tempfile.TemporaryDirectory() as tmp, _env(tmp):
            root=Path(tmp)/"repo"; _init_repo(root)
            (root/"tasks").mkdir(exist_ok=True); (root/"tasks/version.py").write_text('VERSION="0.26.24"\n')
            subprocess.run(["git","-C",str(root),"add","."],check=True)
            subprocess.run(["git","-C",str(root),"-c","user.email=a@b.c","-c","user.name=t","commit","-qm","local"],check=True)
            fetch,download=self._release({"agent.py":"x=9\n","src/assets/myra-logo.png":b"logo-fixa","tasks/version.py":'VERSION="9.9.9"\n'})
            result=updater.apply(True,fetch_json=fetch,root=root,download=download)
            self.assertEqual(result["state"],"applied",result); self.assertEqual((root/"agent.py").read_text(),"x=9\n")
            self.assertTrue(list((Path(tmp)/"update-backup").iterdir()))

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
