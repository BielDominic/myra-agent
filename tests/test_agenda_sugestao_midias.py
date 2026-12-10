# -*- coding: utf-8 -*-
import datetime, os, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["MYRA_DATA_DIR"] = tempfile.mkdtemp(prefix="myra-sugestao-")
from tasks import agenda, media_library  # noqa: E402

AGORA = datetime.datetime(2026, 12, 10, 21, 0)

class SugestaoEventoTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.mkdtemp(prefix="myra-sugestao-")
        self._old = os.environ.get("MYRA_DATA_DIR")
        os.environ["MYRA_DATA_DIR"] = self._tmp
        self.addCleanup(lambda: os.environ.__setitem__("MYRA_DATA_DIR", self._old) if self._old else os.environ.pop("MYRA_DATA_DIR", None))

    def test_detecta_sem_comando_e_sim_cria(self):
        r = agenda.detect_event_suggestion("tenho dentista amanhã às 15h", agora=AGORA)
        self.assertIsNotNone(r)
        payload, pergunta = r
        self.assertEqual(payload["data"], "2026-12-11")
        self.assertEqual(payload["hora"], "15:00")
        self.assertIn("Quer que eu adicione à Agenda?", pergunta)
        item, conf = agenda.handle_event_suggestion_reply("sim", agora=AGORA)
        self.assertIn("dentista", item["titulo"])
        self.assertIn("Adicionado à Agenda", conf)

    def test_nao_descarta_e_nao_rouba_conversa(self):
        agenda.detect_event_suggestion("reunião com a Ana sexta às 10h", agora=AGORA)
        item, conf = agenda.handle_event_suggestion_reply("não", agora=AGORA)
        self.assertIsNone(item)
        for texto in ("ontem tive dentista", "amanhã tenho prova, me ajuda?",
                      "oi, tudo bem?", "talvez tenha reunião amanhã",
                      "o que é uma reunião?"):
            self.assertIsNone(
                agenda.detect_event_suggestion(texto, agora=AGORA), texto)

class MediaLibraryTests(unittest.TestCase):
    def test_lista_download_exclui_confinado(self):
        ws = Path(tempfile.mkdtemp(prefix="myra-ws-"))
        (ws / "midias").mkdir(); (ws / "documentos").mkdir()
        (ws / "midias" / "foto.png").write_bytes(b"\x89PNG")
        (ws / "midias" / "segredo.env").write_text("x")
        (ws / "documentos" / "alheio.pdf").write_bytes(b"%PDF alheio")
        itens = media_library.listar(ws)
        self.assertEqual([i["caminho"] for i in itens], ["midias/foto.png"])
        self.assertEqual(itens[0]["tipo"], "imagem")
        self.assertTrue(media_library.caminho_download(ws, "midias/foto.png").is_file())
        for mau in ("../foto.png", "midias/../../etc/passwd", "midias/segredo.env",
                    "documentos/alheio.pdf/extra", "/etc/passwd"):
            with self.assertRaises((ValueError, FileNotFoundError)):
                media_library.excluir(ws, mau)
        self.assertEqual(media_library.excluir(ws, "midias/foto.png"),
                         {"excluido": "midias/foto.png"})
        self.assertEqual(media_library.listar(ws), [])

if __name__ == "__main__":
    unittest.main()
