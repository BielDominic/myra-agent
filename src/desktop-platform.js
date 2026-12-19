/* Integração MYRA Desktop <-> backend atual.
   Carregado ANTES de desktop.js: injeta o token local em toda chamada
   ao backend (era a causa do "Biblioteca indisponível": a plataforma
   chamava sem Authorization e recebia 401) e adiciona as telas novas
   (Multiagentes, Música, painel de código ao vivo, idioma). */
(() => {
  const API = "http://127.0.0.1:8000";
  const MUSIC_ICONS = {
    "anterior": '<svg class="music-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M6 5v14" stroke-width="2.4"/><path d="M19 6.5v11L9.5 12Z" fill="currentColor"/></svg>',
    "proxima": '<svg class="music-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M18 5v14" stroke-width="2.4"/><path d="m5 6.5 9.5 5.5L5 17.5Z" fill="currentColor"/></svg>',
    "pause": '<svg class="music-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="6.5" y="5" width="3.6" height="14" rx="1.2" fill="currentColor" stroke="none"/><rect x="13.9" y="5" width="3.6" height="14" rx="1.2" fill="currentColor" stroke="none"/></svg>',
    "play": '<svg class="music-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M8 5.5v13l11-6.5Z" fill="currentColor"/></svg>',
    "clipe": '<svg class="music-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="5" width="18" height="14" rx="3"/><path d="m10.5 9.5 5 2.5-5 2.5Z" fill="currentColor"/></svg>',
    "volume": '<svg class="music-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 9.5v5h3.5L12 18.5v-13L7.5 9.5H4Z" fill="currentColor"/><path d="M15.5 9.5a4 4 0 0 1 0 5"/><path d="M18 7a7.5 7.5 0 0 1 0 10"/></svg>',
    "volume-baixo": '<svg class="music-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 9.5v5h3.5L12 18.5v-13L7.5 9.5H4Z" fill="currentColor"/><path d="M15.5 9.5a4 4 0 0 1 0 5"/></svg>',
    "mudo": '<svg class="music-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 9.5v5h3.5L12 18.5v-13L7.5 9.5H4Z" fill="currentColor"/><path d="m16 9.5 5 5M21 9.5l-5 5"/></svg>',
    "minimizar": '<svg class="music-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12h14" stroke-width="2.2"/></svg>',
    "encerrar": '<svg class="music-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="6.5" y="6.5" width="11" height="11" rx="2" fill="currentColor" stroke="none"/></svg>',
  };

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
  // Circuit breaker: backend morto/CORS não pode gerar tempestade de
  // retries (auditoria: 88 pedidos falhados em ~3,5 s). Após uma falha
  // de rede, pedidos ao backend falham de imediato (sem rede nem erro
  // na consola) durante um cooldown com backoff exponencial; só a
  // sonda /health volta a tentar, uma de cada vez.
  let backendFailures = 0, backendCooldownUntil = 0, healthInFlight = null;
  let ensureBackendAt = 0;
  function backendError() {
    const e = new Error("backend da Myra não respondeu — verifique se ele está ligado");
    e.code = "MYRA_BACKEND_UNREACHABLE";
    return e;
  }
  function noteBackendFailure() {
    backendFailures += 1;
    const wait = Math.min(30000, 2000 * Math.pow(2, backendFailures - 1));
    backendCooldownUntil = Date.now() + wait;
  }
  function noteBackendSuccess() { backendFailures = 0; backendCooldownUntil = 0; }
  window.myraBackendState = () => ({
    failures: backendFailures,
    cooldownMs: Math.max(0, backendCooldownUntil - Date.now()) });
  // Sonda sem CORS: se o servidor responde (resposta opaca) mas o
  // pedido normal falhou, o problema é origem/CORS/autenticação —
  // não backend morto. Se também falhar, o backend está mesmo fora.
  window.myraProbeBackend = async () => {
    try {
      await nativeFetch(API + "/health", {mode: "no-cors", cache: "no-store",
        signal: AbortSignal.timeout ? AbortSignal.timeout(4000) : undefined});
      return true;
    } catch (_) { return false; }
  };
  window.fetch = async (input, init = {}) => {
    const url = typeof input === "string" ? input : input?.url || "";
    const isApi = url.startsWith(API);
    const isHealth = isApi && url.startsWith(API + "/health");
    if (isApi && !isHealth && Date.now() < backendCooldownUntil)
      throw backendError();
    if (isHealth && healthInFlight) return healthInFlight;
    const run = (async () => {
      if (isApi) {
        const token = await localToken();
        if (token) {
          const headers = new Headers(
            init.headers || (typeof input !== "string" ? input.headers : undefined));
          if (!headers.has("Authorization"))
            headers.set("Authorization", "Bearer " + token);
          init = { ...init, headers };
        }
      }
      let response;
      try { response = await nativeFetch(input, init); }
      catch (err) {
        if (!isApi) throw err;
        noteBackendFailure();
        // Pede ao Tauri para (re)arrancar o backend no máximo 1x/30 s;
        // sem retry cego: os pollers voltam após o cooldown.
        if (window.__TAURI__?.core?.invoke &&
            Date.now() - ensureBackendAt > 30000) {
          ensureBackendAt = Date.now();
          try { await window.__TAURI__.core.invoke("ensure_backend"); } catch (_) {}
        }
        throw backendError();
      }
      if (isApi) noteBackendSuccess();
      if (isApi && response.status === 401) {
        // Token pode ter sido criado/rotacionado depois da abertura:
        // relê do arquivo nativo e repete UMA vez (sem loop).
        const token = await localToken(true);
        const headers = new Headers(init.headers || {});
        if (token && headers.get("Authorization") !== "Bearer " + token) {
          headers.set("Authorization", "Bearer " + token);
          response = await nativeFetch(input, { ...init, headers });
        }
      }
      return response;
    })();
    if (isHealth) {
      healthInFlight = run;
      run.catch(() => {}).finally(() => {
        if (healthInFlight === run) healthInFlight = null; });
    }
    return run;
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
      "Biblioteca":"Library","Biblioteca de plugins":"Plugin library",
      "Automação":"Automation","Laboratório":"Lab",Agenda:"Calendar",
      GPS:"GPS","Mídias e Documentos":"Media & Documents",
      "Servidores e Docker":"Servers & Docker",Autonomia:"Autonomy",
      Modelos:"Models","Primeiros passos":"Getting started",
      "Configurações":"Settings","Nova conversa":"New chat"},
  };
  let langToastTimer = null;
  function langFeedback(lang) {
    let toast = document.getElementById("myra-lang-toast");
    if (!toast) {
      toast = document.createElement("div");
      toast.id = "myra-lang-toast"; toast.className = "myra-lang-toast";
      toast.setAttribute("role", "status"); toast.setAttribute("aria-live", "polite");
      document.body.append(toast);
    }
    toast.textContent = lang === "en"
      ? "Interface in English" : "Interface em Português (Brasil)";
    toast.classList.add("show");
    clearTimeout(langToastTimer);
    langToastTimer = setTimeout(() => toast.classList.remove("show"), 2600);
  }
  function applyLang(lang, opts) {
    lang = lang === "en" ? "en" : "pt-BR";
    localStorage.setItem("myra-lang", lang);
    if (window.MyraI18n) window.MyraI18n.setLanguage(lang, false);
    // Só persiste no backend quando a pessoa troca (não a cada arranque,
    // para não gerar pedidos/erros com o backend fora do ar).
    if (opts && opts.persist) {
      fetch(API + "/settings", {method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({language: lang})}).catch(() => {});
    }
    if (opts && opts.feedback) langFeedback(lang);
    const langValue = $("settings-language-value");
    if (langValue) langValue.textContent =
      lang === "en" ? "English" : "Português (Brasil)";
    document.documentElement.lang = lang === "en" ? "en" : "pt-BR";
    document.querySelectorAll(".nav-item").forEach(btn => {
      const clone = btn.cloneNode(true);
      clone.querySelectorAll(".nav-count,.nav-icon").forEach(n => n.remove());
      const pt = btn.dataset.labelPt || clone.textContent.trim();
      btn.dataset.labelPt = pt;
      const icon = btn.querySelector(".nav-icon");
      const count = btn.querySelector(".nav-count");
      btn.textContent = "";
      if (icon) btn.append(icon);
      const label = lang === "en" ? (I18N.en[pt] || pt) : pt;
      btn.append(" " + label + " ");
      if (count) btn.append(count);
      btn.title = label; btn.setAttribute("aria-label", label);
    });
    const btn = $("lang-toggle");
    if (btn) {
      btn.textContent = lang === "en" ? "EN" : "PT";
      btn.setAttribute("aria-pressed", String(lang === "en"));
      btn.title = lang === "en"
        ? "Interface in English — switch to Português"
        : "Interface em Português — switch to English";
    }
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
  let musicSource = "youtube"; // só YouTube por hora
  // Fila da plataforma: resultados da busca + histórico da sessão.
  // Sem isto, proxima/anterior (daqui ou pedidos pelo widget) eram
  // ignorados em applyMusicCommand — botão morto.
  let musicQueue = [], musicQueueIndex = -1, musicHistory = [],
      musicCurrent = null;
  // Autoplay sem repetições (mesma regra do widget): o que já tocou
  // nesta sessão fica fora das próximas escolhas; no fim da fila,
  // relacionadas novas da faixa atual anexam à sequência em vez de
  // voltar à lista inicial da pesquisa.
  const musicTocadas = new Set();
  const musicChave = (i) => String(i?.video_id || i?.id || i?.uri
    || ((i?.titulo || "") + "|" + (i?.artista || ""))).toLowerCase();
  const musicMarcarTocada = (i) => { if (i) musicTocadas.add(musicChave(i)); };
  // Reprodução automática: ligada por padrão (mesma chave do
  // widget); fim natural -> próxima da fila ou relacionada.
  let musicAutoplay = localStorage.getItem("myra-music-autoplay") !== "0";
  let musicPausaManual = false, musicFimTratado = "";
  let musicPosicaoSeg = 0; // posição real (infoDelivery do player)
  async function musicInit() {
    try {
      const r = await fetch(API + "/music/preferences");
      const d = await r.json();
      const pref = d.fonte_predominante || d.result?.fonte_predominante;
      musicSource = "youtube";
      const s = await (await fetch(API + "/music/status")).json();
      const st = s.result || s;
      $("music-status").textContent = "YouTube pronto — navegue no site real acima, ou busque para o player da Myra.";
      youtubeIniciar();
    } catch (e) {
      $("music-status").textContent = "Backend indisponível: " + e.message;
    }
  }

  async function musicSearch() {
    const q = $("music-query").value.trim();
    const host = $("music-results");
    if (!q) { $("music-query")?.focus(); return; }
    const empty = $("music-empty"); if (empty) empty.hidden = true;
    host.innerHTML = '<p class="muted-note">Buscando…</p>';
    try {
      const r = await fetch(API + "/music/search?q=" +
        encodeURIComponent(q) + "&fonte=" + musicSource + "&limit=12");
      const d = await r.json();
      const items = d.resultados || d.result?.resultados || d.results || [];
      if (!items.length) {
        const empty = $("music-empty"); if (empty) empty.hidden = false;
        host.innerHTML = '<p class="muted-note">' +
esc(d.aviso || d.result?.aviso || "Nenhum resultado no YouTube.") + "</p>";
        return;
      }
      host.replaceChildren();
      musicQueue = items;
      items.forEach((item, idx) => {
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
        play.innerHTML = MUSIC_ICONS.play + " Tocar";
        play.addEventListener("click", () => musicPlay(item, idx));
        row.append(play);
        host.append(row);
      });
    } catch (e) {
      host.innerHTML = '<p class="muted-note">Busca falhou: ' +
        esc(e.message) + "</p>";
    }
  }

  /* YouTube real dentro da Myra: webview filha nativa (Rust,
     multiwebview) com o youtube.com verdadeiro sobre o palco da
     aba. Iframe é bloqueado pelo YouTube, por isso nada de
     réplica: home/recomendações/pesquisa/canais são os do site.
     A ponte de estado (Rust) diz id/título/posição/a tocar, para
     uma só reprodução ativa com widget e player incorporado. */
  let ytWebviewOk = false, ytWebviewVisivel = false;
  let ytSyncSeq = 0; // corrida: show assíncrono não pode reaparecer
                     // depois de trocar de aba (só o esconder invalida)
  let ytMostrando = false;
  let ytEstado = null;        // último estado vindo da ponte
  let ytDono = false;         // o vídeo a tocar vive na webview
  let ytBounds = "";
  const ytInvoke = (cmd, args) => window.__TAURI__?.core?.invoke
    ? window.__TAURI__.core.invoke(cmd, args)
    : Promise.reject(new Error("sem janela nativa"));
  function youtubeFallback(mostrar) {
    const fb = $("youtube-fallback");
    if (fb) fb.hidden = !mostrar;
  }
  function youtubeBloqueadoPorOverlay() {
    // Webview nativa fica sempre por cima do HTML: modal/boas-vindas/
    // bloqueio abertos escondem o YouTube em vez de serem invadidos.
    const modal = $("modal-backdrop");
    if (modal && !modal.hidden) return true;
    return !!document.querySelector(".myra-modal-overlay");
  }
  async function youtubeSincronizar() {
    const seq = ytSyncSeq;
    const stage = $("youtube-stage");
    const view = $("view-music");
    if (!stage || !view) return;
    const ativa = view.classList.contains("active") && !document.hidden
      && !youtubeBloqueadoPorOverlay();
    const rect = stage.getBoundingClientRect();
    // Contenção: recorta o palco à área visível da janela, para a
    // webview nunca invadir topbar/outras telas ao rolar.
    const x = Math.max(0, rect.left), y = Math.max(0, rect.top);
    const largura = Math.min(rect.right, window.innerWidth) - x;
    const altura = Math.min(rect.bottom, window.innerHeight) - y;
    const dentro = ativa && largura > 80 && altura > 80;
    if (!dentro) {
      ytSyncSeq++; // invalida qualquer show ainda a caminho
      if (ytWebviewVisivel || ytMostrando) {
        ytWebviewVisivel = false; ytBounds = "";
        // Só esconde: não pausa nem navega — a música continua e
        // voltar à aba Música mostra a mesma página, sem reiniciar.
        ytInvoke("youtube_hide").catch(() => {});
      }
      return;
    }
    const chave = [x, y, largura, altura]
      .map(v => Math.round(v)).join(",");
    if (ytMostrando) return; // show a caminho; não duplicar
    if (ytWebviewVisivel && chave === ytBounds) return;
    ytBounds = chave;
    const args = {x, y, width: largura, height: altura};
    ytMostrando = true;
    try {
      if (!ytWebviewOk) {
        await ytInvoke("youtube_show", args);
        ytWebviewOk = true;
        youtubeFallback(false);
      } else if (!ytWebviewVisivel) {
        await ytInvoke("youtube_show", args);
      } else {
        await ytInvoke("youtube_bounds", args);
      }
      if (seq !== ytSyncSeq) {
        // Trocou de aba/modal enquanto o show assíncrono corria:
        // esconde de novo em vez de invadir a tela nova.
        ytWebviewVisivel = false; ytBounds = "";
        ytInvoke("youtube_hide").catch(() => {});
        return;
      }
      ytWebviewVisivel = true;
    } catch (e) {
      // App antigo sem o comando, ou fora do Tauri: estado honesto,
      // nunca um iframe fingido do youtube.com.
      ytWebviewOk = false; ytWebviewVisivel = false; ytBounds = "";
      youtubeFallback(true);
    } finally { ytMostrando = false; }
  }
  function youtubeControlar(acao, valor) {
    if (!ytWebviewOk) return Promise.resolve(false);
    return ytInvoke("youtube_control", {acao, valor: valor ?? null})
      .then(() => true).catch(() => false);
  }
  function youtubePausar() {
    if (ytDono) youtubeControlar("pause");
  }
  let ytIniciado = false;
  function youtubeIniciar() {
    if (ytIniciado) { youtubeSincronizar(); return; }
    ytIniciado = true;
    const abrirExterno = () => {
      const url = ytEstado?.url || "https://www.youtube.com/";
      if (window.__TAURI__?.core?.invoke)
        ytInvoke("open_external_url", {url}).catch(() => window.open(url));
      else window.open(url);
    };
    $("youtube-back")?.addEventListener("click",
      () => youtubeControlar("back"));
    $("youtube-forward")?.addEventListener("click",
      () => youtubeControlar("forward"));
    $("youtube-reload")?.addEventListener("click",
      () => youtubeControlar("reload"));
    $("youtube-home")?.addEventListener("click", () =>
      ytInvoke("youtube_navigate", {url: "https://www.youtube.com/"})
        .catch(() => youtubeFallback(true)));
    $("youtube-open-browser")?.addEventListener("click", abrirExterno);
    $("youtube-fallback-open")?.addEventListener("click", abrirExterno);
    const ouvir = window.__TAURI__?.event?.listen;
    if (ouvir) {
      ouvir("myra-youtube-nav", e => {
        const url = e.payload?.url || "";
        const addr = $("youtube-address");
        if (addr && url) addr.textContent =
          url.replace(/^https:\/\/(www\.)?/, "");
      }).catch(() => {});
      ouvir("myra-youtube-new-window", e => {
        const url = e.payload?.url;
        if (url) ytInvoke("youtube_navigate", {url}).catch(() => {});
      }).catch(() => {});
      ouvir("myra-youtube-state", e => youtubeEstado(e.payload))
        .catch(() => {});
    }
    window.addEventListener("resize", youtubeSincronizar);
    document.addEventListener("scroll", youtubeSincronizar, true);
    // Trocar de aba esconde já (antes só sincronizava com a aba
    // Música ativa, por isso o YouTube invadia Automação/Chat).
    document.addEventListener("myra:view-change", youtubeSincronizar);
    document.addEventListener("visibilitychange", youtubeSincronizar);
    // Rede de segurança barata: também fora da aba, para esconder
    // se algum caminho trocar a vista sem disparar o evento.
    setInterval(()=>{if(!document.hidden)youtubeSincronizar()},500);
    youtubeSincronizar();
  }
  // Estado real do vídeo na webview -> estado partilhado. A tocar
  // aqui pausa embed/widget (uma só reprodução); pausar aqui
  // reflete no widget sem inventar faixa.
  function youtubeEstado(estado) {
    if (!estado) return;
    ytEstado = estado;
    const addr = $("youtube-address");
    if (addr && estado.url)
      addr.textContent = estado.url.replace(/^https:\/\/(www\.)?/, "");
    if (!estado.video_id) {
      if (ytDono && !estado.playing) ytDono = false;
      return;
    }
    musicPosicaoSeg = estado.posicao_seg || 0;
    const item = {fonte: "youtube", video_id: estado.video_id,
      id: estado.video_id, titulo: estado.titulo || "YouTube",
      artista: "YouTube", capa_url:
        "https://i.ytimg.com/vi/" + estado.video_id + "/hqdefault.jpg",
      uri: "https://www.youtube.com/watch?v=" + estado.video_id,
      duracao_seg: estado.duracao_seg || null};
    if (estado.playing) {
      const player = $("music-player");
      player?.querySelector("iframe")?.contentWindow?.postMessage(
        JSON.stringify({event: "command", func: "pauseVideo", args: []}), "*");
      player?.querySelector("audio")?.pause();
      ytDono = true;
      musicCurrent = item;
      musicPausaManual = false;
      reportMusic(item, true, "youtube");
      const ms = $("music-status");
      if (ms) ms.textContent = "A tocar no YouTube: " + item.titulo;
    } else if (ytDono) {
      reportMusic(item, false, "youtube");
    }
    renderNowPlaying._assinatura = "";
  }

  let musicCmdSeq = 0, musicStateSeq = -1;
  async function reportMusic(item, playing, fonte, extra) {
    try { await fetch(API + "/music/state", {method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({playing, fonte: fonte || item?.fonte || "",
        titulo: item?.titulo || item?.title || "",
        artista: item?.artista || item?.artist || "",
        capa_url: item?.capa_url || "", uri: item?.uri || "",
        duracao_seg: item?.duracao_seg || null,
        video_id: item?.video_id || item?.id || "",
        preview_url: item?.preview_url || "",
        posicao_seg: Math.max(0, Math.floor(musicPosicaoSeg || 0)),
        fila: musicQueue, fila_indice: musicQueueIndex,
        autoplay: musicAutoplay, transferencia_para: "", ...(extra || {}),
        origem: "plataforma"})});
    } catch (_) {}
  }
  function renderNowPlaying(st) {
    const host = $("music-now-playing"); if (!host || !st) return;
    const assinatura = [st.titulo, st.artista, st.playing, st.origem,
      st.fonte, st.transferencia_para].join("|");
    if (assinatura === renderNowPlaying._assinatura) return;
    renderNowPlaying._assinatura = assinatura;
    musicStateSeq = st.seq;
    if (!st.titulo && !st.fonte) { host.replaceChildren(); return; }
    host.innerHTML = `<strong>${st.playing ? "Tocando" : "Pausado"}: ` +
      `${esc(st.titulo || "Música")}</strong> <span>${esc(st.artista || "")}` +
      ` · ${esc(st.fonte || "")} · ` +
      (st.origem === "widget" ? "a tocar no widget"
        : st.origem === "plataforma" ? "a tocar aqui na Myra"
        : "via " + esc(st.origem || "")) + `</span> `;
    [["anterior",MUSIC_ICONS.anterior],["pause",MUSIC_ICONS.pause],
     ["play",MUSIC_ICONS.play],["proxima",MUSIC_ICONS.proxima],
     ["assistir",MUSIC_ICONS.clipe + " Assistir clipe"],
     ["minimizar",MUSIC_ICONS.minimizar + " Minimizar"],
     ["encerrar",MUSIC_ICONS.encerrar + " Encerrar"]]
      .forEach(([acao, rotulo]) => {
        const b = document.createElement("button");
        b.type = "button"; b.className = "soft-button music-icon-btn"; b.innerHTML = rotulo;
        b.setAttribute("aria-label", acao);
        b.addEventListener("click", () => musicCommand(acao, st));
        host.append(b);
      });
    const autoBtn = document.createElement("button");
    autoBtn.type = "button"; autoBtn.className = "soft-button music-icon-btn";
    const pintarAuto = () => {
      autoBtn.textContent = "Reprodução automática: " +
        (musicAutoplay ? "ligada" : "desligada");
      autoBtn.setAttribute("aria-pressed", String(musicAutoplay));
      autoBtn.title = "Ao terminar, tocar a próxima da fila ou uma relacionada";
    };
    pintarAuto();
    autoBtn.addEventListener("click", () => {
      musicAutoplay = !musicAutoplay;
      localStorage.setItem("myra-music-autoplay", musicAutoplay ? "1" : "0");
      pintarAuto();
    });
    host.append(autoBtn);
    const transferBtn = document.createElement("button");
    transferBtn.type = "button";
    transferBtn.className = "soft-button music-icon-btn";
    transferBtn.textContent = st.origem === "widget"
      ? "Assistir aqui" : "Continuar no widget";
    transferBtn.title = st.origem === "widget"
      ? "Continuar aqui na Myra, de onde parou (sem tocar nos dois lados)"
      : "Continuar no widget, de onde parou (sem tocar nos dois lados)";
    transferBtn.addEventListener("click", () =>
      musicTransferir(st.origem === "widget" ? "plataforma" : "widget", st));
    host.append(transferBtn);
    // Volume REAL do sistema + mute, sincronizado nos dois sentidos.
    const mute = document.createElement("button");
    mute.type = "button"; mute.className = "soft-button music-icon-btn";
    mute.innerHTML = MUSIC_ICONS.volume; mute.title = "Silenciar / ativar som do sistema";
    mute.setAttribute("aria-label", "Silenciar sistema");
    const slider = document.createElement("input");
    slider.type = "range"; slider.min = "0"; slider.max = "100";
    slider.setAttribute("aria-label", "Volume do sistema");
    slider.title = "Volume do sistema";
    const pintar = (v, m) => { slider.value = m ? 0 : v;
      mute.innerHTML = m || v === 0 ? MUSIC_ICONS.mudo : v < 50 ? MUSIC_ICONS["volume-baixo"] : MUSIC_ICONS.volume;
      mute.dataset.muted = m ? "1" : ""; };
    const buscar = () => fetch(API + "/system/volume").then(r => r.json())
      .then(d => { if (d.suportado) pintar(d.volume, d.muted); }).catch(() => {});
    buscar();
    slider.addEventListener("change", () => {
      fetch(API + "/system/volume", {method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({volume: Number(slider.value),
          muted: Number(slider.value) === 0})})
        .then(r => r.json()).then(d => { if (d.suportado) pintar(d.volume, d.muted); })
        .catch(() => {});
    });
    mute.addEventListener("click", () => {
      fetch(API + "/system/volume", {method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({muted: !mute.dataset.muted})})
        .then(r => r.json()).then(d => { if (d.suportado) pintar(d.volume, d.muted); })
        .catch(() => {});
    });
    host.append(mute, slider);
  }
  // Uma só reprodução ativa: transferir continuando da mesma
  // posição, com fila e autoplay preservados, sem duplicar áudio.
  async function musicTransferir(para, st) {
    const status = $("music-status");
    if (para === "widget") {
      const player = $("music-player");
      const frame = player?.querySelector("iframe");
      const audio = player?.querySelector("audio");
      musicPausaManual = true;
      youtubePausar();
      frame?.contentWindow?.postMessage(JSON.stringify(
        {event: "command", func: "pauseVideo", args: []}), "*");
      audio?.pause();
      if (status) status.textContent =
        "A continuar no widget, de onde parou…";
      await reportMusic(musicCurrent || st, false, "youtube",
        { transferencia_para: "widget" });
      renderNowPlaying._assinatura = "";
      if($("view-music")?.classList.contains("active"))musicSync();
      return;
    }
    if (status) status.textContent = "A trazer para a Myra, de onde parou…";
    await fetch(API + "/music/command", {method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({acao: "transferir", destino: "widget",
        para: "plataforma", origem: "plataforma"})}).catch(() => {});
  }
  async function musicAssumirTransferencia(st) {
    musicQueue = Array.isArray(st.fila) ? st.fila : [];
    musicQueueIndex = typeof st.fila_indice === "number"
      ? st.fila_indice : -1;
    if (typeof st.autoplay === "boolean") {
      musicAutoplay = st.autoplay;
      localStorage.setItem("myra-music-autoplay",
        musicAutoplay ? "1" : "0");
    }
    const item = { fonte: "youtube", titulo: st.titulo,
      artista: st.artista, capa_url: st.capa_url, uri: st.uri,
      video_id: st.video_id, id: st.video_id,
      duracao_seg: st.duracao_seg };
    const status = $("music-status");
    if (status) status.textContent = "A continuar aqui, de onde parou.";
    await musicPlay(item, musicQueueIndex, true, st.posicao_seg || 0);
    renderNowPlaying._assinatura = "";
    musicSync();
  }
  async function musicCommand(acao, st) {
    // Dono é outra janela (widget): comando vai pelo backend e o dono
    // confirma reportando o novo estado. Só YouTube por hora.
    // Assistir clipe/minimizar/encerrar atuam onde o vídeo vive:
    // se quem toca é o widget, o comando vai para ele (antes a
    // plataforma expandia um player vazio e nada acontecia).
    if (!st?.origem || st.origem === "plataforma")
      return applyMusicCommand(acao);
    await fetch(API + "/music/command", {method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({acao, destino: st?.origem || "widget",
        origem: "plataforma"})}).catch(() => {});
  }
  async function applyMusicCommand(acao) {
    if (acao === "abrir-youtube") {
      document.querySelector('[data-view="music"]')?.click();
      youtubeIniciar();
      setTimeout(youtubeSincronizar, 120);
      return;
    }
    const player = $("music-player");
    const audio = player?.querySelector("audio");
    const frame = player?.querySelector("iframe");
    if (acao === "encerrar") {
      musicPausaManual = true;
      youtubePausar(); ytDono = false;
      // Encerra e o player some até o usuário tocar outra música.
      if (audio) { audio.pause(); audio.removeAttribute("src"); }
      if (player) { player.replaceChildren();
        player.classList.remove("music-minimizado","music-video-expandido"); }
      musicCurrent = null; musicQueue = []; musicQueueIndex = -1;
      musicHistory = [];
      await reportMusic({titulo:"",artista:""}, false, "");
      musicStateSeq = -1; musicSync();
      const ms = $("music-status");
      if (ms) ms.textContent = "Música encerrada. Busque outra para tocar.";
      return;
    }
    if (acao === "assistir" || acao === "minimizar") {
      // Só muda tamanho/visibilidade do MESMO iframe: sem trocar src,
      // sem recriar o player — o clipe não reinicia e a música segue.
      if (acao === "assistir") {
        if (ytDono) {
          // O clipe já é o vídeo real na vista do YouTube.
          document.querySelector('[data-view="music"]')?.click();
          youtubeIniciar();
          setTimeout(youtubeSincronizar, 120);
          $("youtube-stage")?.scrollIntoView(
            {behavior: "smooth", block: "center"});
          const ms = $("music-status");
          if (ms) ms.textContent =
            "A assistir ao clipe do que está a tocar, no YouTube.";
          return;
        }
        // Só mostrar o vídeo do que está a tocar: mesmo iframe,
        // mesmo src, mesma posição — nada de trocar/reiniciar faixa.
        if (!frame?.src) {
          const ms = $("music-status");
          if (ms) ms.textContent =
            "Clipe disponível quando uma faixa do YouTube estiver tocando aqui.";
          return;
        }
        document.querySelector('[data-view="music"]')?.click();
        const expandido = player?.classList.contains("music-video-expandido");
        player?.classList.remove("music-minimizado");
        player?.classList.toggle("music-video-expandido", !expandido);
        if (!expandido)
          frame?.scrollIntoView({behavior: "smooth", block: "center"});
        const ms = $("music-status");
        if (ms) ms.textContent = expandido
          ? "Clipe fechado — a música continua."
          : "A assistir ao clipe do que está a tocar.";
      } else {
        player?.classList.remove("music-video-expandido");
        player?.classList.add("music-minimizado");
      }
      return;
    }
    if (acao === "proxima" || acao === "anterior") {
      if (ytDono) {
        // Próxima do próprio YouTube; anterior volta no histórico.
        await youtubeControlar(acao === "proxima" ? "next" : "back");
        return;
      }
      await musicSkip(acao);
      return;
    }
    if (acao === "transferir") {
      await musicTransferir("widget");
      return;
    }
    if (acao === "pause") musicPausaManual = true;
    if (acao === "play") { musicPausaManual = false; musicFimTratado = ""; }
    if (ytDono && (acao === "pause" || acao === "play"))
      await youtubeControlar(acao);
    if (audio) { if (acao === "pause") audio.pause();
      if (acao === "play") { if (audio.ended) audio.currentTime = 0;
        audio.play().catch(() => {}); } }
    if (frame?.contentWindow && (acao === "pause" || acao === "play")) {
      frame.contentWindow.postMessage(JSON.stringify({event: "command",
        func: acao === "pause" ? "pauseVideo" : "playVideo", args: []}), "*");
    }
    const st = (await (await fetch(API + "/music/state")).json())
      .tocando_agora || {};
    if (acao === "pause" || acao === "play")
      await reportMusic(st, acao === "play", st.fonte);
    musicStateSeq = -1; musicSync();
  }
  window.addEventListener("message", (ev) => {
    // YouTube avisa o fim (state 0): mantém player/faixa, só pausa.
    try { const d = typeof ev.data === "string" ? JSON.parse(ev.data) : ev.data;
      if (d?.event === "infoDelivery"
          && typeof d?.info?.currentTime === "number")
        musicPosicaoSeg = d.info.currentTime;
      if (d?.event === "onStateChange" && d?.info === 0) {
        const chaveFim = musicCurrent?.video_id || musicCurrent?.id ||
          musicCurrent?.titulo || "";
        if (musicAutoplay && !musicPausaManual && musicCurrent
            && musicFimTratado !== chaveFim) {
          musicFimTratado = chaveFim;
          const _ms2 = $("music-status");
          if (_ms2) _ms2.textContent =
            "Reprodução automática: próxima faixa…";
          musicSkip("proxima");
          return;
        }
        $("music-player")?.classList.remove("music-minimizado");
        const _ms = $("music-status");
        if (_ms) _ms.textContent = "Terminou — toque ▶ para ouvir de novo.";
        fetch(API + "/music/state").then(r => r.json()).then(x => {
          const st = x.tocando_agora || {};
          if (st.fonte === "youtube") reportMusic(st, false, "youtube");
        }).catch(() => {});
      } } catch (_) {}
  });
  async function musicSync() {
    try {
      const d = await (await fetch(API + "/music/state?destino=plataforma" +
        "&desde=" + musicCmdSeq)).json();
      const stSync = d.tocando_agora || {};
      if (stSync.transferencia_para === "plataforma"
          && stSync.origem !== "plataforma" && stSync.titulo) {
        await musicAssumirTransferencia(stSync);
      } else {
        if (stSync.origem === "widget" && stSync.playing) {
          youtubePausar(); ytDono = false;
        }
        renderNowPlaying(stSync);
      }
      for (const cmd of d.comandos || []) {
        musicCmdSeq = Math.max(musicCmdSeq, cmd.seq);
        await applyMusicCommand(cmd.acao);
      }
    } catch (_) { /* reconecta no próximo polling */ }
  }
  // Pular/voltar na plataforma (também atende comandos do widget):
  // fila da busca, histórico da sessão e, sem fila, relacionadas
  // reais do artista/título. Feedback visível em #music-status.
  async function musicSkip(acao) {
    const status = $("music-status");
    const dizer = (m) => { if (status) status.textContent = m; };
    if (!musicCurrent) {
      const st = (await (await fetch(API + "/music/state")).json()
        .catch(() => ({}))).tocando_agora || {};
      if (st.titulo) musicCurrent = st;
    }
    if (!musicCurrent) { dizer("Sem faixa a tocar para saltar."); return; }
    if (acao === "anterior") {
      if (musicQueueIndex > 0 && musicQueue[musicQueueIndex - 1]) {
        dizer("Anterior: " + (musicQueue[musicQueueIndex - 1].titulo || "faixa"));
        await musicPlay(musicQueue[musicQueueIndex - 1], musicQueueIndex - 1);
        return;
      }
      const anterior = musicHistory.pop();
      if (anterior) {
        dizer("Anterior: " + (anterior.titulo || "faixa"));
        await musicPlay(anterior, -1, true);
        return;
      }
      dizer("Sem faixa anterior nesta sessão.");
      return;
    }
    musicMarcarTocada(musicCurrent);
    for (let i = musicQueueIndex + 1; i < musicQueue.length; i++) {
      if (!musicTocadas.has(musicChave(musicQueue[i]))) {
        dizer("Próxima: " + (musicQueue[i].titulo || "faixa"));
        await musicPlay(musicQueue[i], i);
        return;
      }
    }
    dizer("A buscar a próxima faixa…");
    try {
      const termos = [...new Set([
        [musicCurrent.titulo, musicCurrent.artista].filter(Boolean).join(" "),
        musicCurrent.artista || "", musicCurrent.titulo || "",
      ].filter(Boolean))];
      let itens = [];
      for (const termo of termos) {
        const d = await (await fetch(API + "/music/search?q=" +
          encodeURIComponent(termo) + "&fonte=youtube&limit=20")).json();
        itens = (d.resultados || []).filter(i =>
          !musicTocadas.has(musicChave(i)));
        if (itens.length) break;
      }
      if (!itens.length) {
        dizer("Não encontrei uma próxima faixa nova relacionada.");
        return;
      }
      const base = musicQueue.length ? musicQueue : [musicCurrent];
      musicQueue = [...base, ...itens];
      dizer("Próxima: " + (itens[0].titulo || "faixa"));
      await musicPlay(itens[0], base.length);
    } catch (e) {
      dizer("Não consegui buscar a próxima: " + e.message);
    }
  }
  async function musicPlay(item, queueIndex = -1, semHistorico = false, startSeg = 0) {
    musicPausaManual = false; musicFimTratado = "";
    musicMarcarTocada(item);
    youtubePausar(); ytDono = false;
    if (musicCurrent && musicCurrent !== item && !semHistorico)
      musicHistory.push(musicCurrent);
    musicCurrent = item;
    if (queueIndex >= 0) musicQueueIndex = queueIndex;
    const player = $("music-player");
    // Nova faixa nunca nasce minimizada/escondida.
    player?.classList.remove("music-minimizado", "music-video-expandido");
    const fonte = item.fonte || musicSource;
    if (fonte === "youtube" && (item.id || item.url)) {
      musicPosicaoSeg = Math.max(0, Math.floor(startSeg || 0));
      const r = await fetch(API + "/music/youtube/embed?url=" +
        encodeURIComponent(item.url || item.video_id || item.id) +
        "&autoplay=true&start=" + musicPosicaoSeg);
      const d = await r.json();
      const embed = d.embed_url || d.result?.embed_url;
      player.innerHTML = embed
        ? `<iframe class="music-embed" src="${esc(embed)}" ` +
          'allow="autoplay; encrypted-media" allowfullscreen ' +
          'title="YouTube"></iframe>'
        : '<p class="muted-note">' + esc(d.result || 'Link do YouTube não reconhecido. Use watch, youtu.be, shorts, music ou playlist.') + '</p>';
      if (embed) reportMusic(item, true, "youtube");
      return;
    }
    player.innerHTML = '<p class="muted-note">Sem reprodução direta ' +
      "para esta fonte neste item.</p>";
  }

  /* ---------------- Code Studio ao vivo na conversa --------------- */
  /* Requisito do utilizador: "código ao vivo" SÓ aparece quando a Myra
     está a programar. Passos/preview antigos persistem no backend,
     por isso mostrar por passos/preview deixava o painel preso no
     chat normal depois de terminar. Fora de programação: oculto e
     vazio, sem ocupar espaço; o resultado continua na resposta e
     no Code Studio. */
  /* Regra reforcada do utilizador (2026-12-13): codigo ao vivo SO
     enquanto estiver codando de facto, com conteudo ao vivo. Nunca
     antes de comecar, planeamento, so a pensar, aguardando, pausada,
     depois de terminar ou apos erro/timeout; pedido de codigo ainda
     nao iniciado tambem nao mostra; nunca barra vazia. Por isso:
     fase "executando" + pelo menos um passo real de codigo, e o
     backend tem de concordar (programando/visivel). */
  const CODE_LIVE_TOOLS = /code|write_file|read_file|edit|patch|create_dir|delete_file|move_file|search_in_files|run_tests|pytest|terminal|shell|git/i;
  function codeLiveProgramming(panel, steps) {
    if (!panel) return false;
    if (window.__myraCodeLiveSuppressed) return false;
    if (panel.visivel === false || panel.programando === false) return false;
    const fase = String(panel.fase || panel.phase || "").toLowerCase();
    if (fase !== "executando") return false;
    const codeSteps = (steps || []).filter(s =>
      CODE_LIVE_TOOLS.test(String(s.ferramenta || s.tool || "")));
    return codeSteps.length > 0;
  }
  let codeTimer = null;
  document.addEventListener("myra:chat-started", () => {
    window.__myraCodeLiveSuppressed = false;
  });
  document.addEventListener("myra:chat-finished", (e) => {
    // Terminou (ok, erro ou timeout): painel some ja, sem esperar
    // pelo polling; apos erro fica suprimido ate ao proximo pedido.
    if (e.detail && e.detail.error) window.__myraCodeLiveSuppressed = true;
    const host = $("code-live-panel");
    if (host) { host.hidden = true; host.innerHTML = ""; }
  });
  async function codePanelRefresh() {
    const host = $("code-live-panel");
    if (!host) return;
    const hideCodeLive = () => { host.hidden = true; host.innerHTML = ""; };
    try {
      const r = await fetch(API + "/code/panel");
      if (!r.ok) { hideCodeLive(); return; }
      const d = await r.json();
      const panel = d.painel || d.panel || d.result || d;
      const steps = panel.passos || panel.steps || [];
      if (!codeLiveProgramming(panel, steps)) { hideCodeLive(); return; }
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
    } catch (_) { hideCodeLive(); /* backend offline: painel some */ }
  }

  /* ---------------- ligação com as telas -------------------------- */
  document.addEventListener("DOMContentLoaded", () => {
    applyLang(localStorage.getItem("myra-lang") || "pt-BR");
    window.addEventListener("storage", e => {
      if (e.key === "myra-lang" && e.newValue)
        applyLang(e.newValue === "en" ? "en" : "pt-BR");
    });
    $("lang-toggle")?.addEventListener("click", () =>
      applyLang(document.documentElement.lang === "en" ? "pt-BR" : "en",
                {persist: true, feedback: true}));
    document.querySelectorAll("[data-music-suggest]").forEach(b =>
      b.addEventListener("click", () => {
        const q = $("music-query");
        if (q) { q.value = b.dataset.musicSuggest; musicSearch(); }
      }));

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
      if (document.hidden) return;
      if ($("view-autonomy")?.classList.contains("active")) maRefresh();
      if ($("view-chat")?.classList.contains("active")) codePanelRefresh();
      if($("view-music")?.classList.contains("active"))musicSync();
    }, 4000);
    document.querySelector('[data-view="autonomy"]')
      ?.addEventListener("click", maRefresh);
    document.querySelector('[data-view="music"]')
      ?.addEventListener("click", musicInit);
  });
})();
