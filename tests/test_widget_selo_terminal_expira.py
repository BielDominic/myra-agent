"""Selo "Concluído" eterno na pílula compacta (Gabriel, 2026-12-13).

Sem ação pendente, o selo terminal expira sozinho após alguns
segundos e o widget volta ao normal (Pronta/player), sem apagar a
resposta nem interromper a música. Ação pendente nunca expira.
"""
import json
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read(p):
    return (ROOT / p).read_text(encoding="utf-8")


class TestSeloTerminalExpira(unittest.TestCase):
    def test_timer_e_pendente_nunca_expira_no_codigo(self):
        main = read("src/main.js")
        self.assertIn("const ESTADO_TERMINAL_MS = 6000;", main)
        trecho = main.split("function estadoTerminalExpirado")[1][:1800]
        self.assertIn('"aguardando_aprovacao"', trecho)
        self.assertIn('"aguardando_resposta"', trecho)
        self.assertIn("setTimeout", trecho)
        # expiração só mexe no selo/estado, não na vista nem no player
        self.assertIn('updateMascotState("idle", null)', trecho)
        self.assertNotIn("switchView", trecho)
        self.assertNotIn("music", trecho.lower().split("só o selo")[1]
                         if "só o selo" in trecho else trecho)
        # render usa o resultado para selo e aviso
        self.assertIn("const seloExpirado = estadoTerminalExpirado(task, fase);",
                      main)
        self.assertIn("seloExpirado ? null", main)

    def test_comportamento_com_relogio_falso(self):
        main = read("src/main.js")
        inicio = main.index("const ESTADO_TERMINAL_MS")
        fim = main.index("function renderExecucao")
        helper = main[inicio:fim]
        script = """
let agora = 1000000;
Date.now = () => agora;
let timers = [];
global.setTimeout = (fn, ms) => { timers.push({fn, ms}); return timers.length; };
global.clearTimeout = () => {};
let estados = [];
function updateMascotState(s, f) { estados.push([s, f]); }
global.document = { getElementById: () => null };
let reflexos = [];
global.window = { myraActivityReflect: (t) => reflexos.push(t) };
""" + helper + """
const out = {};
const task = {task_id: "t1", terminado_em: 999};
out.antes = estadoTerminalExpirado(task, "concluida");
agora += 5999;
out.quase = estadoTerminalExpirado(task, "concluida");
agora += 1;
out.depois = estadoTerminalExpirado(task, "concluida");
out.timerMs = timers[0].ms;
timers[0].fn();
out.estadoAposTimer = estados;
out.reflexos = reflexos;
// ação pendente nunca expira, mesmo muito depois
out.pendente = estadoTerminalExpirado(task, "aguardando_aprovacao");
agora += 3600000;
out.pendenteDepois = estadoTerminalExpirado(task, "aguardando_resposta");
// tarefa nova ganha o seu próprio prazo
const task2 = {task_id: "t2", terminado_em: 2000};
out.nova = estadoTerminalExpirado(task2, "falhou");
console.log(JSON.stringify(out));
"""
        r = subprocess.run(["node", "-e", script], capture_output=True,
                           text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout.strip())
        self.assertFalse(out["antes"])
        self.assertFalse(out["quase"])
        self.assertTrue(out["depois"])
        self.assertEqual(out["timerMs"], 6000)
        self.assertEqual(out["estadoAposTimer"], [["idle", None]])
        self.assertEqual(out["reflexos"], [None])  # brilho apagado
        self.assertFalse(out["pendente"])
        self.assertFalse(out["pendenteDepois"])
        self.assertFalse(out["nova"])


if __name__ == "__main__":
    unittest.main()


class TestBrilhoMascoteExpira(unittest.TestCase):
    def test_brilho_apaga_com_o_selo(self):
        main = read("src/main.js")
        # timeout do selo limpa o reflexo de atividade (drop-shadow)
        trecho = main.split("function estadoTerminalExpirado")[1][:2000]
        self.assertIn("window.myraActivityReflect(null)", trecho)
        # renders seguintes com tarefa terminal não reacendem o brilho
        self.assertIn("seloExpirado\n        ? (window.myraActivityReflect", main)
        css = read("src/widget-design.css")
        self.assertIn("#mascot,#mascot-running{transition:filter .55s ease}",
                      css)


