// ============================================================
// MYRA Widget - Tauri (mascote expressivo + chrome toggle)
// ============================================================

const invoke = window.__TAURI__.core.invoke;

let __myraLocalToken = "";
async function myraAuthFetch(url, options = {}) {
    if (!__myraLocalToken) __myraLocalToken = await invoke("get_local_token");
    const headers = { ...(options.headers || {}), Authorization: "Bearer " + __myraLocalToken };
    const response = await fetch(url, { ...options, headers });
    if (response.status === 401) __myraLocalToken = "";
    return response;
}

window.myraAuthFetch = myraAuthFetch;
const IDLE_W = 220, IDLE_H = 44;
const CARD_W = 440, CARD_H = 340;
const SETTINGS_W = 540, SETTINGS_H = 700;

let lastState = null;
let resetting = false;
// Impede consultas assíncronas sobrepostas: uma resposta antiga "running"
// não pode chegar depois de "done" e reabrir o estado de execução.
let pollInFlight = false;

window.addEventListener("myra-music-playing", () => setWindowSize(lastState || "idle"));
// Esconder/mostrar player no compacto encolhe/cresce a janela na hora
// (sem isto ficava a pilula larga vazia, so com o mascote perdido).
window.addEventListener("myra-music-visibility", () => setWindowSize(lastState || "idle"));
window.addEventListener("myra-extras-open", () => setWindowSize(lastState || "idle"));
window.addEventListener("myra-music-open", () => requestAnimationFrame(sincronizarJanelaComIlha));
// Resize imediato e sincronizado com a ilha: antes havia um atraso de
// 320ms e a ilha mudava de tamanho dentro da janela antiga, cortando/
// espremendo o conteudo ao alterar aparencia (compacto, abrir config.
// do compacto, expandir). Sem atraso e sem transicao de tamanho no
// CSS, ilha e janela tem sempre o mesmo tamanho. Pedidos repetidos
// para o tamanho que a janela ja tem sao ignorados (sem flicker).
const WIDGET_WINDOW_SIZES = {
    idle: [540, 210], "idle-history": [540, 500], compact: [264, 64], "compact-timer": [296, 64], "compact-no-clock": [196, 64], "compact-hover": [264, 106], "compact-timer-hover": [296, 106], "compact-playing": [356, 58], "compact-playing-more": [356, 98], "compact-playing-balloon": [356, 100], "running-music": [540, 470], "compact-balloon": [356, 178],
    pill: [252, 44], running: [540, 340], settings: [SETTINGS_W, SETTINGS_H],
    done: [340, 232], error: [340, 232],
    // Player expandido (busca/resultados): ilha opaca cresce, compacto não.
    music: [540, 640],
};
let __ultimoResizePedido = "";
// Altura do expandido medida do conteudo REAL (cabecalho+pergunta+
// busca+player unico+estado, ou +abas/resultados/clipe quando aberto)
// com margem segura. Fim da altura fixa que cortava a ultima fileira
// (foto do usuário, 0.26.37) em qualquer DPI/escala (unidades logicas).
function alturaIdle() {
    const view = document.querySelector(".view-idle");
    if (!view) return 196;
    // Mede padding/gap REAIS da view (widget-design.css usa 14/16px e
    // gap 10px): a conta antiga (10+12+6, gap 7, piso 160) deixava a
    // ilha/janela mais alta que o conteudo = fundo preto vazio abaixo
    // do ultimo elemento (foto do utilizador). Sem piso artificial: a
    // altura e exatamente a do conteudo visivel.
    const vs = getComputedStyle(view);
    let total = (parseFloat(vs.paddingTop) || 0) + (parseFloat(vs.paddingBottom) || 0);
    const gap = parseFloat(vs.rowGap) || 0;
    let visiveis = 0;
    for (const parte of view.children) {
        const cs = getComputedStyle(parte);
        if (cs.display === "none" || parte.hidden) continue;
        if (cs.position === "absolute" || cs.position === "fixed") continue;
        // scrollHeight inclui conteudo ainda fora da janela atual
        // (resultados YouTube recem-inseridos): medir so o rect
        // cortado criava um circulo — janela nunca crescia.
        let h = Math.max(parte.getBoundingClientRect().height,
            parte.scrollHeight || 0);
        // Miniplayer com resultados: os filhos flex encolhem p/ caber
        // na janela atual, entao rect/scrollHeight do pai = altura ja
        // cortada e a janela nunca crescia (foto MATUE: 10 resultados
        // invisiveis). Medir a lista pelo conteudo real (teto p/ rolar
        // dentro) + resto do player.
        if (parte.id === "music-miniplayer"
            && document.body.dataset.musicOpen === "on") {
            const lista = parte.querySelector("#music-results");
            const n = lista ? lista.children.length : 0;
            if (n) {
                const listaH = Math.min(320, Math.max(
                    lista.scrollHeight || 0, n * 54));
                let resto = 0;
                for (const filho of parte.children) {
                    const fcs = getComputedStyle(filho);
                    if (fcs.display === "none" || filho.hidden) continue;
                    if (filho.classList.contains("music-extra")) {
                        // extra = resultados (+clipe/advanced se abertos)
                        let extra = listaH + 6;
                        const clip = filho.querySelector(".music-clip-wrap");
                        if (clip && !clip.hidden)
                            extra += Math.min(220, clip.scrollHeight || 0) + 6;
                        resto += extra;
                    } else {
                        resto += Math.max(filho.getBoundingClientRect().height,
                            filho.scrollHeight || 0) + 6;
                    }
                }
                h = Math.max(h, resto);
            }
        }
        if (!h) continue;
        total += Math.ceil(h) + (parseFloat(cs.marginTop) || 0)
            + (parseFloat(cs.marginBottom) || 0);
        visiveis++;
    }
    if (visiveis > 1) total += gap * (visiveis - 1);
    total = Math.ceil(total);
    // Musica aberta: teto 640; acima disso os resultados rolam
    // DENTRO da ilha (scroll interno), sem vazio preto nem corte.
    const teto = document.body.dataset.musicOpen === "on" ? 640 : 760;
    total = Math.min(teto, total);
    const island = document.getElementById("island");
    if (island) island.style.setProperty("--idle-h", total + "px");
    return total;
}
// Largura do compacto medida nos elementos VISIVEIS reais (foto:
// "00:03" sobrepunha "Concluido" — estimativa por canvas ignorava
// ponto de atividade, padding, fonte real e controles do timer).
// Relogio absoluto no centro exato: largura simetrica em torno dele
// (zona maior manda) + respiro minimo de 14px de cada lado, para
// mascote/horario-timer/estado/controles/engrenagem nunca se
// tocarem em estado nenhum (idle, pensando, concluido, timer
// correndo/pausado, chamada, sem relogio) nem em DPI algum.
function larguraCompacto() {
    const visivel = (el) => {
        if (!el || el.hidden) return 0;
        const cs = getComputedStyle(el);
        if (cs.display === "none" || cs.visibility === "hidden") return 0;
        return Math.ceil(Math.max(el.getBoundingClientRect().width,
            el.scrollWidth || 0));
    };
    const timerOn = document.body.dataset.timer === "on";
    const mostrarRelogio = document.body.dataset.showClock !== "off" || timerOn;
    const relogioW = mostrarRelogio
        ? Math.max(52, visivel(document.getElementById("widget-clock")) + 4) : 0;
    const esquerda = 16 + Math.max(44,
        visivel(document.getElementById("mascot"))); // padding + mascote
    // zona direita: tudo o que estiver visivel (estado com ponto de
    // atividade, botoes do timer, telefone da chamada) + engrenagem
    const direitaEls = ["widget-state", "btn-remira", "music-show-player"]
        .map(id => visivel(document.getElementById(id))).filter(w => w > 0);
    const timerBtns = document.querySelector(".widget-timer-btns");
    if (timerOn && visivel(timerBtns) > 0) direitaEls.push(visivel(timerBtns));
    const engrenagem = Math.max(30,
        visivel(document.getElementById("btn-open-settings")));
    const direita = 12 + engrenagem
        + direitaEls.reduce((a, w) => a + w + 8, 0); // padding + gaps
    const respiro = 14;
    const total = mostrarRelogio
        ? Math.max(264, Math.min(440,
            relogioW + 2 * (Math.max(esquerda, direita) + respiro)))
        : Math.max(196, Math.min(440, esquerda + direita + respiro));
    document.documentElement.style.setProperty(
        "--compact-w", total + "px");
    return total;
}
window.myraLarguraCompacto = larguraCompacto;
document.fonts?.ready.then(() => sincronizarJanelaComIlha());
window.myraSyncWidgetSize = () => pedirResizeJanela(tamanhoJanelaAtual());
// Cartao do resumo diario: janela cresce ANTES de o cartao aparecer
// (nunca nasce cortado na pilula/expandido pequeno) e volta ao
// tamanho da ilha ao fechar. Enquanto o cartao esta aberto ele e o
// DONO do tamanho da janela: sincronizacoes de musica/atividade
// (tocar pela plataforma, estado a mudar) nao podem encolher a
// janela por cima dele — era a foto do compacto com o cartao
// cortado e scrollbar, sem mascote nem player.
let __briefingAltura = 0;
window.myraBriefingAberto = () => __briefingAltura > 0;
window.myraBriefingResize = async (abrir, altura) => {
    if (abrir) {
        __ultimoResizePedido = "";
        const h = Math.max(260, Math.min(560, Math.round(altura) || 360));
        __briefingAltura = h;
        try {
            await invoke('resize_window', { width: 440, height: h });
            await aguardarTamanhoJanela([440, h]);
        } catch (e) { console.error("[RESIZE]", e); }
    } else {
        __briefingAltura = 0;
        __ultimoResizePedido = "";
        sincronizarJanelaComIlha();
    }
};
// O invoke resolve antes de a janela nativa aplicar o tamanho
// (Windows assincrono): mostrar a vista nova nesse intervalo era
// o passo "executando" cortado a meio. Esperar innerWidth/Height
// confirmarem o alvo (tolerancia DPI) antes de switchView mostrar.
async function aguardarTamanhoJanela(alvo, ms = 900) {
    const fim = Date.now() + ms;
    while (Date.now() < fim) {
        if (Math.abs(window.innerWidth - alvo[0]) <= 2
            && Math.abs(window.innerHeight - alvo[1]) <= 2) return true;
        await new Promise(r => requestAnimationFrame(r));
    }
    return Math.abs(window.innerWidth - alvo[0]) <= 2
        && Math.abs(window.innerHeight - alvo[1]) <= 2;
}
async function pedirResizeJanela(size, tentativa = 0) {
    // Resumo diario aberto manda no tamanho: musica/atividade nao
    // encolhem a janela por cima do cartao (foto compacto quebrado).
    if (__briefingAltura > 0) {
        if (Math.abs(window.innerWidth - 440) > 2
            || Math.abs(window.innerHeight - __briefingAltura) > 2) {
            try {
                await invoke('resize_window',
                    { width: 440, height: __briefingAltura });
                await aguardarTamanhoJanela([440, __briefingAltura]);
            } catch (e) { console.error("[RESIZE]", e); }
        }
        return;
    }
    let alvo = (size === "done" || size === "error")
        ? [340, alturaResposta()]
        : (size === "running" || size === "running-music")
            ? [540, alturaRunning()]
        : (size === "idle" || size === "idle-history" || size === "music")
            ? [540, alturaIdle()] : WIDGET_WINDOW_SIZES[size];
    if (alvo && size.startsWith("compact") && !size.startsWith("compact-playing"))
        alvo = [larguraCompacto(), alvo[1]];
    if (!alvo) return;
    if (window.innerWidth === alvo[0] && window.innerHeight === alvo[1]) return;
    const chaveResize = size + ":" + alvo.join("x");
    if (__ultimoResizePedido === chaveResize) {
        // Pedido igual ja em curso: nao mostrar a vista nova antes
        // de a janela confirmar o tamanho final.
        await aguardarTamanhoJanela(alvo);
        return;
    }
    __ultimoResizePedido = chaveResize;
    try {
        if (size.startsWith("compact") && !size.startsWith("compact-playing"))
            await invoke('resize_window', { width: alvo[0], height: alvo[1] });
        else if (size === "settings" || size === "music" || size === "running" || size === "running-music" || size === "done" || size === "error" || size === "idle-history" || size === "idle")
            await invoke('resize_window', { width: alvo[0], height: alvo[1] });
        else await invoke('set_widget_size', { size });
        await aguardarTamanhoJanela(alvo);
    } catch (e) { console.error("[RESIZE]", e); }
    finally {
        setTimeout(() => {
            if (__ultimoResizePedido === chaveResize) __ultimoResizePedido = "";
            // Autocorreção: se a janela não ficou do tamanho da ilha
            // (corrida/falha nativa), pede de novo em vez de deixar a
            // pílula vazia/cortada numa janela divergente.
            if ((window.innerWidth !== alvo[0] || window.innerHeight !== alvo[1])
                && tamanhoJanelaAtual() === size && tentativa < 4) {
                pedirResizeJanela(size, tentativa + 1);
            }
        }, 450);
    }
}
function alturaRunning() {
    // Completo opcao 5 e 540 de largura COM ou SEM musica. O passo
    // anterior (executando, sem musica) caia no tamanho fixo antigo
    // 340x340: cabecalho/botoes e conteudo cortados a meio.
    // Altura pelo conteudo: medir se a vista esta ativa; se ainda
    // esta inativa (resize antes de mostrar), estimar pelo texto
    // real (objetivo/pergunta/etapas), nunca rects=0.
    const view = document.querySelector(".view-running");
    if (!view) return 340;
    if (view.classList.contains("active")) {
        let total = 30; // padding 14+16
        let visiveis = 0;
        for (const parte of view.children) {
            const cs = getComputedStyle(parte);
            if (cs.display === "none" || parte.hidden) continue;
            const h = Math.max(parte.getBoundingClientRect().height,
                parte.scrollHeight || 0);
            if (!h) continue;
            total += Math.ceil(h); visiveis++;
        }
        if (visiveis > 1) total += 11 * (visiveis - 1);
        if (total > 120) return Math.max(264, Math.min(640, total + 14));
    }
    const linhas = (txt, porLinha) => Math.max(1,
        Math.ceil(String(txt || "").trim().length / porLinha));
    const objetivo = document.getElementById("task-objective");
    let conteudo = 26 + 22 + 4 + 20 + 30; // cartao+estado+progresso+margens reais
    if (objetivo && !objetivo.hidden && objetivo.textContent.trim())
        conteudo += linhas(objetivo.textContent, 62) * 20 + 6;
    const tool = document.getElementById("tool-name");
    if (tool && tool.textContent.trim() && tool.textContent.trim() !== "\u2014")
        conteudo += 24;
    const timeline = document.getElementById("task-timeline");
    const etapas = timeline ? timeline.children.length : 0;
    conteudo += etapas ? etapas * 24 + 6 : 26;
    const pendente = document.getElementById("running-pending");
    if (pendente && !pendente.hidden) {
        const pergunta = document.getElementById("running-question");
        conteudo += 26 + linhas(pergunta?.textContent, 58) * 20 + 54;
        const form = document.getElementById("running-answer-form");
        if (form && !form.hidden) conteudo += 54;
        const sug = document.getElementById("running-reply-suggestions");
        if (sug && !sug.hidden) conteudo += 84;
    }
    const mini = document.getElementById("music-miniplayer");
    const comMusica = document.body.dataset.musicTrack === "on"
        && mini && mini.parentElement === view;
    const total = 30 + 57 + 11 + conteudo + 11 + 52 + 12
        + (comMusica ? 118 + 11 : 0);
    return Math.max(264, Math.min(640, total));
}
function alturaResposta() {
    // Altura pelo conteudo REAL: a vista de resposta ainda esta
    // inativa (display:none) quando o resize e pedido, por isso
    // medir rects dava 0 e caia numa estimativa curta com teto
    // 440 — texto longo (resumo diario) ficava cortado com
    // scrollbar nativa. Medir o texto linha a linha (largura util
    // ~292px a 13px = ~38 caracteres) + cabecalho/acoes/rodape
    // fixos; teto 640 e so acima disso rola DENTRO, com barra fina.
    const erro = document.querySelector(".view-error.active")
        || (lastState === "error" ? document.querySelector(".view-error") : null);
    const el = document.getElementById(erro ? "error-text" : "result-text");
    const texto = (el?.textContent || "").trim();
    let linhas = 0;
    for (const paragrafo of texto.split("\n"))
        linhas += Math.max(1, Math.ceil(paragrafo.length / 32));
    const sugestoes = document.getElementById("widget-reply-suggestions");
    const extraSugestoes = sugestoes && !sugestoes.hidden ? 76 : 0;
    const total = 283 + linhas * 22 + extraSugestoes;
    return document.body.dataset.conversa === "on"
        ? Math.max(170, Math.min(440, total))
        : Math.max(190, Math.min(640, total));
}
function tamanhoJanelaAtual() {
    const island = document.getElementById("island");
    const compact = document.body.dataset.compact === "on";
    if (island?.classList.contains("settings")) return "settings";
    if (island?.classList.contains("running"))
        return document.body.dataset.runningMode === "pill"
            ? (document.body.dataset.musicTrack === "on"
                ? "compact-playing-more" : "pill")
            : (document.body.dataset.musicTrack === "on"
                ? "running-music" : "running");
    if (island?.classList.contains("done")) return "done";
    if (island?.classList.contains("error")) return "error";
    if (compact) {
        if (document.body.dataset.compactBalloon === "on")
            return "compact-balloon";
        if (document.body.dataset.musicPlayerVisible === "on")
            return document.body.dataset.musicMore === "on"
                ? "compact-playing-more"
                : document.body.dataset.balloon === "on"
                    ? "compact-playing-balloon" : "compact-playing";
        const balao = document.body.dataset.balloon === "on";
        if (document.body.dataset.timer === "on")
            return balao ? "compact-timer-hover" : "compact-timer";
        if (balao) return "compact-hover";
        return document.body.dataset.showClock === "off"
            ? "compact-no-clock" : "compact";
    }
    if (document.body.dataset.musicOpen === "on") return "music";
    return document.body.dataset.history === "on" ? "idle-history" : "idle";
}
function sincronizarJanelaComIlha() { pedirResizeJanela(tamanhoJanelaAtual()); }
async function setWindowSize(state) {
    const compact = document.body.dataset.compact === "on";
    let size;
    if (state === "idle") size = tamanhoJanelaAtual();
    else if (state === "settings") size = "settings";
    else if (state === "running" && document.body.dataset.runningMode === "pill") size = "pill";
    else if (state === "done" || state === "error") size = state;
    else if (state === "running") size =
        document.body.dataset.musicTrack === "on" ? "running-music" : "running";
    else size = "running";
    await pedirResizeJanela(size);
}
// Qualquer mudanca de aparencia/modo re-sincroniza a janela na hora,
// mesmo quando quem muda e outro modulo (features.js alterna compacto/
// tema e abre configuracoes com resize atrasado proprio; o pedido
// atrasado depois e p/ o mesmo tamanho e vira no-op nativo).
window.addEventListener("myra-mascot-settings", sincronizarJanelaComIlha);
window.addEventListener("focus", sincronizarJanelaComIlha);
document.addEventListener("visibilitychange", () => {
    if (!document.hidden) sincronizarJanelaComIlha();
});
(function observarIlhaEJanela() {
    const ligar = () => {
        const island = document.getElementById("island");
        if (!island || island.dataset.resizeSync) return;
        island.dataset.resizeSync = "1";
        new MutationObserver(sincronizarJanelaComIlha)
            .observe(island, { attributes: true, attributeFilter: ["class"] });
        new MutationObserver(sincronizarJanelaComIlha)
            .observe(document.body, { attributes: true,
                attributeFilter: ["data-compact", "data-music-playing", "data-music-track", "data-music-player-visible",
                                  "data-music-open", "data-music-clip", "data-music-player-hidden",
                                  "data-running-mode", "data-balloon", "data-compact-balloon", "data-music-more", "data-history", "data-show-clock", "data-timer"] });
        if (window.ResizeObserver) {
            const ro = new ResizeObserver(() =>
                requestAnimationFrame(sincronizarJanelaComIlha));
            document.querySelectorAll(".view-idle > *")
                .forEach(el => ro.observe(el));
            // Resultados inseridos sao netos da view: sem observar a
            // lista, a janela nao crescia e ficavam abaixo do corte.
            // Estado muda ("Pronta"->"Pensando"): largura acompanha.
            const estadoEl = document.getElementById("widget-state");
            if (estadoEl) new MutationObserver(() =>
                requestAnimationFrame(sincronizarJanelaComIlha))
                .observe(estadoEl, { childList: true, characterData: true, subtree: true });
            // Executando: objetivo/etapas/pergunta crescem durante
            // a tarefa — janela acompanha, conteudo nunca corta.
            const viewRunning = document.querySelector(".view-running");
            if (viewRunning) new MutationObserver(() =>
                requestAnimationFrame(sincronizarJanelaComIlha))
                .observe(viewRunning, { childList: true, subtree: true,
                    characterData: true, attributes: true,
                    attributeFilter: ["hidden"] });
            const resultados = document.getElementById("music-results");
            if (resultados) {
                ro.observe(resultados);
                new MutationObserver(() =>
                    requestAnimationFrame(sincronizarJanelaComIlha))
                    .observe(resultados, { childList: true });
            }
        }
    };
    if (document.getElementById("island")) ligar();
    else window.addEventListener("DOMContentLoaded", ligar);
})();

