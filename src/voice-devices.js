// WhatsApp por voz (contatos guardados) + ponte de aparelhos.
// Cartões nas Integrações: contatos p/ o fluxo de voz (wa.me oficial,
// quem envia é o usuário) e pareamento/revogação de aparelhos.
(() => {
  const API = "http://127.0.0.1:8000";
  const en = () => window.MyraI18n?.current?.() === "en";
  const L = (pt, e) => en() ? e : pt;
  async function api(path, body) {
    const r = await fetch(API + path, { cache: "no-store",
      headers: { "Content-Type": "application/json" },
      method: body ? "POST" : "GET",
      body: body ? JSON.stringify(body) : undefined });
    return r.json().catch(() => ({}));
  }
  function card(id, titulo, corpo) {
    const el = document.createElement("article");
    el.className = "surface"; el.id = id;
    el.innerHTML = "<div class='surface-head'><span>" + titulo +
      "</span></div>" + corpo;
    return el;
  }
  function montar() {
    const view = document.getElementById("view-integrations");
    if (!view || document.getElementById("voice-devices-cards")) return;
    const host = document.createElement("div");
    host.id = "voice-devices-cards";
    host.append(
      card("whatsapp-voice-card",
        L("WHATSAPP POR VOZ", "WHATSAPP BY VOICE"),
        "<p class='muted-note'>" + L(
          "Guarde os contatos aqui. Ao pedir por voz, a Myra confirma com você e abre a conversa pronta no seu WhatsApp — quem aperta enviar é você.",
          "Save contacts here. When you ask by voice, Myra confirms with you and opens the chat ready in your WhatsApp — you press send.") +
        "</p><label class='credential-field'>" + L("Nome", "Name") +
        "<input id='wa-nome' type='text'></label>" +
        "<label class='credential-field'>" +
        L("Número com código do país", "Number with country code") +
        "<input id='wa-numero' type='tel' placeholder='3519…'></label>" +
        "<button class='primary-button' id='wa-add' type='button'>" +
        L("Guardar contato", "Save contact") + "</button>" +
        "<ul id='wa-lista'></ul><p class='connect-status' id='wa-status'></p>"),
      card("device-bridge-card",
        L("PONTE DE APARELHOS", "DEVICE BRIDGE"),
        "<p class='muted-note'>" + L(
          "Gere um código, rode o agente da Myra no outro aparelho com esse código e compartilhe clipboard, mouse e teclado entre os seus aparelhos. Revogue quando quiser.",
          "Generate a code, run Myra's agent on the other device with it and share clipboard, mouse and keyboard across your devices. Revoke anytime.") +
        "</p><label class='credential-field'>" +
        L("Nome do aparelho", "Device name") +
        "<input id='dev-nome' type='text' placeholder='MacBook'></label>" +
        "<button class='primary-button' id='dev-code' type='button'>" +
        L("Gerar código de pareamento", "Generate pairing code") +
        "</button><p class='connect-status' id='dev-status'></p>" +
        "<ul id='dev-lista'></ul>"));
    view.append(host);
    const waStatus = host.querySelector("#wa-status");
    async function listarContatos() {
      const d = await api("/whatsapp-voice/contacts");
      const ul = host.querySelector("#wa-lista");
      ul.replaceChildren();
      (d.contatos || []).forEach(c => {
        const li = document.createElement("li");
        li.textContent = c.nome + " · +" + c.numero + " ";
        const b = document.createElement("button");
        b.className = "soft-button"; b.type = "button";
        b.textContent = L("Remover", "Remove");
        b.onclick = async () => {
          await api("/whatsapp-voice/contacts/remove", { numero: c.numero });
          listarContatos();
        };
        li.append(b); ul.append(li);
      });
    }
    host.querySelector("#wa-add").onclick = async () => {
      const d = await api("/whatsapp-voice/contacts", {
        nome: host.querySelector("#wa-nome").value,
        numero: host.querySelector("#wa-numero").value });
      waStatus.textContent = d.status === "ok"
        ? L("Contato guardado.", "Contact saved.") : (d.result || "");
      listarContatos();
    };
    const devStatus = host.querySelector("#dev-status");
    async function listarAparelhos() {
      const d = await api("/devices/status");
      const ul = host.querySelector("#dev-lista");
      ul.replaceChildren();
      (d.aparelhos || []).forEach(a => {
        const li = document.createElement("li");
        li.textContent = a.nome + " · " + (a.permissoes || []).join(", ") + " ";
        const b = document.createElement("button");
        b.className = "soft-button danger-button"; b.type = "button";
        b.textContent = L("Revogar", "Revoke");
        b.onclick = async () => {
          await api("/devices/revoke", { device_id: a.device_id });
          listarAparelhos();
        };
        li.append(b); ul.append(li);
      });
    }
    host.querySelector("#dev-code").onclick = async () => {
      const d = await api("/devices/pair-code", {
        nome: host.querySelector("#dev-nome").value || "Aparelho" });
      devStatus.textContent = d.codigo
        ? L("Código (5 min): ", "Code (5 min): ") + d.codigo : "";
    };
    listarContatos(); listarAparelhos();
  }
  if (document.readyState === "loading")
    document.addEventListener("DOMContentLoaded", montar);
  else montar();
})();
