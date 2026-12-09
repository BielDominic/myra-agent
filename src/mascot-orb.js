// Orb da Myra — motor open-mascot-studio (MIT, ver vendor/open-mascot).
// Presença viva do widget: 15 expressões, 11 movimentos do motor +
// movimentos Myra (executando/aguardando/pausada), piscar, micro-
// movimentos e olhos que seguem o cursor global (mesmo fora do widget,
// via _trackGlobalCursor alimentado pelo polling nativo do Tauri).
// Identidade preto/branco da logo: claro/escuro invertem blob e olhos.
import { createDefinition } from "./vendor/open-mascot/definition.js";
import { createMascot } from "./vendor/open-mascot/web.js";

// Estado real da Myra -> movimento do mascote. Nada é decorativo:
// quem chama é a fonte única de execução / Remira / sono do widget.
export const MYRA_MASCOT_STATES = {
  idle: "idle",            // ociosa
  listening: "listening",  // ouvindo (Remira)
  thinking: "thinking",    // planejando / pensando
  working: "working",      // executando passo real
  waiting: "waiting",      // aguardando aprovação/resposta
  paused: "paused",        // pausada
  success: "victory-bounce",
  error: "sad",
  sleeping: "sleeping",    // dormindo (ociosa há muito tempo)
};

export const MASCOT_SETTINGS_KEY = "myra-mascot-settings-v1";
export const MASCOT_DEFAULTS = {
  shape: "round", colorMode: "identidade", color: "#f5f5f4",
  eyeColor: "", eyeShape: "capsule", defaultExpression: "neutral",
  size: "normal", sounds: true,
};
export function readMascotSettings() {
  try {
    return { ...MASCOT_DEFAULTS,
      ...JSON.parse(localStorage.getItem(MASCOT_SETTINGS_KEY) || "{}") };
  } catch (_) { return { ...MASCOT_DEFAULTS }; }
}

function myraDefinition(theme, settings = readMascotSettings()) {
  const light = theme === "light";
  const identityColor = light ? "#111111" : "#f5f5f4";
  const identityEyes = light ? "#ffffff" : "#0a0a0a";
  const definition = createDefinition({
    name: "MYRA",
    shape: settings.shape || "round",
    renderMode: "projected-3d",
    width: 360,
    height: 360,
    color: settings.colorMode === "personalizada"
      ? settings.color : identityColor,
    eyeColor: settings.eyeColor || identityEyes,
    eyeShape: settings.eyeShape || "capsule",
    stageColor: light ? "#fafafa" : "#070708",
  });
  // Expressão padrão da ociosa (personalizável, prévia ao vivo).
  const padrao = definition.expressions[settings.defaultExpression]
    ? settings.defaultExpression : "neutral";
  definition.animations.idle.steps = [
    { expression: padrao, holdMs: 4400, transitionMs: 640, easing: "gentle" },
    { expression: "curious", holdMs: 3200, transitionMs: 760, easing: "gentle" },
    { expression: padrao, holdMs: 5100, transitionMs: 720, easing: "gentle" },
  ];
  definition.face.eyeWidth = 34;
  definition.face.eyeHeight = 84;
  definition.face.eyeGap = 64;
  definition.face.eyeY = -14;
  // Micro-movimentos contínuos por expressão (piscar vem do movimento).
  definition.expressions.focused.motion = { body: "none", eyes: "micro-saccades" };
  definition.expressions.curious.motion = { body: "slow-drift", eyes: "micro-saccades" };
  definition.expressions.beaming.motion = { body: "boing", eyes: "none" };
  definition.expressions.sleepy.motion = { body: "slow-drift", eyes: "none" };
  // Movimentos Myra sobre as expressões do motor.
  definition.animations.working = {
    label: "Executando", playback: "loop", ambient: 0.5, blink: "normal",
    steps: [
      { expression: "focused", holdMs: 1500, transitionMs: 420, easing: "quick" },
      { expression: "confident", holdMs: 1400, transitionMs: 480, easing: "gentle" },
      { expression: "curious", holdMs: 1300, transitionMs: 460, easing: "gentle" },
      { expression: "focused", holdMs: 1500, transitionMs: 420, easing: "quick" },
    ],
  };
  definition.animations.waiting = {
    label: "Aguardando você", playback: "loop", ambient: 0.3, blink: "calm",
    steps: [
      { expression: "curious", holdMs: 2200, transitionMs: 600, easing: "gentle" },
      { expression: "soft-gaze", holdMs: 2000, transitionMs: 640, easing: "gentle" },
      { expression: "surprised", holdMs: 900, transitionMs: 380, easing: "spring" },
    ],
  };
  definition.animations.paused = {
    label: "Pausada", playback: "loop", ambient: 0.14, blink: "sleepy",
    steps: [
      { expression: "soft-gaze", holdMs: 3200, transitionMs: 900, easing: "gentle" },
      { expression: "sleepy", holdMs: 2600, transitionMs: 980, easing: "gentle" },
    ],
  };
  return definition;
}

class MyraOrb extends HTMLElement {
  static get observedAttributes() { return ["data-state"]; }

