# -*- coding: utf-8 -*-
"""Instalador macOS/Linux: scripts, guardas de plataforma, doctor,
requirements por plataforma e guias. Sem tocar num Mac real: a lógica de
plataforma é exercitada com override/mock e dry-run."""
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent


def run_bash(args, env_extra=None):
    env = dict(os.environ)
    env.update(env_extra or {})
    return subprocess.run(["bash"] + args, cwd=ROOT, env=env,
                          capture_output=True, text=True, timeout=60)


@unittest.skipIf(sys.platform == "win32",
                 "scripts macOS/Linux: bash do Windows (WSL) nao e o alvo")
class MacosInstallTests(unittest.TestCase):
    def test_scripts_existem_executaveis_e_sintaxe(self):
        for name in ("setup.sh", "start.sh"):
            path = ROOT / name
            self.assertTrue(path.is_file(), name)
            self.assertTrue(os.access(path, os.X_OK), f"{name} sem bit executável")
            proc = run_bash(["-n", name])
            self.assertEqual(proc.returncode, 0, proc.stderr)
            text = path.read_text(encoding="utf-8")
            self.assertIn("set -euo pipefail", text)
            code = "\n".join(line for line in text.splitlines()
                             if not line.lstrip().startswith("#"))
            self.assertNotIn("powershell", code.lower())
            self.assertNotIn("pywin32", code.lower())

    def test_setup_dry_run_darwin_sem_pacotes_windows(self):
        proc = run_bash(
            ["setup.sh", "--vision", "--audio"],
            {"MYRA_SETUP_DRY_RUN": "1", "MYRA_PLATFORM_OVERRIDE": "Darwin"})
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("requirements-core.txt", proc.stdout)
        self.assertIn("requirements-documents.txt", proc.stdout)
        self.assertIn("requirements-audio.txt", proc.stdout)
        self.assertIn("Acessibilidade", proc.stdout)
        self.assertIn("Gravação de Tela", proc.stdout)
        self.assertNotIn("PyGetWindow", proc.stdout)
        self.assertFalse((ROOT / ".venv").exists() and
                         os.environ.get("MYRA_SETUP_DRY_RUN"),
                         "dry-run não deve criar venv")

    def test_setup_recusa_windows_e_aponta_ps1(self):
        proc = run_bash(["setup.sh"], {"MYRA_PLATFORM_OVERRIDE": "Windows_NT"})
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("setup.ps1", proc.stderr)

    def test_start_sem_venv_orienta_setup(self):
        if (ROOT / ".venv/bin/python").exists():
            self.skipTest(".venv existe nesta máquina")
        proc = run_bash(["start.sh"], {"MYRA_PLATFORM_OVERRIDE": "Darwin"})
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("./setup.sh", proc.stderr)

    def test_requirements_marcadores_plataforma(self):
        for name in ("requirements.txt", "requirements/requirements-vision.txt"):
            text = (ROOT / name).read_text(encoding="utf-8")
            for line in text.splitlines():
                if line.startswith(("PyGetWindow", "keyboard")):
                    self.assertIn("sys_platform == 'win32'", line, f"{name}: {line}")
        for name in ("requirements/requirements-documents.txt",
                     "requirements/requirements-audio.txt"):
            self.assertTrue((ROOT / name).is_file(), name)

    def test_guardas_plataforma_computer(self):
        from computer import controller, windows
        if sys.platform != "win32":
            self.assertEqual(windows.get_windows()["status"], "erro")
            self.assertIn("Windows", windows.get_windows()["result"])
            self.assertEqual(windows.focus_window("x")["status"], "erro")
        # pyautogui indisponível/sem display: erro honesto, sem exceção
        with mock.patch.object(controller, "_load_pyautogui",
                               side_effect=RuntimeError("sem display")):
            result = controller.click(1, 2)
            self.assertEqual(result["status"], "erro")
            self.assertIn("indisponível", result["result"])

    def test_data_dir_macos(self):
        from tasks import local_auth, user_data
        env = {"MYRA_DATA_DIR": "", "LOCALAPPDATA": ""}
        with mock.patch.dict(os.environ, env):
            with mock.patch.object(user_data.sys, "platform", "darwin"):
                self.assertEqual(
                    str(user_data.data_dir()),
                    str(Path.home() / "Library" / "Application Support" / "MYRA"))
            with mock.patch.dict(os.environ, {"MYRA_LOCAL_TOKEN_FILE": ""}):
                with mock.patch.object(local_auth.sys, "platform", "darwin"):
                    self.assertIn("Application Support",
                                  str(local_auth.default_token_file()))

    def test_doctor_sem_rede(self):
        sys.dont_write_bytecode = True
        sys.path.insert(0, str(ROOT / "scripts"))
        try:
            import doctor
        finally:
            sys.path.remove(str(ROOT / "scripts"))
        with mock.patch.dict(os.environ, {"MYRA_DATA_DIR": "/tmp/myra-doctor-test"}):
            report = doctor.diagnose(no_network=True)
        self.assertIn("python", report)
        self.assertIn("opcionais", report)
        notes = "\n".join(doctor.platform_notes("Darwin"))
        for term in ("Microfone", "Acessibilidade", "Gravação de Tela",
                     "quarantine", "Application Support"):
            self.assertIn(term, notes)

    def test_guias_mac_pt_en_e_ci_documentado(self):
        for name in ("docs/MACOS.md", "docs/MACOS.en.md"):
            text = (ROOT / name).read_text(encoding="utf-8")
            for term in ("setup.sh", "Gatekeeper", "quarantine", "Ollama",
                         "Application Support"):
                self.assertIn(term, text, f"{name}: {term}")
        ci = (ROOT / "docs/ci/macos-workflow.yml").read_text(encoding="utf-8")
        self.assertIn("macos-latest", ci)
        self.assertIn("403", ci)  # por que não está em .github/workflows


def test_windows_sem_pygetwindow_erro_honesto_sem_crash():
    # Venv limpo (requirements-test) no Windows nao tem pygetwindow:
    # importar computer.windows/agent nao pode rebentar na coleta.
    from unittest import mock
    from computer import windows
    with mock.patch.object(windows, "IS_WINDOWS", True), \
            mock.patch.object(windows, "gw", None), \
            mock.patch.object(windows, "user32", object()):
        resultado = windows.get_windows()
        assert resultado["status"] == "erro"
        assert "pygetwindow" in resultado["result"]
        assert windows.get_active_window()["status"] == "erro"


if __name__ == "__main__":
    unittest.main()