let __switchSeq = 0;
async function switchView(state) {
    const island = document.getElementById("island");
    if (!island) return;
    const seq = ++__switchSeq;

    const settingsOpen = island.classList.contains("settings");
    // Resize ANTES de mostrar a nova vista: trocar a classe primeiro
    // animava a ilha (300ms) dentro da janela ainda no tamanho
    // antigo e o conteudo nascia cortado/deslocado ao carregar
    // (foto do atalho expandido). A vista antiga fica visivel ate
    // a janela nativa confirmar o novo tamanho.
    if (!settingsOpen) await setWindowSize(state);
    if (seq !== __switchSeq) return; // estado mais novo ja mandou
    island.classList.remove("idle", "running", "done", "error");
    island.classList.add(state);

    // A tarefa pode mudar enquanto as configuracoes estao abertas.
    // Atualiza o estado de retorno sem fechar a tela de configuracoes.
    if (settingsOpen) {
        island.dataset.prevState = state;
        document.querySelectorAll(".view").forEach(v => v.classList.remove("active"));
        document.querySelector(".view-settings")?.classList.add("active");
        updateMascotState(state);
        return;
    }

    document.querySelectorAll(".view").forEach(v => v.classList.remove("active"));
    const view = document.querySelector(".view-" + state);
    if (view) view.classList.add("active");

    updateMascotState(state);
}

