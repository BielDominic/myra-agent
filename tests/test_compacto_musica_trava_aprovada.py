from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CSS = (ROOT / "src/widget-design.css").read_text(encoding="utf-8")
MAIN = (ROOT / "src/main.js").read_text(encoding="utf-8")
GUARD = CSS.split("Compacto com musica: trava final", 1)[1]


def test_pilula_aprovada_356x58_opaca():
    assert "width:min(356px,100vw)!important" in GUARD
    assert "height:min(58px,100dvh)!important" in GUARD
    assert "background:linear-gradient(100deg,#17141d" in GUARD
    assert "background:transparent!important" not in GUARD.split(
        ".view-idle{display:flex", 1)[0]
    assert "background-image:var(--music-cover,none)!important" in GUARD
    assert '"compact-playing": [356, 58]' in MAIN


def test_sequencia_e_titulo_pequeno():
    assert ".view-idle .mascot{order:1!important" in GUARD
    assert "#music-miniplayer{order:2!important" in GUARD
    assert "#btn-open-settings{order:3!important" in GUARD
    assert ".music-track-title{max-width:100%!important;font-size:12px!important" in GUARD
    assert ".music-track-artist{max-width:100%!important;font-size:10.5px!important" in GUARD
    assert ".music-cover{display:block!important;flex:none!important;width:30px!important" in GUARD
    assert ".music-cover:not([hidden]){display:block!important}" in GUARD
    assert ':not([data-mascot-state="idle"]) .music-track-label{display:flex!important' in GUARD
    assert ".music-ctrl-main{width:33px!important" in GUARD


def test_estados_vizinhos_preservados():
    assert '[data-music-more="on"] .island.idle{height:min(98px,100dvh)!important' in GUARD
    assert '[data-balloon="on"][data-music-track="on"]' in GUARD
    assert ".music-cover[hidden]{display:none!important}" in GUARD
    assert ".widget-hoje" in GUARD and ".quick-ask" in GUARD


if __name__ == "__main__":
    test_pilula_aprovada_356x58_opaca()
    test_sequencia_e_titulo_pequeno()
    test_estados_vizinhos_preservados()
    print("3/3 OK")
