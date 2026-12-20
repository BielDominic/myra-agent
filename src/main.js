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
let lastChaveEstado = null;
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
    idle: [540, 210], "idle-history": [540, 500], compact: [264, 64], "compact-timer": [340, 64], "compact-no-clock": [264, 64], "compact-hover": [264, 106], "compact-timer-hover": [340, 106], "compact-playing": [356, 58], "compact-playing-more": [356, 98], "compact-playing-balloon": [356, 100], "running-music": [540, 470], "compact-balloon": [356, 178],
    pill: [252, 44], running: [540, 340], settings: [SETTINGS_W, SETTINGS_H],
    done: [340, 232], error: [340, 232],
    // Player expandido (busca/resultados): ilha opaca cresce, compacto não.
    music: [540, 760],
};
let __ultimoResizePedido = "";
let __ultimoResizeAplicado = { chave: "", inner: "", t: 0 };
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
            // Modo clipe: resultados estão escondidos; contá-los
            // inflava a altura e deixava um vão vazio enorme entre
            // o vídeo e os controlos (foto do utilizador). Mede só o
            // vídeo 16:9 + barra de controlos.
            if (document.body.dataset.musicClip === "on") {
                let resto = 0;
                for (const filho of parte.children) {
                    const fcs = getComputedStyle(filho);
                    if (fcs.display === "none" || filho.hidden) continue;
                    if (filho.classList.contains("music-extra")) {
                        const clip = filho.querySelector(".music-clip-wrap");
                        if (clip && !clip.hidden) {
                            const larg = clip.getBoundingClientRect().width
                                || parte.getBoundingClientRect().width || 480;
                            resto += Math.ceil(larg * 9 / 16) + 6;
                        }
                    } else {
                        resto += Math.max(filho.getBoundingClientRect().height,
                            filho.scrollHeight || 0) + 6;
                    }
                }
                if (resto) h = resto;
            } else if (n) {
                const listaH = Math.min(320, Math.max(
                    lista.scrollHeight || 0, n * 56));
                let resto = 0;
                for (const filho of parte.children) {
                    const fcs = getComputedStyle(filho);
                    if (fcs.display === "none" || filho.hidden) continue;
                    if (filho.classList.contains("music-extra")) {
                        // extra = Abrir YouTube + resultados + link
                        // opcional (+clipe): medir TODOS os filhos,
                        // nao so a lista — ignorar o botao/link
                        // espremia e sobrepunha (foto busca expandida).
                        let extra = 0;
                        for (const neto of filho.children) {
                            const ncs = getComputedStyle(neto);
                            if (ncs.display === "none" || neto.hidden) continue;
                            if (neto.id === "music-results") extra += listaH;
                            else if (neto.classList.contains("music-clip-wrap"))
                                extra += Math.min(220, neto.scrollHeight || 0);
                            else extra += Math.max(
                                neto.getBoundingClientRect().height,
                                neto.scrollHeight || 0);
                            extra += 8; // gap do extra
                        }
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
    // Teto 760 tambem com musica aberta: estrutura completa
    // (Hoje/chips/prompt/pedidos recentes) + busca + resultados sem
    // espremer; acima disso os resultados rolam DENTRO da ilha.
    const teto = 760;
    total = Math.min(teto, total);
    const island = document.getElementById("island");
    if (island && island.style.getPropertyValue("--idle-h") !== total + "px")
        island.style.setProperty("--idle-h", total + "px");
    return total;
}
// Largura do compacto medida nos elementos VISIVEIS reais do
// cabecalho completo (mascote + MYRA/estado + relogio/timer +
// telefone + minimizar + engrenagem, + botoes do timer/mostrar
// player quando visiveis): a pilula cresce com o estado real
// ("Precisa de voce", timer) e nada fica cortado nem sobreposto,
// em DPI algum. Antes media so mascote/relogio/estado/engrenagem
// porque MYRA/telefone/minimizar estavam escondidos no compacto.
function larguraCompacto() {
    const visivel = (el) => {
        if (!el || el.hidden) return 0;
        const cs = getComputedStyle(el);
        if (cs.display === "none" || cs.visibility === "hidden") return 0;
        // offsetWidth (layout), nunca o rect: transform de hover
        // (rotação/escala) inflava o rect e a pilula crescia/deslocava.
        return Math.ceil(Math.max(el.offsetWidth || 0,
            el.scrollWidth || 0));
    };
    // Estrutura aprovada do compacto: mascote -> horario no centro
    // -> estado -> engrenagem. MYRA/telefone/minimizar/X sao do
    // completo e nao entram na largura da pilula (timer, mostrar
    // player e telefone em chamada sao excecoes temporarias).
    const mascote = Math.max(40, visivel(document.getElementById("mascot")));
    const relogio = visivel(document.getElementById("widget-clock"));
    const estadoW = visivel(document.getElementById("widget-state"));
    const direita = [
        // ponto de atividade (::before) pode nao entrar no scrollWidth
        estadoW > 0 && document.body.dataset.activity
            && document.body.dataset.activity !== "off"
            ? estadoW + 12 : estadoW,
        visivel(document.querySelector(".widget-timer-btns")),
        visivel(document.getElementById("music-show-player")),
        document.body.dataset.call === "on"
            ? visivel(document.getElementById("btn-remira")) : 0,
        Math.max(30, visivel(document.getElementById("btn-open-settings"))),
    ].filter(w => w > 0);
    // O relogio e ABSOLUTO no centro da pilula (widget-design.css):
    // somar as larguras em linha nao basta — estado longo
    // ("Dormindo", "Precisa de voce") invadia o relogio centrado
    // (foto 15:59Dormindo). A largura tem de caber, dos DOIS lados
    // do centro: metade do relogio + respiro 14 + bloco maior
    // (mascote a esquerda, estado+engrenagem a direita).
    const blocoEsquerda = 16 + mascote;
    const blocoDireita = 12 + direita.reduce((a, w) => a + w, 0)
        + 6 * Math.max(0, direita.length - 1);
    const total = relogio > 0
        ? Math.max(264, Math.min(380,
            2 * (Math.max(blocoEsquerda, blocoDireita)
                + Math.ceil(relogio / 2) + 14)))
        : Math.max(196, Math.min(380,
            blocoEsquerda + 14 + blocoDireita));
    if (document.documentElement.style.getPropertyValue("--compact-w")
            !== total + "px")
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
        ? [540, alturaResposta()]
        : (size === "running" || size === "running-music")
            ? [540, alturaRunning()]
        : (size === "idle" || size === "idle-history" || size === "music")
            ? [540, alturaIdle()] : WIDGET_WINDOW_SIZES[size];
    if (alvo && size.startsWith("compact") && !size.startsWith("compact-playing"))
        alvo = [larguraCompacto(), alvo[1]];
    if (!alvo) return;
    // Altura medida quantizada a 4px (para cima, nunca corta):
    // medições oscilavam 1-3px entre frames com música+tarefa e
    // cada oscilação era um resize nativo = janela a piscar.
    if (["idle","idle-history","music","running","running-music",
         "done","error"].includes(size))
        alvo = [alvo[0], Math.ceil(alvo[1] / 4) * 4];
    // Histerese de 1px: medições com ceil oscilavam 1px entre
    // frames (DPI fracionário) e cada oscilação era um set_size
    // nativo = janela a tremer. Dentro de 1px, tamanho estável.
    if (Math.abs(window.innerWidth - alvo[0]) <= 1
            && Math.abs(window.innerHeight - alvo[1]) <= 1) return;
    const chaveResize = size + ":" + alvo.join("x");
    if (__ultimoResizePedido === chaveResize) {
        // Pedido igual ja em curso: nao mostrar a vista nova antes
        // de a janela confirmar o tamanho final.
        await aguardarTamanhoJanela(alvo);
        return;
    }
    // Se a janela nativa nunca ficar exatamente no alvo (DPI,
    // clamp ao monitor), não repetir o mesmo set_size em loop:
    // mesmo pedido + mesmo innerWidth em 3s = no-op. Sem isto,
    // ResizeObserver/MutationObserver re-disparavam cadeias de
    // autocorreção para sempre (janela a tremer).
    const innerAgora = window.innerWidth + "x" + window.innerHeight;
    if (__ultimoResizeAplicado.chave === chaveResize
            && __ultimoResizeAplicado.inner === innerAgora
            && Date.now() - __ultimoResizeAplicado.t < 3000) return;
    __ultimoResizePedido = chaveResize;
    __ultimoResizeAplicado = { chave: chaveResize, inner: innerAgora,
        t: Date.now() };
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
            if ((Math.abs(window.innerWidth - alvo[0]) > 1
                    || Math.abs(window.innerHeight - alvo[1]) > 1)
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
        linhas += Math.max(1, Math.ceil(paragrafo.length / 58));
    const sugestoes = document.getElementById("widget-reply-suggestions");
    const extraSugestoes = sugestoes && !sugestoes.hidden ? Math.max(76, Math.min(190, sugestoes.scrollHeight || 76)) : 0;
    let total = 238 + linhas * 22 + extraSugestoes;
    // Altura intrínseca quando a vista já está ativa: scrollHeight
    // dá a altura real mesmo se o flex esmagou o texto; nunca
    // encolher abaixo da estimativa pelo texto (anti-corte).
    const view = document.querySelector(".view-done.active, .view-error.active");
    if (view && el) {
        const intrinseca = 190 + Math.min(360,
            Math.max(el.scrollHeight || 0,
                     el.getBoundingClientRect().height || 0));
        total = Math.max(total, intrinseca);
    }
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
        return "compact"; // pilula aprovada: mascote, relogio, estado, engrenagem
    }
    if (document.body.dataset.musicOpen === "on") return "music";
    return document.body.dataset.history === "on" ? "idle-history" : "idle";
}
// Coalesce pedidos: MutationObserver + ResizeObserver + eventos
// disparam em rajada no mesmo frame; medir/pedir uma vez por frame
// chega e evita layout forçado repetido (alturaIdle/larguraCompacto
// lêem rects de todos os filhos).
let __syncAgendado = false;
function sincronizarJanelaComIlha() {
    if (__syncAgendado) return;
    __syncAgendado = true;
    requestAnimationFrame(() => {
        __syncAgendado = false;
        pedirResizeJanela(tamanhoJanelaAtual());
    });
}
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
    // Player PERSISTENTE: nunca mover #music-miniplayer no DOM.
    // Mover um <iframe> (append/after/insertBefore) recarrega-o —
    // era a causa de "qualquer mensagem/interação reseta a
    // música": enviar mensagem mudava idle->running e o player
    // saltava de view, reiniciando a faixa; a resposta fazia o
    // caminho inverso e reiniciava outra vez. O nó fica sempre
    // na view-idle; durante running/done/error o CSS mostra só
    // a barra do player como sobreposição, sem tocar no nó.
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
    // OK/Entendido só volta ao compacto (cabecalho completo); nunca
    // fecha/oculta o widget — isso é só o toggle da plataforma.
    await closeWidget();
    document.body.dataset.compact = "on";
    localStorage.setItem("myra-compact", "on");
    switchView("idle");
}

async function cancelTask() {
    // X da pílula é intenção explícita: cancela direto no backend.
    // A confirmação modal não cabe numa pílula de 44px — ficava
    // invisível e o X parecia não fazer nada ("preso a Pensando").
    const status = window.__ultimoStatus || {};
    if (!status.task_id || typeof window.myraControlarTarefa !== "function") return;
    const task = (status.tarefas || []).find(t => t.task_id === status.task_id) || status;
    await window.myraControlarTarefa(task, "cancelar", null,
        { semConfirmacao: true });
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


// ---------- resposta em streaming (incremental, sem re-render total)
// A resposta chega token a token (resposta_parcial via SSE). Renderizar
// tudo a cada token travava a interface; aqui os blocos markdown já
// fechados ficam intactos no DOM e só o último bloco (o que está a
// crescer) é re-renderizado, uma vez por frame (rAF coalesce rajadas).
let __respostaPendente = null;
let __respostaFrame = 0;
const __respostaEstado = new WeakMap();

function __escHtml(t) {
    return String(t).replace(/[&<>"']/g, (c) => ({
        "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
    }[c]));
}
function __mdInline(t) {
    return __escHtml(t)
        .replace(/`([^`]+)`/g, "<code>$1</code>")
        .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
        .replace(/(^|[^*])\*([^*\n]+)\*/g, "$1<em>$2</em>");
}
function __mdBloco(bloco) {
    const linhas = bloco.split("\n");
    if (linhas[0].startsWith("```")) {
        const codigo = linhas.slice(1).join("\n").replace(/```\s*$/, "");
        return "<pre><code>" + __escHtml(codigo) + "</code></pre>";
    }
    if (linhas.every((l) => /^\s*[-*]\s+/.test(l) || !l.trim())) {
        return "<ul>" + linhas.filter((l) => l.trim())
            .map((l) => "<li>" + __mdInline(l.replace(/^\s*[-*]\s+/, "")) + "</li>")
            .join("") + "</ul>";
    }
    const titulo = bloco.match(/^(#{1,3})\s+(.*)$/);
    if (titulo && linhas.length === 1)
        return "<strong>" + __mdInline(titulo[2]) + "</strong>";
    return "<p>" + linhas.map(__mdInline).join("<br>") + "</p>";
}
function renderRespostaTexto(el, texto, taskId) {
    if (!el) return;
    let estado = __respostaEstado.get(el);
    if (!estado || estado.taskId !== taskId) {
        estado = { taskId, blocos: [], assinatura: "" };
        __respostaEstado.set(el, estado);
        el.replaceChildren();
    }
    const assinatura = taskId + "|" + String(texto || "");
    if (estado.assinatura === assinatura && el.children.length) return;
    estado.assinatura = assinatura;
    const blocos = String(texto || "").split(/\n{2,}/)
        .filter((b, i, arr) => !i || b.trim() !== arr[i - 1].trim());
    // Remove blocos a mais (texto encolheu: erro/recomeço honesto).
    while (el.children.length > blocos.length) {
        el.lastElementChild.remove();
        estado.blocos.pop();
    }
    blocos.forEach((bloco, i) => {
        if (estado.blocos[i] === bloco) return; // já renderizado
        estado.blocos[i] = bloco;
        let node = el.children[i];
        if (!node) {
            node = document.createElement("div");
            node.className = "resposta-bloco";
            el.appendChild(node);
        }
        node.innerHTML = __mdBloco(bloco);
    });
    // Scroll acompanha sem saltos: só se o utilizador já estava no fim.
    const pertoDoFim = el.scrollHeight - el.scrollTop - el.clientHeight < 60;
    if (pertoDoFim) el.scrollTop = el.scrollHeight;
}
function agendarResposta(el, texto, taskId) {
    __respostaPendente = { el, texto, taskId };
    if (__respostaFrame) return;
    __respostaFrame = requestAnimationFrame(() => {
        __respostaFrame = 0;
        const pendente = __respostaPendente;
        __respostaPendente = null;
        if (pendente) {
            renderRespostaTexto(pendente.el, pendente.texto, pendente.taskId);
            sincronizarJanelaComIlha();
        }
    });
}

// Selo terminal ("Concluído"/"Erro") na pílula compacta expira
// sozinho: sem ação pendente do utilizador, após alguns segundos o
// widget volta ao estado normal (relógio/Pronta ou player). Não
// apaga a resposta nem toca na música — só o selo/estado do mascote.
// Ação pendente (aprovação/resposta) nunca expira.
const ESTADO_TERMINAL_MS = 6000;
let __estadoTerminalChave = "";
let __estadoTerminalExpiraEm = 0;
let __estadoTerminalTimer = null;
function estadoTerminalExpirado(task, fase) {
    const pendente = fase === "aguardando_aprovacao"
        || fase === "aguardando_resposta";
    const terminal = (fase === "concluida" || fase === "falhou")
        && !pendente && !task.dispensada;
    if (!terminal) {
        __estadoTerminalChave = "";
        __estadoTerminalExpiraEm = 0;
        if (__estadoTerminalTimer) {
            clearTimeout(__estadoTerminalTimer);
            __estadoTerminalTimer = null;
        }
        return false;
    }
    const chave = [task.task_id || "", fase,
        task.terminado_em || ""].join(":");
    if (chave !== __estadoTerminalChave) {
        __estadoTerminalChave = chave;
        __estadoTerminalExpiraEm = Date.now() + ESTADO_TERMINAL_MS;
        if (__estadoTerminalTimer) clearTimeout(__estadoTerminalTimer);
        __estadoTerminalTimer = setTimeout(() => {
            __estadoTerminalTimer = null;
            if (__estadoTerminalChave !== chave) return;
            // Só o selo expira: resposta, vista e música intactos.
            // O brilho/cor de estado atrás do mascote apaga junto.
            updateMascotState("idle", null);
            if (window.myraActivityReflect) window.myraActivityReflect(null);
            const notice = document.getElementById("mascot-notice");
            if (notice && notice.dataset.kind !== "pendente") {
                notice.hidden = true;
            }
        }, ESTADO_TERMINAL_MS);
    }
    return Date.now() >= __estadoTerminalExpiraEm;
}

function renderExecucao(snapshot, destaque) {
    const task = destaque || snapshot;
    const fase = task.fase || null;
    const conversa = Boolean(task.conversa);
    document.body.dataset.conversa = conversa ? "on" : "off";
    const parcial = String(task.resposta_parcial || "");
    const aResponder = !!parcial && fase !== "concluida" && fase !== "falhou";
    const state = !task.task_id || task.dispensada ? "idle"
        : fase === "concluida" ? "done"
        : fase === "falhou" ? "error"
        : fase === "cancelada" ? "idle"
        : aResponder ? "done"  // resposta a crescer no cartão, token a token
        : conversa ? "idle"  // conversa: mascote pensando, sem janela de passos
        : "running";
    // Fonte única por superfície ativa (regra combinada): pediu
    // na interface, a resposta vive na interface e o widget mostra só
    // o estado no mascote/pílula; pediu no widget (ou por voz), a
    // resposta vive no widget. Aprovação/pergunta é a exceção: o
    // cartão sincroniza nos dois lados e some dos dois ao responder.
    const origemTarefa = String(task.origem || "sistema");
    const respostaAqui = origemTarefa === "widget" || origemTarefa === "voz";
    const pendenteAqui = fase === "aguardando_aprovacao"
        || fase === "aguardando_resposta";
    // Pedido da interface NUNCA expande o widget (nem em tarefa):
    // so o estado no mascote/pilula. Aprovacao/pergunta e a excecao.
    const viewState = pendenteAqui ? "running"
        : respostaAqui ? state : "idle";
    if (!respostaAqui) {
        // Limpa qualquer resposta antiga (ex.: pedido anterior pelo
        // widget) para nao reaparecer ao lado da interface aberta.
        ["result-text", "error-text"].forEach((id) => {
            const el = document.getElementById(id);
            if (el && el.childNodes.length) el.replaceChildren();
        });
        const sugAntigas = document.getElementById("widget-reply-suggestions");
        if (sugAntigas && sugAntigas.childNodes.length) {
            sugAntigas.replaceChildren();
            delete sugAntigas.dataset.sig;
        }
    }
    const ilha = document.getElementById("island");
    const vistaRespostaAberta = !respostaAqui && !pendenteAqui && !!ilha
        && (ilha.classList.contains("done") || ilha.classList.contains("error")
            || document.querySelector(".view-done.active, .view-error.active"));
    document.body.dataset.respostaAqui = respostaAqui ? "on" : "off";
    renderTaskProgress(snapshot);
    updatePauseResumeButton(snapshot);
    const seloExpirado = estadoTerminalExpirado(task, fase);
    updateMascotState(seloExpirado ? "idle" : state,
        seloExpirado ? null : fase);
    const notice = document.getElementById("mascot-notice");
    if (notice) {
        const kind = fase === "aguardando_aprovacao" || fase === "aguardando_resposta"
            ? "pendente" : seloExpirado ? null
            : fase === "concluida" ? "concluida"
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
    // Selo expirado: sem reflexo de atividade (brilho apagado),
    // mesmo que o backend continue a reportar a tarefa terminal.
    const actKind = seloExpirado
        ? (window.myraActivityReflect && window.myraActivityReflect(null), null)
        : window.myraActivityReflect ? window.myraActivityReflect(task) : null;
    if (tool) {
        const act = actKind && window.myraActivity?.labels?.[actKind];
        tool.textContent = act ? act.icon + " " + act.label +
            (task.ferramenta ? " · " + task.ferramenta : "")
            : task.ferramenta || task.passo_atual || "—";
        tool.style.color = act ? act.cor : "";
        if (tool.parentElement) tool.parentElement.hidden =
            (!act && !(task.ferramenta || task.passo_atual))
            || actKind === "pensando" || actKind === "trabalhando";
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
    // Tempo a pensar avança ao segundo, mesmo sem snapshots novos:
    // antes a pílula ficava presa em "2s · Pensando" até ao fim.
    window.__pensandoDesde = (task.task_id && task.iniciado_em
        && !["concluida", "falhou", "cancelada"].includes(fase))
        ? task.iniciado_em : null;
    if (window.__pensandoDesde && !window.__pensandoTicker) {
        window.__pensandoTicker = setInterval(() => {
            const desde = window.__pensandoDesde;
            if (!desde) {
                clearInterval(window.__pensandoTicker);
                window.__pensandoTicker = null;
                return;
            }
            const seg = Math.max(0, Math.floor(Date.now() / 1000 - desde));
            const pt = document.getElementById("pill-timer");
            if (pt) pt.textContent = seg + "s";
            const mt = document.getElementById("meta-tempo");
            if (mt) mt.textContent = "\u23F1 " + seg + "s";
        }, 1000);
    }
    // Resposta (parcial ou final) renderiza a cada snapshot, mesmo
    // sem mudança de estado — era o "travado": só pintava na transição.
    if (state === "done" && respostaAqui) {
        const result = document.getElementById("result-text");
        const texto = fase === "concluida"
            ? (task.resultado || "(sem resultado)") : parcial;
        if (result && texto) agendarResposta(result, texto, task.task_id || "");
        __respostaFase = fase || "";
        aplicarIdiomaResposta();
        const okBtn = document.querySelector(".view-done .btn-ok");
        if (okBtn) okBtn.hidden = fase !== "concluida";
        const acoes = document.querySelector(".view-done .quick-actions");
        if (acoes) acoes.hidden = fase !== "concluida";
    }
    if (state === "error" && respostaAqui) {
        const err = document.getElementById("error-text");
        const textoErro = parcial
            ? parcial + "\n\n⚠ " + (task.erro || "Algo falhou.")
            : (task.erro || "(sem mensagem)");
        if (err) agendarResposta(err, textoErro, (task.task_id || "") + ":erro");
    }
    // Streaming -> concluida mantem state "done": a finalizacao
    // (sugestoes/historico/balao) corre na transicao de FASE.
    const chaveEstado = viewState + ":" + state + ":" + (fase || "") + ":" + origemTarefa;
    if (chaveEstado !== lastChaveEstado) {
        const mudouView = viewState !== lastState;
        lastChaveEstado = chaveEstado;
        lastState = viewState;
        if (state === "done" && fase === "concluida" && respostaAqui) {
            const sug = document.getElementById("widget-reply-suggestions");
            if (sug && window.MyraReplySuggestions) {
                window.MyraReplySuggestions.render(sug, task.resultado || "", {
                    lang: idiomaResposta(),
                    onSend: (v) => { recordRequest(v); void runMyraObjective(v); },
                    onEdit: (v) => { switchView("idle"); const i = document.getElementById("quick-ask-input"); if (i) { i.value = v; i.focus(); } },
                });
                sincronizarJanelaComIlha();
            }
            saveTaskHistory(snapshot, "done");
            if (window.myraOnDone) window.myraOnDone();
            // Um só fluxo de resposta: nada de cartão "Concluído: …"
            // sobreposto à pílula com Ver sugestões/Fechar. A resposta
            // legível e as sugestões em pílulas vivem no cartão done.
            if (window.myraCompactBalloonHide) window.myraCompactBalloonHide();
        }
        if (state === "error" && respostaAqui) {
            saveTaskHistory(snapshot, "error");
            if (window.myraOnError) window.myraOnError();
        }
        // Concluído/erro abre direto o cartão da resposta, mesmo em
        // compacto: sem duplicar em balão sobreposto nem exigir
        // "Ver sugestões/Fechar" para continuar a conversa.
        if (!mudouView && !(aResponder && respostaAqui)
                && viewState !== "done" && viewState !== "error") {
            /* mesma view: sem resize */
        } else switchView(viewState);
    } else if (vistaRespostaAberta) {
        // Cartao de resposta aberto mas a tarefa em destaque e da
        // interface: fecha ja, mesmo sem mudanca de chave de estado
        // (era a foto: resposta no widget com a interface aberta).
        const chaveForcar = (task.task_id || "") + ":" + (fase || "")
            + ":" + viewState;
        if (window.__forcarVistaChave !== chaveForcar) {
            window.__forcarVistaChave = chaveForcar;
            switchView(viewState);
        }
    }
}


function idiomaResposta() {
    return (window.MyraI18n?.current?.()
        || localStorage.getItem("myra-lang") || "pt-BR").startsWith("en")
        ? "en" : "pt-BR";
}
let __respostaFase = "";
function aplicarIdiomaResposta() {
    const en = idiomaResposta() === "en";
    document.querySelectorAll(".view-done .result-eyebrow, .view-error .result-eyebrow")
        .forEach(el => { el.textContent = en ? "Myra's reply" : "Resposta da Myra"; });
    const pill = document.querySelector(".view-done .result-state-pill span");
    if (pill) pill.textContent = __respostaFase === "concluida"
        ? (en ? "Done" : "Concluído") : (en ? "Replying…" : "A responder…");
    const pillErro = document.querySelector(".view-error .result-state-pill span");
    if (pillErro) pillErro.textContent = en ? "Error" : "Erro";
    const rotulos = [
        [".view-done .quick-actions .qa:nth-child(1) span", en ? "Copy" : "Copiar"],
        [".view-done .quick-actions .qa:nth-child(2) span", en ? "Repeat" : "Repetir"],
        [".view-done .btn-ok", en ? "Got it" : "Entendido"],
        [".view-error .btn-ok", en ? "Close" : "Fechar"],
        ["#btn-copy-error span", en ? "Copy error" : "Copiar erro"],
        ["#btn-retry-error span", en ? "Try again" : "Tentar novamente"],
    ];
    rotulos.forEach(([sel, txt]) => {
        const el = document.querySelector(sel);
        if (el) el.textContent = txt;
    });
    document.querySelectorAll(".view-done .btn-close, .view-error .btn-close")
        .forEach(btn => {
            const txt = en ? "Close reply" : "Fechar resposta";
            btn.title = txt; btn.setAttribute("aria-label", txt);
        });
    const titulos = [
        [".view-done .quick-actions .qa:nth-child(1)", en ? "Copy" : "Copiar"],
        [".view-done .quick-actions .qa:nth-child(2)", en ? "Repeat" : "Repetir"],
        ["#btn-copy-error", en ? "Copy error details" : "Copiar detalhes do erro"],
        ["#btn-retry-error", en ? "Try again" : "Tentar novamente"],
    ];
    titulos.forEach(([sel, txt]) => {
        const el = document.querySelector(sel);
        if (el) el.title = txt;
    });
}
document.addEventListener("myra-language", () => {
    aplicarIdiomaResposta();
    const sug = document.getElementById("widget-reply-suggestions");
    const status = window.__ultimoStatus || {};
    const task = (status.tarefas || []).find(t => t.task_id === status.task_id) || status;
    if (sug && window.MyraReplySuggestions && task.fase === "concluida"
            && ["widget", "voz"].includes(String(task.origem || ""))) {
        window.MyraReplySuggestions.render(sug, task.resultado || "", {
            lang: idiomaResposta(),
            onSend: (v) => { recordRequest(v); void runMyraObjective(v); },
            onEdit: (v) => { switchView("idle"); const i = document.getElementById("quick-ask-input"); if (i) { i.value = v; i.focus(); } },
        });
        sincronizarJanelaComIlha();
    }
});

function renderRecentActions(snapshot) {
    const box = document.getElementById("exec-recent");
    if (!box) return;
    const tarefas = (snapshot && snapshot.tarefas) || [];
    const assinatura = tarefas.slice(0, 5)
        .map((t) => t.task_id + ":" + t.fase).join("|");
    if (box.dataset.assinatura === assinatura) return;
    box.dataset.assinatura = assinatura;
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
        if (atual?.onDecide) {  // carta de permissão
            e.currentTarget.disabled = true;
            await atual.onDecide(acao === "aprovar" ? "uma_vez" : "recusar");
            e.currentTarget.disabled = false;
            return;
        }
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
        btns.approve.hidden = !(controles.includes("aprovar") || info.onDecide);
        btns.reject.hidden = !(controles.includes("recusar") || info.onDecide);
        const en = (localStorage.getItem("myra-lang") || "pt-BR").startsWith("en");
        btns.approve.textContent = info.kind === "permissao"
            ? (en ? "Allow once" : "Permitir uma vez")
            : (en ? "Approve" : "Aprovar");
        btns.reject.textContent = en ? "Reject" : "Recusar";
        btns.close.textContent = en ? "Close" : "Fechar";
        btns.open.textContent = info.kind === "sugestoes"
            ? (en ? "See suggestions" : "Ver sugestões")
            : (en ? "Details" : "Detalhes");
        btns.close.hidden = info.kind === "aprovacao" || info.kind === "permissao";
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
        const tarefaAtual = (status.tarefas || [])
            .find(t => t.task_id === status.task_id) || status;
        const respostaAqui = ["widget", "voz"]
            .includes(String(tarefaAtual.origem || ""));
        if (respostaAqui && status.fase === "concluida") switchView("done");
        else if (respostaAqui && status.fase === "falhou") switchView("error");
        else if (["aguardando_aprovacao", "aguardando_resposta"]
            .includes(status.fase)) switchView("running");
        else switchView("idle");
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
    // Sem passos reais não há barra nem caption: "Planejando" já
    // está na linha de estado; barra indeterminada + caption +
    // timeline vazia eram três estados duplicados sem sentido.
    const semPassos = !total && value === null
        && !(Array.isArray(status.historico) && status.historico.length);
    if (bar) bar.hidden = semPassos;
    const caption = document.querySelector(".task-progress-caption");
    if (caption) caption.hidden = semPassos;
    const history = Array.isArray(status.historico) ? status.historico : [];
    const recent = history.slice(-4);
    const signature = JSON.stringify(recent);
    if (signature === _lastTimelineSignature) return;
    _lastTimelineSignature = signature;
    timeline.replaceChildren();
    if (!recent.length) {
        // Sem etapas reais, sem placeholder a fingir timeline.
        timeline.hidden = true;
        return;
    }
    timeline.hidden = false;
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
    if (status.conversa) return; // conversa fica no chat, nao na Automacao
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
        rows = (data.tarefas || []).filter(t => !t.conversa).map(t => ({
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
    // Feedback imediato: mascote a pensar já, sem esperar o backend
    // registar a tarefa (o snapshot confirma logo a seguir).
    updateMascotState("running", "planejando");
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
    // Abertura: sempre compacto na pilula aprovada, nunca em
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
        // Minimizado: volta a pilula compacta aprovada (persistido).
        if (window.myraSetCompact) window.myraSetCompact(true);
        else { document.body.dataset.compact = "on";
            localStorage.setItem("myra-compact", "on"); }
        setWindowSize("idle");
    });
    document.getElementById("btn-quick")?.addEventListener("click", (e) => {
        e.stopPropagation();
        document.getElementById("btn-open-settings")?.click();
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
setInterval(pollGlobalCursor, 120); // olhos suaves sem IPC 18x/s

function setupAvatarSettings() {
    // Personalização do mascote com persistência real:
    // - prévia ao vivo é só rascunho em memória (NÃO grava localStorage
    //   nem backend); todos os Orbs (compacto/completo/prévia) refletem
    //   via detail do evento;
    // - Salvar grava localStorage + backend POST /widget/preferences e
    //   aplica na hora; se o backend falhar, mantém o local e avisa;
    // - ao abrir/reiniciar relê o backend (GET) e sincroniza controles;
    // - Cancelar reverte a prévia p/ o salvo; voltar das
    //   configurações GUARDA o rascunho (como tema/fundo, que
    //   aplicam e persistem na hora): antes voltar revertia em
    //   silêncio e as cores escolhidas "não eram aplicadas".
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
            ? "Prévia ao vivo — Salvar mascote ou voltar guarda; Cancelar descarta."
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
            try { localStorage.removeItem("myra-mascot-pending"); } catch (_) {}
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
            // Marca pendente: ao reabrir, o backend antigo nao pode
            // apagar esta cor local mais nova (loadFromBackend sobe-a).
            try { localStorage.setItem("myra-mascot-pending", "1"); } catch (_) {}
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
                let pendente = false;
                try { pendente = localStorage.getItem("myra-mascot-pending") === "1"; } catch (_) {}
                if (pendente && hadLocal
                    && JSON.stringify(sanitize(data.mascot)) !== JSON.stringify(saved)) {
                    // Guardado local ainda nao confirmado pelo backend:
                    // sobe o local em vez de adotar o antigo do backend.
                    postBackend(saved).then(() => {
                        try { localStorage.removeItem("myra-mascot-pending"); } catch (_) {}
                    }).catch(() => {});
                    return;
                }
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
    // Voltar das configurações guarda o rascunho do mascote (cores/
    // forma persistem, como tema/fundo); só Cancelar descarta.
    // Abrir relê o backend e sincroniza os controles.
    const island = document.getElementById("island");
    if (island) {
        let wasSettings = island.classList.contains("settings");
        new MutationObserver(() => {
            const isSettings = island.classList.contains("settings");
            if (isSettings === wasSettings) return;
            wasSettings = isSettings;
            if (isSettings) { void loadFromBackend(); }
            else if (isDirty()) { void save(); }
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
            if (/Copiar|Copy/.test(b.textContent)) {
                const orig = b.textContent;
                b.textContent = idiomaResposta() === "en" ? "✅ Copied!" : "✅ Copiado!";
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
            btn.textContent = idiomaResposta() === "en" ? "Copied" : "Copiado";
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
            // Expandir com resposta a chegar abre o cartão em
            // streaming (não a vista de tarefa vazia).
            const snap = window.__ultimoStatus || {};
            const tarefaSnap = (snap.tarefas || [])
                .find(t => t.task_id === snap.task_id) || snap;
            if (runningMode === "full" && snap.resposta_parcial
                    && ["widget", "voz"].includes(String(tarefaSnap.origem || ""))) {
                switchView("done");
                setWindowSize("done");
            } else setWindowSize(lastState || "running");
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
async function remiraVoicePrefs() {
    // Preferências guardadas na plataforma (voz/velocidade/estilo/tom);
    // o widget ignorava-as e forçava tom grave = voz abafada/robotizada.
    if (remira._voicePrefs && Date.now() - remira._voicePrefsAt < 30000)
        return remira._voicePrefs;
    let prefs = {};
    try {
        const r = await myraAuthFetch("http://127.0.0.1:8000/runtime/config");
        if (r.ok) prefs = (await r.json()).voice || {};
    } catch (_) {}
    remira._voicePrefs = prefs; remira._voicePrefsAt = Date.now();
    return prefs;
}
async function remiraFetchSpeech(text, controller) {
    const prefs = await remiraVoicePrefs();
    const response = await myraAuthFetch("http://127.0.0.1:8000/voice/speak", {
        method:"POST", headers:{"Content-Type":"application/json"},
        body:JSON.stringify({text,
            language:(prefs.tts_language && prefs.tts_language!=="auto") ? prefs.tts_language
              : (/\b(the|you|your|please|thanks|hello|what|how)\b/i.test(text) ? "en-us" : "pt-br"),
            voice:((prefs.tts_language==="en-gb") ? (prefs.en_gb_voice||"bf_emma")
              : (prefs.tts_language==="en-us" || /\b(the|you|your|please|thanks|hello|what|how)\b/i.test(text))
                ? (prefs.en_voice||"af_sarah") : (prefs.pt_voice || "pf_dora")),
            speed:prefs.tts_speed || 0.98,
            estilo:prefs.tts_style || "natural",
            tom:prefs.tts_tone ?? 0}),
        signal:controller.signal});
    if (!response.ok) throw new Error("Kokoro indisponível");
    return URL.createObjectURL(await response.blob());
}
async function remiraSpeak(text, prefetched) {
    // Voz natural local (Kokoro, grátis) por frase; speechSynthesis
    // (voz do sistema, robotizada) só como reserva honesta.
    remira.speaking = true; remiraSetState("speaking", text);
    const controller = new AbortController(); remira._speakAbort = controller;
    await remiraBargeMonitor()?.arm(text);
    try {
        const url = prefetched ? await prefetched
                               : await remiraFetchSpeech(text, controller);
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
                u.lang = "pt-BR"; u.rate = Math.min(1.15,Math.max(0.85,(remira._voicePrefs||{}).tts_speed||0.98)); u.pitch = Math.min(2,Math.max(0.5,Math.pow(2,((remira._voicePrefs||{}).tts_tone??0)/12)));
                const voices = window.speechSynthesis.getVoices().filter(v => /^pt[-_]BR/i.test(v.lang));
                u.voice = voices.find(v => /natural|neural|francisca|maria|luciana|fernanda/i.test(v.name)) || voices[0] || null;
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
            for (const sentence of parts) if (sentence.trim()) speakQueue.push({text: sentence.trim(), promise: null});
            if (flush && pendingSpeech.trim()) speakQueue.push({text: pendingSpeech.trim(), promise: null});
            speakingPromise = speakingPromise.then(async () => {
                while (speakQueue.length && remira.active && (remira._turnGen || 0) === turnGen) {
                    const atual = speakQueue.shift();
                    const seguinte = speakQueue[0];
                    // Prefetch: sintetiza a próxima enquanto esta toca.
                    if (seguinte && !seguinte.promise)
                        seguinte.promise = remiraFetchSpeech(
                            seguinte.text, new AbortController()).catch(() => null);
                    await remiraSpeak(atual.text, atual.promise);
                }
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

