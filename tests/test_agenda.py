# -*- coding: utf-8 -*-
import os, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["MYRA_DATA_DIR"] = tempfile.mkdtemp(prefix="myra-agenda-")
from tasks import agenda, daily_briefing as db  # noqa: E402

class AgendaTests(unittest.TestCase):
    def test_crud_split_and_history_any_year(self):
        a = agenda.create({"titulo": "Dentista", "data": "2024-03-10", "hora": "09:30",
                           "tipo": "agendamento", "responsavel": "usuario"})
        b = agenda.create({"titulo": "Pesquisar voos", "data": "2027-01-05",
                           "tipo": "trabalho", "responsavel": "myra"})
        self.assertEqual(agenda.month(2024, 3)["itens"][0]["id"], a["id"])
        self.assertEqual(agenda.month(2027, 1)["seguinte"], {"ano": 2027, "mes": 2})
        self.assertEqual(agenda.month(2026, 12)["seguinte"], {"ano": 2027, "mes": 1})
        self.assertEqual(agenda.month(2026, 1)["anterior"], {"ano": 2025, "mes": 12})
        h = agenda.history()
        self.assertIn(b["id"], [i["id"] for i in h["myra_faz"]])
        self.assertIn(a["id"], [i["id"] for i in h["voce_faz"]])
        # edição fácil de reconhecer depois
        e = agenda.update(a["id"], {"titulo": "Dentista (remarcado)", "data": "2024-03-12"})
        self.assertTrue(e["editado_em"])
        self.assertEqual(e["edicoes"][-1]["campos"], ["data", "titulo"])
        self.assertEqual(agenda.history()["editados_recentes"][0]["id"], a["id"])
        agenda.update(b["id"], {"estado": "feito"})
        self.assertNotIn(b["id"], [i["id"] for i in agenda.history()["myra_faz"]])
        self.assertTrue(agenda.delete(b["id"]))

    def test_city_manual_and_location_both(self):
        s = db.save_settings({"cidade": "Dublin", "cidade_modo": "manual"})
        self.assertEqual(s["cidade_modo"], "manual")
        s = db.save_settings({"cidade_modo": "localizacao", "latitude": 53.35,
                              "longitude": -6.26, "cidade_detectada": "Dublin"})
        self.assertEqual(s["latitude"], 53.35)
        self.assertEqual(db.load_settings()["cidade"], "Dublin")  # manual preservada
        with self.assertRaises(ValueError):
            db.save_settings({"latitude": 999})
        out = db.build(settings={**s, "consentimento": {**s["consentimento"], "clima": True}},
                       fontes={"clima": lambda: db._clima("", {**s, "latitude": None})})
        self.assertIn("manualmente", out["secoes"]["clima"])

    def test_lembretes_section_visible(self):
        js = (Path(__file__).resolve().parents[1] / "src" / "agenda.js").read_text(encoding="utf-8")
        for frag in ("ag-lembretes-section", "Lembretes", "Adicionar lembrete",
                     "data-ag-lem='atrasados'", 'i.tipo === "lembrete"'):
            self.assertIn(frag, js)
        lem = agenda.create({"titulo": "Ligar para a mãe", "data": "2026-12-11",
                             "hora": "18:00", "tipo": "lembrete", "responsavel": "usuario"})
        self.assertIn(lem["id"], [i["id"] for i in agenda.history()["itens"]
                                  if i["tipo"] == "lembrete"])

    def test_lembrete_por_prompt_plataforma_e_widget(self):
        import datetime as _dt
        agora = _dt.datetime(2026, 12, 10, 21, 35)
        item, conf = agenda.create_reminder_from_prompt(
            "me lembra de ligar para a mãe amanhã às 18h", agora=agora)
        self.assertEqual((item["tipo"], item["data"], item["hora"]),
                         ("lembrete", "2026-12-11", "18:00"))
        self.assertIn("seção Lembretes", conf)
        # aparece na Agenda (histórico/seção lê daqui)
        self.assertIn(item["id"], [i["id"] for i in agenda.history()["itens"]
                                   if i["tipo"] == "lembrete"])
        for nao in ("quais são os meus lembretes?", "lembra do que eu disse?",
                    "toca uma música do Queen", "oi"):
            self.assertIsNone(agenda.parse_reminder_request(nao, agora=agora))
        # os dois caminhos ligados no backend: chat (plataforma/voz) e
        # /task_simple (widget)
        src = (Path(__file__).resolve().parents[1] / "agent.py").read_text(encoding="utf-8")
        self.assertGreaterEqual(src.count("_deterministic_prompt"), 3)  # chat+task+voz

    def test_tudo_agenda_por_prompt(self):
        import datetime as _dt
        agora = _dt.datetime(2026, 12, 10, 21, 35)
        h = agenda.handle_agenda_prompt
        item, conf = h("marca reunião com a Ana amanhã às 15h ana@ex.com", agora=agora)
        self.assertTrue(item["link"].startswith("https://meet.jit.si/"))
        self.assertIn(item["link"], conf)
        ev, _ = h("cria um evento festa da empresa dia 20 de dezembro às 19h", agora=agora)
        self.assertEqual((ev["tipo"], ev["data"]), ("evento", "2026-12-20"))
        ag, _ = h("agenda ortodontista dia 15/12 às 9:30", agora=agora)
        self.assertEqual(ag["tipo"], "agendamento")
        tr, _ = h("adiciona uma tarefa para você pesquisar voos amanhã", agora=agora)
        self.assertEqual((tr["tipo"], tr["responsavel"], tr["titulo"]),
                         ("trabalho", "myra", "pesquisar voos"))
        _, resp = h("o que tenho amanhã na agenda?", agora=agora)
        self.assertIn("Reunião com a Ana", resp)
        rem, _ = h("remarca ortodontista para dia 16/12 às 10h", agora=agora)
        self.assertEqual((rem["data"], rem["hora"]), ("2026-12-16", "10:00"))
        h("cancela o evento festa da empresa", agora=agora)
        self.assertNotIn(ev["id"], [i["id"] for i in agenda.history()["itens"]])
        for nao in ("toca uma música do Queen", "abre o Google",
                    "cria um documento sobre gatos", "oi"):
            self.assertIsNone(h(nao, agora=agora))

if __name__ == "__main__":
    unittest.main()

class MeetingTests(unittest.TestCase):
    def test_create_meeting_link_and_invite_import(self):
        r = agenda.create_meeting({"titulo": "Reunião com cliente", "data": "2026-12-15",
                                   "hora": "10:00", "contatos": "ana@ex.com, bob@ex.com"})
        self.assertTrue(r["link"].startswith("https://meet.jit.si/Myra-Reuniao-com-cliente-"))
        self.assertIn(r["link"], r["convite"])
        self.assertEqual(r["contatos"], ["ana@ex.com", "bob@ex.com"])
        emails = [{"assunto": "Convite: Sync semanal",
                   "corpo": "Olá! Reunião em 2026-12-16 14:30. Entrar: https://meet.google.com/abc-defg-hij"},
                  {"assunto": "Newsletter", "corpo": "sem reunião aqui"},
                  {"assunto": "Sync", "corpo": "2026-12-16 https://meet.google.com/abc-defg-hij"}]
        out = agenda.import_email_invites(emails)
        self.assertEqual(len(out["criados"]), 1)  # sem duplicar
        item = out["criados"][0]
        self.assertEqual((item["data"], item["hora"], item["link"]),
                         ("2026-12-16", "14:30", "https://meet.google.com/abc-defg-hij"))
