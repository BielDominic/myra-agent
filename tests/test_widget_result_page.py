import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
HTML=(ROOT/"src/index.html").read_text(encoding="utf-8")
CSS=(ROOT/"src/style.css").read_text(encoding="utf-8")
MAIN=(ROOT/"src/main.js").read_text(encoding="utf-8")
I18N=(ROOT/"src/i18n.js").read_text(encoding="utf-8")
class ResultPageTest(unittest.TestCase):
    def test_premium_structure_icons_logo(self):
        self.assertIn("result-state-pill",HTML); self.assertIn("Resposta da Myra",HTML)
        self.assertIn("Entendido",HTML); self.assertNotIn("&#9989;",HTML)
        self.assertNotIn("&#128203;",HTML)
    def test_height_fits_content(self):
        self.assertIn("alturaResposta",MAIN); self.assertIn("Math.max(190",MAIN)  # altura pelo conteudo intrinseco (scrollHeight), sem linha cortada
        self.assertIn("scrollHeight",MAIN)
        self.assertIn('size === "done" || size === "error"',MAIN)
    def test_light_dark_pt_en(self):
        self.assertIn('body[data-theme="light"] .view-done .result-text',CSS)
        self.assertIn('"Entendido": "Got it"',I18N); self.assertIn('"Concluído": "Done"',I18N)
    def test_compact_untouched(self):
        self.assertIn('body[data-compact="on"] .view-idle .mascot{display:flex!important',CSS)
if __name__=="__main__": unittest.main()
