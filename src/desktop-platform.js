/* Integração MYRA Desktop <-> backend atual.
   Carregado ANTES de desktop.js: injeta o token local em toda chamada
   ao backend (era a causa do "Biblioteca indisponível": a plataforma
   chamava sem Authorization e recebia 401) e adiciona as telas novas
   (Multiagentes, Música, painel de código ao vivo, idioma). */
(() => {
  const API = "http://127.0.0.1:8000";
  let tokenPromise = null;
  function localToken(force) {
    if (force) tokenPromise = null;
    if (!tokenPromise) {
      tokenPromise = (window.__TAURI__?.core?.invoke
        ? window.__TAURI__.core.invoke("get_local_token").catch(() => "")
        : Promise.resolve(localStorage.getItem("myra-local-token") || ""))
        .then(t => { if (!t) tokenPromise = null; return t; });
    }
    return tokenPromise;
  }
  const nativeFetch = window.fetch.bind(window);
  window.fetch = async (input, init = {}) => {
    const url = typeof input === "string" ? input : input?.url || "";
    if (url.startsWith(API)) {
      const token = await localToken();
      if (token) {
        const headers = new Headers(
          init.headers || (typeof input !== "string" ? input.headers : undefined));
        if (!headers.has("Authorization")) {
          headers.set("Authorization", "Bearer " + token);
        }
        init = { ...init, headers };
      }
    }
    let response;
    try { response = await nativeFetch(input, init); }
    catch (err) {
      if (!url.startsWith(API)) throw err;
      const el = document.getElementById("service-subtitle");
      if (el) el.textContent = "Reconectando ao backend local…";
      if (window.__TAURI__?.core?.invoke) {
        try { await window.__TAURI__.core.invoke("ensure_backend"); } catch (_) {}
      }
      await new Promise(r => setTimeout(r, 1200));
      const method = (init.method || "GET").toUpperCase();
      if (method !== "GET") throw err; // nunca duplicar ação
      const token = await localToken(true);
      const headers = new Headers(init.headers || {});
      if (token) headers.set("Authorization", "Bearer " + token);
      response = await nativeFetch(input, { ...init, headers });
    }
    if (url.startsWith(API) && response.status === 401) {
      // Token pode ter sido criado/rotacionado depois da abertura:
      // relê do arquivo nativo e repete UMA vez (sem loop).
      const token = await localToken(true);
      if (token) {
        const headers = new Headers(init.headers || {});
        headers.set("Authorization", "Bearer " + token);
        response = await nativeFetch(input, { ...init, headers });
      }
    }
    return response;
  };
  window.myraPlatformFetch = (path, init) => window.fetch(API + path, init);
  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? "").replace(/[&<>"']/g,
    c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));

  /* ---------------- idioma pt-BR / en (nav + telas novas) -------- */
  const I18N = {
    en: {Chat:"Chat",Atividades:"Activity",Projetos:"Projects",
      "Code Studio":"Code Studio","Pré-visualização":"Preview",
      Multiagentes:"Multi-agents",Música:"Music",Ferramentas:"Tools",
      "Integrações":"Integrations",Credenciais:"Credentials",
      "Biblioteca de plugins":"Plugin library",
      "Servidores e Docker":"Servers & Docker",Autonomia:"Autonomy",
      Modelos:"Models","Primeiros passos":"Getting started",
      "Configurações":"Settings","Nova conversa":"New chat"},
  };
  function applyLang(lang) {
    localStorage.setItem("myra-lang", lang);
    if (window.MyraI18n) window.MyraI18n.setLanguage(lang, false);
    fetch(API + "/settings", {method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({language: lang})}).catch(() => {});
    document.documentElement.lang = lang === "en" ? "en" : "pt-BR";
    document.querySelectorAll(".nav-item").forEach(btn => {
      const pt = btn.dataset.labelPt || btn.textContent.trim();
      btn.dataset.labelPt = pt;
      const icon = btn.querySelector(".nav-icon");
      const count = btn.querySelector(".nav-count");
      btn.textContent = "";
      if (icon) btn.append(icon);
      btn.append(" " + (lang === "en" ? (I18N.en[pt] || pt) : pt) + " ");
      if (count) btn.append(count);
    });
    const btn = $("lang-toggle");
    if (btn) btn.textContent = lang === "en" ? "PT" : "EN";
  }

  /* ---------------- Multiagentes ---------------------------------- */
  let maPlanId = null, maTimer = null;
  async function maRefresh() {
    const host = $("multiagent-state");
    if (!host) return;
    try {
      const r = await fetch(API + "/multiagent/plans");
      const d = await r.json();
      const plans = d.plans || d.result?.plans || [];
      if (!plans.length) {
        host.innerHTML = '<p class="muted-note">Nenhum plano ainda. ' +
          "Descreva um objetivo e a Myra divide entre pesquisa, código, " +
          "desktop e revisão.</p>";
        return;
      }
      const plan = plans.find(p => p.id === maPlanId) || plans[plans.length - 1];
      maPlanId = plan.id;
      const steps = plan.subtasks || plan.subtarefas || [];
      host.innerHTML =
        `<div class="ma-head"><strong>${esc(plan.objective || plan.objetivo || "Plano")}</strong>` +
        `<span class="plugin-state">${esc(plan.state || plan.estado || "")}</span></div>` +
        steps.map(s => `<div class="ma-step"><span class="ma-role">${esc(s.role || s.papel || "agente")}</span>` +
          `<span class="ma-title">${esc(s.title || s.titulo || "")}</span>` +
          `<span class="plugin-state">${esc(s.state || s.estado || "pendente")}</span>` +
          (s.result || s.error || s.waiting_reason
            ? `<small>${esc(String(s.result || s.error || s.waiting_reason).slice(0, 240))}</small>` : "") +
          "</div>").join("");
    } catch (e) {
      host.innerHTML = '<p class="muted-note">Backend indisponível: ' +
        esc(e.message) + "</p>";
    }
  }
  async function maAction(action, body) {
    const status = $("multiagent-status");
    try {
      const r = await fetch(API + action, {
        method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify(body || {})});
      const d = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(d.detail || d.result || ("HTTP " + r.status));
      if (status) status.textContent = "OK";
      return d;
    } catch (e) {
      if (status) status.textContent = "Erro: " + e.message;
      return null;
    } finally { maRefresh(); }
  }

  /* ---------------- Música ---------------------------------------- */
  let musicSource = "auto";
  async function musicInit() {
    try {
      const r = await fetch(API + "/music/preferences");
      const d = await r.json();
      const pref = d.fonte_predominante || d.result?.fonte_predominante;
      if (pref) { musicSource = pref; $("music-source").value = pref; }
      const s = await (await fetch(API + "/music/status")).json();
      const st = s.result || s;
      $("music-status").textContent =
        ["spotify", "deezer", "youtube"].map(f =>
          f + ": " + (st[f]?.conectado || st[f]?.connected || f === "youtube"
            ? "pronto" : "não conectado")).join(" · ");
    } catch (e) {
      $("music-status").textContent = "Backend indisponível: " + e.message;
    }
  }
  async function musicSearch() {
    const q = $("music-query").value.trim();
    const host = $("music-results");
    if (!q) return;
    host.innerHTML = '<p class="muted-note">Buscando…</p>';
    try {
      const r = await fetch(API + "/music/search?q=" +
        encodeURIComponent(q) + "&fonte=" + musicSource + "&limit=12");
      const d = await r.json();
      const items = d.resultados || d.result?.resultados || d.results || [];
      if (!items.length) {
        host.innerHTML = '<p class="muted-note">' +
          esc(d.aviso || d.result?.aviso || "Nenhum resultado. " +
            "Se a fonte predominante estiver desconectada, conecte-a " +
            "ou troque a fonte acima.") + "</p>";
        return;
      }
      host.replaceChildren();
      items.forEach(item => {
        const row = document.createElement("div");
        row.className = "music-row";
        const dur = item.duracao_seg
          ? Math.floor(item.duracao_seg / 60) + ":" +
            String(item.duracao_seg % 60).padStart(2, "0") : "";
        row.innerHTML = (item.capa_url
            ? `<img class="music-cover" src="${esc(item.capa_url)}" alt="">` : "") +
          `<div class="music-meta"><strong>${esc(item.titulo || item.title)}</strong>` +
          `<small>${esc(item.artista || item.artist || "")} ${dur}</small></div>` +
          `<span class="plugin-state">${esc(item.fonte || musicSource)}</span>`;
        const play = document.createElement("button");
        play.type = "button"; play.className = "primary-button";
        play.textContent = "▶ Tocar";
        play.addEventListener("click", () => musicPlay(item));
        row.append(play);
        host.append(row);
      });
    } catch (e) {
      host.innerHTML = '<p class="muted-note">Busca falhou: ' +
        esc(e.message) + "</p>";
    }
  }
  async function musicPlay(item) {
    const player = $("music-player");
    const fonte = item.fonte || musicSource;
    if (fonte === "youtube" && (item.id || item.url)) {
      const r = await fetch(API + "/music/youtube/embed?url=" +
        encodeURIComponent(item.url || item.id) + "&autoplay=true");
      const d = await r.json();
      const embed = d.embed_url || d.result?.embed_url;
      player.innerHTML = embed
        ? `<iframe class="music-embed" src="${esc(embed)}" ` +
          'allow="autoplay; encrypted-media" allowfullscreen ' +
          'title="YouTube"></iframe>'
        : '<p class="muted-note">Não foi possível incorporar o vídeo.</p>';
      return;
    }
    if (item.preview_url) {
      player.innerHTML = `<audio controls autoplay src="${esc(item.preview_url)}"></audio>` +
        '<p class="muted-note">Prévia oficial de 30s do Deezer.</p>';
      return;
    }
    if (fonte === "spotify") {
      const r = await fetch(API + "/music/spotify/control", {
        method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({acao: "play", uri: item.uri || item.id})});
      const d = await r.json().catch(() => ({}));
      player.innerHTML = '<p class="muted-note">' +
        esc(r.ok ? "Tocando no seu Spotify." :
          (d.detail || d.result || "Spotify não conectado ou sem Premium.")) +
        "</p>";
      return;
    }
    player.innerHTML = '<p class="muted-note">Sem reprodução direta ' +
      "para esta fonte neste item.</p>";
  }

  /* ---------------- Code Studio ao vivo na conversa --------------- */
  let codeTimer = null;
  async function codePanelRefresh() {
    const host = $("code-live-panel");
    if (!host) return;
    try {
      const r = await fetch(API + "/code/panel");
      if (!r.ok) { host.hidden = true; return; }
      const d = await r.json();
      const panel = d.painel || d.panel || d.result || d;
      const steps = panel.passos || panel.steps || [];
      if (!steps.length && !panel.preview) { host.hidden = true; return; }
      host.hidden = false;
      host.innerHTML = "<strong>Código ao vivo</strong>" +
        steps.slice(-8).map(s =>
          `<div class="ma-step"><span>${esc(s.ferramenta || s.titulo || s.title || "")} ${esc(s.resumo || "")}</span>` +
          `<span class="plugin-state">${s.ok === false ? "erro" : s.ok === true ? "ok" : "em curso"}</span></div>`).join("") +
        (panel.preview
          ? '<button type="button" class="soft-button" id="code-live-preview">Ver preview</button>'
          : "");
      const btn = $("code-live-preview");
      if (btn) btn.addEventListener("click", async () => {
        const pr = await fetch(API + "/code/preview");
        const html = await pr.text();
        const frame = $("preview-frame") || $("full-preview-frame");
        if (frame) frame.srcdoc = html;
        document.querySelector('[data-view="code"]')?.click();
      });
    } catch (_) { /* backend offline: painel some, sem fingir */ }
  }

  /* ---------------- ligação com as telas -------------------------- */
  document.addEventListener("DOMContentLoaded", () => {
    applyLang(localStorage.getItem("myra-lang") || "pt-BR");
    window.addEventListener("storage", e => {
      if (e.key === "myra-lang" && e.newValue)
        applyLang(e.newValue === "en" ? "en" : "pt-BR");
    });
    $("lang-toggle")?.addEventListener("click", () =>
      applyLang(document.documentElement.lang === "en" ? "pt-BR" : "en"));

    $("multiagent-create")?.addEventListener("click", async () => {
      const objetivo = $("multiagent-objective").value.trim();
      if (!objetivo) return;
      const d = await maAction("/multiagent/plans", {objetivo});
      maPlanId = d?.plan?.id || d?.result?.id || d?.id || maPlanId;
    });
    $("multiagent-run")?.addEventListener("click", () =>
      maPlanId && maAction(`/multiagent/plans/${maPlanId}/run`, {tudo: true}));
    $("multiagent-pause")?.addEventListener("click", () =>
      maPlanId && maAction(`/multiagent/plans/${maPlanId}/control`,
        {acao: "pausar"}));
    $("multiagent-cancel")?.addEventListener("click", () =>
      maPlanId && maAction(`/multiagent/plans/${maPlanId}/control`,
        {acao: "cancelar"}));
    $("multiagent-refresh")?.addEventListener("click", maRefresh);

    $("music-search-button")?.addEventListener("click", musicSearch);
    $("integration-search")?.addEventListener("input", e => {
      const q = e.target.value.toLowerCase();
      document.querySelectorAll(".integration-card").forEach(card =>
        card.style.display = card.textContent.toLowerCase().includes(q) ? "" : "none");
    });
    document.querySelectorAll("[data-music-source]").forEach(tab =>
      tab.addEventListener("click", async () => {
        document.querySelectorAll("[data-music-source]").forEach(t =>
          t.setAttribute("aria-selected", String(t === tab)));
        const sel = $("music-source");
        if (sel) { sel.value = tab.dataset.musicSource;
          sel.dispatchEvent(new Event("change")); }
        if ($("music-query")?.value.trim()) musicSearch();
      }));
    $("music-query")?.addEventListener("keydown", e => {
      if (e.key === "Enter") musicSearch();
    });
    $("music-source")?.addEventListener("change", async e => {
      musicSource = e.target.value;
      await fetch(API + "/music/preferences", {
        method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({fonte_predominante: musicSource})})
        .catch(() => {});
    });

    // Polling só quando a tela está visível (sem animação falsa).
    setInterval(() => {
      if ($("view-autonomy")?.classList.contains("active")) maRefresh();
      if ($("view-chat")?.classList.contains("active")) codePanelRefresh();
    }, 4000);
    document.querySelector('[data-view="autonomy"]')
      ?.addEventListener("click", maRefresh);
    document.querySelector('[data-view="music"]')
      ?.addEventListener("click", musicInit);
  });
})();