function updateMascotState(state, fase) {
    // Orb open-mascot: expressão ligada ao estado real da fonte única.
    const porFase = {
        recebida: "thinking", planejando: "thinking", executando: "working",
        aguardando_aprovacao: "waiting", aguardando_resposta: "waiting",
        pausada: "paused", concluida: "success", falhou: "error",
        cancelada: "idle",
    };
    let orbState = porFase[fase] ||
        (state === "running" ? "working" : state === "done" ? "success"
            : state === "error" ? "error" : "idle");
    if (orbState === "idle" &&
        document.getElementById("mascot")?.classList.contains("sleeping")) {
        orbState = "sleeping";
    }
    document.querySelectorAll("myra-orb:not(.avatar-settings-preview)")
        .forEach(orb => { orb.dataset.state = orbState; });
    // Fonte unica p/ CSS: trabalho tem prioridade sobre a danca da
    // musica (mascote executando/pensando nao danca; musica continua).
    document.body.dataset.mascotState = orbState;
    const estadoEl = document.getElementById("widget-state");
    if (estadoEl) estadoEl.textContent =
        { idle: "Pronta", thinking: "Pensando", working: "Executando",
          waiting: "Precisa de você", paused: "Pausada",
          success: "Concluído", error: "Erro", sleeping: "Dormindo",
          listening: "Ouvindo" }[orbState] || "Pronta";
    // Musica visivel tambem executando: o miniplayer (mesmo no, sem
    // reiniciar a faixa) mora na view running durante a tarefa e
    // volta p/ idle depois. Compacto idem (pilula cresce, ver CSS).
    const mini = document.getElementById("music-miniplayer");
    if (mini) {
        const destino = state === "running"
            ? document.querySelector(".view-running")
            : document.querySelector(".view-idle");
        if (destino && mini.parentElement !== destino) {
            // Opcao 5 ilha dinamica: player fundido logo abaixo do
            // cabecalho (nunca no fim, apos o rodape — era o vazio).
            if (state === "running") destino.querySelector(".header")
                ?.after(mini);
            else destino.insertBefore(mini,
                document.getElementById("music-show-player"));
        }
    }
}

function setupMascotClick() {
    document.querySelectorAll('.mascot').forEach(m => {
        m.addEventListener('click', (e) => {
            e.stopPropagation();
            console.log("[MASCOT] click -> abrir chat");
        });
    });
}

async function controlarAtiva(acao) {
    const status = window.__ultimoStatus || {};
    if (!status.task_id || typeof window.myraControlarTarefa !== "function") return;
    const task = (status.tarefas || []).find(t => t.task_id === status.task_id) || status;
    await window.myraControlarTarefa(task, acao, null);
}

async function closeWidget() {
    // Fechar o cartão só dispensa tarefa terminal; tarefa ativa continua
    // no backend e o widget volta a mostrar o estado real ao reconciliar.
    const status = window.__ultimoStatus || {};
    if (status.terminal || status.state === "done" || status.state === "error") {
        await controlarAtiva("dispensar");
    } else {
        switchView("idle");
    }
}

async function resetWidget() {
    // OK/Entendido só volta ao compacto (mascote+engrenagem); nunca
    // fecha/oculta o widget — isso é só o toggle da plataforma.
    await closeWidget();
    document.body.dataset.compact = "on";
    localStorage.setItem("myra-compact", "on");
    switchView("idle");
}

async function cancelTask() {
    // Cancelar pede ao backend (com confirmação) e aguarda ele confirmar;
    // a interface não finge idle nem conclui por conta própria.
    await controlarAtiva("cancelar");
}

async function pollStatus() {
    // Reconciliação: a fonte única é o backend (execution.js/SSE).
    if (typeof window.myraReconciliarExecucao === "function") {
        await window.myraReconciliarExecucao();
        return;
    }
    try {
        const status = await invoke('get_task_status');
        if (status) renderExecucao(status, null);
    } catch (e) { /* offline: mantém último estado confirmado */ }
}

function renderExecucao(snapshot, destaque) {
    const task = destaque || snapshot;
    const fase = task.fase || null;
    const conversa = Boolean(task.conversa);
    document.body.dataset.conversa = conversa ? "on" : "off";
    const state = !task.task_id || task.dispensada ? "idle"
        : fase === "concluida" ? "done"
        : fase === "falhou" ? "error"
        : fase === "cancelada" ? "idle"
        : conversa ? "idle"  // conversa: mascote pensando, sem janela de passos
        : "running";
    renderTaskProgress(snapshot);
    updatePauseResumeButton(snapshot);
    updateMascotState(state, fase);
    const notice = document.getElementById("mascot-notice");
    if (notice) {
        const kind = fase === "aguardando_aprovacao" || fase === "aguardando_resposta"
            ? "pendente" : fase === "concluida" ? "concluida"
            : fase === "falhou" ? "erro" : null;
        notice.hidden = !kind || task.dispensada;
        if (kind) {
            notice.dataset.kind = kind;
            notice.title = kind === "pendente" ? "Aprovação pendente — toque para resolver"
                : kind === "concluida" ? "Tarefa concluída — toque para ver"
                : "Algo falhou — toque para ver";
            notice.setAttribute("aria-label", notice.title);
        }
    }
    renderRecentActions(snapshot);
    const tool = document.getElementById("tool-name");
    const actKind = window.myraActivityReflect ? window.myraActivityReflect(task) : null;
    if (tool) {
        const act = actKind && window.myraActivity?.labels?.[actKind];
        tool.textContent = act ? act.icon + " " + act.label +
            (task.ferramenta ? " · " + task.ferramenta : "")
            : task.ferramenta || task.passo_atual || "—";
        tool.style.color = act ? act.cor : "";
        if (tool.parentElement) tool.parentElement.hidden =
            !act && !(task.ferramenta || task.passo_atual);
    }
    const tempo = document.getElementById("meta-tempo");
    if (tempo && task.iniciado_em) {
        const fim = task.terminado_em || Date.now() / 1000;
        tempo.textContent = "\u23F1 " + Math.max(0, Math.floor(fim - task.iniciado_em)) + "s";
    }
    const passos = document.getElementById("meta-passos");
    if (passos) passos.hidden = conversa;
    if (passos && !conversa) {
        const atual = task.passo_num || 0;
        passos.textContent = "\u2699 " + atual + (atual === 1 ? " passo" : " passos");
    }
    const pillTimer = document.getElementById("pill-timer");
    if (pillTimer && task.iniciado_em) {
        pillTimer.textContent = Math.max(0, Math.floor(Date.now() / 1000 - task.iniciado_em)) + "s";
    }
    if (state !== lastState) {
        lastState = state;
        if (state === "done") {
            const result = document.getElementById("result-text");
            if (result) result.textContent = task.resultado || "(sem resultado)";
            const sug = document.getElementById("widget-reply-suggestions");
            if (sug && window.MyraReplySuggestions) {
                window.MyraReplySuggestions.render(sug, task.resultado || "", {
                    lang: document.documentElement.lang,
                    onSend: (v) => { recordRequest(v); void runMyraObjective(v); },
                    onEdit: (v) => { switchView("idle"); const i = document.getElementById("quick-ask-input"); if (i) { i.value = v; i.focus(); } },
                });
                sincronizarJanelaComIlha();
            }
            saveTaskHistory(snapshot, "done");
            if (window.myraOnDone) window.myraOnDone();
            if (document.body.dataset.compact === "on" && window.myraCompactBalloon) {
                const resumo = String(task.resultado || "Concluído.").trim();
                window.myraCompactBalloon({ kind: "sugestoes", destino: "done",
                    texto: "Concluído: " + (resumo.length > 110
                        ? resumo.slice(0, 107) + "…" : resumo) });
            }
        }
        if (state === "error") {
            const err = document.getElementById("error-text");
            if (err) err.textContent = task.erro || "(sem mensagem)";
            saveTaskHistory(snapshot, "error");
            if (window.myraOnError) window.myraOnError();
        }
        // Compacto concluido/erro: fica na pilula com aviso/resumo;
        // chips + campo livre so no completo (Ver sugestoes expande).
        if (document.body.dataset.compact === "on"
            && (state === "done" || state === "error")) {
            switchView("idle");
        } else switchView(state);
    }
}

function renderRecentActions(snapshot) {
    const box = document.getElementById("exec-recent");
    if (!box) return;
    const tarefas = (snapshot && snapshot.tarefas) || [];
    box.replaceChildren();
    tarefas.slice(0, 5).forEach((t) => {
        const row = document.createElement("div");
        row.textContent = (t.objetivo || t.task_id) + " — " +
            (window.myraExecucao?.faseLabel ? window.myraExecucao.faseLabel(t) : t.fase || "");
        box.append(row);
    });
    if (!tarefas.length) box.textContent = "Nenhuma ação ainda.";
}

const MYRA_REQUESTS_KEY = "myra-request-history";
function renderRequestHistory() {
    const box = document.getElementById("request-history");
    const list = document.getElementById("request-history-list");
    if (!box || !list) return;
    const rows = safeLocalArray(MYRA_REQUESTS_KEY);
    box.hidden = !rows.length;
    document.body.dataset.history = rows.length ? "on" : "off";
    list.replaceChildren();
    rows.slice(0, 8).forEach((row) => {
        const li = document.createElement("li");
        const btn = document.createElement("button");
        btn.type = "button";
        btn.textContent = row.texto;
        btn.title = "Repetir: " + row.texto;
        btn.addEventListener("click", () => void runMyraObjective(row.texto));
        li.append(btn);
        list.append(li);
    });
    sincronizarJanelaComIlha();
}
function recordRequest(texto) {
    const rows = safeLocalArray(MYRA_REQUESTS_KEY)
        .filter((r) => r.texto !== texto);
    rows.unshift({ texto, em: Date.now() });
    try { localStorage.setItem(MYRA_REQUESTS_KEY,
        JSON.stringify(rows.slice(0, 20))); } catch (_) {}
    renderRequestHistory();
}
function setupMascotBalloon() {
    // SEM hover (decisao do utilizador): passar o mouse/foco no compacto
    // nunca abre balao nem tooltip, em estado nenhum. O balao so
    // aparece por EVENTO real (fim do timer, aprovacao/pergunta via
    // myraBalloonShow), temporario e fora da pilula, sem sobrepor.
    const island = document.getElementById("island");
    const balloon = document.getElementById("mascot-balloon");
    const text = document.getElementById("mascot-balloon-text");
    if (!island || !balloon || !text) return;
    // tooltip nativo (title) tambem e hover: fora da pilula inteira,
    // aria-label continua para acessibilidade.
    island.querySelectorAll(".view-idle [title]").forEach(
        el => el.removeAttribute("title"));
    let timer = null;
    const esconder = () => {
        clearTimeout(timer);
        balloon.hidden = true;
        document.body.dataset.balloon = "off";
        sincronizarJanelaComIlha();
    };
    balloon.hidden = true;
    document.body.dataset.balloon = "off";
    window.myraBalloonShow = (msg, ms = 6000) => {
        if (document.body.dataset.compact !== "on" || !msg) return;
        clearTimeout(timer);
        text.textContent = msg;
        balloon.hidden = false;
        document.body.dataset.balloon = "on";
        sincronizarJanelaComIlha();
        timer = setTimeout(esconder, ms);
    };
    window.myraBalloonHide = esconder;
}

