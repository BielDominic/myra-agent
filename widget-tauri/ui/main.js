// ============================================================
// MYRA Widget - Tauri (mascote expressivo + chrome toggle)
// ============================================================

const invoke = window.__TAURI__.core.invoke;

const IDLE_W = 220, IDLE_H = 96;
const CARD_W = 440, CARD_H = 340;

let lastState = null;
let resetting = false;

function updateConnectionIndicator(connected) {
    document.querySelectorAll(".status-dot").forEach((dot) => {
        dot.classList.toggle("connection-offline", !connected);
        dot.title = connected ? "MYRA conectada" : "MYRA desconectada — servidor local indisponível";
        dot.setAttribute("aria-label", dot.title);
    });
}

async function notifyTaskTransition(state) {
    // Respeita o modo Não Perturbe e não expõe o conteúdo da tarefa na notificação.
    if (localStorage.getItem("myra-dnd") === "on") return;
    const completed = state === "done";
    try {
        await invoke("show_native_notification", {
            title: completed ? "MYRA — Tarefa concluída" : "MYRA — Tarefa com erro",
            body: completed
                ? "A tarefa solicitada foi concluída."
                : "A tarefa não pôde ser concluída. Abra a MYRA para ver os detalhes."
        });
    } catch (e) {
        console.warn("[NOTIFICATION] Não foi possível mostrar a notificação nativa:", e);
    }
}

async function setWindowSize(state) {
    const compact = document.body.dataset.compact === "on";
    const runningMode = document.body.dataset.runningMode || "full";

    let w, h;
    if (state === "idle") {
        w = compact ? 90 : IDLE_W;
        h = IDLE_H;
    } else if (state === "running" && runningMode === "pill") {
        w = IDLE_W;
        h = IDLE_H;
    } else {
        w = CARD_W;
        h = CARD_H;
    }

    // Espera a animacao CSS (300ms) antes de redimensionar a janela
    setTimeout(async () => {
        try {
            await invoke('resize_window', { width: w, height: h });
        } catch (e) {
            console.error("[RESIZE]", e);
        }
    }, 320);
}

function switchView(state) {
    const island = document.getElementById("island");
    if (!island) return;

    island.classList.remove("idle", "running", "done", "error");
    island.classList.add(state);

    document.querySelectorAll(".view").forEach(v => v.classList.remove("active"));
    const view = document.querySelector(".view-" + state);
    if (view) view.classList.add("active");

    setWindowSize(state);
    updateMascotState(state);
}

const SPEECHES = {
    idle:    ["Oi! \u{1F44B}", "Pronto!", "To aqui!", "Manda ver!"],
    running: ["Pensando...", "Ja vou!", "Executando...", "Um instante!"],
    done:    ["Feito! \u2705", "Consegui!", "Prontinho!", "Ta na mao!"],
    error:   ["Ops! \u{1F605}", "Deu ruim!", "Tenta de novo!", "Ixi..."]
};

function updateMascotState(state) {
    const mascot = document.querySelector(".view-" + state + " .mascot");
    if (!mascot) return;
    const speech = mascot.querySelector('.speech');
    if (!speech) return;

    const msgs = SPEECHES[state] || [];
    if (msgs.length > 0) {
        const msg = msgs[Math.floor(Math.random() * msgs.length)];
        speech.textContent = msg;
        speech.classList.add('show');
        clearTimeout(speech._timeout);
        speech._timeout = setTimeout(() => speech.classList.remove('show'), 2500);
    }
}

function startBlinking() {
    setInterval(() => {
        document.querySelectorAll('.mascot').forEach(m => {
            m.classList.add('blink');
            setTimeout(() => m.classList.remove('blink'), 120);
        });
    }, 3000 + Math.random() * 4000);
}

function startEyeTracking() {
    document.addEventListener('mousemove', (e) => {
        const mascots = document.querySelectorAll('.mascot:not(.done):not(.error)');
        mascots.forEach(mascot => {
            const rect = mascot.getBoundingClientRect();
            const cx = rect.left + rect.width / 2;
            const cy = rect.top + rect.height / 2;
            const dx = e.clientX - cx;
            const dy = e.clientY - cy;
            const dist = Math.sqrt(dx * dx + dy * dy);
            const maxOffset = 3;
            const factor = Math.min(dist / 100, 1);
            const ox = (dx / (dist || 1)) * maxOffset * factor;
            const oy = (dy / (dist || 1)) * maxOffset * factor;
            // Olhos: movimento total + leve inclinacao
            const tilt = (ox / 3) * 10;
            mascot.querySelectorAll('.eye').forEach(eye => {
                eye.style.transform = "translate(" + ox + "px, " + oy + "px) rotate(" + tilt + "deg)";
            });
            // Boca: so mexe se ela ta visivel (balao aberto) - evita artefato do WebView2
            const mouth = mascot.querySelector('.mouth');
            const speechOpen = mascot.querySelector('.speech.show');
            if (mouth && speechOpen) {
                const mx = ox * 0.5;
                const my = oy * 0.5;
                mouth.style.transform = "translateX(-50%) translate(" + mx + "px, " + my + "px)";
            }
        });
    });
}

