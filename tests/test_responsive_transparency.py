# -*- coding: utf-8 -*-
"""Contrato CSS: transparência da pílula + responsividade.

Garante que nada pinta fora da ilha (sem retângulo ao redor da
pílula), que a ilha nunca passa da viewport em celular/tablet/
notebook/desktop/TV e que a janela Tauri continua transparente
sem decorações nem sombra nativa nos dois sistemas.
"""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CSS = (ROOT / "src" / "style.css").read_text(encoding="utf-8")
HTML = (ROOT / "src" / "index.html").read_text(encoding="utf-8")
CONFIG = json.loads((ROOT / "src-tauri" / "tauri.conf.json").read_text(encoding="utf-8"))
CARGO = (ROOT / "src-tauri" / "Cargo.toml").read_text(encoding="utf-8")
LIB_RS = (ROOT / "src-tauri" / "src" / "lib.rs").read_text(encoding="utf-8")

# seção final desta frente (as regras antigas podem ser sobrescritas nela)
SECTION = CSS[CSS.index("Transparência da pílula + responsividade"):]


def rule_body(css, selector):
    match = re.search(re.escape(selector) + r"\s*\{([^}]*)\}", css)
    return match.group(1) if match else ""


class TestPillTransparency(unittest.TestCase):
    def test_page_background_fully_transparent_and_click_through(self):
        body = rule_body(SECTION, "html, body")
        self.assertIn("background: transparent !important", body)
        self.assertIn("pointer-events: none", body)
        self.assertIn("box-shadow: none", body)

    def test_only_island_and_popups_capture_clicks(self):
        self.assertIn(
            ".island, .orb-quick-menu, .welcome-popup, .myra-modal-overlay "
            "{ pointer-events: auto; }", SECTION)

    def test_island_has_no_outer_shadow_or_backdrop(self):
        body = rule_body(SECTION, ".island")
        self.assertIn("backdrop-filter: none", body)
        shadow = re.search(r"box-shadow:([^;]*);", body).group(1)
        # toda sombra da ilha é interna: nada vaza p/ os cantos
        for part in shadow.split(","):
            if part.strip():
                self.assertIn("inset", part)

    def test_pill_width_matches_native_window(self):
        # set_widget_size("pill") no Rust define a janela; o CSS precisa
        # ocupar exatamente essa largura (antes 200px numa janela de
        # 252px deixava faixa transparente bloqueando clique).
        native = re.search(r'"pill" => \((\d+)\.0, (\d+)\.0\)', LIB_RS)
        self.assertIsNotNone(native)
        width, height = native.groups()
        self.assertIn(f"width: min({width}px, 100%)", SECTION)
        self.assertIn(f"height: min({height}px, 100dvh)", SECTION)

    def test_native_windows_transparent_without_decorations_or_shadow(self):
        self.assertTrue(CONFIG["app"]["macOSPrivateApi"])
        # Widget + overlay transparentes; a janela desktop da
        # plataforma é opaca com decorações (janela normal).
        for window in CONFIG["app"]["windows"]:
            if window["label"] == "desktop":
                self.assertFalse(window["transparent"])
                self.assertTrue(window["decorations"])
                continue
            self.assertTrue(window["transparent"], window["label"])
            self.assertFalse(window["decorations"], window["label"])
            self.assertFalse(window["shadow"], window["label"])
            self.assertEqual(window["backgroundColor"], "#00000000",
                             window["label"])

    def test_macos_private_api_feature_enabled(self):
        # Sem a feature, janela transparente não funciona no macOS.
        self.assertIn('"macos-private-api"', CARGO)

    def test_gpu_badge_anchored_inside_island(self):
        island = HTML[HTML.index('id="island"'):HTML.index('id="particles"')]
        self.assertIn('id="gpu-badge"', island)
        self.assertIn("#gpu-badge { position: absolute; left: 12px; bottom: 52px; "
                      "pointer-events: none; }", SECTION)
        self.assertIn('body[data-running-mode="pill"] #gpu-badge', SECTION)


class TestResponsive(unittest.TestCase):
    def test_island_never_exceeds_viewport(self):
        for size in ("min(300px, 100%)", "min(84px, 100%)",
                     "min(380px, 100%)", "min(340px, 100%)",
                     "min(252px, 100%)", "min(550px, 100dvh)",
                     "min(340px, 100dvh)"):
            self.assertIn(size, SECTION, size)
        self.assertIn("max-width: 100%", SECTION)
        self.assertIn("max-height: 100%", SECTION)
        self.assertIn("margin: auto", SECTION)  # centralização

    def test_breakpoints_cover_phone_tablet_desktop_tv(self):
        for query in ("@media (max-width: 374px)",   # celular pequeno/grande
                      "@media (max-width: 299px)",   # tela muito estreita
                      "@media (pointer: coarse)",    # toque
                      "@media (min-width: 768px)",   # tablet
                      "@media (min-width: 1280px)",  # notebook
                      "@media (min-width: 1920px)",  # desktop
                      "@media (min-width: 2560px)",  # QHD
                      "@media (min-width: 3840px)"):  # TV/4K
            self.assertIn(query, SECTION, query)

    def test_small_screen_bars_collapse_without_overflow(self):
        small = SECTION[SECTION.index("@media (max-width: 374px)"):]
        self.assertIn(".panel-nav", small)
        self.assertIn("overflow-x: auto", small)      # abas recolhem rolando
        self.assertIn("flex-wrap: wrap", small)       # rodapé/linhas quebram
        self.assertIn("overflow-x: hidden", SECTION)  # sem rolagem lateral

    def test_large_screen_scales_island(self):
        for zoom in ("zoom: 1.15", "zoom: 1.3", "zoom: 1.5",
                     "zoom: 1.8", "zoom: 2.4"):
            self.assertIn(zoom, SECTION, zoom)

    def test_contrast_text_on_accent_both_themes(self):
        self.assertIn(".set-btn.active { color: var(--ui-on-accent); }",
                      SECTION)
        # texto secundário reforçado nos dois temas (WCAG AA)
        self.assertIn("--text-dim: #b8b8b8", CSS)
        self.assertIn("--text-dim: #454545", CSS)


if __name__ == "__main__":
    unittest.main()
