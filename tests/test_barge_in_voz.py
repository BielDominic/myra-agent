"""Barge-in por voz: interromper a Myra falando, sem eco se autointerromper."""
import json
import pathlib
import subprocess

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _node(script):
    out = subprocess.run(
        ["node", "-e", script], cwd=ROOT, capture_output=True, text=True, timeout=30
    )
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def test_detector_eco_constante_nao_interrompe_mas_fala_humana_sim():
    result = _node(
        """
        const B = require('./src/barge-in.js');
        // Eco residual do TTS (pós-AEC) constante: nunca dispara.
        const eco = new B.Detector();
        eco.reset(0);
        let ecoDisparou = false;
        for (let t = 0; t <= 6000; t += 50) ecoDisparou ||= eco.feed(0.012, t);
        // Usuário fala por cima (bem acima do eco, sustentado): dispara.
        const fala = new B.Detector();
        fala.reset(0);
        let disparouEm = null;
        for (let t = 0; t <= 6000; t += 50) {
          const rms = t < 2000 ? 0.012 : 0.09;
          if (fala.feed(rms, t)) { disparouEm = t; break; }
        }
        // Ruído/clique curto não interrompe.
        const clique = new B.Detector();
        clique.reset(0);
        let cliqueDisparou = false;
        for (let t = 0; t <= 4000; t += 50) {
          cliqueDisparou ||= clique.feed(t >= 2000 && t < 2100 ? 0.2 : 0.01, t);
        }
        console.log(JSON.stringify({ecoDisparou, disparouEm, cliqueDisparou}));
        """
    )
    assert result["ecoDisparou"] is False
    assert result["cliqueDisparou"] is False
    # Dispara logo após o tempo de sustentação, não no fim da frase dela.
    assert 2000 <= result["disparouEm"] <= 2400


def test_filtro_de_transcricao_eco():
    result = _node(
        """
        const B = require('./src/barge-in.js');
        const falado = 'Claro Gabriel vou abrir o navegador e pesquisar isso agora';
        console.log(JSON.stringify({
          eco: B.isEchoTranscript('vou abrir o navegador e pesquisar isso', falado),
          novo: B.isEchoTranscript('para espera muda para o preco do celular', falado),
          vazio: B.isEchoTranscript('', falado),
        }));
        """
    )
    assert result == {"eco": True, "novo": False, "vazio": True}


def test_microfone_com_cancelamento_de_eco():
    result = _node(
        """
        const B = require('./src/barge-in.js');
        console.log(JSON.stringify(B.MIC_CONSTRAINTS.audio));
        """
    )
    assert result["echoCancellation"]["ideal"] is True
    assert result["noiseSuppression"]["ideal"] is True


def test_widget_e_plataforma_ligados_ao_barge_in():
    main = (ROOT / "src/main.js").read_text(encoding="utf-8")
    desktop = (ROOT / "src/desktop.js").read_text(encoding="utf-8")
    index = (ROOT / "src/index.html").read_text(encoding="utf-8")
    desk_html = (ROOT / "src/desktop.html").read_text(encoding="utf-8")
    assert 'src="barge-in.js"' in index and 'src="barge-in.js"' in desk_html
    # Widget: arma durante a fala, para áudio/fila/stream, transcreve a frase.
    assert "remiraBargeMonitor()?.arm(text)" in main
    assert "remiraInterruptSpeech" in main and "_reader?.cancel()" in main
    assert "/voice/transcribe" in main and "isEchoTranscript" in main
    assert "_bargeCapturing" in main  # não religa reconhecimento durante a captura
    # Plataforma: idem, sem encerrar o modo ao vivo/Hey Myra.
    assert "desktopBargeMonitor()?.arm(text)" in desktop
    assert "speakAbortController?.abort()" in desktop
    assert "isEchoTranscript" in desktop and "bargeCapturing" in desktop
