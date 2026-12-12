"""Regressões da auditoria Windows 2026-12-12 (widget)."""
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
CSS = (ROOT / "src" / "widget-design.css").read_text(encoding="utf-8")
DAILY = (ROOT / "src" / "daily-briefing.js").read_text(encoding="utf-8")
ORB = (ROOT / "src" / "mascot-orb.js").read_text(encoding="utf-8")


class WidgetAuditoriaTest(unittest.TestCase):
    def test_header_targets_at_least_32px(self):
        self.assertIn("#btn-minimize,#btn-open-settings", CSS)
        self.assertIn("min-width:32px!important", CSS)

    def test_send_button_proportioned_and_composer_readable(self):
        self.assertIn(".quick-ask button{width:40px!important;height:40px!important", CSS)
        self.assertIn(".quick-ask input{min-height:44px", CSS)

    def test_short_height_does_not_cut_composer(self):
        self.assertIn("@media (max-height:240px)", CSS)
        self.assertIn(".quick-ask{margin-top:auto}", CSS)

    def test_welcome_actions_always_visible(self):
        self.assertIn(".welcome-card{display:flex;flex-direction:column", CSS)
        self.assertIn("position:sticky;bottom:0", CSS)
        self.assertIn("#welcome-terms-text{flex:1 1 auto", CSS)

    def test_preferences_selects_comfortable(self):
        self.assertIn(".settings-content select", CSS)
        self.assertIn("min-height:34px!important", CSS)

    def test_daily_briefing_waits_for_welcome_and_persists_dismiss(self):
        self.assertIn("myra-daily-briefing-dismissed", DAILY)
        self.assertIn("daily-briefing-body::-webkit-scrollbar{display:none", DAILY)
        self.assertIn("scrollbar-width:none", DAILY)
        self.assertIn(".idle-row", DAILY)  # resumo abaixo do cabecalho
        self.assertIn("nunca cobre nem substitui", DAILY)
        self.assertIn('document.getElementById("welcome-popup")', DAILY)
        self.assertIn("cleanBriefingText", DAILY)

    def test_mascot_default_is_expressive_blob_not_circle(self):
        self.assertIn('shape: "soft"', ORB)
        self.assertIn("definition.face.eyeWidth = 52", ORB)
        self.assertIn(".orb-fallback-mascot{border-radius:46% 54%", CSS)


if __name__ == "__main__":
    unittest.main()
