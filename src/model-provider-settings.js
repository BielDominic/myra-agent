/* Configuração segura de providers LLM da MYRA Desktop. */
(() => {
  const API = "http://127.0.0.1:8000";
  const $ = id => document.getElementById(id);
  // Defaults por provider: trocar de provider repõe endpoint/modelo
  // destes valores (nunca mantém o endpoint do provider anterior).
  const DEFAULTS = {
    ollama: {base_url: "", model: ""},
    deepseek: {base_url: "https://api.deepseek.com/v1", model: "deepseek-chat"},
    openai: {base_url: "https://api.openai.com/v1", model: "gpt-4o-mini"},
    "openai-compatible": {base_url: "", model: ""}
  };
  // Fotografia da configuração guardada: o teste testa isto, não o
  // formulário; se o formulário divergir, pedimos para guardar antes.
  let saved = null;
  const api = async (path, options = {}) => {
    const url = API + path;
    const request = window.myraAuthFetch
      ? window.myraAuthFetch(url, options) : fetch(url, options);
    const response = await request;
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.detail || data.result || ("HTTP " + response.status));
    return data;
  };
  const status = (message, error = false) => {
    const node = $("llm-provider-status");
    if (!node) return;
    node.textContent = message;
    node.dataset.state = error ? "error" : "ok";
  };
  const formValues = () => ({
    provider: $("llm-provider-setting")?.value || "ollama",
    base_url: $("llm-base-url-setting")?.value.trim() || "",
    model: $("llm-model-setting")?.value.trim() || ""
  });
  function updateFields() {
    const provider = $("llm-provider-setting")?.value || "ollama";
    const remote = provider !== "ollama";
    ["llm-base-url-setting", "llm-model-setting", "llm-api-key-setting"]
      .forEach(id => { if ($(id)) $(id).disabled = !remote; });
  }
  function onProviderChange() {
    const provider = $("llm-provider-setting")?.value || "ollama";
    const defaults = DEFAULTS[provider] || {base_url: "", model: ""};
    $("llm-base-url-setting").value = defaults.base_url;
    $("llm-model-setting").value = defaults.model;
    // A chave guardada pertence ao provider/host anterior e nunca é
    // reutilizada noutro: limpar o campo e dizer isso claramente.
    $("llm-api-key-setting").value = "";
    $("llm-api-key-setting").placeholder = provider === "ollama"
      ? "Sem chave (provider local)"
      : "Cole a chave deste provider (a anterior não é reutilizada)";
    updateFields();
    status(provider === "ollama"
      ? "Ollama local selecionado (grátis, sem chave, nada sai do PC). "
        + "É o padrão da Myra. Guarde para aplicar."
      : "Provider remoto é opcional e pode ter custo cobrado por esse "
        + "serviço à sua chave — a Myra nunca o ativa sozinha. Endpoint/"
        + "modelo repostos para os padrões e a chave anterior não será "
        + "reutilizada. Cole a chave deste provider e guarde. Com "
        + "provider remoto ativo, mensagens do chat e prompts do "
        + "planner são enviados a esse serviço.");
  }
  async function refresh() {
    try {
      const data = await api("/model-provider", {cache: "no-store"});
      $("llm-provider-setting").value = data.provider || "ollama";
      $("llm-base-url-setting").value = data.base_url || "";
      $("llm-model-setting").value = data.model || "";
      $("llm-api-key-setting").value = "";
      $("llm-api-key-setting").placeholder = data.has_api_key
        ? "Chave guardada para este provider/host — deixe vazio para manter"
        : "Cole uma chave para guardar";
      saved = formValues();
      updateFields();
      if (data.local_only && data.provider !== "ollama") {
        status("Modo só-local ativo: o provider remoto guardado está "
          + "ignorado e tudo corre no Ollama local.");
      } else if (data.source === "env") {
        status("Variáveis MYRA_LLM_* do ambiente têm precedência sobre "
          + "esta configuração guardada.");
      } else {
        status(data.has_api_key ? "Provider carregado. Chave protegida no cofre local."
          : "Provider carregado. Nenhuma chave utilizável guardada para este provider/host.");
      }
    } catch (error) {
      status("Não foi possível carregar: " + error.message, true);
    }
  }
  async function save() {
    const button = $("llm-provider-save");
    button.disabled = true;
    status("Salvando configuração...");
    try {
      const payload = formValues();
      const key = $("llm-api-key-setting").value;
      if (key) payload.api_key = key;
      const data = await api("/model-provider", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify(payload)
      });
      $("llm-base-url-setting").value = data.base_url || payload.base_url;
      $("llm-model-setting").value = data.model || payload.model;
      $("llm-api-key-setting").value = "";
      $("llm-api-key-setting").placeholder = data.has_api_key
        ? "Chave guardada para este provider/host — deixe vazio para manter"
        : "Cole uma chave para guardar";
      saved = formValues();
      status("Configuração salva. " + (data.has_api_key
        ? "Chave protegida no cofre local, associada a este provider/host."
        : "Sem chave API utilizável para este provider/host."));
    } catch (error) {
      status("Falha ao salvar: " + error.message, true);
    } finally {
      button.disabled = false;
    }
  }
  async function test() {
    const form = formValues();
    const dirty = !saved || form.provider !== saved.provider
      || form.base_url !== saved.base_url || form.model !== saved.model
      || $("llm-api-key-setting").value;
    if (dirty) {
      status("O teste usa a configuração guardada, não o formulário. "
        + "Guarde primeiro e depois teste.", true);
      return;
    }
    const button = $("llm-provider-test");
    button.disabled = true;
    status(saved.provider === "ollama"
      ? "Testando a ligação ao Ollama local (configuração guardada)..."
      : "Testando a configuração guardada. Um pedido curto será enviado ao provider guardado...");
    try {
      const data = await api("/model-provider/test", {
        method: "POST", headers: {"Content-Type": "application/json"}, body: "{}"
      });
      status(data.message + (data.preview ? " Resposta: " + data.preview : ""));
    } catch (error) {
      status("Teste falhou: " + error.message, true);
    } finally {
      button.disabled = false;
    }
  }
  async function clearKey() {
    if (!window.myraConfirm || !await window.myraConfirm("Remover a chave API do cofre local?")) return;
    const button = $("llm-provider-clear-key");
    button.disabled = true;
    try {
      const payload = {...formValues(), clear_api_key: true};
      const data = await api("/model-provider", {
        method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify(payload)
      });
      $("llm-api-key-setting").value = "";
      $("llm-api-key-setting").placeholder = "Cole uma chave para guardar";
      saved = formValues();
      status(data.has_api_key ? "A chave definida pelo ambiente continua ativa."
        : "Chave removida do cofre local.");
    } catch (error) {
      status("Não foi possível remover a chave: " + error.message, true);
    } finally {
      button.disabled = false;
    }
  }
  $("llm-provider-setting")?.addEventListener("change", onProviderChange);
  $("llm-provider-save")?.addEventListener("click", save);
  $("llm-provider-test")?.addEventListener("click", test);
  $("llm-provider-clear-key")?.addEventListener("click", clearKey);
  document.querySelectorAll('[data-settings-tab="models"], [data-view="settings"]')
    .forEach(node => node.addEventListener("click", refresh));
  refresh();
})();