function setupCompactBalloon() {
    // Compacto: aprovacao/pergunta e sugestoes sao so AVISO fora da
    // pilula (sem hover, nunca dentro dela). Aprovacao decide ali
    // mesmo (Aprovar/Recusar reais) ou expande p/ Detalhes; sugestoes
    // mostram resumo e o completo traz chips + campo livre.
    const box = document.getElementById("compact-balloon");
    if (!box) return;
    const texto = document.getElementById("compact-balloon-text");
    const btns = { approve: document.getElementById("compact-balloon-approve"),
        reject: document.getElementById("compact-balloon-reject"),
        open: document.getElementById("compact-balloon-open"),
        close: document.getElementById("compact-balloon-close") };
    let atual = null;
    const esconder = () => { atual = null; box.hidden = true;
        document.body.dataset.compactBalloon = "off";
        sincronizarJanelaComIlha(); };
    const expandir = () => { const destino = atual?.destino || "running";
        esconder();
        if (window.myraSetCompact) window.myraSetCompact(false);
        switchView(destino); };
    btns.open.addEventListener("click", expandir);
    btns.close.addEventListener("click", esconder);
    const decidir = (acao) => async (e) => {
        if (!atual?.task || !window.myraControlarTarefa) return;
        e.currentTarget.disabled = true;
        await window.myraControlarTarefa(atual.task, acao, e.currentTarget);
        e.currentTarget.disabled = false;
    };
    btns.approve.addEventListener("click", decidir("aprovar"));
    btns.reject.addEventListener("click", decidir("recusar"));
    window.myraCompactBalloon = (info) => {
        if (!info || document.body.dataset.compact !== "on") {
            if (!info) esconder();
            return;
        }
        atual = info;
        texto.textContent = info.texto || "";
        const controles = info.task?.controles || [];
        btns.approve.hidden = !controles.includes("aprovar");
        btns.reject.hidden = !controles.includes("recusar");
        const en = (localStorage.getItem("myra-lang") || "pt-BR").startsWith("en");
        btns.approve.textContent = en ? "Approve" : "Aprovar";
        btns.reject.textContent = en ? "Reject" : "Recusar";
        btns.close.textContent = en ? "Close" : "Fechar";
        btns.open.textContent = info.kind === "sugestoes"
            ? (en ? "See suggestions" : "Ver sugestões")
            : (en ? "Details" : "Detalhes");
        btns.close.hidden = info.kind === "aprovacao";
        box.hidden = false;
        document.body.dataset.compactBalloon = "on";
        sincronizarJanelaComIlha();
    };
    window.myraCompactBalloonHide = esconder;
}
function setupWidgetExtras() {
    setupMascotBalloon();
    setupCompactBalloon();
    renderRequestHistory();
    document.getElementById("request-history-clear")
        ?.addEventListener("click", () => {
            localStorage.removeItem(MYRA_REQUESTS_KEY);
            renderRequestHistory();
        });
    // Pedido rápido sem abrir o chat (origem widget, fonte única).
    document.getElementById("quick-ask")?.addEventListener("submit", (e) => {
        e.preventDefault();
        const input = document.getElementById("quick-ask-input");
        const objetivo = input.value.trim();
        if (!objetivo) return;
        input.value = "";
        recordRequest(objetivo);
        void runMyraObjective(objetivo);
    });
    // Aviso do mascote: um clique ver/resolver.
    document.getElementById("mascot-notice")?.addEventListener("click", (e) => {
        e.stopPropagation();
        if (window.myraSetCompact) window.myraSetCompact(false);
        const status = window.__ultimoStatus || {};
        if (status.fase === "concluida") switchView("done");
        else if (status.fase === "falhou") switchView("error");
        else switchView("running");
    });
    document.getElementById("btn-undo-last")?.addEventListener("click", async (e) => {
        e.stopPropagation();
        try {
            const r = await myraAuthFetch("http://127.0.0.1:8000/undo",
                { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
            const data = await r.json();
            const fb = document.getElementById("exec-feedback");
            if (fb) fb.textContent = data.result || data.status || "Desfeito.";
        } catch (err) { console.error("[UNDO]", err); }
    });
    // Arrastar/soltar arquivo, imagem ou texto sobre o mascote.
    const mascot = document.getElementById("mascot");
    const actions = document.getElementById("drop-actions");
    if (!mascot || !actions) return;
    const showActions = (items) => {
        actions.replaceChildren();
        items.forEach(([label, fn]) => {
            const btn = document.createElement("button");
            btn.type = "button"; btn.textContent = label;
            btn.addEventListener("click", async () => {
                actions.hidden = true;
                await fn();
            });
            actions.append(btn);
        });
        const cancel = document.createElement("button");
        cancel.type = "button"; cancel.textContent = "Cancelar";
        cancel.addEventListener("click", () => { actions.hidden = true; });
        actions.append(cancel);
        actions.hidden = false;
        if (window.myraSetCompact) window.myraSetCompact(false);
    };
    const postJson = async (path, payload) => {
        const r = await myraAuthFetch("http://127.0.0.1:8000" + path, {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload),
        });
        return r.json();
    };
    const uploadFile = async (file) => {
        const buffer = await file.arrayBuffer();
        let binary = "";
        const bytes = new Uint8Array(buffer);
        for (let i = 0; i < bytes.length; i += 32768) {
            binary += String.fromCharCode.apply(null, bytes.subarray(i, i + 32768));
        }
        return postJson("/files/upload", {
            filename: file.name, content_base64: btoa(binary), lang: "pt-BR",
        });
    };
    const islandDrop = document.getElementById("island");
    ["dragenter", "dragover"].forEach((nome) =>
        islandDrop.addEventListener(nome, (e) => {
            e.preventDefault();
            if (e.dataTransfer) e.dataTransfer.dropEffect = "copy";
            mascot.classList.add("drop-target");
        }));
    islandDrop.addEventListener("dragleave", (e) => {
        if (!islandDrop.contains(e.relatedTarget))
            mascot.classList.remove("drop-target");
    });
    islandDrop.addEventListener("drop", (e) => {
        e.preventDefault(); mascot.classList.remove("drop-target");
        const file = e.dataTransfer.files && e.dataTransfer.files[0];
        const uri = (e.dataTransfer.getData("text/uri-list") || "")
            .split("\n").find(l => l && !l.startsWith("#")) || "";
        const html = e.dataTransfer.getData("text/html") || "";
        const href = (html.match(/href=["']([^"']+)["']/) || [])[1] || "";
        const link = uri.trim() || href;
        const text = e.dataTransfer.getData("text/plain") || link;
        if (file) {
            const isPdf = /\.pdf$/i.test(file.name);
            const isImg = /^image\//.test(file.type || "");
            showActions([
                [isPdf ? "Ler PDF" : isImg ? "Ler imagem" : "Ler arquivo", async () => {
                    const data = await uploadFile(file);
                    void runMyraObjective("Resuma o arquivo " +
                        (data.arquivo || file.name) + " que acabei de soltar no widget");
                }],
                ["Resumir", async () => {
                    const data = await uploadFile(file);
                    void runMyraObjective("Resuma em tópicos o arquivo " +
                        (data.arquivo || file.name));
                }],
                ["Guardar na memória", async () => {
                    await postJson("/memory/remember", {
                        kind: "arquivo", title: file.name,
                        content: "Arquivo solto no widget: " + file.name,
                        source: "widget",
                    });
                }],
            ]);
        } else if (link && /^https?:\/\//i.test(link)) {
            showActions([
                ["Abrir link", async () => {
                    void runMyraObjective("Abra e resuma este link: " + link);
                }],
                ["Resumir link", async () => {
                    void runMyraObjective("Resuma o conteúdo deste link: " + link);
                }],
                ["Guardar na memória", async () => {
                    await postJson("/memory/remember", {
                        kind: "link", title: link.slice(0, 60),
                        content: link, source: "widget",
                    });
                }],
            ]);
        } else if (text && text.trim()) {
            showActions([
                ["Resumir texto", async () => {
                    const data = await postJson("/clipboard/transform",
                        { text: text.trim(), action: "resumir" });
                    void runMyraObjective("Mostre este resumo: " +
                        (data.resultado || text.trim().slice(0, 200)));
                }],
                ["Guardar na memória", async () => {
                    await postJson("/memory/remember", {
                        kind: "texto", title: text.trim().slice(0, 60),
                        content: text.trim(), source: "widget",
                    });
                }],
                ["Executar como tarefa", async () => {
                    void runMyraObjective(text.trim());
                }],
            ]);
        }
    });
}

window.myraRenderExecucao = renderExecucao;
window.myraRunObjective = (o) => runMyraObjective(o);


// Recursos adicionais: progresso, pausa/retomada, historico e rotinas locais
const MYRA_HISTORY_KEY = "myra-task-history-v1";
const MYRA_ROUTINES_KEY = "myra-routines-v1";
const MYRA_MAX_HISTORY = 30;

function safeLocalArray(key) {
    try {
        const value = JSON.parse(localStorage.getItem(key) || "[]");
        return Array.isArray(value) ? value : [];
    } catch (_) { return []; }
}

let _lastTimelineSignature = "";
function renderTaskProgress(status) {
    const objective = document.getElementById("task-objective");
    const fill = document.getElementById("task-progress-fill");
    const bar = fill && fill.parentElement;
    const label = document.getElementById("task-progress-label");
    const percent = document.getElementById("task-progress-percent");
    const timeline = document.getElementById("task-timeline");
    if (!objective || !fill || !label || !percent || !timeline) return;
    const goal = String(status.objetivo || window.__ultimoObjetivo || "").trim();
    objective.textContent = goal;
    objective.hidden = !goal;
    const current = Math.max(0, Number(status.passo_num) || 0);
    const total = Math.max(0, Number(status.passo_total) || 0);
    const isPaused = status.fase === "pausada";
    // Barra honesta: 100% só em conclusão real; sem total conhecido,
    // indeterminada (atividade), nunca um percentual inventado.
    const value = typeof status.progresso === "number" ? status.progresso : null;
    if (bar) bar.dataset.indeterminate = value === null ? "true" : "false";
    fill.style.width = (value === null ? 38 : value) + "%";
    if (bar) {
        if (value === null) bar.removeAttribute("aria-valuenow");
        else bar.setAttribute("aria-valuenow", String(value));
    }
    const faseTexto = window.myraExecucao?.faseLabel
        ? window.myraExecucao.faseLabel(status) : "";
    label.textContent = isPaused ? "Pausada — pronta para retomar" :
        status.fase === "aguardando_aprovacao" ? "Aguardando sua aprovação" :
        status.fase === "aguardando_resposta" ? "Aguardando sua resposta" :
        total > 0 ? ("Etapa " + Math.min(current || 1, total) + " de " + total) :
        faseTexto || "Planejando";
    percent.textContent = value === null ? "" : value + "%";
    const history = Array.isArray(status.historico) ? status.historico : [];
    const recent = history.slice(-4);
    const signature = JSON.stringify(recent);
    if (signature === _lastTimelineSignature) return;
    _lastTimelineSignature = signature;
    timeline.replaceChildren();
    if (!recent.length) {
        const item = document.createElement("div");
        item.className = "timeline-empty";
        item.textContent = "As etapas executadas aparecerão aqui.";
        timeline.appendChild(item);
        return;
    }
    recent.forEach(step => {
        const row = document.createElement("div");
        row.className = "timeline-item" + (step.ok === false ? " failed" : " complete");
        const dot = document.createElement("span");
        dot.className = "timeline-dot";
        dot.setAttribute("aria-hidden", "true");
        const name = document.createElement("span");
        name.className = "timeline-name";
        name.textContent = String(step.ferramenta || step.passo || "Etapa").replace(/[_-]+/g, " ");
        const state = document.createElement("span");
        state.className = "timeline-status";
        state.textContent = step.ok === false ? "Falhou" : "Feita";
        row.append(dot, name, state);
        timeline.appendChild(row);
    });
}

function updatePauseResumeButton(status) {
    const btn = document.getElementById("btn-pause-resume");
    if (!btn) return;
    const paused = status && status.fase === "pausada";
    const stateLabel = document.getElementById("task-state-label");
    if (stateLabel && status && status.state === "running") {
        stateLabel.textContent = window.myraExecucao?.faseLabel
            ? window.myraExecucao.faseLabel(status)
            : (paused ? "Pausada" : "Executando...");
    }
    btn.textContent = paused ? "Continuar" : "Pausar";
    btn.title = paused ? "Continuar tarefa (Ctrl+Shift+P)" : "Pausar no próximo ponto seguro (Ctrl+Shift+P)";
    btn.classList.toggle("is-paused", !!paused);
    const controles = (status && status.controles) || [];
    btn.disabled = !controles.includes(paused ? "continuar" : "pausar");
    btn.hidden = btn.disabled;  // só controles válidos aparecem
}

async function pauseResumeTask() {
    const status = window.__ultimoStatus || {};
    if (!status.task_id) return;
    await controlarAtiva(status.fase === "pausada" ? "continuar" : "pausar");
}
window.pauseResumeTask = pauseResumeTask;

function saveTaskHistory(status, outcome) {
    const objective = String(status.objetivo || window.__ultimoObjetivo || "").trim();
    const result = String(outcome === "done" ? (status.resultado || "") : (status.erro || ""));
    const key = String(status.task_id || (objective + "|" + (status.iniciado_em || "")));
    const rows = safeLocalArray(MYRA_HISTORY_KEY);
    if (rows.some(row => row.key === key && row.outcome === outcome)) return;
    const start = Number(status.iniciado_em) || 0;
    const end = Number(status.terminado_em) || Math.floor(Date.now() / 1000);
    rows.unshift({
        key, objective: objective || "Tarefa sem descrição", outcome, result,
        duration: start > 0 ? Math.max(0, end - start) : 0,
        steps: Array.isArray(status.historico) ? status.historico.length : (Number(status.passo_num) || 0),
        finishedAt: Date.now()
    });
    try { localStorage.setItem(MYRA_HISTORY_KEY, JSON.stringify(rows.slice(0, MYRA_MAX_HISTORY))); }
    catch (err) { console.warn("[HISTORY] Falha ao salvar histórico local", err); }
    renderTaskHistory();
}

async function renderTaskHistory() {
    const panel = document.getElementById("task-history");
    if (!panel) return;
    let rows = [];
    try {
        const response = await myraAuthFetch("http://127.0.0.1:8000/tasks/history?limite=20");
        const data = await response.json();
        rows = (data.tarefas || []).map(t => ({
            objective: t.objetivo, outcome: t.fase, origem: t.origem,
            steps: t.passo_num || 0,
            finishedAt: (t.terminado_em || t.atualizado_em || 0) * 1000,
        }));
    } catch (_) {
        rows = safeLocalArray(MYRA_HISTORY_KEY);
    }
    panel.replaceChildren();
    if (!rows.length) {
        const empty = document.createElement("p");
        empty.className = "local-list-empty";
        empty.textContent = "Nenhuma execução ainda.";
        panel.appendChild(empty);
        return;
    }
    const rotulos = { concluida: "Concluída", falhou: "Falhou",
        cancelada: "Cancelada", pausada: "Pausada", done: "Concluída",
        error: "Erro" };
    rows.slice(0, 10).forEach(row => {
        const item = document.createElement("div");
        item.className = "history-item";
        const main = document.createElement("div");
        main.className = "history-main";
        const title = document.createElement("span");
        title.className = "history-objective";
        title.textContent = row.objective || "Tarefa";
        title.title = row.objective || "";
        const meta = document.createElement("span");
        meta.className = "history-meta";
        meta.textContent = (rotulos[row.outcome] || row.outcome || "") +
            (row.origem ? " · " + row.origem : "") + " · " +
            (row.steps || 0) + " etapas \u00b7 " +
            new Date(row.finishedAt || Date.now()).toLocaleString();
        main.append(title, meta);
        const rerun = document.createElement("button");
        rerun.type = "button";
        rerun.className = "history-rerun";
        rerun.textContent = "Executar";
        rerun.title = "Executar este objetivo novamente";
        rerun.addEventListener("click", () => runMyraObjective(row.objective));
        item.append(main, rerun);
        panel.appendChild(item);
    });
}

window.runMyraObjective = runMyraObjective;
async function runMyraObjective(objective) {
    const goal = String(objective || "").trim();
    if (!goal) return;
    // Várias tarefas podem existir; o backend registra e executa em fila.
    try {
        window.__ultimoObjetivo = goal;
        closeSettings();
        const response = await myraAuthFetch("http://127.0.0.1:8000/task_simple", {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ objetivo: goal, origem: "widget" })
        });
        const data = await response.json();
        if (!response.ok || data.status === "erro") throw new Error(data.result || ("HTTP " + response.status));
    } catch (err) {
        console.error("[RUN OBJECTIVE]", err);
        myraAlert("Não consegui iniciar a tarefa. Verifique se o backend da MYRA está ativo.");
    }
}

