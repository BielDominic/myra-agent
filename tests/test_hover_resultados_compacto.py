"""Foto 0.26.42: hover balao sobrepunha horario/mascote e duplicava
Pronta; busca MATUE 10 resultados invisiveis (janela nao crescia);
compacto trabalhando cortava Pensando e sumia a engrenagem."""
from pathlib import Path
R = Path(__file__).resolve().parents[1]
rd = lambda p: (R / p).read_text(encoding="utf-8")

def test_hover_idle_sem_balao_redundante():
    js = rd("src/main.js")
    assert 'return "Myra pronta' not in js  # nao duplica o estado
    assert "estadoTexto" not in js  # hover removido de vez

def test_balao_fora_da_pilula_janela_cresce():
    css = rd("src/widget-design.css")
    assert 'body[data-compact="on"][data-balloon="on"] .mascot-balloon{position:absolute' in css
    assert "bottom:calc(100% + 8px)" in css
    assert "margin-top:42px" in css
    js = rd("src/main.js")
    assert '"compact-hover": [340, 106]' in js
    assert 'return "compact-hover"' in js
    assert '"compact-hover" => (340.0, 106.0)' in rd("src-tauri/src/lib.rs")

def test_resultados_youtube_altura_real_e_resize():
    js = rd("src/main.js")
    # mede a lista pelo conteudo, nao pela altura ja cortada
    assert 'parte.id === "music-miniplayer"' in js
    assert "lista.scrollHeight" in js and "n * 54" in js
    assert "tentativa < 4" in js  # retry ate janela confirmar
    css = rd("src/widget-design.css")
    assert ".music-results:has(li){min-height:170px}" in css

def test_resize_clampa_na_area_do_monitor():
    rs = rd("src-tauri/src/lib.rs")
    assert "fn clamp_to_monitor" in rs and "work_area()" in rs
    assert rs.count("clamp_to_monitor(&window)") == 2

def test_compacto_largura_dinamica_por_estado():
    js = rd("src/main.js")
    assert "function larguraCompacto()" in js
    assert "--compact-w" in js
    assert 'size.startsWith("compact")' in js
    css = rd("src/widget-design.css")
    assert "width:min(var(--compact-w,264px),100%)" in css
    assert "padding-left:56px" not in css  # era o que cortava
    wd = rd("src/widget-design.js")
    assert "window.myraSyncWidgetSize?.()" in wd

def test_plataforma_composer_no_fluxo_nada_atras():
    css = rd("src/desktop-glass.css")
    assert "#view-chat.view-chat.active>.composer-wrap{position:relative!important" in css
    assert "padding-bottom:24px!important" in css
    assert "#code-live-panel{flex:0 1 auto" in css
    assert ".composer-task-progress{flex:1 1 100%!important;order:-1" in css

def test_timer_deterministico_variacoes():
    from tasks.prompt_direct import handle_direct_prompt as h
    casos = {"CRIE UM TIMER DE 10 MINUTOS": "10 min",
             "timer de dez minutos": "10 min",
             "set a timer for 5 minutes": "5 min",
             "pausa o timer": "pausado",
             "reinicia o cronômetro": "reiniciado",
             "cancela o timer": "cancelado"}
    for texto, esperado in casos.items():
        r = h(texto)
        assert r and esperado in r[1], (texto, r)
    # deterministico antes de anunciar Planejando
    ag = rd("agent.py")
    trecho = ag[ag.index("def task_simple"):]
    assert trecho.index("_deterministic_prompt(data.objetivo)") < \
        trecho.index("fase=_execution.PLANEJANDO")

def test_sem_hover_balao_so_evento_real():
    js = rd("src/main.js")
    # Gabriel: nada de tooltip/balao ao passar o mouse, estado nenhum
    assert 'addEventListener("mouseenter"' not in js
    assert 'addEventListener("mouseleave"' not in js
    assert 'addEventListener("focusin"' not in js
    assert "SEM hover" in js
    assert 'removeAttribute("title")' in js  # tooltip nativo fora
    assert "window.myraBalloonShow" in js  # evento real continua
    wd = rd("src/widget-design.js")
    assert 'title="' not in wd and ".title=" not in wd

def test_timer_estado_sem_overlap_medida_real():
    js = rd("src/main.js")
    # largura medida nos elementos visiveis, nao estimativa canvas
    assert "offsetWidth" in js  # layout, nao rect: hover nao desloca
    assert "widget-timer-btns" in js and "widget-brand" in js  # cabecalho completo medido
    assert "measureText" not in js
    wd = rd("src/widget-design.js")
    assert "mudou" in wd  # texto do timer muda de tamanho -> resize
    css = rd("src/widget-design.css")
    assert 'body[data-compact="on"][data-timer="on"] .island.idle' in css

def test_musica_compacto_buscar_esconder_volume():
    css = rd("src/widget-design.css")
    # buscar/esconder visiveis no compacto com player (nao display:none)
    assert '[data-music-player-visible="on"] .music-compact-bar [data-music="buscar-compacto"]' in css
    assert '[data-music="ocultar-player"]{display:flex!important}' in css
    # escondido: relogio/estado voltam, mostrar pequeno na sequencia
    assert '[data-music-player-visible="off"] .widget-clock' in css
    assert '#music-show-player::before{content:"♪"' in css
    js = rd("src/main.js")
    assert '"music-show-player"' in js  # largura inclui o botao
    m = rd("src/music.js")
    assert "'/system/volume'" in m  # volume real do sistema, 2 sentidos

