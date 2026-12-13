/* Rodapé de versão/atualização compartilhado: plataforma + widget.
   Fonte única = backend /update/status (tasks/version.py). Verifica no
   GitHub (release ou branch main, conforme o updater existente), mostra
   estados reais e aplica com confirmação/progresso/rollback do backend,
   sem duplicar o app nem perder dados. */
(function () {
  "use strict";
  var API = "http://127.0.0.1:8000";
  function lang() {
    if (window.MyraI18n && window.MyraI18n.current) return window.MyraI18n.current();
    try { return localStorage.getItem("myra-lang") || "pt-BR"; } catch (_) { return "pt-BR"; }
  }
  function L(pt, en) { return lang() === "en" ? en : pt; }
  async function api(path, options) {
    options = options || {};
    if (!options.signal && window.AbortSignal && AbortSignal.timeout) {
      options.signal = AbortSignal.timeout(options.timeoutMs || 30000);
    }
    delete options.timeoutMs;
    var response;
    if (window.myraAuthFetch) response = await window.myraAuthFetch(API + path, options || {});
    else response = await fetch(API + path, options || {});
    var data = {};
    try { data = await response.json(); } catch (_) {}
    if (!response.ok || data.status === "erro") {
      throw new Error(data.result || data.message || ("HTTP " + response.status));
    }
    return data;
  }
  function post(path, payload) {
    return api(path, { method: "POST", headers: { "Content-Type": "application/json" },
                       body: JSON.stringify(payload || {}) });
  }

  var hosts = [];
  var last = null;
  var busy = false;
  var lastCheckAt = 0;
  var autoTriedVersion = null;

  function latestLabel(data) {
    var latest = data.latest || {};
    if (data.repair || latest.repair) {
      return L("Reparação disponível — ficheiros divergem do código alvo",
               "Repair available — files diverge from the target code");
    }
    if (latest.version && latest.version !== data.current_version) {
      return L("Nova versão ", "New version ") + latest.version + L(" disponível", " available");
    }
    if (latest.sha) {
      return L("Nova atualização disponível (", "New update available (") +
        String(latest.sha).slice(0, 7) + ")";
    }
    return L("Nova atualização disponível", "New update available");
  }
  function statusText(data) {
    if (!data) return L("Versão: verificando…", "Version: checking…");
    if (busy === "checking") return L("Verificando atualização…", "Checking for updates…");
    if (busy === "applying" || data.state === "applying") {
      return L("Atualizando… ", "Updating… ") +
        (data.progress != null ? data.progress + "%" : "");
    }
    switch (data.state) {
      case "update_available": return latestLabel(data);
      case "applied": return L("Atualização aplicada — reinicie a Myra", "Update applied — restart Myra");
      case "rebuilding":
      case "restarting": return data.message || L(
        "Código novo verificado — a recompilar a interface e a reabrir…",
        "New code verified — rebuilding the interface and reopening…");
      case "error": return data.message || L("Não foi possível atualizar (revertido) — toque em Tentar de novo", "Update failed (rolled back) — tap Try again");
      case "unavailable": return data.message || L("Não consegui consultar o GitHub", "Could not reach GitHub");
      case "no_release": return L("Nenhuma versão publicada encontrada", "No published version found");
      case "not_configured": return L("Atualização não configurada", "Updates not configured");
      case "up_to_date": return L("Você está na versão mais recente", "You're on the latest version");
      default: return data.update_available ? latestLabel(data)
        : L("Toque em verificar atualização", "Tap check for updates");
    }
  }
  function render() {
    hosts.forEach(function (h) {
      var version = last && last.current_version ? "v" + last.current_version : "v…";
      h.version.textContent = "MYRA " + version;
      h.version.title = L("Versão atual do app: ", "Current app version: ") + version;
      h.status.textContent = statusText(last);
      h.status.dataset.state = busy || (last && last.state) || "";
      h.check.textContent = L("Verificar atualização", "Check for updates");
      h.check.disabled = !!busy;
      var reiniciar = last && (last.state === "applied" || last.restart_required);
      h.apply.textContent = reiniciar
        ? L("Reiniciar agora", "Restart now")
        : (last && last.state === "error")
          ? L("Tentar de novo", "Try again")
          : L("Atualizar agora", "Update now");
      // Erro nunca deixa o botão morto: retry sempre visível/ativo.
      h.apply.hidden = !(last && (last.update_available || reiniciar ||
                                  last.state === "error")) || !!busy;
      h.apply.disabled = !!busy;
      var auto = !!(last && last.auto_update);
      h.auto.textContent = L("Automática: ", "Automatic: ") +
        (auto ? L("ligada", "on") : L("desligada", "off"));
      h.auto.setAttribute("aria-pressed", auto ? "true" : "false");
      h.auto.title = auto
        ? L("Atualização automática ligada: verifica, baixa, aplica e reinicia sozinha",
            "Automatic updates on: checks, downloads, applies and restarts by itself")
        : L("Atualização automática desligada: só avisa quando há versão nova",
            "Automatic updates off: only notifies when a new version is available");
    });
    var box = document.getElementById("auto-update-setting");
    if (box) box.checked = !!(last && last.auto_update);
  }
  function remember(data) {
    if (data && data.current_version) {
      try { localStorage.setItem("myra-known-version", data.current_version); } catch (_) {}
    }
    return data;
  }
  function knownVersion() {
    try { return localStorage.getItem("myra-known-version") || null; } catch (_) { return null; }
  }
  function newer(a, b) {
    var pa = String(a || "").split("."), pb = String(b || "").split(".");
    for (var i = 0; i < 3; i++) {
      var d = (parseInt(pa[i], 10) || 0) - (parseInt(pb[i], 10) || 0);
      if (d) return d > 0;
    }
    return false;
  }
  async function checkWithoutBackend() {
    // Sem backend ainda dá para consultar a versão remota direto no
    // GitHub (sem cache) e comparar com a última versão conhecida.
    // Aplicar continua exigindo o backend: estado honesto, sem fingir.
    var current = knownVersion();
    try {
      var url = "https://raw.githubusercontent.com/BielDominic/myra-agent/main/tasks/version.py?v=" + Date.now();
      var response = await fetch(url, { cache: "no-store" });
      if (!response.ok) throw new Error("HTTP " + response.status);
      var match = (await response.text()).match(/^VERSION\s*=\s*["']([^"']+)["']/m);
      if (!match) throw new Error("versão remota ilegível");
      var remote = match[1];
      if (current && newer(remote, current)) {
        return { state: "unavailable", current_version: current,
                 latest: { version: remote }, update_available: false,
                 message: L("Nova versão " + remote + " no GitHub — abra o backend da Myra para atualizar aqui dentro",
                            "New version " + remote + " on GitHub — start Myra's backend to update from here") };
      }
      return { state: "unavailable", current_version: current,
               latest: { version: remote }, update_available: false,
               message: current
                 ? L("Backend offline; versão remota " + remote + ", a sua é " + current,
                     "Backend offline; remote version " + remote + ", yours is " + current)
                 : L("Backend offline; versão remota " + remote,
                     "Backend offline; remote version " + remote) };
    } catch (err) {
      return { state: "unavailable", current_version: current,
               message: L("Não consegui consultar o GitHub (" + err.message + ")",
                          "Could not reach GitHub (" + err.message + ")") };
    }
  }
  var rebuildPoll = null;
  function pollRebuilding() {
    if (rebuildPoll) return;
    rebuildPoll = setInterval(async function () {
      try { last = remember(await api("/update/status")); } catch (_) {}
      render();
      if (!last || (last.state !== "rebuilding" &&
                    last.state !== "restarting")) {
        clearInterval(rebuildPoll); rebuildPoll = null;
      }
    }, 3000);
  }
  async function refresh() {
    try { last = remember(await api("/update/status")); }
    catch (_) { if (!last) last = await checkWithoutBackend(); }
    render();
    if (last && (last.state === "rebuilding" ||
                 last.state === "restarting")) pollRebuilding();
  }
  async function maybeAutoApply() {
    if (!last || !last.auto_update || busy) return;
    if (last.state === "rebuilding" || last.state === "restarting") {
      pollRebuilding(); return;
    }
    if (last.state === "applied" || last.restart_required) {
      try { await window.__TAURI__.core.invoke("restart_app"); } catch (_) {}
      return;
    }
    if (!last.update_available) return;
    var v = (last.latest && (last.latest.version || last.latest.sha)) || "nova";
    if (autoTriedVersion === v) return; // erro: nao tenta em loop
    autoTriedVersion = v;
    await apply(true);
  }
  async function check() {
    if (busy) return;
    busy = "checking"; render();
    lastCheckAt = Date.now();
    try { last = remember(await post("/update/check")); }
    catch (_) { last = await checkWithoutBackend(); }
    busy = false; render();
    maybeAutoApply();
  }
  async function apply(automatic) {
    if (busy) return;
    if (last && (last.state === "applied" || last.restart_required)) {
      // Reinicia o MESMO app instalado (sem duplicar, dados preservados).
      try {
        await window.__TAURI__.core.invoke("restart_app");
      } catch (_) {
        await myraAlert(L("Feche e abra a Myra para concluir a atualização.",
                          "Close and reopen Myra to finish the update."));
      }
      return;
    }
    if (!automatic && !await myraConfirm(L(
      "Baixar e aplicar a atualização agora? Seus dados, configurações e chaves são preservados; se falhar, a Myra faz rollback e continua na versão atual.",
      "Download and apply the update now? Your data, settings and keys are preserved; if it fails, Myra rolls back and stays on the current version."))) return;
    busy = "applying"; render();
    var poll = setInterval(refresh, 1500);
    try { last = await api("/update/apply", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ confirm: true }), timeoutMs: 600000 }); }
    catch (err) {
      // Backend pode ter reiniciado no meio: confirma pelo status real
      // antes de declarar erro; botão nunca fica desativado.
      try { last = remember(await api("/update/status")); } catch (_) {}
      if (!last || (last.state !== "applied" && !last.restart_required)) {
        last = Object.assign({}, last || {}, { state: "error", update_available: true,
          message: L("Não foi possível atualizar (" + err.message + "). Toque em Tentar de novo.",
                     "Update failed (" + err.message + "). Tap Try again.") });
      }
    } finally {
      clearInterval(poll);
      busy = false; render();
      if (last && (last.state === "rebuilding" ||
                   last.state === "restarting")) pollRebuilding();
      if (automatic && last &&
          (last.state === "applied" || last.restart_required)) {
        try { await window.__TAURI__.core.invoke("restart_app"); }
        catch (_) { render(); }
      }
    }
  }
  async function toggleAuto() {
    var enabled = !(last && last.auto_update);
    try {
      last = remember(await post("/update/auto", { enabled: enabled }));
    } catch (err) {
      last = Object.assign({}, last || {}, { state: "error",
        message: L("Não consegui salvar a atualização automática (" + err.message + ")",
                   "Could not save automatic updates (" + err.message + ")") });
    }
    render();
    if (enabled) check();
  }
  function build(host) {
    host.textContent = "";
    var version = document.createElement("span");
    version.className = "update-footer-version";
    var status = document.createElement("span");
    status.className = "update-footer-status";
    status.setAttribute("role", "status");
    status.setAttribute("aria-live", "polite");
    var checkBtn = document.createElement("button");
    checkBtn.type = "button";
    checkBtn.className = "update-footer-button";
    checkBtn.addEventListener("click", check);
    var applyBtn = document.createElement("button");
    applyBtn.type = "button";
    applyBtn.className = "update-footer-button update-footer-apply";
    applyBtn.hidden = true;
    applyBtn.addEventListener("click", function () { apply(false); });
    var autoBtn = document.createElement("button");
    autoBtn.type = "button";
    autoBtn.className = "update-footer-button update-footer-auto";
    autoBtn.addEventListener("click", toggleAuto);
    host.append(version, status, checkBtn, applyBtn, autoBtn);
    hosts.push({ version: version, status: status, check: checkBtn, apply: applyBtn, auto: autoBtn });
  }
  document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll("[data-myra-update-footer]").forEach(build);
    var autoBox = document.getElementById("auto-update-setting");
    if (autoBox) autoBox.addEventListener("change", function () {
      if (!!(last && last.auto_update) !== autoBox.checked) toggleAuto();
    });
    if (!hosts.length) return;
    render();
    // Identifica sozinha ao abrir e periodicamente (30 min/foco),
    // sem sair da plataforma nem ir ao GitHub manualmente.
    refresh().then(check);
    setInterval(check, 30 * 60 * 1000);
    window.addEventListener("focus", function () {
      if (Date.now() - lastCheckAt > 5 * 60 * 1000) check();
    });
    document.addEventListener("myra-language", render);
    window.addEventListener("storage", function (e) {
      if (e.key === "myra-lang") render();
    });
  });
  window.MyraUpdateFooter = { refresh: refresh, check: check, render: render, toggleAuto: toggleAuto };
})();