window.renderRoutines = renderRoutines;
function renderRoutines() {
    const panel = document.getElementById("routine-list");
    if (!panel) return;
    panel.replaceChildren();
    const routines = safeLocalArray(MYRA_ROUTINES_KEY);
    if (!routines.length) {
        const empty = document.createElement("p");
        empty.className = "local-list-empty";
        empty.textContent = "Salve uma tarefa acima para criar sua primeira rotina.";
        panel.appendChild(empty);
        return;
    }
    routines.forEach((routine, index) => {
        const item = document.createElement("div");
        item.className = "routine-item";
        const name = document.createElement("span");
        name.className = "routine-name";
        name.textContent = routine.name;
        name.title = routine.objective;
        const run = document.createElement("button");
        run.type = "button";
        run.className = "history-rerun";
        run.textContent = "Rodar";
        run.addEventListener("click", () => runMyraObjective(routine.objective));
        const remove = document.createElement("button");
        remove.type = "button";
        remove.className = "routine-remove";
        remove.textContent = "×";
        remove.title = "Remover rotina";
        remove.setAttribute("aria-label", "Remover rotina " + routine.name);
        remove.addEventListener("click", () => {
            const current = safeLocalArray(MYRA_ROUTINES_KEY);
            current.splice(index, 1);
            localStorage.setItem(MYRA_ROUTINES_KEY, JSON.stringify(current));
            renderRoutines();
        });
        item.append(name, run, remove);
        panel.appendChild(item);
    });
}

function setupLocalTaskTools() {
    const historyToggle = document.getElementById("btn-history-toggle");
    const historyPanel = document.getElementById("task-history");
    historyToggle && historyToggle.addEventListener("click", () => {
        const open = historyPanel.hidden;
        historyPanel.hidden = !open;
        historyToggle.textContent = open ? "Ocultar" : "Mostrar";
        historyToggle.setAttribute("aria-expanded", String(open));
        if (open) renderTaskHistory();
    });
    document.getElementById("btn-history-clear")?.addEventListener("click", async () => {
        if (!await myraConfirm("Apagar todo o histórico local de tarefas? Esta ação não pode ser desfeita.")) return;
        localStorage.removeItem(MYRA_HISTORY_KEY);
        renderTaskHistory();
    });
    renderTaskHistory();
    renderRoutines();
}

const appWin = window.__TAURI__.window.getCurrentWindow();
const chromeEl = document.getElementById('chrome');
const btnSettings = document.getElementById('btn-settings');
const btnClose = document.getElementById('btn-close');

btnSettings?.addEventListener('click', (e) => {
    e.stopPropagation();
    chromeEl.classList.toggle('show');
});

document.addEventListener('click', (e) => {
    if (chromeEl && !chromeEl.contains(e.target) && e.target !== btnSettings) {
        chromeEl.classList.remove('show');
    }
});

// Sem X no widget: só o toggle da plataforma oculta/ativa.

const opacityEl = document.getElementById('opacity');
const islandEl = document.getElementById('island');

if (opacityEl && islandEl) {
    const saved = String(Math.max(85, Math.min(100, Number(localStorage.getItem('myra-opacity')) || 100)));
    opacityEl.value = saved;
    islandEl.style.opacity = saved / 100;
    opacityEl.addEventListener('input', () => {
        const val = opacityEl.value;
        islandEl.style.opacity = Math.max(85, Math.min(100, Number(val) || 100)) / 100;
        localStorage.setItem('myra-opacity', val);
    });
}

window.myraVoltarIdle = () => {
    document.getElementById("island")?.classList.remove("settings");
    switchView("idle");
};
window.myraVoltarCompacto = () => {
    document.body.dataset.compact = "on";
    localStorage.setItem("myra-compact", "on");
    window.myraVoltarIdle();
};
window.addEventListener("DOMContentLoaded", () => {
    // Abertura: sempre compacto com mascote (+engrenagem), nunca em
    // configuracoes nem expandido por estado antigo.
    document.body.dataset.compact = "on";
    localStorage.setItem("myra-compact", "on");
    document.getElementById("island")?.classList.remove("settings");
    switchView("idle");
    lastState = "idle";
    setupMascotClick();
    setupAvatarSettings();
    setupWidgetExtras();
    setupLocalTaskTools();
    document.getElementById("btn-minimize")?.addEventListener("click", (e) => {
        e.stopPropagation();
        // Minimizado: só mascote + engrenagem (modo compacto persistido).
        if (window.myraSetCompact) window.myraSetCompact(true);
        else { document.body.dataset.compact = "on";
            localStorage.setItem("myra-compact", "on"); }
        setWindowSize("idle");
    });
    document.getElementById("btn-quick")?.addEventListener("click", (e) => {
        e.stopPropagation();
        document.getElementById("btn-open-settings")?.click();
        if (window.myraShowPanel) window.myraShowPanel("resumo", false);
    });
    setInterval(pollStatus, 5000);
});
// Olhos do Orb seguem o cursor global, mesmo fora do widget:
// o polling nativo (Windows/macOS) alimenta o olhar do mascote.
let cursorPollBusy = false;
async function pollGlobalCursor() {
    if (cursorPollBusy || document.hidden) return;
    cursorPollBusy = true;
    try {
        const point = await invoke("get_cursor_relative_to_window");
        if (point?.ok) {
            document.querySelectorAll(".view.active myra-orb")
                .forEach(orb => orb._trackGlobalCursor?.(point.dx, point.dy));
        }
    } catch (error) { console.debug("[WIDGET CURSOR]", error); }
    finally { cursorPollBusy = false; }
}
setInterval(pollGlobalCursor, 55);

