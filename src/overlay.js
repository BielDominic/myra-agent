(() => {
  "use strict";
  const API = "http://127.0.0.1:8000";
  const target = document.getElementById("target");
  const targetLabel = document.getElementById("target-label");
  const cursor = document.getElementById("cursor");
  const trail = document.getElementById("trail");
  const activityBorder = document.getElementById("activity-border");
  const points = [];
  let hideTargetTimer = null;
  let lastTargetSignature = "";
  let lastState = "idle";

  async function setOverlayVisible(visible) {
    try {
      if (window.__TAURI__ && window.__TAURI__.core) {
        await window.__TAURI__.core.invoke(
          "set_overlay_visible",
          { visible }
        );
      } else {
        console.warn("[MYRA overlay] API Tauri indisponivel");
      }
    } catch (e) {
      console.warn("[MYRA overlay] falha ao alterar visibilidade", e);
    }
  }

  const finite = (n) => Number.isFinite(Number(n)) ? Number(n) : null;
  const coordsFrom = (data) => {
    const t = data && (data.target || data.alvo || data.overlay || data);
    if (!t || typeof t !== "object") return null;
    const rawX = finite(t.target_x ?? t.x ?? t.screen_x);
    const rawY = finite(t.target_y ?? t.y ?? t.screen_y);
    if (rawX === null || rawY === null) return null;
    const scale = window.devicePixelRatio || 1;
    return { x: rawX / scale, y: rawY / scale, label: String(t.target_label || t.label || t.descricao || "Alvo").slice(0, 100) };
  };
  function setState(data) {
    const tool = String(data.passo_atual || data.tool || data.ferramenta || "").trim();
    const active = data.computer_activity === true;
    const next = active
      ? (/observ|pens|planej|verific|analis/i.test(tool) ? "thinking" : "executing")
      : "idle";
    // Sem faixa/pilula de estado no topo: quem mostra o estado e o
    // widget (mascote + relogio + estado). O overlay so desenha a
    // borda de atividade, o alvo e o cursor do controle do PC.
    if (!active) {
      lastState = "idle";
      clearTarget();
      syncActivityUI("idle");
      void setOverlayVisible(false);
      return;
    }
    lastState = next;
    const coords = coordsFrom(data);
    if (coords) {
      const signature = Math.round(coords.x) + "|" + Math.round(coords.y) + "|" + coords.label;
      if (signature !== lastTargetSignature) {
        lastTargetSignature = signature;
        showTarget(coords.x, coords.y, coords.label);
      }
    }
    syncActivityUI(next);
    const cursorCoords = data.cursor || data.mouse;
    if (cursorCoords && finite(cursorCoords.x) !== null && finite(cursorCoords.y) !== null) {
      const scale = window.devicePixelRatio || 1;
      moveCursor(Number(cursorCoords.x) / scale, Number(cursorCoords.y) / scale);
    }
    void setOverlayVisible(true);
  }
  function syncActivityUI(next) {
    const active = next !== "idle";
    if (activityBorder) activityBorder.classList.toggle("active", active);
  }

  function showTarget(x, y, text) {
    const maxX = window.innerWidth, maxY = window.innerHeight;
    if (x < 0 || y < 0 || x > maxX || y > maxY) return;
    target.style.left = x + "px"; target.style.top = y + "px";
    targetLabel.textContent = text;
    target.hidden = false;
    void setOverlayVisible(true);
    if (hideTargetTimer) clearTimeout(hideTargetTimer);
    hideTargetTimer = setTimeout(() => {
      target.hidden = true;
      hideTargetTimer = null;
      if (lastState !== "idle") void setOverlayVisible(true);
      else void setOverlayVisible(false);
    }, 2600);
    moveCursor(x, y);
  }
  function moveCursor(x, y) {
    cursor.style.left = x + "px"; cursor.style.top = y + "px";
    cursor.hidden = false;
    points.push([x, y]);
    if (points.length > 24) points.shift();
    const d = points.map((p, i) => (i ? "L" : "M") + p[0] + " " + p[1]).join(" ");
    trail.innerHTML = d ? '<path d="' + d + '"></path>' : "";
  }
  function clearTarget() {
    lastTargetSignature = "";
    target.hidden = true; cursor.hidden = true; points.length = 0; trail.replaceChildren();
    if (hideTargetTimer) clearTimeout(hideTargetTimer);
    hideTargetTimer = null;
  }
  async function connect() {
    // EventSource não envia Authorization; fetch streaming preserva o SSE
    // e permite autenticar sem colocar token na URL.
    try {
      const token = await window.__TAURI__.core.invoke("get_local_token");
      const response = await fetch(API + "/task_events", {
        headers: { Authorization: "Bearer " + token },
        cache: "no-store",
      });
      if (!response.ok || !response.body) throw new Error("HTTP " + response.status);
      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const events = buffer.split("\n\n");
        buffer = events.pop() || "";
        for (const eventText of events) {
          for (const line of eventText.split("\n")) {
            if (!line.startsWith("data:")) continue;
            try { const dados = JSON.parse(line.slice(5).trim()); setState(dados.snapshot || dados); }
            catch (e) { console.warn("[MYRA overlay] evento invalido", e); }
          }
        }
      }
      throw new Error("stream encerrado");
    } catch (e) {
      lastState = "idle"; syncActivityUI("idle");
      clearTarget(); void setOverlayVisible(false);
      setTimeout(connect, 2000);
    }
  }
  void connect();
  window.addEventListener("resize", () => { trail.setAttribute("viewBox", "0 0 " + innerWidth + " " + innerHeight); });
  console.info("[MYRA overlay] SSE conectado");
})();