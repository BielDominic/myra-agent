// ============================================================
// MYRA Widget - panels.js
// Painéis das funções novas nas configurações, ligados às rotas
// reais do backend. Cada controle funciona ou não aparece:
// estados carregando/vazio/erro/sucesso em toda ação.
// Não toca no Orb, no olho que segue nem no overlay.
// ============================================================
(function () {
    "use strict";
    const API = "http://127.0.0.1:8000";
    const $ = (id) => document.getElementById(id);

    async function api(path, options) {
        const fetchFn = window.myraAuthFetch;
        if (typeof fetchFn !== "function") throw new Error("autenticação local indisponível no widget");
        let response;
        try {
            response = await fetchFn(API + path, options || {});
        } catch (err) {
            throw new Error("backend da Myra não respondeu — verifique se ele está ligado");
        }
        let data = {};
        try { data = await response.json(); } catch (_) { /* corpo vazio */ }
        if (!response.ok || data.status === "erro") {
            throw new Error(data.result || ("HTTP " + response.status));
        }
        return data;
    }
    const post = (path, body) => api(path, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body || {}),
    });

    function setStatus(panel, text, kind) {
        const el = $("status-" + panel);
        if (!el) return;
        el.textContent = text || "";
        el.dataset.kind = kind || "";
        el.hidden = !text;
    }
    // Executa ação com feedback imediato: botão desabilitado + "carregando",
    // erro claro no painel, sucesso anunciado (aria-live via role=status).
    async function run(panel, button, loadingText, action) {
        const original = button ? button.textContent : "";
        if (button) { button.disabled = true; button.setAttribute("aria-busy", "true"); }
        setStatus(panel, loadingText, "loading");
        try {
            const message = await action();
            setStatus(panel, message || "", message ? "success" : "");
            return true;
        } catch (err) {
            setStatus(panel, "Erro: " + (err && err.message ? err.message : err), "error");
            return false;
        } finally {
            if (button) {
                button.disabled = false;
                button.removeAttribute("aria-busy");
                if (button.dataset.keepLabel !== "1") button.textContent = original;
            }
        }
    }
    function el(tag, className, text) {
        const node = document.createElement(tag);
        if (className) node.className = className;
        if (text !== undefined) node.textContent = text;
        return node;
    }
    function actionBtn(label, title, onClick, danger) {
        const btn = el("button", "history-rerun" + (danger ? " panel-danger" : ""), label);
        btn.type = "button";
        if (title) { btn.title = title; btn.setAttribute("aria-label", title); }
        btn.addEventListener("click", onClick);
        return btn;
    }
    function emptyNote(list, text) {
        list.replaceChildren(el("p", "local-list-empty", text));
    }
    function fmtDate(epochSeconds) {
        const n = Number(epochSeconds);
        if (!n) return "";
        return new Date(n * 1000).toLocaleString("pt-BR",
            { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
    }
    async function copyText(text, panel) {
        try {
            if (window.__TAURI__?.clipboardManager?.writeText) {
                await window.__TAURI__.clipboardManager.writeText(text);
            } else {
                await navigator.clipboard.writeText(text);
            }
            setStatus(panel, "Copiado.", "success");
        } catch (_) {
            setStatus(panel, "Erro: não consegui copiar — selecione o texto e copie manualmente.", "error");
        }
    }

    // ---------- Navegação entre painéis ----------
    const loaders = {};
    const loadedOnce = new Set();
    function showPanel(name, focus) {
        if (!$("panel-" + name)) name = "rotinas"; // painel removido (resumo)
        document.querySelectorAll(".panel-tab").forEach((tab) => {
            const active = tab.dataset.panel === name;
            tab.classList.toggle("active", active);
            tab.setAttribute("aria-selected", String(active));
        });
        document.querySelectorAll(".fn-panel").forEach((panel) => {
            panel.hidden = panel.id !== "panel-" + name;
        });
        try { localStorage.setItem("myra-panel", name); } catch (_) {}
        // Só busca no backend com as configurações abertas (nada de
        // chamadas escondidas ao abrir o widget).
        const island = document.getElementById("island");
        if (loaders[name] && !loadedOnce.has(name) &&
            island && island.classList.contains("settings")) {
            loadedOnce.add(name);
            void loaders[name]();
        } else if (name === "objetivos" && island &&
            island.classList.contains("settings") &&
            typeof refreshPlanner === "function") {
            // Reabrir Objetivos mostra o checkpoint como está agora.
            void refreshPlanner(true);
        }
        if (focus) {
            const panel = $("panel-" + name);
            const first = panel && panel.querySelector("button, input, textarea, select");
            if (first) first.focus({ preventScroll: true });
        }
    }
    window.myraShowPanel = showPanel;


    // ---------- Objetivos / aprendizado / suporte ----------
    async function loadObjetivos(button) {
        await run("objetivos", button, "Buscando objetivos…", async () => {
            const data = await api("/goals");
            const list = $("goals-list");
            if (!data.goals || !data.goals.length) {
                emptyNote(list, "Nenhum objetivo ainda. Crie o primeiro acima.");
            } else {
                list.replaceChildren(...data.goals.map((g) => {
                    const row = el("div", "local-list-item");
                    row.append(el("span", "", `${g.titulo || g.title || "Objetivo"} — ${g.estado || g.state || ""} (${Math.round(g.progresso_atual || 0)}%)`));
                    return row;
                }));
            }
            const learning = await api("/learning/status");
            const box = $("learning-consent");
            if (box) box.checked = Boolean(learning.ativo ?? learning.consentimento ?? learning.enabled);
            // Estado real do planejador junto; falha dele não esconde
            // os objetivos (o erro fica no próprio painel ao vivo).
            await refreshPlanner(true);
            return "Objetivos atualizados.";
        });
    }
    loaders.objetivos = () => loadObjetivos(null);

    // ---------- Planejador geral ao vivo ----------
    // Fonte única: POST /planner
    // (plan|execute|state|steer|interrupt|pause|cancel).
    // O painel só mostra o que o checkpoint do backend diz: sem
    // animação de progresso inventada; pausar/cancelar são pedidos
    // reais persistidos que param no próximo ponto seguro (pausada é
    // retomável, cancelada é terminal) e aprovação só quando o passo
    // traz approval_id real de /approvals/{id}/decide.
    const plannerLang = () => {
        try { return localStorage.getItem("myra-lang") || "pt-BR"; }
        catch (_) { return "pt-BR"; }
    };
    const PL = (pt, en) => (plannerLang() === "en" ? en : pt);
    const PLANNER_STATUS = {
        sem_plano: ["Sem plano", "No plan"],
        pendente: ["Planejado, aguardando execução", "Planned, waiting to run"],
        em_execucao: ["Em execução", "Running"],
        pausada: ["Pausada (checkpoint salvo)", "Paused (checkpoint saved)"],
        cancelada: ["Cancelada — terminal; planeje de novo", "Cancelled — terminal; plan again"],
        interrompida: ["Interrompida — retomável do checkpoint", "Interrupted — resumable from checkpoint"],
        bloqueada: ["Bloqueada", "Blocked"],
        concluida: ["Concluída com evidência", "Done with evidence"],
        aguardando_aprovacao: ["Aguardando a sua aprovação", "Waiting for your approval"],
        aguardando_executor: ["Aguardando executor", "Waiting for executor"],
        sem_permissao: ["Sem permissão", "No permission"],
        falhou: ["Falhou", "Failed"],
        verificacao_falhou: ["Verificação falhou", "Verification failed"],
    };
    const PLANNER_STEP = {
        pendente: ["○", "Pendente", "Pending"],
        verificado: ["✓", "Verificado", "Verified"],
        cancelado: ["✕", "Cancelado", "Cancelled"],
        falhou: ["✕", "Falhou", "Failed"],
        verificacao_falhou: ["✕", "Verificação falhou", "Verification failed"],
        aguardando_aprovacao: ["!", "Aguardando aprovação", "Waiting for approval"],
        aguardando_executor: ["…", "Aguardando executor", "Waiting for executor"],
        sem_permissao: ["✕", "Sem permissão", "No permission"],
    };
    let plannerState = null;      // último estado confirmado do backend
    let plannerExecuting = false; // POST execute em curso (steer/pause/cancel/interrupt livres)
    let plannerBusy = false;      // plan/refresh em curso
    let plannerPolling = false;
    let plannerPollTimer = null;

    function plannerFeedback(text, kind) {
        const box = $("planner-feedback");
        if (!box) return;
        box.textContent = text || "";
        box.dataset.kind = kind || "";
        box.hidden = !text;
    }
    function plannerVisible() {
        const island = document.getElementById("island");
        const panel = $("panel-objetivos");
        return Boolean(island && island.classList.contains("settings") &&
            panel && !panel.hidden && !document.hidden);
    }
    function plannerSyncControls() {
        const status = plannerState ? plannerState.status : null;
        const hasPlan = Boolean(plannerState && status && status !== "sem_plano");
        // Concluída/cancelada são terminais para executar e controlar;
        // só Planejar (plano novo) e Atualizar estado ficam livres.
        const terminal = status === "concluida" || status === "cancelada";
        const set = (id, disabled) => { const b = $(id); if (b) b.disabled = disabled; };
        set("btn-planner-plan", plannerBusy || plannerExecuting);
        set("btn-planner-execute", plannerBusy || plannerExecuting || !hasPlan || terminal);
        set("btn-planner-refresh", plannerBusy);
        // Orientar/pausar/cancelar/interromper continuam livres
        // durante a execução: é assim que a API foi feita (pedido
        // persistido, aplicado no ponto seguro entre passos).
        set("btn-planner-steer", !hasPlan || terminal);
        set("btn-planner-pause", !hasPlan || terminal || status === "pausada");
        set("btn-planner-cancel", !hasPlan || terminal);
        set("btn-planner-interrupt", !hasPlan || terminal);
    }
    function plannerEvidence(step) {
        const ev = step.evidencia;
        const wrap = el("div", "planner-evidence");
        if (!ev) {
            const tipos = (step.verificacao || []).map((c) => c.tipo).filter(Boolean);
            if (tipos.length) {
                wrap.append(el("span", "history-meta",
                    PL("Verificação prevista: ", "Planned check: ") + tipos.join(", ")));
            }
            return wrap;
        }
        const criterios = ev.criterios || [];
        const okCount = criterios.filter((c) => c.ok).length;
        let head = PL("Evidência: ", "Evidence: ") +
            (ev.ok ? PL("verificado", "verified") : PL("não passou", "did not pass")) +
            " · " + PL("critérios ", "checks ") + okCount + "/" + criterios.length;
        if (ev.resultado_caracteres !== undefined) {
            head += " · " + ev.resultado_caracteres + PL(" caracteres", " characters");
        }
        if (ev.resultado_sha256) head += " · sha256 " + String(ev.resultado_sha256).slice(0, 12) + "…";
        if (ev.verificado_em) head += " · " + fmtDate(ev.verificado_em);
        wrap.append(el("span", "history-meta", head));
        if (criterios.length) {
            const list = el("ul", "planner-criteria");
            criterios.forEach((c) => {
                list.append(el("li", c.ok ? "is-ok" : "is-fail",
                    (c.ok ? "✓ " : "✕ ") + c.tipo + (c.detalhe ? " — " + c.detalhe : "")));
            });
            wrap.append(list);
        }
        return wrap;
    }
    function renderPlanner(state) {
        if (!state || typeof state !== "object") return;
        plannerState = state;
        const empty = $("planner-empty");
        const body = $("planner-body");
        if (!empty || !body) return;
        const hasPlan = state.status && state.status !== "sem_plano";
        empty.hidden = Boolean(hasPlan);
        if (!hasPlan) {
            empty.textContent = PL(
                "Nenhum plano ainda. Descreva um objetivo e toque em Planejar.",
                "No plan yet. Describe a goal and tap Plan.");
            body.hidden = true;
        } else {
            body.hidden = false;
            $("planner-goal").textContent = state.objetivo || PL("(sem objetivo)", "(no goal)");
            const label = PLANNER_STATUS[state.status] || [state.status, state.status];
            const badge = $("planner-badge");
            badge.textContent = PL(label[0], label[1]);
            badge.dataset.status = state.status;
            const prog = state.progresso || {};
            const total = Number(prog.total) || (state.passos || []).length;
            const verified = Number(prog.verificados) || 0;
            const pct = Math.max(0, Math.min(100,
                Number(prog.percentual) || (total ? Math.round(1000 * verified / total) / 10 : 0)));
            // Barra = percentual real do backend, sem animação falsa.
            $("planner-bar").style.width = pct + "%";
            $("planner-progress").setAttribute("aria-valuenow", String(Math.round(pct)));
            $("planner-progress-text").textContent =
                verified + "/" + total + PL(" passos verificados", " steps verified") +
                " · " + pct + "%";
            const meta = [];
            if (state.plan_id) meta.push(PL("plano ", "plan ") + state.plan_id);
            if (state.fonte) meta.push(PL("fonte: ", "source: ") + state.fonte);
            if (state.atualizado_em) meta.push(PL("checkpoint atualizado ", "checkpoint updated ") + fmtDate(state.atualizado_em));
            const metaEl = $("planner-meta");
            metaEl.textContent = meta.join(" · ");
            metaEl.title = state.checkpoint || "";
            const notices = [];
            if (state.aviso) notices.push(state.aviso);
            (state.avisos || []).forEach((a) => notices.push(a));
            if (state.interrupcao && state.interrupcao.motivo) {
                notices.push(PL("Interrupção: ", "Interruption: ") + state.interrupcao.motivo +
                    (state.interrupcao.reconhecida
                        ? PL(" (reconhecida; retome com Executar / retomar)", " (acknowledged; resume with Run / resume)")
                        : ""));
            }
            if (state.status === "pausada" && state.pausa && state.pausa.motivo) {
                notices.push(PL("Pausa: ", "Pause: ") + state.pausa.motivo +
                    (state.pausa.origem
                        ? PL(" (origem: ", " (origin: ") + state.pausa.origem + ")"
                        : "") +
                    PL("; retome com Executar / retomar, sem repetir o verificado.",
                       "; resume with Run / resume, without repeating verified steps."));
            }
            if (state.status === "cancelada" && state.cancelamento &&
                state.cancelamento.motivo) {
                notices.push(PL("Cancelamento: ", "Cancellation: ") +
                    state.cancelamento.motivo +
                    (state.cancelamento.origem
                        ? PL(" (origem: ", " (origin: ") +
                          state.cancelamento.origem + ")"
                        : "") +
                    PL("; terminal — planeje um objetivo novo para continuar.",
                       "; terminal — plan a new goal to continue."));
            }
            const notice = $("planner-notice");
            notice.textContent = notices.join("\n");
            notice.hidden = !notices.length;
            const steps = $("planner-steps");
            steps.replaceChildren();
            (state.passos || []).forEach((step, index) => {
                const item = el("li", "planner-step");
                item.dataset.estado = step.estado || "";
                const info = PLANNER_STEP[step.estado] || ["○", step.estado || "", step.estado || ""];
                const head = el("div", "planner-step-head");
                head.append(el("span", "planner-step-marker", info[0]));
                head.append(el("span", "planner-step-title",
                    (index + 1) + ". " + (step.titulo || step.id || "")));
                head.append(el("span", "planner-badge planner-step-badge", PL(info[1], info[2])));
                item.append(head);
                const metaParts = [];
                if (step.ferramenta) metaParts.push(step.ferramenta);
                if (step.papel) metaParts.push(PL("papel: ", "role: ") + step.papel);
                if (step.tentativas) metaParts.push(PL("tentativas: ", "attempts: ") + step.tentativas);
                if ((step.depende_de || []).length) {
                    metaParts.push(PL("depende de ", "depends on ") + step.depende_de.join(", "));
                }
                if (metaParts.length) item.append(el("span", "history-meta", metaParts.join(" · ")));
                if (step.erro) {
                    item.append(el("p", "planner-step-error",
                        PL("Erro: ", "Error: ") + String(step.erro).slice(0, 400)));
                }
                if (step.resultado) {
                    item.append(el("p", "panel-snippet planner-step-result",
                        PL("Resultado: ", "Result: ") + String(step.resultado).slice(0, 240)));
                }
                item.append(plannerEvidence(step));
                // Aprovação real: só com approval_id do backend.
                if (step.estado === "aguardando_aprovacao" &&
                    step.approval_id !== null && step.approval_id !== undefined) {
                    const actions = el("div", "exec-controls");
                    const decide = (approved) => (e) => void run(
                        "objetivos", e.currentTarget,
                        approved ? PL("Aprovando…", "Approving…") : PL("Rejeitando…", "Rejecting…"),
                        async () => {
                            await post("/approvals/" +
                                encodeURIComponent(step.approval_id) + "/decide",
                                { approved });
                            await refreshPlanner(true);
                            const msg = approved
                                ? PL("Aprovado. Toque em Executar / retomar para continuar do checkpoint.",
                                     "Approved. Tap Run / resume to continue from the checkpoint.")
                                : PL("Rejeitado. O passo não será executado; oriente ou planeje de novo.",
                                     "Rejected. The step will not run; steer or plan again.");
                            plannerFeedback(msg, "success");
                            return msg;
                        });
                    const approveBtn = actionBtn(PL("Aprovar", "Approve"),
                        PL("Aprovar este passo", "Approve this step"), decide(true));
                    approveBtn.classList.add("exec-primary");
                    actions.append(approveBtn);
                    actions.append(actionBtn(PL("Rejeitar", "Reject"),
                        PL("Rejeitar este passo", "Reject this step"), decide(false), true));
                    item.append(actions);
                } else if (step.estado === "aguardando_aprovacao") {
                    item.append(el("p", "panel-snippet", PL(
                        "Aguardando aprovação, mas o backend não deu um id de aprovação — veja o painel Aprovações.",
                        "Waiting for approval, but the backend gave no approval id — see the Approvals panel.")));
                }
                steps.append(item);
            });
            if (!(state.passos || []).length) {
                steps.append(el("li", "local-list-empty",
                    PL("Plano sem passos registrados.", "Plan with no recorded steps.")));
            }
            const steers = state.orientacoes_aplicadas || [];
            const steersBox = $("planner-steers");
            steersBox.hidden = !steers.length;
            if (steers.length) {
                steersBox.replaceChildren(el("div", "panel-sub",
                    PL("Orientações aplicadas", "Applied guidance")));
                steers.slice(-5).forEach((s) => {
                    const text = typeof s.orientacao === "string" ? s.orientacao
                        : JSON.stringify(s.orientacao || {});
                    steersBox.append(el("p", "panel-snippet",
                        (s.aplicada ? "✓ " : "✕ ") + String(text).slice(0, 200) +
                        ((s.erros || []).length ? " — " + s.erros.join("; ") : "")));
                });
            }
        }
        const updated = $("planner-updated");
        if (updated) {
            updated.textContent = PL("Estado confirmado pelo backend às ",
                "State confirmed by the backend at ") +
                new Date().toLocaleTimeString(plannerLang(),
                    { hour: "2-digit", minute: "2-digit", second: "2-digit" }) + ".";
        }
        plannerSyncControls();
        plannerEnsurePolling();
    }
    async function plannerCall(acao, extra) {
        const data = await post("/planner", Object.assign({ acao }, extra || {}));
        return data.result || {};
    }
    async function refreshPlanner(silent) {
        if (plannerPolling) return;
        plannerPolling = true;
        try {
            renderPlanner(await plannerCall("state"));
            if (!silent) plannerFeedback("", "");
        } catch (err) {
            // Mantém o último estado confirmado; erro claro, sem fingir.
            plannerFeedback(PL("Não consegui atualizar o planejador: ",
                "Could not refresh the planner: ") + err.message +
                (plannerState ? PL(" Mostrando o último estado confirmado.",
                    " Showing the last confirmed state.") : ""), "error");
            if (!silent) setStatus("objetivos",
                PL("Erro: ", "Error: ") + err.message, "error");
        } finally {
            plannerPolling = false;
            plannerSyncControls();
        }
    }
    function plannerEnsurePolling() {
        if (plannerPollTimer) return;
        // Polling do estado real só com o painel visível e algo em
        // curso/aguardando; fora disso, nada de chamadas escondidas.
        plannerPollTimer = setInterval(() => {
            const status = plannerState && plannerState.status;
            const live = plannerExecuting ||
                ["em_execucao", "aguardando_aprovacao", "aguardando_executor"]
                    .includes(status);
            if (live && plannerVisible()) void refreshPlanner(true);
        }, 2500);
    }
    document.addEventListener("myra-language", () => {
        if (plannerState) renderPlanner(plannerState);
    });
    function wirePlanner() {
        $("btn-planner-refresh")?.addEventListener("click", (e) => void run(
            "objetivos", e.currentTarget, PL("Buscando estado do planejador…", "Fetching planner state…"),
            async () => {
                plannerBusy = true; plannerSyncControls();
                try {
                    renderPlanner(await plannerCall("state"));
                    plannerFeedback("", "");
                } finally { plannerBusy = false; plannerSyncControls(); }
                const st = plannerState && plannerState.status;
                return st === "sem_plano"
                    ? PL("Nenhum plano ainda.", "No plan yet.")
                    : PL("Estado do planejador atualizado.", "Planner state updated.");
            }));
        $("btn-planner-plan")?.addEventListener("click", (e) => void run(
            "objetivos", e.currentTarget,
            PL("Decompondo objetivo em passos verificáveis…", "Breaking the goal into verifiable steps…"),
            async () => {
                const objetivo = $("planner-objective").value.trim();
                if (!objetivo) throw new Error(PL("escreva o objetivo", "write the goal"));
                plannerBusy = true; plannerSyncControls();
                try {
                    renderPlanner(await plannerCall("plan", { objetivo }));
                } finally { plannerBusy = false; plannerSyncControls(); }
                plannerFeedback(PL("Plano criado. Reveja os passos e toque em Executar / retomar.",
                    "Plan created. Review the steps and tap Run / resume."), "success");
                const r = plannerState || {};
                return PL("Planejador: ", "Planner: ") + (r.status || "ok") + " (" +
                    ((r.progresso || {}).verificados || 0) + "/" +
                    ((r.progresso || {}).total || 0) +
                    PL(" passos verificados).", " steps verified).");
            }));
        $("btn-planner-execute")?.addEventListener("click", (e) => void run(
            "objetivos", e.currentTarget,
            PL("Executando passos com checkpoints… pode orientar, pausar ou cancelar sem parar.",
               "Running steps with checkpoints… you can steer, pause or cancel without stopping."),
            async () => {
                plannerExecuting = true; plannerSyncControls();
                plannerEnsurePolling();
                try {
                    renderPlanner(await plannerCall("execute"));
                } catch (err) {
                    await refreshPlanner(true);
                    throw err;
                } finally { plannerExecuting = false; plannerSyncControls(); }
                const r = plannerState || {};
                const label = PLANNER_STATUS[r.status] || [r.status, r.status];
                const msg = PL("Planejador: ", "Planner: ") + PL(label[0] || "ok", label[1] || "ok") +
                    " (" + ((r.progresso || {}).verificados || 0) + "/" +
                    ((r.progresso || {}).total || 0) +
                    PL(" passos verificados).", " steps verified).");
                plannerFeedback(r.aviso || msg,
                    r.status === "concluida" ? "success"
                        : r.status === "cancelada" ? "error" : "");
                return msg;
            }));
        const steer = () => void run(
            "objetivos", $("btn-planner-steer"),
            PL("Enviando orientação…", "Sending guidance…"), async () => {
                const orientacao = $("planner-steer").value.trim();
                if (!orientacao) throw new Error(PL("escreva a orientação", "write the guidance"));
                const result = await plannerCall("steer",
                    { orientacao, origem: "widget" });
                $("planner-steer").value = "";
                await refreshPlanner(true);
                const msg = result.nota || PL(
                    "Orientação guardada; será aplicada no próximo ponto seguro.",
                    "Guidance saved; it will apply at the next safe point.");
                plannerFeedback(msg, "success");
                return msg;
            });
        $("btn-planner-steer")?.addEventListener("click", steer);
        $("planner-steer")?.addEventListener("keydown", (e) => {
            if (e.key === "Enter") { e.preventDefault(); steer(); }
        });
        $("btn-planner-pause")?.addEventListener("click", (e) => {
            void run("objetivos", e.currentTarget,
                PL("Pedindo pausa…", "Requesting pause…"), async () => {
                    const result = await plannerCall("pause",
                        { motivo: PL("pausa pedida no painel", "pause requested in the panel"),
                          origem: "widget" });
                    if (result && result.status) renderPlanner(result);
                    else await refreshPlanner(true);
                    const msg = plannerState && plannerState.status === "pausada"
                        ? PL("Pausada, checkpoint salvo. Retome com Executar / retomar, sem repetir o verificado.",
                             "Paused, checkpoint saved. Resume with Run / resume, without repeating verified steps.")
                        : PL("Pausa pedida: para no próximo ponto seguro, com checkpoint salvo.",
                             "Pause requested: it stops at the next safe point, checkpoint saved.");
                    plannerFeedback(msg, "success");
                    plannerEnsurePolling();
                    return msg;
                });
        });
        $("btn-planner-cancel")?.addEventListener("click", async (e) => {
            if (!await myraConfirm(PL(
                "Cancelar este plano? Para no próximo ponto seguro, os passos não verificados ficam cancelados e é terminal — só um plano novo substitui.",
                "Cancel this plan? It stops at the next safe point, unverified steps are cancelled and it is terminal — only a new plan replaces it."))) return;
            void run("objetivos", e.currentTarget,
                PL("Pedindo cancelamento…", "Requesting cancellation…"), async () => {
                    const result = await plannerCall("cancel",
                        { motivo: PL("cancelamento pedido no painel", "cancellation requested in the panel"),
                          origem: "widget" });
                    if (result && result.status) renderPlanner(result);
                    else await refreshPlanner(true);
                    const msg = plannerState && plannerState.status === "cancelada"
                        ? PL("Plano cancelado (terminal). Planeje um objetivo novo para continuar.",
                             "Plan cancelled (terminal). Plan a new goal to continue.")
                        : PL("Cancelamento pedido: para no próximo ponto seguro e fica cancelada.",
                             "Cancellation requested: it stops at the next safe point and stays cancelled.");
                    plannerFeedback(msg,
                        plannerState && plannerState.status === "cancelada"
                            ? "error" : "success");
                    plannerEnsurePolling();
                    return msg;
                });
        });
        $("btn-planner-interrupt")?.addEventListener("click", async (e) => {
            if (!await myraConfirm(PL(
                "Interromper no próximo ponto seguro? O checkpoint fica salvo para retomar depois.",
                "Interrupt at the next safe point? The checkpoint stays saved to resume later."))) return;
            void run("objetivos", e.currentTarget,
                PL("Pedindo interrupção…", "Requesting interruption…"), async () => {
                    await plannerCall("interrupt",
                        { motivo: PL("interrupção pedida no painel", "interruption requested in the panel") });
                    await refreshPlanner(true);
                    const msg = plannerExecuting
                        ? PL("Interrupção pedida: para no próximo ponto seguro, com checkpoint salvo.",
                             "Interruption requested: it stops at the next safe point, checkpoint saved.")
                        : PL("Interrupção registada. Retome quando quiser com Executar / retomar.",
                             "Interruption recorded. Resume any time with Run / resume.");
                    plannerFeedback(msg, "success");
                    return msg;
                });
        });
        plannerSyncControls();
    }

    function wireObjetivos() {
        $("btn-goals-refresh")?.addEventListener("click", (e) => void loadObjetivos(e.currentTarget));
        $("btn-goal-create")?.addEventListener("click", (e) => void run(
            "objetivos", e.currentTarget, "Criando objetivo…", async () => {
                const titulo = $("goal-title").value.trim();
                if (!titulo) throw new Error("escreva o título do objetivo");
                await post("/goals", { titulo });
                $("goal-title").value = "";
                await loadObjetivos(null);
                return "Objetivo criado.";
            }));
        $("learning-consent")?.addEventListener("change", (e) => void run(
            "objetivos", null, "Salvando consentimento…", async () => {
                await post("/learning/consent", { ativo: e.currentTarget.checked });
                return e.currentTarget.checked
                    ? "Aprendizado ligado (só com o seu consentimento)."
                    : "Aprendizado desligado.";
            }));
        const consolidate = (dryRun) => (e) => void run(
            "objetivos", e.currentTarget,
            dryRun ? "Pré-visualizando consolidação…" : "Consolidando memórias…",
            async () => {
                const data = await post("/learning/consolidate", { dry_run: dryRun });
                const r = data.result || {};
                const box = $("result-objetivos");
                box.textContent = JSON.stringify(r, null, 2);
                box.hidden = false;
                return r.mensagem || (dryRun
                    ? "Prévia pronta. Nada foi alterado."
                    : "Consolidação concluída. O relatório permite desfazer.");
            });
        $("btn-memory-consolidate-preview")?.addEventListener("click", consolidate(true));
        $("btn-memory-consolidate")?.addEventListener("click", consolidate(false));
        const longTask = (acao) => (e) => void run(
            "objetivos", e.currentTarget,
            acao === "estado" ? "Buscando estado da loja…" : "Montando a loja local com verificação…",
            async () => {
                const data = await post("/long-task/loja-local", { acao });
                const box = $("result-objetivos");
                box.textContent = JSON.stringify(data.result || {}, null, 2);
                box.hidden = false;
                const st = (data.result || {}).status || (data.result || {}).estado || "";
                return st ? `Loja local: ${st}.` : "Loja local atualizada.";
            });
        $("btn-long-task-store")?.addEventListener("click", longTask("executar"));
        $("btn-long-task-state")?.addEventListener("click", longTask("estado"));
        wirePlanner();
        $("btn-documents-list")?.addEventListener("click", (e) => void run(
            "objetivos", e.currentTarget, "Listando documentos locais…", async () => {
                const data = await api("/documents");
                const box = $("result-objetivos");
                box.textContent = JSON.stringify(data.documentos || [], null, 2);
                box.hidden = false;
                return `${(data.documentos || []).length} documento(s) local(is). Preview em /documents/preview.`;
            }));
        $("btn-support-diagnostic")?.addEventListener("click", (e) => void run(
            "objetivos", e.currentTarget, "Gerando diagnóstico…", async () => {
                const data = await post("/support/diagnostic", {});
                const box = $("result-objetivos");
                box.textContent = data.markdown || "";
                box.hidden = false;
                return "Diagnóstico pronto para rever. Nada foi enviado.";
            }));
    }

    // ---------- Rotinas agendadas (backend) ----------
    function scheduleFromForm() {
        const kind = $("routine-schedule-kind").value;
        if (kind === "every") {
            const n = Math.max(1, parseInt($("routine-every-n").value, 10) || 0);
            return "every " + n + $("routine-every-unit").value;
        }
        const time = $("routine-time").value || "09:00";
        if (kind === "weekly") return "weekly " + $("routine-weekday").value + " " + time;
        return "daily " + time;
    }
    function describeSchedule(schedule) {
        const days = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"];
        let m = /^daily (\d{2}:\d{2})$/.exec(schedule || "");
        if (m) return "todo dia às " + m[1];
        m = /^weekly ([0-6]) (\d{2}:\d{2})$/.exec(schedule || "");
        if (m) return "toda " + days[Number(m[1])] + " às " + m[2];
        m = /^every (\d+)([mh])$/.exec(schedule || "");
        if (m) return "a cada " + m[1] + (m[2] === "h" ? " hora(s)" : " minuto(s)");
        return schedule || "";
    }
    async function loadRoutines() {
        const list = $("routines-backend-list");
        setStatus("rotinas", "Carregando rotinas…", "loading");
        try {
            const data = await api("/routines");
            const dueIds = new Set((data.due || []).map((r) => r.id));
            const routines = data.routines || [];
            list.replaceChildren();
            if (!routines.length) {
                emptyNote(list, "Nenhuma rotina agendada ainda. Crie a primeira acima.");
            }
            routines.forEach((routine) => {
                const item = el("div", "history-item");
                const main = el("div", "history-main");
                const title = el("span", "history-objective", routine.title);
                title.title = routine.objective || "";
                const meta = el("span", "history-meta",
                    describeSchedule(routine.schedule) +
                    (routine.enabled ? " · próxima: " + fmtDate(routine.next_run) : " · desativada") +
                    (dueIds.has(routine.id) ? " · VENCIDA" : ""));
                main.append(title, meta);
                item.append(main);
                item.append(actionBtn("Rodar", "Executar agora: " + routine.title,
                    () => { if (window.runMyraObjective) void window.runMyraObjective(routine.objective); }));
                if (dueIds.has(routine.id)) {
                    item.append(actionBtn("Concluir", "Marcar concluída e reagendar: " + routine.title,
                        (e) => void run("rotinas", e.currentTarget, "Concluindo…", async () => {
                            await post("/routines/" + routine.id + "/complete", {});
                            await loadRoutines();
                            return "Rotina concluída e reagendada.";
                        })));
                }
                item.append(actionBtn(routine.enabled ? "Pausar" : "Ativar",
                    (routine.enabled ? "Pausar " : "Ativar ") + routine.title,
                    (e) => void run("rotinas", e.currentTarget, "Atualizando…", async () => {
                        await post("/routines/" + routine.id + "/enabled", { enabled: !routine.enabled });
                        await loadRoutines();
                        return routine.enabled ? "Rotina pausada." : "Rotina ativada.";
                    })));
                item.append(actionBtn("Excluir", "Excluir rotina " + routine.title,
                    async (e) => {
                        if (!await myraConfirm("Excluir a rotina agendada “" + routine.title + "”?")) return;
                        void run("rotinas", e.currentTarget, "Excluindo…", async () => {
                            await post("/routines/" + routine.id + "/delete", {});
                            await loadRoutines();
                            return "Rotina excluída.";
                        });
                    }, true));
                list.appendChild(item);
            });
            setStatus("rotinas", routines.length
                ? routines.length + " rotina(s) agendada(s)" +
                  (dueIds.size ? ", " + dueIds.size + " vencida(s)." : ".")
                : "", routines.length ? "success" : "");
        } catch (err) {
            emptyNote(list, "Não consegui carregar as rotinas.");
            setStatus("rotinas", "Erro: " + err.message, "error");
        }
    }
    loaders.rotinas = loadRoutines;

    // ---------- Aprovações ----------
    async function loadApprovals(button) {
        await run("aprovacoes", button, "Carregando aprovações…", async () => {
            // Permissões permanentes (carta "Permitir sempre"): revogáveis aqui.
            try {
                const perm = await api("/permissions");
                const plist = $("permissions-list");
                if (plist) {
                    plist.replaceChildren();
                    (perm.permissions || []).forEach((item) => {
                        const row = el("div", "history-item");
                        const main = el("div", "history-main");
                        main.append(el("span", "history-objective", item.titulo));
                        main.append(el("span", "history-meta",
                            item.mode === "sempre"
                                ? "Permitido sempre — a Myra não pergunta de novo."
                                : "Pergunta com carta no chat/widget quando precisar."));
                        row.append(main);
                        const always = item.mode === "sempre";
                        row.append(actionBtn(always ? "Revogar" : "Permitir sempre",
                            item.titulo, (e) => void run("aprovacoes", e.currentTarget,
                                always ? "Revogando…" : "Permitindo…", async () => {
                                    await post("/permissions/" + item.id + "/set",
                                        { always: !always });
                                    await loadApprovals(null);
                                    return always ? "Permissão revogada." : "Permissão permanente ativada.";
                                }), always));
                        plist.appendChild(row);
                    });
                }
            } catch (_) { /* lista de aprovações segue */ }
            const data = await api("/approvals");
            const list = $("approvals-list");
            const approvals = data.approvals || [];
            list.replaceChildren();
            if (!approvals.length) emptyNote(list, "Nenhuma aprovação registrada.");
            approvals.slice(0, 20).forEach((approval) => {
                const item = el("div", "history-item");
                const main = el("div", "history-main");
                main.append(el("span", "history-objective", "#" + approval.id + " " + approval.title));
                let detail = approval.status + " · " + fmtDate(approval.created_at);
                try {
                    const payload = JSON.parse(approval.payload || "{}");
                    const keys = Object.keys(payload);
                    if (keys.length) detail += " · " + keys.map((k) => k + ": " + String(payload[k]).slice(0, 60)).join(", ");
                } catch (_) { /* payload livre */ }
                main.append(el("span", "history-meta", detail));
                item.append(main);
                if (approval.status === "pendente") {
                    const decide = (approved) => (e) => void run("aprovacoes", e.currentTarget,
                        approved ? "Aprovando…" : "Rejeitando…", async () => {
                            await post("/approvals/" + approval.id + "/decide", { approved });
                            await loadApprovals(null);
                            return approved ? "Aprovado." : "Rejeitado.";
                        });
                    item.append(actionBtn("Aprovar", "Aprovar: " + approval.title, decide(true)));
                    item.append(actionBtn("Rejeitar", "Rejeitar: " + approval.title, decide(false), true));
                }
                list.appendChild(item);
            });
            const pending = approvals.filter((a) => a.status === "pendente").length;
            return pending ? pending + " aprovação(ões) aguardando você." : "Nada aguardando aprovação.";
        });
    }
    loaders.aprovacoes = () => loadApprovals(null);

    // ---------- Desfazer ----------
    async function loadUndo(button) {
        await run("desfazer", button, "Carregando operações reversíveis…", async () => {
            const data = await api("/undo");
            const list = $("undo-list");
            const items = data.undo || [];
            list.replaceChildren();
            if (!items.length) emptyNote(list, "Nada para desfazer no momento.");
            items.slice(0, 10).forEach((item, index) => {
                const row = el("div", "history-item");
                const main = el("div", "history-main");
                let detail = item.kind;
                try {
                    const payload = JSON.parse(item.payload || "{}");
                    if (payload.caminho) detail += " · " + payload.caminho;
                } catch (_) { /* payload livre */ }
                main.append(el("span", "history-objective", detail));
                main.append(el("span", "history-meta", fmtDate(item.created_at) +
                    (index === 0 ? " · é a próxima a desfazer" : "")));
                row.append(main);
                if (index === 0) {
                    row.append(actionBtn("Desfazer", "Desfazer a última operação",
                        async (e) => {
                            if (!await myraConfirm("Desfazer a última operação (" + detail + ")?")) return;
                            void run("desfazer", e.currentTarget, "Desfazendo…", async () => {
                                const result = await post("/undo", {});
                                await loadUndo(null);
                                return result.result || "Desfeito.";
                            });
                        }));
                }
                list.appendChild(row);
            });
            return items.length ? items.length + " operação(ões) reversível(is)." : "";
        });
    }
    loaders.desfazer = () => loadUndo(null);

    // ---------- Documentos ----------
    async function searchKnowledge(button) {
        const query = $("knowledge-query").value.trim();
        if (!query) { setStatus("documentos", "Digite o que procurar nos documentos.", "error"); return; }
        await run("documentos", button, "Buscando nos documentos…", async () => {
            const data = await post("/knowledge/search", { query, limit: 10 });
            const list = $("knowledge-results");
            const results = data.results || [];
            list.replaceChildren();
            if (!results.length) emptyNote(list, "Nenhum documento encontrado para “" + query + "”.");
            results.forEach((result) => {
                const item = el("div", "history-item");
                const main = el("div", "history-main");
                main.append(el("span", "history-objective", result.fonte));
                main.append(el("span", "panel-snippet", result.trecho));
                item.append(main);
                list.appendChild(item);
            });
            return results.length ? results.length + " documento(s) encontrado(s)." : "";
        });
    }

    // ---------- Arquivo anexado (arrastar-soltar / anexar) ----------
    let attachedPath = "";
    function currentLang() {
        try { return localStorage.getItem("myra-lang") || "pt-BR"; } catch (_) { return "pt-BR"; }
    }
    function showFileResult(data) {
        const box = $("result-documentos");
        const lines = [];
        lines.push(data.arquivo + " · " + data.formato + " · " +
            data.caracteres_total + " caracteres" +
            (data.truncado ? " (texto paginado; resumo cobre o arquivo)" : ""));
        if (data.resumo) lines.push("Resumo: " + data.resumo);
        (data.avisos || []).forEach((aviso) => lines.push("Aviso: " + aviso));
        if (data.resposta && data.resposta.resposta) {
            lines.push(data.resposta.resposta);
            if ((data.resposta.fontes || []).length) {
                lines.push("Fontes: " + data.resposta.fontes.join(", "));
            }
        }
        box.textContent = lines.join("\n\n");
        box.hidden = false;
    }
    async function attachFile(file) {
        if (!file) return;
        await run("documentos", null, "Lendo " + file.name + "…", async () => {
            const buffer = await file.arrayBuffer();
            let binary = "";
            const bytes = new Uint8Array(buffer);
            for (let i = 0; i < bytes.length; i += 32768) {
                binary += String.fromCharCode.apply(null, bytes.subarray(i, i + 32768));
            }
            const data = await post("/files/upload", {
                filename: file.name, content_base64: btoa(binary),
                lang: currentLang(),
            });
            attachedPath = data.caminho || "";
            showFileResult(data);
            return data.status === "sem_texto"
                ? "Arquivo lido, mas sem texto extraível — veja o aviso."
                : "Arquivo lido: " + data.arquivo + ".";
        });
    }
    async function askAttached(button) {
        const question = $("file-question").value.trim();
        if (!attachedPath) {
            setStatus("documentos", "Anexe um arquivo primeiro.", "error");
            return;
        }
        if (!question) {
            setStatus("documentos", "Digite a pergunta sobre o arquivo.", "error");
            return;
        }
        await run("documentos", button, "Procurando a resposta no arquivo…", async () => {
            const data = await post("/files/ask", {
                caminho: attachedPath, question, lang: currentLang(),
            });
            const box = $("result-documentos");
            box.textContent = data.resposta +
                ((data.fontes || []).length ? "\n\nFontes: " + data.fontes.join(", ") : "");
            box.hidden = false;
            return "Resposta com fontes do arquivo.";
        });
    }

    // ---------- Notificações ----------
    async function loadNotifications(button) {
        await run("notificacoes", button, "Carregando notificações…", async () => {
            const data = await api("/notifications");
            const list = $("notifications-list");
            const notes = data.notifications || [];
            list.replaceChildren();
            if (!notes.length) emptyNote(list, "Sem notificações.");
            notes.slice(0, 20).forEach((note) => {
                const item = el("div", "history-item");
                const main = el("div", "history-main");
                main.append(el("span", "history-objective",
                    (note.read ? "" : "● ") + note.title));
                main.append(el("span", "history-meta",
                    (note.body ? note.body + " · " : "") + fmtDate(note.created_at) +
                    (note.read ? " · lida" : " · não lida")));
                item.append(main);
                list.appendChild(item);
            });
            const unread = notes.filter((n) => !n.read).length;
            return unread ? unread + " notificação(ões) não lida(s)." : "Tudo lido.";
        });
    }
    loaders.notificacoes = () => loadNotifications(null);

    // ---------- Backup ----------
    function backupJson() {
        const text = $("backup-text").value.trim();
        if (!text) throw new Error("exporte ou cole um backup primeiro");
        try { return JSON.parse(text); }
        catch (_) { throw new Error("o texto não é um JSON válido"); }
    }

    // ---------- Reunião ----------
    let meetingText = "";

    // ---------- Clipboard ----------
    let clipboardObjective = "";

    // ---------- Biblioteca de plugins (um clique, para leigo) ----------
    let libraryCategoriesLoaded = false;
    const CONFIG_FIELDS = {
        instagram_token: ["Token do Instagram (Meta)", "password"],
        instagram_user_id: ["ID da conta do Instagram", "text"],
        ha_url: ["Endereço do Home Assistant", "text"],
        ha_token: ["Token do Home Assistant", "password"],
    };
    function pluginLang() {
        try { return localStorage.getItem("myra-lang") || "pt-BR"; }
        catch (_) { return "pt-BR"; }
    }
    const msg = (m) => !m ? "" : (typeof m === "string" ? m
        : (pluginLang() === "en" ? (m.en || m.pt) : (m.pt || m.en)));

    async function instalarUmClique(plugin, item, button) {
        const config = {};
        item.querySelectorAll("[data-config]").forEach((input) => {
            if (input.value.trim()) config[input.dataset.config] = input.value.trim();
        });
        const caixa = item.querySelector(".plugin-progress");
        caixa.hidden = false;
        caixa.replaceChildren(el("p", "panel-snippet",
            "Instalando… a Myra cuida de tudo, sem terminal."));
        if (button) { button.disabled = true; button.setAttribute("aria-busy", "true"); }
        try {
            const data = await post("/plugins/" + encodeURIComponent(plugin.name) +
                "/install-oneclick",
                { granted_scopes: plugin.scopes, config, origem: "widget" });
            let job = data.job;
            // Acompanha passo a passo até pronto/falha (nunca finge pronto).
            for (let i = 0; i < 900 && job.estado === "instalando"; i++) {
                await new Promise((r) => setTimeout(r, 1000));
                const atual = await api("/plugins/install-jobs/" + job.id);
                job = atual.job;
                caixa.replaceChildren();
                const lista = el("ol", "plugin-steps");
                (job.passos || []).forEach((passo) => {
                    lista.append(el("li", "", msg(passo.texto)));
                });
                if (job.passo_atual) {
                    caixa.append(el("p", "panel-snippet", msg(job.passo_atual)));
                }
                caixa.append(lista);
            }
            if (job.estado === "pronto") {
                setStatus("biblioteca", plugin.title + " pronto e testado.", "success");
                await loadLibrary();
                return;
            }
            // Falha: erro simples + corrigir/tentar de novo (rollback já feito)
            caixa.replaceChildren();
            caixa.append(el("p", "panel-snippet",
                (job.estado === "precisa_voce" ? "Falta um passo seu: " : "Não deu certo: ") +
                msg(job.erro) +
                (job.rollback ? " Desfiz a instalação para não deixar nada pela metade." : "")));
            const acoes = el("div", "exec-controls");
            if (job.acao && job.acao.tipo === "abrir_url" && job.acao.url) {
                const abrir = actionBtn("Corrigir (abrir página oficial)",
                    "Abrir página oficial", () => {
                        window.open(job.acao.url, "_blank");
                    });
                acoes.append(abrir);
            }
            acoes.append(actionBtn("Tentar de novo", "Tentar instalar de novo",
                (e) => void instalarUmClique(plugin, item, e.currentTarget)));
            caixa.append(acoes);
            setStatus("biblioteca", msg(job.erro), "error");
        } catch (err) {
            caixa.replaceChildren(el("p", "panel-snippet",
                "Não consegui falar com a Myra: " + err.message));
            setStatus("biblioteca", "Erro: " + err.message, "error");
        } finally {
            if (button) { button.disabled = false; button.removeAttribute("aria-busy"); }
        }
    }

    async function loadLibrary() {
        const list = $("library-list");
        setStatus("biblioteca", "Carregando catálogo…", "loading");
        try {
            const query = $("library-search").value || "";
            const category = $("library-category").value || "";
            const data = await api("/plugins/catalog?q=" + encodeURIComponent(query) +
                "&category=" + encodeURIComponent(category));
            const catalog = data.catalog || [];
            if (!libraryCategoriesLoaded && !query && !category) {
                const select = $("library-category");
                [...new Set(catalog.map((p) => p.category))].sort().forEach((cat) => {
                    const option = el("option", "", cat);
                    option.value = cat;
                    select.appendChild(option);
                });
                libraryCategoriesLoaded = true;
            }
            list.replaceChildren();
            if (!catalog.length) emptyNote(list, "Nenhum plugin gratuito encontrado para esse filtro.");
            catalog.forEach((plugin) => {
                const item = el("div", "history-item plugin-item");
                const main = el("div", "history-main");
                const estado = plugin.pronto ? " · pronto"
                    : plugin.installed ? " · instalado, inativo" : "";
                main.append(el("span", "history-objective",
                    plugin.title + estado));
                main.append(el("span", "panel-snippet",
                    (pluginLang() === "en" && plugin.description_en)
                        ? plugin.description_en : plugin.description || ""));
                main.append(el("span", "history-meta",
                    plugin.category + " · v" + plugin.version + " · " + plugin.license +
                    " · permissões: " + plugin.scopes.join(", ")));
                // Campos de conta (só quando o plugin precisa da sua conta)
                const campos = [...new Set((plugin.precisa || [])
                    .flatMap((d) => d.campos || []))];
                if (campos.length && !plugin.pronto) {
                    const caixaConfig = el("div", "plugin-config");
                    campos.forEach((campo) => {
                        const [rotulo, tipo] = CONFIG_FIELDS[campo] || [campo, "text"];
                        const label = el("label", "set-name", rotulo);
                        const input = el("input", "routine-input");
                        input.type = tipo;
                        input.dataset.config = campo;
                        input.autocomplete = "off";
                        label.append(input);
                        caixaConfig.append(label);
                    });
                    main.append(caixaConfig);
                }
                const progresso = el("div", "plugin-progress");
                progresso.hidden = true;
                main.append(progresso);
                item.append(main);
                const actions = el("div", "panel-actions");
                if (!plugin.pronto) {
                    actions.append(actionBtn(
                        plugin.installed ? "Ativar e testar" : "Instalar com um clique",
                        "Instalar " + plugin.title + " (a Myra baixa, configura e testa)",
                        async (e) => {
                            if (!await myraConfirm("Instalar “" + plugin.title +
                                "” concedendo as permissões: " +
                                plugin.scopes.join(", ") +
                                "? A Myra baixa e configura o que faltar.")) return;
                            void instalarUmClique(plugin, item, e.currentTarget);
                        }));
                } else {
                    main.append(el("span", "plugin-ready", "✓ Pronto e testado"));
                    actions.append(actionBtn("Desativar",
                        "Desativar " + plugin.title, (e) => {
                            void run("biblioteca", e.currentTarget, "Atualizando…", async () => {
                                await post("/plugins/" + encodeURIComponent(plugin.name) + "/enabled",
                                    { enabled: false, granted_scopes: plugin.scopes });
                                await loadLibrary();
                                return plugin.title + " desativado.";
                            });
                        }));
                }
                if (plugin.installed) {
                    actions.append(actionBtn("Rollback", "Voltar à versão anterior de " + plugin.title, async (e) => {
                        if (!await myraConfirm("Fazer rollback de “" + plugin.title + "” para a versão anterior importada?")) return;
                        void run("biblioteca", e.currentTarget, "Fazendo rollback…", async () => {
                            const result = await post(
                                "/plugins/" + encodeURIComponent(plugin.name) + "/rollback", {});
                            await loadLibrary();
                            return result.result || "Rollback concluído.";
                        });
                    }));
                    actions.append(actionBtn("Desinstalar", "Desinstalar " + plugin.title, async (e) => {
                        if (!await myraConfirm("Desinstalar “" + plugin.title + "”?")) return;
                        void run("biblioteca", e.currentTarget, "Desinstalando…", async () => {
                            await post("/plugins/" + encodeURIComponent(plugin.name) + "/uninstall", {});
                            await loadLibrary();
                            return plugin.title + " desinstalado.";
                        });
                    }, true));
                }
                item.append(actions);
                list.appendChild(item);
            });
            setStatus("biblioteca", catalog.length ? catalog.length + " plugin(s) gratuito(s)." : "",
                catalog.length ? "success" : "");
        } catch (err) {
            emptyNote(list, "Não consegui carregar o catálogo.");
            setStatus("biblioteca", "Erro: " + err.message, "error");
        }
    }
    loaders.biblioteca = loadLibrary;
    window.loadLibrary = loadLibrary;

    // ---------- Conectores ----------
    const CONNECTOR_LABELS = {
        ollama: "Ollama (modelos locais)", docker: "Docker local",
        home_assistant: "Home Assistant", gmail: "Gmail", github: "GitHub público",
        rss: "RSS", wikipedia: "Wikipedia", openstreetmap: "OpenStreetMap",
        obsidian: "Notas locais / Obsidian", google_calendar_drive: "Google Calendar",
    };
    async function loadConnectors(button) {
        await run("conectores", button, "Verificando conectores…", async () => {
            const data = await api("/connectors/status");
            const list = $("connectors-list");
            list.replaceChildren();
            Object.entries(data.connectors || {}).forEach(([name, info]) => {
                const item = el("div", "history-item");
                const main = el("div", "history-main");
                main.append(el("span", "history-objective",
                    (info.conectado ? "● " : "○ ") + (CONNECTOR_LABELS[name] || name)));
                main.append(el("span", "history-meta",
                    (info.conectado ? "conectado" : "desconectado") +
                    (info.motivo ? " · " + info.motivo : "") +
                    (info.modelos !== undefined ? " · " + info.modelos + " modelo(s)" : "")));
                item.append(main);
                list.appendChild(item);
            });
            return "Estado atualizado.";
        });
    }
    loaders.conectores = async () => { await loadConnectors(null); await loadTelegramSetup(); };
    // Telegram por usuário: token local + código de pareamento.
    async function loadTelegramSetup() {
        const box = $("telegram-setup-status");
        if (!box) return;
        try {
            const d = await api("/telegram/setup");
            box.textContent = d.pareado
                ? "Bot @" + (d.bot_username || "?") + " pareado com a sua conta. Só você pode usar."
                : d.configurado
                    ? "Bot @" + (d.bot_username || "?") + " ligado, aguardando pareamento: envie o código ao bot."
                    : "Nenhum bot ainda. Crie o seu no @BotFather e cole o token.";
            box.dataset.kind = d.pareado ? "success" : "";
        } catch (err) { box.textContent = "Erro: " + err.message; box.dataset.kind = "error"; }
    }
    window.loadTelegramSetup = loadTelegramSetup;
    $("btn-telegram-save")?.addEventListener("click", (e) => {
        const token = $("telegram-token").value.trim();
        if (!token) { setStatus("conectores", "Cole o token do BotFather primeiro.", "error"); return; }
        void run("conectores", e.currentTarget, "Testando o seu bot…", async () => {
            const d = await post("/telegram/setup/token", { token });
            $("telegram-token").value = "";
            if (d.status !== "ok") throw new Error(d.erro_pt || "Token recusado.");
            const box = $("telegram-pair-result");
            box.hidden = false;
            box.textContent = "Bot @" + d.bot_username + " pronto. Abra o Telegram, fale com ele e envie este código (vale 10 minutos): " + d.codigo_pareamento;
            await loadTelegramSetup();
            return "Código de pareamento gerado.";
        });
    });
    $("btn-telegram-test")?.addEventListener("click", (e) => {
        void run("conectores", e.currentTarget, "Testando conexão…", async () => {
            const d = await post("/telegram/setup/test", {});
            if (d.status !== "ok") throw new Error(d.erro_pt || "Sem conexão.");
            await loadTelegramSetup();
            return "Conexão ok com @" + d.bot_username + (d.pareado ? " (pareado)." : " (ainda sem pareamento).");
        });
    });
    $("btn-telegram-revoke")?.addEventListener("click", async (e) => {
        if (!await myraConfirm("Revogar o bot neste computador? O token e o pareamento serão apagados.")) return;
        void run("conectores", e.currentTarget, "Revogando…", async () => {
            const d = await post("/telegram/setup/revoke", {});
            $("telegram-pair-result").hidden = true;
            await loadTelegramSetup();
            return d.result_pt || "Revogado.";
        });
    });

    function connectorResult(text) {
        const box = $("result-conectores");
        box.textContent = text;
        box.hidden = false;
    }

    // ---------- Memória ----------
    async function searchMemory(button) {
        await run("memoria", button, "Buscando na memória…", async () => {
            const data = await post("/memory/search", {
                query: $("memory-query").value.trim(),
                kind: $("memory-kind").value || null, limit: 20,
            });
            const list = $("memory-list");
            const memories = data.memories || [];
            list.replaceChildren();
            if (!memories.length) emptyNote(list, "Nada na memória para essa busca.");
            memories.forEach((memory) => {
                const item = el("div", "history-item");
                const main = el("div", "history-main");
                main.append(el("span", "history-objective",
                    "[" + memory.kind + "] " + memory.title));
                main.append(el("span", "panel-snippet", memory.content));
                main.append(el("span", "history-meta", fmtDate(memory.updated_at || memory.created_at)));
                item.append(main);
                list.appendChild(item);
            });
            return memories.length ? memories.length + " memória(s) encontrada(s)." : "";
        });
    }
    loaders.memoria = () => searchMemory(null);

    // ---------- Saúde ----------
    async function loadHealth(button) {
        const list = $("health-list");
        if (button) button.disabled = true;
        setStatus("saude", "Verificando modelos, Remira, Telegram e acesso remoto…", "loading");
        const checks = [
            ["Modelos", () => post("/models/status", {}), (d) =>
                "configurados: " + (d.configurados || []).join(", ") +
                " · recomendado: " + (d.recomendado || "-") +
                ((d.stats || []).length
                    ? " · " + d.stats.map((s) => s.model + ": " + s.calls + " chamada(s), " +
                        (s.latencia_media ?? "-") + "s médios, " + s.failures + " falha(s)").join("; ")
                    : " · sem medições ainda")],
            ["Remira (voz)", () => api("/remira/status"), (d) =>
                "modelo " + d.model + " · STT/TTS no widget"],
            ["Telegram", () => api("/telegram/status"), (d) =>
                JSON.stringify(d).slice(0, 160)],
            ["Acesso remoto", () => api("/remote_access/status"), (d) =>
                JSON.stringify(d).slice(0, 160)],
        ];
        list.replaceChildren();
        let failures = 0;
        for (const [label, load, describe] of checks) {
            const item = el("div", "history-item");
            const main = el("div", "history-main");
            main.append(el("span", "history-objective", label));
            const meta = el("span", "history-meta", "verificando…");
            main.append(meta);
            item.append(main);
            list.appendChild(item);
            try {
                meta.textContent = describe(await load());
            } catch (err) {
                failures += 1;
                meta.textContent = "indisponível: " + err.message;
            }
        }
        if (button) button.disabled = false;
        setStatus("saude", failures
            ? failures + " item(ns) indisponível(is) — veja o motivo acima."
            : "Tudo respondendo.", failures ? "error" : "success");
    }
    loaders.saude = () => loadHealth(null);

    // ---------- Timeline ----------
    async function loadTimeline(button) {
        const taskId = $("timeline-task-id").value.trim();
        if (!taskId) { setStatus("timeline", "Informe o ID da tarefa ou use “Tarefa atual”.", "error"); return; }
        await run("timeline", button, "Buscando a timeline…", async () => {
            const data = await api("/task_timeline/" + encodeURIComponent(taskId));
            const timeline = data.timeline || {};
            const list = $("timeline-result");
            list.replaceChildren();
            const head = el("div", "history-item");
            const headMain = el("div", "history-main");
            headMain.append(el("span", "history-objective", timeline.objetivo || taskId));
            headMain.append(el("span", "history-meta",
                "estado: " + (timeline.estado || "-") +
                (timeline.resultado_final ? " · resultado: " + String(timeline.resultado_final).slice(0, 120) : "") +
                (timeline.erro ? " · erro: " + String(timeline.erro).slice(0, 120) : "")));
            head.append(headMain);
            list.append(head);
            const steps = timeline.passos || [];
            if (!steps.length) emptyNote(list, "Sem passos registrados para esta tarefa.");
            steps.forEach((step) => {
                const item = el("div", "history-item");
                const main = el("div", "history-main");
                main.append(el("span", "history-objective",
                    (step.ok === false ? "✕ " : "✓ ") + (step.ferramenta || "passo " + step.passo)));
                const detail = step.erro || step.motivo || step.resultado || "";
                if (detail) main.append(el("span", "panel-snippet", String(detail).slice(0, 200)));
                item.append(main);
                list.appendChild(item);
            });
            return steps.length + " passo(s) na timeline.";
        });
    }

    // ---------- Ligações ----------
    window.addEventListener("DOMContentLoaded", () => {
        document.querySelectorAll(".panel-tab").forEach((tab) => {
            tab.addEventListener("click", () => showPanel(tab.dataset.panel, false));
        });
        // Teclado: setas navegam entre as abas de funções.
        const nav = document.querySelector(".panel-nav");
        if (nav) nav.addEventListener("keydown", (e) => {
            if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
            const tabs = [...document.querySelectorAll(".panel-tab")];
            const index = tabs.indexOf(document.activeElement);
            if (index < 0) return;
            e.preventDefault();
            const next = tabs[(index + (e.key === "ArrowRight" ? 1 : -1) + tabs.length) % tabs.length];
            next.focus();
            showPanel(next.dataset.panel, false);
        });


        const kindSelect = $("routine-schedule-kind");
        const syncScheduleFields = () => {
            $("routine-weekday-wrap").hidden = kindSelect.value !== "weekly";
            $("routine-time-wrap").hidden = kindSelect.value === "every";
            $("routine-every-wrap").hidden = kindSelect.value !== "every";
        };
        kindSelect?.addEventListener("change", syncScheduleFields);
        syncScheduleFields();

        $("btn-save-routine")?.addEventListener("click", (e) => {
            const title = $("routine-name").value.trim();
            const objective = $("routine-objective").value.trim();
            if (!title || !objective) {
                setStatus("rotinas", "Preencha o nome e a instrução da rotina.", "error");
                return;
            }
            void run("rotinas", e.currentTarget, "Salvando rotina agendada…", async () => {
                const data = await post("/routines",
                    { title, objective, schedule: scheduleFromForm() });
                $("routine-name").value = "";
                $("routine-objective").value = "";
                await loadRoutines();
                return "Rotina agendada: " + describeSchedule(data.routine.schedule) +
                    ", próxima em " + fmtDate(data.routine.next_run) + ".";
            });
        });
        $("btn-save-local-routine")?.addEventListener("click", () => {
            // Atalho local antigo, preservado: mesma chave e mesmo formato.
            const name = $("routine-name").value.trim();
            const objective = $("routine-objective").value.trim();
            if (!name || !objective) {
                setStatus("rotinas", "Preencha o nome e a instrução da rotina.", "error");
                return;
            }
            let routines = [];
            try { routines = JSON.parse(localStorage.getItem("myra-routines-v1") || "[]"); } catch (_) {}
            if (!Array.isArray(routines)) routines = [];
            if (routines.length >= 20) {
                setStatus("rotinas", "Limite de 20 atalhos locais. Remova um antigo para adicionar outro.", "error");
                return;
            }
            routines.push({ name: name.slice(0, 48), objective: objective.slice(0, 1200) });
            localStorage.setItem("myra-routines-v1", JSON.stringify(routines));
            $("routine-name").value = "";
            $("routine-objective").value = "";
            if (window.renderRoutines) window.renderRoutines();
            setStatus("rotinas", "Atalho local salvo neste widget.", "success");
        });

        $("btn-refresh-approvals")?.addEventListener("click", (e) => void loadApprovals(e.currentTarget));
        $("btn-refresh-undo")?.addEventListener("click", (e) => void loadUndo(e.currentTarget));
        $("btn-knowledge-search")?.addEventListener("click", (e) => void searchKnowledge(e.currentTarget));
        $("btn-file-ask")?.addEventListener("click", (e) => void askAttached(e.currentTarget));
        $("file-question")?.addEventListener("keydown", (e) => {
            if (e.key === "Enter") { e.preventDefault(); void askAttached($("btn-file-ask")); }
        });
        const dropzone = $("file-dropzone");
        if (dropzone) {
            dropzone.addEventListener("click", () => $("file-attach")?.click());
            dropzone.addEventListener("keydown", (e) => {
                if (e.key === "Enter" || e.key === " ") {
                    e.preventDefault(); $("file-attach")?.click();
                }
            });
            ["dragenter", "dragover"].forEach((name) =>
                dropzone.addEventListener(name, (e) => {
                    e.preventDefault(); dropzone.classList.add("dragover");
                }));
            ["dragleave", "drop"].forEach((name) =>
                dropzone.addEventListener(name, (e) => {
                    e.preventDefault(); dropzone.classList.remove("dragover");
                }));
            dropzone.addEventListener("drop", (e) => {
                const file = e.dataTransfer && e.dataTransfer.files &&
                    e.dataTransfer.files[0];
                void attachFile(file);
            });
        }
        $("file-attach")?.addEventListener("change", (e) => {
            void attachFile(e.target.files && e.target.files[0]);
            e.target.value = "";
        });
        $("knowledge-query")?.addEventListener("keydown", (e) => {
            if (e.key === "Enter") { e.preventDefault(); void searchKnowledge($("btn-knowledge-search")); }
        });
        $("btn-refresh-notifications")?.addEventListener("click", (e) => void loadNotifications(e.currentTarget));
        $("btn-read-notifications")?.addEventListener("click", (e) =>
            void run("notificacoes", e.currentTarget, "Marcando como lidas…", async () => {
                await post("/notifications/read", {});
                await loadNotifications(null);
                return "Notificações marcadas como lidas.";
            }));

        $("btn-backup-export")?.addEventListener("click", (e) =>
            void run("backup", e.currentTarget, "Exportando backup (sem segredos)…", async () => {
                const data = await post("/backup/export", {});
                $("backup-text").value = JSON.stringify(data.backup, null, 2);
                const counts = data.backup || {};
                return "Backup pronto: " + (counts.routines || []).length + " rotina(s), " +
                    (counts.memories || []).length + " memória(s), " +
                    (counts.plugins || []).length + " plugin(s). Copie ou baixe o arquivo.";
            }));
        $("btn-backup-copy")?.addEventListener("click", () => {
            if (!$("backup-text").value.trim()) {
                setStatus("backup", "Exporte ou cole um backup primeiro.", "error"); return;
            }
            void copyText($("backup-text").value, "backup");
        });
        $("btn-backup-download")?.addEventListener("click", () => {
            const text = $("backup-text").value.trim();
            if (!text) { setStatus("backup", "Exporte ou cole um backup primeiro.", "error"); return; }
            const url = URL.createObjectURL(new Blob([text], { type: "application/json" }));
            const link = document.createElement("a");
            link.href = url;
            link.download = "myra-backup.json";
            link.click();
            setTimeout(() => URL.revokeObjectURL(url), 1000);
            setStatus("backup", "Download iniciado (myra-backup.json). Se o widget bloquear downloads, use Copiar.", "success");
        });
        $("backup-file")?.addEventListener("change", async (e) => {
            const file = e.target.files && e.target.files[0];
            if (!file) return;
            try {
                $("backup-text").value = await file.text();
                setStatus("backup", "Arquivo carregado. Confira e toque em Importar.", "success");
            } catch (_) {
                setStatus("backup", "Erro: não consegui ler o arquivo.", "error");
            }
        });
        $("btn-backup-import")?.addEventListener("click", async (e) => {
            let backup;
            try { backup = backupJson(); }
            catch (err) { setStatus("backup", "Erro: " + err.message, "error"); return; }
            if (!await myraConfirm("Importar este backup? Rotinas, notificações e plugins dele serão adicionados.")) return;
            void run("backup", e.currentTarget, "Importando backup…", async () => {
                const data = await post("/backup/import", { backup });
                const imported = data.imported || {};
                loadedOnce.delete("rotinas");
                loadedOnce.delete("notificacoes");
                loadedOnce.delete("biblioteca");
                return "Importado: " + (imported.routines || 0) + " rotina(s), " +
                    (imported.notifications || 0) + " notificação(ões), " +
                    (imported.plugins || 0) + " plugin(s).";
            });
        });

        $("btn-meeting-notes")?.addEventListener("click", (e) => {
            const transcript = $("meeting-transcript").value.trim();
            if (!transcript) { setStatus("reuniao", "Cole a transcrição da reunião primeiro.", "error"); return; }
            void run("reuniao", e.currentTarget, "Gerando notas da reunião…", async () => {
                const data = await post("/meeting/notes",
                    { transcript, save: $("meeting-save").checked });
                meetingText = "Resumo: " + (data.resumo || "") +
                    ((data.acoes || []).length
                        ? "\nAções:\n" + data.acoes.map((a) => "- " + a).join("\n")
                        : "\nAções: nenhuma detectada.");
                const box = $("result-reuniao");
                box.textContent = meetingText;
                box.hidden = false;
                $("btn-meeting-copy").hidden = false;
                return "Notas geradas a partir de " + (data.frases || 0) + " frase(s)" +
                    ($("meeting-save").checked ? " e resumo salvo na memória." : ".");
            });
        });
        $("btn-meeting-copy")?.addEventListener("click", () => void copyText(meetingText, "reuniao"));

        $("btn-clipboard-paste")?.addEventListener("click", async (e) => {
            await run("clipboard", e.currentTarget, "Lendo a área de transferência…", async () => {
                if (!navigator.clipboard?.readText) {
                    throw new Error("leitura da área de transferência indisponível neste WebView — cole o texto manualmente (Ctrl+V)");
                }
                const text = await navigator.clipboard.readText();
                if (!text) throw new Error("a área de transferência está vazia");
                $("clipboard-text").value = text;
                return "Texto colado.";
            });
        });
        $("btn-clipboard-transform")?.addEventListener("click", (e) => {
            const text = $("clipboard-text").value.trim();
            if (!text) { setStatus("clipboard", "Cole um texto primeiro.", "error"); return; }
            void run("clipboard", e.currentTarget, "Transformando o texto…", async () => {
                const data = await post("/clipboard/transform",
                    { text, action: $("clipboard-action").value });
                $("clipboard-result").value = data.resultado || "";
                clipboardObjective = data.criar_tarefa ? (data.objetivo || "") : "";
                $("btn-clipboard-run").hidden = !clipboardObjective;
                return clipboardObjective
                    ? "Pronto. Você pode executar isso como tarefa."
                    : "Texto transformado.";
            });
        });
        $("btn-clipboard-copy")?.addEventListener("click", () => {
            if (!$("clipboard-result").value) {
                setStatus("clipboard", "Transforme um texto primeiro.", "error"); return;
            }
            void copyText($("clipboard-result").value, "clipboard");
        });
        $("btn-clipboard-run")?.addEventListener("click", () => {
            if (clipboardObjective && window.runMyraObjective) {
                void window.runMyraObjective(clipboardObjective);
            }
        });

        const screenConfirm = $("screen-confirm");
        screenConfirm?.addEventListener("change", () => {
            $("btn-screen-context").disabled = !screenConfirm.checked;
        });
        $("btn-screen-context")?.addEventListener("click", (e) => {
            if (!screenConfirm.checked) return;
            void run("tela", e.currentTarget, "Capturando e descrevendo a tela…", async () => {
                // run() reabilita o botão no fim; o handler abaixo re-desabilita.
                const data = await post("/screen_context", {
                    confirm: true,
                    pergunta: $("screen-question").value.trim() || undefined,
                });
                const box = $("result-tela");
                box.textContent = data.result || data.descricao || "Sem descrição retornada.";
                box.hidden = false;
                screenConfirm.checked = false;
                $("btn-screen-context").disabled = true;
                return "Tela descrita. A confirmação foi consumida: confirme de novo para outro olhar.";
            }).then(() => { $("btn-screen-context").disabled = !screenConfirm.checked; });
        });

        let libraryTimer = null;
        $("library-search")?.addEventListener("input", () => {
            clearTimeout(libraryTimer);
            libraryTimer = setTimeout(() => void loadLibrary(), 300);
        });
        $("library-category")?.addEventListener("change", () => void loadLibrary());
        $("btn-plugin-import")?.addEventListener("click", async (e) => {
            const path = $("plugin-import-path").value.trim();
            if (!path) { setStatus("biblioteca", "Informe o caminho da pasta ou do .zip do plugin.", "error"); return; }
            const scopes = [...document.querySelectorAll(".plugin-scope:checked")].map((c) => c.value);
            if (!await myraConfirm("Importar o plugin de “" + path + "” concedendo os escopos: " +
                (scopes.join(", ") || "nenhum") + "? O código não será executado na importação.")) return;
            void run("biblioteca", e.currentTarget, "Importando plugin (sem executar código)…", async () => {
                const data = await post("/plugins/import", { path, granted_scopes: scopes });
                await loadLibrary();
                return "Plugin " + data.plugin.name + " importado e inativo. Ative na lista quando quiser" +
                    (data.plugin.rollback_disponivel ? " (rollback da versão anterior disponível)." : ".");
            });
        });

        $("btn-refresh-connectors")?.addEventListener("click", (e) => void loadConnectors(e.currentTarget));
        const connectorQuery = () => $("connector-query").value.trim();
        $("btn-connector-rss")?.addEventListener("click", (e) => {
            if (!connectorQuery()) { setStatus("conectores", "Informe a URL do feed RSS.", "error"); return; }
            void run("conectores", e.currentTarget, "Lendo o feed RSS…", async () => {
                const data = await post("/connectors/rss", { url: connectorQuery(), limit: 10 });
                connectorResult((data.items || []).length
                    ? data.items.map((i) => "• " + i.titulo + (i.link ? "\n  " + i.link : "")).join("\n")
                    : "Feed sem itens.");
                return (data.items || []).length + " item(ns) do feed.";
            });
        });
        $("btn-connector-wikipedia")?.addEventListener("click", (e) => {
            if (!connectorQuery()) { setStatus("conectores", "Informe o termo para a Wikipedia.", "error"); return; }
            void run("conectores", e.currentTarget, "Consultando a Wikipedia…", async () => {
                const data = await post("/connectors/wikipedia", { title: connectorQuery(), lang: "pt" });
                connectorResult((data.titulo || "") + "\n" + (data.resumo || "Sem resumo.") +
                    (data.url ? "\n" + data.url : ""));
                return "Resumo da Wikipedia carregado.";
            });
        });
        $("btn-connector-osm")?.addEventListener("click", (e) => {
            if (!connectorQuery()) { setStatus("conectores", "Informe o lugar para buscar no mapa.", "error"); return; }
            void run("conectores", e.currentTarget, "Buscando no OpenStreetMap…", async () => {
                const data = await post("/connectors/osm", { query: connectorQuery() });
                connectorResult((data.results || []).length
                    ? data.results.map((r) => "• " + r.nome + " (" + r.lat + ", " + r.lon + ")").join("\n")
                    : "Nenhum lugar encontrado.");
                return (data.results || []).length + " lugar(es) encontrado(s).";
            });
        });
        $("btn-ollama-models")?.addEventListener("click", (e) =>
            void run("conectores", e.currentTarget, "Listando modelos do Ollama…", async () => {
                const data = await api("/ollama/models");
                connectorResult((data.models || []).length
                    ? data.models.map((m) => "• " + m.nome +
                        (m.tamanho ? " (" + Math.round(m.tamanho / 1e9 * 10) / 10 + " GB)" : "")).join("\n")
                    : "Nenhum modelo baixado no Ollama ainda.");
                return (data.models || []).length + " modelo(s) local(is).";
            }));
        $("btn-ollama-pull")?.addEventListener("click", async (e) => {
            const model = $("ollama-model").value.trim();
            if (!model) { setStatus("conectores", "Informe o nome do modelo para baixar.", "error"); return; }
            if (!await myraConfirm("Baixar o modelo gratuito “" + model + "” pelo Ollama? Pode levar minutos e ocupar GBs.")) return;
            void run("conectores", e.currentTarget,
                "Baixando " + model + "… pode levar minutos; não feche o widget.", async () => {
                    const data = await post("/ollama/pull", { model });
                    connectorResult("Modelo " + data.modelo + ": " + data.status);
                    return "Download concluído: " + model + ".";
                });
        });

        $("btn-memory-search")?.addEventListener("click", (e) => void searchMemory(e.currentTarget));
        $("memory-query")?.addEventListener("keydown", (e) => {
            if (e.key === "Enter") { e.preventDefault(); void searchMemory($("btn-memory-search")); }
        });
        $("btn-memory-remember")?.addEventListener("click", (e) => {
            const title = $("memory-new-title").value.trim();
            const content = $("memory-new-content").value.trim();
            if (!title || !content) {
                setStatus("memoria", "Preencha o título e o que a Myra deve lembrar.", "error");
                return;
            }
            void run("memoria", e.currentTarget, "Guardando na memória…", async () => {
                await post("/memory/remember", {
                    kind: $("memory-new-kind").value, title, content, source: "widget",
                });
                $("memory-new-title").value = "";
                $("memory-new-content").value = "";
                await searchMemory(null);
                return "Guardado na memória.";
            });
        });

        $("btn-refresh-health")?.addEventListener("click", (e) => void loadHealth(e.currentTarget));
        $("btn-timeline-search")?.addEventListener("click", (e) => void loadTimeline(e.currentTarget));
        $("timeline-task-id")?.addEventListener("keydown", (e) => {
            if (e.key === "Enter") { e.preventDefault(); void loadTimeline($("btn-timeline-search")); }
        });
        $("btn-timeline-current")?.addEventListener("click", () => {
            const current = window.__ultimoStatus && window.__ultimoStatus.task_id;
            if (current) {
                $("timeline-task-id").value = current;
                void loadTimeline($("btn-timeline-search"));
            } else {
                setStatus("timeline", "Nenhuma tarefa atual registrada neste widget.", "error");
            }
        });

        // Ao abrir as configurações, carrega o painel visível uma vez.
        const island = document.getElementById("island");
        if (island && window.MutationObserver) {
            new MutationObserver(() => {
                if (!island.classList.contains("settings")) return;
                const active = document.querySelector(".panel-tab.active");
                if (active) showPanel(active.dataset.panel, false);
            }).observe(island, { attributes: true, attributeFilter: ["class"] });
        }
        // Restaura o último painel usado.
        // Resumo diario saiu do widget: painel guardado antigo
        // ("resumo") cai para Rotinas, nunca num painel inexistente.
        let saved = "rotinas";
        try { saved = localStorage.getItem("myra-panel") || "rotinas"; } catch (_) {}
        if (!$("panel-" + saved)) saved = "rotinas";
        showPanel(saved, false);
    });
})();
