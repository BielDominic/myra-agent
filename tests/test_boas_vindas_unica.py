# -*- coding: utf-8 -*-
"""Boas-vindas unica (foto Gabriel 0.26.47): widget e plataforma
mostravam dois popups sobrepostos/cortados e a logo aparecia
quebrada ("MYF") porque src/assets/myra-logo.png (binario) nao
viaja na publicacao. Correcao: uma unica boas-vindas responsiva
centrada na plataforma, logo oficial embutida como texto a partir
da fonte oficial, termos so quando mudaram, aceite persistente.
"""
import base64
import hashlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tasks import terms

ROOT = Path(__file__).resolve().parent.parent


def rd(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


class BoasVindasUnicaTests(unittest.TestCase):
    def test_widget_sem_popup_boas_vindas(self):
        self.assertNotIn("welcome-popup", rd("src/index.html"))
        self.assertNotIn("loadWelcomePopup", rd("src/first-run.js"))
        self.assertNotIn("Aceitar e continuar", rd("src/index.html"))

    def test_plataforma_unica_superficie(self):
        desktop = rd("src/desktop.html")
        self.assertIn("install-flow.js", desktop)
        self.assertNotIn("desktop-welcome.js", desktop)
        flow = rd("src/install-flow.js")
        self.assertIn("passoBoasVindas", flow)
        # termos so quando mudaram (needs_acceptance), nunca sempre
        self.assertIn("precisa=!!welcome.needs_acceptance", flow)
        self.assertIn("if(precisa)", flow)

    def test_cartao_centrado_responsivo(self):
        flow = rd("src/install-flow.js")
        self.assertIn("width:min(720px,100%)", flow)
        self.assertIn("margin:auto", flow)
        self.assertIn("max-height:calc(100dvh - 28px)", flow)
        self.assertIn("overflow-wrap:break-word", flow)
        self.assertIn("clamp(21px,5vw,26px)", flow)
        self.assertNotIn("96vw", flow)

    def test_logo_oficial_embutida_da_fonte(self):
        js = rd("src/brand-logo.js")
        self.assertIn("data:image/jpeg;base64,", js)
        self.assertIn("window.myraLogoSrc", js)
        # data URI leve derivado da fonte oficial (192px, performance)
        import re
        bloco = js.split("base64,' +", 1)[1].split(";", 1)[0]
        b64 = "".join(re.findall(r"'([A-Za-z0-9+/=]+)'", bloco))
        raw = base64.b64decode(b64)
        self.assertEqual(
            hashlib.sha256(raw).hexdigest(),
            "d53192c0e71f3782600df386a06eabce20c61bd773b43b09e56ea4f65afbda64")
        for pagina in ("src/desktop.html", "src/index.html"):
            self.assertIn("brand-logo.js", rd(pagina), pagina)


class AceitePersisteTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        patcher = mock.patch.dict(os.environ, {"MYRA_DATA_DIR": self.tmp.name})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_aceite_persiste_e_termos_so_se_mudaram(self):
        self.assertTrue(terms.consent_status()["needs_acceptance"])
        r = terms.accept_terms(terms.TERMS_VERSION, {"terms": True})
        self.assertEqual(r["status"], "ok")
        # reabrir (nova leitura do disco): continua aceito
        self.assertFalse(terms.consent_status()["needs_acceptance"])
        popup = terms.welcome_popup("pt-BR")
        self.assertFalse(popup["needs_acceptance"])
        # atualizacao de app sem mudanca de termos: sem novo aceite
        state = terms._read_state()
        state["seen_app_version"] = "0.0.1"
        terms._write_state(state)
        popup = terms.welcome_popup("pt-BR")
        self.assertTrue(popup["mostrar"])          # novidades sim
        self.assertFalse(popup["needs_acceptance"])  # termos nao


if __name__ == "__main__":
    unittest.main()
