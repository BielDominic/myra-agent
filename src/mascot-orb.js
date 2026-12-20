// Orb da Myra — motor open-mascot-studio (MIT, ver vendor/open-mascot).
// Presença viva do widget: 15 expressões, 11 movimentos do motor +
// movimentos Myra (executando/aguardando/pausada), piscar, micro-
// movimentos e olhos que seguem o cursor global (mesmo fora do widget,
// via _trackGlobalCursor alimentado pelo polling nativo do Tauri).
// Identidade preto/branco da logo: claro/escuro invertem blob e olhos.
import { createDefinition } from "./vendor/open-mascot/definition.js";
import { createMascot } from "./vendor/open-mascot/web.js";

// Estado real da Myra -> movimento do mascote. Nada é decorativo:
// quem chama é a fonte única de execução / hey_myra / sono do widget.
export const MYRA_MASCOT_STATES = {
  idle: "idle",            // ociosa
  listening: "listening",  // ouvindo (hey_myra)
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
  shape: "soft", colorMode: "identidade", color: "#f5f5f4",
  eyeColor: "", eyeShape: "capsule", size: "normal", sounds: true,
};
// Só campos conhecidos e válidos entram (expressão manual antiga,
// ex. defaultExpression, é descartada: expressão segue o estado real).
const MASCOT_ENUMS = {
  shape: ["round", "soft", "compact", "drop", "wide", "tall", "large"],
  colorMode: ["identidade", "personalizada"],
  eyeShape: ["capsule", "oval"],
  size: ["pequeno", "normal", "grande"],
};
export function sanitizeMascotSettings(input) {
  const cfg = { ...MASCOT_DEFAULTS };
  if (!input || typeof input !== "object") return cfg;
  for (const [campo, validos] of Object.entries(MASCOT_ENUMS)) {
    if (validos.includes(input[campo])) cfg[campo] = input[campo];
  }
  if (/^#[0-9a-f]{6}$/i.test(input.color || ""))
    cfg.color = input.color.toLowerCase();
  if (input.eyeColor === "" || /^#[0-9a-f]{6}$/i.test(input.eyeColor || ""))
    cfg.eyeColor = (input.eyeColor || "").toLowerCase();
  if (typeof input.sounds === "boolean") cfg.sounds = input.sounds;
  return cfg;
}
export function readMascotSettings() {
  try {
    return sanitizeMascotSettings(
      JSON.parse(localStorage.getItem(MASCOT_SETTINGS_KEY) || "{}"));
  } catch (_) { return { ...MASCOT_DEFAULTS }; }
}


// contraste:inicio — funcoes puras (testadas via node em
// tests/test_widget_appearance.py). Cor personalizada igual/proxima
// do fundo da ilha ou dos olhos fazia o mascote sumir ao alterar a
// aparencia (ex.: padrao #f5f5f4 no tema claro, olhos #0a0a0a sobre
// blob preto). Ajusta a cor mantendo o matiz ate contraste minimo.
export function parseHexColor(value) {
  const m = /^#?([0-9a-f]{6})$/i.exec(String(value || "").trim());
  if (!m) return null;
  const n = parseInt(m[1], 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}
export function colorLuminance(rgb) {
  const [r, g, b] = rgb.map(v => {
    const c = v / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}
export function contrastRatio(a, b) {
  const la = colorLuminance(a), lb = colorLuminance(b);
  return (Math.max(la, lb) + 0.05) / (Math.min(la, lb) + 0.05);
}
export function ensureContrast(color, background, minRatio = 2.2) {
  const rgb = parseHexColor(color), bg = parseHexColor(background);
  if (!rgb || !bg) return color;
  if (contrastRatio(rgb, bg) >= minRatio) return color;
  // Mistura em direcao ao extremo (preto/branco) que mais contrasta
  // com o fundo, em passos, preservando o matiz o quanto der.
  const alvo = contrastRatio([0, 0, 0], bg) >= contrastRatio([255, 255, 255], bg)
    ? [0, 0, 0] : [255, 255, 255];
  for (let passo = 1; passo <= 20; passo++) {
    const t = passo / 20;
    const mix = rgb.map((v, i) => Math.round(v + (alvo[i] - v) * t));
    if (contrastRatio(mix, bg) >= minRatio || passo === 20)
      return "#" + mix.map(v => v.toString(16).padStart(2, "0")).join("");
  }
  return color;
}
// contraste:fim

function myraDefinition(theme, settings = readMascotSettings()) {
  // Tema atual do body vence o cache: trocar tema e forma/cor no
  // mesmo instante nao pode pintar o mascote com a identidade do
  // tema anterior (branco sobre ilha clara = mascote invisivel).
  const light = (document.body?.dataset.theme || theme) === "light"
    || document.body?.dataset.fundoClaro === "on";
  // Identidade automática: claro = mascote preto, olhos brancos;
  // escuro = mascote branco, olhos pretos. Personalizado preserva
  // exatamente as cores escolhidas, sem ajuste de contraste.
  const personalizada = settings.colorMode === "personalizada";
  // Olhos NUNCA somem: contraste garantido contra o corpo e do corpo
  // contra a ilha (foto: circulo branco sem olhos — cor personalizada
  // dos olhos igual a do corpo; ensureContrast existia mas nao era
  // aplicado aqui). Matiz escolhido preserva-se o quanto der.
  const blobColor = ensureContrast(personalizada ? settings.color
    : (light ? "#111111" : "#f5f5f4"), light ? "#fafafa" : "#070708", 1.6);
  const eyeColor = ensureContrast(personalizada
    ? (settings.eyeColor || "#0a0a0a")
    : (light ? "#ffffff" : "#0a0a0a"), blobColor, 3);
  // Preserva a proporcao de cada forma (antes width/height 360/360
  // apagavam a diferenca entre formas e o mascote "sumia"/virava
  // circulo generico): escala o preset p/ caber em 340 no palco.
  const PRESETS = { round:[220,220], soft:[220,270], compact:[188,220],
    drop:[202,236], wide:[252,210], tall:[196,286], large:[250,300] };
  const [pw, ph] = PRESETS[settings.shape] || PRESETS.round;
  const escala = 340 / Math.max(pw, ph);
  const definition = createDefinition({
    name: "MYRA",
    shape: settings.shape || "round",
    renderMode: "projected-3d",
    width: Math.round(pw * escala),
    height: Math.round(ph * escala),
    color: blobColor,
    eyeColor,
    eyeShape: settings.eyeShape || "capsule",
    stageColor: light ? "#fafafa" : "#070708",
  });
  // Expressão sempre natural pelo estado real: sem seletor
  // manual a travar. Ociosa cicla suave neutra/curiosa/olhar suave;
  // ouvindo/pensando/executando/aprovação/pausada/sucesso/erro/
  // dormindo vêm de MYRA_MASCOT_STATES. defaultExpression antigo
  // guardado é ignorado de propósito.
  definition.animations.idle.steps = [
    { expression: "neutral", holdMs: 4400, transitionMs: 640, easing: "gentle" },
    { expression: "curious", holdMs: 3200, transitionMs: 760, easing: "gentle" },
    { expression: "soft-gaze", holdMs: 3800, transitionMs: 720, easing: "gentle" },
    { expression: "neutral", holdMs: 5100, transitionMs: 720, easing: "gentle" },
  ];
  // Olhos largos/curtos, mas NUNCA fundidos: 52 de largura com gap
  // 60 fazia beaming (escala 1.32), surprised (1.55) e sleepy (1.25)
  // sobrepor os dois olhos num borrao/traco unico (video do utilizador
  // 2026-12-15). 44/76 mantem leitura no tamanho pequeno e deixa
  // folga mesmo na maior escala das expressoes aprovadas abaixo.
  definition.face.eyeWidth = 44;
  definition.face.eyeHeight = 60;
  definition.face.eyeGap = 76;
  definition.face.eyeY = -24;
  // Expressoes aprovadas (sem boca), escalas saudaveis: alegria e
  // surpresa abrem os olhos sem deformar; dormindo sao dois tracos
  // separados, nunca uma linha so a ler como boca.
  const olhos = (expr, sx, sy) => {
    for (const lado of ["left", "right"]) {
      definition.expressions[expr].pose.eyes[lado].scaleX = sx;
      definition.expressions[expr].pose.eyes[lado].scaleY = sy;
    }
  };
  olhos("beaming", 1.12, 1.18);
  olhos("surprised", 1.22, 0.88);
  olhos("sleepy", 0.95, 0.2);
  olhos("sad", 1.0, 0.52);
  // Squash/lift da brincadeira contidos (boing sem deformar).
  definition.expressions.beaming.pose.blob.squash = 0.03;
  definition.expressions.beaming.pose.blob.lift = -3;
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
    // Configuração aplicada neste Orb (salva ou prévia em rascunho):
    // tema/tamanho/sons usam sempre esta, nunca relêem o localStorage
    // por cima de uma prévia ainda não salva.
    this._settings = this._withOverrides(readMascotSettings());
    this._mascot = createMascot(this, {
      definition: myraDefinition(this._theme, this._settings),
      animation: MYRA_MASCOT_STATES[this._state] || "idle",
      onComplete: () => {
        // Sucesso é um salto único; depois volta a ociosa (o cartão de
        // resultado continua visível até ser dispensado).
        if (this._state === "success") this._play("idle");
      },
    });
    this.dataset.ready="1";
    this._transparentStage();
    // Claro/escuro: inverte blob/olhos sem perder estado nem olhar.
    this._themeObserver = new MutationObserver(() => {
      const theme = document.body?.dataset.theme || "dark";
      this._theme = theme;
      this._mascot.setDefinition(myraDefinition(theme, this._settings));
      this._transparentStage();
      this._play(MYRA_MASCOT_STATES[this._state] || "idle");
    });
    if (document.body) {
      this._themeObserver.observe(document.body,
        { attributes: true, attributeFilter: ["data-theme", "data-fundo-claro"] });
    }
    // Só anima o Orb REALMENTE visível (há 7: idle, running, done,
    // erro, 3x configurações). Antes, compacto OU música a tocar
    // fazia resume() em TODOS os Orbs, mesmo escondidos nas views
    // inativas: 7 motores SVG a escrever ~17 atributos/frame a
    // 60fps = ~7.000 mutações DOM/s, sobre o vidro desfocado da
    // capa = widget a piscar/lagado/a tremer (medição headless
    // 2026-12-13; expandido sem música, só 1 Orb: ~1.000/s).
    // O mascote visível continua vivo (dança + olhos): visível é
    // medido no layout real, não assumido pelo modo.
    this._animando = true;
    this._syncVisibility = () => {
      if (!this._mascot) return;
      const r = this.getBoundingClientRect();
      const cs = getComputedStyle(this);
      const visivel = r.width > 0 && r.height > 0
        && cs.display !== "none" && cs.visibility !== "hidden"
        && r.bottom > 0 && r.right > 0
        && r.top < window.innerHeight && r.left < window.innerWidth
        && !!this.closest(".view.active, .view-settings.active");
      if (visivel === this._animando) return;
      this._animando = visivel;
      if (visivel) this._mascot.resume();
      else this._pausar();
    };
    // Pausar de facto: pause() sozinho não para o rAF do motor se
    // o olhar do cursor estiver ativo (lookFollowing mantém o tick
    // vivo); clearLookTarget deixa o olhar assentar e o loop morre.
    this._pausar = () => {
      this._mascot?.pause();
      this._mascot?.clearLookTarget();
    };
    this._visibility = new IntersectionObserver(() => this._syncVisibility());
    this._visibility.observe(this);
    // Troca de view/modo muda quem está visível sem sempre disparar
    // interseção (ex.: settings por cima do idle): reavaliar nesses
    // sinais, sem polling.
    this._viewObserver = new MutationObserver(() => this._syncVisibility());
    const island = document.getElementById("island");
    if (island) this._viewObserver.observe(island,
      { attributes: true, attributeFilter: ["class"], subtree: true });
    if (document.body) this._viewObserver.observe(document.body,
      { attributes: true, attributeFilter: ["data-compact", "data-music-playing"] });
    requestAnimationFrame(() => this._syncVisibility());
    this._applySize();
    this._onSettings = (event) => {
      // Prévia/salvo vêm no detail (rascunho não está no localStorage);
      // sem detail, relê o salvo. Vale p/ todos os Orbs: compacto,
      // completo, executando, concluída, erro e prévia das config.
      this._settings = this._withOverrides(event?.detail?.settings
        ? sanitizeMascotSettings(event.detail.settings)
        : readMascotSettings());
      this._theme = document.body?.dataset.theme || this._theme;
      this._mascot?.setDefinition(myraDefinition(this._theme, this._settings));
      this._transparentStage();
      this._applySize();
      this._play(MYRA_MASCOT_STATES[this._state] || "idle");
    };
    window.addEventListener("myra-mascot-settings", this._onSettings);
    // Brincadeira (video do utilizador 2026-12-15: sem reacao e olhos
    // deformados): tocar aperta (squash saudavel via CSS), soltar
    // alegra, passar perto desperta curiosidade e arrastar inclina
    // de leve. So no idle/sucesso: trabalhando/ouvindo/dormindo a
    // expressao real manda e nada disto interrompe. Sem balao de
    // hover, sem roubar arrastar (main.js arrasta apos mover),
    // duplo clique nem controles.
    const brincavel = () => !this.classList.contains("avatar-settings-preview")
      && (this._state === "idle" || this._state === "success");
    const reagir = (nome, expressao, ms = 900) => {
      this.dataset.react = nome;
      try { this._mascot?.setExpression(expressao); } catch (_) {}
      clearTimeout(this._clickTimeout);
      this._clickTimeout = setTimeout(() => {
        delete this.dataset.react;
        this._play(MYRA_MASCOT_STATES[this._state] || "idle");
      }, ms);
    };
    this.addEventListener("pointerenter", () => {
      if (!brincavel() || this.dataset.react) return;
      reagir("perto", "curious", 1100);
    });
    this.addEventListener("pointerdown", (event) => {
      if (event.button !== 0 || this.classList.contains("avatar-settings-preview")) return;
      this._pressAt = { x: event.clientX, y: event.clientY };
      this.dataset.react = "apertado";
    });
    this.addEventListener("pointermove", (event) => {
      if (!this._pressAt) return;
      const dx = event.clientX - this._pressAt.x;
      const dy = event.clientY - this._pressAt.y;
      if (Math.hypot(dx, dy) > 6) {
        // Arrastando: inclina na direcao, olhos acompanham sem girar.
        this.dataset.react = "arrastando";
        this.style.setProperty("--mascot-tilt",
          `${Math.max(-8, Math.min(8, dx / 6))}deg`);
        this._mascot?.setLookTarget({
          x: Math.max(-0.55, Math.min(0.55, dx / 90)),
          y: Math.max(-0.4, Math.min(0.4, dy / 90)),
        });
      }
    });
    const soltar = () => {
      this._pressAt = null;
      this.style.removeProperty("--mascot-tilt");
      if (this.dataset.react === "apertado"
          || this.dataset.react === "arrastando")
        delete this.dataset.react;
    };
    this.addEventListener("pointerup", soltar);
    this.addEventListener("pointercancel", soltar);
    this.addEventListener("click", (event) => {
      if (!brincavel()) return;
      // Clique que foi arrastar nao vira brincadeira.
      if (Date.now() - (window.__myraOrbDraggedAt || 0) < 450) return;
      const rect = this.getBoundingClientRect();
      const x = rect.width ? ((event.clientX - rect.left) / rect.width) * 2 - 1 : 0;
      const y = rect.height ? ((event.clientY - rect.top) / rect.height) * 2 - 1 : 0;
      this._mascot?.setLookTarget({
        x: Math.max(-0.55, Math.min(0.55, x)),
        y: Math.max(-0.4, Math.min(0.4, y)),
      });
      reagir("toque", "beaming", 950);
      if (this._settings?.sounds) window.playSound?.("pop");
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

  _withOverrides(settings) {
    // Overrides por elemento (previa/matriz): data-shape/data-size/
    // data-eye-shape vencem o salvo so neste Orb.
    const out = { ...settings };
    if (this.dataset.shape) out.shape = this.dataset.shape;
    if (this.dataset.size) out.size = this.dataset.size;
    if (this.dataset.eyeShape) out.eyeShape = this.dataset.eyeShape;
    return sanitizeMascotSettings(out);
  }

  _applySize() {
    const scale = { pequeno: 0.8, normal: 1, grande: 1.35 }[
      this._settings?.size] || 1;
    this.style.setProperty("--mascot-scale", String(scale));
    this.closest(".mascot")?.style.setProperty("--mascot-scale", String(scale));
  }

  disconnectedCallback() {
    this._themeObserver?.disconnect();
    if (this._onSettings) {
      window.removeEventListener("myra-mascot-settings", this._onSettings);
    }
    this._visibility?.disconnect();
    this._viewObserver?.disconnect();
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
    // play()/setDefinition() ressuscitam o loop mesmo escondido
    // (tema, prévia de configurações, troca de estado): Orb não
    // visível volta a pausar logo a seguir, com a animação certa
    // já registada p/ quando aparecer.
    if (this._animando === false) this._pausar?.();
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
    // setLookTarget também ressuscita o rAF: escondido, ignora.
    if (!this._mascot || this._animando === false) return;
    // Teto 0.65: olhar extremo + yaw da expressao deformava o
    // rosto (olhos a fugir/fundir). Segue o mouse, sem exagerar.
    const norm = (v) => Math.max(-0.65, Math.min(0.65, v / 420));
    this._mascot.setLookTarget({ x: norm(dx), y: norm(dy) });
  }

  clearLook() { this._mascot?.clearLookTarget(); }
  get mascotState() { return this._state; }
}

if (!customElements.get("myra-orb")) {
  customElements.define("myra-orb", MyraOrb);
}
window.MyraMascot = { states: MYRA_MASCOT_STATES, readSettings: readMascotSettings, sanitizeSettings: sanitizeMascotSettings, defaults: MASCOT_DEFAULTS, settingsKey: MASCOT_SETTINGS_KEY, ensureContrast, contrastRatio };
