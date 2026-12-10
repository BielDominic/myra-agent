/* Skill GPS e rotas da Myra — vista própria (não é da Agenda).
   Integração: botão Rota nos itens da Agenda (evento myra:gps-rota),
   resumo diário e prompt/widget/voz usam o mesmo backend /gps/route. */
(function () {
  "use strict";
  var API = "http://127.0.0.1:8000";
  function api(path, payload) {
    var opts = { method: "POST", headers: { "Content-Type": "application/json" },
                 body: JSON.stringify(payload) };
    var req = window.myraAuthFetch ? window.myraAuthFetch(API + path, opts)
                                   : fetch(API + path, opts);
    return req.then(function (r) { return r.json(); });
  }
  var nav = document.querySelector(".nav-unified");
  var main = document.querySelector("main") || document.body;
  if (!nav || document.getElementById("view-gps")) return;
  var btn = document.createElement("button");
  btn.className = "nav-item"; btn.dataset.view = "gps";
  btn.title = "GPS e rotas"; btn.setAttribute("aria-label", "GPS e rotas");
  btn.innerHTML = "<span class='nav-icon'><svg viewBox='0 0 24 24'><circle cx='12' cy='12' r='9'/><path d='m15.5 8.5-2 5-5 2 2-5z'/></svg></span> GPS";
  var agendaBtn = nav.querySelector("[data-view='agenda']");
  nav.insertBefore(btn, agendaBtn ? agendaBtn.nextSibling : null);

  var style = document.createElement("style");
  style.textContent =
    "#view-gps .surface{border-radius:22px;padding:22px;margin-bottom:16px;" +
    "background:linear-gradient(160deg,rgba(255,255,255,.09),rgba(255,255,255,.03));" +
    "border:1px solid rgba(255,255,255,.14);backdrop-filter:blur(16px);" +
    "box-shadow:0 18px 44px rgba(0,0,0,.28)}" +
    "#view-gps input,#view-gps select{border-radius:999px;padding:9px 14px}" +
    "#gps-resultado{white-space:pre-line;line-height:1.55;margin-top:14px}";
  document.head.appendChild(style);

  var view = document.createElement("section");
  view.className = "view page-view"; view.id = "view-gps";
  view.innerHTML =
    "<div class='page-heading'><div><div class='eyebrow'><span></span> SKILL DA MYRA</div>" +
    "<h1>🧭 GPS e rotas</h1><p>Skill própria da Myra — não faz parte da Agenda. " +
    "Tempo para chegar saindo agora, distância, alternativas, clima no caminho, " +
    "obras/restrições do mapa e hora de sair para chegar a tempo. Também pode " +
    "pedir no prompt ou no widget: “quanto tempo até ao aeroporto saindo agora?”</p></div>" +
    "<span class='page-tag'>SKILL</span></div>" +
    "<article class='surface' aria-label='GPS e rotas'>" +
    "<p class='muted-note'>Sem fonte paga não há congestionamento/incidentes ao vivo — " +
    "a Myra diz isso e usa estimativa típica de hora de ponta. Origem vazia = " +
    "minha localização/cidade definida nas configurações do resumo diário.</p>" +
    "<div class='github-workspace-actions'>" +
    "<input id='gps-origem' placeholder='Origem (vazio = minha localização/cidade)' aria-label='Origem' style='min-width:240px'>" +
    "<input id='gps-destino' placeholder='Destino' aria-label='Destino' style='min-width:200px'>" +
    "<select id='gps-modo' aria-label='Modo'><option value='carro'>Carro</option>" +
    "<option value='bicicleta'>Bicicleta</option><option value='pe'>A pé</option></select>" +
    "<label>Chegar às <input id='gps-chegar' type='time' aria-label='Hora de chegada (opcional)'></label>" +
    "<button class='primary-button' id='gps-go' type='button'>Calcular rota</button></div>" +
    "<div id='gps-resultado' role='status'></div></article>" +
    "<article class='surface'><h2>Onde esta skill trabalha</h2>" +
    "<p class='muted-note'>• Prompt, widget e voz: “quanto tempo até X saindo agora?”, " +
    "“a que horas saio para chegar a X às 15h?”, “distância de A a B”.<br>" +
    "• Agenda: itens com local têm botão 🧭 Rota, que abre esta skill já com o destino.<br>" +
    "• Resumo diário: a seção de trânsito usa este mesmo plano de rota.</p></article>";
  main.appendChild(view);

  function abrir() {
    document.querySelectorAll(".view").forEach(function (v) {
      v.classList.toggle("active", v.id === "view-gps"); });
    document.querySelectorAll(".nav-item").forEach(function (b) {
      b.classList.toggle("active", b.dataset.view === "gps"); });
    var ctx = document.getElementById("top-context");
    if (ctx) ctx.textContent = "GPS e rotas";
  }
  btn.addEventListener("click", abrir);
  function calcularRota(destino) {
    var box = view.querySelector("#gps-resultado");
    box.textContent = "A calcular rota, clima e eventos no caminho…";
    api("/gps/route", { origem: view.querySelector("#gps-origem").value,
      destino: destino || view.querySelector("#gps-destino").value,
      modo: view.querySelector("#gps-modo").value,
      chegar_as: view.querySelector("#gps-chegar").value || "" })
      .then(function (r) {
        box.textContent = r.status === "ok" ? r.result
          : (r.result || "Não consegui calcular."); })
      .catch(function () {
        box.textContent = "Backend offline — abra a Myra para calcular a rota."; });
  }
  view.querySelector("#gps-go").onclick = function () { calcularRota(""); };
  window.addEventListener("myra:gps-rota", function (e) {
    var destino = e.detail && e.detail.destino;
    if (!destino) return;
    view.querySelector("#gps-destino").value = destino;
    abrir(); calcularRota(destino);
  });
})();
