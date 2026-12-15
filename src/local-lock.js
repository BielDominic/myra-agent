// Login local: tela de bloqueio (PIN/senha/biometria opcional),
// logout e gestao em Configuracoes > Privacidade. O backend trava a
// API (423) enquanto bloqueado; aqui so a interface de desbloqueio.
(function () {
  var API = 'http://127.0.0.1:8000';
  function api(path, opts) {
    var req = window.myraAuthFetch
      ? window.myraAuthFetch(API + path, opts) : fetch(API + path, opts);
    return req.then(function (r) { return r.json(); });
  }
  function post(path, body) {
    return api(path, { method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body || {}) });
  }
  var overlay = null;
  function mostrarBloqueio(st) {
    if (overlay) return;
    overlay = document.createElement('div');
    overlay.id = 'myra-lock-overlay';
    overlay.setAttribute('role', 'dialog');
    overlay.setAttribute('aria-modal', 'true');
    overlay.style.cssText = 'position:fixed;inset:0;z-index:99999;' +
      'background:#0a0a0b;color:#f5f5f4;display:flex;align-items:center;' +
      'justify-content:center;font-family:system-ui,sans-serif;overflow:auto;padding:14px;box-sizing:border-box';
    overlay.innerHTML =
      '<div style="width:min(360px,92vw);text-align:center">' +
      '<img src="assets/myra-logo.png" alt="MYRA" style="width:72px;height:72px">' +
      '<h1 style="font-size:22px;margin:14px 0 6px">Myra bloqueada</h1>' +
      '<p style="opacity:.75;margin:0 0 18px">Digite seu ' +
      (st.kind === 'password' ? 'senha' : 'PIN') + ' para continuar.</p>' +
      '<input id="myra-lock-secret" type="password" autocomplete="current-password" ' +
      (st.kind === 'pin' ? 'inputmode="numeric" ' : '') +
      'style="width:100%;box-sizing:border-box;padding:13px;border-radius:12px;' +
      'border:1px solid #3f3f46;background:#18181b;color:inherit;font-size:18px;' +
      'text-align:center;letter-spacing:4px">' +
      '<p id="myra-lock-erro" role="alert" style="color:#f87171;min-height:20px"></p>' +
      '<button id="myra-lock-unlock" style="width:100%;padding:13px;border:0;' +
      'border-radius:12px;background:#f5f5f4;color:#0a0a0b;font-weight:700;' +
      'font-size:16px;cursor:pointer">Desbloquear</button>' +
      (st.biometric_enabled && st.biometric_method
        ? '<button id="myra-lock-bio" style="width:100%;padding:12px;margin-top:10px;' +
          'border-radius:12px;border:1px solid #3f3f46;background:transparent;' +
          'color:inherit;cursor:pointer">Usar biometria</button>' : '') +
      '</div>';
    document.body.appendChild(overlay);
    // Widget compacto: expandir p/ o desbloqueio caber (nunca preso).
    if (document.body.dataset.compact === 'on' && window.myraSetCompact)
      window.myraSetCompact(false);
    var input = overlay.querySelector('#myra-lock-secret');
    var erro = overlay.querySelector('#myra-lock-erro');
    function tentar() {
      post('/lock/unlock', { secret: input.value }).then(function (d) {
        if (d.status === 'erro') { erro.textContent = d.result; input.select(); return; }
        overlay.remove(); overlay = null;
        document.dispatchEvent(new CustomEvent('myra-unlocked'));
      }).catch(function () { erro.textContent = 'Backend não respondeu.'; });
    }
    overlay.querySelector('#myra-lock-unlock').addEventListener('click', tentar);
    input.addEventListener('keydown', function (e) {
      if (e.key === 'Enter') tentar();
    });
    var bio = overlay.querySelector('#myra-lock-bio');
    if (bio) bio.addEventListener('click', function () {
      erro.textContent = 'Confirme no prompt do sistema…';
      post('/lock/unlock-biometric').then(function (d) {
        if (d.status === 'erro') { erro.textContent = d.result; return; }
        overlay.remove(); overlay = null;
        document.dispatchEvent(new CustomEvent('myra-unlocked'));
      }).catch(function () { erro.textContent = 'Backend não respondeu.'; });
    });
    input.focus();
  }
  function verificar() {
    return api('/lock/status').then(function (st) {
      if (st.locked) mostrarBloqueio(st);
      return st;
    }).catch(function () { return null; });
  }
  window.myraLock = {
    verificar: verificar,
    bloquear: function () {
      return post('/lock/lock').then(function (st) { mostrarBloqueio(st); });
    },
  };
  // Gestao em Configuracoes > Privacidade (plataforma).
  function painel() {
    var host = document.querySelector('[data-settings-panel="privacy"]');
    if (!host || document.getElementById('myra-lock-panel')) return;
    var box = document.createElement('div');
    box.id = 'myra-lock-panel'; box.className = 'file-permissions-panel';
    box.innerHTML =
      '<div class="file-permissions-heading"><div>' +
      '<h3>Login local (bloqueio)</h3>' +
      '<p>Proteja a Myra neste computador com PIN ou senha. ' +
      'Bloquear é o logout local: a interface e a API travam até ' +
      'desbloquear. Biometria do sistema é opcional.</p></div></div>' +
      '<div id="myra-lock-status" role="status">Verificando…</div>' +
      '<label>Tipo <select id="myra-lock-kind">' +
      '<option value="pin">PIN (4 a 8 dígitos)</option>' +
      '<option value="password">Senha (6+ caracteres)</option></select></label> ' +
      '<input id="myra-lock-new" type="password" placeholder="Novo PIN/senha" autocomplete="new-password"> ' +
      '<input id="myra-lock-current" type="password" placeholder="PIN/senha atual (se já tiver)" autocomplete="current-password"> ' +
      '<label>Bloquear após (min, 0=nunca) ' +
      '<input id="myra-lock-auto" type="number" min="0" max="1440" value="0" style="width:70px"></label> ' +
      '<label><input id="myra-lock-bio-opt" type="checkbox"> Biometria do sistema</label>' +
      '<div style="display:flex;gap:8px;margin-top:10px;flex-wrap:wrap">' +
      '<button class="primary-button" id="myra-lock-save" type="button">Ativar / trocar</button>' +
      '<button class="soft-button" id="myra-lock-now" type="button">Bloquear agora (logout)</button>' +
      '<button class="soft-button" id="myra-lock-remove" type="button">Remover bloqueio</button></div>';
    host.appendChild(box);
    var status = box.querySelector('#myra-lock-status');
    function atualizar(st) {
      status.textContent = !st ? 'Backend não respondeu.'
        : st.enabled
          ? 'Bloqueio ativo (' + (st.kind === 'password' ? 'senha' : 'PIN') +
            '), bloqueio automático: ' +
            (st.auto_lock_minutes ? st.auto_lock_minutes + ' min' : 'nunca') +
            ', biometria: ' + (st.biometric_enabled ? 'ligada'
              : st.biometric_method ? 'disponível, desligada'
              : 'indisponível neste computador') + '.'
          : 'Bloqueio desligado. Crie um PIN ou senha para ativar.';
      if (st) {
        box.querySelector('#myra-lock-auto').value = st.auto_lock_minutes || 0;
        box.querySelector('#myra-lock-bio-opt').checked = !!st.biometric_enabled;
        box.querySelector('#myra-lock-bio-opt').disabled = !st.biometric_method;
      }
    }
    api('/lock/status').then(atualizar).catch(function () { atualizar(null); });
    box.querySelector('#myra-lock-save').addEventListener('click', function () {
      post('/lock/setup', {
        kind: box.querySelector('#myra-lock-kind').value,
        secret: box.querySelector('#myra-lock-new').value,
        current: box.querySelector('#myra-lock-current').value,
        auto_lock_minutes: Number(box.querySelector('#myra-lock-auto').value || 0),
        biometric_enabled: box.querySelector('#myra-lock-bio-opt').checked,
      }).then(function (d) {
        status.textContent = d.status === 'erro' ? d.result
          : 'Bloqueio ativado. Use “Bloquear agora” para testar.';
        if (d.status !== 'erro') atualizar(d);
      });
    });
    box.querySelector('#myra-lock-now').addEventListener('click', function () {
      window.myraLock.bloquear();
    });
    box.querySelector('#myra-lock-remove').addEventListener('click', function () {
      post('/lock/remove', {
        current: box.querySelector('#myra-lock-current').value,
      }).then(function (d) {
        status.textContent = d.status === 'erro' ? d.result : 'Bloqueio removido.';
        if (d.status !== 'erro') atualizar(d);
      });
    });
  }
  function iniciar() { verificar(); painel(); }
  if (document.readyState === 'loading')
    document.addEventListener('DOMContentLoaded', iniciar);
  else iniciar();
  setInterval(verificar, 30000);
})();
