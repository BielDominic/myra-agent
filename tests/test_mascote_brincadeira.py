"""Brincadeira do mascote (video Gabriel 2026-12-15).

Sem reacao ao tocar e olhos deformados/fundidos ao clicar/arrastar.
Trava: folga geometrica entre olhos em toda expressao aprovada,
olhar limitado, reacoes so no idle/sucesso (trabalho manda), sem
balao de hover e squash saudavel no CSS.
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ORB = (ROOT / "src" / "mascot-orb.js").read_text(encoding="utf-8")
CSS = (ROOT / "src" / "style.css").read_text(encoding="utf-8")


class MascoteBrincadeiraTest(unittest.TestCase):
    def test_olhos_nunca_fundem(self):
        largura = int(re.search(r"eyeWidth = (\d+)", ORB).group(1))
        gap = int(re.search(r"eyeGap = (\d+)", ORB).group(1))
        # maior escala aprovada (surprised 1.22): meia-largura de cada
        # olho tem de caber em metade do gap com folga visivel.
        self.assertLess(largura * 1.22 / 2, gap / 2 - 6)
        for expr in ("beaming", "surprised", "sleepy", "sad"):
            self.assertIn(f'olhos("{expr}"', ORB)

    def test_olhar_limitado_sem_deformar(self):
        self.assertIn("Math.max(-0.65, Math.min(0.65", ORB)
        self.assertNotIn("Math.max(-1, Math.min(1, v / 420))", ORB)

    def test_reacoes_so_idle_e_sem_balao_hover(self):
        for evento in ("pointerenter", "pointerdown", "pointermove",
                       "pointerup", "click"):
            self.assertIn(f'addEventListener("{evento}"', ORB)
        self.assertIn('this._state === "idle" || this._state === "success"',
                      ORB)
        # passar perto reage no mascote, nunca abre balao/tooltip
        self.assertNotIn("mascot-balloon", ORB)
        # arrastar nao vira toque; duplo clique continua a alternar
        self.assertIn("__myraOrbDraggedAt", ORB)
        self.assertIn("myra-orb-quick-actions", ORB)

    def test_squash_saudavel_css(self):
        for react in ("apertado", "toque", "perto", "arrastando"):
            self.assertIn(f'data-react="{react}"', CSS)
        self.assertIn("prefers-reduced-motion", CSS)


if __name__ == "__main__":
    unittest.main()
