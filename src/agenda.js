/* Agenda/planner: calendário navegável (meses passados/futuros, outros
   anos), lembretes, agendamentos e trabalhos "a Myra faz / você faz".
   Histórico completo via /agenda/history. */
(function () {
  "use strict";
  var API = "http://127.0.0.1:8000";
  function api(path, payload) {
    var opts = payload === undefined ? {} : { method: "POST",
      headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) };
    var req = window.myraAuthFetch ? window.myraAuthFetch(API + path, opts) : fetch(API + path, opts);
    return req.then(function (r) { return r.json(); });
  }
  var nav = document.querySelector(".nav-unified");
  var main = document.querySelector("main") || document.body;
  if (!nav || document.getElementById("view-agenda")) return;
  var btn = document.createElement("button");
  btn.className = "nav-item"; btn.dataset.view = "agenda";
  btn.title = "Agenda"; btn.setAttribute("aria-label", "Agenda");
  btn.innerHTML = "<span class='nav-icon'><svg viewBox='0 0 24 24'><rect x='3.5' y='5' width='17' height='16' rx='2'/><path d='M3.5 10h17M8 3v4M16 3v4'/></svg></span> Agenda";
  var settingsBtn = nav.querySelector("[data-view='settings']");
  nav.insertBefore(btn, settingsBtn || null);

  var MESES = ["Janeiro","Fevereiro","Março","Abril","Maio","Junho","Julho",
               "Agosto","Setembro","Outubro","Novembro","Dezembro"];
  var style = document.createElement("style");
  style.textContent =
    "#view-agenda .surface{border-radius:22px;padding:22px;margin-bottom:16px;" +
    "background:linear-gradient(160deg,rgba(255,255,255,.09),rgba(255,255,255,.03));" +
    "border:1px solid rgba(255,255,255,.14);backdrop-filter:blur(16px);" +
    "box-shadow:0 18px 44px rgba(0,0,0,.28)}" +
    "#view-agenda h1{letter-spacing:-.02em}#view-agenda h2{margin:4px 0 14px}" +
    "#ag-cal button{transition:transform .15s,box-shadow .15s}" +
    "#ag-cal button:hover{transform:translateY(-2px);box-shadow:0 10px 24px rgba(0,0,0,.3)}" +
    "#view-agenda .setting-row{border-radius:14px;padding:10px 12px;cursor:pointer}" +
    "#view-agenda .setting-row:hover{background:rgba(255,255,255,.07)}" +
    "#view-agenda input,#view-agenda select{border-radius:999px;padding:9px 14px}" +
    "#view-agenda .ag-lembretes{border-color:rgba(255,200,80,.35)}" +
    ".ag-sino{font-size:18px;margin-right:8px}" +
    ".ag-editado{font-size:10px;opacity:.65;border:1px solid currentColor;" +
    "border-radius:999px;padding:1px 7px;margin-left:6px}";
  document.head.appendChild(style);
  var view = document.createElement("section");
  view.className = "view page-view"; view.id = "view-agenda";
  view.innerHTML =
    "<div class='page-heading'><div><div class='eyebrow'><span></span> PLANNER</div>" +
    "<h1>Agenda</h1><p>Calendário, lembretes, agendamentos e trabalhos — " +
    "o que a Myra faz e o que fica para você. Navegue por meses passados, " +
    "futuros e outros anos.</p></div><span class='page-tag'>AGENDA</span></div>" +
    "<article class='surface' id='ag-google-card'><h2>Google Calendar</h2>" +
    "<p class='muted-note'>Esta Agenda é o calendário da Myra: o resumo diário lê daqui. " +
    "Conecte o seu Google Calendar e os eventos sincronizam para esta mesma Agenda, sem duplicar.</p>" +
    "<p id='ag-google-status' role='status'>A verificar ligação…</p>" +
    "<div class='github-workspace-actions'>" +
    "<button class='primary-button' id='ag-google-connect' type='button'>Conectar Google Calendar</button>" +
    "<button class='soft-button' id='ag-google-sync' type='button' hidden>Sincronizar agora</button>" +
    "<button class='soft-button' id='ag-google-disconnect' type='button' hidden>Desconectar</button></div></article>" +
    "<article class='surface'><div class='github-workspace-actions'>" +
    "<button class='soft-button' id='ag-prev-year' type='button'>« Ano</button>" +
    "<button class='soft-button' id='ag-prev' type='button'>‹ Mês</button>" +
    "<select id='ag-mes' aria-label='Mês'>" + MESES.map(function (m, i) {
      return "<option value='" + (i + 1) + "'>" + m + "</option>"; }).join("") + "</select>" +
    "<input id='ag-ano' type='number' min='1970' max='2100' aria-label='Ano' style='width:90px'>" +
    "<button class='soft-button' id='ag-next' type='button'>Mês ›</button>" +
    "<button class='soft-button' id='ag-next-year' type='button'>Ano »</button>" +
    "<button class='primary-button' id='ag-hoje' type='button'>Hoje</button></div>" +
    "<h2 id='ag-titulo'></h2><div id='ag-cal' role='grid' aria-label='Calendário do mês'></div>" +
    "<p class='muted-note' id='ag-status' role='status'></p></article>" +
    "<div class='ag-two-col' style='display:grid;grid-template-columns:1fr 1fr;gap:16px'>" +
    "<article class='surface'><h2>A Myra faz</h2><div id='ag-myra'></div></article>" +
    "<article class='surface'><h2>Você faz</h2><div id='ag-voce'></div></article></div>" +
    "<article class='surface ag-lembretes' id='ag-lembretes-section' aria-label='Lembretes'>" +
    "<h2><span class='ag-sino' aria-hidden='true'>🔔</span>Lembretes <span class='ag-editado' id='ag-lembretes-count'>0 pendente(s)</span></h2>" +
    "<p class='muted-note'>Seção própria dos seus lembretes: próximos, de hoje e atrasados. Clique num lembrete para editar; Feito conclui.</p>" +
    "<div class='github-workspace-actions'>" +
    "<input id='ag-lem-titulo' placeholder='Novo lembrete…' aria-label='Novo lembrete'>" +
    "<input id='ag-lem-data' type='date' aria-label='Data do lembrete'>" +
    "<input id='ag-lem-hora' type='time' aria-label='Hora do lembrete'>" +
    "<button class='primary-button' id='ag-lem-add' type='button'>Adicionar lembrete</button></div>" +
    "<div class='github-workspace-actions' role='group' aria-label='Filtrar lembretes'>" +
    "<button class='soft-button' data-ag-lem='pendentes' type='button'>Pendentes</button>" +
    "<button class='soft-button' data-ag-lem='hoje' type='button'>Hoje</button>" +
    "<button class='soft-button' data-ag-lem='atrasados' type='button'>Atrasados</button>" +
    "<button class='soft-button' data-ag-lem='feitos' type='button'>Feitos</button>" +
    "<button class='soft-button' data-ag-lem='todos' type='button'>Todos</button></div>" +
    "<div id='ag-lembretes'></div></article>" +
    "<article class='surface'><h2 id='ag-form-titulo'>Novo item</h2><div class='github-workspace-actions'>" +
    "<input id='ag-novo-titulo' placeholder='Título' aria-label='Título'>" +
    "<input id='ag-novo-data' type='date' aria-label='Data'>" +
    "<input id='ag-novo-hora' type='time' aria-label='Hora'>" +
    "<select id='ag-novo-tipo' aria-label='Tipo'><option value='evento'>Evento</option>" +
    "<option value='lembrete'>Lembrete</option><option value='agendamento'>Agendamento</option>" +
    "<option value='trabalho'>Trabalho</option></select>" +
    "<input id='ag-novo-local' placeholder='Local (para GPS/rota)' aria-label='Local'>" +
    "<select id='ag-novo-resp' aria-label='Responsável'><option value='usuario'>Você faz</option>" +
    "<option value='myra'>A Myra faz</option></select>" +
    "<button class='primary-button' id='ag-add' type='button'>Adicionar</button>" +
    "<button class='soft-button' id='ag-cancel-edit' type='button' hidden>Cancelar edição</button></div></article>" +
    "<article class='surface'><h2>Reuniões</h2>" +
    "<p class='muted-note'>Crie uma reunião com link para mandar aos contatos, " +
    "ou importe convites identificados no seu e-mail conectado.</p>" +
    "<div class='github-workspace-actions'>" +
    "<input id='ag-reu-titulo' placeholder='Título da reunião' aria-label='Título da reunião'>" +
    "<input id='ag-reu-data' type='date' aria-label='Data da reunião'>" +
    "<input id='ag-reu-hora' type='time' aria-label='Hora da reunião'>" +
    "<input id='ag-reu-contatos' placeholder='E-mails dos contatos' aria-label='Contatos' style='min-width:220px'>" +
    "<button class='primary-button' id='ag-reu-criar' type='button'>Criar reunião e link</button>" +
    "<button class='soft-button' id='ag-importar' type='button'>Importar convites do e-mail</button></div>" +
    "<div id='ag-reu-resultado' role='status'></div></article>" +
    "<article class='surface'><h2>Histórico da agenda</h2>" +
    "<div class='github-workspace-actions'><button class='soft-button' data-ag-hist='passados' type='button'>Passados</button>" +
    "<button class='soft-button' data-ag-hist='hoje' type='button'>Hoje</button>" +
    "<button class='soft-button' data-ag-hist='futuros' type='button'>Futuros</button>" +
    "<button class='soft-button' data-ag-hist='itens' type='button'>Tudo</button></div>" +
    "<div id='ag-hist'></div></article>";
  main.insertBefore(view, main.querySelector(".statusbar")); // antes do rodapé: nunca sobreposto

  var hoje = new Date(), ano = hoje.getFullYear(), mes = hoje.getMonth() + 1;
  var histCache = null, histFiltro = "itens", lemFiltro = "pendentes";
  function renderLembretes() {
    var el = view.querySelector("#ag-lembretes"); if (!el || !histCache) return;
    var hojeIso = new Date().toISOString().slice(0, 10);
    var todos = (histCache.itens || []).filter(function (i) { return i.tipo === "lembrete"; })
      .sort(function (a, b) { return (a.data + (a.hora || "")).localeCompare(b.data + (b.hora || "")); });
    var pend = todos.filter(function (i) { return i.estado === "pendente"; });
    view.querySelector("#ag-lembretes-count").textContent = pend.length + " pendente(s)";
    var lista = lemFiltro === "hoje" ? todos.filter(function (i) { return i.data === hojeIso; })
      : lemFiltro === "atrasados" ? pend.filter(function (i) { return i.data < hojeIso; })
      : lemFiltro === "feitos" ? todos.filter(function (i) { return i.estado !== "pendente"; })
      : lemFiltro === "todos" ? todos : pend;
    renderList(el, lista, "Nenhum lembrete aqui. Adicione o primeiro acima.");
  }
  function esc(s) { var d = document.createElement("div"); d.textContent = s || ""; return d.innerHTML.replace(/"/g, "&quot;").replace(/'/g, "&#39;"); }
  function itemHtml(i) {
    return "<div class='setting-row' data-ag-edit='" + i.id + "' title='Clique para editar'><span><b>" + esc(i.titulo) + "</b>" +
      (i.origem === "google_calendar" ? "<span class='ag-editado'>Google</span>" : "") +
      (i.editado_em ? "<span class='ag-editado'>editado</span>" : "") + "<small>" +
      esc(i.data) + (i.hora ? " " + esc(i.hora) : "") + " · " + esc(i.tipo) +
      " · " + (i.responsavel === "myra" ? "a Myra faz" : "você faz") + " · " + esc(i.estado) +
      "</small>" + (i.local ? "<small>📍 " + esc(i.local) + "</small>" : "") + (i.link ? "<small><a href='" + esc(i.link) + "' target='_blank' rel='noreferrer'>Entrar na reunião ↗</a></small>" : "") +
      "</span><span>" +
      "<button class='soft-button' data-ag-editar='" + i.id + "' type='button'>✏️ Editar</button> " +
      (i.local ? "<button class='soft-button' data-ag-rota='" + esc(i.local) + "' type='button'>🧭 Rota</button> " : "") +
      (i.estado === "pendente" ? "<button class='soft-button' data-ag-done='" + i.id + "' type='button'>Feito</button> " : "") +
      "<button class='soft-button' data-ag-del='" + i.id + "' type='button'>Apagar</button></span></div>";
  }
  function renderList(el, itens, vazio) {
    el.innerHTML = itens.length ? itens.map(itemHtml).join("") : "<p class='muted-note'>" + vazio + "</p>";
  }
  function load() {
    view.querySelector("#ag-mes").value = String(mes);
    view.querySelector("#ag-ano").value = String(ano);
    view.querySelector("#ag-titulo").textContent = MESES[mes - 1] + " de " + ano;
    api("/agenda/month?ano=" + ano + "&mes=" + mes).then(function (d) {
      var porDia = {};
      (d.itens || []).forEach(function (i) { (porDia[i.data] = porDia[i.data] || []).push(i); });
      var hojeIso = hoje.toISOString().slice(0, 10);
      view.querySelector("#ag-cal").innerHTML =
        "<div style='display:grid;grid-template-columns:repeat(7,1fr);gap:6px'>" +
        ["Seg","Ter","Qua","Qui","Sex","Sáb","Dom"].map(function (x) {
          return "<b style='text-align:center;opacity:.6'>" + x + "</b>"; }).join("") +
        (d.semanas || []).flat().map(function (iso) {
          var dentro = Number(iso.slice(5, 7)) === mes;
          var itens = porDia[iso] || [];
          return "<button type='button' data-ag-dia='" + iso + "' style='min-height:64px;" +
            "border-radius:12px;border:1px solid rgba(128,128,128,.35);background:" +
            (iso === hojeIso ? "rgba(245,245,244,.18)" : "transparent") + ";color:inherit;" +
            (iso === hojeIso ? "outline:1px solid currentColor;outline-offset:-1px;" : "") +
            "opacity:" + (dentro ? 1 : .35) + ";text-align:left;padding:6px;cursor:pointer'>" +
            "<b>" + Number(iso.slice(8, 10)) + "</b>" +
            itens.slice(0, 2).map(function (i) {
              return "<div style='font-size:11px'>" + (i.responsavel === "myra" ? "◆ " : "● ") + esc(i.titulo) + "</div>";
            }).join("") + (itens.length > 2 ? "<div style='font-size:11px'>+" + (itens.length - 2) + "</div>" : "") +
            "</button>";
        }).join("") + "</div>";
      view.querySelector("#ag-status").textContent = (d.itens || []).length + " item(ns) neste mês.";
    }).catch(function () {
      view.querySelector("#ag-status").textContent = "Backend offline — abra a Myra para ver a agenda.";
    });
    api("/agenda/history").then(function (d) {
      histCache = d;
      itensPorId = {};
      (d.itens || []).forEach(function (i) { itensPorId[i.id] = i; });
      renderList(view.querySelector("#ag-myra"), d.myra_faz || [], "Nada pendente para a Myra.");
      renderList(view.querySelector("#ag-voce"), d.voce_faz || [], "Nada pendente para você.");
      renderList(view.querySelector("#ag-hist"), d[histFiltro] || [], "Sem itens aqui.");
      renderLembretes();
    }).catch(function () {});
  }
  function shift(dm, dy) {
    mes += dm; ano += dy;
    while (mes < 1) { mes += 12; ano--; } while (mes > 12) { mes -= 12; ano++; }
    load();
  }
  btn.addEventListener("click", function () {
    document.querySelectorAll(".view").forEach(function (v) {
      v.classList.toggle("active", v.id === "view-agenda"); });
    document.querySelectorAll(".nav-item").forEach(function (b) {
      b.classList.toggle("active", b.dataset.view === "agenda"); });
    var ctx = document.getElementById("top-context");
    if (ctx) ctx.textContent = "Agenda";
    load(); googleStatus();
  });
  view.querySelector("#ag-prev").onclick = function () { shift(-1, 0); };
  view.querySelector("#ag-next").onclick = function () { shift(1, 0); };
  view.querySelector("#ag-prev-year").onclick = function () { shift(0, -1); };
  view.querySelector("#ag-next-year").onclick = function () { shift(0, 1); };
  view.querySelector("#ag-hoje").onclick = function () {
    ano = hoje.getFullYear(); mes = hoje.getMonth() + 1; load(); };
  view.querySelector("#ag-mes").onchange = function (e) { mes = Number(e.target.value); load(); };
  view.querySelector("#ag-ano").onchange = function (e) { ano = Number(e.target.value) || ano; load(); };
  var editandoId = null, itensPorId = {};
  function sairEdicao() {
    editandoId = null;
    view.querySelector("#ag-form-titulo").textContent = "Novo item";
    view.querySelector("#ag-add").textContent = "Adicionar";
    view.querySelector("#ag-cancel-edit").hidden = true;
    view.querySelector("#ag-novo-titulo").value = "";
  }
  view.querySelector("#ag-cancel-edit").onclick = sairEdicao;
  function editar(i) {
    editandoId = i.id;
    view.querySelector("#ag-form-titulo").textContent = "Editar item";
    view.querySelector("#ag-add").textContent = "Salvar edição";
    view.querySelector("#ag-cancel-edit").hidden = false;
    view.querySelector("#ag-novo-titulo").value = i.titulo;
    view.querySelector("#ag-novo-data").value = i.data;
    view.querySelector("#ag-novo-hora").value = i.hora || "";
    view.querySelector("#ag-novo-tipo").value = i.tipo;
    view.querySelector("#ag-novo-local").value = i.local || "";
    view.querySelector("#ag-novo-resp").value = i.responsavel;
    view.querySelector("#ag-novo-titulo").focus();
    view.querySelector("#ag-form-titulo").scrollIntoView({ behavior: "smooth", block: "center" });
  }
  view.querySelector("#ag-add").onclick = function () {
    var payload = { titulo: view.querySelector("#ag-novo-titulo").value,
      data: view.querySelector("#ag-novo-data").value,
      hora: view.querySelector("#ag-novo-hora").value,
      tipo: view.querySelector("#ag-novo-tipo").value,
      local: view.querySelector("#ag-novo-local").value,
      responsavel: view.querySelector("#ag-novo-resp").value };
    api(editandoId ? "/agenda/items/" + editandoId : "/agenda/items", payload)
      .then(function (r) {
        view.querySelector("#ag-status").textContent = r.status === "ok"
          ? (editandoId ? "Edição salva — a Myra reconhece a alteração." : "Item adicionado.")
          : (r.result || "Erro ao guardar.");
        if (r.status === "ok") { sairEdicao(); load(); }
      });
  };
  view.querySelector("#ag-lem-add").onclick = function () {
    api("/agenda/items", { titulo: view.querySelector("#ag-lem-titulo").value,
      data: view.querySelector("#ag-lem-data").value || new Date().toISOString().slice(0, 10),
      hora: view.querySelector("#ag-lem-hora").value,
      tipo: "lembrete", responsavel: "usuario" }).then(function (r) {
        view.querySelector("#ag-status").textContent = r.status === "ok"
          ? "Lembrete adicionado." : (r.result || "Erro ao guardar lembrete.");
        if (r.status === "ok") { view.querySelector("#ag-lem-titulo").value = ""; load(); }
      });
  };
  view.querySelector("#ag-reu-criar").onclick = function () {
    api("/agenda/meetings", { titulo: view.querySelector("#ag-reu-titulo").value,
      data: view.querySelector("#ag-reu-data").value,
      hora: view.querySelector("#ag-reu-hora").value,
      contatos: view.querySelector("#ag-reu-contatos").value }).then(function (r) {
        var box = view.querySelector("#ag-reu-resultado");
        if (r.status !== "ok") { box.textContent = r.result || "Erro ao criar reunião."; return; }
        box.innerHTML = "<p>Reunião criada na Agenda. Link para mandar aos contatos:<br>" +
          "<a href='" + esc(r.link) + "' target='_blank' rel='noreferrer'>" + esc(r.link) + "</a></p>" +
          "<div class='github-workspace-actions'>" +
          "<button class='soft-button' id='ag-reu-copiar' type='button'>Copiar convite</button>" +
          (r.contatos && r.contatos.length
            ? "<button class='primary-button' id='ag-reu-enviar' type='button'>Enviar convite aos contatos</button>" : "") +
          "</div>";
        box.querySelector("#ag-reu-copiar").onclick = function () {
          if (navigator.clipboard) navigator.clipboard.writeText(r.convite);
          this.textContent = "Convite copiado ✓";
        };
        var enviar = box.querySelector("#ag-reu-enviar");
        if (enviar) enviar.onclick = function () {
          api("/agenda/meetings/" + r.item.id + "/send-invite", { confirmado: true }).then(function (x) {
            box.insertAdjacentHTML("beforeend", "<p>" + esc(x.status === "ok"
              ? "Convite enviado aos contatos." : (x.result || "Não consegui enviar.")) + "</p>");
          });
        };
        load();
      });
  };
  view.querySelector("#ag-importar").onclick = function () {
    var box = view.querySelector("#ag-reu-resultado");
    box.textContent = "A procurar convites no seu e-mail…";
    api("/agenda/import-email-invites", { quantidade: 20 }).then(function (r) {
      box.textContent = r.status === "ok"
        ? (r.criados.length + " convite(s) colocado(s) na Agenda com link de reunião.")
        : (r.result || "Não consegui importar.");
      if (r.status === "ok") load();
    }).catch(function () { box.textContent = "Backend offline."; });
  };
  view.addEventListener("click", function (e) {
    var rotaBtn = e.target.closest("[data-ag-rota]");
    if (rotaBtn) { window.dispatchEvent(new CustomEvent("myra:gps-rota",
      { detail: { destino: rotaBtn.dataset.agRota } })); return; }
    var editarBtn = e.target.closest("[data-ag-editar]");
    if (editarBtn && itensPorId[editarBtn.dataset.agEditar]) {
      editar(itensPorId[editarBtn.dataset.agEditar]); return; }
    var done = e.target.closest("[data-ag-done]"), del = e.target.closest("[data-ag-del]"),
        dia = e.target.closest("[data-ag-dia]"), hist = e.target.closest("[data-ag-hist]"), lem = e.target.closest("[data-ag-lem]");
    if (done) api("/agenda/items/" + done.dataset.agDone, { estado: "feito" }).then(load);
    if (del) { var confirmar = window.myraConfirm ? window.myraConfirm("Apagar este item da Agenda?") : Promise.resolve(false);
      confirmar.then(function (ok) { if (ok) api("/agenda/items/" + del.dataset.agDel, { apagar: true }).then(load); }); }
    if (dia) view.querySelector("#ag-novo-data").value = dia.dataset.agDia;
    var linha = e.target.closest("[data-ag-edit]");
    if (linha && !done && !del && !rotaBtn && !e.target.closest("a,button") && itensPorId[linha.dataset.agEdit]) editar(itensPorId[linha.dataset.agEdit]);
    if (lem) { lemFiltro = lem.dataset.agLem; renderLembretes(); }
    if (hist && histCache) { histFiltro = hist.dataset.agHist;
      renderList(view.querySelector("#ag-hist"), histCache[histFiltro] || [], "Sem itens aqui."); }
  });

  // Google Calendar: estado real, conectar (OAuth da propria conta),
  // sincronizar p/ esta Agenda e desconectar so por acao explicita.
  function googleStatus() {
    return api("/agenda/google/status").then(function (d) {
      var el = view.querySelector("#ag-google-status");
      var connect = view.querySelector("#ag-google-connect");
      var sync = view.querySelector("#ag-google-sync");
      var disc = view.querySelector("#ag-google-disconnect");
      if (d.conectado) {
        el.textContent = "Conectado" + (d.conta ? " como " + d.conta : "") +
          (d.ultimo_sync ? " · última sincronização " + d.ultimo_sync.replace("T", " ") : "") +
          ". Os eventos do Google vivem nesta Agenda e entram no resumo diário.";
        connect.hidden = true; sync.hidden = false; disc.hidden = false;
      } else {
        el.textContent = "Desconectado. " + (d.motivo || "");
        connect.hidden = false; sync.hidden = true; disc.hidden = true;
        connect.disabled = !d.configurado;
        connect.textContent = d.configurado ? "Conectar Google Calendar"
          : "Google Calendar ainda não ativado nesta instalação";
      }
      return d;
    }).catch(function () {
      view.querySelector("#ag-google-status").textContent =
        "Backend offline — não consegui verificar o Google Calendar.";
    });
  }
  view.querySelector("#ag-google-connect").onclick = function () {
    api("/agenda/google/auth", {}).then(function (d) {
      if (d.url) window.open(d.url, "_blank", "noopener");
      else view.querySelector("#ag-google-status").textContent = d.result || "Não foi possível iniciar a conexão.";
    });
  };
  view.querySelector("#ag-google-sync").onclick = function () {
    var el = view.querySelector("#ag-google-status");
    el.textContent = "A sincronizar com o Google Calendar…";
    api("/agenda/google/sync", {}).then(function (d) {
      el.textContent = d.status === "ok"
        ? "Sincronizado: " + (d.criados || 0) + " novo(s), " +
          (d.atualizados || 0) + " atualizado(s), " +
          (d.duplicados_evitados || 0) + " duplicado(s) evitado(s)."
        : (d.result || "Sincronização falhou.");
      googleStatus(); load();
    });
  };
  view.querySelector("#ag-google-disconnect").onclick = function () {
    api("/agenda/google/disconnect", {}).then(function (d) {
      view.querySelector("#ag-google-status").textContent = d.result || "";
      googleStatus(); load();
    });
  };
  googleStatus();
})();
