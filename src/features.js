// ============================================================
// MYRA Widget - features.js CONSOLIDADO
// Popover + Tema + Som + Compacto + DND + Fixar + Cor +
// Opacidade + Particulas + Confete + VRAM + Cursor tracking
// ============================================================

const _invoke = window.__TAURI__.core.invoke;

// ---------- Estado ----------
const state = {
    theme:   localStorage.getItem('myra-theme') === 'light' ? 'light' : 'dark',
    sound:   localStorage.getItem('myra-sound')   !== 'off',
    compact: localStorage.getItem('myra-compact') === 'on',
    dnd:     localStorage.getItem('myra-dnd')     === 'on',
    onTop:   localStorage.getItem('myra-ontop')   !== 'off',
    gpuMonitor: localStorage.getItem('myra-gpu-monitor') !== 'off',
};

// ---------- Tamanhos ----------
const SZ = {
    idle:     { w: 540, h: 210 },
    compact:  { w: 340, h: 64 }, 'compact-no-clock': { w: 340, h: 64 }, 'compact-hover': { w: 340, h: 106 }, 'idle-history': { w: 540, h: 500 },
    'compact-playing': { w: 356, h: 58 }, 'compact-playing-more': { w: 356, h: 98 },
    settings: { w: 540, h: 700 },
    card:     { w: 340, h: 340 },
};

async function applyWindowSize(mode) {
    // Resumo diario aberto e dono da janela (main.js): nenhum resize
    // daqui encolhe por cima do cartao.
    if (window.myraBriefingAberto && window.myraBriefingAberto()) return;
    const compact = document.body.dataset.compact === 'on';
    let s;
    if (mode === 'idle')          s = compact ? (document.body.dataset.musicPlayerVisible === 'on' ? SZ['compact-playing'] : document.body.dataset.showClock === 'off' ? SZ['compact-no-clock'] : SZ.compact) : (document.body.dataset.history === 'on' ? SZ['idle-history'] : SZ.idle);
    else if (mode === 'settings') s = SZ.settings;
    else                          s = SZ.card;
    const size = mode === 'idle' ? (compact ? (document.body.dataset.musicPlayerVisible === 'on' ? 'compact-playing' : document.body.dataset.showClock === 'off' ? 'compact-no-clock' : 'compact') : (document.body.dataset.history === 'on' ? null : 'idle'))
        : mode === 'settings' ? null
        : (document.body.dataset.runningMode === 'pill' ? 'pill' : 'running');
    // Expandido: altura pelo conteudo real (main.js mede e pede o
    // resize); tamanho fixo aqui cortava a ultima fileira do player.
    // Compacto tambem: largura dinamica por estado (main.js mede);
    // set_widget_size fixo cortava "Pensando" e sumia a engrenagem.
    if (mode === 'idle' && window.myraSyncWidgetSize) {
        window.myraSyncWidgetSize(); return;
    }
    // Cartao (running/done/error): NUNCA o fixo antigo 340x340 —
    // o completo opcao 5 e 540 e o passo executando cortava a
    // meio. main.js mede o conteudo e espera a janela confirmar.
    if (mode === 'card' && typeof setWindowSize === 'function') {
        const island = document.getElementById('island');
        const st = island?.classList.contains('done') ? 'done'
            : island?.classList.contains('error') ? 'error' : 'running';
        void setWindowSize(st); return;
    }
    // Sem atraso: pedido atrasado com modo antigo encolhia a janela
    // por cima do modo novo e cortava o conteúdo da pílula.
    const request = size
        ? _invoke('set_widget_size', { size })
        : _invoke('resize_window', { width: s.w, height: s.h });
    request.catch(e => console.warn('[RESIZE]', e));
}

// ---------- Tema ----------
function applyTheme() {
    document.body.dataset.theme = state.theme;
    const btn = document.getElementById('btn-theme');
    if (btn) btn.classList.toggle('active', state.theme === 'light');
    if (btn) btn.textContent = state.theme === 'light' ? 'Tema claro' : 'Tema escuro';
}

// ---------- Compacto ----------
window.myraSetCompact = function(on) {
    state.compact = !!on;
    localStorage.setItem('myra-compact', state.compact ? 'on' : 'off');
    applyCompact();
};
function applyCompact() {
    document.body.dataset.compact = state.compact ? 'on' : 'off';
    const btn = document.getElementById('btn-compact');
    if (btn) btn.classList.toggle('active', state.compact);
    if (btn) btn.textContent = state.compact ? 'Ativado' : 'Desativado';
}

// ---------- DND ----------
function applyDnd() {
    const btn = document.getElementById('btn-dnd');
    if (btn) btn.classList.toggle('active', state.dnd);
    if (btn) btn.textContent = state.dnd ? 'Ativado' : 'Desativado';
}

