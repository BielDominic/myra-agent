import unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
MAIN = (ROOT / "src/main.js").read_text(encoding="utf-8")
CSS = (ROOT / "src/widget-design.css").read_text(encoding="utf-8")
DB = (ROOT / "src/daily-briefing.js").read_text(encoding="utf-8")

class ResumoWidgetResizeTest(unittest.TestCase):
    def test_resize_antes_de_mostrar_vista(self):
        i_resize = MAIN.index("await setWindowSize(state)")
        i_classe = MAIN.index('island.classList.add(state)')
        self.assertLess(i_resize, i_classe)
    def test_altura_resposta_pelo_texto_sem_teto_curto(self):
        self.assertIn("Math.min(640, total)", MAIN)
        self.assertIn("Math.max(190, Math.min(640, total))", MAIN)
    def test_ilha_preenche_janela_sem_transicao(self):
        self.assertIn(".island.running,.island.done,.island.error{width:100%!important;height:100dvh!important;transition:none!important", CSS)
        self.assertIn("overflow-x:hidden!important;scrollbar-width:thin", CSS)
        self.assertIn(".result-text{max-height:none!important;overflow:visible!important", CSS)
    def test_cartao_estruturado_sem_scrollbar_nativa(self):
        self.assertIn("db-head", DB); self.assertIn("db-body", DB)
        self.assertIn("db-foot", DB); self.assertIn("db-mascot", DB)
        self.assertIn("overflow-x:hidden", DB)
        self.assertIn("scrollbar-width:thin", DB)
        self.assertNotIn("max-height:70vh;overflow:auto", DB)
    def test_loading_premium_e_resize_antes(self):
        self.assertIn("A preparar o seu resumo", DB)
        self.assertIn("myraBriefingResize(true, alturaPara(texto))", DB)
        self.assertIn("myraBriefingResize(false)", DB)
        self.assertIn("window.myraBriefingResize", MAIN)
if __name__ == "__main__":
    unittest.main()