def test_mascote_olhos_sempre_e_capa_oficial():
    orb = rd("src/mascot-orb.js")
    assert "ensureContrast(personalizada" in orb  # olhos vs corpo
    assert "blobColor, 3" in orb
    # Orb VISIVEL anima sempre (nao congela piscar); escondidos
    # pausam — resume() em todos era o flicker (~7k mutacoes/s).
    assert "_syncVisibility" in orb
    assert 'closest(".view.active, .view-settings.active")' in orb
    js = rd("src/music.js")
    assert "i.ytimg.com/vi/' + vid + '/hqdefault.jpg" in js
    assert "mqdefault" in js and "no-referrer" in js
    assert "frame?.src" in js  # ID tambem do embed

def test_compacto_musica_menor_sem_perder_funcoes():
    css = rd("src/widget-design.css")
    assert "width:min(356px,100%)" in css and "height:min(58px" in css
    assert '"compact-playing": [356, 58]' in rd("src/main.js")
    assert '"compact-playing-more": [356, 98]' in rd("src/main.js")
    assert '"compact-playing" => (356.0, 58.0)' in rd("src-tauri/src/lib.rs")
    html = rd("src/index.html")
    for fn in ("mais-compacto","buscar-compacto","assistir","ocultar-player","encerrar"):
        assert f'data-music="{fn}"' in html
    assert 'class="music-volume"' in html


def test_menu_musica_compacto_sem_hover():
    m = rd("src/music.js")
    assert "acao === 'mais-compacto'" in m
    assert "dataset.musicMore" in m
    css = rd("src/widget-design.css")
    assert '[data-music-more="on"] .music-more-menu' in css


def test_ideia3_vidro_desfocado_progresso_contraste():
    css = rd("src/widget-design.css")
    assert "Ideia 3 escolhida" in css
    assert "background-image:var(--music-cover" in css
    assert "blur(16px) saturate(1.28)" in css  # blur colorido fiel a ideia 3
    assert 'body[data-theme="light"][data-compact="on"][data-music-track="on"]' in css
    assert ".music-progress i" in css
    js = rd("src/music.js")
    assert "setProperty('--music-cover'" in js
    assert "progressoBaseMs" in js and "duracao_seg" in js
    assert 'class="music-progress"' in rd("src/index.html")
    from tasks.music import definir_estado_reproducao, estado_reproducao, limpar_estado_reproducao
    limpar_estado_reproducao()
    definir_estado_reproducao({"fonte":"youtube","playing":True,"duracao_seg":214})
    assert estado_reproducao()["duracao_seg"] == 214
    limpar_estado_reproducao()

def test_ideia3_fiel_engrenagem_discreta():
    css = rd("src/widget-design.css")
    assert "Ideia 3 FIEL" in css and "Engrenagem DISCRETA" in css
    assert "#btn-open-settings{display:flex!important" in css
    assert "width:20px!important" in css and "background:transparent!important" in css
    assert ".music-ctrl-main{width:33px" in css  # play grande da ideia
    js = rd("src/music.js")
    assert "artista curto, sem sufixo" in js

def test_expandido_opcao5_ilha_dinamica():
    css = rd("src/widget-design.css"); html = rd("src/index.html")
    assert "ILHA DINAMICA" in css
    assert 'body:not([data-compact="on"])[data-music-track="on"]:not([data-music-player-hidden="on"]) .island.idle::before' in css
    assert ".view-idle.active{display:flex!important" in css  # nao vaza p/ running
    assert 'id="widget-hoje"' in html and 'data-hoje=' in html  # cartao Hoje real
    assert 'id="chip-buscar-musica"' in html  # busca so pelo botao
    assert ':not([data-music-open="on"]) .music-miniplayer{display:none!important}' in css
    js = rd("src/main.js")
    assert 'Player PERSISTENTE' in js  # player nunca muda de sitio
    assert "appendChild(mini)" not in js  # nunca apos o rodape (vazio)

def test_musica_executando_trabalho_prioridade():
    css = rd("src/widget-design.css"); js = rd("src/main.js")
    assert "dataset.mascotState = orbState" in js
    assert 'body[data-music-playing="on"]:not([data-mascot-state="idle"])' in css  # sem danca trabalhando
    assert 'parte.id === "music-miniplayer"' in js and ".view-running" in js  # musica visivel executando
    assert "running-music" in js

def test_aprovacao_sugestoes_compacto_completo():
    html=rd("src/index.html"); js=rd("src/main.js"); ex=rd("src/execution.js"); css=rd("src/widget-design.css")
    assert 'id="compact-balloon"' in html and 'compact-balloon-approve' in html
    assert "myraCompactBalloon" in js and "myraControlarTarefa" in js  # Aprovar/Recusar reais
    assert "kind: \"aprovacao\"" in ex and 'kind: "sugestoes"' not in js  # resposta sem balao duplicado
    assert "compact-balloon" in js and "bottom:calc(100% + 10px)" in css  # fora da pilula
    assert "mouseenter" not in js.split("setupCompactBalloon")[1].split("setupWidgetExtras")[0]  # sem hover
    assert "#running-pending" in css and ".reply-free-send" in css  # completo chips+campo


def test_balao_compacto_i18n():
    main = rd("src/main.js")
    for rotulo in ('"Approve"', '"Reject"', '"See suggestions"',
                   '"Ver sugestões"', '"Detalhes"'):
        assert rotulo in main
