# -*- coding: utf-8 -*-
"""Limpeza silenciosa pos-atualizacao: so allowlist, rollback recente
mantido, dados/config/chaves/workspace intocados, log interno."""
import pathlib
import tempfile
import unittest

from tasks import updater


class CleanupAfterUpdateTest(unittest.TestCase):
    def test_limpa_antigos_preserva_utilizador_e_rollback(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = pathlib.Path(tmp)
            root, dados = base / "app", base / "dados"
            for rel in ("workspace/projeto.txt", "data/memoria.json",
                        "config/oauth_apps.json", ".env",
                        "src-tauri/target/debug/incremental/velho.bin",
                        "src-tauri/target/debug/myra-widget.exe",
                        "src-tauri/target/release/myra.exe",
                        "tasks/__pycache__/x.pyc"):
                p = root / rel; p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(b"x" * 100)
            for rel in ("update-backup/antigo1/codigo.py",
                        "update-backup/antigo2/codigo.py",
                        "update-backup/recente/codigo.py",
                        "update-staging/tmp.py", "update-download.zip",
                        "settings.json", "chave.key"):
                p = dados / rel; p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(b"y" * 200)
            r = updater.cleanup_after_update(
                root, keep_backup=dados / "update-backup/recente",
                data_base=dados)
            self.assertGreater(r["cleanup_freed_bytes"], 0)
            self.assertTrue((dados / "update-backup/recente/codigo.py").exists())
            self.assertFalse((dados / "update-backup/antigo1").exists())
            self.assertFalse((dados / "update-staging").exists())
            self.assertFalse((dados / "update-download.zip").exists())
            self.assertFalse((root / "src-tauri/target/debug/incremental").exists())
            self.assertTrue((root / "src-tauri/target/debug/myra-widget.exe").exists())
            self.assertTrue((root / "src-tauri/target/release/myra.exe").exists())
            for rel in ("workspace/projeto.txt", "data/memoria.json",
                        "config/oauth_apps.json", ".env"):
                self.assertTrue((root / rel).exists(), rel)
            self.assertTrue((dados / "settings.json").exists())
            self.assertTrue((dados / "chave.key").exists())
            self.assertTrue((dados / "update-cleanup.log").exists())

    def test_mensagem_ao_utilizador_nao_mostra_espaco(self):
        fonte = pathlib.Path(updater.__file__).read_text(encoding="utf-8")
        self.assertNotIn("Limpeza liberou", fonte)
        self.assertNotIn("liberou {limpeza", fonte)


if __name__ == "__main__":
    unittest.main()
