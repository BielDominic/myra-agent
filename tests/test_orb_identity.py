# -*- coding: utf-8 -*-
"""Orb open-mascot-studio (MIT) + identidade P&B + fontes locais.

Substitui o Orb WebGL restaurado como presença principal (reversível:
o componente antigo segue em src/components/ui, sem ser carregado).
"""
import os
from pathlib import Path
import unittest

ROOT = os.path.join(os.path.dirname(__file__), "..")


def setUpModule():
    # Logo/favicon sao binarios gerados da fonte oficial versionada;
    # checkout limpo (CI) gera antes de conferir, nunca M generico.
    logo = Path(ROOT) / "src" / "assets" / "myra-logo.png"
    if not logo.exists():
        import subprocess, sys
        subprocess.run([sys.executable,
                        str(Path(ROOT) / "scripts" / "gerar_icones.py")],
                       check=True, capture_output=True, timeout=120)


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as fh:
        return fh.read()


HTML = read("src", "index.html")
CSS = read("src", "style.css")
MAIN = read("src", "main.js")
ORB_JS = read("src", "mascot-orb.js")
VENDOR = read("src", "vendor", "open-mascot", "definition.js")
EXEC = read("src", "execution.js")
PANELS = read("src", "panels.js")


class TestOrbRestaurado(unittest.TestCase):
    def test_myra_orb_nas_views_e_preview(self):
        self.assertGreaterEqual(HTML.count("<myra-orb"), 4)
        self.assertIn('data-variant="open-mascot"', HTML)
        self.assertIn("mascot-orb.js", HTML)
        self.assertNotIn("components/ui/myra-ui.js", HTML)
        self.assertIn("avatar-settings-preview", HTML)

    def test_orb_antigo_removido(self):
        for antigo in ('class="eye', 'class="mouth', 'class="zzz',
                       'class="speech', "startBlinking", "startEyeTracking"):
            self.assertNotIn(antigo, HTML + MAIN)

    def test_componente_open_mascot(self):
        self.assertIn("customElements.define", ORB_JS)
        self.assertIn("myra-orb", ORB_JS)
        self.assertIn("_trackGlobalCursor", ORB_JS)
        self.assertIn("setLookTarget", ORB_JS)
        self.assertIn("open-mascot-studio", ORB_JS)
        # 15 expressões / 11 movimentos do motor vendorizado (MIT)
        for expressao in ("neutral", "focused", "curious", "beaming",
                          "sleepy", "uneasy"):
            self.assertIn(expressao, VENDOR)
        for movimento in ("idle", "listening", "thinking", "happy",
                          "victory-bounce", "sleeping"):
            self.assertIn(movimento, VENDOR)
        licenca = read("src", "vendor", "open-mascot", "LICENSE")
        self.assertIn("MIT License", licenca)
        self.assertIn("0oooh", licenca)

    def test_estados_reais_e_personalizacao(self):
        for estado in ("idle", "listening", "thinking", "working",
                       "waiting", "paused", "success", "error", "sleeping"):
            self.assertIn(estado, ORB_JS)
        for controle in ("mascot-shape", "mascot-color-mode",
                         "mascot-eye-color",
                         "mascot-size", "mascot-sounds", "mascot-save"):
            self.assertIn(controle, HTML)
        self.assertIn("myra-mascot-settings", ORB_JS + MAIN)
        self.assertIn("beaming", ORB_JS)          # clique: boing feliz
        self.assertIn("myra-orb-quick-actions", ORB_JS + MAIN)
        self.assertIn("contextmenu", ORB_JS)
        self.assertIn("dblclick", ORB_JS)

    def test_cursor_global_e_estados(self):
        self.assertIn("get_cursor_relative_to_window", MAIN)
        self.assertIn("_trackGlobalCursor", MAIN)
        for estado in ('"working"', '"success"', '"error"', '"idle"'):
            self.assertIn(estado, MAIN)


class TestIdentidadePB(unittest.TestCase):
    def test_entorno_sem_roxo_antigo(self):
        for roxo in ("#6366f1", "#8b5cf6", "#7c3aed", "#4f46e5"):
            self.assertNotIn(roxo, CSS.lower())
            self.assertNotIn(roxo, HTML.lower())

    def test_fontes_locais_sem_cdn(self):
        self.assertIn("Michroma", CSS)
        self.assertIn("Sora", CSS)
        embedded=Path(ROOT,"src","fonts-embedded.css").read_text(encoding="utf-8")
        self.assertIn("data:font/woff2;base64,", embedded)
        self.assertNotIn("fonts.googleapis.com", HTML + CSS)
        # Fontes embutidas em base64 no CSS (sem CDN nem arquivos soltos);
        # licencas acompanham.
        for fonte in ("LICENSE-Michroma.txt", "LICENSE-Sora.txt"):
            self.assertTrue(os.path.exists(
                os.path.join(ROOT, "src", "assets", "fonts", fonte)), fonte)

    def test_logo_e_favicons(self):
        for caminho in (("src", "assets", "myra-logo.png"),
                        ("assets", "brand", "manifest.json"),
                        ("assets", "brand", "myra-logo-official.jpg.b64"),
                        ("src-tauri", "icons", "icon.ico"),
                        ("src-tauri", "icons", "icon.icns")):
            self.assertTrue(os.path.exists(os.path.join(ROOT, *caminho)),
                            caminho)
        self.assertIn("assets/myra-logo.png", HTML)  # PNG da fonte oficial unica

    def test_claro_escuro_coerentes(self):
        self.assertIn("--ui-accent: #f5f5f4", CSS)
        self.assertIn("--ui-accent: #0a0a0a", CSS)
        self.assertIn("prefers-reduced-motion", CSS)


class TestExecucaoUI(unittest.TestCase):
    def test_widget_nunca_finaliza_sozinho(self):
        self.assertIn("/task_events", EXEC)
        self.assertIn("Reconectando", EXEC)
        self.assertIn("myraControlarTarefa", MAIN + EXEC)
        self.assertNotIn("cancel_task", MAIN)
        # fechar a janela não cancela a tarefa
        self.assertNotIn("cancel_task", read("src", "features.js"))

    def test_controles_e_biblioteca_um_clique(self):
        self.assertIn("task.controles", EXEC)
        self.assertIn("install-oneclick", PANELS)
        self.assertIn("Instalar com um clique", PANELS)
        self.assertIn("Tentar de novo", PANELS)


if __name__ == "__main__":
    unittest.main()


class TestWidgetExtras(unittest.TestCase):
    def test_hey_myra_e_pedido_rapido(self):
        self.assertIn("Hey Myra", HTML)
        self.assertIn("quick-ask-input", HTML)
        self.assertIn("runMyraObjective", MAIN)

    def test_aviso_drop_e_historico_desfazer(self):
        self.assertIn("mascot-notice", HTML + MAIN)
        self.assertIn("drop-actions", HTML + MAIN)
        self.assertIn("/files/upload", MAIN)
        self.assertIn("/memory/remember", MAIN)
        self.assertIn("exec-recent", HTML + MAIN)
        self.assertIn("btn-undo-last", HTML + MAIN)
        self.assertIn("btn-minimize", HTML)  # minimizado mascote+engrenagem
