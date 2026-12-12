# -*- coding: utf-8 -*-
import hashlib
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "prepare_release", ROOT / "scripts" / "prepare_release.py")
prepare_release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prepare_release)


class PrepareReleaseTests(unittest.TestCase):
    def test_versoes_sincronizadas_no_repo(self):
        self.assertEqual(prepare_release.version_mismatches(), [])

    def test_prepara_notas_manifest_e_checksums_sem_publicar(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            artifacts = base / "artifacts"
            artifacts.mkdir()
            blob = b"myra-fake-artifact"
            (artifacts / "Myra.dmg").write_bytes(blob)
            out = base / "out"
            manifest = prepare_release.prepare(out, artifacts)
            self.assertFalse(manifest["published"])
            self.assertEqual(manifest["tag"],
                             "v" + prepare_release.VERSION)
            self.assertEqual(manifest["artifacts"][0]["sha256"],
                             hashlib.sha256(blob).hexdigest())
            self.assertIn("Myra.dmg",
                          (out / "SHA256SUMS.txt").read_text())
            self.assertTrue((out / "RELEASE-NOTES.md")
                            .read_text(encoding="utf-8")
                            .startswith("# Myra "))
            saved = json.loads((out / "manifest.json")
                               .read_text(encoding="utf-8"))
            self.assertEqual(saved, manifest)

    def test_sem_artefatos_manifest_vazio_honesto(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest = prepare_release.prepare(Path(tmp) / "out")
            self.assertEqual(manifest["artifacts"], [])


if __name__ == "__main__":
    unittest.main()


def test_installer_scripts_derive_version_and_empty_artifacts_fail(tmp_path):
    import scripts.prepare_release as pr
    assert pr.version_mismatches() == []
    empty = tmp_path / "empty"; empty.mkdir()
    try:
        pr.prepare(tmp_path / "out", empty)
        raise AssertionError("devia falhar com artefatos vazios")
    except ValueError as exc:
        assert "vazia" in str(exc)
