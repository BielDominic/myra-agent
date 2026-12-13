"""Pedidos do Gabriel 2026-12-13 (0.26.45):

- navegar no YouTube sem pesquisar (tendências/categorias/relacionados);
- resposta do widget em streaming, legível, sem linha cortada;
- mic só pelo botão de ligar (segurar o mascote não ativa);
- hover na engrenagem do compacto sem deslocar/aumentar a pílula;
- assistir clipe = só mostrar o vídeo do que toca, widget e plataforma.
"""
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]


def read(p):
    return (ROOT / p).read_text(encoding="utf-8")


class TestMicSoBotaoLigar(unittest.TestCase):
    def test_sem_hold_to_talk_nem_gesto_no_mascote(self):
        vida = read("src/extras-vida.js")
        self.assertNotIn("ev-hold", vida)
        self.assertNotIn("SpeechRecognition", vida)
        self.assertNotIn('mascote.addEventListener("pointerdown"', vida)
        self.assertNotIn("btn-remira", vida)  # extras não ligam o mic

    def test_botao_telefone_continua_a_ser_o_caminho(self):
        html = read("src/index.html")
        self.assertIn('id="btn-remira"', html)
        main = read("src/main.js")
        self.assertIn('getElementById("btn-remira")?.addEventListener("click"',
                      main)


class TestHoverCompactoEstavel(unittest.TestCase):
    def test_engrenagem_sem_rotacao_no_hover(self):
        css = read("src/style.css")
        bloco = css.split("#btn-open-settings:hover {")[1].split("}")[0]
        self.assertNotIn("transform", bloco)
        self.assertIn('body[data-compact="on"] .view-idle button:hover', css)

    def test_largura_compacto_mede_layout_nao_rect(self):
        main = read("src/main.js")
        trecho = main.split("function larguraCompacto()")[1][:1200]
        self.assertIn("el.offsetWidth", trecho)
        self.assertNotIn("getBoundingClientRect().width", trecho)


class TestRespostaStreamingWidget(unittest.TestCase):
    def test_conversa_nao_e_anulada_no_registo(self):
        from tasks.execution import ExecutionHub
        hub = ExecutionHub()
        task = hub.registrar("Oi", origem="widget", conversa=True)
        self.assertIs(task["conversa"], True)
        self.assertEqual(task["resposta_parcial"], "")
        hub.atualizar(task["task_id"], tipo="resposta_parcial",
                      resposta_parcial="Olá, Gab")
        self.assertEqual(hub.snapshot()["resposta_parcial"], "Olá, Gab")

    def test_llm_stream_emite_parciais(self):
        from tasks import simple_task
        chunks = ["Olá, ", "Gabriel", "!"]
        vistos = []
        with mock.patch.object(
                simple_task._model_provider, "generate_stream",
                return_value=iter(chunks)):
            texto = simple_task._llm_stream(
                "oi", on_parcial=vistos.append)
        self.assertEqual(texto, "Olá, Gabriel!")
        self.assertEqual(vistos, ["Olá, ", "Olá, Gabriel", "Olá, Gabriel!"])

    def test_widget_renderiza_parcial_incremental(self):
        main = read("src/main.js")
        self.assertIn("resposta_parcial", main)
        self.assertIn("function renderRespostaTexto", main)
        self.assertIn("requestAnimationFrame", main.split(
            "function agendarResposta")[1][:600])
        # só o bloco que mudou é re-renderizado
        self.assertIn("__respostaEstado.blocos[i] === bloco", main)
        # altura intrínseca, sem medir o rect esmagado
        altura = main.split("function alturaResposta()")[1][:2600]
        self.assertIn("scrollHeight", altura)
        css = read("src/style.css")
        self.assertIn("min-height:52px;max-height:240px", css)
        # sem resize fixo a lutar com a medição
        self.assertNotIn("width: 440, height: 340", read("src/features.js"))


class TestNavegarYouTube(unittest.TestCase):
    def test_categorias_e_cache(self):
        from tasks import music
        music._browse_cache.clear()
        falso = {"status": "ok", "resultados": [
            {"fonte": "youtube", "id": "abc12345678",
             "titulo": "Lo-fi", "artista": "Canal", "video_id": "abc12345678"}],
            "aviso": ""}
        with mock.patch.object(music, "buscar_youtube",
                               return_value=falso) as busca:
            r1 = music.navegar_youtube("lofi", 12)
            r2 = music.navegar_youtube("lofi", 12)
        self.assertEqual(r1["status"], "ok")
        self.assertEqual(r1["rotulo"], "Lo-fi")
        self.assertTrue(r2["cache"])
        self.assertEqual(busca.call_count, 1)
        ids = [c["id"] for c in r1["categorias"]]
        for esperado in ("tendencias", "lofi", "pop", "sertanejo",
                         "noticias", "gaming"):
            self.assertIn(esperado, ids)

    def test_categoria_invalida_e_relacionados(self):
        from tasks import music
        music._browse_cache.clear()
        r = music.navegar_youtube("nao-existe")
        self.assertEqual(r["status"], "erro")
        self.assertTrue(r["categorias"])
        falso = {"status": "ok", "resultados": [], "aviso": ""}
        with mock.patch.object(music, "buscar_youtube",
                               return_value=falso) as busca:
            music.navegar_youtube(relacionado="Artista X")
        busca.assert_called_once_with("Artista X", 12)

    def test_explorar_rejeitado_saiu_da_ui(self):
        # Gabriel rejeitou a réplica: navegar é no próprio YouTube
        # (webview filha). A rota backend fica dormente, sem UI.
        self.assertIn("/music/youtube/browse", read("tasks/routes_media.py"))
        plataforma = read("src/desktop-platform.js")
        self.assertNotIn("musicBrowse", plataforma)
        self.assertNotIn("music-browse", read("src/desktop.html"))
        self.assertIn("youtube-stage", read("src/desktop.html"))
        widget = read("src/music.js")
        self.assertNotIn("/music/youtube/browse", widget)
        self.assertNotIn("music-browse-chips", read("src/index.html"))
        self.assertIn("abrir-youtube", read("src/index.html"))


