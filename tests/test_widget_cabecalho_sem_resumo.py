# -*- coding: utf-8 -*-
"""Regressões pós-0.26.44 (evidência real do Gabriel no widget):

1. Ao entrar nas configurações e voltar, o cabeçalho compacto ficava
   só mascote branco + relógio + "Pronta" + engrenagem (sem MYRA, sem
   telefone, sem minimizar) — o CSS do compacto escondia os três.
   Decisão: cabeçalho SEMPRE completo (mascote com cor/forma
   escolhidas, MYRA+estado, relógio a atualizar, telefone,
   minimizar, engrenagem >=32px) no compacto, no expandido e depois
   de configurações -> voltar. Miniplayer compacto com faixa
   visível mantém o desenho aprovado da pílula de música.
2. "Resumo diário" cortado com setas de scroll nativas e disparo
   automático a cada 60s no widget. Decisão: remover o resumo
   diário do widget de vez (sem pílula/cartão/botão/disparo); a
   função continua na plataforma/chat a pedido.
3. Cores da capa/fundo/mascote não aplicadas ao voltar: fundo
   perdia para o vidro da capa sem capa real, a capa era apagada
   num erro de miniatura, e o rascunho do mascote revertia em
   silêncio ao voltar (tema/fundo guardam na hora, mascote não).
"""
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


def rd(path):
    return (ROOT / path).read_text(encoding="utf-8")


HTML = rd("src/index.html")
CSS = rd("src/widget-design.css")
MAIN = rd("src/main.js")
DESIGN = rd("src/widget-design.js")
FEATURES = rd("src/features.js")
FUNDO = rd("src/widget-fundo.js")
MUSIC = rd("src/music.js")
PANELS = rd("src/panels.js")
DAILY = rd("src/daily-briefing.js")
DESKTOP = rd("src/desktop.html")


class SemResumoNoWidgetTest(unittest.TestCase):
    def test_script_do_resumo_nao_carrega_no_widget(self):
        self.assertNotIn('src="daily-briefing.js"', HTML)
        # Continua na plataforma (outra frente decide o disparo lá).
        self.assertIn('src="daily-briefing.js"', DESKTOP)

    def test_sem_botao_nem_painel_de_resumo_no_widget(self):
        for trecho in ('data-panel="resumo"',
                       'id="panel-resumo"', 'id="btn-panel-resumo"',
                       "showDailySummary", 'myraShowPanel("resumo"'):
            self.assertNotIn(trecho, HTML + MAIN, trecho)
        self.assertNotIn("/daily_summary", PANELS)
        self.assertNotIn("loadResumo", PANELS)

    def test_sem_disparo_automatico_no_widget(self):
        # Nem que o script volte ao widget: checkDue recusa widget e
        # não há setInterval de 60s para a superfície widget.
        self.assertIn("if (isWidget) return;", DAILY)
        self.assertNotIn("checkDue(true)", DAILY)
        self.assertNotIn('["widget", "Widget"]', DAILY)

    def test_painel_guardado_antigo_cai_para_rotinas(self):
        self.assertIn('if (!$("panel-" + saved)) saved = "rotinas";', PANELS)
        self.assertIn('if (!$("panel-" + name)) name = "rotinas";', PANELS)
        self.assertIn('data-panel="rotinas" aria-selected="true"', HTML)


