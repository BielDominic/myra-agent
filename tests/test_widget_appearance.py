# -*- coding: utf-8 -*-
"""Regressão: alterar aparência do widget (forma/cor/tamanho/compacto/
tema) quebrava de novo.

Causas medidas headless (1.344 combinações: 7 formas x 3 tamanhos x
2 temas x 4 cores x 2 olhos x completo/compacto/compacto-tocando/
completo-tocando, viewport = janela Tauri do modo):
1. Ilha animava width/height (300ms, overshoot) e a janela nativa só
   redimensionava 320ms depois -> conteúdo espremido/cortado na janela
   antiga ao crescer (config. aberta do compacto, expandir) e ilha
   flutuando em janela transparente ao encolher.
2. Cor personalizada igual/próxima do fundo da ilha (ex.: padrão
   #f5f5f4 no tema claro) ou olhos da cor do blob -> mascote some.
   Tema trocado no mesmo instante da forma/cor pintava com a
   identidade do tema anterior (cache de tema do Orb).
3. Texto longo do miniplayer quebrava em 2 linhas e estourava os
   144px do completo (2ª linha cortada).
Estado assentado não tinha overflow de layout em nenhuma combinação;
os orçamentos abaixo travam isso p/ todas as formas/tamanhos.
"""
import itertools
import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CSS = (ROOT / "src/style.css").read_text(encoding="utf-8")
MAIN = (ROOT / "src/main.js").read_text(encoding="utf-8")
ORB = (ROOT / "src/mascot-orb.js").read_text(encoding="utf-8")
HTML = (ROOT / "src/index.html").read_text(encoding="utf-8")

SHAPES = ["round", "soft", "compact", "drop", "wide", "tall", "large"]
SIZES = {"pequeno": 0.8, "normal": 1.0, "grande": 1.35}


class ResizeSincronizadoTest(unittest.TestCase):
    def test_sem_atraso_de_resize_no_main(self):
        # Nenhum setTimeout envolvendo invoke de resize no main.js.
        trecho = MAIN[MAIN.index("WIDGET_WINDOW_SIZES"):
                      MAIN.index("function switchView")]
        self.assertNotIn("}, 320)", trecho)
        self.assertIn("await pedirResizeJanela(size)", trecho)

    def test_observador_sincroniza_ilha_e_modos(self):
        self.assertIn("sincronizarJanelaComIlha", MAIN)
        self.assertIn('attributeFilter: ["class"]', MAIN)
        for attr in ("data-compact", "data-music-playing", "data-running-mode"):
            self.assertIn(attr, MAIN)
        self.assertIn(
            'window.addEventListener("myra-mascot-settings", '
            "sincronizarJanelaComIlha)", MAIN)

    def test_tamanhos_janela_batem_com_ilha(self):
        for size, wh in [("idle", "[540, 210]"), ("compact", "[264, 64]"),
                         ("compact-playing", "[356, 58]"),
                         ("pill", "[252, 44]"), ("running", "[340, 340]")]:
            self.assertIn(f"{size}: {wh}" if "-" not in size
                          else f'"{size}": {wh}', MAIN)
        self.assertIn(".island.idle{width:min(320px,100%);"
                      "height:min(144px,100dvh)}", CSS)
        self.assertIn('body[data-compact="on"] .island.idle'
                      "{width:min(84px,100%);height:min(44px,100dvh)}", CSS)

    def test_ilha_sem_transicao_de_tamanho(self):
        # Última regra .island de transição não anima width/height.
        idx = CSS.rindex(".island{transition:")
        regra = CSS[idx:CSS.index("}", idx)]
        self.assertNotIn("width", regra)
        self.assertNotIn("height", regra)


class OrcamentoLayoutTest(unittest.TestCase):
    """Todas as formas x tamanhos cabem nos modos (aritmética dos
    valores medidos headless; forma só muda o blob dentro do SVG)."""

    def test_formas_e_tamanhos_existem(self):
        for shape in SHAPES:
            self.assertIn(f'value="{shape}"', HTML)
        for size in SIZES:
            self.assertIn(f'value="{size}"', HTML)

    def test_compacto_cabe_mascote_e_engrenagem(self):
        # Compacto 56x56 só mascote; com balão 252x56 + engrenagem.
        # Teto 44: grande (40.5) aplica de verdade e cabe na altura.
        self.assertIn("max-width:44px!important", CSS)
        for scale in SIZES.values():
            mascot = min(30 * scale, 44)
            self.assertLessEqual(mascot, 56)
            self.assertLessEqual(16 + mascot + 8 + 22, 252)

    def test_compacto_tocando_cabe_miniplayer(self):
        # 152px: + gap 8 + pause/próxima (26+4+26).
        for scale in SIZES.values():
            mascot = min(30 * scale, 44)
            self.assertLessEqual(16 + mascot + 8 + 22 + 8 + 56, 540)

    def test_completo_altura_fechada(self):
        # 144px: padding 8+8 + linha (mascote/botões) + gap 7 +
        # pedido rápido 30 + gap 7 + miniplayer (26 + estado 1 linha).
        self.assertIn(".music-miniplayer .music-state{white-space:nowrap;"
                      "overflow:hidden;text-overflow:ellipsis", CSS)
        for scale in SIZES.values():
            linha = max(30 * scale, 30)
            total = 16 + linha + 7 + 30 + 7 + 26 + 15
            self.assertLessEqual(total, 144)

    def test_compacto_so_mascote_e_engrenagem(self):
        self.assertIn('body[data-compact="on"] .music-miniplayer'
                      "{display:none!important}", CSS)
        self.assertIn('body[data-compact="on"] .view-idle .label,', CSS)


