import unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
MAIN = (ROOT / "src/main.js").read_text(encoding="utf-8")
FEAT = (ROOT / "src/features.js").read_text(encoding="utf-8")
DB = (ROOT / "src/daily-briefing.js").read_text(encoding="utf-8")
MUSIC = (ROOT / "src/music.js").read_text(encoding="utf-8")

class ResumoNuncaCompactoTest(unittest.TestCase):
    def test_cartao_nunca_dispara_no_compacto(self):
        self.assertIn("function widgetCompacto()", DB)
        self.assertIn('document.body.dataset.compact === "on"', DB)
        # checkDue avisa fora da pilula e nao consome o dia
        i_gate = DB.index("if (isWidget && widgetCompacto()")
        i_shown = DB.index("shownDay = today;", i_gate)
        self.assertIn("avisarCompacto();", DB[i_gate:i_shown])
        self.assertIn("if (!s.superficies.voz) return;", DB[i_gate:i_shown])
        # showCard tambem tem guarda (chamada externa nao vaza)
        self.assertIn("if (widgetCompacto()) { avisarCompacto(); return; }", DB)
        self.assertIn("Resumo diário pronto — expanda para ver", DB)
    def test_compactar_com_cartao_aberto_remove_e_nao_insiste(self):
        self.assertIn('attributeFilter: ["data-compact"]', DB)
        self.assertIn("card.remove();", DB)
        # 1x/dia: ja mostrado nao reabre ao expandir de novo
        self.assertEqual(DB.count('shownDay = "";'), 1)  # so inicializacao
        self.assertIn("ja_mostrado_hoje", DB)
        self.assertIn("myra-resumo-aviso-dia", DB)
    def test_resumo_aberto_e_dono_da_janela(self):
        # musica da plataforma/atividade nao encolhem por cima do cartao
        self.assertIn("window.myraBriefingAberto", MAIN)
        self.assertIn("if (__briefingAltura > 0)", MAIN)
        i_guard = MAIN.index("if (__briefingAltura > 0)")
        i_alvo = MAIN.index('let alvo = (size === "done"', i_guard)
        self.assertLess(i_guard, i_alvo)
        self.assertIn("window.myraBriefingAberto()", FEAT)
    def test_musica_plataforma_sincroniza_compacto(self):
        # estado vindo da plataforma pinta faixa e visibilidade do
        # compacto vidro aprovado (356x58 em main.js)
        self.assertIn("donoAtual = st.origem", MUSIC)
        self.assertIn("setPlaying(!!st.playing); pintarFaixa();", MUSIC)
        self.assertIn('"compact-playing": [356, 58]', MAIN)
        self.assertIn("--music-cover", MUSIC)
if __name__ == "__main__":
    unittest.main()
