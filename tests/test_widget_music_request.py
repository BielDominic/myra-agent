from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
M=(ROOT/"src/music.js").read_text(encoding="utf-8")
MAIN=(ROOT/"src/main.js").read_text(encoding="utf-8")
def test_pedir_musica_youtube_widget():
    assert "pedirMusica" in M and "/music/search?limit=10&fonte=youtube" in M
    assert "tocarResultado(itens[0])" in M
    assert "myraMusicCommand" in M and "quick-ask" in M
    assert "myraMusicCommand?.(text)" in MAIN  # voz Hey Myra
    assert "spotify" not in M.split("parseMusicCommand")[1].split("pedirMusica")[0].lower()
