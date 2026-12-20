# -*- coding: utf-8 -*-
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["MYRA_DATA_DIR"] = tempfile.mkdtemp(prefix="myra-briefing-persist-")
from tasks import daily_briefing as db  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / "src/daily-briefing.js").read_text(encoding="utf-8")


class PersistenciaTest(unittest.TestCase):
    def setUp(self):
        db.save_settings({"ativo": True, "consentimento": {
            "emails": False, "calendario": False,
            "transito": False, "clima": False}})

    def test_ativar_reabrir_resumo_reconhece(self):
        db.save_settings({"consentimento": {"emails": True, "clima": True},
                          "secoes": {"emails": True, "clima": True}})
        # "reabrir": reler do disco (fonte unica) sem cache
        s = db.load_settings()
        self.assertTrue(s["consentimento"]["emails"])
        self.assertTrue(s["consentimento"]["clima"])
        out = db.build(fontes={"emails": lambda: "E-mails: 1 novo",
                               "clima": lambda: "Clima: 9°C"})
        self.assertIn("1 novo", out["texto"])
        self.assertNotIn("desligada por privacidade", out["secoes"]["emails"])

    def test_campo_opcional_invalido_nao_bloqueia_permissoes(self):
        s = db.save_settings({"consentimento": {"emails": True},
                              "noticias_rss": "http://invalido",
                              "calendario_ics": "sem-extensao"})
        self.assertTrue(db.load_settings()["consentimento"]["emails"])
        self.assertTrue(s.get("_avisos"))

    def test_nunca_reset_por_erro_ou_disparo(self):
        db.save_settings({"consentimento": {"emails": True}})
        db.mark_fired()
        self.assertTrue(db.load_settings()["consentimento"]["emails"])
        # ficheiro corrompido: leitura nao apaga nem sobrescreve
        path = db._path()
        path.write_text("{corrompido", encoding="utf-8")
        db.load_settings()
        self.assertEqual(path.read_text(encoding="utf-8"), "{corrompido")
        self.assertTrue(path.with_suffix(".json.corrompido").exists())

    def test_so_desativa_explicitamente(self):
        db.save_settings({"consentimento": {"emails": True}})
        db.save_settings({"horario": "07:00"})  # save parcial nao reseta
        self.assertTrue(db.load_settings()["consentimento"]["emails"])
        db.save_settings({"consentimento": {"emails": False}})
        self.assertFalse(db.load_settings()["consentimento"]["emails"])

    def test_frontend_autosave_readback_erro_visivel(self):
        self.assertIn("guardarLogo", JS)
        self.assertIn('panel.addEventListener("change"', JS)
        self.assertIn("Guardado ✓", JS)
        self.assertIn("Erro ao guardar", JS)
        self.assertIn("data-db-consent", JS)
        # read-back depois do POST
        i_post = JS.index('api("/daily-briefing/settings", payload)')
        i_get = JS.index('api("/daily-briefing/settings")', i_post)
        self.assertLess(i_post, i_get)


if __name__ == "__main__":
    unittest.main()
