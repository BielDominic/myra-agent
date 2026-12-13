# -*- coding: utf-8 -*-
"""Regressões 2026-12-13 (evidência do Gabriel, lofi a tocar):

1. Compacto preto sólido com música: o vidro da capa só existia com
   o player visível; com o player escondido (cabeçalho compacto) o
   fundo não ganhava as cores da capa. Expandido já tinha degradê.
2. Widget a piscar/lagado/a tremer, sobretudo expandido com player:
   medição headless (Playwright, Tauri/backend stubados, 6s/cenário)
   mostrou ~5.500-7.200 mutações DOM/s. Causa: compacto OU música
   fazia resume() nos 7 Orbs (6 escondidos nas views inativas),
   cada motor SVG a escrever ~17 atributos/frame a 60fps; somava
   i18n a varrer o DOM inteiro de 30 em 30ms, partículas com rAF
   perpétuo, cursor global com polling duplicado e backdrop-filter
   sobre a capa já desfocada. Depois: ~1.000 mutações/s (1 Orb
   visível), 57-60fps, 0 resizes, 0 long tasks.
3. Controlos do player partidos: anterior+pausa à direita do
   título, próxima+⋯ em baixo à esquerda (flex-wrap). Uma só
   barra em grelha: capa+título+⋯ / progresso / tempos+transporte
   centrado / menu.
4. Pular/voltar não funcionava: fila local só existia após busca
   neste widget, a plataforma ignorava proxima/anterior e o
   feedback ia para um elemento escondido no expandido.
"""
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


def rd(path):
    return (ROOT / path).read_text(encoding="utf-8")


HTML = rd("src/index.html")
CSS = rd("src/widget-design.css")
MUSIC = rd("src/music.js")
MAIN = rd("src/main.js")
ORB = rd("src/mascot-orb.js")
I18N = rd("src/i18n.js")
FEATURES = rd("src/features.js")
DESIGN = rd("src/widget-design.js")
PLATFORM = rd("src/desktop-platform.js")


class CapaNoCompactoTest(unittest.TestCase):
    def test_compacto_com_faixa_tem_vidro_da_capa(self):
        # Sem exigir player visível: cabeçalho compacto também.
        self.assertIn(
            'body[data-compact="on"][data-music-track="on"] .island.idle::before',
            CSS)
        bloco = CSS.split(
            'body[data-compact="on"][data-music-track="on"] .island.idle::before'
        )[-1][:400]
        self.assertIn("background-image:var(--music-cover", bloco)
        self.assertIn("blur(16px)", bloco)

    def test_sem_faixa_volta_ao_tema_normal(self):
        # O vidro exige data-music-track; sem faixa não há ::before.
        self.assertNotIn(
            'body[data-compact="on"]:not([data-music-track="on"]) '
            '.island.idle::before', CSS)

    def test_pausa_atenua_e_troca_cruza_suave(self):
        self.assertIn(
            'body[data-music-track="on"][data-music-playing="off"] '
            '.island.idle::before', CSS)
        self.assertIn("opacity:.5", CSS)
        self.assertIn(".island.capa-trocando::before", CSS)
        self.assertIn("transition:opacity .55s ease", CSS)

    def test_capa_aplicada_uma_vez_por_faixa(self):
        self.assertIn("capaAplicada", MUSIC)
        self.assertIn("if (capaValida !== capaAplicada)", MUSIC)
        # Pré-carrega antes de trocar (sem flash vazio/salto).
        self.assertIn("const pre = new Image();", MUSIC)


