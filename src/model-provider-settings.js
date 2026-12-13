/* Configuração segura de providers LLM da MYRA Desktop. */
(() => {
  const API = "http://127.0.0.1:8000";
  const $ = id => document.getElementById(id);
  const fields = ["llm-provider-setting", "llm-base-url-setting",
    "llm-model-setting", "llm-api-key-setting"];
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
  function updateFields() {
    const provider = $("llm-provider-setting")?.value || "ollama";
    const remote = provider !== "ollama";
    ["llm-base-url-setting", "llm-model-setting", "llm-api-key-setting"]
      .forEach(id => { if ($(id)) $(id).disabled = !remote; });
    if (provider === "deepseek") {
      if (!$("llm-base-url-setting").value) $("llm-base-url-setting").value = "https://api.deepseek.com/v1";
      if (!$("llm-model-setting").value) $("llm-model-setting").value = "deepseek-chat";
    } else if (provider === "openai") {
      if (!$("llm-base-url-setting").value) $("llm-base-url-setting").value = "https://api.openai.com/v1";
      if (!$("llm-model-setting").value) $("llm-model-setting").value = "gpt-4o-mini";
    }
  }
  async function refresh() {
    try {
      const data = await api("/model-provider", {cache: "no-store"});
      $("llm-provider-setting").value = data.provider || "ollama";
      $("llm-base-url-setting").value = data.base_url || "";
      $("llm-model-setting").value = data.model || "";
      $("llm-api-key-setting").value = "";
      $("llm-api-key-setting").placeholder = data.has_api_key
        ? "Chave guardada — deixe vazio para manter"
        : "Cole uma chave para guardar";
      updateFields();
      status(data.has_api_key ? "Provider carregado. Chave protegida no cofre local."
        : "Provider carregado. Nenhuma chave guardada.");
    } catch (error) {
      status("Não foi possível carregar: " + error.message, true);
    }
  }
  async function save() {
    const button = $("llm-provider-save");
    button.disabled = true;
    status("Salvando configuração...");
    try {
      const payload = {
        provider: $("llm-provider-setting").value,
        base_url: $("llm-base-url-setting").value.trim(),
        model: $("llm-model-setting").value.trim()
      };
      const key = $("llm-api-key-setting").value;
      if (key) payload.api_key = key;
      const data = await api("/model-provider", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify(payload)
      });
      $("llm-api-key-setting").value = "";
      $("llm-api-key-setting").placeholder = data.has_api_key
        ? "Chave guardada — deixe vazio para manter"
        : "Cole uma chave para guardar";
      status("Configuração salva. " + (data.has_api_key
        ? "Chave protegida no cofre local." : "Sem chave API."));
    } catch (error) {
      status("Falha ao salvar: " + error.message, true);
    } finally {
      button.disabled = false;
    }
  }
  async function test() {
    const button = $("llm-provider-test");
    button.disabled = true;
    status("Testando conexão. Um pedido curto será enviado ao provider selecionado...");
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
      const payload = {
        provider: $("llm-provider-setting").value,
        base_url: $("llm-base-url-setting").value.trim(),
        model: $("llm-model-setting").value.trim(),
        clear_api_key: true
      };
      const data = await api("/model-provider", {
        method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify(payload)
      });
      $("llm-api-key-setting").value = "";
      $("llm-api-key-setting").placeholder = "Cole uma chave para guardar";
      status(data.has_api_key ? "A chave definida pelo ambiente continua ativa."
        : "Chave removida do cofre local.");
    } catch (error) {
      status("Não foi possível remover a chave: " + error.message, true);
    } finally {
      button.disabled = false;
    }
  }
  $("llm-provider-setting")?.addEventListener("change", updateFields);
  $("llm-provider-save")?.addEventListener("click", save);
  $("llm-provider-test")?.addEventListener("click", test);
  $("llm-provider-clear-key")?.addEventListener("click", clearKey);
  document.querySelectorAll('[data-settings-tab="models"], [data-view="settings"]')
    .forEach(node => node.addEventListener("click", refresh));
  refresh();
})();