function setupAvatarSettings() {
    // Personalização do mascote com persistência real:
    // - prévia ao vivo é só rascunho em memória (NÃO grava localStorage
    //   nem backend); todos os Orbs (compacto/completo/prévia) refletem
    //   via detail do evento;
    // - Salvar grava localStorage + backend POST /widget/preferences e
    //   aplica na hora; se o backend falhar, mantém o local e avisa;
    // - ao abrir/reiniciar relê o backend (GET) e sincroniza controles;
    // - cancelar/fechar sem salvar reverte a prévia p/ o salvo.
    // (Antes a prévia gravava direto no localStorage e Salvar só mudava
    // o texto de status; o backend nem conhecia o mascote.)
    const key = "myra-mascot-settings-v1";
    const defaults = { shape: "round", colorMode: "identidade",
        color: "#f5f5f4", eyeColor: "", eyeShape: "capsule",
        size: "normal", sounds: true };
    const sanitize = (input) => window.MyraMascot?.sanitizeSettings
        ? window.MyraMascot.sanitizeSettings(input)
        : { ...defaults, ...(input || {}) };
    const ids = { shape: "mascot-shape", colorMode: "mascot-color-mode",
        color: "mascot-color", eyeColor: "mascot-eye-color",
        eyeShape: "mascot-eye-shape", size: "mascot-size" };
    const controls = Object.fromEntries(Object.entries(ids)
        .map(([k, id]) => [k, document.getElementById(id)]));
    const previewSelect = document.getElementById("mascot-preview-state");
    const preview = document.querySelector(".avatar-settings-preview");
    const soundsBtn = document.getElementById("mascot-sounds");
    const saveBtn = document.getElementById("mascot-save");
    const status = (message) => {
        const el = document.getElementById("mascot-save-status");
        if (el) { el.textContent = message; el.hidden = !message; }
    };
    let hadLocal = false;
    const readSaved = () => {
        try {
            const raw = localStorage.getItem(key);
            hadLocal = raw !== null;
            const cfg = JSON.parse(raw || "{}");
            delete cfg.defaultExpression; // expressão segue o estado real
            return sanitize(cfg);
        } catch (_) { return { ...defaults }; }
    };
    let saved = readSaved();
    let draft = { ...saved };
    let saving = false;
    const isDirty = () => JSON.stringify(draft) !== JSON.stringify(saved);
    const applyToOrbs = (cfg, isPreview) => {
        window.dispatchEvent(new CustomEvent("myra-mascot-settings",
            { detail: { settings: { ...cfg }, preview: Boolean(isPreview) } }));
    };
    const syncControls = () => {
        Object.entries(controls).forEach(([k, el]) => {
            if (!el) return;
            // input[type=color] não aceita "" (eyeColor automático).
            el.value = draft[k] || (k === "eyeColor" ? "#0a0a0a" : defaults[k]);
        });
        if (soundsBtn) {
            soundsBtn.textContent = draft.sounds ? "Ativado" : "Desativado";
            soundsBtn.setAttribute("aria-pressed", String(draft.sounds));
        }
    };
    const showPreview = () => {
        applyToOrbs(draft, true);
        if (soundsBtn) {
            soundsBtn.textContent = draft.sounds ? "Ativado" : "Desativado";
            soundsBtn.setAttribute("aria-pressed", String(draft.sounds));
        }
        status(isDirty()
            ? "Prévia ao vivo — toque em Salvar mascote para manter."
            : "");
    };
    const revert = (avisar) => {
        if (!isDirty()) return false;
        draft = { ...saved };
        syncControls();
        applyToOrbs(saved, false);
        if (avisar) status("Alterações descartadas — mascote voltou ao salvo.");
        return true;
    };
    const persistLocal = (cfg) => {
        try { localStorage.setItem(key, JSON.stringify(cfg)); }
        catch (_) { /* WebView sem storage: backend continua valendo */ }
    };
    const postBackend = async (cfg) => {
        const response = await myraAuthFetch(
            "http://127.0.0.1:8000/widget/preferences", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ mascot: cfg }) });
        if (!response.ok) throw new Error("HTTP " + response.status);
        return response.json();
    };
    const save = async () => {
        if (saving) return;
        saving = true;
        // Local primeiro: mesmo se o backend estiver desligado, o que
        // O que foi salvo fica neste aparelho e aplicado em todos os Orbs.
        saved = { ...draft };
        persistLocal(saved);
        applyToOrbs(saved, false);
        if (saveBtn) { saveBtn.disabled = true; saveBtn.textContent = "Salvando…"; }
        status("Salvando mascote…");
        try {
            const data = await postBackend(saved);
            if (data?.mascot) {
                saved = sanitize(data.mascot);
                draft = { ...saved };
                persistLocal(saved);
                syncControls();
                applyToOrbs(saved, false);
            }
            status("Mascote salvo.");
        } catch (error) {
            console.warn("[MASCOT SAVE]", error);
            status("Mascote salvo neste aparelho, mas o backend não " +
                "respondeu — ao reabrir com o backend ligado, salve de novo.");
        } finally {
            saving = false;
            if (saveBtn) { saveBtn.disabled = false; saveBtn.textContent = "Salvar mascote"; }
        }
    };
    const loadFromBackend = async () => {
        // Relê ao abrir/reiniciar: backend é a fonte durável entre
        // WebViews; rascunho não salvo nunca é atropelado.
        try {
            const response = await myraAuthFetch(
                "http://127.0.0.1:8000/widget/preferences");
            if (!response.ok) throw new Error("HTTP " + response.status);
            const data = await response.json();
            if (data?.mascot) {
                if (isDirty()) return;
                saved = sanitize(data.mascot);
                draft = { ...saved };
                persistLocal(saved);
                syncControls();
                applyToOrbs(saved, false);
            } else if (hadLocal) {
                // Migração: escolha antiga só no localStorage sobe p/ o
                // backend uma vez, sem mudar nada na tela.
                postBackend(saved).catch(() => {});
            }
        } catch (error) {
            console.debug("[MASCOT LOAD] backend indisponível, vale o local", error);
        }
    };
    syncControls();
    applyToOrbs(saved, false);
    Object.entries(controls).forEach(([k, el]) => {
        const onEdit = () => { draft[k] = el.value; showPreview(); };
        el?.addEventListener("input", onEdit);
        el?.addEventListener("change", onEdit);
    });
    soundsBtn?.addEventListener("click", () => {
        draft.sounds = !draft.sounds; showPreview();
    });
    previewSelect?.addEventListener("change", () => {
        // Só prévia de expressão nas configurações; nunca é salva.
        if (preview) preview.dataset.state = previewSelect.value;
    });
    saveBtn?.addEventListener("click", () => { void save(); });
    document.getElementById("mascot-cancel")?.addEventListener("click", () => {
        if (!revert(true)) status("Nada para descartar — mascote já está como salvo.");
    });
    document.getElementById("mascot-reset")?.addEventListener("click", () => {
        draft = { ...defaults }; syncControls(); showPreview();
        status("Padrão preto/branco na prévia. Toque em Salvar mascote para manter.");
    });
    // Fechar configurações (voltar/Esc/ocultar) sem salvar reverte a
    // prévia; abrir relê o backend e sincroniza os controles.
    const island = document.getElementById("island");
    if (island) {
        let wasSettings = island.classList.contains("settings");
        new MutationObserver(() => {
            const isSettings = island.classList.contains("settings");
            if (isSettings === wasSettings) return;
            wasSettings = isSettings;
            if (isSettings) { void loadFromBackend(); }
            else revert(false);
        }).observe(island, { attributes: true, attributeFilter: ["class"] });
    }
    window.myraMascotSettings = {
        getSaved: () => ({ ...saved }), getDraft: () => ({ ...draft }),
        isDirty, save, revert: () => revert(true), reload: loadFromBackend,
    };
    void loadFromBackend();
    setupOrbQuickActions();
}

function setupOrbQuickActions() {
    // Duplo clique / clique direito no Orb: ações rápidas reais (mesmos
    // controles da fonte única), sem conflitar com arrastar/aprovar/pausar.
    const menu = document.getElementById("orb-quick-menu");
    if (!menu || menu.dataset.bound) return;
    menu.dataset.bound = "1";
    const fechar = () => { menu.hidden = true; menu.replaceChildren(); };
    document.addEventListener("click", (e) => {
        if (!menu.hidden && !menu.contains(e.target)) fechar();
    });
    window.addEventListener("myra-orb-quick-actions", (event) => {
        if (event.detail?.via === "dblclick") {
            // Arrastar não vira duplo clique: movimento recente suprime.
            if (Date.now() - (window.__myraOrbDraggedAt || 0) < 450) return;
            if (document.getElementById("island")?.classList.contains("settings")) return;
            // Duplo clique no orb alterna compacto <-> expandido.
            const expandir = document.body.dataset.compact === "on";
            if (window.myraSetCompact) window.myraSetCompact(!expandir);
            else { document.body.dataset.compact = expandir ? "off" : "on";
                localStorage.setItem("myra-compact", expandir ? "off" : "on"); }
            setWindowSize(lastState || "idle");
            return;
        }
        const status = window.__ultimoStatus || {};
        const task = (status.tarefas || [])
            .find(t => t.task_id === status.task_id) || status;
        const rotulos = { aprovar: "Aprovar", recusar: "Recusar",
            pausar: "Pausar", continuar: "Continuar", parar: "Parar",
            cancelar: "Cancelar", repetir: "Repetir" };
        menu.replaceChildren();
        (task.controles || []).filter(c => rotulos[c]).forEach((acao) => {
            const btn = document.createElement("button");
            btn.type = "button"; btn.setAttribute("role", "menuitem");
            btn.textContent = rotulos[acao];
            btn.addEventListener("click", async () => {
                fechar();
                if (typeof window.myraControlarTarefa === "function") {
                    await window.myraControlarTarefa(task, acao, null);
                }
            });
            menu.append(btn);
        });
        const rapidasMenu = [
            ["Perguntar à Myra", () => {
                if (window.myraSetCompact) window.myraSetCompact(false);
                setTimeout(() => document.getElementById("quick-ask-input")?.focus(), 60);
            }],
            ["Capturar área da tela", () => window.myraWidgetExtras?.acao("captura")],
            ["Chamada de voz", () => document.getElementById("btn-remira")?.click()],
            ["Música", () => {
                if (window.myraSetCompact) window.myraSetCompact(false);
                setTimeout(() => document.getElementById("music-search-input")?.focus(), 60);
            }],
            ["Configurações do widget", () =>
                document.getElementById("btn-open-settings")?.click()],
        ];
        rapidasMenu.forEach(([rotulo, fn]) => {
            const btn = document.createElement("button");
            btn.type = "button"; btn.setAttribute("role", "menuitem");
            btn.textContent = rotulo;
            btn.addEventListener("click", () => { fechar(); fn(); });
            menu.append(btn);
        });
        const extras = document.createElement("button");
        extras.type = "button"; extras.setAttribute("role", "menuitem");
        extras.textContent = "Extras…";
        extras.addEventListener("click", () => {
            fechar();
            if (window.myraWidgetExtras) window.myraWidgetExtras.abrir();
        });
        menu.append(extras);
        const rapidas = document.createElement("button");
        rapidas.type = "button"; rapidas.setAttribute("role", "menuitem");
        rapidas.textContent = "Funções rápidas";
        rapidas.addEventListener("click", () => {
            fechar();
            document.getElementById("btn-open-settings")?.click();
            if (window.myraShowPanel) window.myraShowPanel("resumo", false);
        });
        menu.append(rapidas);
        // No compacto a janela tem 56x56: menu nasceria fora dela.
        // Expande primeiro, depois mostra preso dentro da janela.
        if (document.body.dataset.compact === "on") {
            if (window.myraSetCompact) window.myraSetCompact(false);
            else document.body.dataset.compact = "off";
            setWindowSize(lastState || "idle");
        }
        menu.hidden = false;
        const mw = menu.offsetWidth || 180, mh = menu.offsetHeight || 160;
        const x = Math.max(8, Math.min(event.detail?.x || 12,
            window.innerWidth - mw - 8));
        const y = Math.max(8, Math.min(event.detail?.y || 52,
            window.innerHeight - mh - 8));
        menu.style.left = x + "px"; menu.style.top = y + "px";
    });
}

// ============================================================
// Acões dos botões do card "done"
// ============================================================

// Copia o texto do resultado pro clipboard
async function copyResult() {
    const resultEl = document.getElementById("result-text");
    if (!resultEl) return;
    const texto = resultEl.textContent || "";
    if (!texto.trim()) return;

    try {
        // Tenta usar a API do Tauri (clipboard plugin) - se nao existir, usa fallback
        if (window.__TAURI__ && window.__TAURI__.clipboardManager) {
            await window.__TAURI__.clipboardManager.writeText(texto);
        } else {
            await navigator.clipboard.writeText(texto);
        }
        // Feedback visual: troca o texto do botao temporariamente
        const botoes = document.querySelectorAll('.qa');
        botoes.forEach(b => {
            if (b.textContent.includes("Copiar")) {
                const orig = b.textContent;
                b.textContent = "✅ Copiado!";
                setTimeout(() => { b.textContent = orig; }, 1500);
            }
        });
    } catch (e) {
        console.error("[COPY] Erro:", e);
        // Fallback best-effort via textarea
        try {
            const ta = document.createElement("textarea");
            ta.value = texto;
            document.body.appendChild(ta);
            ta.select();
            document.execCommand("copy");
            ta.remove();
        } catch (e2) {
            console.error("[COPY] Fallback falhou:", e2);
        }
    }
}

// Repete a última task enviando de novo pro agent
async function copyError() {
    const errorEl = document.getElementById("error-text");
    const text = String(errorEl && errorEl.textContent || "").trim();
    if (!text) return;
    try {
        if (window.__TAURI__?.clipboardManager?.writeText) {
            await window.__TAURI__.clipboardManager.writeText(text);
        } else if (navigator.clipboard?.writeText) {
            await navigator.clipboard.writeText(text);
        } else {
            throw new Error("Clipboard indispon\u00edvel");
        }
        const btn = document.getElementById("btn-copy-error");
        if (btn) {
            const old = btn.textContent;
            btn.textContent = "Copiado";
            setTimeout(() => { btn.textContent = old; }, 700);
        }
    } catch (err) {
        console.warn("[COPY ERROR]", err);
        try {
            const ta = document.createElement("textarea");
            ta.value = text;
            document.body.appendChild(ta);
            ta.select();
            document.execCommand("copy");
            ta.remove();
        } catch (_) {}
    }
}

async function retryFailedTask() {
    const objective = String(window.__ultimoObjetivo || window.__ultimoStatus?.objetivo || "").trim();
    if (!objective) {
        myraAlert("N\u00e3o foi poss\u00edvel recuperar o objetivo original desta tarefa.");
        return;
    }
    await runMyraObjective(objective);
}

