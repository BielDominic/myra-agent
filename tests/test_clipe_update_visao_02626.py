"""0.26.26: clipe grande, player não some, update sem API, visão."""
from pathlib import Path
R = Path(__file__).resolve().parents[1]
def rd(f): return (R / f).read_text(encoding="utf-8")


def test_clipe_pequeno_abaixo_dos_botoes_e_faixa_nova_visivel():
    h, js, css = rd("src/desktop.html"), rd("src/desktop-platform.js"), rd("src/desktop-platform.css")
    assert h.index('id="music-now-playing"') < h.index('id="music-player"')
    assert 'player?.classList.remove("music-minimizado", "music-video-expandido")' in js
    assert "#music-player.music-video-expandido{max-width:min(560px,100%)" in css
    assert "aspect-ratio:16/9" in css


def test_fim_da_musica_player_nao_some():
    plat, widget = rd("src/desktop-platform.js"), rd("src/music.js")
    for src in (plat, widget):
        assert "onStateChange" in src and "ouvir de novo" in src
    assert "if (audio.ended) audio.currentTime = 0" in plat
    assert "if (audio.ended) audio.currentTime = 0" in widget
    assert "pintarFaixa();" in widget  # faixa continua no miniplayer


def test_update_sem_api_github_httperror():
    up = rd("tasks/updater.py")
    assert "codeload.github.com" in up and "ls-remote" in up
    assert 'if channel == "release":' in up  # auto não bate na API
    assert '"; ".join(errors)' not in up  # erro cru não vai p/ tela
    assert "Verifique sua internet" in up


def test_imagem_roteia_para_visao_e_embedding_nao_quebra():
    from tasks import local_models as lm
    assert lm.is_vision_model("llava:7b")
    assert lm.is_vision_model("qwen2.5vl:7b")
    assert not lm.is_vision_model("nomic-embed-text")
    models = [{"name": "nomic-embed-text", "chat": False, "disponivel": True},
              {"name": "qwen2.5:7b", "chat": True, "disponivel": True},
              {"name": "llava:7b", "chat": True, "disponivel": True}]
    assert lm.pick_chat_model(models, "nomic-embed-text") == "qwen2.5:7b"
    assert lm.pick_vision_model(models, "nomic-embed-text") == "llava:7b"
    agent = rd("agent.py")
    assert "_myra_message_images" in agent and '"images": list(images)' in agent
    assert "nenhum modelo de visão" in agent


def test_oi_conversa_direta_sem_passos():
    from tasks import intent_router as i
    assert not i.is_explicit_action("Oi")
    agent, main = rd("agent.py"), rd("src/main.js")
    assert "conversa=not _myra_explicit_action(user_msg)" in agent
    assert 'conversa ? "idle"' in main
    assert "passos.hidden = conversa" in main
    assert "Math.max(150, Math.min(360" in main


def test_duplo_clique_orb_alterna_sem_conflitar_arrastar():
    main = rd("src/main.js")
    assert "alterna compacto <-> expandido" in main
    assert "__myraOrbDraggedAt" in main
    assert "myraSetCompact(!expandir)" in main


def test_remover_plugin_modal_progresso_dados():
    js, modal, lib = rd("src/desktop.js"), rd("src/myra-modal.js"), rd("tasks/plugin_library.py")
    assert "async function removePlugin" in js
    assert "Apagar também os dados" in js and "myraProgresso" in js
    assert 'remove.textContent="Remover"' in js
    assert "myra-modal-check" in modal
    assert "def uninstall(name, apagar_dados=False)" in lib
    assert "dados_mantidos" in lib


def test_marquee_titulo_artista_longos():
    js, css = rd("src/music.js"), rd("src/style.css")
    assert "pintarTextoMarquee" in js and "--marquee-duracao" in js
    assert "@keyframes myra-marquee" in css
    assert ".music-track-label:hover .marquee-inner{animation-play-state:paused}" in css
    assert "prefers-reduced-motion: reduce" in css


def test_volume_sistema_real_bidirecional_mute():
    from tasks import system_volume as sv
    estado = sv.get_volume()
    assert "suportado" in estado and "muted" in estado
    src = rd("tasks/system_volume.py")
    assert "IAudioEndpointVolume" in src and "osascript" in src
    assert '"/system/volume"' in rd("tasks/routes_media.py")
    js = rd("src/music.js")
    assert "sincronizarVolumeSistema" in js and "setInterval(sincronizarVolumeSistema, 1500)" in js
    assert "Volume do sistema" in rd("src/desktop-platform.js")


