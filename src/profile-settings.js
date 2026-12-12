// Perfil local: nome usado naturalmente + idade p/ adequacao.
// O onboarding grava em /onboarding/complete -> settings.json; aqui
// lemos do mesmo armazenamento via /profile. Recarrega ao abrir as
// Configurações (o onboarding pode terminar depois da primeira
// leitura) e nunca falha em silêncio: mostra estado e permite repetir.
(function () {
  var API = 'http://127.0.0.1:8000';
  function lang() { return localStorage.getItem('myra-lang') === 'en' ? 'en' : 'pt-BR'; }
  function L(pt, en) { return lang() === 'en' ? en : pt; }
  function api(p, o) {
    var r = window.myraAuthFetch ? window.myraAuthFetch(API + p, o) : fetch(API + p, o);
    return r.then(function (x) {
      return x.json().catch(function () { return {}; }).then(function (d) {
        if (!x.ok) throw new Error(d.result || d.detail || ('HTTP ' + x.status));
        return d;
      });
    });
  }
  function greet(name) {
    var h = document.querySelector('#welcome h1'),
        sub = document.getElementById('welcome-subtitle');
    if (h) h.textContent = L('O que vamos criar hoje?', 'What shall we create today?');
    if (sub) sub.textContent = L('A tua agente local', 'Your local agent') +
      (name ? ', ' + name : '') + '.';
  }

  var box = null, dirty = false, loading = false;

  function status(text, isError) {
    var el = box && box.querySelector('#profile-status');
    if (!el) return;
    el.textContent = text || '';
    el.className = isError ? 'profile-error' : '';
  }
  function applyProfile(p) {
    if (!box || dirty) return;
    box.querySelector('#profile-name').value = p.user_name || '';
    box.querySelector('#profile-age').value =
      p.user_age == null ? '' : p.user_age;
    greet(p.user_name || '');
  }
  function load(attempt) {
    if (!box || loading) return;
    loading = true;
    if (!dirty) status(L('A carregar perfil…', 'Loading profile…'));
    api('/profile').then(function (d) {
      loading = false;
      applyProfile(d.profile || {});
      if (!dirty) status('');
    }).catch(function () {
      // Segunda fonte: estado do onboarding (mesmo armazenamento).
      api('/onboarding/status').then(function (d) {
        loading = false;
        var p = d.profile || d.settings || {};
        applyProfile({user_name: p.user_name, user_age: p.user_age});
        if (!dirty) status('');
      }).catch(function (e) {
        loading = false;
        var name = '';
        try { name = localStorage.getItem('myra-user-name') || ''; } catch (_) {}
        if (name && !dirty) {
          box.querySelector('#profile-name').value = name;
          greet(name);
        }
        if ((attempt || 0) < 2) {
          setTimeout(function () { load((attempt || 0) + 1); },
                     1500 * ((attempt || 0) + 1));
        } else {
          status(L('Não consegui carregar o perfil (', 'Could not load the profile (') +
                 e.message + L('). Toque em Salvar perfil para repetir.',
                                '). Tap Save profile to retry.'), true);
        }
      });
    });
  }

  function validate() {
    var nameEl = box.querySelector('#profile-name'),
        ageEl = box.querySelector('#profile-age');
    var name = nameEl.value.trim(), age = Number(ageEl.value);
    var nameOk = !!name, ageOk = Number.isInteger(age) && age >= 3 && age <= 120;
    nameEl.setAttribute('aria-invalid', String(!nameOk));
    ageEl.setAttribute('aria-invalid', String(!ageOk));
    if (!nameOk || !ageOk) {
      status(!nameOk
        ? L('Informe o nome que a Myra deve usar.', 'Enter the name Myra should use.')
        : L('Informe uma idade entre 3 e 120 anos.', 'Enter an age between 3 and 120.'),
        true);
      (!nameOk ? nameEl : ageEl).focus();
      return null;
    }
    return {name: name, age: age};
  }

  function mount() {
    var panel = document.querySelector('[data-settings-panel="general"]');
    if (!panel || document.getElementById('profile-settings')) return;
    box = document.createElement('div');
    box.id = 'profile-settings'; box.className = 'setting-row';
    box.innerHTML =
      '<div><b>' + L('Seu perfil', 'Your profile') + '</b><small>' +
      L('Nome que a Myra usa e idade para adequação de conteúdo. Guardado só neste computador.',
        'Name Myra uses and age for content suitability. Stored only on this computer.') +
      '</small></div>' +
      '<div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">' +
      '<input id="profile-name" maxlength="80" autocomplete="name" aria-label="' +
      L('Nome', 'Name') + '" placeholder="' +
      L('Como a Myra deve chamar você?', 'What should Myra call you?') + '">' +
      '<input id="profile-age" type="number" min="3" max="120" step="1" ' +
      'inputmode="numeric" style="width:90px" aria-label="' + L('Idade', 'Age') +
      '" placeholder="' + L('Idade', 'Age') + '">' +
      '<button class="primary-button" id="profile-save" type="button">' +
      L('Salvar perfil', 'Save profile') + '</button>' +
      '<button class="soft-button" id="profile-erase" type="button">' +
      L('Apagar', 'Erase') + '</button>' +
      '<span id="profile-status" role="status" aria-live="polite"></span></div>';
    panel.insertBefore(box, panel.children[2] || null);

    ['#profile-name', '#profile-age'].forEach(function (sel) {
      box.querySelector(sel).addEventListener('input', function () {
        dirty = true; this.removeAttribute('aria-invalid'); status('');
      });
    });
    box.querySelector('#profile-save').addEventListener('click', function () {
      var v = validate(); if (!v) return;
      status(L('A guardar…', 'Saving…'));
      api('/profile', {method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({user_name: v.name, user_age: v.age,
                              language: lang()})})
        .then(function (d) {
          dirty = false;
          var p = d.profile || {user_name: v.name, user_age: v.age};
          try { localStorage.setItem('myra-user-name', p.user_name || ''); } catch (_) {}
          applyProfile(p);
          status(L('Salvo.', 'Saved.'));
        })
        .catch(function (e) {
          status(L('Não consegui guardar: ', 'Could not save: ') + e.message, true);
        });
    });
    box.querySelector('#profile-erase').addEventListener('click', function () {
      api('/settings', {method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({user_name: null, user_age: null})})
        .then(function () {
          dirty = false;
          box.querySelector('#profile-name').value = '';
          box.querySelector('#profile-age').value = '';
          try { localStorage.removeItem('myra-user-name'); } catch (_) {}
          greet('');
          status(L('Apagado.', 'Erased.'));
        })
        .catch(function (e) {
          status(L('Não consegui apagar: ', 'Could not erase: ') + e.message, true);
        });
    });

    load(0);
    // O onboarding pode gravar nome/idade depois desta primeira
    // leitura: recarregar sempre que as Configurações forem abertas.
    document.querySelectorAll('[data-view="settings"], #settings-button')
      .forEach(function (b) {
        b.addEventListener('click', function () { load(0); });
      });
    document.addEventListener('myra-language', function () { load(0); });
  }
  if (document.readyState === 'loading')
    document.addEventListener('DOMContentLoaded', mount);
  else mount();
})();
