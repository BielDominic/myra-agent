# -*- coding: utf-8 -*-
"""Regressão bug foto Gabriel: compacto quebrado/fundo transparente."""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CSS = (ROOT / "src/style.css").read_text(encoding="utf-8")
HTML = (ROOT / "src/index.html").read_text(encoding="utf-8")
FEATURES = (ROOT / "src/features.js").read_text(encoding="utf-8")
MAIN = (ROOT / "src/main.js").read_text(encoding="utf-8")
MUSIC = (ROOT / "src/music.js").read_text(encoding="utf-8")
RUST = (ROOT / "src-tauri/src/lib.rs").read_text(encoding="utf-8")
CONF = (ROOT / "src-tauri/tauri.conf.json").read_text(encoding="utf-8")


class CompactBugTest(unittest.TestCase):
    def test_island_opaque_and_clips(self):
        self.assertIn(".island{overflow:hidden;background-color:var(--bg-island)}", CSS)
        self.assertIn("--bg-island: #070708", CSS)
        self.assertIn("--bg-island: #fafafa", CSS)

    def test_full_size_fits_miniplayer(self):
        self.assertIn(".island.idle{width:min(320px,100%);height:min(144px,100dvh)}", CSS)
        self.assertIn('"idle" => (320.0, 144.0)', RUST)
        self.assertIn('"width": 320', CONF)
        self.assertIn('"height": 144', CONF)
        self.assertIn("idle:     { w: 320, h: 144 }", FEATURES)

    def test_compact_hides_miniplayer_unless_playing(self):
        self.assertIn('body[data-compact="on"] .music-miniplayer{display:none!important}', CSS)
        self.assertIn('body[data-compact="on"][data-music-track="on"] .island.idle{width:min(392px,100%);height:min(52px,100dvh)}', CSS)
        self.assertIn('"compact-playing" => (392.0, 52.0)', RUST)
        self.assertIn("dataset.musicPlaying", MUSIC)
        self.assertIn("compact-playing", MAIN)

    def test_autostart_and_hide(self):
        self.assertIn('id="btn-widget-autostart"', HTML)
        self.assertNotIn('id="btn-widget-hide"', HTML)  # só toggle da interface fecha
        self.assertIn("myra-widget-autostart", FEATURES)
        self.assertIn("/widget/preferences", FEATURES)
        self.assertIn("fn set_widget_visible", RUST)
        self.assertIn("set_widget_visible,", RUST)

    def test_lib_rs_syntax_fix(self):
        self.assertIn(".replace('\\'', \"''\")", RUST)
        self.assertNotIn(".replace(''',", RUST)

    def test_fonts_embedded_no_404(self):
        self.assertIn("fonts-embedded.css", HTML)
        self.assertNotIn("assets/fonts/", CSS)
        embedded = (ROOT / "src/fonts-embedded.css").read_text(encoding="utf-8")
        self.assertIn("data:font/woff2;base64,", embedded)
        self.assertIn('font-family:"Michroma"', embedded)
        self.assertIn('font-family:"Sora"', embedded)


if __name__ == "__main__":
    unittest.main()


class SettingsScopeTest(unittest.TestCase):
    def test_widget_scope_only_widget(self):
        self.assertIn('data-settings-scope="widget"', HTML)
        self.assertIn('data-settings-scope="plataforma"', HTML)
        # Biblioteca/Conectores (Wikipedia, Telegram, mapa) na plataforma
        funcoes = HTML.index('id="funcoes"')
        self.assertIn('data-scope="plataforma"', HTML[funcoes - 60:funcoes + 60])
        self.assertIn("myraOpenPlatform", FEATURES)
        self.assertIn("myraSettingsScope('widget')", FEATURES)
