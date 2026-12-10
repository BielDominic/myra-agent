# -*- coding: utf-8 -*-
"""Boas-vindas pop-up + termos/consentimento versionado."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tasks import terms

ROOT = Path(__file__).resolve().parent.parent


class TermsWelcomeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        patcher = mock.patch.dict(os.environ, {"MYRA_DATA_DIR": self.tmp.name})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_primeira_vez_mostra_e_precisa_aceite(self):
        popup = terms.welcome_popup("pt-BR")
        self.assertTrue(popup["mostrar"])
        self.assertTrue(popup["primeira_vez"])
        self.assertTrue(popup["needs_acceptance"])
        self.assertTrue(popup["novidades"])
        self.assertEqual(popup["termos"]["version"], terms.TERMS_VERSION)

    def test_aceite_registra_versao_e_nao_repete(self):
        resultado = terms.accept_terms(terms.TERMS_VERSION, {c["id"]: True for c in terms.CONSENTS if c["required"]})
        self.assertEqual(resultado["status"], "ok")
        self.assertEqual(resultado["accepted_version"], terms.TERMS_VERSION)
        self.assertFalse(terms.welcome_popup("pt-BR")["mostrar"])

    def test_versao_errada_recusada(self):
        self.assertEqual(terms.accept_terms("0.0")["status"], "erro")
        self.assertTrue(terms.consent_status()["needs_acceptance"])

    def test_fechar_sem_aceite_volta_fechar_apos_aceite_nao(self):
        terms.mark_welcome_seen()
        # termos ainda não aceitos: continua mostrando
        self.assertTrue(terms.welcome_popup("pt-BR")["mostrar"])
        terms.accept_terms(terms.TERMS_VERSION, {c["id"]: True for c in terms.CONSENTS if c["required"]})
        self.assertFalse(terms.welcome_popup("pt-BR")["mostrar"])

    def test_atualizacao_mostra_de_novo(self):
        terms.accept_terms(terms.TERMS_VERSION, {c["id"]: True for c in terms.CONSENTS if c["required"]})
        state = terms._read_state()
        state["seen_app_version"] = "0.0.1"
        terms._write_state(state)
        popup = terms.welcome_popup("en")
        self.assertTrue(popup["mostrar"])
        self.assertTrue(popup["atualizou"])
        self.assertFalse(popup["needs_acceptance"])

    def test_termos_completos_pt_en_sem_garantia_absoluta(self):
        for lang in ("pt-BR", "en"):
            texto = " ".join(s["titulo"] + s["texto"]
                             for s in terms.terms(lang)["secoes"]).lower()
            for tema in ("privac", "micro", "automa", "conector" if lang == "pt-BR" else "connector",
                         "plugin", "modelo" if lang == "pt-BR" else "model",
                         "rollback", "export", "revog" if lang == "pt-BR" else "revoke"):
                self.assertIn(tema, texto, (lang, tema))
        pt = " ".join(s["texto"] for s in terms.terms("pt-BR")["secoes"])
        self.assertIn("sem garantia", pt)
        self.assertIn("não garante proteção legal absoluta", pt)
        self.assertIn("revisão jurídica", pt)

    def test_ui_popup_existe(self):
        html = (ROOT / "src" / "index.html").read_text(encoding="utf-8")
        js = (ROOT / "src" / "first-run.js").read_text(encoding="utf-8")
        self.assertIn("welcome-popup", html)
        self.assertIn("/welcome/popup", js)
        self.assertIn("consentimentos na plataforma grande", js)


if __name__ == "__main__":
    unittest.main()
