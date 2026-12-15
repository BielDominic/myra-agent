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

    def test_ui_popup_unico_na_plataforma(self):
        # Foto 0.26.47: widget e plataforma mostravam boas-vindas ao
        # mesmo tempo, sobrepostas e cortadas. Uma unica superficie:
        # a plataforma grande (install-flow). Widget nunca mostra.
        html = (ROOT / "src" / "index.html").read_text(encoding="utf-8")
        js = (ROOT / "src" / "first-run.js").read_text(encoding="utf-8")
        self.assertNotIn("welcome-popup", html)
        self.assertNotIn("loadWelcomePopup", js)
        desktop = (ROOT / "src" / "desktop.html").read_text(encoding="utf-8")
        self.assertIn("install-flow.js", desktop)
        self.assertNotIn("desktop-welcome.js", desktop)


if __name__ == "__main__":
    unittest.main()


class TermosMinimosWelcomeUsuarioTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        patcher = mock.patch.dict(os.environ, {"MYRA_DATA_DIR": self.tmp.name})
        patcher.start(); self.addCleanup(patcher.stop)

    def test_um_obrigatorio_opcionais_separados(self):
        consents = terms.terms("pt-BR")["consents"]
        self.assertEqual([c["id"] for c in consents if c["required"]], ["terms"])
        self.assertEqual([c["id"] for c in consents if not c["required"]],
                         ["learning", "diagnostics"])
        label = consents[0]["label"]
        for tema in ("Termos de Uso", "titularidade", "neste computador",
                     "ações sensíveis"):
            self.assertIn(tema, label)

    def test_aceite_unico_e_legado_sem_repedir(self):
        r = terms.accept_terms(terms.TERMS_VERSION, {"terms": True})
        self.assertEqual(r["status"], "ok")
        self.assertFalse(terms.consent_status()["needs_acceptance"])
        self.assertTrue(all(r["consents"][i] for i in
                            ("terms", "ownership", "local_data", "responsibility")))
        self.assertFalse(r["consents"]["learning"])
        # payload antigo (4 obrigatorios) tambem aceita
        r2 = terms.accept_terms(terms.TERMS_VERSION,
                                {"terms": True, "ownership": True,
                                 "local_data": True, "responsibility": True,
                                 "learning": True})
        self.assertEqual(r2["status"], "ok"); self.assertTrue(r2["consents"]["learning"])
        self.assertEqual(terms.accept_terms(terms.TERMS_VERSION, {})["status"], "erro")

    def test_welcome_so_usuario_com_layout_novo(self):
        # Notas curadas da versao atual, so user-facing (0.26.43: vidro
        # desfocado); nao prender o teste ao texto de uma versao antiga.
        for lang in ("pt-BR", "en"):
            rel = terms.release_notes(lang)
            tudo = " ".join(rel["novidades"] + rel["corrigido"] + rel["ajustes"]).lower()
            self.assertGreaterEqual(len(rel["novidades"]), 4)
            self.assertIn("whatsapp", tudo)
            for proibido in ("auth", "token", "callback", "tauri", "backend",
                             "asset", ".py", ".js", "scripts/", "consent.json",
                             "escopo", "oauth"):
                self.assertNotIn(proibido, tudo, (lang, proibido))

    def test_filtro_descarta_interno(self):
        itens = ["Nova função de agenda para o utilizador.",
                 "Callbacks OAuth deixam de ser isentos de auth.",
                 "Corrigido sintaxe em src/desktop.js (aspas)."]
        self.assertEqual(terms._welcome_filtro(itens),
                         ["Nova função de agenda para o utilizador."])

    def test_ui_opcionais_agrupados_recolhidos(self):
        js = (ROOT / "src" / "install-flow.js").read_text(encoding="utf-8")
        self.assertIn("consent-optional", js)
        self.assertIn("optionalGroup", js)
        welcome = (ROOT / "src" / "desktop-welcome.js").read_text(encoding="utf-8")
        self.assertIn("Ajustes", welcome)
        self.assertNotIn("Implementado", welcome)


class TermosTextoVisivelTests(unittest.TestCase):
    def test_texto_completo_antes_checkbox_sem_recolher(self):
        desktop = (ROOT / "src" / "desktop-welcome.js").read_text(encoding="utf-8")
        # ownership + secoes renderizados, scroll antes do checkbox
        self.assertIn("welcome-terms-scroll", desktop)
        self.assertIn("termos.ownership", desktop)
        self.assertIn("termos.secoes", desktop)
        self.assertLess(desktop.index("welcome-terms-scroll"),
                        desktop.index("welcome-release-accept"))
        self.assertNotIn("<details", desktop)
        # widget nao tem popup de termos (duplicava o da plataforma)
        html = (ROOT / "src" / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("welcome-terms", html)
        install = (ROOT / "src" / "install-flow.js").read_text(encoding="utf-8")
        self.assertIn("terms-scroll", install)
        self.assertLess(install.index("terms-scroll"),
                        install.index("install-consents"))
        for lang in ("pt-BR", "en"):
            t = terms.terms(lang)
            self.assertEqual(len(t["secoes"]), 12)
            self.assertIn("GABRIEL ENRIQUE S.C.", t["ownership"])
