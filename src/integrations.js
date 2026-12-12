// Integrações guiadas: GitHub (conta real + repositórios), Gmail
// (senha de app validada) e Telegram (bot próprio + pareamento).
// Mesmo padrão nas três: estado honesto, 1) link oficial de criação,
// 2) colar segredo, 3) conectar valida na hora. Segredo nunca volta
// do backend nem fica no campo depois de enviar.
(() => {
  const API = "http://127.0.0.1:8000";
  const $ = id => document.getElementById(id);
  const en = () => window.MyraI18n?.current?.() === "en";
  const L = (pt, enText) => en() ? enText : pt;

  async function api(path, options = {}) {
    const response = await fetch(API + path, {
      cache: "no-store",
      headers: { "Content-Type": "application/json" },
      ...options,
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok || data.status === "erro") {
      const detail = en() ? (data.detail_en || data.erro_en || data.detail)
                          : (data.detail_pt || data.erro_pt || data.detail);
      throw new Error(detail ||
        L("O backend da MYRA não respondeu. Verifique se ele está ligado.",
          "Myra's backend did not respond. Check that it is running."));
    }
    return data;
  }

  function setState(id, text, ok) {
    const el = $(id);
    if (!el) return;
    el.textContent = text;
    el.className = ok ? "live-label" : "coming-state";
    if (id.endsWith("-card-state") || id === "gmail-state" ||
        id === "telegram-state") el.className = "integration-state";
  }

  async function confirmAction(message) {
    // Modal proprio da Myra, nunca confirm nativo do browser.
    if (typeof window.myraConfirm === "function")
      return window.myraConfirm(message);
    return false;
  }

  // ---------------------------------------------------------- GitHub
  function renderRepos(data) {
    const host = $("github-repos");
    if (!host) return;
    host.replaceChildren();
    const repos = data.repositories || [];
    if (data.repositories_error) {
      const p = document.createElement("p");
      p.className = "connect-status error";
      const err = data.repositories_error;
      p.textContent = (en() ? err.detail_en : err.detail_pt) || "";
      host.append(p);
      return;
    }
    if (!repos.length) {
      const p = document.createElement("p");
      p.className = "muted-note";
      p.textContent = L(
        "Conta ligada, mas nenhum repositório encontrado para este token.",
        "Account connected, but no repositories found for this token.");
      host.append(p);
      return;
    }
    const list = document.createElement("ul");
    list.className = "github-repo-list";
    repos.forEach(repo => {
      const item = document.createElement("li");
      const link = document.createElement("a");
      link.href = repo.html_url || "#";
      link.target = "_blank";
      link.rel = "noreferrer";
      link.textContent = repo.full_name || repo.name;
      const meta = document.createElement("small");
      const updated = repo.updated_at
        ? new Date(repo.updated_at).toLocaleDateString(
            en() ? "en-US" : "pt-BR") : "";
      meta.textContent = [
        repo.private ? L("privado", "private") : L("público", "public"),
        repo.language || "",
        updated ? L("atualizado em ", "updated ") + updated : "",
        repo.archived ? L("arquivado", "archived") : "",
      ].filter(Boolean).join(" · ");
      item.append(link, meta);
      list.append(item);
    });
    host.append(list);
    if (data.truncated) {
      const p = document.createElement("p");
      p.className = "muted-note";
      p.textContent = L(
        "Mostrando os 500 repositórios mais recentes.",
        "Showing the 500 most recently updated repositories.");
      host.append(p);
    }
  }

  function githubConnected(data) {
    const login = data.account?.login || data.login || "";
    const count = data.repository_count;
    setState("github-account-state",
      L("CONECTADO", "CONNECTED") + (login ? " · @" + login : ""), true);
    setState("github-card-state", L("CONECTADO", "CONNECTED"), true);
    const summary = login
      ? L(`Conectado como @${login}` +
            (count != null ? ` · ${count} repositório(s)` : "") +
            ". Para trocar de conta, desconecte e cole outro token.",
          `Connected as @${login}` +
            (count != null ? ` · ${count} repositories` : "") +
            ". To switch accounts, disconnect and paste another token.")
      : "";
    if ($("github-account-summary")) $("github-account-summary").textContent = summary;
    if ($("github-card-summary")) $("github-card-summary").textContent = summary;
    $("github-test").hidden = false;
    $("github-disconnect").hidden = false;
    $("github-connect").textContent =
      L("3 · Reconectar / trocar token", "3 · Reconnect / replace token");
    if (data.repositories) renderRepos(data);
  }

  function githubDisconnected(message) {
    setState("github-account-state", L("DESCONECTADO", "DISCONNECTED"));
    setState("github-card-state", L("DESCONECTADO", "DISCONNECTED"));
    $("github-test").hidden = true;
    $("github-disconnect").hidden = true;
    $("github-connect").textContent =
      L("3 · Conectar e mostrar repositórios",
        "3 · Connect and show repositories");
    if (message) {
      const status = $("github-account-status");
      status.textContent = message;
      status.className = "connect-status error";
    }
  }

  async function refreshGitHubAccount() {
    if (!$("github-account-panel")) return;
    try {
      const status = await api("/github/account");
      if (!status.connected) { githubDisconnected(); return; }
      setState("github-account-state",
        L("A VERIFICAR…", "CHECKING…"), true);
      const data = await api("/github/account/test", { method: "POST" });
      githubConnected(data);
      $("github-account-status").textContent = "";
    } catch (error) {
      githubDisconnected(error.message);
      $("github-repos")?.replaceChildren();
    }
  }

  async function githubAction(action) {
    const button = $("github-" + action);
    const status = $("github-account-status");
    button.disabled = true;
    status.className = "connect-status";
    status.textContent = action === "connect"
      ? L("A validar o token no GitHub…", "Validating the token with GitHub…")
      : L("A testar a ligação…", "Testing the connection…");
    if (action === "connect")
      setState("github-account-state", L("A CONECTAR…", "CONNECTING…"), true);
    try {
      const data = action === "connect"
        ? await api("/github/account/connect", {
            method: "POST",
            body: JSON.stringify({ token: $("github-token").value }),
          })
        : await api("/github/account/test", { method: "POST" });
      githubConnected(data);
      status.textContent = L("Ligação confirmada pelo GitHub.",
                             "Connection confirmed by GitHub.");
    } catch (error) {
      githubDisconnected(error.message);
    } finally {
      $("github-token").value = "";
      button.disabled = false;
    }
  }

  // ----------------------------------------------------------- Gmail
  function gmailRender(data) {
    const connected = Boolean(data?.connected);
    setState("gmail-state",
      connected ? L("CONECTADO", "CONNECTED")
                : L("DESCONECTADO", "DISCONNECTED"), connected);
    if (connected && $("gmail-summary"))
      $("gmail-summary").textContent =
        L(`Conectado como ${data.email}. A MYRA já pode ler e enviar ` +
          "e-mail desta conta.",
          `Connected as ${data.email}. Myra can now read and send ` +
          "email from this account.");
    $("gmail-test").hidden = !connected;
    $("gmail-disconnect").hidden = !connected;
  }

  async function refreshGmail() {
    if (!$("gmail-state")) return;
    try { gmailRender(await api("/integrations/gmail")); }
    catch (_) { /* backend offline: estado fica como está */ }
  }

  // -------------------------------------------------------- Telegram
  function telegramRender(data) {
    const paired = Boolean(data?.pareado);
    const configured = Boolean(data?.configurado);
    setState("telegram-state",
      paired ? L("CONECTADO", "CONNECTED")
        : configured ? L("FALTA PAREAR", "PAIRING PENDING")
                     : L("DESCONECTADO", "DISCONNECTED"), paired);
    if (configured && $("telegram-summary"))
      $("telegram-summary").textContent = paired
        ? L(`Bot @${data.bot_username || ""} ligado e pareado só com a sua conta.`,
            `Bot @${data.bot_username || ""} connected and paired only with your account.`)
        : L(`Bot @${data.bot_username || ""} guardado; falta enviar o código de pareamento ao bot.`,
            `Bot @${data.bot_username || ""} saved; send the pairing code to the bot to finish.`);
    $("telegram-test").hidden = !configured;
    $("telegram-disconnect").hidden = !configured;
  }

  async function refreshTelegram() {
    if (!$("telegram-state")) return;
    try { telegramRender(await api("/telegram/setup")); }
    catch (_) { /* backend offline */ }
  }

  // ------------------------------------------------------------ wire
  function wire() {
    $("github-connect")?.addEventListener("click", () => githubAction("connect"));
    $("github-test")?.addEventListener("click", () => githubAction("test"));
    $("github-disconnect")?.addEventListener("click", async () => {
      if (!await confirmAction(L(
        "Desconectar a conta GitHub? O token é apagado deste computador (revogue-o também no GitHub se não for usar mais).",
        "Disconnect the GitHub account? The token is deleted from this computer (also revoke it on GitHub if you will not use it again).")))
        return;
      try {
        await api("/github/account", { method: "DELETE" });
        githubDisconnected();
        $("github-repos")?.replaceChildren();
        $("github-account-status").textContent =
          L("Conta GitHub desconectada e token apagado.",
            "GitHub account disconnected and token deleted.");
        $("github-account-status").className = "connect-status";
      } catch (error) { githubDisconnected(error.message); }
    });
    $("github-card-connect")?.addEventListener("click", () => {
      $("github-account-panel")?.scrollIntoView(
        { behavior: "smooth", block: "start" });
      setTimeout(() => $("github-token")?.focus(), 350);
    });

    $("gmail-connect")?.addEventListener("click", async () => {
      const button = $("gmail-connect"), status = $("gmail-status");
      button.disabled = true;
      status.className = "connect-status";
      status.textContent = L("A validar no Gmail…", "Validating with Gmail…");
      try {
        const data = await api("/integrations/gmail/connect", {
          method: "POST",
          body: JSON.stringify({
            email: $("gmail-email").value,
            app_password: $("gmail-app-password").value,
          }),
        });
        gmailRender(data);
        status.textContent = L("Gmail ligado e confirmado.",
                               "Gmail connected and confirmed.");
      } catch (error) {
        status.textContent = error.message;
        status.className = "connect-status error";
      } finally {
        $("gmail-app-password").value = "";
        button.disabled = false;
      }
    });
    $("gmail-test")?.addEventListener("click", async () => {
      const status = $("gmail-status");
      status.textContent = L("A testar…", "Testing…");
      try {
        gmailRender(await api("/integrations/gmail/test", { method: "POST" }));
        status.textContent = L("Ligação ao Gmail confirmada.",
                               "Gmail connection confirmed.");
        status.className = "connect-status";
      } catch (error) {
        status.textContent = error.message;
        status.className = "connect-status error";
      }
    });
    $("gmail-disconnect")?.addEventListener("click", async () => {
      if (!await confirmAction(L(
        "Desconectar o Gmail? A senha de app é apagada deste computador.",
        "Disconnect Gmail? The app password is deleted from this computer.")))
        return;
      try {
        const data = await api("/integrations/gmail", { method: "DELETE" });
        gmailRender(data);
        $("gmail-status").textContent =
          (en() ? data.detail_en : data.detail_pt) ||
          L("Gmail desconectado.", "Gmail disconnected.");
      } catch (error) { $("gmail-status").textContent = error.message; }
    });

    $("telegram-connect")?.addEventListener("click", async () => {
      const button = $("telegram-connect"), status = $("telegram-status");
      button.disabled = true;
      status.className = "connect-status";
      status.textContent = L("A validar o bot no Telegram…",
                             "Validating the bot with Telegram…");
      try {
        const data = await api("/telegram/setup/token", {
          method: "POST",
          body: JSON.stringify({ token: $("telegram-token").value }),
        });
        status.textContent = L(
          `Bot @${data.bot_username} ligado. Agora envie este código ao seu bot no Telegram para parear só a sua conta: ${data.codigo_pareamento} (vale ${Math.round((data.expira_em_segundos || 600) / 60)} min)`,
          `Bot @${data.bot_username} connected. Now send this code to your bot on Telegram to pair only your account: ${data.codigo_pareamento} (valid ${Math.round((data.expira_em_segundos || 600) / 60)} min)`);
        await refreshTelegram();
      } catch (error) {
        status.textContent = error.message;
        status.className = "connect-status error";
      } finally {
        $("telegram-token").value = "";
        button.disabled = false;
      }
    });
    $("telegram-test")?.addEventListener("click", async () => {
      const status = $("telegram-status");
      try {
        const data = await api("/telegram/setup/test", { method: "POST" });
        status.textContent = data.pareado
          ? L(`Bot @${data.bot_username} a responder e pareado.`,
              `Bot @${data.bot_username} responding and paired.`)
          : L(`Bot @${data.bot_username} a responder; falta o pareamento (conecte de novo para gerar um código).`,
              `Bot @${data.bot_username} responding; pairing still pending (connect again to generate a code).`);
        status.className = "connect-status";
        await refreshTelegram();
      } catch (error) {
        status.textContent = error.message;
        status.className = "connect-status error";
      }
    });
    $("telegram-disconnect")?.addEventListener("click", async () => {
      if (!await confirmAction(L(
        "Desconectar o Telegram? Token e pareamento são apagados deste computador (revogue também no BotFather com /revoke).",
        "Disconnect Telegram? Token and pairing are deleted from this computer (also revoke in BotFather with /revoke).")))
        return;
      try {
        await api("/telegram/setup/revoke", { method: "POST" });
        telegramRender({ configurado: false, pareado: false });
        $("telegram-status").textContent =
          L("Telegram desconectado.", "Telegram disconnected.");
      } catch (error) { $("telegram-status").textContent = error.message; }
    });
  }

  window.refreshMyraIntegrations = () => {
    refreshGitHubAccount(); refreshGmail(); refreshTelegram();
  };
  wire();
  window.refreshMyraIntegrations();
})();
