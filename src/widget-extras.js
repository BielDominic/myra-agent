// Extras do widget (aprovados): drop na ilha, captura de área, letra,
// timer/lembrete, não perturbe, pomodoro, menu direito, progresso de
// download e encostar na borda (metade escondido, hover revela).
(function () {
  const island = document.getElementById('island');
  if (!island) return;
  const api = (path, opts) => {
    const url = 'http://127.0.0.1:8000' + path;
    const req = window.myraAuthFetch ? window.myraAuthFetch(url, opts) : fetch(url, opts);
    return req.then(r => r.json()).catch(() => ({ status: 'erro', result: 'backend desligado' }));
  };
  const dnd = () => localStorage.getItem('myra-dnd') === 'on';
  const avisar = (texto) => {
    const notice = document.getElementById('mascot-notice');
    if (notice && !dnd()) { notice.hidden = false; notice.title = texto; }
    const el = document.getElementById('extras-status');
    if (el) el.textContent = texto;
    if (!dnd()) { try { new AudioContext().resume(); } catch (_) {} }
  };

  const panel = document.createElement('div');
  panel.id = 'widget-extras';
  panel.hidden = true;
  panel.innerHTML =
    '<div class="extras-head"><strong>Extras <small id="extras-versao"></small></strong>' +
    '<button type="button" id="extras-fechar" aria-label="Fechar">×</button></div>' +
    '<div class="extras-grid">' +
    '<button type="button" data-extra="letra">Letra da música</button>' +
    '<button type="button" data-extra="captura">Capturar área</button>' +
    '<button type="button" data-extra="timer">Timer</button>' +
    '<button type="button" data-extra="pomodoro">Foco 25 min</button>' +
    '<button type="button" data-extra="dnd">Não perturbe</button>' +
    '<button type="button" data-extra="download">Baixar arquivo</button>' +
    '<button type="button" data-extra="borda">Encostar na borda</button>' +
    '<button type="button" data-extra="atalho">Atalhos</button>' +
    '</div>' +
    '<p id="extras-status" role="status"></p>' +
    '<div id="extras-progress" hidden><i></i></div>' +
    '<div id="extras-mapa" hidden><i></i></div>' +
    '<pre id="extras-letra" hidden></pre>';
  (document.querySelector('.view-idle') || island).append(panel);
  const status = panel.querySelector('#extras-status');
  const abrir = () => {
    panel.hidden = false;
    if (window.myraSetCompact) window.myraSetCompact(false);
    document.body.dataset.compact = 'off';
    // Janela cresce junto (compacto 56x56 cortava o painel/menu).
    window.dispatchEvent(new CustomEvent('myra-extras-open'));
    requestAnimationFrame(() => window.myraSyncWidgetSize?.());
    panel.querySelector('[data-extra]')?.focus();
  };
  const fechar = () => { panel.hidden = true; requestAnimationFrame(() => window.myraSyncWidgetSize?.()); };
  document.getElementById('btn-extras')?.addEventListener('click', (e) => {
    e.stopPropagation();
    if (panel.hidden) abrir(); else fechar();
  });
  document.getElementById('btn-open-extras')?.addEventListener('click', () => {
    document.getElementById('btn-back-settings')?.click();
    abrir();
  });
  panel.querySelector('#extras-fechar').addEventListener('click', fechar);
  window.myraWidgetExtras = { abrir,
    acao: (nome) => { abrir();
      panel.querySelector('[data-extra="' + nome + '"]')?.click(); } };

  // Menu direito: item Extras e do menu do main.js (sem corrida).


  let timerId = null, pomodoroId = null;
  const agendar = (minutos, rotulo, fim) => {
    if (window.myraTimer) { window.myraTimer.start(minutos * 60, rotulo, fim); status.textContent = rotulo + ' no relógio do widget.'; return; }
    const alvo = Date.now() + minutos * 60000;
    localStorage.setItem('myra-timer', JSON.stringify({ alvo, rotulo }));
    const tick = () => {
      const resta = Math.max(0, alvo - Date.now());
      status.textContent = rotulo + ': ' +
        Math.floor(resta / 60000) + ':' +
        String(Math.floor(resta % 60000 / 1000)).padStart(2, '0');
      if (resta <= 0) { clearInterval(timerId); fim(); }
    };
    clearInterval(timerId); tick(); timerId = setInterval(tick, 1000);
  };

  let encostado = false;
  async function encostarBorda() {
    const win = window.__TAURI__?.window?.getCurrentWindow?.();
    if (!win) { status.textContent = 'Encostar na borda funciona no app instalado.'; return; }
    try {
      const size = await win.outerSize();
      const pos = await win.outerPosition();
      const screenW = window.screen.availWidth * (window.devicePixelRatio || 1);
      if (!encostado) {
        localStorage.setItem('myra-borda-pos', JSON.stringify(pos));
        const PP = window.__TAURI__.window.PhysicalPosition;
        await win.setPosition(new PP(Math.round(screenW - size.width / 2), pos.y));
        encostado = true;
        status.textContent = 'Encostado na borda — passe o mouse para revelar.';
      } else {
        const salvo = JSON.parse(localStorage.getItem('myra-borda-pos') || 'null');
        const PP = window.__TAURI__.window.PhysicalPosition;
        if (salvo) await win.setPosition(new PP(salvo.x, salvo.y));
        encostado = false;
        status.textContent = 'Widget de volta à posição anterior.';
      }
    } catch (err) { status.textContent = 'Não consegui encostar: ' + err.message; }
  }
  island.addEventListener('mouseenter', async () => {
    if (!encostado) return;
    const win = window.__TAURI__?.window?.getCurrentWindow?.();
    const PP = window.__TAURI__?.window?.PhysicalPosition;
    if (!win || !PP) return;
    const size = await win.outerSize(); const pos = await win.outerPosition();
    const screenW = window.screen.availWidth * (window.devicePixelRatio || 1);
    await win.setPosition(new PP(Math.round(screenW - size.width), pos.y));
  });
  island.addEventListener('mouseleave', async () => {
    if (!encostado) return;
    const win = window.__TAURI__?.window?.getCurrentWindow?.();
    const PP = window.__TAURI__?.window?.PhysicalPosition;
    if (!win || !PP) return;
    const size = await win.outerSize(); const pos = await win.outerPosition();
    const screenW = window.screen.availWidth * (window.devicePixelRatio || 1);
    await win.setPosition(new PP(Math.round(screenW - size.width / 2), pos.y));
  });

  panel.addEventListener('click', async (e) => {
    const acao = e.target.dataset?.extra;
    if (!acao) return;
    if (acao === 'dnd') {
      const novo = !dnd();
      localStorage.setItem('myra-dnd', novo ? 'on' : 'off');
      document.body.dataset.dnd = novo ? 'on' : 'off';
      e.target.textContent = novo ? 'Não perturbe: ligado' : 'Não perturbe';
      e.target.setAttribute('aria-pressed', novo ? 'true' : 'false');
      status.textContent = novo
        ? 'Não perturbe ligado: mascote dormindo, avisos e sons pausados.'
        : 'Não perturbe desligado.';
    } else if (acao === 'timer') {
      const resp = await window.myraPrompt?.('Timer em minutos (ex.: 10)');
      const min = parseFloat(String(resp || '').replace(',', '.'));
      if (min > 0) agendar(min, 'Timer', () => avisar('Timer terminou!'));
    } else if (acao === 'pomodoro') {
      agendar(25, 'Foco', () => {
        avisar('Foco concluído! Pausa de 5 minutos.');
        agendar(5, 'Pausa', () => avisar('Pausa terminou. Bora focar?'));
      });
    } else if (acao === 'letra') {
      const titulo = document.querySelector('.music-track-title')?.textContent || '';
      const artista = document.querySelector('.music-track-artist')?.textContent || '';
      if (!titulo.trim()) { status.textContent = 'Toque uma música primeiro; a letra aparece aqui.'; return; }
      status.textContent = 'Buscando a letra…';
      const r = await api('/widget/lyrics?titulo=' + encodeURIComponent(titulo) +
        '&artista=' + encodeURIComponent(artista.split('·')[0].trim()));
      const pre = panel.querySelector('#extras-letra');
      if (r.status === 'ok') {
        pre.hidden = false; pre.textContent = r.letra;
        status.textContent = r.titulo + ' — ' + r.artista;
      } else status.textContent = r.result || 'Letra não encontrada.';
    } else if (acao === 'captura') {
      const mapa = panel.querySelector('#extras-mapa');
      mapa.hidden = false;
      status.textContent = 'Arraste no mini-mapa para escolher a área da tela.';
      let inicio = null;
      mapa.onpointerdown = (ev) => {
        const r = mapa.getBoundingClientRect();
        inicio = { x: (ev.clientX - r.left) / r.width,
                   y: (ev.clientY - r.top) / r.height };
        mapa.setPointerCapture(ev.pointerId);
      };
      mapa.onpointermove = (ev) => {
        if (!inicio) return;
        const r = mapa.getBoundingClientRect();
        const x2 = (ev.clientX - r.left) / r.width;
        const y2 = (ev.clientY - r.top) / r.height;
        const sel = mapa.querySelector('i');
        sel.style.left = Math.min(inicio.x, x2) * 100 + '%';
        sel.style.top = Math.min(inicio.y, y2) * 100 + '%';
        sel.style.width = Math.abs(x2 - inicio.x) * 100 + '%';
        sel.style.height = Math.abs(y2 - inicio.y) * 100 + '%';
      };
      mapa.onpointerup = async (ev) => {
        if (!inicio) return;
        const r = mapa.getBoundingClientRect();
        const x2 = (ev.clientX - r.left) / r.width;
        const y2 = (ev.clientY - r.top) / r.height;
        const area = { x: Math.min(inicio.x, x2), y: Math.min(inicio.y, y2),
          w: Math.abs(x2 - inicio.x), h: Math.abs(y2 - inicio.y) };
        inicio = null; mapa.hidden = true;
        if (area.w < 0.02 || area.h < 0.02) {
          status.textContent = 'Área muito pequena; tente de novo.'; return;
        }
        status.textContent = 'Capturando a área escolhida…';
        const resp = await api('/widget/capture-area', { method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(area) });
        status.textContent = resp.result || 'Captura feita.';
        if (resp.status === 'ok' && window.myraRunObjective) {
          status.textContent = 'Área capturada. Perguntando à Myra o que há nela…';
          window.myraRunObjective('Olhe a captura de área que acabei de fazer (' +
            (resp.path || '') + ') e me diga o que há nela e se há algum erro para corrigir.');
        }
      };
    } else if (acao === 'download') {
      const url = await window.myraPrompt?.('Link direto do arquivo para baixar');
      if (!url) return;
      const r = await api('/widget/download', { method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ url }) });
      if (r.status !== 'ok') { status.textContent = r.result; return; }
      const bar = panel.querySelector('#extras-progress');
      bar.hidden = false;
      const poll = setInterval(async () => {
        const s = await api('/widget/download/' + r.job.id);
        const job = s.job || {};
        bar.querySelector('i').style.width = (job.progresso || 0) + '%';
        status.textContent = job.nome + ' — ' + (job.progresso || 0) + '%';
        if (job.estado === 'concluido') {
          clearInterval(poll);
          status.textContent = 'Baixar arquivo concluído: ' + job.caminho;
        } else if (job.estado === 'falhou') {
          clearInterval(poll);
          status.textContent = 'Download falhou: ' + job.erro;
        }
      }, 700);
    } else if (acao === 'borda') {
      encostarBorda();
    } else if (acao === 'atalho') {
      status.textContent = 'Ctrl+Shift+M alterna compacto/expandido. ' +
        'Ctrl+Shift+Espaço abre a pergunta rápida de qualquer app (app instalado).';
      document.getElementById('quick-ask-input')?.focus();
    }
  });
  if (dnd()) document.body.dataset.dnd = 'on';
  api('/update/status').then((d) => {
    const v = d.current_version || localStorage.getItem('myra-known-version');
    const el = document.getElementById('extras-versao');
    if (el && v) el.textContent = '· MYRA v' + v;
    document.title = 'MYRA' + (v ? ' v' + v : '');
  });
  // Atalho global (Tauri): Ctrl+Shift+M alterna, Ctrl+Shift+Espaço pergunta.
  window.__TAURI__?.event?.listen?.('myra-global-shortcut', (ev) => {
    const nome = String(ev.payload || '').toLowerCase();
    if (nome.includes('space')) {
      abrir();
      document.getElementById('quick-ask-input')?.focus();
    } else {
      const expandir = document.body.dataset.compact === 'on';
      if (window.myraSetCompact) window.myraSetCompact(!expandir);
      else document.body.dataset.compact = expandir ? 'off' : 'on';
    }
  });
})();