def test_widget_extras_10():
    js = rd("src/widget-extras.js")
    for marca in ["Capturar área", "Letra da música", "Timer",
                  "Foco 25 min", "Não perturbe", "Baixar arquivo",
                  "Encostar na borda", "Atalhos"]:
        assert marca in js, marca
    assert "dragover" in rd("src/main.js")  # drop na ilha
    assert "lrclib" in rd("tasks/widget_extras.py")
    assert '"/widget/download"' in rd("tasks/routes_media.py")
    assert "global-shortcut" in rd("src-tauri/Cargo.toml")
    assert "ctrl+shift+m" in rd("src-tauri/src/lib.rs")


def test_fundo_widget_personalizavel():
    js, h = rd("src/widget-fundo.js"), rd("src/index.html")
    for marca in ["gradiente", "glass", "textura", "imagem", "blur",
                  "opacidade", "luminancia", "fundo-preview"]:
        assert marca in js or marca in h, marca
    assert 'id="fundo-tipo"' in h and 'id="fundo-imagem"' in h


def test_claro_mascote_preto_olhos_brancos_personalizado_preserva():
    orb = rd("src/mascot-orb.js")
    assert 'light ? "#111111" : "#f5f5f4"' in orb
    assert 'light ? "#ffffff" : "#0a0a0a"' in orb
    assert "personalizada ? settings.color" in orb
    assert "data-fundo-claro" in orb


def test_catalogo_plugins_expandido():
    from tasks.plugin_library import CATALOG
    from tasks import plugin_installer
    assert len(CATALOG) >= 25
    cats = {e["category"] for e in CATALOG}
    assert {"clima", "finanças", "utilidades", "notícias", "ciência"} <= cats
    assert all(e["free"] for e in CATALOG)
    clima = next(e for e in CATALOG if e["name"] == "clima")
    assert plugin_installer.healthcheck(clima)["ok"]
    assert "Testar" in rd("src/desktop.js")


def test_logo_nao_volta_python():
    lib = rd("src-tauri/src/lib.rs")
    assert "SetCurrentProcessExplicitAppUserModelID" in lib
    assert "Myra.Desktop.1" in lib and "embed_icon.py" in lib
    assert "if !myra_backend.exists()" in lib  # so copia se faltar
    ps1 = rd("scripts/reparar-atalhos-windows.ps1")
    assert "MyraShortcutAppId" in ps1 and "ie4uinit" in ps1
    assert "gerar_icones" not in rd("tasks/updater.py")  # logo fixa, sem gerador
    assert "myra-logo.png" in rd("tasks/updater.py")
    assert "RT_GROUP_ICON" in rd("scripts/embed_icon.py")


def test_marquee_calmo():
    assert "span.scrollWidth / 2 / 5" in rd("src/music.js")
    assert "0%,20%" in rd("src/style.css") and "80%,100%" in rd("src/style.css")


def test_modal_pointer_versao_welcome_release():
    css = rd("src/style.css")
    assert ".myra-modal-overlay { pointer-events: auto; }" in css
    assert "z-index:2147483000" in css
    assert "extras-versao" in rd("src/widget-extras.js")
    js = rd("src/desktop-welcome.js")
    for marca in ["Novidades", "Corrigido", "Ajustes", "welcome-release"]:
        assert marca in js
    from tasks.terms import release_notes
    notas = release_notes()
    assert notas["novidades"] and "implementado" in notas


def test_buscar_musica_compacto_expandido():
    assert 'data-music="buscar-compacto"' in rd("src/index.html")
    js = rd("src/music.js")
    assert "buscar-compacto" in js and "input.focus()" in js
    assert "music-result-sem-capa" in js and "'via '" in js


def test_youtube_formatos_e_update_simulacao_antiga():
    from tasks.music import youtube_embed
    for url in ["https://www.youtube.com/watch?v=s5Rid-N0o4g",
                "https://youtu.be/s5Rid-N0o4g",
                "https://www.youtube.com/shorts/s5Rid-N0o4g",
                "https://music.youtube.com/watch?v=s5Rid-N0o4g",
                "https://www.youtube.com/playlist?list=PL1234567890ab"]:
        assert youtube_embed(url)["status"] == "ok", url
    assert "não tem um vídeo/playlist" in youtube_embed(
        "https://www.youtube.com/@canal")["result"]
    from tasks import updater
    assert updater._is_newer("0.26.29", "0.26.22")
    assert not updater._is_newer("0.26.22", "0.26.29")


def test_resposta_real_widget_janela_conteudo():
    desktop = rd("src/desktop.js") #(encoding="utf-8")
    main = rd("src/main.js") #(encoding="utf-8")
    assert "__myraLastAnswer" in desktop
    assert 'resultado:"Resposta enviada na plataforma."' not in desktop
    assert "Math.max(150" in main and "Math.max(224" not in main
