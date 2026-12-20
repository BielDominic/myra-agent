/* Resumo diário configurável: e-mails, trânsito, clima, calendário,
   tarefas e notícias. Decisões do utilizador: SEM resumo diário no
   widget (nem cartão, nem pílula, nem disparo; o script nem é
   carregado pelo index.html do widget) e na plataforma só aparece
   quando pede explicitamente ("Ver agora" nas configurações) --
   nunca disparo automático a sobrepor-se ao chat (evidência
   0.26.44). Leitura em voz opcional.
   Privacidade: seções sensíveis só leem com consentimento marcado. */
(function () {
  "use strict";
  var API = "http://127.0.0.1:8000";
  function api(path, payload) {
    var opts = payload === undefined ? {} : {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload) };
    var req = window.myraAuthFetch ? window.myraAuthFetch(API + path, opts)
                                   : fetch(API + path, opts);
    return req.then(function (r) { return r.json(); });
  }
  var SECOES = [["emails", "E-mails conectados", true],
    ["transito", "Trânsito da minha região", true],
    ["clima", "Clima", true], ["calendario", "Calendário (Agenda da Myra)", true],
    ["tarefas", "Tarefas e rotinas", false], ["noticias", "Notícias", false]];
  var SUPERFICIES = [["plataforma", "Plataforma"],
                     ["voz", "Ler em voz alta"]];

  var DISMISSED_KEY = "myra-daily-briefing-dismissed";
  function dismissedToday() {
    try { return localStorage.getItem(DISMISSED_KEY) ===
      new Date().toISOString().slice(0, 10); } catch (_) { return false; }
  }
  function cleanBriefingText(texto) {
    var privacy = [];
    var kept = String(texto || "").split(/\n{2,}/).filter(function (block) {
      if (/desligada por privacidade/i.test(block)) { privacy.push(block); return false; }
      return block.trim();
    });
    if (privacy.length) kept.push(privacy[0]);
    return kept.join("\n\n");
  }
  // Cartao premium dentro da janela: cabecalho (mascote+titulo) e
  // rodape (Entendido) sempre visiveis, corpo rola dentro com barra
  // fina estilizada e nunca na horizontal. Antes era um bloco fixo
  // com overflow:auto que estourava a janela pequena do widget:
  // cabecalho cortado, conteudo deslocado e scrollbar nativa feia
  // (foto do utilizador). No widget a janela cresce ANTES de o
  // cartao aparecer e volta ao tamanho da ilha ao fechar.
  function ensureCardStyle() {
    if (document.getElementById("daily-briefing-style")) return;
    var st = document.createElement("style");
    st.id = "daily-briefing-style";
    st.textContent =
      "#daily-briefing-card{position:fixed;inset:10px;z-index:9999;" +
      "display:flex;flex-direction:column;overflow:hidden;" +
      "border-radius:20px;background:rgba(10,10,12,.96);color:#f5f5f4;" +
      "border:1px solid rgba(255,255,255,.16);" +
      "box-shadow:inset 0 1px 0 rgba(255,255,255,.10),0 18px 50px rgba(0,0,0,.45);" +
      "font:14px/1.55 system-ui,sans-serif}" +
      "@media (min-width:700px){#daily-briefing-card{inset:auto;right:18px;" +
      "bottom:18px;width:min(420px,92vw);max-height:min(70vh,560px)}}" +
      ".db-head{flex:none;display:flex;align-items:center;gap:10px;" +
      "padding:14px 16px 10px;border-bottom:1px solid rgba(255,255,255,.10)}" +
      ".db-mascot{flex:none;width:30px;height:30px;border-radius:50%;" +
      "background:#f5f5f4;position:relative}" +
      ".db-mascot i{position:absolute;top:35%;width:14%;height:19%;" +
      "border-radius:99px;background:#0a0a0a}" +
      ".db-mascot i:first-child{left:31%}.db-mascot i:last-child{right:31%}" +
      ".db-title{font-size:15px;font-weight:700;letter-spacing:.02em}" +
      ".db-body{flex:1;min-height:0;overflow-y:auto;overflow-x:hidden;" +
      "padding:12px 16px;white-space:pre-wrap;overflow-wrap:anywhere;" +
      "scrollbar-width:none;-ms-overflow-style:none;" +
      "overscroll-behavior:contain}" +
      ".db-body::-webkit-scrollbar{display:none;width:0;height:0}" +
      ".daily-briefing-body::-webkit-scrollbar{display:none;width:0;height:0}" +
      ".db-foot{flex:none;padding:10px 16px 14px;" +
      "border-top:1px solid rgba(255,255,255,.10)}" +
      ".db-close{padding:8px 18px;border-radius:999px;border:0;" +
      "background:#f5f5f4;color:#111;font-weight:600;cursor:pointer}" +
      ".db-loading{display:flex;align-items:center;gap:10px;color:#d4d4d4}" +
      ".db-spin{flex:none;width:16px;height:16px;border-radius:50%;" +
      "border:2px solid rgba(255,255,255,.25);border-top-color:#fff;" +
      "animation:db-rot .8s linear infinite}" +
      "@keyframes db-rot{to{transform:rotate(360deg)}}" +
      "@media (prefers-reduced-motion:reduce){.db-spin{animation:none}}";
    document.head.appendChild(st);
  }
  function buildCard() {
    ensureCardStyle();
    var old = document.getElementById("daily-briefing-card");
    if (old) old.remove();
    var card = document.createElement("section");
    card.id = "daily-briefing-card";
    card.setAttribute("role", "dialog");
    card.setAttribute("aria-label", "Resumo diário");
    var head = document.createElement("div");
    head.className = "db-head";
    head.innerHTML = "<span class='db-mascot' aria-hidden='true'>" +
      "<i></i><i></i></span>";
    var title = document.createElement("strong");
    title.className = "db-title";
    title.textContent = "Resumo diário";
    head.appendChild(title);
    var body = document.createElement("div");
    body.className = "db-body daily-briefing-body";
    var foot = document.createElement("div");
    foot.className = "db-foot";
    var close = document.createElement("button");
    close.type = "button"; close.className = "db-close";
    close.textContent = "Entendido";
    close.onclick = function () {
      try { localStorage.setItem(DISMISSED_KEY,
        new Date().toISOString().slice(0, 10)); } catch (_) {}
      card.remove();
      if (window.myraBriefingResize) window.myraBriefingResize(false);
    };
    foot.appendChild(close);
    card.append(head, body, foot);
    // Janela pequena: cartão contido abaixo do cabeçalho (.idle-row);
    // nunca cobre nem substitui mascote/relógio/botões.
    var cabecalho = document.querySelector(".idle-row");
    if (cabecalho && window.innerWidth <= 700) {
      var topo = Math.round(cabecalho.getBoundingClientRect().bottom) + 8;
      if (topo > 10) card.style.top = topo + "px";
    }
    return { card: card, body: body };
  }
  function showLoading() {
    var built = buildCard();
    built.body.innerHTML = "<div class='db-loading'>" +
      "<span class='db-spin' aria-hidden='true'></span>" +
      "<span>A preparar o seu resumo…</span></div>";
    return built;
  }
  function alturaPara(texto) {
    var linhas = 0;
    String(texto || "").split("\n").forEach(function (par) {
      linhas += Math.max(1, Math.ceil(par.length / 46));
    });
    return Math.max(260, Math.min(560, 56 + linhas * 22 + 62));
  }
  // No widget compacto o cartao NUNCA aparece: a pilula aprovada
  // (mascote/horario/estado ou vidro da musica) nao vira cartao
  // cortado com scrollbar. Fica so um aviso fora da pilula, uma vez
  // por dia, e o resumo abre quando o utilizador expandir (o
  // checkDue nao consome o dia enquanto estiver compacto).
  function widgetCompacto() {
    return !document.querySelector(".settings-nav")
      && document.body.dataset.compact === "on";
  }
  var avisoCompactoDia = "";
  try { avisoCompactoDia = localStorage.getItem("myra-resumo-aviso-dia") || ""; } catch (e) {}
  function avisarCompacto() {
    var hoje = new Date().toDateString();
    if (avisoCompactoDia === hoje) return;
    avisoCompactoDia = hoje;
    try { localStorage.setItem("myra-resumo-aviso-dia", hoje); } catch (e) {}
    if (window.myraBalloonShow)
      window.myraBalloonShow("Resumo diário pronto — expanda para ver");
  }
  async function showCard(texto) {
    if (widgetCompacto()) { avisarCompacto(); return; }
    var welcome = document.getElementById("welcome-popup");
    if (welcome && !welcome.hidden) {
      var wait = setInterval(function () {
        if (welcome.hidden) { clearInterval(wait); showCard(texto); }
      }, 600);
      setTimeout(function () { clearInterval(wait); }, 10 * 60 * 1000);
      return;
    }
    // Resize antes de mostrar, altura pelo conteudo: nunca nasce
    // cortado nem com vazio preto.
    if (window.myraBriefingResize)
      await window.myraBriefingResize(true, alturaPara(texto));
    var built = buildCard();
    built.body.textContent = cleanBriefingText(texto);
    document.body.appendChild(built.card);
    built.body.scrollTop = 0;
  }
  window.myraShowDailyBriefing = showCard;

  function speak(texto) {
    // Tenta primeiro a voz natural local (grátis); voz do sistema
    // (robotizada) só como reserva, com texto limpo e melhor voz pt-BR.
    var limpo = String(texto || "").replace(/[#*_`>|]/g, " ")
      .replace(/https?:\/\/\S+/g, "link").replace(/\s+/g, " ").trim();
    fetch("http://127.0.0.1:8000/voice/speak", {method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({text: limpo.slice(0, 1200), language: "pt-br"})})
      .then(function (r) { if (!r.ok) throw new Error("reserva"); return r.blob(); })
      .then(function (blob) { new Audio(URL.createObjectURL(blob)).play(); })
      .catch(function () {
        if (!("speechSynthesis" in window)) return;
        var u = new SpeechSynthesisUtterance(limpo.slice(0, 1200));
        u.lang = "pt-BR"; u.rate = 0.98; u.pitch = 1.0;
        var voices = window.speechSynthesis.getVoices()
          .filter(function (v) { return /^pt[-_]BR/i.test(v.lang); });
        u.voice = voices.find(function (v) {
          return /natural|neural|francisca|maria|luciana|fernanda/i.test(v.name); })
          || voices[0] || null;
        window.speechSynthesis.speak(u);
      });
  }

  var shownDay = "";
  // Compactar com o cartao aberto: o cartao sai da pilula na hora
  // (nunca fica cortado dentro dela), o dia volta a ficar pendente
  // e reabre ao expandir.
  if (!document.querySelector(".settings-nav")
      && window.MutationObserver) {
    new MutationObserver(function () {
      if (!widgetCompacto()) return; // widget: zero resumo (0.26.45)
      var card = document.getElementById("daily-briefing-card");
      if (!card) return;
      card.remove();
      // Ja mostrado hoje: nao reabre nem insiste ao expandir de novo.
      if (window.myraBriefingResize) window.myraBriefingResize(false);
    }).observe(document.body,
      { attributes: true, attributeFilter: ["data-compact"] });
  }
  function checkDue(isWidget) {
    if (isWidget) return; // widget: zero resumo, zero disparo
    return api("/daily-briefing/settings").then(function (d) {
      var s = d.settings || {};
      if (!s.ativo) return;
      var now = new Date();
      var today = now.toDateString();
      var hojeIso = now.getFullYear() + "-" +
        String(now.getMonth() + 1).padStart(2, "0") + "-" +
        String(now.getDate()).padStart(2, "0");
      if (dismissedToday() || shownDay === today ||
          s.ultimo_disparo === hojeIso) return;
      if (document.getElementById("myra-install-flow")) return;
      var parts = String(s.horario || "08:00").split(":");
      if (now.getHours() * 60 + now.getMinutes() <
          Number(parts[0]) * 60 + Number(parts[1])) return;
      var surface = isWidget ? "widget" : "plataforma";
      if (!s.superficies[surface] && !s.superficies.voz) return;
      // Compacto (com ou sem musica/atividade): nao disparar o
      // cartao dentro da pilula nem consumir o dia; aviso fora da
      // pilula e abre ao expandir (proximo checkDue, 60s).
      if (isWidget && widgetCompacto() && s.superficies.widget) {
        avisarCompacto();
        if (!s.superficies.voz) return;
      }
      shownDay = today;
      var loading = null;
      var mostrarCartao = !!s.superficies[surface]
        && !(isWidget && widgetCompacto());
      if (mostrarCartao) {
        // Loading premium ja no tamanho final (resize antes).
        var mostrarLoading = function () {
          loading = showLoading();
          document.body.appendChild(loading.card);
        };
        if (window.myraBriefingResize)
          window.myraBriefingResize(true, 300).then(mostrarLoading);
        else mostrarLoading();
      }
      return api("/daily-briefing", { automatico: true }).then(function (r) {
        if (r.ja_mostrado_hoje) {
          // Outra superficie ja mostrou hoje: fechar loading e calar.
          if (loading && loading.card.isConnected) loading.card.remove();
          if (window.myraBriefingResize) window.myraBriefingResize(false);
          return;
        }
        var texto = (r.briefing || {}).texto || "";
        if (loading && loading.card.isConnected) {
          if (window.myraBriefingResize)
            window.myraBriefingResize(true, alturaPara(texto));
          loading.body.textContent = texto;
          loading.body.scrollTop = 0;
        } else if (mostrarCartao) showCard(texto);
        if (s.superficies.voz) speak(texto);
      }).catch(function () {
        if (loading && loading.card.isConnected)
          loading.body.textContent =
            "Não consegui preparar o resumo agora. Tente de novo em instantes.";
      });
    }).catch(function () { /* backend offline: tenta no próximo minuto */ });
  }

  // ---- Configurações (plataforma) ----
  var nav = document.querySelector(".settings-nav");
  var content = document.querySelector(".settings-content");
  if (nav && content && !document.querySelector("[data-settings-tab='resumo']")) {
    var tab = document.createElement("button");
    tab.dataset.settingsTab = "resumo";
    tab.textContent = "Resumo diário";
    nav.appendChild(tab);
    var panel = document.createElement("section");
    panel.className = "settings-section";
    panel.dataset.settingsPanel = "resumo";
    panel.innerHTML = "<h2>Resumo diário</h2><p>Escolha o que entra, " +
      "quando aparece e onde. E-mails, calendário e localização só são " +
      "lidos com o seu consentimento. Clima/rotas usam Open-Meteo, OpenStreetMap/Nominatim, OSRM e Overpass (coordenadas arredondadas para o clima).</p>" +
      "<label class='setting-row'><span><b>Ativar resumo diário</b></span>" +
      "<label class='switch'><input type='checkbox' id='db-ativo'><span></span></label></label>" +
      "<label class='setting-row'><span><b>Horário de aparição</b>" +
      "<small>Todos os dias neste horário.</small></span>" +
      "<input type='time' id='db-horario' value='08:00'></label>" +
      "<h3>Onde aparece</h3>" + SUPERFICIES.map(function (x) {
        return "<label class='setting-row'><span><b>" + x[1] + "</b></span>" +
          "<label class='switch'><input type='checkbox' data-db-superficie='" +
          x[0] + "'><span></span></label></label>"; }).join("") +
      "<h3>O que entra</h3>" + SECOES.map(function (x) {
        return "<div class='setting-row'><span><b>" + x[1] + "</b>" +
          (x[2] ? "<small>Requer o seu consentimento para ler.</small>" : "") +
          "</span><span><label>Ligar <input type='checkbox' data-db-secao='" +
          x[0] + "'></label>" +
          (x[2] ? " <label>Autorizo <input type='checkbox' data-db-consent='" +
                  x[0] + "'></label>" : "") + "</span></div>"; }).join("") +
      "<div class='setting-row'><span><b>Cidade (clima e trânsito)</b>" +
      "<small>Selecione manualmente ou use o serviço de localização — os dois ficam disponíveis.</small></span>" +
      "<span><label><input type='radio' name='db-cidade-modo' value='manual'> Manual</label> " +
      "<label><input type='radio' name='db-cidade-modo' value='localizacao'> Minha localização</label></span></div>" +
      "<label class='setting-row'><span><b>Cidade manual</b></span>" +
      "<input type='text' id='db-cidade' placeholder='Ex.: Dublin'></label>" +
      "<div class='setting-row'><span><b>Localização detectada</b>" +
      "<small id='db-loc-label'>Ainda não detectada.</small></span>" +
      "<button class='soft-button' id='db-loc-btn' type='button'>Usar minha localização</button></div>" +
      "<label class='setting-row'><span><b>Origem (trânsito)</b></span>" +
      "<input type='text' id='db-origem' placeholder='Ex.: Casa, Dublin'></label>" +
      "<label class='setting-row'><span><b>Destino (trânsito)</b></span>" +
      "<input type='text' id='db-destino' placeholder='Ex.: Centro, Dublin'></label>" +
      "<div class='setting-row'><span><b>Calendário do resumo</b>" +
      "<small>É a Agenda da própria interface (eventos, lembretes e reuniões). " +
      "Conecte o Google Calendar e os eventos sincronizam para essa Agenda, sem duplicar.</small>" +
      "<small id='db-google-status' role='status'>A verificar Google Calendar…</small></span>" +
      "<span><button class='primary-button' id='db-google-connect' type='button'>Conectar Google Calendar</button> " +
      "<button class='soft-button' id='db-google-sync' type='button' hidden>Sincronizar agora</button> " +
      "<button class='soft-button' id='db-google-disconnect' type='button' hidden>Desconectar</button></span></div>" +
      "<label class='setting-row'><span><b>Tema das notícias</b></span>" +
      "<input type='text' id='db-tema' placeholder='Ex.: tecnologia'></label>" +
      "<label class='setting-row'><span><b>Feed RSS de notícias (opcional)</b></span>" +
      "<input type='url' id='db-rss' placeholder='https://…/rss'></label>" +
      "<div class='settings-save-row'><button class='primary-button' " +
      "id='db-save' type='button'>Salvar resumo diário</button>" +
      "<button class='soft-button' id='db-preview' type='button'>Ver agora</button>" +
      "<span id='db-status' role='status'></span></div>" +
      "<pre id='db-result' class='daily-briefing-result' hidden></pre>";
    content.appendChild(panel);
    tab.addEventListener("click", function () {
      nav.querySelectorAll("button").forEach(function (b) {
        b.classList.toggle("selected", b === tab); });
      content.querySelectorAll(".settings-section").forEach(function (p) {
        p.classList.toggle("active", p === panel); });
      load();
    });
    function fill(s) {
      panel.querySelector("#db-ativo").checked = !!s.ativo;
      panel.querySelector("#db-horario").value = s.horario || "08:00";
      panel.querySelectorAll("[data-db-superficie]").forEach(function (i) {
        i.checked = !!s.superficies[i.dataset.dbSuperficie]; });
      panel.querySelectorAll("[data-db-secao]").forEach(function (i) {
        i.checked = !!s.secoes[i.dataset.dbSecao]; });
      panel.querySelectorAll("[data-db-consent]").forEach(function (i) {
        i.checked = !!s.consentimento[i.dataset.dbConsent]; });
      panel.querySelector("#db-cidade").value = s.cidade || "";
      panel.querySelectorAll("[name='db-cidade-modo']").forEach(function (r) {
        r.checked = r.value === (s.cidade_modo || "manual"); });
      panel.dataset.dbLat = s.latitude == null ? "" : s.latitude;
      panel.dataset.dbLon = s.longitude == null ? "" : s.longitude;
      panel.dataset.dbCidadeDetectada = s.cidade_detectada || "";
      panel.querySelector("#db-loc-label").textContent = s.cidade_detectada
        ? s.cidade_detectada + " (" + s.latitude + ", " + s.longitude + ")"
        : "Ainda não detectada.";
      panel.querySelector("#db-origem").value = s.origem || "";
      panel.querySelector("#db-destino").value = s.destino || "";
      panel.querySelector("#db-tema").value = s.noticias_tema || "";
      panel.querySelector("#db-rss").value = s.noticias_rss || "";
    }
    function status(msg, erro) {
      var el = panel.querySelector("#db-status");
      el.textContent = msg;
      el.style.color = erro ? "#f87171" : "";
      el.style.fontWeight = erro ? "700" : "";
    }
    function load() {
      return api("/daily-briefing/settings").then(function (d) {
        if (d.settings) { fill(d.settings); return d.settings; }
        status("Erro ao ler preferências: " + (d.result || d.detail || "resposta inesperada"), true);
        return null;
      }).catch(function () {
        status("Backend offline — preferências não lidas (nada foi alterado).", true);
        return null;
      });
    }
    function payloadAtual() {
      var payload = { ativo: panel.querySelector("#db-ativo").checked,
        horario: panel.querySelector("#db-horario").value,
        superficies: {}, secoes: {}, consentimento: {},
        cidade: panel.querySelector("#db-cidade").value,
        cidade_modo: (panel.querySelector("[name='db-cidade-modo']:checked") || {}).value || "manual",
        latitude: panel.dataset.dbLat === "" ? null : Number(panel.dataset.dbLat),
        longitude: panel.dataset.dbLon === "" ? null : Number(panel.dataset.dbLon),
        cidade_detectada: panel.dataset.dbCidadeDetectada || "",
        origem: panel.querySelector("#db-origem").value,
        destino: panel.querySelector("#db-destino").value,
        noticias_tema: panel.querySelector("#db-tema").value,
        noticias_rss: panel.querySelector("#db-rss").value };
      panel.querySelectorAll("[data-db-superficie]").forEach(function (i) {
        payload.superficies[i.dataset.dbSuperficie] = i.checked; });
      panel.querySelectorAll("[data-db-secao]").forEach(function (i) {
        payload.secoes[i.dataset.dbSecao] = i.checked; });
      panel.querySelectorAll("[data-db-consent]").forEach(function (i) {
        payload.consentimento[i.dataset.dbConsent] = i.checked; });
      return payload;
    }
    var guardarTimer = null, guardarSeq = 0;
    function guardar() {
      // Autosave + read-back: uma vez salvo fica ate desativar
      // explicitamente; so diz Guardado depois de reler do backend
      // (fonte unica plataforma/widget/resumo) e confirmar igual.
      var seq = ++guardarSeq;
      var payload = payloadAtual();
      status("A guardar…");
      return api("/daily-briefing/settings", payload).then(function (d) {
        if (d.status !== "ok" || !d.settings)
          throw new Error(d.result || d.detail || "o backend recusou");
        return api("/daily-briefing/settings");
      }).then(function (d) {
        if (seq !== guardarSeq) return;
        var s = d.settings || {};
        var igual = s.ativo === payload.ativo
          && JSON.stringify(s.consentimento) === JSON.stringify(payload.consentimento)
          && JSON.stringify(s.secoes) === JSON.stringify(payload.secoes)
          && JSON.stringify(s.superficies) === JSON.stringify(payload.superficies);
        if (!igual) {
          fill(s);
          status("Erro: não consegui confirmar o que foi guardado — mostro o estado real.", true);
          return;
        }
        var avisos = (s._avisos || []).join(" ");
        status("Guardado ✓" + (avisos ? " " + avisos : ""), !!avisos);
      }).catch(function (e) {
        if (seq !== guardarSeq) return;
        status("Erro ao guardar: " + (e.message || e) + " — tente de novo.", true);
      });
    }
    function guardarLogo() {
      clearTimeout(guardarTimer);
      guardarTimer = setTimeout(guardar, 400);
    }
    panel.querySelector("#db-save").addEventListener("click", guardar);
    panel.addEventListener("change", function (e) {
      // Autorizar liga a seccao: permissao sem seccao ligada parecia
      // "continua desativado" no resumo.
      var consent = e.target.closest && e.target.closest("[data-db-consent]");
      if (consent && consent.checked) {
        var secao = panel.querySelector(
          "[data-db-secao='" + consent.dataset.dbConsent + "']");
        if (secao) secao.checked = true;
      }
      guardarLogo();
    });
    panel.addEventListener("input", function (e) {
      if (e.target.matches("input[type='text'],input[type='url'],input[type='time']"))
        guardarLogo();
    });
    panel.querySelector("#db-loc-btn").addEventListener("click", function () {
      var label = panel.querySelector("#db-loc-label");
      if (!navigator.geolocation) { label.textContent = "Localização não disponível neste aparelho — selecione a cidade manualmente."; return; }
      label.textContent = "A detectar localização…";
      navigator.geolocation.getCurrentPosition(function (pos) {
        panel.dataset.dbLat = pos.coords.latitude.toFixed(5);
        panel.dataset.dbLon = pos.coords.longitude.toFixed(5);
        var radio = panel.querySelector("[name='db-cidade-modo'][value='localizacao']");
        if (radio) radio.checked = true;
        fetch("https://nominatim.openstreetmap.org/reverse?format=json&lat=" +
              Number(panel.dataset.dbLat).toFixed(2) + "&lon=" +
              Number(panel.dataset.dbLon).toFixed(2) + "&accept-language=pt")
          .then(function (r) { return r.json(); })
          .then(function (d) {
            var a = d.address || {};
            panel.dataset.dbCidadeDetectada = a.city || a.town || a.village || "Sua localização";
            label.textContent = panel.dataset.dbCidadeDetectada + " (" +
              panel.dataset.dbLat + ", " + panel.dataset.dbLon + ") — a guardar…"; guardarLogo();
          }).catch(function () {
            panel.dataset.dbCidadeDetectada = "Sua localização";
            label.textContent = "Localização detectada (" + panel.dataset.dbLat +
              ", " + panel.dataset.dbLon + ") — a guardar…"; guardarLogo();
          });
      }, function () {
        label.textContent = "Permissão de localização negada — selecione a cidade manualmente.";
      }, { timeout: 10000 });
    });
    panel.querySelector("#db-preview").addEventListener("click", function () {
      api("/daily-briefing", { manual: true }).then(function (r) {
        var box = panel.querySelector("#db-result");
        box.textContent = cleanBriefingText((r.briefing || {}).texto) ||
          "Sem resumo.";
        box.hidden = false;
      });
    });

    function googleStatus() {
      return api("/agenda/google/status").then(function (d) {
        var el = panel.querySelector("#db-google-status");
        var connect = panel.querySelector("#db-google-connect");
        var sync = panel.querySelector("#db-google-sync");
        var disc = panel.querySelector("#db-google-disconnect");
        if (d.conectado) {
          el.textContent = "Google Calendar conectado" +
            (d.conta ? " como " + d.conta : "") +
            " — sincronizado com a Agenda da Myra.";
          connect.hidden = true; sync.hidden = false; disc.hidden = false;
        } else {
          el.textContent = "Google Calendar desconectado. " + (d.motivo || "");
          connect.hidden = false; sync.hidden = true; disc.hidden = true;
          connect.disabled = !d.configurado;
          connect.textContent = d.configurado ? "Conectar Google Calendar"
            : "Google Calendar ainda não ativado nesta instalação";
        }
      }).catch(function () {
        panel.querySelector("#db-google-status").textContent =
          "Backend offline — Google Calendar não verificado.";
      });
    }
    panel.querySelector("#db-google-connect").addEventListener("click", function () {
      api("/agenda/google/auth", {}).then(function (d) {
        if (d.url) window.open(d.url, "_blank", "noopener");
        else panel.querySelector("#db-google-status").textContent =
          d.result || "Não foi possível iniciar a conexão.";
      });
    });
    panel.querySelector("#db-google-sync").addEventListener("click", function () {
      api("/agenda/google/sync", {}).then(function () { googleStatus(); });
    });
    panel.querySelector("#db-google-disconnect").addEventListener("click", function () {
      api("/agenda/google/disconnect", {}).then(function () { googleStatus(); });
    });
    googleStatus();
    load();
    // Disparo automático 1x/dia no horário configurado, só na
    // plataforma (widget nunca mostra o cartão). Backend é a fonte
    // única do dia; manual marca o dia e o automático não insiste.
    checkDue(false);
    setInterval(function () { checkDue(false); }, 60000);
  }
  // Sem painel de configurações da plataforma (ex.: widget): nada
  // dispara aqui. O resumo vive na plataforma/chat a pedido.
})();
