/* Extras de vida diária + aprendizagem de comportamento.
   Mesmo painel no widget e na plataforma; estado real do backend
   (/daily-life/*). Aprendizagem: consentimento visível, corrigir e
   esquecer por item. Hold-to-talk: segurar fala, soltar envia. */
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
  // Vida diaria/mascote: SOMENTE configuracoes do widget.
  var host = document.querySelector(".settings-content[data-settings-scope='widget']") ||
             document.getElementById("widget-extras");
  if (!host) return;
  var box = document.createElement("section");
  box.id = "extras-vida"; box.className = "set-section ev-panel"; box.dataset.scope = "widget";
  box.innerHTML =
    "<div class='set-title'>Vida diária e aprendizagem</div><p class='ev-help'>Comportamento do mascote e do widget, num só lugar.</p>" +
    "<div class='ev-grid'>" +
    "<button type='button' id='ev-hold'>Segurar o mascote para falar</button>" +
    "<button type='button' id='ev-retorno'>Retorno de ausência</button>" +
    "<button type='button' id='ev-reuniao'>Modo reunião</button>" +
    "<button type='button' id='ev-clipboard'>Clipboard inteligente</button>" +
    "<button type='button' id='ev-dormir'>Dormir / resumo do dia</button>" +
    "<button type='button' id='ev-contexto'>Reagir ao contexto</button>" +
    "</div>" +
    "<label>Personalidade <select id='ev-personalidade'>" +
    ["equilibrada","direta","calorosa","engracada","formal","coach"]
      .map(function (p) { return "<option>" + p + "</option>"; }).join("") +
    "</select></label>" +
    "<p id='ev-status' role='status'></p>" +
    "<div id='ev-aprendizagem'>" +
    "<h4>Aprendizagem do meu comportamento</h4>" +
    "<p id='ev-consentimento'>Consentimento: verificando…</p>" +
    "<button type='button' id='ev-consent-toggle'>Ligar aprendizagem</button>" +
    "<ul id='ev-comportamentos'></ul></div>";
  host.appendChild(box);
  var status = box.querySelector("#ev-status");
  function show(text) { status.textContent = text; }

  function refresh() {
    return api("/daily-life/status").then(function (d) {
      if (d.status !== "ok") { show("Backend offline."); return; }
      box.querySelector("#ev-personalidade").value = d.personalidade;
      box.querySelector("#ev-reuniao").textContent =
        d.reuniao.ativo ? "Reunião ligada (toque para desligar)"
                        : "Modo reunião";
      box.querySelector("#ev-clipboard").textContent =
        d.clipboard_ativo ? "Clipboard ligado (" + d.clipboard_total + ")"
                          : "Clipboard inteligente";
      var ligado = !!(d.aprendizagem && d.aprendizagem.consentimento);
      box.querySelector("#ev-consentimento").textContent =
        "Consentimento: " + (ligado
          ? "LIGADO — a Myra pode aprender padrões do seu dia. " +
            "Corrija ou esqueça qualquer item abaixo."
          : "DESLIGADO — nada do seu comportamento é aprendido.");
      box.querySelector("#ev-consent-toggle").textContent =
        ligado ? "Desligar aprendizagem" : "Ligar aprendizagem";
      box.dataset.consentimento = ligado ? "on" : "off";
      var ul = box.querySelector("#ev-comportamentos");
      ul.textContent = "";
      (d.aprendizagem.comportamentos || []).forEach(function (item) {
        var li = document.createElement("li");
        var span = document.createElement("span");
        span.textContent = (item.titulo || "") + ": " +
                           (item.conteudo || item.resumo || "");
        var corrigir = document.createElement("button");
        corrigir.type = "button"; corrigir.textContent = "Corrigir";
        corrigir.addEventListener("click", async function () {
          var novo = await window.myraPrompt("Corrigir para:", item.conteudo || "");
          if (!novo) return;
          api("/daily-life/corrigir", { memory_id: item.memory_id || item.id,
            titulo: item.titulo, conteudo: novo }).then(refresh);
        });
        var esquecer = document.createElement("button");
        esquecer.type = "button"; esquecer.textContent = "Esquecer";
        esquecer.addEventListener("click", function () {
          api("/daily-life/esquecer",
              { memory_id: item.memory_id || item.id }).then(refresh);
        });
        li.append(span, corrigir, esquecer);
        ul.appendChild(li);
      });
    }).catch(function () { show("Backend offline."); });
  }

  // Hold-to-talk: segurar ouve, soltar envia para o campo de mensagem.
  var recognition = null, transcript = "";
  var hold = box.querySelector("#ev-hold");
  hold.addEventListener("pointerdown", function () {
    var SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SR) { show("Reconhecimento de voz indisponível aqui; " +
                    "use o botão de chamada Hey Myra."); return; }
    transcript = "";
    recognition = new SR();
    recognition.lang = "pt-BR"; recognition.interimResults = true;
    recognition.onresult = function (e) {
      transcript = Array.from(e.results)
        .map(function (r) { return r[0].transcript; }).join(" ");
      show("Ouvindo: " + transcript);
    };
    recognition.start();
    hold.textContent = "Ouvindo… solte para enviar";
  });
  ["pointerup", "pointerleave", "pointercancel"].forEach(function (ev) {
    hold.addEventListener(ev, function () {
      if (!recognition) return;
      recognition.stop(); recognition = null;
      hold.textContent = "Segurar para falar";
      var text = transcript.trim();
      if (!text) { show("Nada ouvido."); return; }
      var input = document.getElementById("message-input") ||
                  document.getElementById("quick-ask-input");
      if (input) {
        input.value = text;
        input.dispatchEvent(new Event("input", { bubbles: true }));
        var send = document.getElementById("send-button");
        if (send) send.click();
        else input.dispatchEvent(new KeyboardEvent("keydown",
          { key: "Enter", bubbles: true }));
        show("Enviado: " + text);
      } else show("Você disse: " + text);
    });
  });

  box.querySelector("#ev-retorno").addEventListener("click", function () {
    api("/daily-life/retorno", {}).then(function (d) {
      show((d.result || {}).resumo || "Sem resumo."); });
  });
  box.querySelector("#ev-reuniao").addEventListener("click", function () {
    api("/daily-life/status").then(function (d) {
      return api("/daily-life/reuniao", { ativo: !d.reuniao.ativo });
    }).then(function () { show("Modo reunião atualizado."); refresh(); });
  });
  box.querySelector("#ev-clipboard").addEventListener("click", function () {
    api("/daily-life/status").then(function (d) {
      if (!d.clipboard_ativo) {
        return api("/daily-life/clipboard", { ativo: true }).then(function () {
          show("Clipboard ligado: copie um texto e toque de novo para resumir.");
          refresh(); });
      }
      // Ligado: usa o clipboard REAL do sistema (com permissao).
      if (!navigator.clipboard || !navigator.clipboard.readText) {
        show("Leitura do clipboard indisponível aqui; copie dentro da Myra.");
        return;
      }
      return navigator.clipboard.readText().then(function (texto) {
        texto = (texto || "").trim();
        if (!texto) { show("Clipboard vazio. Copie um texto e toque de novo."); return; }
        show("Resumindo o texto copiado…");
        return api("/clipboard/transform",
                   { text: texto, action: "resumir" }).then(function (r) {
          show(r.resultado || r.result || "Não consegui resumir.");
        });
      }).catch(function () {
        show("Sem permissão para ler o clipboard. Autorize e tente de novo.");
      });
    }).catch(function () { show("Backend offline."); });
  });
  // Clipboard ligado: copia dentro da Myra entra no histórico local.
  document.addEventListener("copy", function () {
    var sel = String(window.getSelection() || "").trim();
    if (sel) api("/daily-life/clipboard", { texto: sel });
  });
  box.querySelector("#ev-dormir").addEventListener("click", function () {
    api("/daily-life/status").then(function (d) {
      return api(d.dormindo ? "/daily-life/acordar" : "/daily-life/dormir",
                 {});
    }).then(function (d) {
      show((d.result || {}).resumo || ""); refresh(); });
  });
  box.querySelector("#ev-contexto").addEventListener("click", function () {
    api("/daily-life/contexto",
        { contexto: document.title + " " + location.pathname })
      .then(function (d) { show((d.result || {}).reacao || ""); });
  });
  box.querySelector("#ev-personalidade")
    .addEventListener("change", function (e) {
      api("/daily-life/personalidade", { nome: e.target.value })
        .then(function (d) {
          show("Personalidade: " + ((d.result || {}).tom || ""));
          refresh(); });
    });
  box.querySelector("#ev-consent-toggle")
    .addEventListener("click", function () {
      api("/learning/consent",
          { ativo: box.dataset.consentimento !== "on" }).then(refresh);
    });

  // Segurar o MASCOTE para falar: 0,5s inicia a chamada Hey Myra,
  // soltar encerra e envia (mesmo fluxo do botao de telefone).
  var mascote = document.getElementById("mascot");
  if (mascote) {
    var holdTimer = null, holdAtivo = false;
    mascote.addEventListener("pointerdown", function () {
      holdTimer = setTimeout(function () {
        holdAtivo = true;
        document.getElementById("btn-remira")?.click();
        show("Ouvindo… solte o mascote para enviar.");
      }, 500);
    });
    ["pointerup", "pointerleave", "pointercancel"].forEach(function (ev) {
      mascote.addEventListener(ev, function () {
        clearTimeout(holdTimer);
        if (holdAtivo) {
          holdAtivo = false;
          document.getElementById("btn-remira")?.click();
        }
      });
    });
  }
  // Posição por tela: guarda/restaura onde o widget ficou neste monitor.
  var tela = (window.screen ? screen.width + "x" + screen.height : "principal");
  api("/daily-life/posicao", { tela: tela }).then(function (d) {
    var pos = d.result && d.result.posicao;
    if (pos && window.__TAURI__ && window.__TAURI__.core) {
      window.__TAURI__.core.invoke("set_widget_position",
        { x: pos.x, y: pos.y }).catch(function () {});
    }
  }).catch(function () {});
  window.addEventListener("beforeunload", function () {
    var payload = JSON.stringify({ tela: tela,
      x: window.screenX || 0, y: window.screenY || 0 });
    if (navigator.sendBeacon) {
      navigator.sendBeacon(API + "/daily-life/posicao",
        new Blob([payload], { type: "application/json" }));
    }
  });
  refresh();
})();
