/* Mídias e Documentos: tudo o que a Myra gera (documentos, planilhas,
   apresentações, imagens, áudio e vídeo) numa aba — acessar, baixar
   e excluir. Backend confinado ao workspace (/media-library). */
(function () {
  "use strict";
  var API = "http://127.0.0.1:8000";
  function authFetch(path, opts) {
    return window.myraAuthFetch ? window.myraAuthFetch(API + path, opts)
                                 : fetch(API + path, opts);
  }
  function api(path, payload) {
    var opts = payload === undefined ? {} : { method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload) };
    return authFetch(path, opts).then(function (r) { return r.json(); });
  }
  var nav = document.querySelector(".nav-unified");
  var main = document.querySelector("main") || document.body;
  if (!nav || document.getElementById("view-midias")) return;
  var btn = document.createElement("button");
  btn.className = "nav-item"; btn.dataset.view = "midias";
  btn.title = "Mídias e Documentos";
  btn.setAttribute("aria-label", "Mídias e Documentos");
  btn.innerHTML = "<span class='nav-icon'><svg viewBox='0 0 24 24'>" +
    "<rect x='3' y='5' width='18' height='14' rx='2'/>" +
    "<circle cx='8.5' cy='10' r='1.6'/><path d='m5 17 5-5 3 3 3-3 3 3'/></svg></span> Mídias e Documentos";
  var settingsBtn = nav.querySelector("[data-view='settings']");
  nav.insertBefore(btn, settingsBtn || null);

  var view = document.createElement("section");
  view.className = "view page-view"; view.id = "view-midias";
  view.innerHTML =
    "<div class='page-heading'><div><div class='eyebrow'><span></span> BIBLIOTECA LOCAL</div>" +
    "<h1>Mídias e Documentos</h1><p>Tudo o que a Myra gera fica aqui: " +
    "documentos, planilhas, apresentações, imagens, áudio e vídeo. " +
    "Acesse, baixe ou exclua.</p></div><span class='page-tag'>MÍDIAS</span></div>" +
    "<article class='surface'><div class='github-workspace-actions' role='group' aria-label='Filtrar'>" +
    ["todos", "documento", "planilha", "apresentacao", "imagem", "audio", "video"].map(
      function (t) {
        return "<button class='soft-button' data-ml-filtro='" + t + "' type='button'>" +
          t[0].toUpperCase() + t.slice(1) + "</button>";
      }).join("") +
    "<button class='primary-button' id='ml-atualizar' type='button'>Atualizar</button></div>" +
    "<p class='muted-note' id='ml-status' role='status'></p>" +
    "<div id='ml-lista'></div></article>";
  main.insertBefore(view, main.querySelector(".statusbar")); // antes do rodapé: nunca sobreposto

  var itens = [], filtro = "todos";
  function esc(s) {
    return String(s || "").replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function tamanho(b) {
    if (b < 1024) return b + " B";
    if (b < 1048576) return (b / 1024).toFixed(1) + " KB";
    return (b / 1048576).toFixed(1) + " MB";
  }
  function render() {
    var lista = view.querySelector("#ml-lista");
    var visiveis = itens.filter(function (i) {
      return filtro === "todos" || i.tipo === filtro; });
    if (!visiveis.length) {
      lista.innerHTML = "<p class='muted-note'>Nada aqui ainda. Peça à Myra " +
        "um documento, planilha, apresentação ou mídia e ela aparece nesta aba.</p>";
      return;
    }
    lista.innerHTML = visiveis.map(function (i) {
      return "<div class='setting-row'><div><b>" + esc(i.nome) + "</b><small>" +
        esc(i.tipo) + " · " + tamanho(i.bytes) + " · " +
        esc(String(i.modificado_em || "").slice(0, 16).replace("T", " ")) +
        " · " + esc(i.caminho) + "</small></div>" +
        "<span class='github-workspace-actions'>" +
        "<button class='soft-button' data-ml-baixar='" + esc(i.caminho) +
        "' type='button'>Baixar</button>" +
        "<button class='soft-button danger-button' data-ml-excluir='" +
        esc(i.caminho) + "' type='button'>Excluir</button></span></div>";
    }).join("");
  }
  function load() {
    var st = view.querySelector("#ml-status");
    st.textContent = "A carregar…";
    api("/media-library").then(function (r) {
      itens = r.itens || [];
      st.textContent = itens.length + " item(ns) gerado(s) pela Myra.";
      render();
    }).catch(function () { st.textContent = "Backend offline."; });
  }
  btn.addEventListener("click", function () {
    document.querySelectorAll(".view").forEach(function (v) {
      v.classList.toggle("active", v.id === "view-midias"); });
    document.querySelectorAll(".nav-item").forEach(function (b) {
      b.classList.toggle("active", b.dataset.view === "midias"); });
    var ctx = document.getElementById("top-context");
    if (ctx) ctx.textContent = "Mídias e Documentos";
    load();
  });
  view.querySelector("#ml-atualizar").onclick = load;
  view.addEventListener("click", function (e) {
    var f = e.target.closest("[data-ml-filtro]");
    if (f) { filtro = f.dataset.mlFiltro; render(); return; }
    var baixar = e.target.closest("[data-ml-baixar]");
    if (baixar) {
      authFetch("/media-library/download?caminho=" +
                encodeURIComponent(baixar.dataset.mlBaixar))
        .then(function (r) { if (!r.ok) throw new Error(r.status); return r.blob(); })
        .then(function (blob) {
          var a = document.createElement("a");
          a.href = URL.createObjectURL(blob);
          a.download = baixar.dataset.mlBaixar.split("/").pop();
          a.click(); setTimeout(function () { URL.revokeObjectURL(a.href); }, 4000);
        })
        .catch(function () {
          view.querySelector("#ml-status").textContent = "Não consegui baixar.";
        });
      return;
    }
    var excluir = e.target.closest("[data-ml-excluir]");
    if (excluir) {
      var caminho = excluir.dataset.mlExcluir;
      var confirmar = window.myraConfirm
        ? window.myraConfirm("Excluir “" + caminho.split("/").pop() +
            "” definitivamente deste computador?",
            { titulo: "Excluir arquivo", confirmar: "Excluir" })
        : Promise.resolve(false);
      confirmar.then(function (ok) {
        if (!ok) return;
        api("/media-library/delete", { caminho: caminho }).then(load);
      });
    }
  });
})();