class FlickerTest(unittest.TestCase):
    def test_so_orb_visivel_anima(self):
        # A causa medida: resume() em todos os Orbs em compacto/música.
        self.assertNotIn('dataset.musicPlaying === "on";\n        if (entry.isIntersecting || vivo)',
                         ORB)
        self.assertIn("_syncVisibility", ORB)
        self.assertIn('closest(".view.active, .view-settings.active")', ORB)
        # play()/olhar do cursor não ressuscitam Orb escondido.
        self.assertIn("if (this._animando === false) this._pausar?.();", ORB)
        self.assertIn("if (!this._mascot || this._animando === false) return;",
                      ORB)

    def test_i18n_nao_varre_dom_inteiro(self):
        self.assertNotIn("translateNode(document.body); }, 30)", I18N)
        self.assertIn("pendentes", I18N)
        self.assertIn("isProtected(alvo)", I18N)

    def test_particulas_sem_loop_perpetuo(self):
        self.assertNotIn("this.loop();\n    },\n    resize()", FEATURES)
        self.assertIn("if (this.list.length) requestAnimationFrame", FEATURES)

    def test_cursor_global_fonte_unica(self):
        self.assertNotIn("setInterval(trackGlobalCursor", FEATURES)
        self.assertIn("setInterval(pollGlobalCursor, 55)", MAIN)

    def test_relogio_so_escreve_quando_muda(self):
        self.assertIn("if(el.textContent!==t)el.textContent=t", DESIGN)

    def test_progresso_so_barra_e_tempos_sem_resize(self):
        # transform composited + guarda de mudança; nada de width.
        self.assertIn("progressoCompacto.style.transform = 'scaleX('", MUSIC)
        self.assertNotIn("progressoCompacto.style.width", MUSIC)
        self.assertIn("Math.abs(fracao - progressoPintado) >= 0.001", MUSIC)
        self.assertIn("tempos !== tempoPintado", MUSIC)
        bloco = MUSIC.split("const pintarProgresso")[1].split("setInterval")[0]
        self.assertNotIn("myraSyncWidgetSize", bloco)
        self.assertNotIn("resize", bloco)

    def test_resize_so_quando_tamanho_muda(self):
        # Histerese 1px + mesmo pedido/inner em 3s = no-op + coalesce.
        self.assertIn("Math.abs(window.innerWidth - alvo[0]) <= 1", MAIN)
        self.assertIn("__ultimoResizeAplicado", MAIN)
        self.assertIn("Date.now() - __ultimoResizeAplicado.t < 3000", MAIN)
        self.assertIn("__syncAgendado", MAIN)

    def test_sem_backdrop_filter_sobre_capa_desfocada(self):
        self.assertIn(
            'body[data-music-track="on"] .island.idle::after', CSS)
        self.assertIn("backdrop-filter:none!important", CSS)

    def test_volume_sem_escritas_repetidas(self):
        self.assertIn("chave === volumePintado", MUSIC)
        self.assertIn("if (mudou) {", MUSIC)


class BarraPlayerExpandidoTest(unittest.TestCase):
    def test_controlos_num_so_sitio_sem_duplicados(self):
        for acao in ("anterior", "pause", "proxima"):
            self.assertEqual(
                HTML.count(f'data-music="{acao}"'), 1, acao)

    def test_grelha_unica_com_transporte_centrado(self):
        self.assertIn("grid-template-areas:", CSS)
        self.assertIn('"capa titulo titulo titulo titulo titulo menu"', CSS)
        self.assertIn(
            '"tatual tatual anterior pause proxima ttotal ttotal"', CSS)
        for area in ("anterior", "pause", "proxima"):
            self.assertIn(
                f'[data-music="{area}"]{{grid-area:{area};justify-self:center}}',
                CSS)

    def test_alvos_minimo_32px(self):
        bloco = CSS.split("grid-template-areas:")[-1]
        self.assertIn("width:38px!important;height:38px!important", bloco)
        self.assertIn("width:48px!important;height:48px!important", bloco)

    def test_tempos_no_player(self):
        self.assertIn('class="music-time music-time-atual"', HTML)
        self.assertIn('class="music-time music-time-total"', HTML)


class PularVoltarTest(unittest.TestCase):
    def test_saltar_widget_fila_historico_relacionadas(self):
        self.assertIn("async function saltar(acao)", MUSIC)
        self.assertIn("historico", MUSIC)
        self.assertIn("A buscar a próxima faixa…", MUSIC)
        # Relacionadas excluem a própria faixa.
        self.assertIn("!== (faixaAtual.video_id || faixaAtual.id "
                      "|| faixaAtual.titulo)", MUSIC)

    def test_dono_externo_recebe_comando(self):
        bloco = MUSIC.split("async function saltar")[1].split(
            "audio.addEventListener('ended'")[0]
        self.assertIn("destino: donoAtual", bloco)
        self.assertIn("feedback(", bloco)

    def test_feedback_visivel_e_desativado_honesto(self):
        self.assertIn("document.body.dataset.musicFeedback = 'on'", MUSIC)
        self.assertIn(
            'body:not([data-compact="on"])[data-music-feedback="on"] '
            '.music-state{display:block!important', CSS)
        self.assertIn("anterior.disabled = !pode", MUSIC)
        self.assertIn("Sem faixa anterior nesta sessão", MUSIC)
        self.assertIn(".music-ctrl:disabled", CSS)
        self.assertIn(".music-ctrl.is-busy", CSS)

    def test_comando_externo_para_widget_salta(self):
        self.assertIn("['proxima', 'anterior'].includes(cmd.acao))",
                      MUSIC)
        self.assertIn("saltar(cmd.acao)", MUSIC)

    def test_plataforma_tem_fila_e_salta(self):
        self.assertIn("musicQueue", PLATFORM)
        self.assertIn("async function musicSkip(acao)", PLATFORM)
        self.assertIn('if (acao === "proxima" || acao === "anterior")',
                      PLATFORM)
        self.assertIn("await musicSkip(acao)", PLATFORM)
        self.assertIn("musicHistory", PLATFORM)


if __name__ == "__main__":
    unittest.main()