class TestClipeCompactoSemVao(unittest.TestCase):
    def test_altura_clipe_nao_conta_resultados_escondidos(self):
        main = read("src/main.js")
        trecho = main.split("function alturaIdle()")[1][:3500]
        self.assertIn('document.body.dataset.musicClip === "on"', trecho)
        self.assertIn("larg * 9 / 16", trecho)
        css = read("src/style.css")
        self.assertIn(
            'body[data-music-clip="on"]:not([data-compact="on"]) '
            '.music-miniplayer{flex:none!important}', css)
        self.assertIn(
            'body[data-music-clip="on"]:not([data-compact="on"]) '
            '.music-extra{flex:none!important;overflow:visible}', css)


class TestFundoDinamicoCapa(unittest.TestCase):
    def test_ilha_transparente_com_faixa_capa_pinta_fundo(self):
        css = read("src/widget-design.css")
        bloco = css.split("Fundo dinâmico da capa")[1]
        self.assertIn('body[data-music-track="on"] .island.idle', bloco)
        self.assertIn("background:transparent!important", bloco)
        self.assertIn("background-image:var(--music-cover,none)", bloco)
        # troca de faixa atualiza a var (autoplay/pular/transferência
        # passam todos por pintarFaixa) com fade, sem piscar
        music = read("src/music.js")
        self.assertIn("setProperty('--music-cover'", music)
        self.assertIn("capa-trocando", music)


class TestAutoplaySemRepeticoes(unittest.TestCase):
    def test_codigo_exclui_tocadas_nas_duas_superficies(self):
        for path, marcador in (("src/music.js", "tocadas"),
                               ("src/desktop-platform.js", "musicTocadas")):
            src = read(path)
            self.assertIn(marcador, src, path)
            self.assertIn("limit=20", src, path)
            # anexa à sequência, nunca reinicia a lista inicial
            self.assertNotIn("fila = [faixaAtual, ...itens]", src, path)
            self.assertNotIn("musicQueue = [musicCurrent, ...itens]",
                             src, path)

    def test_sequencia_longa_sem_repetir(self):
        # Simula o algoritmo: fila inicial da pesquisa (com repetições
        # mais à frente) e relacionadas que devolvem sempre a lista
        # inicial + novidades a partir da faixa atual.
        script = """
const chave = (i) => String(i.video_id || i.titulo).toLowerCase();
const tocadas = new Set();
let fila = ['a','b','c','a','b'].map(id=>({video_id:id,titulo:id}));
let idx = 0, atual = fila[0];
tocadas.add(chave(atual));
const sequencia = [atual.video_id];
let geracao = 0;
function relacionadas(atual) {
  geracao++;
  // devolve a lista inicial outra vez + duas novas da faixa atual
  return ['a','b','c',
    atual.video_id + '-x' + geracao, 'n' + geracao]
    .map(id=>({video_id:id,titulo:id}));
}
for (let passo = 0; passo < 11; passo++) {
  tocadas.add(chave(atual));
  let proxima = null;
  for (let i = idx + 1; i < fila.length; i++) {
    if (!tocadas.has(chave(fila[i]))) { proxima = fila[i]; idx = i; break; }
  }
  if (!proxima) {
    const itens = relacionadas(atual)
      .filter(i => !tocadas.has(chave(i)));
    if (!itens.length) break;
    const base = fila.length ? fila : [atual];
    fila = [...base, ...itens];
    proxima = itens[0]; idx = base.length;
  }
  atual = proxima;
  tocadas.add(chave(atual));
  sequencia.push(atual.video_id);
}
console.log(JSON.stringify(sequencia));
"""
        r = subprocess.run(["node", "-e", script], capture_output=True,
                           text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        seq = json.loads(r.stdout.strip())
        self.assertEqual(len(seq), 12, seq)
        self.assertEqual(len(set(seq)), 12, seq)  # zero repetições
        self.assertEqual(seq[:3], ["a", "b", "c"])


class TestRunningSemSobreposicaoEClipeClicavel(unittest.TestCase):
    def test_um_so_estado_e_player_reservado(self):
        main = read("src/main.js")
        self.assertIn("bar.hidden = semPassos", main)
        self.assertIn("timeline.hidden = true", main)
        css = read("src/style.css")
        self.assertIn("padding-bottom:72px!important", css)
        self.assertIn(
            'body[data-running-mode="pill"][data-music-track="on"] '
            '.island.running .view-idle', css)
        self.assertIn('body[data-activity="pensando"] .tool-row', css)

    def test_clique_chega_ao_iframe_do_clipe(self):
        css = read("src/style.css")
        self.assertIn(".island::before,.island::after"
                      "{pointer-events:none!important}", css)
        bloco = css.split('body[data-music-clip="on"] '
                          '.music-clip-wrap iframe{')[1].split("}")[0]
        self.assertIn("pointer-events:auto!important", bloco)
        self.assertIn("opacity:1!important", bloco)