class CabecalhoCompletoTest(unittest.TestCase):
    def test_marca_myra_estado_no_html_e_js(self):
        self.assertIn('class="widget-brand"', HTML)
        self.assertIn("brand.appendChild(state);brand.after(clock)", DESIGN)
        self.assertIn(".widget-brand .label{white-space:nowrap;order:1!important}", CSS)
        self.assertIn(".widget-brand .widget-state{order:2!important}", CSS)

    def test_compacto_pilula_aprovada_mascote_relogio_estado_engrenagem(self):
        # Estrutura aprovada (Gabriel): mascote -> horario centro ->
        # estado -> engrenagem. MYRA/telefone/minimizar/X so no completo
        # (telefone no compacto apenas durante chamada, para desligar).
        self.assertIn('body[data-compact="on"]:not([data-music-player-visible="on"]) .idle-row .widget-brand{display:contents!important}', CSS)
        self.assertIn('body[data-compact="on"]:not([data-music-player-visible="on"]) .idle-row .widget-clock{order:2!important;position:absolute!important;left:50%!important', CSS)
        self.assertIn('body[data-compact="on"]:not([data-music-player-visible="on"]) .idle-row .widget-state{order:3!important;display:block!important', CSS)
        self.assertIn('body[data-compact="on"]:not([data-music-player-visible="on"]) .idle-row #btn-open-settings{order:5!important', CSS)
        self.assertIn('id="btn-widget-close-full"', HTML)  # X no completo

    def test_relogio_sempre_visivel_e_a_atualizar(self):
        self.assertIn("let showClock=true;", DESIGN)
        self.assertNotIn("btn-show-clock", DESIGN)
        self.assertIn("data-widget-clock", HTML)  # running também atualiza
        self.assertIn("document.querySelectorAll('[data-widget-clock]')", DESIGN)
        self.assertIn("setInterval(tick,1000)", DESIGN)
        # Sem ramo que encolha a pílula por relógio escondido.
        self.assertIn('return "compact"; // pilula aprovada: mascote, relogio, estado, engrenagem',
                      MAIN)

    def test_largura_compacto_mede_pilula_aprovada(self):
        trecho = MAIN[MAIN.index("function larguraCompacto()"):
                      MAIN.index("window.myraLarguraCompacto")]
        for elemento in ("mascot", "widget-clock", "widget-state",
                         "btn-open-settings", "widget-timer-btns"):
            self.assertIn(elemento, trecho)
        self.assertIn("compact: [264, 64]", MAIN)
        self.assertIn('"compact-playing": [356, 58]', MAIN)

    def test_miniplayer_compacto_mantem_desenho_aprovado(self):
        self.assertIn(
            'body[data-compact="on"][data-music-player-visible="on"] '
            '.idle-row .widget-brand,', CSS)
        self.assertIn(
            'body[data-compact="on"][data-music-player-visible="on"] '
            '.idle-row #btn-minimize{display:none!important}', CSS)

    def test_sem_setas_de_scroll_nativas(self):
        self.assertIn("*{scrollbar-width:none!important", CSS)
        self.assertIn("*::-webkit-scrollbar{width:0!important;height:0!important;"
                      "display:none!important}", CSS)

    def test_voltar_das_configuracoes_reaplica_aparencia(self):
        trecho = FEATURES[FEATURES.index("function closeSettings()"):
                          FEATURES.index("// ---------- Binds ----------")]
        self.assertIn("applyTheme();", trecho)
        self.assertIn("window.myraFundo?.reaplicar", trecho)
        self.assertIn("window.myraWidgetSettingsSync?.flush", trecho)
        self.assertIn("myra-settings-closed", trecho)


class CoresCapaFundoMascoteTest(unittest.TestCase):
    def test_fundo_e_base_do_vidro_da_capa(self):
        self.assertIn("island.style.setProperty('--widget-fundo-bg', fundo)",
                      FUNDO)
        self.assertIn("background:var(--widget-fundo-bg,transparent)!important",
                      CSS)
        self.assertIn("background:var(--widget-fundo-bg,#141318)!important", CSS)
        self.assertIn("window.addEventListener('myra-settings-closed', reaplicar)",
                      FUNDO)

    def test_erro_de_miniatura_nao_apaga_capa(self):
        # Erro de miniatura com faixa não apaga a capa; sem faixa,
        # limpa var e cache (capaAplicada) juntos.
        self.assertIn("if (!faixaAtual) { capaAplicada = '';", MUSIC)
        self.assertIn("document.body.style.removeProperty('--music-cover'); }",
                      MUSIC)
        self.assertIn("window.addEventListener('myra-settings-closed', "
                      "() => pintarFaixa());", MUSIC)

    def test_voltar_guarda_mascote_cancelar_descarta(self):
        trecho = MAIN[MAIN.index("function setupAvatarSettings()"):
                      MAIN.index("function setupOrbQuickActions()")]
        self.assertIn("else if (isDirty()) { void save(); }", trecho)
        self.assertIn("if (!revert(true))", trecho)  # Cancelar
        # Backend antigo não apaga cor local ainda não confirmada.
        self.assertIn("myra-mascot-pending", trecho)


if __name__ == "__main__":
    unittest.main()
