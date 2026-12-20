/* Termos completos consultaveis sempre: Configuracoes > Termos/
   Privacidade. Mesma fonte do aceite (GET /terms), idioma escolhido,
   versao/data/aceite/consentimentos, titularidade, copiar/exportar. */
(function () {
  "use strict";
  var host = document.querySelector('[data-settings-panel="terms"]');
  if (!host) return;
  var API = "http://127.0.0.1:8000";
  var data = null;
  function lang() {
    try { return localStorage.getItem("myra-lang") || "pt-BR"; }
    catch (_) { return "pt-BR"; }
  }
  function L(pt, en) { return lang() === "en" ? en : pt; }
  function esc(t) { var d = document.createElement("div");
    d.textContent = t == null ? "" : String(t); return d.innerHTML; }
  function textoCompleto() {
    if (!data) return "";
    var linhas = [data.titulo, "Versão/Version: " + data.version,
      "App: " + (data.app_version || ""), "", data.ownership || "", ""];
    (data.secoes || []).forEach(function (s) {
      linhas.push(s.titulo, s.texto, ""); });
    linhas.push(L("Consentimentos", "Consents"));
    (data.consents || []).forEach(function (c) {
      var dado = data.recorded_consents && data.recorded_consents[c.id];
      linhas.push("- [" + (dado ? "x" : " ") + "] " + c.label); });
    return linhas.join("\n");
  }
  function render() {
    var st = host.querySelector("#terms-settings-status");
    if (!data) { st.textContent = L("Backend offline: termos indisponíveis agora.",
      "Backend offline: terms unavailable right now."); return; }
    var quando = data.accepted_at
      ? new Date(data.accepted_at * 1000).toLocaleString(lang()) : "—";
    st.textContent = data.needs_acceptance
      ? L("Novo aceite pendente.", "New acceptance pending.")
      : L("Aceite registrado neste computador.", "Acceptance recorded on this computer.");
    host.querySelector("#terms-settings-meta").innerHTML =
      "<p><b>" + esc(data.titulo) + "</b> · " +
      L("versão dos termos", "terms version") + " " + esc(data.version) +
      " · app " + esc(data.app_version || "") + "<br>" +
      L("Aceito em", "Accepted on") + ": " + esc(quando) + " · " +
      L("idioma do aceite", "acceptance language") + ": " +
      esc(data.accepted_language || "—") + "</p>";
    host.querySelector("#terms-ownership").textContent = data.ownership || "";
    host.querySelector("#terms-sections").innerHTML =
      (data.secoes || []).map(function (s) {
        return "<article><h3>" + esc(s.titulo) + "</h3><p>" +
          esc(s.texto) + "</p></article>"; }).join("");
    host.querySelector("#terms-consents").innerHTML =
      (data.consents || []).map(function (c) {
        var dado = data.recorded_consents && data.recorded_consents[c.id];
        return "<li>" + (dado ? "✓" : "—") + " " + esc(c.label) +
          " <small>(" + (c.required ? L("obrigatório", "required")
                                     : L("opcional", "optional")) + ")</small></li>";
      }).join("");
  }
  function carregar() {
    var req = window.myraAuthFetch
      ? window.myraAuthFetch(API + "/terms?lang=" + encodeURIComponent(lang()))
      : fetch(API + "/terms?lang=" + encodeURIComponent(lang()));
    req.then(function (r) { return r.json(); })
       .then(function (d) { data = d; render(); })
       .catch(function () { data = null; render(); });
  }
  host.querySelector("#terms-copy").addEventListener("click", function () {
    var t = textoCompleto(); if (!t) return;
    (navigator.clipboard ? navigator.clipboard.writeText(t)
                         : Promise.reject()).then(function () {
      host.querySelector("#terms-settings-status").textContent =
        L("Termos copiados.", "Terms copied.");
    }).catch(function () {
      host.querySelector("#terms-settings-status").textContent =
        L("Não consegui copiar; use Exportar.", "Copy failed; use Export.");
    });
  });
  host.querySelector("#terms-export").addEventListener("click", function () {
    var t = textoCompleto(); if (!t) return;
    var a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([t], { type: "text/plain" }));
    a.download = "myra-termos-" + (data.version || "") + ".txt";
    a.click(); setTimeout(function () { URL.revokeObjectURL(a.href); }, 2000);
  });
  document.querySelector('[data-settings-tab="terms"]')
    ?.addEventListener("click", carregar);
  document.addEventListener("myra-language", carregar);
  carregar();
})();
