"""Sem M/MYRA no widget: so o mascote, em todos os estados."""
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
HTML = (ROOT / "src/index.html").read_text(encoding="utf-8")
CSS = (ROOT / "src/widget-design.css").read_text(encoding="utf-8")


class TestWidgetSemM(unittest.TestCase):
    def test_sem_label_myra_no_widget(self):
        self.assertNotIn(">MYRA</span>", HTML)
        self.assertNotIn('class="brand-logo"', HTML)
        self.assertNotIn('src="assets/myra-logo', HTML)

    def test_mascote_em_todos_os_estados(self):
        for mascote in ('id="mascot"', 'id="mascot-running"',
                        'id="mascot-done"', 'id="mascot-error"'):
            self.assertIn(mascote, HTML)

    def test_trava_final_esconde_label_e_logo(self):
        self.assertIn(
            '.island .widget-brand .label,.island .header>.label,'
            '.island .brand-logo,.island img[src*="myra-logo"]'
            '{display:none!important}', CSS)


if __name__ == "__main__":
    unittest.main()
