// Modal da Myra: substitui alert/confirm/prompt nativos (tauri.localhost
// says...) por diálogo premium preto/branco com a logo, PT/EN, linguagem
// simples, progresso e erro com como corrigir. Sem dependências.
(function () {
  const en = () => (localStorage.getItem('myra-lang') || 'pt').startsWith('en');
  const L = (pt, enText) => (en() ? enText : pt);
  let aberto = null;

  function fechar(valor) {
    if (!aberto) return;
    const { overlay, resolve } = aberto;
    aberto = null;
    overlay.remove();
    resolve(valor);
  }

  function abrir({ titulo, mensagem, detalhes, confirmar, cancelar,
                   entrada, valorInicial, progresso, checkbox }) {
    if (aberto) fechar(entrada ? null : false);
    return new Promise((resolve) => {
      const overlay = document.createElement('div');
      overlay.className = 'myra-modal-overlay';
      overlay.innerHTML =
        '<div class="myra-modal" role="dialog" aria-modal="true">' +
        '<div class="myra-modal-head"><img src="assets/myra-logo.png" onerror="this.onerror=null;this.src=\'assets/myra-logo.svg\'" alt="MYRA">' +
        '<strong></strong></div><p class="myra-modal-msg"></p>' +
        '<ul class="myra-modal-detalhes" hidden></ul>' +
        (entrada ? '<input class="myra-modal-input" type="text">' : '') +
        (checkbox ? '<label class="myra-modal-check"><input type="checkbox"> <span></span></label>' : '') +
        (progresso ? '<div class="myra-modal-progress"><i></i></div>' +
          '<p class="myra-modal-progress-label" role="status"></p>' : '') +
        '<div class="myra-modal-actions">' +
        (cancelar ? '<button type="button" class="myra-modal-btn ghost"></button>' : '') +
        '<button type="button" class="myra-modal-btn primary"></button></div></div>';
      overlay.querySelector('strong').textContent = titulo || 'MYRA';
      overlay.querySelector('.myra-modal-msg').textContent = mensagem || '';
      const lista = overlay.querySelector('.myra-modal-detalhes');
      if (detalhes && detalhes.length) {
        lista.hidden = false;
        detalhes.forEach((d) => {
          const li = document.createElement('li');
          li.textContent = d; lista.appendChild(li);
        });
      }
      const check = overlay.querySelector('.myra-modal-check input');
      if (check) overlay.querySelector('.myra-modal-check span').textContent = checkbox;
      const input = overlay.querySelector('.myra-modal-input');
      if (input) { input.value = valorInicial || ''; input.placeholder = entrada; }
      const btnOk = overlay.querySelector('.primary');
      const btnCancel = overlay.querySelector('.ghost');
      btnOk.textContent = confirmar || L('Entendido', 'Got it');
      if (btnCancel) btnCancel.textContent = cancelar;
      const valor = () => (entrada ? input.value : checkbox ? { confirmado: true, checkbox: Boolean(check?.checked) } : true);
      btnOk.addEventListener('click', () => fechar(valor()));
      btnCancel?.addEventListener('click', () => fechar(entrada ? null : false));
      overlay.addEventListener('click', (e) => {
        if (e.target === overlay && !progresso) fechar(entrada ? null : false);
      });
      overlay.addEventListener('keydown', (e) => {
        if (e.key === 'Escape' && !progresso) fechar(entrada ? null : false);
        if (e.key === 'Enter' && entrada) fechar(valor());
      });
      document.body.appendChild(overlay);
      aberto = { overlay, resolve };
      (input || btnOk).focus();
    });
  }

  window.myraConfirm = (mensagem, opcoes = {}) => abrir({
    titulo: opcoes.titulo || L('Confirmar', 'Confirm'),
    mensagem, detalhes: opcoes.detalhes,
    confirmar: opcoes.confirmar || L('Confirmar', 'Confirm'),
    cancelar: opcoes.cancelar || L('Cancelar', 'Cancel'),
    checkbox: opcoes.checkbox,
  });
  window.myraAlert = (mensagem, opcoes = {}) => abrir({
    titulo: opcoes.titulo || 'MYRA', mensagem,
    detalhes: opcoes.detalhes,
    confirmar: opcoes.confirmar || L('Entendido', 'Got it'),
  });
  window.myraPrompt = (rotulo, valorInicial = '') => abrir({
    titulo: 'MYRA', mensagem: rotulo, entrada: rotulo,
    valorInicial, confirmar: L('Salvar', 'Save'),
    cancelar: L('Cancelar', 'Cancel'),
  });
  // Progresso real de instalação/operação longa, com resultado/erro.
  window.myraProgresso = (titulo) => {
    abrir({ titulo, mensagem: L('Trabalhando…', 'Working…'),
            confirmar: L('Aguarde', 'Please wait'), progresso: true });
    const overlay = aberto?.overlay;
    const barra = overlay?.querySelector('.myra-modal-progress i');
    const rotulo = overlay?.querySelector('.myra-modal-progress-label');
    const msg = overlay?.querySelector('.myra-modal-msg');
    const btn = overlay?.querySelector('.primary');
    if (btn) btn.disabled = true;
    return {
      passo(texto, pct) {
        if (msg) msg.textContent = texto;
        if (barra && pct != null) barra.style.width = pct + '%';
        if (rotulo && pct != null) rotulo.textContent = pct + '%';
      },
      concluir(texto) {
        if (barra) barra.style.width = '100%';
        if (msg) msg.textContent = texto;
        if (btn) { btn.disabled = false;
          btn.textContent = L('Entendido', 'Got it'); }
      },
      falhar(texto, comoCorrigir) {
        if (msg) msg.textContent = texto;
        if (rotulo) rotulo.textContent = comoCorrigir || '';
        if (btn) { btn.disabled = false;
          btn.textContent = L('Entendido', 'Got it'); }
      },
    };
  };
})();
