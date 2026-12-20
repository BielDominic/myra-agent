/* Sugestões de resposta derivadas da última fala da Myra.
   Nada genérico: só aparece quando a própria mensagem traz uma
   pergunta, opções explícitas, pedido de aprovação, erro ou um
   resultado com próximo passo evidente. Junto aos chips há sempre um
   campo de comentário livre: escrever não esconde as sugestões e clicar
   num chip com texto escrito combina os dois para rever antes de enviar.
   Clique num chip sem texto envia; respostas incompletas só preenchem. */
(function () {
  "use strict";
  const clean = (s) => String(s || "").replace(/\*\*/g, "").replace(/\s+/g, " ").trim();
  const cap = (s) => s ? s[0].toUpperCase() + s.slice(1) : s;
  function langOf(text, hint) {
    if (hint) return String(hint).toLowerCase().startsWith("en") ? "en" : "pt";
    const t = " " + clean(text).toLowerCase() + " ";
    const en = (t.match(/\b(the|you|would|should|please|what|which|yes|done|error|try again)\b/g) || []).length;
    const pt = (t.match(/\b(você|voce|quer|qual|como|sim|não|nao|concluído|concluido|erro|tentar)\b/g) || []).length;
    return en > pt ? "en" : "pt";
  }
  function explicitOptions(text) {
    // Só é opção de resposta quando a Myra PERGUNTA e lista escolhas
    // curtas logo a seguir. Lista de conteúdo (explicação com bullets
    // e dois-pontos) nunca vira chip — era o erro da foto.
    const lines = String(text || "").split(/\n+/).map((l) => l.trim()).filter(Boolean);
    for (let i = 0; i < lines.length; i++) {
      const intro = lines[i];
      if (!/[?:]\s*$/.test(intro)) continue;
      if (!/(como (quer|prefere)|qual|quais|escolh|opç|opcoes|options|choose|which|prefer|quer que|posso)/i.test(intro)) continue;
      const opts = [];
      for (let j = i + 1; j < lines.length; j++) {
        const m = lines[j].match(/^(?:[-•*]|\d+[.)])\s+(.{2,48})$/);
        if (!m) break;
        const opt = clean(m[1]).replace(/[.;:]$/, "");
        if (/[:;.!?]/.test(opt) || opt.split(" ").length > 6) break;
        opts.push(opt);
      }
      if (opts.length >= 2) return [...new Set(opts)].slice(0, 4);
    }
    return [];
  }
  function suggestionsFor(text, hint) {
    const raw = String(text || ""); const t = clean(raw); const low = t.toLowerCase();
    if (!t) return [];
    const lang = langOf(raw, hint); const en = lang === "en";
    const send = (label, value) => ({ label, value: value || label, action: "send" });
    const edit = (label, value) => ({ label, value, action: "edit" });

    // Opções explícitas listadas pela própria Myra vencem tudo.
    const opts = explicitOptions(raw);
    if (opts.length >= 2)
      return opts.map((o) => send(cap(o)));

    // Aprovação / confirmação de ação.
    if (/(aprova|aprovar|autoriza|confirma|posso (prosseguir|continuar|executar)|approve|authorize|confirm|may i proceed)/.test(low) && /\?/.test(t))
      return en ? [send("Approve"), send("Don't approve"), send("Show details first")]
                : [send("Aprovar"), send("Não aprovar"), send("Mostrar detalhes antes")];

    // Pergunta aberta que pede um dado: preencher, nunca enviar incompleto.
    if (/\?/.test(t)) {
      if (/(seu nome|como (você|voce) se chama|your name)/.test(low))
        return [edit(en ? "My name is…" : "Meu nome é…", en ? "My name is " : "Meu nome é ")];
      if (/(sua idade|quantos anos|your age|how old)/.test(low))
        return [edit(en ? "I am … years old" : "Tenho … anos", en ? "I am " : "Tenho ")];
      if (/(qual (é|e) o (arquivo|caminho)|which file|what file)/.test(low))
        return [edit(en ? "The file is…" : "O arquivo é…", en ? "The file is " : "O arquivo é ")];
    }

    // Escolha entre alternativas nomeadas: "X ou Y?" / "X or Y?"
    const choice = t.match(/(?:prefere|quer|escolhe|choose|prefer|want)\s+(.{2,45}?)\s+(?:ou|or)\s+(.{2,45}?)\?/i)
      || t.match(/^(.{2,45}?)\s+(?:ou|or)\s+(.{2,45}?)\?/i);
    if (choice) {
      const a = clean(choice[1]).replace(/^(o|a|os|as|the)\s+/i, "");
      const b = clean(choice[2]).replace(/^(o|a|os|as|the)\s+/i, "");
      if (a && b && a.length < 48 && b.length < 48)
        return [send(cap(a)), send(cap(b))];
    }

    // Pergunta aberta que pede algo específico ("gostaria de fazer
    // algo específico hoje?", "como posso ajudar?"): Sim/Não não
    // responde a nada — sugestões úteis ligadas ao que foi perguntado.
    if (/\?/.test(t) && /(algo específico|algo especifico|fazer algo|como posso ajudar|em que posso ajudar|o que (você|voce) (quer|precisa|gostaria)|what would you like|how can i help|something specific)/.test(low))
      return en
        ? [edit("Yes, I want…", "Yes, I want "),
           send("Just chat for now"),
           send("Show me what you can do")]
        : [edit("Sim, quero…", "Sim, quero "),
           send("Só conversar por agora"),
           send("Mostra o que sabes fazer")];

    // Pergunta sim/não só quando é sobre uma ação concreta da Myra
    // ("posso apagar…?", "quer que eu abra…?"), nunca genérica.
    if (/\?\s*$/.test(t) && /(posso|devo|quer que eu|deseja que eu|gostaria que eu|should i|may i|can i|shall i|do you want me to|would you like me to)/.test(low))
      return en ? [send("Yes"), send("No")] : [send("Sim"), send("Não")];

    // Erro: próximos passos reais a partir do próprio erro.
    if (/^(erro|falhou|não consegui|nao consegui|error|failed|couldn't|could not|it failed)\b/.test(low) || /(não consegui|nao consegui|couldn't|could not) (abrir|executar|concluir|open|run|complete)/.test(low))
      return en ? [send("Try again"), send("Show the error details"), send("Try another way")]
                : [send("Tentar de novo"), send("Mostrar detalhes do erro"), send("Tentar de outro jeito")];

    // Resultado com próximo passo evidente pelo conteúdo.
    if (/(música|musica|tocando|playing|song)/.test(low) && /(tocando|playing|abri|opened)/.test(low))
      return en ? [send("Pause the music"), send("Next song"), send("Stop the music")]
                : [send("Pausar a música"), send("Próxima música"), send("Encerrar a música")];
    if (/(código|codigo|code|teste|test)/.test(low) && /(pronto|conclu|done|ready|passou|passed)/.test(low))
      return en ? [send("Run the tests"), send("Explain what changed"), send("Show the code")]
                : [send("Rodar os testes"), send("Explicar o que mudou"), send("Mostrar o código")];
    if (/(resumo|summary)/.test(low) && /(pronto|conclu|done|ready)/.test(low))
      return en ? [send("Make it shorter"), send("Turn it into tasks")]
                : [send("Resumir mais"), send("Transformar em tarefas")];
    if (/(arquivo|documento|file|document)/.test(low) && /(criei|criado|salvei|salvo|created|saved|pronto|ready)/.test(low))
      return en ? [send("Open the file"), send("Show where it was saved")]
                : [send("Abrir o arquivo"), send("Mostrar onde foi salvo")];

    // Sem pergunta nem próximo passo claro: nenhuma sugestão inventada.
    return [];
  }
  function freeCommentLabels(lang) {
    return lang === "en"
      ? { placeholder: "Or write your own comment…", send: "Send",
          hint: "Tap a suggestion to send it, write freely, or combine both before sending.",
          aria: "Free comment reply" }
      : { placeholder: "Ou escreva seu comentário…", send: "Enviar",
          hint: "Clique numa sugestão para enviar, escreva livremente ou combine os dois antes de enviar.",
          aria: "Comentário livre de resposta" };
  }
  // Combina chip + comentário livre sem perder nenhum dos dois.
  function combineReply(chipValue, draft) {
    const chip = clean(chipValue); const free = String(draft || "").trim();
    if (!free) return chip;
    if (!chip || free.toLowerCase().includes(chip.toLowerCase())) return free;
    return chip + " — " + free;
  }
  function render(container, text, opts) {
    const o = opts || {};
    // Fonte unica/idempotente: snapshots repetidos (SSE+polling) com o
    // mesmo texto+idioma nao reconstroem chips nem duplicam o campo.
    const assinatura = [o.freeOnly ? "free" : "chips",
      langOf(text, o.lang), String(text || "")].join("|");
    if (container.dataset.sig === assinatura && container.children.length)
      return container._items || [];
    container.dataset.sig = assinatura;
    const items = o.freeOnly ? [] : suggestionsFor(text, o.lang);
    container.replaceChildren();
    container.hidden = !items.length && !o.freeOnly;
    if (!items.length && !o.freeOnly) { container._items = items; return items; }
    const lang = langOf(text, o.lang); const en = lang === "en";
    const labels = freeCommentLabels(lang);
    container.setAttribute("role", "group");
    container.setAttribute("aria-label", en ? "Suggested replies" : "Sugestões de resposta");

    const chips = document.createElement("div");
    chips.className = "reply-suggestion-chips";
    container.append(chips);

    // Campo livre: próprio do componente, ou um campo já existente na
    // tela (pergunta pendente do widget) passado em o.externalInput —
    // nunca dois campos livres duplicados lado a lado.
    let freeInput = o.externalInput || null;
    if (!freeInput && o.freeField !== false) {
      // Personalizado é só mais uma pílula; a barra só aparece ao clicar.
      const pill = document.createElement("button");
      pill.type = "button";
      pill.className = "reply-suggestion reply-free-pill";
      pill.textContent = en ? "Write my own…" : "Escrever o meu…";
      pill.setAttribute("aria-label", labels.aria);
      pill.setAttribute("aria-expanded", "false");
      container._freePill = pill; // entra no fim, depois das sugestões
      const form = document.createElement("form");
      form.className = "reply-free-comment";
      form.hidden = true;
      pill.addEventListener("click", () => {
        form.hidden = false;
        pill.hidden = true;
        pill.setAttribute("aria-expanded", "true");
        freeInput.focus();
      });
      freeInput = document.createElement("input");
      freeInput.type = "text"; freeInput.className = "reply-free-input";
      freeInput.autocomplete = "off";
      freeInput.placeholder = labels.placeholder;
      freeInput.setAttribute("aria-label", labels.aria);
      const sendBtn = document.createElement("button");
      sendBtn.type = "submit"; sendBtn.className = "reply-free-send";
      sendBtn.textContent = labels.send;
      form.append(freeInput, sendBtn);
      form.addEventListener("submit", (e) => {
        e.preventDefault();
        const value = freeInput.value.trim();
        if (!value) { freeInput.focus(); return; }
        container.hidden = true;
        if (o.onSend) o.onSend(value);
      });
      container.append(form);
      const hint = document.createElement("div");
      hint.className = "reply-free-hint"; hint.textContent = labels.hint;
      hint.hidden = true;
      pill.addEventListener("click", () => { hint.hidden = false; });
      container.append(hint);
    }

    for (const item of items) {
      const b = document.createElement("button");
      b.type = "button"; b.className = "reply-suggestion";
      b.textContent = item.label;
      b.dataset.action = item.action;
      b.setAttribute("aria-label", (item.action === "edit"
        ? (en ? "Fill in: " : "Preencher: ")
        : (en ? "Send reply: " : "Enviar resposta: ")) + item.label);
      b.addEventListener("click", () => {
        const draft = freeInput ? freeInput.value.trim() : "";
        if (item.action === "edit") {
          // Preenche o campo livre (não envia incompleto); se a
          // pílula personalizada ainda está fechada, abre-a primeiro.
          const pillBtn = container.querySelector(".reply-free-pill");
          if (pillBtn && !pillBtn.hidden) pillBtn.click();
          if (freeInput) {
            freeInput.value = draft && !draft.startsWith(item.value.trim())
              ? item.value + draft : (draft || item.value);
            freeInput.focus();
          } else if (o.onEdit) o.onEdit(item.value);
          return;
        }
        if (draft) {
          // Já escreveu algo: combina chip + comentário e deixa rever
          // antes de enviar — digitar nunca apaga as sugestões.
          freeInput.value = combineReply(item.value, draft);
          freeInput.focus();
          return;
        }
        container.hidden = true;
        if (o.onSend) o.onSend(item.value);
      });
      chips.append(b);
    }
    if (container._freePill) chips.append(container._freePill);
    container._items = items;
    return items;
  }
  window.MyraReplySuggestions = { suggestionsFor, render, langOf, combineReply, freeCommentLabels };
})();