  connectedCallback() {
    if (this._mascot) return;
    this._theme = document.body?.dataset.theme || "dark";
    this._state = this.dataset.state || "idle";
    this._mascot = createMascot(this, {
      definition: myraDefinition(this._theme),
      animation: MYRA_MASCOT_STATES[this._state] || "idle",
      onComplete: () => {
        // Sucesso é um salto único; depois volta a ociosa (o cartão de
        // resultado continua visível até ser dispensado).
        if (this._state === "success") this._play("idle");
      },
    });
    this._transparentStage();
    // Claro/escuro: inverte blob/olhos sem perder estado nem olhar.
    this._themeObserver = new MutationObserver(() => {
      const theme = document.body?.dataset.theme || "dark";
      if (theme === this._theme) return;
      this._theme = theme;
      this._mascot.setDefinition(myraDefinition(theme));
      this._transparentStage();
      this._play(MYRA_MASCOT_STATES[this._state] || "idle");
    });
    if (document.body) {
      this._themeObserver.observe(document.body,
        { attributes: true, attributeFilter: ["data-theme"] });
    }
    // Só anima o Orb visível (há um por view); os outros pausam.
    this._visibility = new IntersectionObserver((entries) => {
      for (const entry of entries) {
        if (entry.isIntersecting) this._mascot.resume();
        else this._mascot.pause();
      }
    });
    this._visibility.observe(this);
    this._applySize();
    this._onSettings = () => {
      this._mascot?.setDefinition(myraDefinition(this._theme));
      this._transparentStage();
      this._applySize();
      this._play(MYRA_MASCOT_STATES[this._state] || "idle");
    };
    window.addEventListener("myra-mascot-settings", this._onSettings);
    // Clique/toque: boing feliz + olhar para o clique, sem roubar o
    // arrastar (main.js só arrasta após mover) nem os controles.
    this.addEventListener("click", (event) => {
      if (this.classList.contains("avatar-settings-preview")) return;
      const rect = this.getBoundingClientRect();
      const x = rect.width ? ((event.clientX - rect.left) / rect.width) * 2 - 1 : 0;
      const y = rect.height ? ((event.clientY - rect.top) / rect.height) * 2 - 1 : 0;
      this._mascot?.setLookTarget({ x, y });
      try { this._mascot?.setExpression("beaming"); } catch (_) {}
      if (readMascotSettings().sounds) window.playSound?.("pop");
      clearTimeout(this._clickTimeout);
      this._clickTimeout = setTimeout(() => {
        this._play(MYRA_MASCOT_STATES[this._state] || "idle");
      }, 950);
    });
    this.addEventListener("dblclick", (event) => {
      event.preventDefault();
      window.dispatchEvent(new CustomEvent("myra-orb-quick-actions",
        { detail: { via: "dblclick" } }));
    });
    this.addEventListener("contextmenu", (event) => {
      event.preventDefault();
      window.dispatchEvent(new CustomEvent("myra-orb-quick-actions",
        { detail: { via: "contextmenu", x: event.clientX, y: event.clientY } }));
    });
  }

  _applySize() {
    const scale = { pequeno: 0.8, normal: 1, grande: 1.35 }[
      readMascotSettings().size] || 1;
    this.style.setProperty("--mascot-scale", String(scale));
    this.closest(".mascot")?.style.setProperty("--mascot-scale", String(scale));
  }

  disconnectedCallback() {
    this._themeObserver?.disconnect();
    if (this._onSettings) {
      window.removeEventListener("myra-mascot-settings", this._onSettings);
    }
    this._visibility?.disconnect();
    this._mascot?.destroy();
    this._mascot = null;
  }

  _transparentStage() {
    // O palco do motor é opaco; no widget flutuante o fundo é o vidro
    // da ilha, então palco e sombra do chão ficam transparentes.
    const svg = this.querySelector("svg");
    svg?.querySelector("rect")?.setAttribute("fill", "transparent");
    svg?.querySelector("ellipse")?.setAttribute("opacity", "0");
    svg?.setAttribute("aria-label", "MYRA");
  }

  _play(animation) {
    try { this._mascot?.play(animation); } catch (_) { /* estado válido sempre */ }
    this._transparentStage();
  }

  attributeChangedCallback(name, _old, value) {
    if (name !== "data-state" || !this._mascot) return;
    const state = MYRA_MASCOT_STATES[value] ? value : "idle";
    if (state === this._state) return;
    this._state = state;
    this._play(MYRA_MASCOT_STATES[state]);
  }

  // Olhar global: dx/dy em px do cursor até o centro da janela (polling
  // nativo Windows/macOS). Normaliza com saturação suave: longe da
  // janela o olhar fica no limite, nunca gira de forma impossível.
  _trackGlobalCursor(dx, dy) {
    if (!this._mascot) return;
    const norm = (v) => Math.max(-1, Math.min(1, v / 420));
    this._mascot.setLookTarget({ x: norm(dx), y: norm(dy) });
  }

  clearLook() { this._mascot?.clearLookTarget(); }
  get mascotState() { return this._state; }
}

if (!customElements.get("myra-orb")) {
  customElements.define("myra-orb", MyraOrb);
}
window.MyraMascot = { states: MYRA_MASCOT_STATES, readSettings: readMascotSettings, defaults: MASCOT_DEFAULTS, settingsKey: MASCOT_SETTINGS_KEY };
