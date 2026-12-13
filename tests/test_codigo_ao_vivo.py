"""Requisito do Gabriel: código ao vivo só quando está a programar."""
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
JS = (ROOT / "src" / "desktop-platform.js").read_text(encoding="utf-8")
HTML = (ROOT / "src" / "desktop.html").read_text(encoding="utf-8")


class CodigoAoVivoTest(unittest.TestCase):
    def test_panel_starts_hidden(self):
        self.assertIn('id="code-live-panel" hidden', HTML)

    def test_visibility_gated_on_programming_not_old_steps(self):
        self.assertIn("codeLiveProgramming(panel, steps)", JS)
        self.assertIn("panel.visivel === false", JS)
        # regra 0.26.45: so a executar, com passos reais de codigo
        self.assertIn('fase !== "executando"', JS)
        self.assertIn("codeSteps.length > 0", JS)
        # regra antiga que prendia o painel no chat foi removida
        self.assertNotIn("if (!steps.length && !panel.preview)", JS)

    def test_hidden_and_cleared_when_not_programming(self):
        self.assertIn('host.hidden = true; host.innerHTML = ""', JS)
        self.assertIn("hideCodeLive(); return;", JS)


if __name__ == "__main__":
    unittest.main()


class ScreenshotGabrielTest(unittest.TestCase):
    """Screenshot real: planear software nao dispara codigo ao vivo."""

    def test_planning_software_is_not_programming(self):
        self.assertIn("pedido de codigo ainda", JS)
        self.assertIn('fase !== "executando"', JS)

    def test_lang_button_shows_current_language(self):
        self.assertIn('btn.textContent = lang === "en" ? "EN" : "PT"', JS)

    def test_thinking_and_composer_strings_translated(self):
        i18n = (ROOT / "src" / "i18n.js").read_text(encoding="utf-8")
        for text in ('"Trabalhando...": "Working..."',
                     '"Código ao vivo": "Live code"',
                     '"Ver preview": "View preview"'):
            self.assertIn(text, i18n)

    def test_daily_card_and_composer_not_cut(self):
        css = (ROOT / "src" / "desktop-fixes.css").read_text(encoding="utf-8")
        self.assertIn("#daily-briefing-card", css)
        self.assertIn("#message-input::-webkit-scrollbar", css)
        self.assertIn("#code-live-panel[hidden]", css)
