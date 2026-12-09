# -*- coding: utf-8 -*-
"""Regressão foto Gabriel: pílula vazia só contorno, conteúdo cortado."""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CSS = (ROOT / "src/style.css").read_text(encoding="utf-8")
MAIN = (ROOT / "src/main.js").read_text(encoding="utf-8")
FEATURES = (ROOT / "src/features.js").read_text(encoding="utf-8")
HTML = (ROOT / "src/index.html").read_text(encoding="utf-8")


class PillVisibleTest(unittest.TestCase):
    def test_island_opaque_even_unknown_theme(self):
        self.assertIn(":root{--bg-island:#070708", CSS)
        self.assertIn('body[data-theme="darker"]', CSS)
        self.assertIn("background-color:var(--bg-island,#070708)!important", CSS)
        self.assertIn('body[data-theme="light"] .island{background-color:#fafafa!important}', CSS)
        # Tema salvo desconhecido normaliza p/ dark no widget.
        self.assertIn("=== 'light' ? 'light' : 'dark'", FEATURES)

    def test_island_anchored_no_zoom_no_stacked_views(self):
        self.assertIn(".island{margin:0!important;zoom:1!important", CSS)
        self.assertIn(".island .view{position:absolute;inset:0", CSS)
        self.assertIn(".island .view:not(.active){display:none!important}", CSS)

    def test_compact_mascot_and_gear_visible(self):
        self.assertIn('body[data-compact="on"] .view-idle .mascot{display:flex!important', CSS)
        self.assertIn('body[data-compact="on"] .view-idle #btn-open-settings{display:flex!important', CSS)
        self.assertIn('body[data-compact="on"] .island.idle{width:min(84px,100%);height:min(44px,100dvh)}', CSS)
        self.assertIn(".island.idle{width:min(320px,100%);height:min(144px,100dvh)}", CSS)

    def test_opacity_floor_never_outline_only(self):
        self.assertIn('id="opacity" min="85"', HTML)
        self.assertIn("Math.max(85", MAIN)
        self.assertIn("Math.max(85", FEATURES)

    def test_resize_no_stale_delay_and_self_heals(self):
        self.assertNotIn("}, 320);", FEATURES.split("applyWindowSize")[1].split("applyTheme")[0])
        self.assertIn("tamanhoJanelaAtual() === size", MAIN)
        self.assertIn('addEventListener("focus", sincronizarJanelaComIlha)', MAIN)

    def test_version_footer_still_present(self):
        self.assertIn("data-myra-update-footer", HTML)
        self.assertIn("update-footer.js", HTML)


if __name__ == "__main__":
    unittest.main()
