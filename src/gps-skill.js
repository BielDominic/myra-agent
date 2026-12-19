/* Skill GPS e rotas da Myra — vista própria (não é da Agenda).
   Aba centrada no MAPA, como uma app de navegação: mapa OpenStreetMap
   grande com zoom/arrastar/recentrar, pesquisa de endereços sobre o
   mapa com sugestões e auto-complete enquanto escreve (Photon/OSM via
   backend /gps/suggest, com debounce e cache), favoritos/recentes,
   rota desenhada, alternativas e instruções passo a passo.
   Honesto: SEM navegação ao vivo estilo Waze (sem acompanhamento da
   posição, alertas da comunidade ou trânsito ao vivo — isso exige
   fonte paga/chave do utilizador); não há trânsito ao vivo fingido. */
(function () {
  "use strict";
  var API = "http://127.0.0.1:8000";
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;",
               "'": "&#39;" }[c]; });
  }
  function apiGet(path) {
    var req = window.myraAuthFetch
      ? window.myraAuthFetch(API + path, { method: "GET" })
      : fetch(API + path);
    return req.then(function (r) {
      if (r.status === 401 || r.status === 403) throw new Error("sessao");
      return r.json().catch(function () { throw new Error("resposta"); });
    });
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
    "#view-gps>*{flex:0 0 auto}" +
    "#view-gps .gps-cabecalho{display:flex;flex-wrap:wrap;gap:8px;align-items:baseline;justify-content:space-between;margin-bottom:10px}" +
    "#view-gps .gps-cabecalho h1{margin:0}" +
    "#view-gps .gps-shell{position:relative;height:min(72dvh,680px);min-height:460px;border-radius:22px;overflow:hidden;border:1px solid var(--line2);background:#1b2430;box-shadow:0 18px 44px rgba(0,0,0,.28)}" +
    "#gps-mapa{position:absolute;inset:0;cursor:grab;touch-action:none}" +
    "#gps-mapa:active{cursor:grabbing}" +
    "#gps-mapa img{position:absolute;width:256px;height:256px;user-select:none;pointer-events:none}" +
    "body:not([data-theme=light]) #gps-mapa img{filter:invert(90%) hue-rotate(180deg) brightness(.92) contrast(.92) saturate(.65)}" +
    "#gps-mapa svg{position:absolute;inset:0;width:100%;height:100%;pointer-events:none}" +
    "#gps-mapa .gps-atrib{position:absolute;right:6px;bottom:4px;font-size:11px;background:rgba(0,0,0,.55);color:#fff;padding:1px 6px;border-radius:6px;z-index:3}" +
    "#gps-mapa .gps-marcador{position:absolute;transform:translate(-50%,-100%);font-size:22px;z-index:2;text-shadow:0 1px 3px rgba(0,0,0,.8);pointer-events:none}" +
    "#gps-mapa .gps-eu{position:absolute;transform:translate(-50%,-50%);width:16px;height:16px;border-radius:50%;background:#2f7bff;border:3px solid #fff;box-shadow:0 1px 6px rgba(0,0,0,.6);z-index:2;pointer-events:none}" +
    ".gps-busca{position:absolute;top:14px;left:14px;z-index:5;width:min(430px,calc(100% - 28px));background:var(--panel);color:var(--text);border:1px solid var(--line2);border-radius:18px;padding:12px;box-shadow:0 16px 40px rgba(0,0,0,.35)}" +
    ".gps-campo{position:relative;display:flex;align-items:center;gap:8px;background:var(--panel2,var(--panel));border:1px solid var(--line2);border-radius:999px;padding:0 8px 0 14px;min-height:48px}" +
    ".gps-campo:focus-within{outline:2px solid var(--text);outline-offset:1px}" +
    ".gps-campo .gps-icone{flex:0 0 auto;opacity:.8}" +
    ".gps-campo input{flex:1;min-width:0;border:0;background:transparent;color:var(--text);font-size:16px;min-height:46px;outline:none}" +
    ".gps-campo input::placeholder{color:var(--muted)}" +
    ".gps-limpar{flex:0 0 auto;border:0;background:transparent;color:var(--muted);font-size:18px;width:34px;height:34px;border-radius:50%;cursor:pointer;display:none}" +
    ".gps-campo.tem-texto .gps-limpar{display:block}" +
    ".gps-origem-linha{display:flex;gap:8px;align-items:stretch;margin-top:8px}" +
    ".gps-origem-linha .gps-campo{flex:1;min-height:42px}" +
    ".gps-origem-linha .gps-campo input{min-height:40px;font-size:14px}" +
    ".gps-sugestoes{position:absolute;top:calc(100% + 6px);left:0;right:0;z-index:6;background:var(--panel);color:var(--text);border:1px solid var(--line2);border-radius:14px;box-shadow:0 16px 40px rgba(0,0,0,.4);overflow:hidden;max-height:min(46dvh,380px);overflow-y:auto;display:none}" +
    ".gps-sugestoes.aberta{display:block}" +
    ".gps-sugestao{display:flex;gap:10px;align-items:flex-start;width:100%;text-align:left;border:0;background:transparent;color:var(--text);padding:10px 12px;cursor:pointer;font:inherit}" +
    ".gps-sugestao:hover,.gps-sugestao.ativa{background:var(--panel2,rgba(127,127,127,.15))}" +
    ".gps-sugestao .gps-sug-icone{flex:0 0 auto;margin-top:1px}" +
    ".gps-sugestao .gps-sug-nome{font-weight:600;line-height:1.25}" +
    ".gps-sugestao .gps-sug-end{color:var(--muted);font-size:.88em;line-height:1.3}" +
    ".gps-sugestao .gps-sug-dist{margin-left:auto;flex:0 0 auto;color:var(--muted);font-size:.88em}" +
    ".gps-sug-estado{padding:12px;color:var(--muted)}" +
    ".gps-sug-titulo{padding:8px 12px 2px;color:var(--muted);font-size:.8em;text-transform:uppercase;letter-spacing:.06em}" +
    ".gps-controlos{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-top:10px}" +
    ".gps-controlos select,.gps-controlos input[type=time]{border-radius:999px;padding:8px 12px;min-height:40px;background:var(--panel2,var(--panel));color:var(--text);border:1px solid var(--line2)}" +
    ".gps-controlos label{display:flex;gap:6px;align-items:center;color:var(--muted);font-size:.92em}" +
    ".gps-mapa-ctrls{position:absolute;right:14px;top:14px;z-index:5;display:flex;flex-direction:column;gap:8px}" +
    ".gps-mapa-ctrls button{width:44px;height:44px;border-radius:14px;border:1px solid var(--line2);background:var(--panel);color:var(--text);font-size:20px;cursor:pointer;box-shadow:0 8px 24px rgba(0,0,0,.3)}" +
    "#gps-favoritos{margin-top:10px;display:flex;flex-wrap:wrap;gap:6px;align-items:center}" +
    ".gps-fav{margin:0}" +
    "#gps-resultado{margin-top:14px;line-height:1.55;height:auto!important;max-height:none!important;overflow:visible;background:var(--panel);border:1px solid var(--line2);border-radius:18px;padding:16px 18px}" +
    "#gps-resultado:empty{display:none}" +
    ".gps-resumo{font-size:1.15em;font-weight:600;margin-top:0}" +
    ".gps-alt{margin:4px 6px 4px 0}" +
    ".gps-passos{margin:8px 0;padding-left:22px}" +
    ".gps-passos li{margin:3px 0}" +
    ".gps-passos .gps-dist{opacity:.75;font-size:.92em}" +
    "#gps-estado{white-space:pre-line}" +
    "@media(max-width:700px){#view-gps .gps-shell{height:calc(100dvh - 190px);min-height:500px}.gps-busca{top:8px;left:8px;width:calc(100% - 16px)}.gps-mapa-ctrls{right:8px;top:auto;bottom:28px}}";
  document.head.appendChild(style);

  function campoHtml(id, icone, placeholder, rotulo) {
    return "<div class='gps-campo'><span class='gps-icone' aria-hidden='true'>" +
      icone + "</span><input id='" + id + "' placeholder='" + placeholder +
      "' aria-label='" + rotulo + "' role='combobox' aria-expanded='false' " +
      "aria-autocomplete='list' aria-controls='" + id + "-sugestoes' " +
      "autocomplete='off' spellcheck='false'>" +
      "<button class='gps-limpar' type='button' data-limpar='" + id +
      "' title='Limpar' aria-label='Limpar " + rotulo.toLowerCase() + "'>×</button>" +
      "<div class='gps-sugestoes' id='" + id + "-sugestoes' role='listbox' " +
      "aria-label='Sugestões de " + rotulo.toLowerCase() + "'></div></div>";
  }

  var view = document.createElement("section");
  view.className = "view page-view"; view.id = "view-gps";
  view.innerHTML =
    "<div class='gps-cabecalho'><h1>🧭 GPS</h1>" +
    "<span class='muted-note'>Mapa e rota reais (OpenStreetMap/OSRM), " +
    "pesquisa com sugestões. Sem trânsito ao vivo nem navegação " +
    "acompanhada estilo Waze — não há fonte paga ligada, e nada é fingido.</span></div>" +
    "<div class='gps-shell'>" +
    "<div id='gps-mapa' aria-label='Mapa'></div>" +
    "<div class='gps-busca' aria-label='Pesquisar rota'>" +
    campoHtml("gps-destino", "🔎", "Pesquisar destino ou endereço…", "Destino") +
    "<div class='gps-origem-linha'>" +
    campoHtml("gps-origem", "🟢", "Origem (vazio = minha cidade)", "Origem") +
    "<button class='soft-button' id='gps-trocar' type='button' title='Trocar origem e destino' aria-label='Trocar origem e destino'>⇄</button></div>" +
    "<div class='gps-controlos'>" +
    "<select id='gps-modo' aria-label='Modo'><option value='carro'>🚗 Carro</option>" +
    "<option value='bicicleta'>🚲 Bicicleta</option><option value='pe'>🚶 A pé</option></select>" +
    "<label>Chegar às <input id='gps-chegar' type='time' aria-label='Hora de chegada (opcional)'></label>" +
    "<button class='soft-button' id='gps-localizacao' type='button'>📍 Minha localização</button>" +
    "<button class='soft-button' id='gps-fav-guardar' type='button'>☆ Guardar</button>" +
    "<button class='primary-button' id='gps-go' type='button'>Calcular rota</button>" +
    "</div></div>" +
    "<div class='gps-mapa-ctrls'>" +
    "<button type='button' id='gps-zoom-mais' title='Aproximar' aria-label='Aproximar mapa'>+</button>" +
    "<button type='button' id='gps-zoom-menos' title='Afastar' aria-label='Afastar mapa'>−</button>" +
    "<button type='button' id='gps-recentrar' title='Minha localização' aria-label='Centrar na minha localização'>◎</button>" +
    "<button type='button' id='gps-ver-rota' title='Ver rota inteira' aria-label='Ver rota inteira no mapa'>⛶</button>" +
    "</div></div>" +
    "<div id='gps-favoritos' aria-label='Destinos favoritos'></div>" +
    "<div id='gps-resultado' role='status'></div>" +
    "<p class='muted-note'>Peça à Myra no chat, widget ou voz e ela " +
    "interage aqui ao vivo: “mostra o Aeroporto de Lisboa no mapa”, " +
    "“traça rota até ao Porto”, “muda o destino para Coimbra”, " +
    "“aproxima o mapa”, “o que há perto daqui?”, “guarda nos " +
    "favoritos”, “limpa a rota”. Itens da Agenda com " +
    "local têm botão 🧭 Rota. Instruções passo a passo são as da rota " +
    "calculada — sem acompanhamento ao vivo da posição.</p>";
  main.insertBefore(view, main.querySelector(".statusbar"));

  var elOrigem = view.querySelector("#gps-origem");
  var elDestino = view.querySelector("#gps-destino");
  var elResultado = view.querySelector("#gps-resultado");
  var elGo = view.querySelector("#gps-go");
  var elMapa = view.querySelector("#gps-mapa");
  var planoAtual = null, rotaAtual = 0;
  var minhaLoc = null;              // {lat, lon} quando o aparelho a dá
  var mapa = { lat: 39.5, lon: -8.0, zoom: 6 };   // Portugal, antes de saber onde está
  var marcadores = { origem: null, destino: null, eu: null };
  var rotaPontos = null;
  var marcadoresPoi = [];
  var mapaDesenhado = false;

  function abrir() {
    document.querySelectorAll(".view").forEach(function (v) {
      v.classList.toggle("active", v.id === "view-gps"); });
    document.querySelectorAll(".nav-item").forEach(function (b) {
      b.classList.toggle("active", b.dataset.view === "gps"); });
    var ctx = document.getElementById("top-context");
    if (ctx) ctx.textContent = "GPS e rotas";
    requestAnimationFrame(desenharMapa);
  }
  btn.addEventListener("click", abrir);

  function estado(texto) {
    elResultado.innerHTML = "<p class='muted-note' id='gps-estado'></p>";
    elResultado.querySelector("#gps-estado").textContent = texto;
  }

  // ---------------------------------------------------------------- mapa
  function mercator(lat, lon, zoom) {
    var escala = 256 * Math.pow(2, zoom);
    var x = (lon + 180) / 360 * escala;
    var s = Math.sin(Math.max(-85, Math.min(85, lat)) * Math.PI / 180);
    var y = (0.5 - Math.log((1 + s) / (1 - s)) / (4 * Math.PI)) * escala;
    return [x, y];
  }
  function inversa(x, y, zoom) {
    var escala = 256 * Math.pow(2, zoom);
    var lon = x / escala * 360 - 180;
    var n = Math.PI - 2 * Math.PI * y / escala;
    var lat = 180 / Math.PI * Math.atan(0.5 * (Math.exp(n) - Math.exp(-n)));
    return [lat, lon];
  }
  function desenharMapa() {
    var largura = elMapa.clientWidth, altura = elMapa.clientHeight;
    if (!largura || !altura) return;
    mapaDesenhado = true;
    var centro = mercator(mapa.lat, mapa.lon, mapa.zoom);
    function px(lat, lon) {
      var p = mercator(lat, lon, mapa.zoom);
      return [p[0] - centro[0] + largura / 2, p[1] - centro[1] + altura / 2];
    }
    var html = "";
    var tileMinX = Math.floor((centro[0] - largura / 2) / 256);
    var tileMaxX = Math.floor((centro[0] + largura / 2) / 256);
    var tileMinY = Math.floor((centro[1] - altura / 2) / 256);
    var tileMaxY = Math.floor((centro[1] + altura / 2) / 256);
    var maxTile = Math.pow(2, mapa.zoom);
    for (var tx = tileMinX; tx <= tileMaxX; tx++) {
      for (var ty = tileMinY; ty <= tileMaxY; ty++) {
        if (ty < 0 || ty >= maxTile) continue;
        var txWrap = ((tx % maxTile) + maxTile) % maxTile;
        html += "<img alt='' draggable='false' src='https://tile.openstreetmap.org/" +
          mapa.zoom + "/" + txWrap + "/" + ty + ".png' style='left:" +
          (tx * 256 - centro[0] + largura / 2) + "px;top:" +
          (ty * 256 - centro[1] + altura / 2) + "px'" +
          " onerror=\"this.style.display='none'\">";
      }
    }
    if (rotaPontos && rotaPontos.length > 1) {
      var linha = rotaPontos.map(function (p) {
        var q = px(p[0], p[1]); return q[0].toFixed(1) + "," + q[1].toFixed(1);
      }).join(" ");
      html += "<svg viewBox='0 0 " + largura + " " + altura + "' preserveAspectRatio='none'>" +
        "<polyline points='" + linha + "' fill='none' stroke='#2f7bff' " +
        "stroke-width='6' stroke-linejoin='round' stroke-linecap='round' opacity='0.9'/></svg>";
    }
    if (marcadores.origem) {
      var po = px(marcadores.origem.lat, marcadores.origem.lon);
      html += "<span class='gps-marcador' style='left:" + po[0] + "px;top:" + po[1] +
        "px' title='Origem: " + esc(marcadores.origem.nome || "") + "'>🟢</span>";
    }
    if (marcadores.destino) {
      var pd = px(marcadores.destino.lat, marcadores.destino.lon);
      html += "<span class='gps-marcador' style='left:" + pd[0] + "px;top:" + pd[1] +
        "px' title='Destino: " + esc(marcadores.destino.nome || "") + "'>📍</span>";
    }
    marcadoresPoi.forEach(function (poi) {
      var pp = px(poi.lat, poi.lon);
      html += "<span class='gps-marcador' style='left:" + pp[0] + "px;top:" +
        pp[1] + "px' title='" + esc(poi.nome) + "'>📌</span>";
    });
    if (marcadores.eu) {
      var pe = px(marcadores.eu.lat, marcadores.eu.lon);
      html += "<span class='gps-eu' style='left:" + pe[0] + "px;top:" + pe[1] +
        "px' title='Minha localização'></span>";
    }
    html += "<span class='gps-atrib'>© OpenStreetMap contributors · rota OSRM · " +
      "sugestões Photon</span>";
    elMapa.innerHTML = html;
  }
  function centrarEm(lat, lon, zoom) {
    mapa.lat = lat; mapa.lon = lon;
    if (zoom) mapa.zoom = Math.max(3, Math.min(18, zoom));
    desenharMapa();
  }
  function verPontos(pontos) {
    if (!pontos || !pontos.length) return;
    var largura = elMapa.clientWidth || 720, altura = elMapa.clientHeight || 480;
    var lats = pontos.map(function (p) { return p[0]; });
    var lons = pontos.map(function (p) { return p[1]; });
    var zoom = 3;
    for (var z = 16; z >= 3; z--) {
      var a = mercator(Math.max.apply(null, lats), Math.min.apply(null, lons), z);
      var b = mercator(Math.min.apply(null, lats), Math.max.apply(null, lons), z);
      if (b[0] - a[0] <= largura - 90 && b[1] - a[1] <= altura - 150) { zoom = z; break; }
    }
    centrarEm((Math.max.apply(null, lats) + Math.min.apply(null, lats)) / 2,
              (Math.max.apply(null, lons) + Math.min.apply(null, lons)) / 2, zoom);
  }
  view.querySelector("#gps-zoom-mais").onclick = function () {
    centrarEm(mapa.lat, mapa.lon, mapa.zoom + 1); };
  view.querySelector("#gps-zoom-menos").onclick = function () {
    centrarEm(mapa.lat, mapa.lon, mapa.zoom - 1); };
  view.querySelector("#gps-ver-rota").onclick = function () {
    if (rotaPontos) verPontos(rotaPontos);
    else if (marcadores.destino)
      centrarEm(marcadores.destino.lat, marcadores.destino.lon, 14);
  };
  var arrasto = null;
  elMapa.addEventListener("pointerdown", function (e) {
    arrasto = { x: e.clientX, y: e.clientY, centro: mercator(mapa.lat, mapa.lon, mapa.zoom) };
    elMapa.setPointerCapture(e.pointerId);
  });
  elMapa.addEventListener("pointermove", function (e) {
    if (!arrasto) return;
    var ll = inversa(arrasto.centro[0] - (e.clientX - arrasto.x),
                     arrasto.centro[1] - (e.clientY - arrasto.y), mapa.zoom);
    mapa.lat = Math.max(-85, Math.min(85, ll[0]));
    mapa.lon = ((ll[1] + 540) % 360) - 180;
    desenharMapa();
  });
  ["pointerup", "pointercancel"].forEach(function (ev) {
    elMapa.addEventListener(ev, function () { arrasto = null; });
  });
  elMapa.addEventListener("dblclick", function () {
    centrarEm(mapa.lat, mapa.lon, mapa.zoom + 1); });
  new MutationObserver(function () {
    if (mapaDesenhado && view.classList.contains("active")) desenharMapa();
  }).observe(document.body, { attributes: true, attributeFilter: ["data-theme"] });
  window.addEventListener("resize", function () {
    if (mapaDesenhado && view.classList.contains("active")) desenharMapa();
  });


  // ------------------------------------------------- favoritos e recentes
  var favoritosBackend = null;  // null = ainda não sincronizou
  function favoritos() {
    if (favoritosBackend) return favoritosBackend;
    try {
      return JSON.parse(localStorage.getItem("myra-gps-favoritos") || "[]")
        .map(function (f) {
          return typeof f === "string" ? { nome: f } : f; });
    } catch (e) { return []; }
  }
  function guardarFavoritos(lista) {
    favoritosBackend = lista;
    try { localStorage.setItem("myra-gps-favoritos", JSON.stringify(lista)); }
    catch (e) {}
    sincronizarEstado({ favoritos: lista });
  }
  function recentes() {
    try { return JSON.parse(localStorage.getItem("myra-gps-recentes") || "[]"); }
    catch (e) { return []; }
  }
  function guardarRecente(item) {
    if (!item || item.lat == null) return;
    var lista = recentes().filter(function (r) {
      return !(r.nome === item.nome && r.lat === item.lat && r.lon === item.lon); });
    lista.unshift({ nome: item.nome, endereco: item.endereco || "",
                    lat: item.lat, lon: item.lon });
    try { localStorage.setItem("myra-gps-recentes", JSON.stringify(lista.slice(0, 6))); }
    catch (e) {}
  }
  function desenharFavoritos() {
    var caixa = view.querySelector("#gps-favoritos");
    var favs = favoritos();
    caixa.innerHTML = favs.length
      ? "<span class='muted-note'>Favoritos: </span>" + favs.map(function (f, i) {
          return "<button class='soft-button gps-fav' type='button' data-fav='" + i +
            "'>★ " + esc(f.nome) + "</button>" +
            "<button class='soft-button gps-fav' type='button' data-fav-apagar='" + i +
            "' title='Remover favorito' aria-label='Remover " + esc(f.nome) + "'>×</button>";
        }).join("")
      : "";
    caixa.querySelectorAll("[data-fav]").forEach(function (b) {
      b.onclick = function () {
        var fav = favoritos()[Number(b.dataset.fav)] || {};
        definirCampo(elDestino, fav.nome || "",
                     fav.lat != null ? fav : null);
        if (fav.lat != null) marcadores.destino = fav;
        calcularRota("");
      };
    });
    caixa.querySelectorAll("[data-fav-apagar]").forEach(function (b) {
      b.onclick = function () {
        var favs2 = favoritos();
        favs2.splice(Number(b.dataset.favApagar), 1);
        guardarFavoritos(favs2);
        desenharFavoritos();
      };
    });
  }
  view.querySelector("#gps-fav-guardar").onclick = function () {
    var destino = elDestino.value.trim();
    if (!destino) { estado("Escreva um destino antes de guardar como favorito."); return; }
    var favs = favoritos();
    if (!favs.some(function (f) { return f.nome === destino; })) {
      var coords = coordsDoCampo(elDestino);
      favs.push(coords || { nome: destino });
    }
    guardarFavoritos(favs.slice(-12));
    desenharFavoritos();
  };
  desenharFavoritos();

  function definirCampo(input, valor, coords) {
    input.value = valor;
    if (coords && coords.lat != null) {
      input.dataset.lat = coords.lat; input.dataset.lon = coords.lon;
      input.dataset.nome = coords.nome || valor;
    } else {
      delete input.dataset.lat; delete input.dataset.lon; delete input.dataset.nome;
    }
    input.closest(".gps-campo").classList.toggle("tem-texto", !!valor);
  }
  function coordsDoCampo(input) {
    if (input.dataset.lat == null) return null;
    return { nome: input.dataset.nome || input.value,
             lat: Number(input.dataset.lat), lon: Number(input.dataset.lon) };
  }
  view.querySelectorAll("[data-limpar]").forEach(function (b) {
    b.onclick = function () {
      var input = view.querySelector("#" + b.dataset.limpar);
      definirCampo(input, "", null);
      if (input === elDestino) marcadores.destino = null;
      if (input === elOrigem) marcadores.origem = null;
      desenharMapa(); input.focus();
    };
  });

  // ---------------------------------------------------------- localização
  function pedirLocalizacao(aoObter) {
    if (!navigator.geolocation) {
      estado("Localização não disponível neste aparelho — escreva a origem " +
             "ou defina a cidade nas configurações do resumo diário.");
      return;
    }
    estado("A pedir a sua localização ao aparelho…");
    navigator.geolocation.getCurrentPosition(function (pos) {
      minhaLoc = { lat: pos.coords.latitude, lon: pos.coords.longitude };
      marcadores.eu = minhaLoc;
      aoObter(minhaLoc);
    }, function (erro) {
      estado(erro && erro.code === 1
        ? "Permissão de localização negada — a Myra não sabe onde está. " +
          "Escreva a origem manualmente ou permita a localização nas " +
          "definições do aparelho/navegador."
        : "Não consegui obter a localização agora — escreva a origem " +
          "manualmente ou tente outra vez.");
    }, { timeout: 10000 });
  }
  function usarMinhaLocalizacao() {
    pedirLocalizacao(function (loc) {
      definirCampo(elOrigem, "Minha localização",
                   { nome: "Minha localização", lat: loc.lat, lon: loc.lon });
      marcadores.origem = { nome: "Minha localização", lat: loc.lat, lon: loc.lon };
      centrarEm(loc.lat, loc.lon, Math.max(mapa.zoom, 13));
      estado("Origem: sua localização. Pesquise o destino — as sugestões " +
             "mostram a distância até si.");
      elDestino.focus();
    });
  }
  view.querySelector("#gps-localizacao").onclick = usarMinhaLocalizacao;
  view.querySelector("#gps-recentrar").onclick = function () {
    if (minhaLoc) centrarEm(minhaLoc.lat, minhaLoc.lon, Math.max(mapa.zoom, 13));
    else pedirLocalizacao(function (loc) {
      centrarEm(loc.lat, loc.lon, 13);
      estado("Mapa centrado na sua localização.");
    });
  };
  view.querySelector("#gps-trocar").onclick = function () {
    var valor = elOrigem.value, coords = coordsDoCampo(elOrigem);
    definirCampo(elOrigem, elDestino.value, coordsDoCampo(elDestino));
    definirCampo(elDestino, valor, coords);
    var m = marcadores.origem;
    marcadores.origem = marcadores.destino; marcadores.destino = m;
    desenharMapa();
  };

  // ------------------------------------------- pesquisa com auto-complete
  // Debounce de 350 ms, mínimo de 3 caracteres, cache por consulta e
  // sequência anti-respostas-atrasadas: sem tempestade de pedidos.
  var cacheSugestoes = {};
  var fecharSugestoes = [];  // só uma lista aberta de cada vez
  function fmtDistancia(km) {
    return km < 1 ? Math.round(km * 1000) + " m"
                  : km.toFixed(1).replace(".", ",") + " km";
  }
  function ligarAutoComplete(input, papel) {
    var caixa = view.querySelector("#" + input.id + "-sugestoes");
    var itens = [], ativo = -1, temporizador = null, sequencia = 0;

    function fechar() {
      clearTimeout(temporizador); sequencia++;
      caixa.classList.remove("aberta"); caixa.innerHTML = "";
      input.setAttribute("aria-expanded", "false");
      input.removeAttribute("aria-activedescendant");
      itens = []; ativo = -1;
    }
    function abrirCaixa(html) {
      fecharSugestoes.forEach(function (f) { if (f !== fechar) f(); });
      caixa.innerHTML = html;
      caixa.classList.add("aberta");
      input.setAttribute("aria-expanded", "true");
      caixa.querySelectorAll("[data-sug]").forEach(function (b) {
        b.addEventListener("mousedown", function (e) {
          e.preventDefault();
          escolher(itens[Number(b.dataset.sug)]);
        });
      });
    }
    function linhaEstado(texto) {
      itens = []; ativo = -1;
      abrirCaixa("<div class='gps-sug-estado'>" + esc(texto) + "</div>");
    }
    function mostrarItens(lista, titulo) {
      itens = lista; ativo = -1;
      if (!lista.length) {
        linhaEstado("Sem resultados para “" + input.value.trim() +
                    "” — verifique a ortografia ou acrescente a cidade.");
        return;
      }
      abrirCaixa((titulo ? "<div class='gps-sug-titulo'>" + esc(titulo) + "</div>" : "") +
        lista.map(function (item, i) {
          return "<button class='gps-sugestao' type='button' role='option' " +
            "id='" + input.id + "-sug-" + i + "' data-sug='" + i + "'>" +
            "<span class='gps-sug-icone' aria-hidden='true'>" +
            esc(item.icone || "📍") + "</span><span><span class='gps-sug-nome'>" +
            esc(item.nome) + "</span>" +
            (item.endereco ? "<br><span class='gps-sug-end'>" +
              esc(item.endereco) + "</span>" : "") + "</span>" +
            (item.distancia_km != null
              ? "<span class='gps-sug-dist'>" + fmtDistancia(item.distancia_km) + "</span>"
              : "") + "</button>";
        }).join(""));
    }
    function atalhos() {
      var lista = [];
      if (papel === "origem")
        lista.push({ nome: "Minha localização", endereco: "usar a posição do aparelho",
                     icone: "◎", acao: "localizacao" });
      recentes().forEach(function (r) {
        lista.push({ nome: r.nome, endereco: r.endereco, lat: r.lat,
                     lon: r.lon, icone: "🕘" }); });
      favoritos().forEach(function (f) {
        lista.push({ nome: f.nome, endereco: "favorito", icone: "★",
                     lat: f.lat, lon: f.lon }); });
      if (lista.length) mostrarItens(lista, papel === "origem" ? "Origem" : "Recentes e favoritos");
      else fechar();
    }
    function escolher(item) {
      if (!item) return;
      fechar();
      if (item.acao === "localizacao") { usarMinhaLocalizacao(); return; }
      var coords = item.lat != null
        ? { nome: item.nome, lat: item.lat, lon: item.lon } : null;
      definirCampo(input, item.nome, coords);
      if (coords) {
        marcadores[papel] = coords;
        guardarRecente(item);
        centrarEm(coords.lat, coords.lon, Math.max(mapa.zoom, 14));
      }
      // Escolher destino prepara/mostra a rota; escolher origem com
      // destino já indicado também recalcula.
      if (papel === "destino" || elDestino.value.trim()) calcularRota("");
    }
    function pesquisar() {
      var consulta = input.value.trim();
      if (consulta.length < 3) { atalhos(); return; }
      var chave = consulta.toLowerCase() +
        (minhaLoc ? "|" + minhaLoc.lat.toFixed(2) + "," + minhaLoc.lon.toFixed(2) : "");
      if (cacheSugestoes[chave]) { mostrarItens(cacheSugestoes[chave]); return; }
      var minhaSequencia = ++sequencia;
      linhaEstado("A pesquisar endereços…");
      var payload = { q: consulta, limite: 6 };
      if (minhaLoc) { payload.lat = minhaLoc.lat; payload.lon = minhaLoc.lon; }
      api("/gps/suggest", payload).then(function (r) {
        if (minhaSequencia !== sequencia) return;   // resposta atrasada
        if (r.status === "ok") {
          cacheSugestoes[chave] = r.sugestoes || [];
          mostrarItens(cacheSugestoes[chave]);
        } else {
          linhaEstado("Não consegui pesquisar: " +
                      (r.result || "resposta inesperada do backend."));
        }
      }).catch(function (erro) {
        if (minhaSequencia !== sequencia) return;
        linhaEstado(erro && erro.message === "sessao"
          ? "Sessão local expirada — reabra a Myra e tente outra vez."
          : "Backend offline — abra a Myra para pesquisar endereços.");
      });
    }
    input.addEventListener("input", function () {
      input.closest(".gps-campo").classList.toggle("tem-texto", !!input.value);
      delete input.dataset.lat; delete input.dataset.lon; delete input.dataset.nome;
      clearTimeout(temporizador);
      temporizador = setTimeout(pesquisar, 350);
    });
    input.addEventListener("focus", function () {
      if (input.value.trim().length < 3) atalhos();
    });
    input.addEventListener("blur", function () {
      setTimeout(fechar, 150);
    });
    input.addEventListener("keydown", function (e) {
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        if (!itens.length) return;
        e.preventDefault();
        ativo = e.key === "ArrowDown"
          ? Math.min(itens.length - 1, ativo + 1)
          : Math.max(0, ativo - 1);
        caixa.querySelectorAll("[data-sug]").forEach(function (b, i) {
          b.classList.toggle("ativa", i === ativo);
          if (i === ativo) {
            input.setAttribute("aria-activedescendant", b.id);
            b.scrollIntoView({ block: "nearest" });
          }
        });
      } else if (e.key === "Enter") {
        e.preventDefault();
        if (ativo >= 0 && itens[ativo]) escolher(itens[ativo]);
        else { fechar(); calcularRota(""); }
      } else if (e.key === "Escape") {
        fechar();
      }
    });
    return fechar;
  }
  fecharSugestoes.push(ligarAutoComplete(elDestino, "destino"));
  fecharSugestoes.push(ligarAutoComplete(elOrigem, "origem"));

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
    marcadores.origem = plano.origem;
    marcadores.destino = plano.destino;
    rotaPontos = (rota.geometria && rota.geometria.length > 1)
      ? rota.geometria
      : [[plano.origem.lat, plano.origem.lon], [plano.destino.lat, plano.destino.lon]];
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
    verPontos(rotaPontos);
  }

  function calcularRota(destinoForcado) {
    var destino = (destinoForcado || elDestino.value).trim();
    var origem = elOrigem.value.trim();
    if (!destino) {
      estado("Indique o destino da rota — pesquise um endereço ou lugar " +
             "no campo sobre o mapa.");
      elDestino.focus();
      return;
    }
    if (origem && origem.toLowerCase() === destino.toLowerCase() &&
        !coordsDoCampo(elDestino)) {
      estado("Origem e destino são o mesmo lugar — indique um destino diferente.");
      return;
    }
    elGo.disabled = true;
    estado("A calcular rota real, clima e obras registadas no caminho… " +
           "(fontes gratuitas, pode demorar alguns segundos)");
    api("/gps/route", { origem: origem, destino: destino,
      origem_coords: coordsDoCampo(elOrigem),
      destino_coords: coordsDoCampo(elDestino),
      modo: view.querySelector("#gps-modo").value,
      chegar_as: view.querySelector("#gps-chegar").value || "" })
      .then(function (r) {
        elGo.disabled = false;
        if (r.status === "ok" && r.plano && r.plano.rotas && r.plano.rotas.length) {
          rotaAtual = 0;
          guardarRecente({ nome: r.plano.destino.nome.split(",")[0],
                           endereco: r.plano.destino.nome,
                           lat: r.plano.destino.lat, lon: r.plano.destino.lon });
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
  window.addEventListener("myra:gps-rota", function (e) {
    var destino = e.detail && e.detail.destino;
    if (!destino) return;
    definirCampo(elDestino, destino, null);
    abrir(); calcularRota(destino);
  });

  // ------------------- Myra interage no mapa (chat/widget/voz/planner)
  // O estado vive no backend; comandos do agente chegam por eventos
  // (polling /gps/events) e a aba aplica ao vivo. A UI sincroniza de
  // volta centro/campos/favoritos/localização (só com consentimento).
  var ultimoSeq = 0, sincronizando = false;
  function sincronizarEstado(extra) {
    var payload = extra || {};
    payload.centro = { lat: mapa.lat, lon: mapa.lon, zoom: mapa.zoom };
    payload.modo = view.querySelector("#gps-modo").value;
    payload.rota_atual = rotaAtual;
    if (marcadores.origem) payload.origem = marcadores.origem;
    if (marcadores.destino) payload.destino = marcadores.destino;
    if (minhaLoc) payload.minha_localizacao = minhaLoc;
    if (!extra || !extra.favoritos) payload.favoritos = favoritos();
    payload.recentes = recentes();
    api("/gps/state", payload).catch(function () {});
  }
  function aplicarEstadoAgente(estadoMapa, acao) {
    if (!estadoMapa) return;
    if (estadoMapa.favoritos) {
      favoritosBackend = estadoMapa.favoritos;
      desenharFavoritos();
    }
    if (estadoMapa.modo) view.querySelector("#gps-modo").value = estadoMapa.modo;
    if (acao === "abrir" || estadoMapa.aberto) abrir();
    if (acao === "pedir_localizacao") {
      pedirLocalizacao(function (loc) {
        sincronizarEstado({ minha_localizacao: loc });
        centrarEm(loc.lat, loc.lon, Math.max(mapa.zoom, 13));
        estado("Mapa centrado na sua localização, como pediu à Myra.");
      });
      return;
    }
    if (acao === "limpar") {
      planoAtual = null; rotaPontos = null; marcadoresPoi = [];
      marcadores.destino = null;
      definirCampo(elDestino, "", null);
      elResultado.innerHTML = "";
      estado("Rota limpa, como pediu à Myra.");
      desenharMapa();
      return;
    }
    if (estadoMapa.origem) {
      marcadores.origem = estadoMapa.origem;
      definirCampo(elOrigem, estadoMapa.origem.nome,
                   estadoMapa.origem.lat != null ? estadoMapa.origem : null);
    }
    if (estadoMapa.destino) {
      marcadores.destino = estadoMapa.destino;
      definirCampo(elDestino, estadoMapa.destino.nome,
                   estadoMapa.destino.lat != null ? estadoMapa.destino : null);
    }
    if (estadoMapa.pois) marcadoresPoi = estadoMapa.pois;
    if (estadoMapa.plano && (acao === "plano" || acao === "alternativa")) {
      rotaAtual = estadoMapa.rota_atual || 0;
      mostrarPlano(estadoMapa.plano);
      return;
    }
    if (estadoMapa.centro) {
      centrarEm(estadoMapa.centro.lat, estadoMapa.centro.lon,
                estadoMapa.centro.zoom);
    } else {
      desenharMapa();
    }
    if (acao === "pois" && estadoMapa.pois && estadoMapa.pois.length) {
      estado("Perto daqui: " + estadoMapa.pois.slice(0, 5).map(function (poi) {
        return poi.nome + " (" + fmtDistancia(poi.distancia_km) + ")";
      }).join("; ") + ". Marcados no mapa 📌.");
    }
    if (acao === "sugestoes" && estadoMapa.sugestoes) {
      estado(estadoMapa.sugestoes.length
        ? "Sugestões da Myra: " + estadoMapa.sugestoes.map(function (sug) {
            return sug.nome; }).join("; ") + "."
        : "Sem sugestões para essa pesquisa.");
    }
  }
  function sondarEventosAgente() {
    if (sincronizando || document.hidden) return;
    var view=document.getElementById("view-gps");
    if (view && !view.classList.contains("active")) return;
    sincronizando = true;
    apiGet("/gps/events?desde=" + ultimoSeq).then(function (r) {
      sincronizando = false;
      (r.eventos || []).forEach(function (evento) {
        ultimoSeq = Math.max(ultimoSeq, evento.seq || 0);
        aplicarEstadoAgente(evento.estado, evento.acao);
      });
      if (r.seq != null && !(r.eventos || []).length)
        ultimoSeq = Math.max(ultimoSeq, r.seq);
    }).catch(function () { sincronizando = false; });
  }
  // Estado inicial: favoritos/recentes do backend (a Myra vê os mesmos)
  // e seq atual, para só aplicar comandos novos.
  apiGet("/gps/state").then(function (r) {
    if (r.estado) {
      ultimoSeq = r.estado.seq || 0;
      if (r.estado.favoritos && r.estado.favoritos.length) {
        favoritosBackend = r.estado.favoritos;
        desenharFavoritos();
      }
      sincronizarEstado({});  // migra favoritos locais antigos
    }
  }).catch(function () {});
  setInterval(sondarEventosAgente, 2000);
  elMapa.addEventListener("pointerup", function () { sincronizarEstado({}); });
})();