function setupMascotClick() {
    document.querySelectorAll('.mascot').forEach(m => {
        m.addEventListener('click', (e) => {
            e.stopPropagation();
            console.log("[MASCOT] click -> abrir chat");
        });
    });
}

async function closeWidget() {
    resetting = true;
    try { await invoke('cancel_task'); } catch (e) { console.error(e); }
    switchView("idle");
    lastState = "idle";
    setTimeout(() => { resetting = false; }, 1200);
}

async function resetWidget() {
    resetting = true;
    try { await invoke('cancel_task'); } catch (e) { console.error(e); }
    switchView("idle");
    lastState = "idle";
    setTimeout(() => { resetting = false; }, 1200);
}

async function cancelTask() {
    resetting = true;
    try { await invoke('cancel_task'); } catch (e) { console.error(e); }
    switchView("idle");
    lastState = "idle";
    setTimeout(() => { resetting = false; }, 1200);
}

function updateTaskProgress(status = {}) {
    const label = document.getElementById("progress-label");
    const count = document.getElementById("progress-count");
    const detail = document.getElementById("progress-detail");
    const bar = document.getElementById("task-progress-bar");
    const fill = document.getElementById("task-progress-fill");
    if (!label || !count || !detail || !bar || !fill) return;
    const current = Math.max(0, Number(status.passo_num) || 0);
    const total = Math.max(0, Number(status.passo_total) || 0);
    const pct = total > 0 ? Math.min(100, Math.round(current / total * 100)) : 0;
    label.textContent = status.passo_atual || (current ? "Etapa em andamento" : "Preparando execução");
    count.textContent = total > 0 ? `${current} / ${total}` : `${current} etapa(s)`;
    detail.textContent = total > 0 ? `${pct}% concluído` : "O total de etapas será atualizado durante a execução.";
    fill.style.width = `${pct}%`;
    bar.setAttribute("aria-valuenow", String(pct));
}

async function pollStatus() {
    if (resetting) return;
    try {
        const status = await invoke('get_task_status');
        if (!status) {
            updateConnectionIndicator(false);
            return;
        }
        const connected = status.error !== "offline" && status.error !== "client";
        updateConnectionIndicator(connected);
        const state = status.state || "idle";

        const island = document.getElementById("island");
        const visualStateMatches = !!island && island.classList.contains(state);
        // Reconcile o visual mesmo se lastState ja estiver sincronizado, mas a view/classe tiver sido alterada.
        if (state !== lastState || !visualStateMatches) {
            console.log("[POLL] " + lastState + " -> " + state + " | visualOK=" + visualStateMatches + " | passo=" + status.passo_atual + " num=" + status.passo_num);
            const previousState = lastState;
            lastState = state;
            if (previousState === "running" && (state === "done" || state === "error")) {
                void notifyTaskTransition(state);
            }

            if (state === "running") {
                const tool = document.getElementById("tool-name");
                if (tool && status.passo_atual) tool.textContent = status.passo_atual;
                updateTaskProgress(status);
            }
            if (state === "done") {
                const result = document.getElementById("result-text");
                if (result) result.textContent = status.resultado || "(sem resultado)";
                // Tempo de resposta
                if (status.iniciado_em && status.terminado_em) {
                    const dur = Math.round(status.terminado_em - status.iniciado_em);
                    window.__ultimaDuracao = dur;
                }
                if (window.myraOnDone) window.myraOnDone();
            }
            if (state === "error") {
                const err = document.getElementById("error-text");
                if (err) err.textContent = status.erro || "(sem mensagem)";
                if (window.myraOnError) window.myraOnError();
            }
            switchView(state);
        } else if (state === "running") {
            updateTaskProgress(status);
            const tool = document.getElementById("tool-name");
            if (tool && status.passo_atual) tool.textContent = status.passo_atual;
            const tempo = document.getElementById("meta-tempo");
            if (tempo && status.iniciado_em) {
                const s = Math.floor(Date.now() / 1000 - status.iniciado_em);
                tempo.textContent = "\u23F1 " + s + "s";
            }
            const passos = document.getElementById("meta-passos");
            if (passos && status.passo_num !== undefined) {
                // Mostra o passo atual. Se o backend mandar "passo_total_conhecido", usa.
                const atual = status.passo_num || 0;
                passos.textContent = "\u2699 " + atual + (atual === 1 ? " passo" : " passos");
            }
            // Timer pequeno da pilula
            const pillTimer = document.getElementById("pill-timer");
            if (pillTimer && status.iniciado_em) {
                const s = Math.floor(Date.now() / 1000 - status.iniciado_em);
                pillTimer.textContent = s + "s";
            }
        }
    } catch (e) {
        updateConnectionIndicator(false);
    }
}