// ---------- Sempre no topo ----------
async function applyOnTop() {
    const btn = document.getElementById('btn-top');
    // A posicao fixa e controlada pelo botao de trava no main.js.
    try {
        await _invoke('toggle_always_on_top', { onTop: state.onTop });
    } catch (e) { /* silencio */ }
}

// ---------- Sons ----------
let audioCtx = null;
function playSound(kind) {
    if (!state.sound || state.dnd) return;
    try {
        if (!audioCtx) audioCtx = new (window.AudioContext || window.webkitAudioContext)();
        const now = audioCtx.currentTime;
        const notes = {
            pop:   [{ f: 660, t: 0.00, d: 0.10 }],
            chime: [{ f: 523, t: 0.00, d: 0.15 }, { f: 784, t: 0.12, d: 0.20 }],
            error: [{ f: 220, t: 0.00, d: 0.20 }, { f: 165, t: 0.15, d: 0.25 }],
        }[kind] || [];
        notes.forEach(n => {
            const osc = audioCtx.createOscillator();
            const gain = audioCtx.createGain();
            osc.type = 'sine';
            osc.frequency.value = n.f;
            gain.gain.setValueAtTime(0.0001, now + n.t);
            gain.gain.exponentialRampToValueAtTime(0.15, now + n.t + 0.01);
            gain.gain.exponentialRampToValueAtTime(0.0001, now + n.t + n.d);
            osc.connect(gain); gain.connect(audioCtx.destination);
            osc.start(now + n.t);
            osc.stop(now + n.t + n.d + 0.02);
        });
    } catch (e) { /* silencio */ }
}

// ---------- Confete ----------
function fireConfetti() {
    if (state.dnd) return;
    const layer = document.getElementById('confetti-layer');
    if (!layer) return;
    const colors = ['#ffffff', '#d4d4d4', '#a3a3a3', '#737373', '#e5e5e5', '#525252'];
    for (let i = 0; i < 40; i++) {
        const p = document.createElement('div');
        p.className = 'confetti-piece';
        p.style.left = Math.random() * 100 + '%';
        p.style.top  = '-10px';
        p.style.background = colors[i % colors.length];
        p.style.animationDuration = (1.2 + Math.random() * 1.2) + 's';
        p.style.animationDelay = (Math.random() * 0.3) + 's';
        p.style.transform = 'rotate(' + (Math.random()*360) + 'deg)';
        layer.appendChild(p);
        setTimeout(() => p.remove(), 3000);
    }
}

// ---------- Particulas ----------
const particles = {
    canvas: null, ctx: null, list: [],
    init() {
        this.canvas = document.getElementById('particles');
        if (!this.canvas) return;
        this.ctx = this.canvas.getContext('2d');
        this.resize();
        window.addEventListener('resize', () => this.resize());
        // Sem loop perpétuo: o rAF só corre enquanto há partículas.
        // Antes clearRect da janela inteira a 60fps para sempre,
        // mesmo com a lista vazia, forçava recomposição contínua da
        // janela transparente sobre o vidro da capa (flicker/lag).
    },
    resize() {
        if (!this.canvas) return;
        this.canvas.width  = window.innerWidth;
        this.canvas.height = window.innerHeight;
    },
    burst() {
        if (state.dnd || !this.ctx) return;
        const estavaParado = this.list.length === 0;
        const cx = window.innerWidth / 2;
        const cy = window.innerHeight / 2;
        for (let i = 0; i < 30; i++) {
            const a = (Math.PI * 2 * i) / 30;
            const sp = 1.5 + Math.random() * 2.5;
            this.list.push({
                x: cx, y: cy,
                vx: Math.cos(a) * sp,
                vy: Math.sin(a) * sp,
                life: 1.0,
                color: '#e5e5e5',
            });
        }
        if (estavaParado) requestAnimationFrame(() => this.loop());
    },
    loop() {
        if (!this.ctx) return;
        const { ctx, canvas } = this;
        ctx.clearRect(0, 0, canvas.width, canvas.height);
        for (let i = this.list.length - 1; i >= 0; i--) {
            const p = this.list[i];
            p.x += p.vx; p.y += p.vy; p.vy += 0.08;
            p.life -= 0.02;
            if (p.life <= 0) { this.list.splice(i, 1); continue; }
            ctx.globalAlpha = p.life;
            ctx.fillStyle = p.color;
            ctx.beginPath();
            ctx.arc(p.x, p.y, 2.5, 0, Math.PI * 2);
            ctx.fill();
        }
        ctx.globalAlpha = 1;
        // Última partícula morreu: limpa uma vez e para o loop.
        if (this.list.length) requestAnimationFrame(() => this.loop());
        else ctx.clearRect(0, 0, canvas.width, canvas.height);
    }
};

