# -*- coding: utf-8 -*-
"""Contrato estático do painel ao vivo do planejador geral.

Garante: painel em Plataforma > Objetivos ligado às ações reais de
POST /planner (plan/execute/state/steer/interrupt/pause/cancel), sem
JSON cru do planejador, aprovação só com approval_id real,
pausar/cancelar reais com estados disabled corretos (cancelada/
concluída terminais), polling só com painel visível, barra =
percentual real (sem animação falsa) e nenhuma regressão do widget
compacto/completo nem da separação Widget|Plataforma.
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HTML = (ROOT / "src" / "index.html").read_text(encoding="utf-8")
PANELS = (ROOT / "src" / "panels.js").read_text(encoding="utf-8")
CSS = (ROOT / "src" / "style.css").read_text(encoding="utf-8")
I18N = (ROOT / "src" / "i18n.js").read_text(encoding="utf-8")
ROUTES = (ROOT / "tasks" / "routes_phases.py").read_text(encoding="utf-8")


def planner_html():
    start = HTML.index("Planejador geral ao vivo")
    end = HTML.index('id="btn-documents-list"', start)
    return HTML[start:end]


def planner_js():
    start = PANELS.index("Planejador geral ao vivo")
    end = PANELS.index("function wireObjetivos()", start)
    return PANELS[start:end]


class TestPlannerPanelHtml(unittest.TestCase):
    def test_panel_lives_in_plataforma_objetivos(self):
        funcoes = HTML.index('id="funcoes"')
        self.assertIn('data-scope="widget"', HTML[funcoes - 80:funcoes + 80])
        objetivos = HTML.index('id="panel-objetivos"')
        self.assertLess(funcoes, objetivos)
        self.assertLess(objetivos, HTML.index('id="planner-live"'))

    def test_live_panel_controls_exist(self):
        block = planner_html()
        for element_id in (
            "planner-objective", "btn-planner-plan", "btn-planner-execute",
            "planner-live", "planner-empty", "planner-body", "planner-goal",
            "planner-badge", "planner-progress", "planner-bar",
            "planner-progress-text", "planner-meta", "planner-notice",
            "planner-steps", "planner-steers", "planner-steer",
            "btn-planner-steer", "btn-planner-pause", "btn-planner-cancel",
            "btn-planner-interrupt",
            "btn-planner-refresh", "planner-updated", "planner-feedback",
        ):
            self.assertIn(f'id="{element_id}"', block, element_id)
        self.assertIn('role="progressbar"', block)
        self.assertIn('aria-live="polite"', block)

    def test_real_pause_and_cancel_buttons_and_help(self):
        block = planner_html()
        self.assertIn('id="btn-planner-pause" disabled>Pausar<', block)
        self.assertIn('id="btn-planner-cancel" disabled>Cancelar<', block)
        # Ajuda atualizada: já não diz que não tem cancelar; explica
        # ponto seguro, retomada e cancelamento terminal.
        self.assertNotIn("não tem cancelar", block)
        self.assertIn("pausar, interromper e cancelar", block)
        self.assertIn("próximo ponto seguro", block)
        self.assertIn("cancelar é terminal", block)


class TestPlannerPanelJs(unittest.TestCase):
    def test_all_real_planner_actions_are_wired(self):
        js = planner_js()
        for acao in ("plan", "execute", "state", "steer", "interrupt"):
            self.assertIn(f'plannerCall("{acao}"', js, acao)
            # A ação existe mesmo na rota do backend.
            self.assertIn(f'"{acao}"', ROUTES, acao)
        # pause/cancel: botões ligados a POST /planner com origem;
        # a rota /planner liga estas ações a seguir (fora deste âmbito).
        for acao in ("pause", "cancel"):
            self.assertIn(f'plannerCall("{acao}"', js, acao)
        self.assertIn('origem: "widget"', js)
        self.assertIn('post("/planner"', js)

    def test_planner_result_is_not_raw_json(self):
        # O resultado do planejador já não vai para a caixa de JSON cru.
        self.assertNotIn('plannerCall("plan", { objetivo })', PANELS.replace(
            'renderPlanner(await plannerCall("plan", { objetivo }));', ""))
        js = planner_js()
        self.assertNotIn("result-objetivos", js)
        self.assertNotIn("JSON.stringify(data.result", js)

    def test_renders_real_state_steps_and_evidence(self):
        js = planner_js()
        for field in ("objetivo", "status", "progresso", "percentual",
                      "passos", "evidencia", "criterios", "checkpoint",
                      "orientacoes_aplicadas", "interrupcao", "pausa",
                      "cancelamento", "origem", "aviso",
                      "atualizado_em", "plan_id"):
            self.assertIn(field, js, field)
        for estado in ("sem_plano", "pendente", "em_execucao", "pausada",
                       "cancelada", "cancelado",
                       "interrompida", "bloqueada", "concluida",
                       "aguardando_aprovacao", "verificado", "falhou"):
            self.assertIn(estado, js, estado)

    def test_approval_only_with_real_approval_id(self):
        js = planner_js()
        self.assertIn('step.estado === "aguardando_aprovacao"', js)
        self.assertIn("step.approval_id !== null", js)
        self.assertIn('"/approvals/"', js)
        self.assertIn('"/decide"', js)
        self.assertIn("{ approved }", js)

    def test_steer_and_interrupt_stay_free_during_execute(self):
        js = planner_js()
        # Só plan/execute bloqueiam com plannerExecuting; os controlos
        # dependem apenas de existir plano não terminal.
        self.assertIn('set("btn-planner-steer", !hasPlan || terminal);', js)
        self.assertIn('set("btn-planner-interrupt", !hasPlan || terminal);', js)
        self.assertIn("plannerExecuting = true", js)

    def test_pause_cancel_disabled_states(self):
        js = planner_js()
        # Cancelada/concluída (terminal) desativa executar, pausar,
        # cancelar e orientar; pausada desativa só pausar outra vez.
        self.assertIn(
            'const terminal = status === "concluida" || '
            'status === "cancelada";', js)
        self.assertIn(
            'set("btn-planner-execute", plannerBusy || '
            'plannerExecuting || !hasPlan || terminal);', js)
        self.assertIn(
            'set("btn-planner-pause", !hasPlan || terminal || '
            'status === "pausada");', js)
        self.assertIn('set("btn-planner-cancel", !hasPlan || terminal);', js)
        self.assertIn('set("btn-planner-steer", !hasPlan || terminal);', js)
        # Pausar/cancelar livres durante execute (ponto seguro).
        for line in js.splitlines():
            if 'set("btn-planner-pause"' in line or \
                    'set("btn-planner-cancel"' in line:
                self.assertNotIn("plannerExecuting", line)

    def test_polling_only_when_visible_and_live(self):
        js = planner_js()
        self.assertIn("setInterval", js)
        self.assertIn("plannerVisible()", js)
        self.assertIn('panel && !panel.hidden && !document.hidden', js)
        self.assertIn('"em_execucao", "aguardando_aprovacao"', js)

    def test_errors_keep_last_confirmed_state(self):
        js = planner_js()
        self.assertIn("Mostrando o último estado confirmado", js)
        self.assertIn('plannerFeedback(PL("Não consegui atualizar', js)

    def test_bilingual_dynamic_strings(self):
        js = planner_js()
        self.assertIn('plannerLang() === "en"', js)
        self.assertIn('"myra-language"', js)
        for text in ("Planejador geral ao vivo", "Planejar",
                     "Executar / retomar", "Orientar", "Pausar", "Cancelar",
                     "Interromper", "Atualizar estado"):
            self.assertIn(f'"{text}"', I18N, text)
        # Rótulos dinâmicos de pausa/cancelamento em pt/en via PL().
        for text in ("Pausa pedida: para no próximo ponto seguro",
                     "Pause requested: it stops at the next safe point",
                     "Plano cancelado (terminal)",
                     "Plan cancelled (terminal)"):
            self.assertIn(text, js, text)


class TestPlannerPanelCssAndWidgetContract(unittest.TestCase):
    def test_progress_bar_has_no_fake_animation(self):
        block = CSS[CSS.index(".planner-progress > span"):]
        block = block[:block.index("}")]
        self.assertIn("transition: none", block)
        self.assertNotIn("animation", block)
        self.assertNotIn("indeterminate", CSS[CSS.index(".planner-live"):
                                               CSS.index(".planner-steer-row")])

    def test_planner_css_uses_theme_vars_black_white(self):
        start = CSS.index(".planner-live {")
        end = CSS.index("@media (max-width: 420px)", start)
        block = CSS[start:end]
        self.assertIn("var(--text-main)", block)
        self.assertIn("var(--border-accent", block)
        self.assertIn("var(--silver)", block)
        # Sem cores novas fora do preto/branco do tema.
        self.assertEqual(re.findall(r"#[0-9a-fA-F]{3,8}", block), [])

    def test_responsive_narrow_rules(self):
        self.assertIn("@media (max-width: 420px)", CSS)
        narrow = CSS[CSS.index("@media (max-width: 420px)"):]
        self.assertIn(".planner-steer-row .set-btn", narrow[:600])

    def test_widget_sizes_not_regressed(self):
        # Compacto 84x44 (152 a tocar) e completo 320x144 continuam.
        self.assertIn("min(84px, 100%)", CSS)
        self.assertIn(".island.idle{width:min(320px,100%);height:min(144px,100dvh)}", CSS)
        self.assertIn(
            'body[data-compact="on"][data-music-playing="on"] '
            ".island.idle{width:min(152px,100%)}", CSS)

    def test_platform_only_features_stay_in_plataforma(self):
        # Biblioteca/Conectores (plugins, Wikipedia, Telegram, mapa)
        # continuam dentro da secção Plataforma, depois de Objetivos.
        funcoes = HTML.index('id="funcoes"')
        for panel in ("panel-biblioteca", "panel-conectores", "panel-objetivos"):
            self.assertGreater(HTML.index(f'id="{panel}"'), funcoes, panel)
        # Secoes de plataforma ficam ocultas no widget (CSS); a secao
        # funcoes (pedidos/aprovacoes) e do widget.
        self.assertIn('.settings-content [data-scope="plataforma"]{display:none!important}', CSS)
        self.assertIn('data-scope="widget"', HTML[funcoes - 80:funcoes + 80])


if __name__ == "__main__":
    unittest.main()
