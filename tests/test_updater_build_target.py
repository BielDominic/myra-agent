# -*- coding: utf-8 -*-
"""Relato Windows 2026-12-20: update 0.26.49 lento no backup porque a
previa contem milhares de ficheiros em build-target (artefatos do
build) e o updater tratava-os como codigo a preservar.

build-target e gerado, igual pytest-*: fora de manifest, backup,
verificacao e remocao -- mas nunca apagado. Codigo normal continua
no backup e nomes parecidos nao sao excluidos.
"""
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tasks import updater


class BuildTargetTests(unittest.TestCase):
    def test_build_target_gerado_sem_exclusao_ampla(self):
        for rel in ("build-target/debug/deps/libx.rlib",
                    "build-target/release/myra-widget.exe",
                    "src-tauri/build-target/debug/incremental/x.o",
                    "Build-Target/debug/x"):
            self.assertTrue(updater._is_generated_path(rel), rel)
            self.assertFalse(updater._is_code_path(rel), rel)
        # Sem inventar exclusoes amplas: codigo com nome parecido fica.
        for rel in ("agent.py", "build/main.py",
                    "src/build-target-helper.py",
                    "my-build-target/notas.py",
                    "build-targets/lista.py"):
            self.assertTrue(updater._is_code_path(rel), rel)

    def test_muitos_ficheiros_fora_do_backup_e_codigo_dentro(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "MYRA-preview"
            # Milhares de artefatos, como na previa do Windows.
            for i in range(2000):
                alvo = root / "build-target" / "debug" / "deps" / f"f{i}.o"
                alvo.parent.mkdir(parents=True, exist_ok=True)
                alvo.write_bytes(b"x" * 64)
            (root / "build-target" / "vazio").mkdir(parents=True)
            (root / "agent.py").write_text("# codigo\n", encoding="utf-8")
            (root / "tasks").mkdir()
            (root / "tasks" / "updater.py").write_text(
                "# codigo\n", encoding="utf-8")

            self.assertEqual(sorted(updater._walk_code_files(root)),
                             ["agent.py", "tasks/updater.py"])
            manifest = updater._manifest_from_tree(root)
            self.assertEqual(sorted(manifest),
                             ["agent.py", "tasks/updater.py"])
            div = updater._verify_manifest(root, manifest)
            self.assertEqual(div, {"alterados": [], "ausentes": [],
                                   "obsoletos": []})

            copias = []
            copy2_real = updater.shutil.copy2

            def copy2_contando(origem, destino, *a, **kw):
                copias.append(str(origem))
                return copy2_real(origem, destino, *a, **kw)

            with mock.patch.dict(os.environ,
                                 {"MYRA_DATA_DIR": str(Path(tmp) / "dados")}), \
                    mock.patch.object(updater.shutil, "copy2",
                                      copy2_contando):
                backup = updater._backup_code(root)
            # So o codigo e copiado: nada de build-target, sem travar
            # a preservar milhares de artefatos.
            self.assertFalse(any("build-target" in c for c in copias),
                             copias)
            self.assertTrue((backup / "agent.py").is_file())
            self.assertTrue((backup / "tasks" / "updater.py").is_file())
            self.assertFalse((backup / "build-target").exists())
            # Pasta original intocada (ignorar != apagar).
            self.assertTrue(
                (root / "build-target" / "debug" / "deps" / "f0.o").is_file())

            # Remocao do codigo tambem nao toca build-target, nem vazio.
            updater._remove_code_tree(root)
            self.assertFalse((root / "agent.py").exists())
            self.assertTrue(
                (root / "build-target" / "debug" / "deps" / "f1999.o")
                .is_file())
            self.assertTrue((root / "build-target" / "vazio").is_dir())


if __name__ == "__main__":
    unittest.main()
