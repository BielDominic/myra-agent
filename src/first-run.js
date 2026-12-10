// Primeira execução, boas-vindas, atualização e dados do usuário.
// Liga as seções novas do widget às rotas reais do backend; estados
// carregando/vazio/erro/sucesso e confirmações como nos painéis.
(function () {
  "use strict";
  function $(id) { return document.getElementById(id); }
  function lang() { return window.MyraI18n ? window.MyraI18n.current() : "pt-BR"; }
  function L(pt, en) { return lang() === "en" ? en : pt; }
  function setStatus(id, kind, text) {
    var el = $(id); if (!el) return;
    el.dataset.kind = kind || ""; el.textContent = text || "";
  }
  async function api(path, options) {
    if (!window.myraAuthFetch) throw new Error(L("autenticação local indisponível no widget", "local authentication unavailable in the widget"));
    var response;
    try { response = await window.myraAuthFetch("http://127.0.0.1:8000" + path, options || {}); }
    catch (_) { throw new Error(L("backend da Myra não respondeu — verifique se ele está ligado", "Myra's backend did not respond — check that it is running")); }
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

  async function loadOnboarding() {
    try {
      var data = await api("/onboarding/status");
      if (data.introduction) $("onboarding-intro").textContent = data.introduction;
      var settings = data.settings || {};
      if (settings.user_name) $("onboarding-name").value = settings.user_name;
      if (settings.city) $("onboarding-city").value = settings.city;
      if (settings.chat_model) $("onboarding-model").value = settings.chat_model;
      setStatus("status-onboarding", data.completed ? "success" : "",
        data.completed
          ? L("Configuração concluída. Dados em: ", "Setup complete. Data in: ") + data.data_dir
          : L("Primeira execução: escolha o idioma acima, o modelo local e as permissões — ou pule e use só local. Dados ficam em: ",
              "First run: choose the language above, the local model and permissions — or skip and use local only. Data stays in: ") + data.data_dir);
      // Widget abre sempre compacto (mascote+engrenagem): onboarding
      // fica na engrenagem/plataforma, nunca abre configuracoes sozinho.
      if (!data.completed) sessionStorage.setItem("myra-onboarding-shown", "1");
      var connectors = await api("/connectors/status");
      var box = $("onboarding-connectors"); box.textContent = "";
      Object.keys(connectors.connectors || {}).forEach(function (name) {
        var info = connectors.connectors[name] || {};
        var row = document.createElement("div"); row.className = "local-item";
        var setup = lang() === "en" ? info.setup_en : info.setup_pt;
        row.textContent = name + ": " + (info.conectado
          ? L("conectado", "connected")
          : L("desconectado", "disconnected") + (setup ? " — " + setup : (info.motivo ? " — " + info.motivo : "")));
        box.appendChild(row);
      });
    } catch (error) {
      setStatus("status-onboarding", "error", L("Erro: ", "Error: ") + error.message);
    }
  }

  async function finishOnboarding(skip) {
    var btn = $(skip ? "btn-onboarding-skip" : "btn-onboarding-finish");
    btn.disabled = true;
    setStatus("status-onboarding", "loading", L("Salvando…", "Saving…"));
    try {
      var name = $("onboarding-name").value.trim();
      var data = await post("/onboarding/complete", {
        skip: !!skip, local_only: !!skip, language: lang(),
        user_name: name, city: $("onboarding-city").value.trim(),
        chat_model: $("onboarding-model").value.trim(),
        permissions: { pc: $("onboarding-perm-pc").checked,
                       screen_context: $("onboarding-perm-screen").checked },
        connectors: []
      });
      try { if (name) localStorage.setItem("myra-user-name", name); } catch (_) {}
      setStatus("status-onboarding", "success",
        (skip ? L("Tudo bem: usando só local, sem conta. ", "No problem: local only, no account. ")
              : L("Configuração salva. ", "Setup saved. ")) +
        L("Dados em: ", "Data in: ") + data.data_dir);
    } catch (error) {
      setStatus("status-onboarding", "error", L("Erro: ", "Error: ") + error.message);
    } finally { btn.disabled = false; }
  }

  async function loadWelcome() {
    setStatus("status-welcome", "loading", L("Carregando boas-vindas…", "Loading welcome guide…"));
    try {
      var data = await api("/welcome?lang=" + encodeURIComponent(lang()));
      var box = $("result-welcome");
      box.hidden = false; box.textContent = data.markdown || "";
      box.style.whiteSpace = "pre-wrap";
      setStatus("status-welcome", "success",
        L("Boas-vindas da Myra ", "Welcome to Myra ") + (data.version || ""));
    } catch (error) {
      setStatus("status-welcome", "error", L("Erro: ", "Error: ") + error.message);
    }
  }

  var lastUpdate = null;
  function renderUpdate(data) {
    lastUpdate = data;
    $("update-version").textContent = L("Versão atual: ", "Current version: ") + (data.current_version || "?");
    $("update-message").textContent = data.message || "";
    var box = $("result-update");
    if (data.notes) { box.hidden = false; box.textContent = data.notes; box.style.whiteSpace = "pre-wrap"; }
    else box.hidden = true;
    $("btn-update-apply").hidden = !data.update_available;
    setStatus("status-update",
      data.state === "error" || data.state === "unavailable" || data.state === "no_release" ? "error"
        : data.update_available ? "" : "success",
      (data.progress != null ? data.progress + "% — " : "") + (data.message || data.state || ""));
  }
  async function checkUpdate() {
    var btn = $("btn-update-check"); btn.disabled = true;
    setStatus("status-update", "loading", L("Procurando atualização no GitHub…", "Checking GitHub for updates…"));
    try { renderUpdate(await post("/update/check")); }
    catch (error) { setStatus("status-update", "error", L("Erro: ", "Error: ") + error.message); }
    finally { btn.disabled = false; }
  }
  async function applyUpdate() {
    if (!await myraConfirm(L("Baixar e aplicar a atualização agora? Seus dados, configurações e chaves são preservados; se falhar, a Myra faz rollback.",
                          "Download and apply the update now? Your data, settings and keys are preserved; if it fails, Myra rolls back."))) return;
    var btn = $("btn-update-apply"); btn.disabled = true;
    setStatus("status-update", "loading", L("Aplicando atualização…", "Applying update…"));
    var poll = setInterval(async function () {
      try { renderUpdate(await api("/update/status")); } catch (_) {}
    }, 1500);
    try { renderUpdate(await post("/update/apply", { confirm: true })); }
    catch (error) { setStatus("status-update", "error", L("Erro: ", "Error: ") + error.message); }
    finally { clearInterval(poll); btn.disabled = false; }
  }

  async function exportData() {
    setStatus("status-data", "loading", L("Exportando…", "Exporting…"));
    try {
      var data = await post("/user_data/export");
      var box = $("data-export-text");
      box.hidden = false; box.value = JSON.stringify(data, null, 2);
      setStatus("status-data", "success", L("Dados exportados (sem segredos). Copie o JSON abaixo.",
                                            "Data exported (no secrets). Copy the JSON below."));
    } catch (error) { setStatus("status-data", "error", L("Erro: ", "Error: ") + error.message); }
  }
  async function resetData() {
    if (!await myraConfirm(L("Apagar sua memória, histórico e configurações locais? O código e as chaves do ambiente não são apagados. Isso não pode ser desfeito.",
                          "Erase your local memory, history and settings? Code and environment keys are not erased. This cannot be undone."))) return;
    setStatus("status-data", "loading", L("Apagando…", "Erasing…"));
    try {
      var data = await post("/user_data/reset", { confirm: true });
      try { localStorage.removeItem("myra-user-name"); } catch (_) {}
      setStatus("status-data", "success",
        L("Dados apagados: ", "Data erased: ") + ((data.removed || []).join(", ") || L("nada para apagar", "nothing to erase")));
    } catch (error) { setStatus("status-data", "error", L("Erro: ", "Error: ") + error.message); }
  }

  var welcomeData = null;
  async function loadWelcomePopup() {
    try {
      var data = await api("/welcome/popup?lang=" + encodeURIComponent(lang()));
      if (!data.mostrar) return;
      welcomeData = data;
      $("welcome-popup-title").textContent = data.titulo;
      $("welcome-popup-sub").textContent = data.primeira_vez
        ? L("Primeira vez por aqui: veja o que a Myra sabe fazer e aceite os termos para continuar.",
            "First time here: see what Myra can do and accept the terms to continue.")
        : L("A Myra foi atualizada. Novidades desta versão e, se os termos mudaram, novo aceite.",
            "Myra was updated. What's new in this version and, if the terms changed, new acceptance.");
      var nov = $("welcome-novidades"); nov.textContent = "";
      (data.novidades || []).forEach(function (nome) {
        var item = document.createElement("div"); item.textContent = "• " + nome;
        nov.appendChild(item);
      });
      $("welcome-terms-summary").textContent =
        data.termos.titulo + " (v" + data.terms_version + ")";
      var box = $("welcome-terms-text"); box.textContent = "";
      var own = document.createElement("pre");
      own.className = "welcome-terms-ownership";
      own.textContent = data.termos.ownership || "";
      box.appendChild(own);
      (data.termos.secoes || []).forEach(function (secao) {
        var h = document.createElement("h3"); h.textContent = secao.titulo;
        var p = document.createElement("p"); p.textContent = secao.texto;
        box.append(h, p);
      });
      var check = $("welcome-accept-check");
      check.checked = !data.needs_acceptance;
      check.disabled = !data.needs_acceptance;
      $("welcome-accept-label").textContent = data.needs_acceptance
        ? L("Li e aceito os termos desta versão.", "I have read and accept this version of the terms.")
        : L("Termos desta versão já aceitos.", "This version of the terms is already accepted.");
      $("btn-welcome-accept").disabled = data.needs_acceptance;
      $("btn-welcome-accept").textContent = L("Aceitar e continuar", "Accept and continue");
      $("btn-welcome-close").textContent = L("Fechar", "Close");
      $("welcome-popup").hidden = false;
      // Pop-up sobre o widget expandido (idle), NUNCA em
      // configuracoes; ao fechar volta ao compacto com mascote.
      if (window.myraSetCompact) window.myraSetCompact(false);
      if (window.myraVoltarIdle) window.myraVoltarIdle();
    } catch (_) { /* backend offline: não inventa consentimento */ }
  }
  function bindWelcomePopup() {
    $("welcome-accept-check")?.addEventListener("change", function (e) {
      $("btn-welcome-accept").disabled = !e.target.checked;
    });
    $("btn-welcome-accept")?.addEventListener("click", async function () {
      try {
        if (welcomeData && welcomeData.needs_acceptance) {
          setStatus("welcome-popup-status", "error", L("Aceite os termos com os consentimentos na plataforma grande.", "Accept the terms with the consents in the main platform.")); return;
        } else {
          await post("/welcome/popup/seen", {});
        }
        $("welcome-popup").hidden = true;
        if (window.myraVoltarCompacto) window.myraVoltarCompacto();
      } catch (error) {
        setStatus("welcome-popup-status", "error", error.message);
      }
    });
    $("btn-welcome-close")?.addEventListener("click", async function () {
      // Fechar não repete até a próxima atualização — exceto se os
      // termos ainda precisam de aceite (aí volta na próxima abertura).
      if (welcomeData && !welcomeData.needs_acceptance) {
        try { await post("/welcome/popup/seen", {}); } catch (_) {}
      }
      $("welcome-popup").hidden = true;
      if (window.myraVoltarCompacto) window.myraVoltarCompacto();
    });
  }

  document.addEventListener("DOMContentLoaded", function () {
    bindWelcomePopup();
    loadWelcomePopup();
    if (!$("btn-onboarding-finish")) return;
    $("btn-onboarding-finish").addEventListener("click", function () { finishOnboarding(false); });
    $("btn-onboarding-skip").addEventListener("click", function () { finishOnboarding(true); });
    $("btn-welcome").addEventListener("click", loadWelcome);
    $("btn-update-check").addEventListener("click", checkUpdate);
    $("btn-update-apply").addEventListener("click", applyUpdate);
    $("btn-data-export").addEventListener("click", exportData);
    $("btn-data-reset").addEventListener("click", resetData);
    document.addEventListener("myra-language", function () { loadOnboarding(); });
    loadOnboarding();
    api("/update/status").then(renderUpdate).catch(function () {});
  });
})();