const appWin = window.__TAURI__.window.getCurrentWindow();
const chromeEl = document.getElementById('chrome');
const btnSettings = document.getElementById('btn-settings');
const btnClose = document.getElementById('btn-close');

btnSettings?.addEventListener('click', async (e) => {
    e.stopPropagation();
    const opened = chromeEl.classList.toggle('show');
    btnSettings.setAttribute('aria-expanded', String(opened));
    try { const restore = lastState === 'running' && document.body.dataset.runningMode === 'pill' ? { width: IDLE_W, height: IDLE_H } : (lastState === 'running' || lastState === 'done' || lastState === 'error' ? { width: CARD_W, height: CARD_H } : { width: IDLE_W, height: IDLE_H }); await invoke('resize_window', opened ? { width: 360, height: 142 } : restore); }
    catch (error) { console.warn('[SETTINGS] Não foi possível ajustar a janela:', error); }
});

document.addEventListener('keydown', (e) => {
    if (e.key !== 'Escape' || !chromeEl.classList.contains('show')) return;
    chromeEl.classList.remove('show');
    btnSettings?.setAttribute('aria-expanded', 'false');
    const restore = lastState === 'running' && document.body.dataset.runningMode === 'pill' ? { width: IDLE_W, height: IDLE_H } : (lastState === 'running' || lastState === 'done' || lastState === 'error' ? { width: CARD_W, height: CARD_H } : { width: IDLE_W, height: IDLE_H });
    invoke('resize_window', restore).catch(() => {});
});

document.addEventListener('click', (e) => {
    if (!chromeEl.contains(e.target) && e.target !== btnSettings) {
        if (chromeEl.classList.contains('show')) {
            chromeEl.classList.remove('show');
            btnSettings?.setAttribute('aria-expanded', 'false');
            const restore = lastState === 'running' && document.body.dataset.runningMode === 'pill' ? { width: IDLE_W, height: IDLE_H } : (lastState === 'running' || lastState === 'done' || lastState === 'error' ? { width: CARD_W, height: CARD_H } : { width: IDLE_W, height: IDLE_H });
            invoke('resize_window', restore).catch(() => {});
        }
    }
});

btnClose?.addEventListener('click', () => appWin.close());

const opacityEl = document.getElementById('opacity');
const islandEl = document.getElementById('island');

if (opacityEl && islandEl) {
    const saved = localStorage.getItem('myra-opacity') || '100';
    opacityEl.value = saved;
    islandEl.style.opacity = saved / 100;
    opacityEl.addEventListener('input', () => {
        const val = opacityEl.value;
        islandEl.style.opacity = val / 100;
        localStorage.setItem('myra-opacity', val);
    });
}

window.addEventListener("DOMContentLoaded", () => {
    switchView("idle");
    lastState = "idle";
    startBlinking();
    startEyeTracking();
    setupMascotClick();
    setInterval(pollStatus, 300);
});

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
        await fetch("http://127.0.0.1:8000/task_simple", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ objetivo: objetivo })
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
window.repeatTask = repeatTask;
window.cancelTask = cancelTask;
window.resetWidget = resetWidget;
window.closeWidget = closeWidget;

// ============================================================
// Handlers dos botoes das Configuracoes
// ============================================================
window.addEventListener("DOMContentLoaded", () => {
    // Theme, sound, compact mode and DND are owned by features.js.
    // Keeping one source of truth prevents duplicate click handlers.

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
    const btnTop = document.getElementById("btn-lock");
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
            btnTop.textContent = travado ? "\u{1F512} Posicao travada" : "\u{1F4CC} Travar posicao";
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