async function repeatTask() {
    const resultEl = document.getElementById("result-text");
    if (!resultEl) return;
    const objetivo = window.__ultimoObjetivo || null;
    if (!objetivo) {
        console.warn("[REPEAT] Sem objetivo salvo");
        return;
    }
    try {
        // Volta pra idle e manda o mesmo objetivo pro backend
        await myraAuthFetch("http://127.0.0.1:8000/task_simple", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ objetivo: objetivo, origem: "widget" })
        }).catch(() => {});
    } catch (e) {
        console.error("[REPEAT] Erro:", e);
    }
}

// Salva o objetivo sempre que uma task nova começa
if (!window.__myraOriginalSwitchView) {
    window.__myraOriginalSwitchView = switchView;
    window.switchView = function(state) {
        if (state === "running") {
            // tenta pegar o objetivo do status atual
            if (window.__ultimoStatus && window.__ultimoStatus.objetivo) {
                window.__ultimoObjetivo = window.__ultimoStatus.objetivo;
            }
        }
        return window.__myraOriginalSwitchView(state);
    };
}

// Expõe no window
window.copyResult = copyResult;
window.copyError = copyError;
window.retryFailedTask = retryFailedTask;
window.repeatTask = repeatTask;
window.cancelTask = cancelTask;
window.resetWidget = resetWidget;
window.closeWidget = closeWidget;

// ============================================================
// Handlers dos botoes das Configuracoes
// ============================================================
window.addEventListener("DOMContentLoaded", () => {
    // --- Modo pilula em running ---
    const btnToggleMode = document.getElementById("btn-toggle-running-mode");
    if (btnToggleMode) {
        let runningMode = localStorage.getItem("myra-running-mode") || "full";
        document.body.dataset.runningMode = runningMode;

        const updateToggleBtn = () => {
            btnToggleMode.textContent = runningMode === "pill" ? "\u25B2" : "\u25BC";
            btnToggleMode.title = runningMode === "pill" ? "Expandir" : "Recolher";
        };
        updateToggleBtn();

        btnToggleMode.addEventListener("click", (e) => {
            e.stopPropagation();
            runningMode = runningMode === "pill" ? "full" : "pill";
            document.body.dataset.runningMode = runningMode;
            localStorage.setItem("myra-running-mode", runningMode);
            updateToggleBtn();
            // Redimensiona janela
            setWindowSize(lastState || "running");
        });
    }

    // --- Cancelar pela pilula ---
    const btnCancelPill = document.getElementById("btn-cancel-pill");
    if (btnCancelPill) {
        btnCancelPill.addEventListener("click", (e) => {
            e.stopPropagation();
            cancelTask();
        });
        // So mostra no modo pilula
        const updateCancelVisibility = () => {
            const mode = document.body.dataset.runningMode || "full";
            btnCancelPill.style.display = mode === "pill" ? "" : "none";
        };
        updateCancelVisibility();
        // Observa mudanca de modo
        const observer = new MutationObserver(updateCancelVisibility);
        observer.observe(document.body, { attributes: true, attributeFilter: ["data-running-mode"] });
    }

    // --- Travar posicao (NAO mexe em alwaysOnTop, que fica sempre ligado) ---
    const btnTop = document.getElementById("btn-top");
    if (btnTop) {
        let travado = localStorage.getItem("myra-travado") === "on"; // default: destravado

        const aplicarTrava = (trav) => {
            if (trav) {
                const elementos = document.querySelectorAll("[data-tauri-drag-region]");
                elementos.forEach(el => {
                    if (!el.dataset.myraDragBackup) {
                        el.dataset.myraDragBackup = "1";
                    }
                    el.removeAttribute("data-tauri-drag-region");
                });
            } else {
                const elementos = document.querySelectorAll("[data-myra-drag-backup]");
                elementos.forEach(el => {
                    el.setAttribute("data-tauri-drag-region", "");
                    delete el.dataset.myraDragBackup;
                });
            }
        };

        const updateTopBtn = () => {
            btnTop.classList.toggle("active", travado);
            btnTop.textContent = travado ? "Travado" : "Destravado";
        };

        // Aplica estado salvo no boot (so a trava, alwaysOnTop vem do conf)
        aplicarTrava(travado);
        updateTopBtn();
        console.log("[TRAVA] estado inicial:", travado ? "travado" : "livre");

        btnTop.addEventListener("click", () => {
            travado = !travado;
            aplicarTrava(travado);
            localStorage.setItem("myra-travado", travado ? "on" : "off");
            updateTopBtn();
            console.log("[TRAVA]", travado ? "travado" : "livre");
        });
    }
});
// ============================================================
// Arraste da janela main: fundo move, controles continuam clicaveis
// ============================================================
function initWidgetDrag() {
    const island = document.getElementById("island");
    const getCurrentWindow = window.__TAURI__?.window?.getCurrentWindow;
    if (!island || typeof getCurrentWindow !== "function" || island.dataset.dragBound === "true") return;
    island.dataset.dragBound = "true";
    const currentWindow = getCurrentWindow();
    // Capture no document para nao depender do bubbling de elementos com
    // data-tauri-drag-region nem de handlers internos da mascote.
    document.addEventListener("mousedown", (e) => {
        if (!island.contains(e.target) || e.button !== 0) return;
        // Respeita a opcao "Travar posicao" mesmo com arraste via JS.
        if (localStorage.getItem("myra-travado") === "on") return;
        if (e.target.closest("button, input, textarea, select, label, [contenteditable], .no-drag, .result-text, .tool-name, .state-text, .meta, .quick-actions")) return;
        if (e.target.closest("myra-orb")) {
            // Tocar no Orb reage (boing); arrastar a partir dele só após
            // mover de verdade — clique e arrastar não conflitam.
            const startX = e.clientX, startY = e.clientY;
            const onMove = (move) => {
                if (Math.hypot(move.clientX - startX, move.clientY - startY) > 6) {
                    window.__myraOrbDraggedAt = Date.now();
                    cleanup();
                    currentWindow.startDragging().catch((err) =>
                        console.error("[DRAG] Falha ao mover a janela:", err));
                }
            };
            const cleanup = () => {
                document.removeEventListener("mousemove", onMove, true);
                document.removeEventListener("mouseup", cleanup, true);
            };
            document.addEventListener("mousemove", onMove, true);
            document.addEventListener("mouseup", cleanup, true);
            return;
        }
        e.preventDefault();
        currentWindow.startDragging().catch((err) => console.error("[DRAG] Falha ao mover a janela:", err));
    }, true);
}
// O script pode ser carregado depois de DOMContentLoaded pelo WebView.
// Inicializa nos dois casos, sem registrar listeners duplicados.
if (document.readyState === "loading") {
    window.addEventListener("DOMContentLoaded", initWidgetDrag, { once: true });
} else {
    initWidgetDrag();
}

// Segurança de interação: a janela principal do widget nunca deve ficar
// permanentemente click-through. O cálculo antigo com screenX/devicePixelRatio
// podia marcar a janela inteira como ignorável e bloquear botões e arraste.
window.addEventListener("DOMContentLoaded", async () => {
    try {
        await invoke("set_ignore_cursor_events", { label: "main", ignore: false });
        console.log("[WIDGET] Interação do widget habilitada");
    } catch (err) {
        console.warn("[WIDGET] Não foi possível redefinir click-through:", err);
    }
});
// Atalhos locais: Esc fecha configuracoes; Ctrl+Shift+M compacto; Ctrl+Shift+S som.
document.addEventListener("keydown", (e) => {
    const island = document.getElementById("island");
    if (e.key === "Escape" && island && island.classList.contains("settings")) {
        e.preventDefault();
        document.getElementById("btn-back-settings")?.click();
        return;
    }
    if (!(e.ctrlKey && e.shiftKey && !e.altKey && !e.metaKey)) return;
    const target = e.target;
    if (target && target.closest && target.closest("input, textarea, select, [contenteditable='true']")) return;
    const key = e.key.toLowerCase();
    const button = key === "m" ? document.getElementById("btn-compact")
                  : key === "s" ? document.getElementById("btn-sound")
                  : key === "p" ? document.getElementById("btn-pause-resume")
                  : null;
    if (button && !button.disabled) {
        e.preventDefault();
        button.click();
        return;
    }
    if (key === "h") {
        e.preventDefault();
        if (!document.getElementById("island").classList.contains("settings")) {
            document.getElementById("btn-open-settings")?.click();
        }
        setTimeout(() => {
            const toggle = document.getElementById("btn-history-toggle");
            if (toggle && toggle.getAttribute("aria-expanded") !== "true") toggle.click();
        }, 380);
    }
});

