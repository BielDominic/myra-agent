// ============================================================
// MYRA Widget — execução em tempo real (fonte única do backend)
// SSE com reconexão + replay por seq, polling de reconciliação.
// Regra de ouro: o widget NUNCA finaliza uma tarefa sozinho —
// concluída/falhou/cancelada só aparecem quando o backend diz.
// Não toca no Orb (myra-orb), no olho nem no overlay.
// ============================================================
(function () {
    "use strict";
    const API = "http://127.0.0.1:8000";
    const $ = (id) => document.getElementById(id);
    const lang = () => {
        try { return localStorage.getItem("myra-lang") || "pt-BR"; }
        catch (_) { return "pt-BR"; }
    };
    const L = (pt, en) => (lang() === "en" ? en : pt);

    const FASES = {
        recebida: ["Recebida", "Received"],
        planejando: ["Planejando", "Planning"],
        executando: ["Executando", "Running"],
        aguardando_aprovacao: ["Aguardando sua aprovação", "Waiting for your approval"],
        aguardando_resposta: ["Aguardando sua resposta", "Waiting for your reply"],
        pausada: ["Pausada", "Paused"],
        concluida: ["Concluída", "Done"],
        falhou: ["Falhou", "Failed"],
        cancelada: ["Cancelada", "Cancelled"],
    };
    const ORIGENS = {
        chat: ["Chat", "Chat"], telegram: ["Telegram", "Telegram"],
        voz: ["Voz", "Voice"], widget: ["Widget", "Widget"],
        remoto: ["Remoto", "Remote"], rotina: ["Rotina", "Routine"],
        sistema: ["Myra", "Myra"],
    };
    const CONTROLES = {
        aprovar: ["Aprovar", "Approve"], recusar: ["Recusar", "Reject"],
        pausar: ["Pausar", "Pause"], continuar: ["Continuar", "Continue"],
        parar: ["Parar", "Stop"], cancelar: ["Cancelar", "Cancel"],
        responder: ["Responder", "Reply"], desfazer: ["Desfazer", "Undo"],
        repetir: ["Repetir", "Repeat"], copiar: ["Copiar", "Copy"],
        dispensar: ["Fechar", "Close"],
    };
    const DESTRUTIVOS = new Set(["cancelar", "parar", "recusar", "desfazer"]);

    let ultimoSeq = 0;
    let snapshotAtual = null;
    let conectado = false;
    let tentativa = 0;
    const pendentes = new Set(); // controles aguardando o backend

    async function api(path, options) {
        if (typeof window.myraAuthFetch !== "function") {
            throw new Error(L("autenticação local indisponível",
                              "local authentication unavailable"));
        }
        const response = await window.myraAuthFetch(API + path, options || {});
        let data = {};
        try { data = await response.json(); } catch (_) { /* vazio */ }
        if (!response.ok || data.status === "erro") {
            throw new Error(data.result || ("HTTP " + response.status));
        }
        return data;
    }
    const post = (path, body) => api(path, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body || {}),
    });

    function setConexao(estado) {
        conectado = estado === "conectado";
        const el = $("exec-connection");
        if (!el) return;
        el.dataset.state = estado;
        el.textContent = estado === "conectado"
            ? L("Ao vivo", "Live")
            : estado === "reconectando"
                ? L("Reconectando… mostrando o último estado confirmado",
                    "Reconnecting… showing last confirmed state")
                : L("Sem ligação com a Myra", "Not connected to Myra");
    }

    // ---------- render (só a partir do snapshot do backend) ----------
    function faseLabel(task) {
        const par = FASES[task.fase] || [task.fase || "", task.fase || ""];
        let texto = L(par[0], par[1]);
        if (task.fase === "executando" && task.passo_num) {
            texto += " · " + L("passo ", "step ") + task.passo_num +
                (task.passo_total ? "/" + task.passo_total : "");
        }
        if (task.cancelamento_solicitado && !task.terminal) {
            texto = L("Cancelando…", "Cancelling…");
        }
        return texto;
    }

    function renderControles(container, task) {
        container.replaceChildren();
        (task.controles || []).forEach((acao) => {
            if (acao === "responder") return; // tem formulário próprio
            const btn = document.createElement("button");
            btn.type = "button";
            btn.className = "exec-control" +
                (DESTRUTIVOS.has(acao) ? " exec-danger" : "") +
                (acao === "aprovar" ? " exec-primary" : "");
            const par = CONTROLES[acao] || [acao, acao];
            btn.textContent = L(par[0], par[1]);
            btn.dataset.acao = acao;
            btn.dataset.taskId = task.task_id;
            const chave = task.task_id + ":" + acao;
            if (pendentes.has(chave)) {
                btn.disabled = true;
                btn.setAttribute("aria-busy", "true");
                btn.textContent += "…";
            }
            btn.addEventListener("click", () => void controlar(task, acao, btn));
            container.appendChild(btn);
        });
    }

    function render(snapshot) {
        if (!snapshot) return;
        // Nunca voltar no tempo: snapshot antigo não sobrescreve o novo.
        // Excecao: backend reiniciado zera o seq; snapshot mais novo no
        // relogio (atualizado_em) vence, senao o widget fica preso na
        // resposta antiga ignorando tudo (foto 0.26.49).
        if (typeof snapshot.seq === "number" && snapshot.seq < ultimoSeq
                && !((snapshot.atualizado_em || 0)
                    > ((snapshotAtual || {}).atualizado_em || 0))) return;
        if (typeof snapshot.seq === "number") ultimoSeq = snapshot.seq;
        snapshotAtual = snapshot;
        window.__ultimoStatus = snapshot;
        if (snapshot.objetivo) window.__ultimoObjetivo = snapshot.objetivo;

        const tarefas = snapshot.tarefas || [];
        const destaque = tarefas.find((t) => t.task_id === snapshot.task_id) ||
            tarefas[0] || null;
        // Streaming da resposta gera snapshots a cada ~80ms: reconstruir
        // lista/controles/pergunta a cada um travava o widget. Só
        // reconstrói quando a estrutura muda (fase/controles/pergunta);
        // o texto parcial é tratado por myraRenderExecucao.
        const assinatura = JSON.stringify(tarefas.slice(0, 6).map((t) => [
            t.task_id, t.fase, t.objetivo, t.controles, t.pergunta,
            t.passo_num, t.passo_total, t.cancelamento_solicitado]));
        const estruturaMudou = assinatura !== render._assinatura;
        render._assinatura = assinatura;

        // Lista de tarefas (várias ao mesmo tempo, com origem e fase)
        const lista = $("exec-tasks");
        if (lista && estruturaMudou) {
            lista.replaceChildren();
            tarefas.slice(0, 6).forEach((task) => {
                const item = document.createElement("div");
                item.className = "exec-task" +
                    (destaque && task.task_id === destaque.task_id ? " atual" : "");
                const titulo = document.createElement("span");
                titulo.className = "exec-task-title";
                titulo.textContent = task.objetivo || task.task_id;
                titulo.title = titulo.textContent;
                const meta = document.createElement("span");
                meta.className = "exec-task-meta";
                const origem = ORIGENS[task.origem] || [task.origem, task.origem];
                meta.textContent = faseLabel(task) + " · " +
                    L(origem[0], origem[1]) +
                    (task.criado_em ? " · " + new Date(task.criado_em * 1000)
                        .toLocaleTimeString(lang(), { hour: "2-digit", minute: "2-digit" }) : "");
                const controles = document.createElement("div");
                controles.className = "exec-controls";
                renderControles(controles, task);
                item.append(titulo, meta, controles);
                lista.appendChild(item);
            });
            lista.hidden = !tarefas.length;
            const vazio = $("exec-empty");
            if (vazio) vazio.hidden = !!tarefas.length;
        }

        // Pergunta/aprovação pendente da tarefa em destaque
        const pendente = $("exec-pending");
        if (pendente && destaque && estruturaMudou) {
            const aguardando = ["aguardando_aprovacao", "aguardando_resposta"]
                .includes(destaque.fase);
            pendente.hidden = !aguardando;
            if (aguardando) {
                $("exec-question").textContent = destaque.pergunta ||
                    L("A Myra aguarda você.", "Myra is waiting for you.");
                const form = $("exec-answer-form");
                form.hidden = destaque.fase !== "aguardando_resposta";
                form.dataset.taskId = destaque.task_id;
                renderControles($("exec-pending-controls"), destaque);
            }
        } else if (pendente && estruturaMudou) {
            pendente.hidden = true;
        }
        // Mesma pendência no cartão expandido (aprovar sem abrir settings)
        const runningPending = $("running-pending");
        if (runningPending && estruturaMudou) {
            const aguardando = destaque &&
                ["aguardando_aprovacao", "aguardando_resposta"].includes(destaque.fase);
            runningPending.hidden = !aguardando;
            if (aguardando) {
                $("running-question").textContent = destaque.pergunta ||
                    L("A Myra aguarda você.", "Myra is waiting for you.");
                const form = $("running-answer-form");
                if (form) {
                    form.hidden = destaque.fase !== "aguardando_resposta";
                    form.dataset.taskId = destaque.task_id;
                }
                renderControles($("running-controls"), destaque);
                const sug = $("running-reply-suggestions");
                if (sug && window.MyraReplySuggestions) {
                    const sig = destaque.task_id + "|" + destaque.fase + "|" + (destaque.pergunta || "");
                    if (sug.dataset.sig !== sig) {
                        sug.dataset.sig = sig;
                        window.MyraReplySuggestions.render(sug, destaque.pergunta || "", {
                            lang: document.documentElement.lang,
                            onSend: async (v) => {
                                const data = await post("/tasks/" +
                                    encodeURIComponent(destaque.task_id) + "/control",
                                    { acao: "responder", resposta: v });
                                if (data.snapshot) render(data.snapshot);
                            },
                            // aguardando_resposta já tem campo livre próprio
                            // (running-answer): combina nele, sem duplicar.
                            // aguardando_aprovacao ganha o campo do componente.
                            externalInput: destaque.fase === "aguardando_resposta" ? $("running-answer") : null,
                            freeOnly: destaque.fase === "aguardando_aprovacao",
                        });
                    }
                }
            }
        }

        // Compacto: aprovacao/pergunta vira balao fora da pilula com
        // Aprovar/Recusar reais (sem hover); completo mostra o cartao.
        if (window.myraCompactBalloon) {
            const aguardando = destaque &&
                ["aguardando_aprovacao", "aguardando_resposta"].includes(destaque.fase);
            if (aguardando) window.myraCompactBalloon({
                kind: "aprovacao", destino: "running", task: destaque,
                texto: (destaque.fase === "aguardando_aprovacao"
                    ? L("Preciso da sua aprovação: ", "I need your approval: ")
                    : L("Preciso da sua resposta: ", "I need your reply: "))
                    + (destaque.pergunta || destaque.objetivo || "") });
            else if (destaque && !["concluida", "falhou"].includes(destaque.fase))
                window.myraCompactBalloon(null);
        }
        // Cartão principal segue a fase real (sem inventar fim)
        if (typeof window.myraRenderExecucao === "function") {
            window.myraRenderExecucao(snapshot, destaque);
        }
    }

    async function controlar(task, acao, btn, opcoes) {
        if (DESTRUTIVOS.has(acao) && !(opcoes && opcoes.semConfirmacao) && !await myraConfirm(
                L("Tem certeza? ", "Are you sure? ") +
                (CONTROLES[acao] ? L(CONTROLES[acao][0], CONTROLES[acao][1]) : acao) +
                " — " + (task.objetivo || ""))) {
            return;
        }
        const chave = task.task_id + ":" + acao;
        pendentes.add(chave);
        if (btn) { btn.disabled = true; btn.setAttribute("aria-busy", "true"); }
        const feedback = $("exec-feedback");
        if (feedback) {
            feedback.textContent = L("Enviando…", "Sending…");
            feedback.dataset.kind = "loading";
        }
        try {
            if (acao === "copiar") {
                const texto = task.resultado || task.erro || "";
                if (window.__TAURI__?.clipboardManager?.writeText) {
                    await window.__TAURI__.clipboardManager.writeText(texto);
                } else {
                    await navigator.clipboard.writeText(texto);
                }
                if (feedback) {
                    feedback.textContent = L("Copiado.", "Copied.");
                    feedback.dataset.kind = "success";
                }
                return;
            }
            const data = await post(
                "/tasks/" + encodeURIComponent(task.task_id) + "/control",
                { acao, origem: "widget" });
            if (data.snapshot) render(data.snapshot);
            if (feedback) {
                feedback.textContent = data.result || L("Feito.", "Done.");
                feedback.dataset.kind = "success";
            }
            void reconciliar();
        } catch (err) {
            if (feedback) {
                feedback.textContent = L("Não consegui: ", "Could not: ") +
                    err.message;
                feedback.dataset.kind = "error";
            }
            void reconciliar(); // volta à verdade do backend
        } finally {
            pendentes.delete(chave);
            if (snapshotAtual) render(snapshotAtual);
        }
    }

    // Carta de permissão no widget: mesma fonte do chat. Expandido
    // mostra Permitir uma vez / sempre / Recusar; compacto avisa no
    // balão (uma vez/recusar ali, sempre em Detalhes).
    async function decidirPermissao(card, decision) {
        const data = await post("/permissions/" +
            encodeURIComponent(card.id) + "/decide", { decision });
        await refreshPermissionCard();
        return data;
    }
    async function refreshPermissionCard() {
        try {
            const data = await api("/permissions");
            const card = (data.pending || [])[0] || null;
            const host = $("permission-card");
            if (!card) {
                if (host) { host.hidden = true; host.replaceChildren(); delete host.dataset.sig; }
                if (window.myraCompactBalloon) window.myraCompactBalloon(null);
                return;
            }
            if (window.myraCompactBalloon) window.myraCompactBalloon({
                kind: "permissao", destino: "running",
                texto: L("Preciso da sua permissão: ", "I need your permission: ") +
                    (card.titulo || ""),
                onDecide: (decision) => decidirPermissao(card, decision),
            });
            if (!host) return;
            const sig = card.id + "|" + card.status;
            if (host.dataset.sig === sig && !host.hidden) return;
            host.dataset.sig = sig;
            host.hidden = false;
            host.replaceChildren();
            const title = document.createElement("p");
            title.className = "exec-question";
            title.textContent = L("Permissão necessária: ", "Permission needed: ") +
                (card.titulo || "");
            const detail = document.createElement("p");
            detail.textContent = card.descricao || "";
            const controls = document.createElement("div");
            controls.className = "exec-controls";
            if (card.status === "pendente") {
                [["Permitir uma vez", "Allow once", "uma_vez", true],
                 ["Permitir sempre", "Always allow", "sempre", false],
                 ["Recusar", "Refuse", "recusar", false]].forEach(([pt, en, decision, primary]) => {
                    const b = document.createElement("button");
                    b.type = "button";
                    b.className = "exec-control" + (primary ? " exec-primary" : "") +
                        (decision === "recusar" ? " exec-danger" : "");
                    b.textContent = L(pt, en);
                    b.addEventListener("click", async () => {
                        controls.querySelectorAll("button").forEach(x => x.disabled = true);
                        try { await decidirPermissao(card, decision); }
                        catch (err) {
                            detail.textContent = err.message;
                            controls.querySelectorAll("button").forEach(x => x.disabled = false);
                        }
                    });
                    controls.appendChild(b);
                });
            } else {
                detail.textContent = L("Permissão concedida — executando…",
                                       "Permission granted — running…");
            }
            host.append(title, detail, controls);
        } catch (_) { /* backend fora: mantém último estado */ }
    }
    window.myraRefreshPermissionCard = refreshPermissionCard;
    window.myraControlarTarefa = controlar;

    // ---------- reconciliação (polling) ----------
    let reconciliando = false;
    async function reconciliar() {
        if (reconciliando) return;
        reconciliando = true;
        try {
            const data = await api("/tasks/snapshot");
            render(data.snapshot);
            if (!conectado) setConexao("conectado");
        } catch (_) {
            setConexao("reconectando");
        } finally {
            reconciliando = false;
        }
    }
    window.myraReconciliarExecucao = reconciliar;

    // ---------- SSE com reconexão e replay ----------
    async function ligarSSE() {
        try {
            const response = await window.myraAuthFetch(
                API + "/task_events?desde=" + ultimoSeq, {
                    headers: { Accept: "text/event-stream" },
                });
            if (!response.ok || !response.body) throw new Error("SSE");
            setConexao("conectado");
            tentativa = 0;
            const reader = response.body.getReader();
            const decoder = new TextDecoder();
            let buffer = "";
            for (;;) {
                const { done, value } = await reader.read();
                if (done) break;
                buffer += decoder.decode(value, { stream: true });
                let corte;
                while ((corte = buffer.indexOf("\n\n")) >= 0) {
                    const bloco = buffer.slice(0, corte);
                    buffer = buffer.slice(corte + 2);
                    const linha = bloco.split("\n")
                        .find((l) => l.startsWith("data:"));
                    if (!linha) continue;
                    try {
                        const dados = JSON.parse(linha.slice(5).trim());
                        render(dados.snapshot || dados);
                    } catch (_) { /* ping/comentário */ }
                }
            }
            throw new Error("SSE fechou");
        } catch (_) {
            // Queda: mostra reconectando, mantém o último estado confirmado
            // e reconcilia por polling até o SSE voltar. Nada é inventado.
            setConexao("reconectando");
            void reconciliar();
            tentativa = Math.min(tentativa + 1, 6);
            setTimeout(ligarSSE, 800 * tentativa);
        }
    }

    function ligarFormularioResposta() {
        // Mesmo card no settings e no expandido: responder em qualquer
        // um some dos dois (fonte única = snapshot do backend).
        ["exec-answer-form", "running-answer-form"].forEach((id) => {
        const form = $(id);
        if (!form) return;
        // Digitar a resposta livre não esconde as sugestões: dá para
        // combinar chip + comentário antes de enviar.
        form.addEventListener("submit", (e) => {
            e.preventDefault();
            const input = form.querySelector("input");
            const resposta = input.value.trim();
            if (!resposta || !form.dataset.taskId) return;
            void (async () => {
                try {
                    const data = await post(
                        "/tasks/" + encodeURIComponent(form.dataset.taskId) +
                        "/control", { acao: "responder", resposta });
                    input.value = "";
                    if (data.snapshot) render(data.snapshot);
                } catch (err) {
                    const feedback = $("exec-feedback");
                    if (feedback) {
                        feedback.textContent = err.message;
                        feedback.dataset.kind = "error";
                    }
                }
            })();
        });
        });
    }

    window.addEventListener("DOMContentLoaded", () => {
        ligarFormularioResposta();
        void reconciliar();
        void ligarSSE();
        // Reconciliação periódica: mesmo com SSE, confirma a verdade.
        setInterval(() => { if (!conectado) void reconciliar(); }, 4000);
        // Ver a Myra no navegador em tempo real (screenshot do backend).
        setInterval(async () => {
            const img = $("browser-live");
            if (!img || document.hidden) return;
            const running = document.querySelector(".view-running.active");
            if (!running) { img.hidden = true; return; }
            try {
                const req = window.myraAuthFetch
                    ? window.myraAuthFetch(API + "/browser/live", {})
                    : fetch(API + "/browser/live");
                const d = await (await req).json();
                if (d.status === "ok" && d.imagem) {
                    img.src = d.imagem; img.hidden = false;
                    img.title = (d.titulo || "") + " " + (d.url || "");
                } else img.hidden = true;
            } catch (_) { img.hidden = true; }
        }, 2000);
        setInterval(() => void reconciliar(), 30000);
        void refreshPermissionCard();
        setInterval(() => { if (!document.hidden) void refreshPermissionCard(); }, 3000);
    });

    window.myraExecucao = { render, reconciliar, faseLabel,
                            snapshot: () => snapshotAtual };
})();
