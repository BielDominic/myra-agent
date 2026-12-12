"""Regressões da auditoria Windows 2026-12-12 (plataforma desktop)."""
from pathlib import Path

R = Path(__file__).resolve().parents[1]


def rd(f):
    return (R / f).read_text(encoding="utf-8")


def test_mobile_sidebar_so_icones_e_topo_sem_overflow():
    css = rd("src/desktop-fixes.css")
    assert "@media (max-width: 760px)" in css
    assert "flex: 0 0 64px !important" in css
    assert ".sidebar .nav-group-label" in css
    assert ".sidebar .nav-item" in css and "font-size: 0 !important" in css
    assert ".top-actions .model-quick" in css
    # folha de correções é a última a carregar (vence glass/tabs)
    html = rd("src/desktop.html")
    assert html.index("desktop-fixes.css") > html.index("tabs-glass.css")


def test_rodape_no_fim_contraste_e_biblioteca_monocromatica():
    css = rd("src/desktop-fixes.css")
    assert ".main-panel > .statusbar" in css and "order: 2" in css
    assert "opacity: 1 !important" in css
    assert 'body[data-theme="light"] .main-panel > .statusbar' in css
    assert "puzzle-fill" in css and "fill: currentColor" in css
    # vistas dinâmicas entram antes do rodapé, nunca depois dele
    for f in ("src/agenda.js", "src/gps-skill.js", "src/media-library.js"):
        assert 'insertBefore(view, main.querySelector(".statusbar"))' in rd(f), f
        assert "main.appendChild(view)" not in rd(f), f


def test_code_studio_preview_com_estado_inicial():
    html = rd("src/desktop.html")
    assert 'id="preview-placeholder"' in html
    assert 'id="preview-placeholder-run"' in html
    js = rd("src/desktop.js")
    assert "preview-placeholder" in js and "hasContent" in js


def test_perfil_recarrega_e_nao_falha_em_silencio():
    js = rd("src/profile-settings.js")
    assert "api('/profile')" in js
    assert "/onboarding/status" in js  # mesma fonte do onboarding
    assert '[data-view="settings"]' in js  # recarrega ao abrir
    assert "aria-invalid" in js and "profile-error" in js


def test_estados_vazios_musica_e_projetos():
    assert 'id="music-empty"' in rd("src/desktop.html")
    assert "data-music-suggest" in rd("src/desktop.html")
    assert "empty-state" in rd("src/desktop.js")


def test_idioma_feedback_persistencia_e_rotulos():
    js = rd("src/desktop-platform.js")
    for label in ('"Biblioteca":"Library"', '"Laboratório":"Lab"',
                  'Agenda:"Calendar"', '"Mídias e Documentos"'):
        assert label in js, label
    assert "langFeedback" in js and "aria-pressed" in js
    assert "opts.persist" in js  # sem POST /settings a cada arranque
    assert '"Resumo diário": "Daily summary"' in rd("src/i18n.js")


def test_offline_backoff_e_distincao_cors_auth():
    js = rd("src/desktop-platform.js")
    assert "backendCooldownUntil" in js and "MYRA_BACKEND_UNREACHABLE" in js
    assert "myraProbeBackend" in js and '"no-cors"' in js
    desk = rd("src/desktop.js")
    assert 'e.kind="auth"' in desk
    assert "Backend ativo, acesso bloqueado" in desk
    assert "backendPollDelay" in desk  # health com backoff


def test_onboarding_idade_erro_inline():
    js = rd("src/install-flow.js")
    assert "install-age-error" in js and "install-name-error" in js
    assert "aria-describedby" in js and "aria-invalid" in js
    assert "bad.focus()" in js


def test_resumo_diario_sem_repeticao_nem_reaparicao():
    js = rd("src/daily-briefing.js")
    assert "cleanBriefingText" in js
    assert "myra-daily-briefing-dismissed" in js and "dismissedToday" in js
    assert "myra-install-flow" in js  # não sobrepõe o onboarding


def test_screenshots_depois_sem_verde_nem_hidden_visivel():
    # Evidencia visual pos-correcao: Biblioteca continuava verde
    # (glass !important), Agenda hoje verde e botoes hidden das
    # integracoes visiveis desligados.
    css = rd("src/desktop-fixes.css")
    assert 'data-view="plugins"] .nav-icon' in css
    assert "color: inherit !important" in css
    assert "fill: currentColor !important" in css
    assert "#view-integrations [hidden] { display: none !important; }" in css
    agenda = rd("src/agenda.js")
    assert "rgba(80,200,120" not in agenda
    assert "rgba(245,245,244,.18)" in agenda


def test_preview_base_visivel_e_resumo_widget_contido():
    js = rd("src/desktop.js")
    assert "html,body{width:100%;min-height:100%}" in js
    assert "background:#0a0a0b;color:#fafafa" in js
    assert "#7c3aed" not in js.split('"style.css"')[1].split('"script.js"')[0]
    daily = rd("src/daily-briefing.js")
    assert "window.innerWidth <= 520" in daily
    assert ".idle-row" in daily  # resumo abaixo do cabecalho
    assert "left:8px;right:8px;bottom:8px" in daily
    gps = rd("src/gps-skill.js")
    assert "Origem (vazio = minha cidade)" in gps
    assert "flex-wrap:wrap" in gps
