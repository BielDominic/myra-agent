# -*- coding: utf-8 -*-
"""YouTube real dentro da Myra (pedido do Gabriel: "quero usar o
próprio YouTube", depois de rejeitar a réplica Explorar).

youtube.com recusa iframe, por isso a via é webview filha nativa
(Tauri multiwebview/unstable) sobre a aba Música, com ponte de
estado sem IPC exposto à página remota.
"""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


class TestWebviewNativa(unittest.TestCase):
    def test_feature_unstable_e_comandos(self):
        cargo = read("src-tauri/Cargo.toml")
        self.assertIn('"unstable"', cargo)
        rust = read("src-tauri/src/lib.rs")
        for cmd in ("youtube_show", "youtube_bounds", "youtube_hide",
                    "youtube_navigate", "youtube_control"):
            self.assertIn(f"fn {cmd}", rust)
            self.assertIn(cmd, rust.split("generate_handler!")[1])
        # criação async (deadlock WebView2 em comando síncrono)
        self.assertIn("async fn youtube_show", rust)
        self.assertIn("add_child", rust)
        self.assertIn("https://www.youtube.com/", rust)

    def test_allowlist_e_externos_no_navegador(self):
        rust = read("src-tauri/src/lib.rs")
        self.assertIn("youtube_host_permitido", rust)
        self.assertIn("accounts.google.com", rust)
        self.assertIn("abrir_url_externa(&texto)", rust)
        # sem capability remota: youtube.com nunca invoca comandos
        caps = read("src-tauri/capabilities/default.json")
        self.assertNotIn("remote", caps)
        self.assertNotIn("youtube", caps)

    def test_ponte_estado_sem_ipc(self):
        rust = read("src-tauri/src/lib.rs")
        self.assertIn("YOUTUBE_BRIDGE", rust)
        self.assertIn("MYRA_YT_STATE:", rust)
        self.assertIn("on_document_title_changed", rust)
        self.assertIn("myra-youtube-state", rust)
        self.assertIn("__myraYtControl", rust)
        # ações fixas, nunca JS arbitrário do frontend
        self.assertIn('"pause" | "play" | "next"', rust)


class TestPlataforma(unittest.TestCase):
    def test_palco_toolbar_e_fallback_honesto(self):
        html = read("src/desktop.html")
        for id_ in ("youtube-stage", "youtube-back", "youtube-forward",
                    "youtube-reload", "youtube-home",
                    "youtube-open-browser", "youtube-fallback"):
            self.assertIn(id_, html)
        self.assertNotIn("Explorar o YouTube", html)
        js = read("src/desktop-platform.js")
        self.assertIn('ytInvoke("youtube_show"', js)
        self.assertIn("youtubeFallback(true)", js)
        # nada de iframe fingido do youtube.com
        self.assertNotIn('src="https://www.youtube.com"', js + html)

    def test_uma_so_reproducao_e_transferencia(self):
        js = read("src/desktop-platform.js")
        self.assertIn("function youtubeEstado", js)
        self.assertIn("youtubePausar(); ytDono = false;", js)
        self.assertIn('stSync.origem === "widget"', js)
        # assistir clipe na webview mostra o vídeo real que já toca
        self.assertIn("if (ytDono)", js)
        self.assertIn('acao === "abrir-youtube"', js)

    def test_widget_abre_youtube_na_plataforma(self):
        widget = read("src/music.js")
        self.assertIn("abrirYouTubeNaMyra", widget)
        self.assertIn("'abrir-youtube'", widget)
        self.assertNotIn("music-browse", widget)

    def test_backend_aceita_abrir_youtube(self):
        from tasks import music
        music.limpar_estado_reproducao()
        r = music.enviar_comando_reproducao(
            {"acao": "abrir-youtube", "destino": "plataforma",
             "origem": "widget"})
        self.assertEqual(r["status"], "ok")
        pendentes = music.comandos_reproducao("plataforma", 0)
        self.assertEqual(pendentes["comandos"][0]["acao"],
                         "abrir-youtube")
        music.limpar_estado_reproducao()


if __name__ == "__main__":
    unittest.main()
