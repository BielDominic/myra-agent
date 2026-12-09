# -*- coding: utf-8 -*-
"""Widget reage a mensagens da interface e à música (fonte única).

Regressões reportadas após PR #23:
- /chat_activity gravava num dict isolado: widget não reagia ao chat.
- Música da plataforma não aparecia no widget (e vice-versa).
- Botão Widget do topo estava display:none!important no CSS legado.
"""
import re
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"


class LiveSyncRoutesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import agent
        from fastapi.testclient import TestClient
        from tasks.local_auth import get_or_create_local_token
        cls.agent = agent
        cls.client = TestClient(agent.app, raise_server_exceptions=False)
        cls.headers = {"Authorization": "Bearer " + get_or_create_local_token()}

    def setUp(self):
        self.agent._hub.limpar()
        from tasks import music
        music.limpar_estado_reproducao()

    def post(self, path, json=None):
        return self.client.post(path, headers=self.headers, json=json or {})

    def get(self, path):
        return self.client.get(path, headers=self.headers)

    def test_chat_activity_entra_no_hub_e_conclui(self):
        r = self.post("/chat_activity", {
            "active": True, "objetivo": "Oi, tudo bem?", "task_mode": True})
        self.assertEqual(r.status_code, 200)
        snap = self.get("/tasks/snapshot").json()["snapshot"]
        self.assertEqual(snap["origem"], "plataforma")
        self.assertEqual(snap["fase"], "planejando")
        self.assertEqual(snap["objetivo"], "Oi, tudo bem?")
        self.post("/chat_activity", {"active": False})
        snap = self.get("/tasks/snapshot").json()["snapshot"]
        self.assertEqual(snap["fase"], "concluida")
        self.assertTrue(snap["terminal"])

    def test_chat_comum_registra_pelo_roteador_sem_duplicar(self):
        # task_mode=false: ponte não registra; quem registra é a rota.
        self.post("/chat_activity", {
            "active": True, "objetivo": "Oi", "task_mode": False})
        snap = self.get("/tasks/snapshot").json()["snapshot"]
        self.assertIsNone(snap["task_id"])
        with patch.object(self.agent, "_identity") as ident:
            ident.identity_answer.return_value = "Sou a Myra."
            r = self.post("/v1/chat/completions", {
                "model": "myra-agent",
                "messages": [{"role": "user", "content": "quem é você?"}]})
        self.assertEqual(r.status_code, 200)
        snap = self.get("/tasks/snapshot").json()["snapshot"]
        self.assertEqual(snap["fase"], "concluida")
        self.assertEqual(len(snap["tarefas"]), 1)

    def test_musica_estado_compartilhado_e_comando_ao_dono(self):
        r = self.post("/music/state", {
            "playing": True, "fonte": "youtube", "titulo": "Faixa X",
            "artista": "Artista Y", "video_id": "dQw4w9WgXcQ",
            "origem": "plataforma"})
        self.assertEqual(r.status_code, 200)
        estado = self.get("/music/state").json()["tocando_agora"]
        self.assertTrue(estado["playing"])
        self.assertEqual(estado["titulo"], "Faixa X")
        self.assertEqual(estado["origem"], "plataforma")
        # Widget pede pausa: comando fica para o dono (plataforma).
        cmd = self.post("/music/command", {
            "acao": "pause", "destino": "plataforma",
            "origem": "widget"}).json()
        self.assertEqual(cmd["status"], "ok")
        pendentes = self.get(
            "/music/state?destino=plataforma&desde=0").json()["comandos"]
        self.assertEqual([c["acao"] for c in pendentes], ["pause"])
        # Dono confirma pausado; widget lê o mesmo estado.
        self.post("/music/state", {"playing": False, "origem": "plataforma"})
        estado = self.get("/music/state").json()["tocando_agora"]
        self.assertFalse(estado["playing"])
        # status geral também expõe tocando_agora
        self.assertIn("tocando_agora", self.get("/music/status").json())

    def test_musica_sem_dono_erro_honesto(self):
        r = self.post("/music/command", {"acao": "pause"})
        self.assertEqual(r.json()["status"], "erro")


class LiveSyncUiContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = (SRC / "desktop.html").read_text(encoding="utf-8")
        cls.js = (SRC / "desktop.js").read_text(encoding="utf-8")
        cls.platform = (SRC / "desktop-platform.js").read_text(
            encoding="utf-8")
        cls.widget_music = (SRC / "music.js").read_text(encoding="utf-8")
        cls.css = "".join((SRC / n).read_text(encoding="utf-8") for n in
                          ("desktop.css", "desktop-responsive-fix.css",
                           "desktop-polish.css", "desktop-platform.css"))

    def test_toggle_widget_visivel_rotulado_switch(self):
        self.assertIn("Widget ligado", self.html)
        self.assertIn('role="switch"', self.html)
        self.assertIn("Widget desligado", self.js)
        self.assertIn("set_widget_visible", self.js)
        self.assertIn("get_widget_visible", self.js)
        # Nenhum CSS pode esconder o toggle de novo.
        self.assertNotRegex(
            self.css,
            r"\.widget-visibility-button[^{]*\{[^}]*display\s*:\s*none")
        self.assertNotRegex(
            self.css,
            r"#widget-visibility-toggle[^{]*\{[^}]*display\s*:\s*none")

    def test_plataforma_publica_chat_e_musica(self):
        self.assertIn("/chat_activity", self.js)
        self.assertIn("task_mode", self.js)
        self.assertIn("/music/state", self.platform)
        self.assertIn("/music/command", self.platform)
        self.assertIn("music-now-playing", self.html)

    def test_widget_escuta_musica_e_comandos(self):
        self.assertIn("/music/state?destino=widget", self.widget_music)
        self.assertIn("/music/command", self.widget_music)
        self.assertIn("sincronizarMusica", self.widget_music)


if __name__ == "__main__":
    unittest.main()
