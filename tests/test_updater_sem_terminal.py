# -*- coding: utf-8 -*-
"""Atualizacao pela plataforma nao pode abrir terminais (Gabriel viu 3-4)."""
import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class UpdaterSemTerminalTests(unittest.TestCase):
    def test_agent_importa_console_oculta_filhos(self):
        fonte = (ROOT / "agent.py").read_text(encoding="utf-8")
        self.assertIn("from tasks import console", fonte)
        console = (ROOT / "tasks" / "console.py").read_text(encoding="utf-8")
        self.assertIn("ocultar_consoles_filhos()", console)

    def test_powershell_pos_update_oculto(self):
        fonte = (ROOT / "tasks" / "updater.py").read_text(encoding="utf-8")
        self.assertIn('"-WindowStyle", "Hidden"', fonte)
        self.assertIn("CREATE_NO_WINDOW", fonte)
