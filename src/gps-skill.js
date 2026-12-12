/* Skill GPS e rotas da Myra — vista própria (não é da Agenda).
   Integração: botão Rota nos itens da Agenda (evento myra:gps-rota),
   resumo diário e prompt/widget/voz usam o mesmo backend /gps/route.
   Honesto: mapa OpenStreetMap + rota OSRM reais, instruções passo a
   passo da rota calculada; SEM navegação ao vivo estilo Waze (sem
   acompanhamento da posição, alertas da comunidade ou trânsito ao
   vivo — isso exige fonte paga/chave do utilizador). */
(function () {
  "use strict";
  var API = "http://127.0.0.1:8000";
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;",
               "'": "&#39;" }[c]; });
  }
  function api(path, payload) {
    var opts = { method: "POST", headers: { "Content-Type": "application/json" },
                 body: JSON.stringify(payload) };
    var req = window.myraAuthFetch ? window.myraAuthFetch(API + path, opts)
                                   : fetch(API + path, opts);
    return req.then(function (r) {
      if (r.status === 401 || r.status === 403)
        throw new Error("sessao");
      return r.json().catch(function () { throw new Error("resposta"); });
    });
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
    "#view-gps input,#view-gps select{border-radius:999px;padding:9px 14px;min-height:40px}" +
    "#view-gps .github-workspace-actions{display:flex;flex-wrap:wrap;gap:8px;align-items:center}" +
    "#view-gps .github-workspace-actions input{flex:1 1 220px;min-width:0}" +
    "#view-gps .github-workspace-actions label{display:flex;gap:6px;align-items:center}" +
    "#gps-resultado{line-height:1.55;margin-top:14px}" +
    "#gps-mapa{position:relative;height:340px;border-radius:16px;overflow:hidden;" +
    "background:#1b2430;margin:12px 0;border:1px solid rgba(255,255,255,.14)}" +
    "#gps-mapa img{position:absolute;width:256px;height:256px;user-select:none}" +
    "#gps-mapa svg{position:absolute;inset:0;width:100%;height:100%}" +
    "#gps-mapa .gps-atrib{position:absolute;right:6px;bottom:4px;font-size:11px;" +
    "background:rgba(0,0,0,.55);color:#fff;padding:1px 6px;border-radius:6px;z-index:3}" +
    "#gps-mapa .gps-marcador{position:absolute;transform:translate(-50%,-100%);" +
    "font-size:20px;z-index:2;text-shadow:0 1px 3px rgba(0,0,0,.8)}" +
    ".gps-resumo{font-size:1.15em;font-weight:600}" +
    ".gps-alt{margin:4px 6px 4px 0}" +
    ".gps-passos{margin:8px 0;padding-left:22px}" +
    ".gps-passos li{margin:3px 0}" +
    ".gps-passos .gps-dist{opacity:.75;font-size:.92em}" +
    ".gps-fav{margin:2px 4px 2px 0}" +
    "#gps-estado{white-space:pre-line}";
  document.head.appendChild(style);

  var view = document.createElement("section");
  view.className = "view page-view"; view.id = "view-gps";
  view.innerHTML =
    "<div class='page-heading'><div><div class='eyebrow'><span></span> SKILL DA MYRA</div>" +
    "<h1>🧭 GPS e rotas</h1><p>Skill própria da Myra — não faz parte da Agenda. " +
    "Mapa e rota reais (OpenStreetMap/OSRM): tempo para chegar saindo agora, " +
    "distância, alternativas, instruções passo a passo, clima no caminho, " +
    "obras registadas no mapa e hora de sair para chegar a tempo. Também pode " +
    "pedir no prompt ou no widget: “quanto tempo até ao aeroporto saindo agora?”</p></div>" +
    "<span class='page-tag'>SKILL</span></div>" +
    "<article class='surface' aria-label='GPS e rotas'>" +
    "<p class='muted-note'>Sem fonte paga não há trânsito/incidentes ao vivo nem " +
    "navegação acompanhada estilo Waze — a Myra diz isso e usa estimativa típica " +
    "de hora de ponta, rotulada como estimativa. Origem vazia = minha " +
    "localização/cidade definida nas configurações do resumo diário, ou use o " +
    "botão de localização (pede permissão ao aparelho).</p>" +
    "<div class='github-workspace-actions'>" +
    "<input id='gps-origem' placeholder='Origem (vazio = minha cidade)' aria-label='Origem' style='flex:1 1 260px'>" +
    "<button class='soft-button' id='gps-localizacao' type='button'>📍 Usar minha localização</button>" +
    "<button class='soft-button' id='gps-trocar' type='button' title='Trocar origem e destino' aria-label='Trocar origem e destino'>⇄</button>" +
    "<input id='gps-destino' placeholder='Destino (obrigatório)' aria-label='Destino' style='flex:1 1 220px'>" +
    "<select id='gps-modo' aria-label='Modo'><option value='carro'>Carro</option>" +
    "<option value='bicicleta'>Bicicleta</option><option value='pe'>A pé</option></select>" +
    "<label>Chegar às <input id='gps-chegar' type='time' aria-label='Hora de chegada (opcional)'></label>" +
    "<button class='primary-button' id='gps-go' type='button'>Calcular rota</button>" +
    "<button class='soft-button' id='gps-fav-guardar' type='button'>☆ Guardar destino</button></div>" +
    "<div id='gps-favoritos' aria-label='Destinos favoritos'></div>" +
    "<div id='gps-resultado' role='status'>" +
    "<p class='muted-note' id='gps-estado'>Indique um destino e calcule a rota. " +
    "Mostro o mapa com a rota desenhada, tempo/distância reais, alternativas e " +
    "instruções passo a passo — sem acompanhamento ao vivo da posição.</p></div></article>" +
    "<article class='surface'><h2>Onde esta skill trabalha</h2>" +
    "<p class='muted-note'>• Prompt, widget e voz: “quanto tempo até X saindo agora?”, " +
    "“a que horas saio para chegar a X às 15h?”, “distância de A a B”.<br>" +
    "• Agenda: itens com local têm botão 🧭 Rota, que abre esta skill já com o destino.<br>" +
    "• Resumo diário: a seção de trânsito usa este mesmo plano de rota.<br>" +
    "• Trânsito ao vivo um dia: exige chave de fonte paga (TomTom/HERE) do " +
    "utilizador ligada no backend — até lá, nada é fingido.</p></article>";
  main.insertBefore(view, main.querySelector(".statusbar")); // antes do rodapé: nunca sobreposto

  var elOrigem = view.querySelector("#gps-origem");
  var elDestino = view.querySelector("#gps-destino");
  var elResultado = view.querySelector("#gps-resultado");
  var elGo = view.querySelector("#gps-go");
  var planoAtual = null, rotaAtual = 0;

  function abrir() {
    document.querySelectorAll(".view").forEach(function (v) {
      v.classList.toggle("active", v.id === "view-gps"); });
    document.querySelectorAll(".nav-item").forEach(function (b) {
      b.classList.toggle("active", b.dataset.view === "gps"); });
    var ctx = document.getElementById("top-context");
    if (ctx) ctx.textContent = "GPS e rotas";
  }
  btn.addEventListener("click", abrir);

  function estado(texto) {
    elResultado.innerHTML = "<p class='muted-note' id='gps-estado'></p>";
    elResultado.querySelector("#gps-estado").textContent = texto;
  }

  // ------------------------------------------------------------ favoritos
  function favoritos() {
    try { return JSON.parse(localStorage.getItem("myra-gps-favoritos") || "[]"); }
    catch (e) { return []; }
  }
  function desenharFavoritos() {
    var caixa = view.querySelector("#gps-favoritos");
    var favs = favoritos();
    caixa.innerHTML = favs.length
      ? "<span class='muted-note'>Favoritos: </span>" + favs.map(function (f, i) {
          return "<button class='soft-button gps-fav' type='button' data-fav='" + i +
            "'>★ " + esc(f) + "</button>" +
            "<button class='soft-button gps-fav' type='button' data-fav-apagar='" + i +
            "' title='Remover favorito' aria-label='Remover " + esc(f) + "'>×</button>";
        }).join("")
      : "";
    caixa.querySelectorAll("[data-fav]").forEach(function (b) {
      b.onclick = function () {
        elDestino.value = favoritos()[Number(b.dataset.fav)] || "";
        calcularRota("");
      };
    });
    caixa.querySelectorAll("[data-fav-apagar]").forEach(function (b) {
      b.onclick = function () {
        var favs2 = favoritos();
        favs2.splice(Number(b.dataset.favApagar), 1);
        try { localStorage.setItem("myra-gps-favoritos", JSON.stringify(favs2)); }
        catch (e) {}
        desenharFavoritos();
      };
    });
  }
  view.querySelector("#gps-fav-guardar").onclick = function () {
    var destino = elDestino.value.trim();
    if (!destino) { estado("Escreva um destino antes de guardar como favorito."); return; }
    var favs = favoritos();
    if (favs.indexOf(destino) < 0) favs.push(destino);
    try { localStorage.setItem("myra-gps-favoritos", JSON.stringify(favs.slice(-12))); }
    catch (e) { estado("Não consegui guardar o favorito neste aparelho."); return; }
    desenharFavoritos();
  };
  desenharFavoritos();

  // ---------------------------------------------------------- localização
  view.querySelector("#gps-localizacao").onclick = function () {
    if (!navigator.geolocation) {
      estado("Localização não disponível neste aparelho — escreva a origem " +
             "ou defina a cidade nas configurações do resumo diário.");
      return;
    }
    estado("A pedir a sua localização ao aparelho…");
    navigator.geolocation.getCurrentPosition(function (pos) {
      elOrigem.value = pos.coords.latitude.toFixed(5) + "," +
                       pos.coords.longitude.toFixed(5);
      estado("Origem definida pela sua localização (" + elOrigem.value + "). " +
             "Indique o destino e calcule a rota.");
      elDestino.focus();
    }, function (erro) {
      estado(erro && erro.code === 1
        ? "Permissão de localização negada — a Myra não sabe onde está. " +
          "Escreva a origem manualmente ou permita a localização nas " +
          "definições do aparelho/navegador."
        : "Não consegui obter a localização agora — escreva a origem " +
          "manualmente ou tente outra vez.");
    }, { timeout: 10000 });
  };

  view.querySelector("#gps-trocar").onclick = function () {
    var tmp = elOrigem.value; elOrigem.value = elDestino.value;
    elDestino.value = tmp;
  };

  // ---------------------------------------------------------------- mapa
  function mercator(lat, lon, zoom) {
    var escala = 256 * Math.pow(2, zoom);
    var x = (lon + 180) / 360 * escala;
    var s = Math.sin(Math.max(-85, Math.min(85, lat)) * Math.PI / 180);
    var y = (0.5 - Math.log((1 + s) / (1 - s)) / (4 * Math.PI)) * escala;
    return [x, y];
  }
  function desenharMapa(plano, rota) {
    var caixa = elResultado.querySelector("#gps-mapa");
    if (!caixa) return;
    var pontos = (rota.geometria && rota.geometria.length > 1)
      ? rota.geometria
      : [[plano.origem.lat, plano.origem.lon], [plano.destino.lat, plano.destino.lon]];
    var largura = caixa.clientWidth || 720, altura = 340;
    var lats = pontos.map(function (p) { return p[0]; });
    var lons = pontos.map(function (p) { return p[1]; });
    var zoom = 3;
    for (var z = 16; z >= 3; z--) {
      var a = mercator(Math.max.apply(null, lats), Math.min.apply(null, lons), z);
      var b = mercator(Math.min.apply(null, lats), Math.max.apply(null, lons), z);
      if (b[0] - a[0] <= largura - 60 && b[1] - a[1] <= altura - 60) { zoom = z; break; }
    }
    var centro = mercator((Math.max.apply(null, lats) + Math.min.apply(null, lats)) / 2,
                          (Math.max.apply(null, lons) + Math.min.apply(null, lons)) / 2, zoom);
    function px(lat, lon) {
      var p = mercator(lat, lon, zoom);
      return [p[0] - centro[0] + largura / 2, p[1] - centro[1] + altura / 2];
    }
    var html = "";
    var tileMinX = Math.floor((centro[0] - largura / 2) / 256);
    var tileMaxX = Math.floor((centro[0] + largura / 2) / 256);
    var tileMinY = Math.floor((centro[1] - altura / 2) / 256);
    var tileMaxY = Math.floor((centro[1] + altura / 2) / 256);
    var maxTile = Math.pow(2, zoom);
    for (var tx = tileMinX; tx <= tileMaxX; tx++) {
      for (var ty = tileMinY; ty <= tileMaxY; ty++) {
        if (ty < 0 || ty >= maxTile) continue;
        var txWrap = ((tx % maxTile) + maxTile) % maxTile;
        html += "<img alt='' draggable='false' src='https://tile.openstreetmap.org/" +
          zoom + "/" + txWrap + "/" + ty + ".png' style='left:" +
          (tx * 256 - centro[0] + largura / 2) + "px;top:" +
          (ty * 256 - centro[1] + altura / 2) + "px'" +
          " onerror=\"this.style.display='none'\">";
      }
    }
    var linha = pontos.map(function (p) {
      var q = px(p[0], p[1]); return q[0].toFixed(1) + "," + q[1].toFixed(1);
    }).join(" ");
    html += "<svg viewBox='0 0 " + largura + " " + altura + "' preserveAspectRatio='none'>" +
      "<polyline points='" + linha + "' fill='none' stroke='#2f7bff' " +
      "stroke-width='5' stroke-linejoin='round' stroke-linecap='round' opacity='0.9'/></svg>";
    var po = px(plano.origem.lat, plano.origem.lon);
    var pd = px(plano.destino.lat, plano.destino.lon);
    html += "<span class='gps-marcador' style='left:" + po[0] + "px;top:" + po[1] +
      "px' title='Origem'>🟢</span>" +
      "<span class='gps-marcador' style='left:" + pd[0] + "px;top:" + pd[1] +
      "px' title='Destino'>📍</span>" +
      "<span class='gps-atrib'>© OpenStreetMap contributors · rota OSRM</span>";
    caixa.innerHTML = html;
  }

  // ------------------------------------------------------------ resultado
  function fmtMin(m) {
    return m < 60 ? m + " min" : Math.floor(m / 60) + "h" +
      ("0" + (m % 60)).slice(-2);
  }
  function fmtDist(metros) {
    return metros >= 1000 ? (metros / 1000).toFixed(1).replace(".", ",") + " km"
                          : metros + " m";
  }
  function mostrarPlano(plano) {
    planoAtual = plano;
    var rota = plano.rotas[rotaAtual] || plano.rotas[0];
    var modo = { carro: "de carro", bicicleta: "de bicicleta", pe: "a pé" }[plano.modo] || "";
    var html = "<p class='gps-resumo'>🧭 " + esc(plano.origem.nome.split(",")[0]) +
      " → " + esc(plano.destino.nome.split(",")[0]) + " (" + modo + "): " +
      rota.km + " km · cerca de " + fmtMin(rotaAtual === 0
        ? plano.minutos_estimados : rota.minutos) +
      " · sair " + esc(plano.sair_as) + ", chegar ~" + esc(plano.chegar_as) + "</p>";
    if (plano.nota_transito)
      html += "<p class='muted-note'>⏱ " + esc(plano.nota_transito) +
        " (estimativa típica, não trânsito ao vivo; rota normal " +
        fmtMin(plano.minutos_base) + ").</p>";
    html += "<div id='gps-mapa' aria-label='Mapa com a rota desenhada'></div>";
    if (plano.rotas.length > 1) {
      html += "<div>" + plano.rotas.map(function (r, i) {
        return "<button class='soft-button gps-alt' type='button' data-rota='" + i + "'" +
          (i === rotaAtual ? " aria-pressed='true'" : "") + ">" +
          (i === 0 ? "Rota principal" : "Alternativa " + (i + 1)) + ": " + r.km +
          " km · ~" + fmtMin(r.minutos) +
          (r.vias && r.vias.length ? " por " + esc(r.vias.slice(0, 2).join(", ")) : "") +
          "</button>";
      }).join("") + "</div>";
    }
    if (rota.passos && rota.passos.length) {
      html += "<h3>Instruções passo a passo</h3><ol class='gps-passos'>" +
        rota.passos.map(function (p) {
          return "<li>" + esc(p.instrucao) +
            (p.metros ? " <span class='gps-dist'>(" + fmtDist(p.metros) + ")</span>" : "") +
            "</li>";
        }).join("") + "</ol>" +
        "<p class='muted-note'>Instruções da rota calculada agora — sem " +
        "acompanhamento ao vivo da posição nem recálculo em andamento.</p>";
    }
    html += (plano.clima || []).map(function (c) {
      return "<p>🌦 " + esc(c) + "</p>"; }).join("");
    html += (plano.eventos || []).map(function (e) {
      return "<p>" + esc(e) + "</p>"; }).join("");
    html += "<p class='muted-note'>Nota: sem fonte paga não tenho " +
      "congestionamento/incidentes ao vivo; uso rota real (OSRM/OpenStreetMap), " +
      "estimativa típica de ponta e obras registadas no mapa.</p>";
    elResultado.innerHTML = html;
    elResultado.querySelectorAll("[data-rota]").forEach(function (b) {
      b.onclick = function () {
        rotaAtual = Number(b.dataset.rota);
        mostrarPlano(planoAtual);
      };
    });
    desenharMapa(plano, rota);
  }

  function calcularRota(destinoForcado) {
    var destino = (destinoForcado || elDestino.value).trim();
    var origem = elOrigem.value.trim();
    if (!destino) {
      estado("Indique o destino da rota — sem destino não há rota para calcular.");
      elDestino.focus();
      return;
    }
    if (origem && origem.toLowerCase() === destino.toLowerCase()) {
      estado("Origem e destino são o mesmo lugar — indique um destino diferente.");
      return;
    }
    elGo.disabled = true;
    estado("A calcular rota real, clima e obras registadas no caminho… " +
           "(fontes gratuitas, pode demorar alguns segundos)");
    api("/gps/route", { origem: origem, destino: destino,
      modo: view.querySelector("#gps-modo").value,
      chegar_as: view.querySelector("#gps-chegar").value || "" })
      .then(function (r) {
        elGo.disabled = false;
        if (r.status === "ok" && r.plano && r.plano.rotas && r.plano.rotas.length) {
          rotaAtual = 0;
          mostrarPlano(r.plano);
        } else if (r.status === "ok" && r.result) {
          estado(r.result);
        } else {
          estado("Não consegui calcular: " + (r.result || "resposta inesperada do backend."));
        }
      })
      .catch(function (erro) {
        elGo.disabled = false;
        estado(erro && erro.message === "sessao"
          ? "Sessão local expirada — reabra a Myra e tente outra vez."
          : "Backend offline — abra a Myra (serviço local na porta 8000) " +
            "para calcular a rota.");
      });
  }
  elGo.onclick = function () { calcularRota(""); };
  [elOrigem, elDestino].forEach(function (el) {
    el.addEventListener("keydown", function (e) {
      if (e.key === "Enter") calcularRota("");
    });
  });
  window.addEventListener("myra:gps-rota", function (e) {
    var destino = e.detail && e.detail.destino;
    if (!destino) return;
    elDestino.value = destino;
    abrir(); calcularRota(destino);
  });
})();