class TestAssistirClipe(unittest.TestCase):
    def test_backend_aceita_assistir_e_minimizar(self):
        from tasks import music
        music.limpar_estado_reproducao()
        music.definir_estado_reproducao(
            {"playing": True, "fonte": "youtube", "titulo": "Faixa",
             "origem": "widget", "video_id": "abc12345678"})
        r = music.enviar_comando_reproducao(
            {"acao": "assistir", "origem": "plataforma"})
        self.assertEqual(r["status"], "ok")
        self.assertEqual(r["comando"]["destino"], "widget")
        pendentes = music.comandos_reproducao("widget", 0)
        self.assertEqual(pendentes["comandos"][0]["acao"], "assistir")
        music.limpar_estado_reproducao()

    def test_assistir_nao_troca_src_nem_faixa(self):
        plataforma = read("src/desktop-platform.js")
        trecho = plataforma.split('if (acao === "assistir")')[1][:1400]
        self.assertNotIn("frame.src =", trecho)
        self.assertNotIn("musicPlay", trecho)
        self.assertIn("mesmo iframe", trecho)
        # comando vai para o dono do player
        self.assertIn('st.origem === "plataforma"', plataforma)
        widget = read("src/music.js")
        self.assertIn("cmd.acao === 'assistir'", widget)


if __name__ == "__main__":
    unittest.main()


class TestTransferenciaReproducao(unittest.TestCase):
    def test_estado_partilha_posicao_fila_autoplay(self):
        from tasks import music
        music.limpar_estado_reproducao()
        fila = [{"fonte": "youtube", "id": "abc12345678",
                 "titulo": "Faixa", "artista": "Artista",
                 "video_id": "abc12345678", "duracao_seg": 200},
                {"fonte": "youtube", "id": "def12345678",
                 "titulo": "Seguinte", "artista": "Artista",
                 "video_id": "def12345678", "duracao_seg": 180}]
        music.definir_estado_reproducao({
            "playing": True, "fonte": "youtube", "titulo": "Faixa",
            "origem": "widget", "video_id": "abc12345678",
            "posicao_seg": 83, "fila": fila, "fila_indice": 0,
            "autoplay": True})
        st = music.estado_reproducao()
        self.assertEqual(st["posicao_seg"], 83)
        self.assertEqual(st["fila"][1]["titulo"], "Seguinte")
        self.assertEqual(st["fila_indice"], 0)
        self.assertIs(st["autoplay"], True)
        # widget -> plataforma: comando + passagem de vez
        r = music.enviar_comando_reproducao(
            {"acao": "transferir", "destino": "widget",
             "para": "plataforma", "origem": "plataforma"})
        self.assertEqual(r["status"], "ok")
        self.assertEqual(r["comando"]["para"], "plataforma")
        music.definir_estado_reproducao(
            {"playing": False, "origem": "widget", "posicao_seg": 84,
             "transferencia_para": "plataforma"})
        st = music.estado_reproducao()
        self.assertEqual(st["transferencia_para"], "plataforma")
        self.assertEqual(st["posicao_seg"], 84)  # continua de onde parou
        # plataforma assume e limpa a transferencia
        music.definir_estado_reproducao(
            {"playing": True, "origem": "plataforma", "posicao_seg": 84,
             "transferencia_para": ""})
        st = music.estado_reproducao()
        self.assertEqual(st["origem"], "plataforma")
        self.assertEqual(st["transferencia_para"], "")
        music.limpar_estado_reproducao()

    def test_embed_comeca_na_posicao(self):
        from tasks import music
        r = music.youtube_embed("abc12345678", autoplay=True, start=83)
        self.assertIn("start=83", r["embed_url"])
        r0 = music.youtube_embed("abc12345678", autoplay=True)
        self.assertNotIn("start=", r0["embed_url"])

    def test_ui_transferir_nas_duas_superficies(self):
        plataforma = read("src/desktop-platform.js")
        self.assertIn("Assistir aqui", plataforma)
        self.assertIn("Continuar no widget", plataforma)
        self.assertIn("a tocar no widget", plataforma)
        self.assertIn("musicAssumirTransferencia", plataforma)
        widget = read("src/music.js")
        self.assertIn("Continuar na Myra", widget)
        self.assertIn("Assistir aqui", widget)
        self.assertIn("assumirTransferencia", widget)
        self.assertIn('data-music="transferir"', read("src/index.html"))


class TestPilulaPensando(unittest.TestCase):
    def test_tempo_avanca_e_x_cancela_direto(self):
        main = read("src/main.js")
        self.assertIn("__pensandoTicker", main)
        self.assertIn("semConfirmacao: true", main)
        self.assertIn("snap.resposta_parcial", main)  # expandir -> streaming
        self.assertIn("opcoes.semConfirmacao", read("src/execution.js"))