// ============================================================
// Remira — chamada de voz em tempo real (um toque, contínua)
// STT: Web Speech API do WebView; TTS: speechSynthesis pt-BR.
// Backend: POST /remira/turn (autenticado). Sem STT/TTS, mostra
// fallback claro e não remove nenhum fluxo existente.
// ============================================================
const remira = { active:false, state:"off", recognition:null, history:[], speaking:false };
function remiraSetState(state, transcript) {
    remira.state = state;
    const labels = {off:"Desligada",listening:"Ouvindo…",thinking:"Pensando…",speaking:"Falando…",error:"Erro na chamada Hey Myra"};
    // Widget: só ícone de telefone (sem texto visível); estado vai em
    // data-state/classe + aria-label/tooltip. Configurações mantêm o
    // texto Ligar/Encerrar.
    const callBtn = document.getElementById("btn-remira");
    if (callBtn) {
        const aria = {
            off: "Iniciar chamada Hey Myra",
            listening: "Hey Myra ouvindo — toque para encerrar a chamada",
            thinking: "Hey Myra pensando — toque para encerrar a chamada",
            speaking: "Hey Myra falando — toque para interromper",
            error: "Erro na chamada Hey Myra — toque para tentar de novo",
        }[state] || "Chamada Hey Myra";
        callBtn.dataset.state = state;
        callBtn.classList.toggle("is-calling",
            state === "listening" || state === "thinking" || state === "speaking");
        // i18n.js guarda o aria/title "original" e o reaplica a cada
        // mutação do DOM; sem atualizar esse registro, o estado da
        // chamada voltaria sempre p/ "Iniciar chamada Hey Myra".
        if (callBtn.__myraI18nAttrs) {
            callBtn.__myraI18nAttrs["aria-label"] = aria;
            callBtn.__myraI18nAttrs.title = aria;
        }
        callBtn.setAttribute("aria-label", aria);
        callBtn.setAttribute("aria-pressed",
            String(state !== "off" && state !== "error"));
        callBtn.title = aria;
    }
    document.body.dataset.call =
        (state === "listening" || state === "thinking" || state === "speaking")
            ? "on" : "off";
    const settingsBtn = document.getElementById("btn-remira-settings");
    if (settingsBtn) {
        settingsBtn.dataset.state = state;
        settingsBtn.textContent = state === "off" ? "Ligar" : "Encerrar";
    }
    if (state === "listening" || state === "thinking" || state === "speaking") {
        document.querySelectorAll("myra-orb:not(.avatar-settings-preview)")
            .forEach(orb => { orb.dataset.state = state === "speaking" ? "working" : state; });
    } else if (state === "off") {
        updateMascotState(lastState || "idle");
    }
    const stateEl = document.getElementById("remira-state");
    if (stateEl) stateEl.textContent = labels[state] || state;
    if (transcript) {
        const el = document.getElementById("remira-transcript");
        if (el) el.textContent = transcript;
    }
}
// Barge-in por voz: microfone aberto (com cancelamento de eco) durante
// toda a fala da Myra; se o usuário falar por cima, o TTS para na hora e
// a frase dele é transcrita e vira o próximo turno. Eco da própria voz
// dela não interrompe (AEC + VAD adaptativo + filtro de transcrição).
function remiraInterruptSpeech() {
    remira._turnGen = (remira._turnGen || 0) + 1;
    remira._bargeCapturing = true;
    remira._speakAbort?.abort();
    remira._audio?.pause();
    window.speechSynthesis?.cancel();
    try { remira._reader?.cancel(); } catch (_) {}
    remira.speaking = false;
    remiraSetState("listening", "Ouvindo…");
}
async function remiraBargeUtterance(blob, spokenText) {
    let text = "";
    try {
        const response = await myraAuthFetch("http://127.0.0.1:8000/voice/transcribe", {
            method: "POST", headers: {"Content-Type": "audio/wav"}, body: blob});
        const data = await response.json().catch(() => ({}));
        if (response.ok) text = String(data.text || "").trim();
    } catch (_) {}
    remira._bargeCapturing = false;
    if (!remira.active) return;
    if (!text || window.MyraBargeIn?.isEchoTranscript(text, spokenText)) {
        remiraListen();  // era eco/ruído: volta a ouvir sem responder a si mesma
        return;
    }
    void remiraTurn(text);
}
function remiraBargeMonitor() {
    if (!remira._barge && window.MyraBargeIn) {
        remira._barge = new window.MyraBargeIn.Monitor({
            onBargeIn: () => remiraInterruptSpeech(),
            onUtterance: (blob, spoken) => { void remiraBargeUtterance(blob, spoken); },
        });
    }
    return remira._barge || null;
}
async function remiraSpeak(text) {
    // Voz humana local (Kokoro) por frase; speechSynthesis só como reserva.
    remira.speaking = true; remiraSetState("speaking", text);
    const controller = new AbortController(); remira._speakAbort = controller;
    await remiraBargeMonitor()?.arm(text);
    try {
        const response = await myraAuthFetch("http://127.0.0.1:8000/voice/speak", {
            method:"POST", headers:{"Content-Type":"application/json"},
            body:JSON.stringify({text, language:"pt-br", voice:"pm_santa", speed:0.98, estilo:"natural", tom:-1.5}),
            signal:controller.signal});
        if (!response.ok) throw new Error("Kokoro indisponível");
        const url = URL.createObjectURL(await response.blob());
        await new Promise((resolve) => {
            const audio = new Audio(url); remira._audio = audio;
            audio.onended = audio.onerror = () => { URL.revokeObjectURL(url); resolve(); };
            controller.signal.addEventListener("abort", () => { audio.pause(); resolve(); });
            audio.play().catch(resolve);
        });
    } catch (_) {
        if (!controller.signal.aborted && "speechSynthesis" in window) {
            await new Promise((resolve) => {
                const u = new SpeechSynthesisUtterance(text);
                u.lang = "pt-BR"; u.rate = 0.96; u.pitch = 0.82;
                const voices = window.speechSynthesis.getVoices().filter(v => /^pt[-_]BR/i.test(v.lang));
                u.voice = voices.find(v => /natural|neural|francisca|antonio|antônio/i.test(v.name)) || voices[0] || null;
                u.onend = u.onerror = resolve;
                controller.signal.addEventListener("abort", () => resolve());
                window.speechSynthesis.speak(u);
            });
        }
    } finally {
        remira.speaking = false; remira._audio = null;
        if (!remira._bargeCapturing) remira._barge?.disarm();
    }
    return true;
}
async function remiraTurn(text) {
    // Guard anti-duplo-turno: o timer de silêncio e o resultado final do
    // reconhecimento podem disparar o mesmo texto; só um turno por fala.
    const now = Date.now();
    if (remira._lastTurnText === text && now - (remira._lastTurnAt || 0) < 3000) return;
    if (remira.state === "thinking" || remira.speaking) {
        // Fila, nunca descartar: prompt novo (incl. barge-in) espera o
        // turno atual e entra logo a seguir.
        remira._queue = remira._queue || [];
        if (!remira._queue.includes(text)) remira._queue.push(text);
        remiraSetState(remira.state, "Na fila: " + text);
        return;
    }
    remira._lastTurnText = text; remira._lastTurnAt = now;
    // Comando local do timer por voz (criar/pausar/reiniciar/cancelar).
    if (window.myraMusicCommand?.(text)) {
        remiraSetState("speaking", "Tocando no widget.");
        await remiraSpeak("Tocando no widget.");
        if (remira.active && !remira._bargeCapturing) remiraListen();
        return;
    }
    if (window.myraTimer?.command?.(text)) {
        remiraSetState("speaking", "Pronto.");
        await remiraSpeak("Pronto.");
        if (remira.active && !remira._bargeCapturing) remiraListen();
        return;
    }
    const turnGen = remira._turnGen || 0;
    remiraSetState("thinking", "Você: " + text);
    const priorHistory = remira.history.slice(-12);
    remira.history.push({role:"user",content:text});
    try {
        // Streaming: tokens chegam e a Myra fala por frases completas,
        // sem esperar a resposta inteira (fluxo de chamada).
        const response = await myraAuthFetch("http://127.0.0.1:8000/remira/stream", {
            method:"POST", headers:{"Content-Type":"application/json"},
            body: JSON.stringify({text, history: priorHistory})
        });
        if (!response.ok || !response.body) throw new Error("HTTP " + response.status);
        const reader = response.body.getReader(); remira._reader = reader;
        const decoder = new TextDecoder();
        let buffer = "", reply = "", pendingSpeech = "";
        const speakQueue = [];
        let speakingPromise = Promise.resolve(true);
        const enqueueSentences = (flush) => {
            const parts = pendingSpeech.split(/(?<=[.!?…])\s+/);
            pendingSpeech = flush ? "" : parts.pop();
            for (const sentence of parts) if (sentence.trim()) speakQueue.push(sentence.trim());
            if (flush && pendingSpeech.trim()) speakQueue.push(pendingSpeech.trim());
            speakingPromise = speakingPromise.then(async () => {
                while (speakQueue.length && remira.active && (remira._turnGen || 0) === turnGen) await remiraSpeak(speakQueue.shift());
                return true;
            });
        };
        while (true) {
            const {value, done} = await reader.read();
            if (done) break;
            buffer += decoder.decode(value, {stream:true});
            const events = buffer.split("\n\n"); buffer = events.pop() || "";
            for (const eventText of events) {
                const line = eventText.split("\n").find(l => l.startsWith("data:"));
                if (!line) continue;
                const dataText = line.slice(5).trim();
                if (dataText === "[DONE]") continue;
                const data = JSON.parse(dataText);
                if (data.error) throw new Error(data.error);
                if (data.token) { reply += data.token; pendingSpeech += data.token; remiraSetState("thinking", reply); enqueueSentences(false); }
            }
        }
        enqueueSentences(true);
        remira.history.push({role:"assistant",content:reply});
        await speakingPromise;
        if (!reply.trim()) throw new Error("O modelo não retornou resposta.");
    } catch (err) {
        remiraSetState("error", String(err.message || err));
    }
    const queued = (remira._queue || []).shift();
    if (queued && remira.active) { void remiraTurn(queued); return; }
    if (remira.active && !remira._bargeCapturing) remiraListen();
}
function remiraListen() {
    if (!remira.active || remira.speaking) return;
    const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!Recognition) {
        remira.active = false;
        remiraSetState("error", "Reconhecimento de voz indisponível neste WebView. Verifique a permissão do microfone no Windows ou use o chat por texto.");
        return;
    }
    const recognition = new Recognition();
    remira.recognition = recognition;
    recognition.lang = "pt-BR";
    recognition.interimResults = true;
    recognition.continuous = false;
    remiraSetState("listening");
    clearTimeout(remira._idleTimer);
    remira._idleTimer = setTimeout(() => {
        if (remira.active && remira.state === "listening") {
            remira.active = false;
            try { recognition.stop(); } catch (_) {}
            remiraSetState("off", "Chamada pausada por silêncio. Toque no telefone para falar de novo.");
        }
    }, 30000);
    recognition.onresult = (event) => {
        let finalText = "", interim = "";
        for (const result of event.results) {
            if (result.isFinal) finalText += result[0].transcript;
            else interim += result[0].transcript;
        }
        clearTimeout(remira._idleTimer);
        if (interim) {
            // Transcrição parcial em tempo real + detecção de silêncio:
            // 0,7s sem fala nova envia automaticamente, sem apertar botão.
            remiraSetState("listening", interim);
            clearTimeout(remira._silenceTimer);
            const snapshot = interim.trim();
            remira._silenceTimer = setTimeout(() => {
                if (remira.active && remira.state === "listening" && snapshot) {
                    try { recognition.stop(); } catch (_) {}
                    void remiraTurn(snapshot);
                }
            }, 700);
        }
        if (finalText.trim()) { clearTimeout(remira._silenceTimer); recognition.stop(); void remiraTurn(finalText.trim()); }
    };
    recognition.onerror = (event) => {
        if (!remira.active) return;
        if (event.error === "not-allowed" || event.error === "service-not-allowed") {
            remira.active = false;
            remiraSetState("error", "Microfone bloqueado. Permita o microfone para a Myra nas configurações de privacidade do Windows e toque em Remira de novo.");
        } else if (event.error !== "aborted") {
            remiraSetState("error", "Não consegui ouvir (" + event.error + "). Tentando de novo…");
            setTimeout(remiraListen, 800);
        }
    };
    recognition.onend = () => {
        if (remira.active && remira.state === "listening") setTimeout(remiraListen, 250);
    };
    try { recognition.start(); } catch (_) { setTimeout(remiraListen, 800); }
}
async function toggleRemira() {
    // Barge-in: durante a fala, um toque interrompe e volta a ouvir.
    if (remira.active && remira.speaking) {
        remiraInterruptSpeech();
        remira._bargeCapturing = false;
        remira._barge?.disarm();
        remiraListen();
        return;
    }
    if (remira.active) {
        remira.active = false;
        clearTimeout(remira._idleTimer); clearTimeout(remira._silenceTimer);
        try { remira.recognition?.stop(); } catch (_) {}
        remira._speakAbort?.abort(); remira._audio?.pause(); window.speechSynthesis?.cancel();
        remira._barge?.dispose(); remira._barge = null; remira._bargeCapturing = false;
        remira.speaking = false;
        remiraSetState("off", "Chamada encerrada.");
        return;
    }
    remira.active = true;
    remira.history = [];
    remiraSetState("listening", "Ouvindo… fale agora.");
    // Um toque: pede microfone (permissão do sistema) e já entra na chamada.
    try {
        if (navigator.mediaDevices?.getUserMedia) {
            const stream = await navigator.mediaDevices.getUserMedia(
                window.MyraBargeIn?.MIC_CONSTRAINTS || {audio:true});
            stream.getTracks().forEach(track => track.stop());
            await remiraBargeMonitor()?.arm("");  // abre mic+AEC antes da saudação
            remira._barge?.disarm();
        }
    } catch (_) {
        remira.active = false;
        remiraSetState("error", "Microfone não autorizado. Permita o microfone para a Myra no sistema e toque no telefone de novo.");
        return;
    }
    await remiraSpeak(window.MyraI18n ? window.MyraI18n.greeting() : "Oi. Estou ouvindo.");
    if (remira.active && !remira._bargeCapturing) remiraListen();
}
window.toggleRemira = toggleRemira;
window.addEventListener("DOMContentLoaded", () => {
    document.getElementById("btn-remira")?.addEventListener("click", (e) => { e.stopPropagation(); void toggleRemira(); });
    document.getElementById("btn-remira-settings")?.addEventListener("click", () => void toggleRemira());
});

// Resumo do dia: abre Configurações > Funções > Resumo (o botão saiu da
// pílula idle, onde ficava cortado; a função continua a um toque da engrenagem).
function showDailySummary() {
    const island = document.getElementById("island");
    if (island && !island.classList.contains("settings")) {
        document.getElementById("btn-open-settings")?.click();
    }
    if (window.myraShowPanel) window.myraShowPanel("resumo", false);
    document.getElementById("btn-panel-resumo")?.click();
}
window.showDailySummary = showDailySummary;
