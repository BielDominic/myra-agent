"""Sem faixa no topo: o widget e o unico a mostrar o estado.

Foto 2026-12-20: banner "MYRA executando - browser_new_tab" no topo
duplicando o widget compacto "Navegando". Removidos o banner e a
pilula de estado do overlay em todos os estados; ficam a borda de
atividade, o alvo e o cursor do controle do PC.
"""
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
HTML = (ROOT / "src/overlay.html").read_text(encoding="utf-8")
JS = (ROOT / "src/overlay.js").read_text(encoding="utf-8")
CSS = (ROOT / "src/overlay.css").read_text(encoding="utf-8")


class TestSemFaixaTopo(unittest.TestCase):
    def test_sem_banner_nem_pilula_no_html(self):
        for trecho in ("activity-banner", "activity-text", "activity-dot",
                       'id="state"', "state-label", "state-dot",
                       "MYRA trabalhando", "MYRA pronta"):
            self.assertNotIn(trecho, HTML)

    def test_sem_texto_de_estado_no_js(self):
        for trecho in ("activityBanner", "activityText", "state-label",
                       "MYRA executando", "MYRA observando",
                       "MYRA interagindo", "MYRA pronta",
                       "Tarefa concluída", "Tarefa com erro",
                       "Reconectando ao MYRA"):
            self.assertNotIn(trecho, JS)

    def test_sem_css_da_faixa(self):
        for trecho in (".activity-banner", ".activity-dot",
                       ".state {", ".state-dot", "myra-dot"):
            self.assertNotIn(trecho, CSS)

    def test_overlay_continua_com_borda_alvo_cursor(self):
        self.assertIn('id="activity-border"', HTML)
        self.assertIn('id="target"', HTML)
        self.assertIn('id="cursor"', HTML)
        self.assertIn("activityBorder.classList.toggle", JS)
        self.assertIn("void setOverlayVisible(true);", JS)
        self.assertIn("void setOverlayVisible(false);", JS)
        self.assertIn(".activity-border.active", CSS)


if __name__ == "__main__":
    unittest.main()