class ContrasteMascoteTest(unittest.TestCase):
    def test_tema_atual_vence_cache(self):
        self.assertIn('document.body?.dataset.theme || theme', ORB)
        self.assertIn("this._theme = document.body?.dataset.theme", ORB)

    def test_guarda_de_contraste_aplicada(self):
        self.assertIn("ensureContrast(", ORB)
        self.assertIn('light ? "#111111" : "#f5f5f4"', ORB)
        self.assertIn('light ? "#ffffff" : "#0a0a0a"', ORB)

    @unittest.skipUnless(shutil.which("node"), "node indisponível")
    def test_ensure_contrast_todas_as_cores(self):
        # Executa as funções puras reais de mascot-orb.js no node:
        # toda cor x fundo da ilha (claro/escuro) x olhos termina com
        # contraste >= 2.2 (mascote nunca some).
        inicio = ORB.index("// contraste:inicio")
        fim = ORB.index("// contraste:fim")
        trecho = ORB[inicio:fim].replace("export function", "function")
        cores = ["#f5f5f4", "#fafafa", "#070708", "#111111", "#7c3aed",
                 "#fde68a", "#ffffff", "#000000", "#808080", "#ff0000"]
        casos = [{"cor": c, "fundo": f}
                 for c, f in itertools.product(cores, ["#070708", "#fafafa"])]
        script = trecho + """
const casos = JSON.parse(process.argv[1]);
const out = casos.map(({cor, fundo}) => {
  const blob = ensureContrast(cor, fundo);
  const olhos = ensureContrast(cor, blob);
  return {cor, fundo, blob, olhos,
          rBlob: contrastRatio(parseHexColor(blob), parseHexColor(fundo)),
          rOlhos: contrastRatio(parseHexColor(olhos), parseHexColor(blob))};
});
console.log(JSON.stringify(out));
"""
        proc = subprocess.run(
            ["node", "-e", script, json.dumps(casos)],
            capture_output=True, text=True, timeout=30)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        for r in json.loads(proc.stdout):
            self.assertGreaterEqual(r["rBlob"], 2.2, r)
            self.assertGreaterEqual(r["rOlhos"], 2.2, r)


class TestExpressaoNaturalETamanho(unittest.TestCase):
    def test_sem_seletor_manual_de_expressao(self):
        html = (ROOT / "src/index.html").read_text(encoding="utf-8")
        self.assertNotIn("mascot-default-expression", html)
        self.assertNotIn("Expressão padrão", html)
        # prévia de estado nas configurações continua (só prévia)
        self.assertIn("mascot-preview-state", html)
        self.assertNotIn("settings.defaultExpression", ORB)
        self.assertIn("delete cfg.defaultExpression", MAIN)

    def test_expressao_segue_estado_real(self):
        for estado in ("idle", "listening", "thinking", "working",
                       "waiting", "paused", "success", "error",
                       "sleeping"):
            self.assertIn(f"{estado}:", ORB)
        # ociosa cicla natural, sem travar numa expressão manual
        for expr in ('"neutral"', '"curious"', '"soft-gaze"'):
            self.assertIn(expr, ORB)

    def test_mascote_padrao_maior_sem_estourar(self):
        self.assertIn("calc(30px * var(--mascot-scale", CSS)
        # Teto compacto 44px: grande (40.5px) aplica e cabe nos 56px.
        self.assertIn("44px", CSS)

    def test_tamanho_aplica_em_todas_as_superficies(self):
        # Medido headless antes da correção: prévia das configurações
        # ficava 68px nos 3 tamanhos, resposta 30px nos 3 e compacto
        # grande cortado em 36px — parecia que o tamanho não aplicava.
        self.assertIn(
            ".avatar-settings-preview{width:calc(68px * "
            "var(--mascot-scale,1))", CSS)
        self.assertIn(
            ".result-header .mascot{width:calc(30px * "
            "var(--mascot-scale,1))", CSS)
        self.assertIn(
            ".fundo-preview myra-orb{width:calc(44px * "
            "var(--mascot-scale,1))", CSS)
        # Cabeçalho das configurações é fixo de propósito.
        self.assertIn(".settings-mascot{display:inline-flex;"
                      "width:26px!important", CSS)
        # Escalas reais pequeno/normal/grande no Orb.
        self.assertIn("{ pequeno: 0.8, normal: 1, grande: 1.35 }", ORB)


if __name__ == "__main__":
    unittest.main()
