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
    ["clima", "Clima", true], ["calendario", "Calendário", true],
    ["tarefas", "Tarefas e rotinas", false], ["noticias", "Notícias", false]];
  var SUPERFICIES = [["plataforma", "Plataforma"],
                     ["voz", "Ler em voz alta"]];

  var DISMISSED_KEY = "myra-daily-briefing-dismissed";
  function dismissedToday() {
    try { return localStorage.getItem(DISMISSED_KEY) ===
      new Date().toISOString().slice(0, 10); } catch (_) { return false; }
  }
  function cleanBriefingText(texto) {
    // A frase de privacidade vinha repetida por seccao (4x no ecra):
    // mantem uma so nota, no fim.
    var privacy = [];
    var kept = String(texto || "").split(/\n{2,}/).filter(function (block) {
      if (/desligada por privacidade/i.test(block)) { privacy.push(block); return false; }
      return block.trim();
    });
    if (privacy.length) kept.push(privacy[0]);
    return kept.join("\n\n");
  }
  function showCard(texto) {
    if (dismissedToday()) return;
    // Um modal de cada vez: boas-vindas/termos primeiro; o resumo
    // espera escondido em vez de se sobrepor (auditoria 2026-12-12).
    var welcome = document.getElementById("welcome-popup");
    if (welcome && !welcome.hidden) {
      var wait = setInterval(function () {
        if (welcome.hidden) { clearInterval(wait); showCard(texto); }
      }, 600);
      setTimeout(function () { clearInterval(wait); }, 10 * 60 * 1000);
      return;
    }
    var old = document.getElementById("daily-briefing-card");
    if (old) old.remove();
    var card = document.createElement("section");
    card.id = "daily-briefing-card";
    card.setAttribute("role", "dialog");
    card.setAttribute("aria-label", "Resumo diário");
    // Janela pequena (widget): cartão contido ABAIXO do cabeçalho —
    // mascote, MYRA/status, relógio e telefone/minimizar/engrenagem
    // ficam sempre visíveis; o resumo nunca cobre nem substitui o
    // cabeçalho (screenshot na 0.26.43: só a pílula cortada).
    var pequeno = window.innerWidth <= 520 || window.innerHeight <= 320;
    var cabecalho = document.querySelector(".idle-row");
    var topo = cabecalho && pequeno
      ? Math.round(cabecalho.getBoundingClientRect().bottom) + 8 : 8;
    card.style.cssText = "position:fixed;z-index:9999;" +
      "display:flex;flex-direction:column;gap:8px;box-sizing:border-box;" +
      (pequeno
        ? "top:" + topo + "px;left:8px;right:8px;bottom:8px;width:auto;" +
          "max-height:calc(100dvh - " + (topo + 8) + "px);padding:12px;"
        : "right:12px;bottom:12px;width:min(420px,calc(100vw - 24px));" +
          "max-height:calc(100dvh - 24px);padding:16px;") +
      "border-radius:18px;background:rgba(16,16,20,.92);color:#fff;" +
      "backdrop-filter:blur(14px);box-shadow:0 18px 50px rgba(0,0,0,.45);" +
      "font:14px/1.5 system-ui,sans-serif;white-space:pre-wrap";
    var title = document.createElement("strong");
    title.textContent = "Resumo diário";
    title.style.cssText = "flex:none";
    var body = document.createElement("div");
    body.className = "daily-briefing-body";
    // Sem setas de scroll nativas (screenshot no widget
    // 0.26.43: pílula cortada com setas à direita): rola sem barra
    // visível, texto nunca cortado a meio pelo cartão.
    if (!document.getElementById("daily-briefing-style")) {
      var st = document.createElement("style");
      st.id = "daily-briefing-style";
      st.textContent = ".daily-briefing-body{scrollbar-width:none;" +
        "-ms-overflow-style:none}" +
        ".daily-briefing-body::-webkit-scrollbar{display:none;width:0;height:0}";
      document.head.appendChild(st);
    }
    body.style.cssText = "overflow-y:auto;min-height:0;flex:1;" +
      "overscroll-behavior:contain;scrollbar-width:none";
    body.textContent = cleanBriefingText(texto);
    var close = document.createElement("button");
    close.type = "button"; close.textContent = "Entendido";
    close.style.cssText = "flex:none;align-self:flex-start;min-height:40px;" +
      "padding:8px 18px;border-radius:999px;" +
      "border:0;background:#fff;color:#111;cursor:pointer;font-weight:700";
    close.onclick = function () {
      try { localStorage.setItem(DISMISSED_KEY,
        new Date().toISOString().slice(0, 10)); } catch (_) {}
      card.remove();
    };
    card.append(title, body, close);
    try { localStorage.setItem(DISMISSED_KEY,
      new Date().toISOString().slice(0, 10)); } catch (_) {}
    document.body.appendChild(card);
  }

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
  function checkDue(isWidget) {
    if (isWidget) return; // widget: zero resumo, zero disparo
    return api("/daily-briefing/settings").then(function (d) {
      var s = d.settings || {};
      if (!s.ativo) return;
      var now = new Date();
      var today = now.toDateString();
      if (dismissedToday() || shownDay === today || s.ultimo_disparo ===
          now.toISOString().slice(0, 10)) return;
      if (document.getElementById("myra-install-flow")) return;
      var parts = String(s.horario || "08:00").split(":");
      if (now.getHours() * 60 + now.getMinutes() <
          Number(parts[0]) * 60 + Number(parts[1])) return;
      var surface = isWidget ? "widget" : "plataforma";
      if (!s.superficies[surface] && !s.superficies.voz) return;
      shownDay = today;
      return api("/daily-briefing", {}).then(function (r) {
        var texto = (r.briefing || {}).texto || "";
        if (s.superficies[surface]) showCard(texto);
        if (s.superficies.voz) speak(texto);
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
      "<label class='setting-row'><span><b>Calendário local (.ics)</b>" +
      "<small>Caminho do ficheiro; Google Calendar ainda sem OAuth.</small></span>" +
      "<input type='text' id='db-ics' placeholder='C:\\\\calendario.ics'></label>" +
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
      panel.querySelector("#db-ics").value = s.calendario_ics || "";
      panel.querySelector("#db-tema").value = s.noticias_tema || "";
      panel.querySelector("#db-rss").value = s.noticias_rss || "";
    }
    function load() {
      api("/daily-briefing/settings").then(function (d) {
        if (d.settings) fill(d.settings);
      }).catch(function () {
        panel.querySelector("#db-status").textContent = "Backend offline.";
      });
    }
    panel.querySelector("#db-save").addEventListener("click", function () {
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
        calendario_ics: panel.querySelector("#db-ics").value,
        noticias_tema: panel.querySelector("#db-tema").value,
        noticias_rss: panel.querySelector("#db-rss").value };
      panel.querySelectorAll("[data-db-superficie]").forEach(function (i) {
        payload.superficies[i.dataset.dbSuperficie] = i.checked; });
      panel.querySelectorAll("[data-db-secao]").forEach(function (i) {
        payload.secoes[i.dataset.dbSecao] = i.checked; });
      panel.querySelectorAll("[data-db-consent]").forEach(function (i) {
        payload.consentimento[i.dataset.dbConsent] = i.checked; });
      api("/daily-briefing/settings", payload).then(function (d) {
        panel.querySelector("#db-status").textContent =
          d.status === "ok" ? "Guardado." : (d.result || "Erro ao guardar.");
      });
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
              panel.dataset.dbLat + ", " + panel.dataset.dbLon + ") — salve para aplicar.";
          }).catch(function () {
            panel.dataset.dbCidadeDetectada = "Sua localização";
            label.textContent = "Localização detectada (" + panel.dataset.dbLat +
              ", " + panel.dataset.dbLon + ") — salve para aplicar.";
          });
      }, function () {
        label.textContent = "Permissão de localização negada — selecione a cidade manualmente.";
      }, { timeout: 10000 });
    });
    panel.querySelector("#db-preview").addEventListener("click", function () {
      api("/daily-briefing", {}).then(function (r) {
        var box = panel.querySelector("#db-result");
        box.textContent = cleanBriefingText((r.briefing || {}).texto) ||
          "Sem resumo.";
        box.hidden = false;
      });
    });
    load();
    // SEM disparo automático em nenhuma superfície (nem checkDue
    // inicial nem polling de 60s): widget nunca, plataforma só a
    // pedido explícito contido no painel ("Ver agora").
  }
  // Sem painel de configurações da plataforma (ex.: widget): nada
  // dispara aqui. O resumo vive na plataforma/chat a pedido.
})();
