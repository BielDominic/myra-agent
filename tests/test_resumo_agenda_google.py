# -*- coding: utf-8 -*-
"""Resumo lê a Agenda interna; Google sincroniza para ela sem duplicar;
nome da música no compacto rola calmo em vez de cortar."""
import datetime
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["MYRA_DATA_DIR"] = tempfile.mkdtemp(prefix="myra-agenda-google-")

from tasks import agenda, daily_briefing as db, google_calendar as gc  # noqa: E402

HOJE = datetime.date.today()


class ResumoAgendaGoogleTests(unittest.TestCase):
    def setUp(self):
        agenda._save([])
        try:
            gc._path().unlink()
        except OSError:
            pass
        db.save_settings({"secoes": {"calendario": True},
                          "consentimento": {"calendario": True}})

    def test_resumo_le_agenda_interna_eventos_lembretes_reunioes(self):
        agenda.create({"titulo": "Dentista", "data": HOJE.isoformat(),
                       "hora": "09:30", "tipo": "evento"})
        agenda.create({"titulo": "Ligar para a mãe", "data": HOJE.isoformat(),
                       "hora": "18:00", "tipo": "lembrete"})
        agenda.create_meeting({"titulo": "Reunião com Ana",
                               "data": HOJE.isoformat(), "hora": "15:00"})
        agenda.create({"titulo": "Já feito", "data": HOJE.isoformat(),
                       "tipo": "evento"})
        feito = [i for i in agenda.history()["itens"]
                 if i["titulo"] == "Já feito"][0]
        agenda.update(feito["id"], {"estado": "feito"})
        texto = db._calendario("", HOJE)
        for frag in ("Agenda de hoje (calendário da Myra)", "09:30 Dentista",
                     "Ligar para a mãe (lembrete)", "Reunião com Ana",
                     "entrar: https://meet.jit.si/",
                     "Google Calendar desconectado"):
            self.assertIn(frag, texto)
        self.assertNotIn("Já feito", texto)

    def test_google_sync_upsert_sem_duplicar_e_remove_cancelado(self):
        agenda.create({"titulo": "Dentista", "data": HOJE.isoformat(),
                       "hora": "09:30", "tipo": "evento"})
        def _dt(hora):
            return datetime.datetime.combine(
                HOJE, datetime.time(hora, 30 if hora == 9 else 0)
            ).astimezone().isoformat()
        eventos = [
            {"id": "g1", "summary": "Dentista", "status": "confirmed",
             "start": {"dateTime": _dt(9)}},
            {"id": "g2", "summary": "Call cliente", "status": "confirmed",
             "location": "Escritório",
             "hangoutLink": "https://meet.google.com/abc-defg-hij",
             "start": {"dateTime": _dt(11)}},
        ]
        gc._save({"access_token": "x", "refresh_token": "y",
                  "expires_at": 9999999999, "conta": "user@exemplo.com"})
        with mock.patch.object(gc, "_get_json",
                               return_value={"items": eventos}):
            r1 = gc.sync(force=True, hoje=HOJE)
            r2 = gc.sync(force=True, hoje=HOJE)  # de novo: nada duplica
        self.assertEqual(r1["duplicados_evitados"], 1)  # Dentista manual
        self.assertEqual(r1["criados"], 1)
        self.assertEqual(r2["criados"], 0)
        titulos = [i["titulo"] for i in agenda.items_do_dia(HOJE.isoformat())]
        self.assertEqual(titulos.count("Dentista"), 1)
        self.assertEqual(titulos.count("Call cliente"), 1)
        texto = db._calendario("", HOJE)
        self.assertIn("Call cliente", texto)
        self.assertIn("Google Calendar conectado (user@exemplo.com)", texto)
        # Cancelado no Google sai da Agenda na próxima sincronização.
        with mock.patch.object(gc, "_get_json", return_value={"items": []}):
            r3 = gc.sync(force=True, hoje=HOJE)
        self.assertEqual(r3["removidos"], 1)
        self.assertNotIn("Call cliente",
                         [i["titulo"] for i in agenda.items_do_dia(HOJE.isoformat())])
        # Desconectar só explícito; itens sincronizados ficam.
        gc.disconnect()
        self.assertFalse(gc.status()["conectado"])

    def test_google_nao_configurado_honesto_e_callback_state(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("MYRA_GOOGLE_CLIENT_ID", None)
            os.environ.pop("MYRA_GOOGLE_CLIENT_SECRET", None)
            st = gc.status()
            self.assertFalse(st["conectado"])
            self.assertFalse(st["configurado"])
            self.assertIn("ainda não ativado", st["motivo"])
            self.assertTrue(gc.auth_url()["precisa_proprietario"])
        self.assertEqual(gc.callback("codigo", "state-errado")["status"], "erro")

    def test_ics_antigo_importa_para_agenda_sem_duplicar(self):
        ics = Path(os.environ["MYRA_DATA_DIR"]) / "cal.ics"
        ics.write_text(
            "BEGIN:VCALENDAR\nBEGIN:VEVENT\nUID:abc-1\n"
            f"DTSTART:{HOJE.strftime('%Y%m%d')}T100000\n"
            "SUMMARY:Reunião teste\nEND:VEVENT\nEND:VCALENDAR\n",
            encoding="utf-8")
        self.assertIn("Reunião teste", db._calendario(str(ics), HOJE))
        db._calendario(str(ics), HOJE)
        self.assertEqual(
            [i["titulo"] for i in agenda.items_do_dia(HOJE.isoformat())]
            .count("Reunião teste"), 1)

    def test_permissao_calendario_persiste_ate_desativar(self):
        db.save_settings({"consentimento": {"calendario": True},
                          "secoes": {"calendario": True}})
        # Save de outra preferência não mexe na permissão.
        db.save_settings({"horario": "07:45"})
        s = db.load_settings()
        self.assertTrue(s["consentimento"]["calendario"])
        self.assertTrue(s["secoes"]["calendario"])
        db.save_settings({"consentimento": {"calendario": False}})
        self.assertFalse(db.load_settings()["consentimento"]["calendario"])

    def test_resumo_1x_dia_automatico_manual_nao_insiste(self):
        import datetime as _dt
        dia = _dt.date(2026, 12, 12)
        db.save_settings({"horario": "08:00"})
        # Limpa disparo anterior gravando outro dia via claim manual.
        db.claim_today(manual=True, day=_dt.date(2026, 12, 11))
        self.assertTrue(db.claim_today(manual=False, day=dia))
        self.assertFalse(db.claim_today(manual=False, day=dia))
        self.assertFalse(db.claim_today(manual=False, day=dia))
        # Manual mostra sempre, mas nao rearma o automatico.
        self.assertTrue(db.claim_today(manual=True, day=dia))
        self.assertFalse(db.claim_today(manual=False, day=dia))
        self.assertTrue(db.claim_today(manual=False,
                                       day=_dt.date(2026, 12, 13)))
        # Guardar preferencias nao apaga o disparo do dia.
        db.save_settings({"horario": "09:00"})
        self.assertEqual(db.load_settings()["ultimo_disparo"],
                         "2026-12-13")

    def test_ui_google_e_marquee_sem_corte(self):
        raiz = Path(__file__).resolve().parents[1]
        agenda_js = (raiz / "src/agenda.js").read_text(encoding="utf-8")
        briefing_js = (raiz / "src/daily-briefing.js").read_text(encoding="utf-8")
        music_js = (raiz / "src/music.js").read_text(encoding="utf-8")
        css = (raiz / "src/widget-design.css").read_text(encoding="utf-8")
        for frag in ("Conectar Google Calendar", "/agenda/google/status",
                     "/agenda/google/sync", "/agenda/google/disconnect",
                     "resumo diário lê daqui"):
            self.assertIn(frag, agenda_js)
        for frag in ("Calendário do resumo", "Agenda da própria interface",
                     "Conectar Google Calendar"):
            self.assertIn(frag, briefing_js)
        self.assertNotIn("db-ics", briefing_js)
        # Marquee remede ao mudar largura e rola calmo (~22px/s).
        for frag in ("ResizeObserver", "medirMarquee", "22 / 0.6"):
            self.assertIn(frag, music_js)
        self.assertIn("flex:1 1 0!important", css)
        self.assertIn("text-overflow:clip!important", css)


if __name__ == "__main__":
    unittest.main()
