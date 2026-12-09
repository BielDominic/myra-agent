# -*- coding: utf-8 -*-
"""Contrato da interface: painéis de funções x rotas reais do backend.

Garante que cada função nova tem tela/ação ligada a uma rota existente,
que nenhum botão dos painéis fica sem handler, que os estados
carregando/vazio/erro/sucesso existem e que o Orb/olho/overlay não
foram tocados por esta frente.
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HTML = (ROOT / "src" / "index.html").read_text(encoding="utf-8")
PANELS_JS = (ROOT / "src" / "panels.js").read_text(encoding="utf-8")
MAIN_JS = (ROOT / "src" / "main.js").read_text(encoding="utf-8")
FEATURES_JS = (ROOT / "src" / "features.js").read_text(encoding="utf-8")
CSS = (ROOT / "src" / "style.css").read_text(encoding="utf-8")
AGENT = (ROOT / "agent.py").read_text(encoding="utf-8")

ROUTES = set(re.findall(r'@app\.(?:get|post|put|delete|patch)\("([^"]+)"\)', AGENT))

# função -> (painel, rotas que a interface precisa chamar)
MATRIX = {
    "resumo": ("/daily_summary",),
    "rotinas": ("/routines", "/routines/{routine_id}/complete",
                "/routines/{routine_id}/enabled", "/routines/{routine_id}/delete"),
    "aprovacoes": ("/approvals", "/approvals/{approval_id}/decide"),
    "desfazer": ("/undo",),
    "documentos": ("/knowledge/search", "/files/upload", "/files/ask"),
    "notificacoes": ("/notifications", "/notifications/read"),
    "backup": ("/backup/export", "/backup/import"),
    "reuniao": ("/meeting/notes",),
    "clipboard": ("/clipboard/transform",),
    "tela": ("/screen_context",),
    "biblioteca": ("/plugins/catalog", "/plugins/install", "/plugins/import",
                   "/plugins/{name}/enabled", "/plugins/{name}/uninstall",
                   "/plugins/{name}/rollback"),
    "conectores": ("/connectors/status", "/connectors/rss",
                   "/connectors/wikipedia", "/connectors/osm",
                   "/ollama/models", "/ollama/pull"),
    "memoria": ("/memory/search", "/memory/remember"),
    "saude": ("/models/status", "/remira/status", "/telegram/status",
              "/remote_access/status"),
    "timeline": ("/task_timeline/{task_id}",),
}


def js_route_literals():
    """Rotas literais citadas no JS dos painéis (com concatenação de id)."""
    found = set()
    for literal in re.findall(r'"(/[a-z0-9_/.-]+(?:\?[^"]*)?)"', PANELS_JS):
        found.add(literal.split("?")[0])
    return found


class TestPanelMatrix(unittest.TestCase):
    def test_every_function_has_a_panel_and_tab(self):
        for panel in MATRIX:
            self.assertIn(f'id="panel-{panel}"', HTML, panel)
            self.assertIn(f'data-panel="{panel}"', HTML, panel)
            self.assertIn(f'id="status-{panel}"', HTML, panel)
            self.assertIn('aria-live="polite"', HTML)

    def test_panel_routes_exist_in_backend(self):
        for panel, routes in MATRIX.items():
            for route in routes:
                self.assertIn(route, ROUTES, f"{panel}: rota {route} não existe")

    def test_js_calls_every_matrix_route(self):
        literals = js_route_literals()
        # rotas com parâmetro são montadas por concatenação no JS
        prefixes = {"/routines/", "/approvals/", "/plugins/", "/task_timeline/"}
        for panel, routes in MATRIX.items():
            for route in routes:
                if "{" in route:
                    prefix = route.split("{")[0]
                    suffix = route.split("}", 1)[1]
                    self.assertIn(prefix, literals, f"{panel}: {route}")
                    if suffix:
                        self.assertIn(suffix, PANELS_JS, f"{panel}: {route}")
                else:
                    self.assertIn(route, literals, f"{panel}: JS não chama {route}")
        self.assertTrue(prefixes <= literals)

    def test_no_js_route_is_invented(self):
        for literal in js_route_literals():
            if literal.endswith("/"):
                self.assertTrue(
                    any(route.startswith(literal) for route in ROUTES), literal)
            elif any(route.endswith(literal) and "{" in route for route in ROUTES):
                pass  # sufixo de rota parametrizada montada por concatenação
            else:
                self.assertIn(literal, ROUTES, f"rota inventada no JS: {literal}")

    def test_every_panel_button_has_handler(self):
        panel_html = HTML[HTML.index('id="funcoes"'):HTML.index("Histórico</div>")]
        button_ids = re.findall(r'<button[^>]*\bid="([^"]+)"', panel_html)
        self.assertGreater(len(button_ids), 25)
        all_js = PANELS_JS + MAIN_JS + FEATURES_JS
        for button_id in button_ids:
            self.assertIn(f'$("{button_id}")', PANELS_JS, button_id)
        self.assertIn("panel-tab", all_js)

    def test_every_js_id_exists_in_html(self):
        html_ids = set(re.findall(r'\bid="([^"]+)"', HTML))
        for element_id in re.findall(r'\$\("([a-z0-9-]+)"\)', PANELS_JS):
            self.assertIn(element_id, html_ids, element_id)
        for element_id in re.findall(r'getElementById\("([a-z0-9-]+)"\)', PANELS_JS):
            self.assertIn(element_id, html_ids, element_id)

    def test_states_loading_empty_error_success(self):
        self.assertIn('"loading"', PANELS_JS)
        self.assertIn('"success"', PANELS_JS)
        self.assertIn('"error"', PANELS_JS)
        self.assertIn("aria-busy", PANELS_JS)
        self.assertIn("emptyNote", PANELS_JS)
        for kind in ("loading", "success", "error"):
            self.assertIn(f'.panel-status[data-kind="{kind}"]', CSS)

    def test_destructive_actions_confirm_first(self):
        for needle in ("Excluir a rotina", "Desfazer a última operação",
                       "Importar este backup", "Desinstalar", "Baixar o modelo",
                       "concedendo os escopos"):
            self.assertIn(needle, PANELS_JS)
        self.assertGreaterEqual(PANELS_JS.count("confirm("), 8)

    def test_screen_context_requires_explicit_confirmation(self):
        self.assertIn('id="screen-confirm"', HTML)
        self.assertIn('id="btn-screen-context" disabled', HTML)
        self.assertIn("confirm: true", PANELS_JS)

    def test_local_routines_preserved(self):
        # Atalhos locais antigos: mesma chave, listagem e botão de salvar.
        self.assertIn("myra-routines-v1", PANELS_JS)
        self.assertIn('id="routine-list"', HTML)
        self.assertIn('id="btn-save-local-routine"', HTML)
        self.assertIn('id="btn-save-routine"', HTML)

    def test_remira_and_daily_summary_still_reachable(self):
        self.assertIn('id="btn-remira"', HTML)
        self.assertIn('id="btn-remira-settings"', HTML)
        self.assertIn("/remira/stream", MAIN_JS)
        self.assertIn('data-panel="resumo"', HTML)

    def test_orb_eye_overlay_untouched_by_panels(self):
        self.assertNotIn("mascot", PANELS_JS)
        self.assertNotIn("overlay", PANELS_JS.lower().replace(
            "não toca no orb, no olho que segue nem no overlay", ""))
        self.assertNotIn(".eye", CSS[CSS.index("Painéis de funções"):])
        self.assertNotIn(".mascot", CSS[CSS.index("Painéis de funções"):])

    def test_identity_preserved(self):
        # Mesmas cores da logo/mascote; aba ativa usa o gradiente existente.
        self.assertIn("--myra-accent: #6366f1", CSS)
        self.assertIn("--myra-accent-2: #8b5cf6", CSS)
        self.assertIn("linear-gradient(135deg, var(--myra-accent)", CSS)
        self.assertIn(">MYRA<", HTML)

    def test_accessibility_basics(self):
        self.assertIn("button:focus-visible", CSS)
        self.assertIn("prefers-reduced-motion", CSS)
        self.assertIn('aria-label="Abrir configurações e funções"', HTML)
        self.assertIn("ArrowRight", PANELS_JS)  # setas entre abas

    def test_contrast_of_text_colors(self):
        def luminance(hex_color):
            channels = [int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
            channels = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
                        for c in channels]
            return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]

        def contrast(fg, bg):
            l1, l2 = sorted((luminance(fg), luminance(bg)), reverse=True)
            return (l1 + 0.05) / (l2 + 0.05)

        # texto principal/secundário nos dois temas (WCAG AA p/ texto pequeno)
        self.assertGreaterEqual(contrast("#e2e8f0", "#0f0f19"), 4.5)
        self.assertGreaterEqual(contrast("#94a3b8", "#0f0f19"), 4.5)
        self.assertGreaterEqual(contrast("#1e293b", "#f8fafc"), 4.5)
        self.assertGreaterEqual(contrast("#64748b", "#f8fafc"), 4.5)
        self.assertGreaterEqual(contrast("#b91c1c", "#f8fafc"), 4.5)  # erro tema claro
        self.assertGreaterEqual(contrast("#ffffff", "#4f46e5"), 4.5)  # aba ativa
        self.assertGreaterEqual(contrast("#ffffff", "#6d28d9"), 4.5)


if __name__ == "__main__":
    unittest.main()