// ---------- VRAM ----------
function applyGpuMonitor() {
    const badge = document.getElementById('gpu-badge');
    const btn = document.getElementById('btn-gpu-monitor');
    if (badge) badge.hidden = !state.gpuMonitor;
    if (btn) {
        btn.textContent = state.gpuMonitor ? 'Ativado' : 'Desativado';
        btn.classList.toggle('active', state.gpuMonitor);
    }
}
async function pollGpu() {
    if (!state.gpuMonitor) return;
    try {
        const info = await _invoke('get_gpu_info');
        if (!info || !info.ok) return;
        const txt = document.getElementById('gpu-text');
        const fill = document.getElementById('gpu-fill');
        if (txt)  txt.textContent = info.used + '/' + info.total + ' MB';
        if (fill) fill.style.width = Math.min(100, (info.used / info.total) * 100) + '%';
    } catch (e) { /* silencio */ }
}

// Cursor global (olhos do Orb): fonte única em main.js
// (pollGlobalCursor, 55ms). Havia um segundo polling idêntico aqui
// a 60ms: ~35 IPC/s duplicados a alimentar o mesmo olhar.

// ---------- Hooks ----------
window.myraOnDone = function() {
    playSound('chime');
    fireConfetti();
    particles.burst();
    // Sem resize fixo 440x340: lutava com a altura medida da
    // resposta (janela a oscilar e texto cortado). Quem manda no
    // tamanho é a medição do conteúdo em main.js.
    setTimeout(() => window.myraSyncWidgetSize?.(), 350);
};
window.myraOnError = function() {
    playSound('error');
    // Sem resize fixo 440x340: lutava com a altura medida da
    // resposta (janela a oscilar e texto cortado). Quem manda no
    // tamanho é a medição do conteúdo em main.js.
    setTimeout(() => window.myraSyncWidgetSize?.(), 350);
};

// ---------- Abrir/fechar settings ----------
function myraSettingsScope(scope, panel) {
    const content = document.querySelector('.settings-content');
    if (!content) return;
    content.dataset.settingsScope = scope;
    document.querySelectorAll('.settings-scope').forEach((b) => {
        const active = b.dataset.settingsScope === scope;
        b.classList.toggle('active', active);
        b.setAttribute('aria-selected', String(active));
    });
    const sub = document.getElementById('settings-subtitle');
    if (sub) sub.textContent = scope === 'widget'
        ? 'Só o widget: mascote, tamanho e sons'
        : 'Plataforma: plugins, conectores, voz, dados e mais';
    try { localStorage.setItem('myra-settings-scope', scope); } catch (_) {}
    if (scope === 'plataforma' && panel && window.myraShowPanel) window.myraShowPanel(panel);
}
window.myraSettingsScope = myraSettingsScope;
window.myraOpenPlatform = (panel) => { openSettings(); myraSettingsScope('plataforma', panel || 'biblioteca'); };
document.querySelectorAll('.settings-scope').forEach((b) =>
    b.addEventListener('click', (e) => { e.stopPropagation(); myraSettingsScope(b.dataset.settingsScope); }));

function openSettings() {
    const island = document.getElementById('island');
    if (!island) return;
    island.dataset.prevState = island.classList.contains('idle') ? 'idle' :
                               island.classList.contains('running') ? 'running' :
                               island.classList.contains('done') ? 'done' : 'error';
    island.classList.remove('idle','running','done','error');
    island.classList.add('settings');
    document.querySelectorAll('.view').forEach(v => v.classList.remove('active'));
    const v = document.querySelector('.view-settings');
    if (v) v.classList.add('active');
    applyWindowSize('settings');
    myraSettingsScope('widget');
    playSound('pop');
}

function closeSettings() {
    const island = document.getElementById('island');
    if (!island) return;
    const prev = island.dataset.prevState || 'idle';
    island.classList.remove('settings');
    island.classList.add(prev);
    document.querySelectorAll('.view').forEach(v => v.classList.remove('active'));
    const v = document.querySelector('.view-' + prev);
    if (v) v.classList.add('active');
    if (typeof setWindowSize === 'function') setWindowSize(prev);
    else applyWindowSize(prev === 'idle' ? 'idle' : 'card');
    // Voltar das configuracoes reaplica tema/fundo/capa guardados e
    // descarrega a sincronizacao pendente: nada de cores perdidas
    // nem cabecalho incompleto depois do voltar.
    applyTheme();
    if (window.myraFundo?.reaplicar) window.myraFundo.reaplicar();
    if (window.myraWidgetSettingsSync?.flush) window.myraWidgetSettingsSync.flush();
    window.dispatchEvent(new Event('myra-settings-closed'));
}

