from pathlib import Path
R=Path(__file__).resolve().parents[1]
def test_home_acolhedora():
    h=(R/"src/desktop.html").read_text(encoding="utf-8")
    for s in ["welcome-logo-official","O que vamos criar hoje?"]:
        assert s in h
    # Design vidro atual: sem welcome-quick; sugestoes sao os 3 cards.
    assert "welcome-quick" not in h
    assert h.count('class="suggestion"')>=3 and "data-prompt" in h
    css=(R/"src/desktop-polish.css").read_text(encoding="utf-8")
    for s in ["welcome-float",'body[data-theme="light"] #view-chat .suggestion',"prefers-reduced-motion","focus-visible"]:
        assert s in css
    js=(R/"src/desktop.js").read_text(encoding="utf-8")
    assert "home-greeting" not in h and "Boa noite" not in js
    i=(R/"src/i18n.js").read_text(encoding="utf-8")
    assert "Organize my day" in i
