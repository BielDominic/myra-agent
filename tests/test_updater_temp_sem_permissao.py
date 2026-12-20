# -*- coding: utf-8 -*-
"""Foto 0.26.49: update falhou Permission denied em pytest-tmp.

Temporario de teste bloqueado nao e codigo: nao entra em manifest,
backup, stash nem verificacao, e erro de update mostra mensagem
simples (detalhe tecnico fica interno).
"""
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tasks import updater

ROOT = Path(__file__).resolve().parent.parent


class TempSemPermissaoTests(unittest.TestCase):
    def test_pytest_tmp_ignorado_em_tudo(self):
        for rel in ("pytest-tmp/test_allowlist_de_ambiente_naocurrent/x",
                    "pytest-123/test_a/y", ".pytest_cache/v/cache"):
            self.assertTrue(updater._is_generated_path(rel), rel)
            self.assertFalse(updater._is_code_path(rel), rel)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "MYRA-preview-0.26.49"
            (root / "pytest-tmp" / "test_x").mkdir(parents=True)
            (root / "pytest-tmp" / "test_x" / "bloqueado").write_text("x")
            (root / "agent.py").write_text("# codigo\n")
            files = list(updater._walk_code_files(root))
            self.assertEqual(files, ["agent.py"])
            with mock.patch.dict(os.environ,
                                 {"MYRA_DATA_DIR": str(Path(tmp) / "dados")}):
                backup = updater._backup_code(root)
            self.assertTrue((backup / "agent.py").is_file())
            self.assertFalse((backup / "pytest-tmp").exists())
            # Pasta original intocada (ignorar != apagar).
            self.assertTrue(
                (root / "pytest-tmp" / "test_x" / "bloqueado").is_file())

    def test_mensagem_simples_sem_detalhe_tecnico(self):
        footer = (ROOT / "src" / "update-footer.js").read_text(
            encoding="utf-8")
        self.assertIn("Não consegui atualizar agora — toque em "
                      "Tentar de novo", footer)
        self.assertNotIn("err.message", footer.split(
            'case "error"')[1].split("case ")[0])
        source = (ROOT / "tasks" / "updater.py").read_text(
            encoding="utf-8")
        self.assertIn('"error_detail"', source)
        self.assertNotIn('f"Atualização falhou ({rollback_note}): {exc}"',
                         source)


if __name__ == "__main__":
    unittest.main()
