# -*- coding: utf-8 -*-
import datetime
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["MYRA_DATA_DIR"] = tempfile.mkdtemp(prefix="myra-briefing-")

from tasks import daily_briefing as db  # noqa: E402


class DailyBriefingTests(unittest.TestCase):
    def setUp(self):
        db.save_settings(json_clone(db.DEFAULTS))

    def test_defaults_consent_off(self):
        s = db.load_settings()
        self.assertEqual(s["horario"], "08:00")
        self.assertFalse(any(s["consentimento"].values()))
        self.assertTrue(s["superficies"]["widget"])

    def test_save_validates_time_and_persists(self):
        with self.assertRaises(ValueError):
            db.save_settings({"horario": "25:99"})
        s = db.save_settings({"horario": "07:30", "cidade": "Dublin",
                              "consentimento": {"clima": True},
                              "secoes": {"noticias": False},
                              "superficies": {"voz": True}})
        self.assertEqual(db.load_settings()["horario"], "07:30")
        self.assertTrue(s["consentimento"]["clima"])
        self.assertFalse(s["secoes"]["noticias"])
        self.assertTrue(s["superficies"]["voz"])

    def test_build_respects_consent_and_sections(self):
        s = db.save_settings({"consentimento": {"clima": True},
                              "secoes": {"noticias": False}})
        out = db.build(settings=s, fontes={
            "clima": lambda: "Clima em Dublin: 9°C",
            "emails": lambda: "NÃO DEVIA LER",
            "tarefas": lambda: "Resumo do dia: 1 tarefa"})
        self.assertIn("privacidade", out["secoes"]["emails"])
        self.assertNotIn("NÃO DEVIA", out["texto"])
        self.assertIn("9°C", out["texto"])
        self.assertNotIn("noticias", out["secoes"])

    def test_section_error_does_not_break(self):
        s = db.save_settings({"consentimento": {"clima": True}})
        def boom():
            raise RuntimeError("offline")
        out = db.build(settings=s, fontes={"clima": boom,
                                           "tarefas": lambda: "ok"})
        self.assertIn("Não consegui", out["secoes"]["clima"])
        self.assertIn("ok", out["texto"])

    def test_due(self):
        s = db.save_settings({"horario": "08:00"})
        self.assertFalse(db.due(datetime.datetime(2026, 12, 11, 7, 59), s))
        self.assertTrue(db.due(datetime.datetime(2026, 12, 11, 8, 0), s))
        db.mark_fired(datetime.date(2026, 12, 11))
        self.assertFalse(db.due(datetime.datetime(2026, 12, 11, 9, 0)))

    def test_calendar_ics_today(self):
        ics = Path(os.environ["MYRA_DATA_DIR"]) / "cal.ics"
        hoje = datetime.date.today().strftime("%Y%m%d")
        ics.write_text("BEGIN:VCALENDAR\nBEGIN:VEVENT\n"
                       f"DTSTART:{hoje}T100000\nSUMMARY:Reunião teste\n"
                       "END:VEVENT\nEND:VCALENDAR\n", encoding="utf-8")
        self.assertIn("Reunião teste", db._calendario(str(ics)))


def json_clone(value):
    import copy
    return copy.deepcopy(value)


if __name__ == "__main__":
    unittest.main()
