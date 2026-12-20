"""0.26.42: conteúdo recentra com a sidebar (coluna única animada)."""
from pathlib import Path

CSS = (Path(__file__).resolve().parents[1] / "src" / "desktop-responsive-fix.css").read_text(encoding="utf-8")


def test_coluna_unica_welcome_mensagens_prompt():
    assert "--myra-content-w:min(880px,82%)" in CSS
    for sel in ("#view-chat .welcome", "#view-chat .messages", "#view-chat .typing",
                "#view-chat.view-chat.active>.composer-wrap"):
        assert sel in CSS
    assert CSS.count("width:var(--myra-content-w)!important") == 2


def test_recentragem_animada_e_reduced_motion():
    assert "transition:flex-basis .25s ease" in CSS
    assert "transition:width .25s ease" in CSS
    assert "prefers-reduced-motion:reduce" in CSS
