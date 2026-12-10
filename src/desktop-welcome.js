// Boas-vindas / novidades da release na plataforma: popup grande na
// primeira vez e a cada atualização, com novidades, corrigido e
// ajustes da versão, só linguagem de utilizador (fonte: /welcome/popup).
(function () {
  const API = 'http://127.0.0.1:8000';
  const fetchApi = (path, opts) => window.myraAuthFetch
    ? window.myraAuthFetch(API + path, opts) : fetch(API + path, opts);
  async function mostrar() {
    let data;
    try {
      const lang = localStorage.getItem('myra-lang') === 'en' ? 'en' : 'pt-BR';
      const r = await fetchApi('/welcome/popup?lang=' + encodeURIComponent(lang));
      data = await r.json();
    } catch (_) { return; }
    if (!data.mostrar) return;
    const release = data.release || {};
    const secao = (titulo, itens) => itens && itens.length
      ? '<section class="welcome-card"><h3>' + titulo +
        ' <span class="welcome-count">' + itens.length + '</span></h3><ul>' +
        itens.map(i => '<li></li>').join('') + '</ul></section>' : '';
    const overlay = document.createElement('div');
    overlay.className = 'myra-modal-overlay welcome-release-overlay';
    overlay.innerHTML =
      '<div class="myra-modal welcome-release' + (data.needs_acceptance ? ' has-terms' : '') + '" role="dialog" aria-modal="true">' +
      '<div class="welcome-hero"><img src="assets/myra-logo.png" alt="MYRA">' +
      '<div><span class="welcome-chip"></span><strong></strong></div></div>' +
      '<p class="myra-modal-msg"></p>' +
      '<div class="welcome-release-cols">' +
      secao('✨ Novidades', release.novidades) +
      secao('🛠 Corrigido', release.corrigido) +
      secao('✅ Ajustes', release.ajustes || release.implementado) +
      '</div>' +
      (data.needs_acceptance
        ? '<section class="welcome-terms-full"><h3 id="welcome-terms-title"></h3>' +
          '<div class="welcome-terms-scroll" tabindex="0" role="region" aria-labelledby="welcome-terms-title">' +
          '<pre id="welcome-terms-ownership"></pre><div id="welcome-terms-sections"></div></div></section>' +
          '<label class="myra-modal-check"><input type="checkbox" id="welcome-release-accept"> <span id="welcome-release-accept-label"></span></label>'
        : '') +
      '<div class="myra-modal-actions">' +
      '<button type="button" class="myra-modal-btn ghost">Fechar</button>' +
      '<button type="button" class="myra-modal-btn primary">Começar</button>' +
      '</div></div>';
    overlay.querySelector('strong').textContent = data.titulo;
    overlay.querySelector('.welcome-chip').textContent =
      (data.primeira_vez ? 'Bem-vindo' : 'Atualização') +
      (data.versao ? ' · v' + data.versao : '');
    overlay.querySelector('.myra-modal-msg').textContent = data.primeira_vez
      ? 'Bem-vindo! Esta é a sua agente local — tudo roda neste computador.'
      : 'A Myra foi atualizada para a versão ' + data.versao + '. Veja o que mudou:';
    const listas = overlay.querySelectorAll('.welcome-release-cols ul');
    [release.novidades, release.corrigido, release.ajustes || release.implementado]
      .filter(i => i && i.length)
      .forEach((itens, idx) => {
        [...listas[idx].children].forEach((li, j) => { li.textContent = itens[j]; });
      });
    if (data.needs_acceptance && data.termos) {
      overlay.querySelector('#welcome-terms-title').textContent =
        (data.termos.titulo || '') + ' (v' + data.terms_version + ')';
      overlay.querySelector('#welcome-terms-ownership').textContent =
        data.termos.ownership || '';
      const box = overlay.querySelector('#welcome-terms-sections');
      (data.termos.secoes || []).forEach(sec => {
        const h = document.createElement('h4'); h.textContent = sec.titulo;
        const par = document.createElement('p'); par.textContent = sec.texto;
        box.append(h, par);
      });
      const req = (data.termos.consents || []).find(c => c.required);
      overlay.querySelector('#welcome-release-accept-label').textContent =
        req ? req.label : '';
    }
    const btnOk = overlay.querySelector('.primary');
    const btnClose = overlay.querySelector('.ghost');
    const check = overlay.querySelector('#welcome-release-accept');
    if (check) {
      btnOk.disabled = true;
      check.addEventListener('change', () => { btnOk.disabled = !check.checked; });
    }
    const fechar = async (aceitar) => {
      try {
        if (data.needs_acceptance) {
          if (!aceitar) { overlay.remove(); return; }
          // Aceite persiste fora do codigo (consent.json na pasta de
          // dados): sem isto o popup voltava a cada entrada.
          const consents = {};
          (data.termos && data.termos.consents || []).forEach(c => {
            consents[c.id] = !!c.required;
          });
          const r = await fetchApi('/terms/accept', { method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ version: data.terms_version,
              consents, language: lang }) });
          const d = await r.json().catch(() => ({}));
          if (d.status === 'erro') return; // nao fecha sem persistir
        }
        await fetchApi('/welcome/popup/seen', { method: 'POST',
          headers: { 'Content-Type': 'application/json' }, body: '{}' });
      } catch (_) { return; }
      overlay.remove();
    };
    btnOk.addEventListener('click', () => fechar(true));
    btnClose.addEventListener('click', () => fechar(false));
    document.body.append(overlay);
    btnOk.focus();
  }
  if (document.readyState === 'loading')
    document.addEventListener('DOMContentLoaded', () => setTimeout(mostrar, 600));
  else setTimeout(mostrar, 600);
})();