// ---------- Binds ----------
function bindButtons() {
    // Engrenagem -> abre settings
    document.getElementById('btn-open-settings')?.addEventListener('click', (e) => {
        e.stopPropagation();
        openSettings();
    });

    // Botao voltar -> fecha settings
    document.getElementById('btn-back-settings')?.addEventListener('click', (e) => {
        e.stopPropagation();
        closeSettings();
    });

    // Sem fechar pelo widget: só o toggle da plataforma oculta/ativa.

    // Tema
    document.getElementById('btn-theme')?.addEventListener('click', (e) => {
        e.stopPropagation();
        state.theme = state.theme === 'dark' ? 'light' : 'dark';
        localStorage.setItem('myra-theme', state.theme);
        applyTheme(); playSound('pop');
    });

    // Som
    document.getElementById('btn-sound')?.addEventListener('click', (e) => {
        e.stopPropagation();
        state.sound = !state.sound;
        localStorage.setItem('myra-sound', state.sound ? 'on' : 'off');
        const b = document.getElementById('btn-sound');
        if (b) {
            b.classList.toggle('active', state.sound);
            b.textContent = state.sound ? 'Ativado' : 'Desativado';
        }
        if (state.sound) playSound('pop');
    });

    // Compacto
    document.getElementById('btn-compact')?.addEventListener('click', (e) => {
        e.stopPropagation();
        state.compact = !state.compact;
        localStorage.setItem('myra-compact', state.compact ? 'on' : 'off');
        applyCompact(); playSound('pop');
    });

    // Widget: abertura automática (padrão ligada) + ocultar sem fechar backend
    const autostartBtn = document.getElementById('btn-widget-autostart');
    const paintAutostart = () => {
        const on = localStorage.getItem('myra-widget-autostart') !== 'off';
        if (autostartBtn) { autostartBtn.classList.toggle('active', on); autostartBtn.textContent = on ? 'Ativado' : 'Desativado'; }
        return on;
    };
    paintAutostart();
    autostartBtn?.addEventListener('click', async (e) => {
        e.stopPropagation();
        const on = localStorage.getItem('myra-widget-autostart') === 'off';
        localStorage.setItem('myra-widget-autostart', on ? 'on' : 'off');
        paintAutostart(); playSound('pop');
        try {
            await window.myraAuthFetch('http://127.0.0.1:8000/widget/preferences', {
                method: 'POST', headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ widget_autostart: on }) });
        } catch (_) { /* backend desligado: vale o localStorage */ }
    });

    // Monitor de GPU
    document.getElementById('btn-gpu-monitor')?.addEventListener('click', (e) => {
        e.stopPropagation();
        state.gpuMonitor = !state.gpuMonitor;
        localStorage.setItem('myra-gpu-monitor', state.gpuMonitor ? 'on' : 'off');
        applyGpuMonitor();
        if (state.gpuMonitor) pollGpu();
    });

    // DND
    document.getElementById('btn-dnd')?.addEventListener('click', (e) => {
        e.stopPropagation();
        state.dnd = !state.dnd;
        localStorage.setItem('myra-dnd', state.dnd ? 'on' : 'off');
        applyDnd(); playSound('pop');
    });

}

// ---------- Opacidade ----------
function setupOpacity() {
    const el = document.getElementById('opacity');
    const island = document.getElementById('island');
    if (!el || !island) return;
    const saved = String(Math.max(85, Math.min(100, Number(localStorage.getItem('myra-opacity')) || 100)));
    const opacityValue = document.getElementById('opacity-value');
    el.value = saved;
    island.style.opacity = saved / 100;
    if (opacityValue) opacityValue.textContent = saved + '%';
    el.addEventListener('input', () => {
        island.style.opacity = Math.max(85, Math.min(100, Number(el.value) || 100)) / 100;
        localStorage.setItem('myra-opacity', el.value);
        if (opacityValue) opacityValue.textContent = el.value + '%';
    });
}

// ---------- Resize hook ----------
window.__myraResize = function(mode) {
    if (mode) applyWindowSize(mode);
    else {
        const island = document.getElementById('island');
        if (!island) return;
        if (island.classList.contains('settings')) applyWindowSize('settings');
        else if (island.classList.contains('idle')) applyWindowSize('idle');
        else applyWindowSize('card');
    }
};

// ---------- Init ----------
window.addEventListener('DOMContentLoaded', () => {
    applyTheme();
    applyCompact();
    applyDnd();
    applyOnTop();
    applyGpuMonitor();
    bindButtons();
    setupOpacity();
    particles.init();

    const sb = document.getElementById('btn-sound');
    if (sb) {
        sb.classList.toggle('active', state.sound);
        sb.textContent = state.sound ? 'Ativado' : 'Desativado';
    }

    setTimeout(() => applyWindowSize('idle'), 200);

    // VRAM a cada 30s
    pollGpu();
    setInterval(pollGpu, 30000);

});