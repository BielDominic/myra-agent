import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAIN = (ROOT / "src/main.js").read_text(encoding="utf-8")
FEATURES = (ROOT / "src/features.js").read_text(encoding="utf-8")
CSS = (ROOT / "src/widget-design.css").read_text(encoding="utf-8")
RUST = (ROOT / "src-tauri/src/lib.rs").read_text(encoding="utf-8")


class RunningResizeTest(unittest.TestCase):
    def test_running_sem_musica_540_altura_conteudo(self):
        # Passo executando sem musica caia no fixo 340x340 e cortava
        # a meio; completo opcao 5 e 540 com ou sem musica.
        self.assertIn('running: [540, 340]', MAIN)
        self.assertIn('(size === "running" || size === "running-music")', MAIN)
        self.assertIn('? [540, alturaRunning()]', MAIN)
        self.assertNotIn('running: [340, 340]', MAIN)

    def test_espera_janela_confirmar_antes_de_mostrar(self):
        self.assertIn("async function aguardarTamanhoJanela", MAIN)
        i_wait = MAIN.index("await aguardarTamanhoJanela(alvo);",
                            MAIN.index("async function pedirResizeJanela"))
        i_show = MAIN.index("island.classList.add(state)")
        self.assertLess(i_wait, i_show)
        # Pedido repetido em curso tambem espera, nao mostra cortado.
        self.assertIn("Pedido igual ja em curso", MAIN)

    def test_altura_running_estimativa_sem_rects_zero(self):
        self.assertIn('document.getElementById("task-objective")', MAIN)
        self.assertIn("const total = 30 + 57 + 11 + conteudo + 11 + 52 + 12", MAIN)
        self.assertIn('view.classList.contains("active")', MAIN)

    def test_features_sem_caminho_fixo_340(self):
        self.assertIn("NUNCA o fixo antigo 340x340", FEATURES)
        self.assertIn("void setWindowSize(st); return;", FEATURES)

    def test_ilha_fixa_so_conteudo_rola(self):
        self.assertIn('body:not([data-compact="on"]) .island.running,', CSS)
        self.assertIn("overflow:hidden!important}\nbody:not([data-compact=\"on\"]) .view-running.active,", CSS)
        self.assertIn(".view-done .result-text,.view-error .result-text{flex:none!important}", CSS)

    def test_rust_running_540(self):
        self.assertIn('"running" => (540.0, 340.0)', RUST)


if __name__ == "__main__":
    unittest.main()
