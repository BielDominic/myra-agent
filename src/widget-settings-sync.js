// Persistencia das configuracoes locais do widget alem do localStorage
// do WebView (que uma atualizacao/reinstalacao pode limpar): espelha as
// chaves no backend, na pasta de dados que o updater nao toca.
// Migracao: backend vazio + localStorage com valores -> sobe (migra).
// Depois de atualizar: backend com valores diferentes -> restaura no
// localStorage e recarrega uma vez, para todos os modulos lerem certo.
(function () {
  var KEYS = [
    'myra-theme', 'myra-sound', 'myra-compact', 'myra-dnd',
    'myra-ontop', 'myra-gpu-monitor', 'myra-opacity', 'myra-lang',
    'myra-fundo', 'myra-music-compacto-modo',
    'myra-music-fonte-predominante', 'myra-widget-autostart',
    'myra-settings-scope', 'myra-borda-pos',
  ];
  var API = 'http://127.0.0.1:8000/widget/preferences';
  var pendentes = {}, timer = null, restaurando = false;

  function enviar() {
    timer = null;
    var lote = pendentes; pendentes = {};
    if (!Object.keys(lote).length) return;
    var req = window.myraAuthFetch
      ? window.myraAuthFetch(API, { method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ local: lote }) })
      : fetch(API, { method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ local: lote }) });
    req.catch(function () { /* backend desligado: localStorage vale */ });
  }
  function agendar(chave, valor) {
    if (restaurando || KEYS.indexOf(chave) < 0) return;
    pendentes[chave] = valor;
    clearTimeout(timer); timer = setTimeout(enviar, 600);
  }
  var setItem = localStorage.setItem.bind(localStorage);
  var removeItem = localStorage.removeItem.bind(localStorage);
  localStorage.setItem = function (chave, valor) {
    setItem(chave, valor); agendar(chave, String(valor));
  };
  localStorage.removeItem = function (chave) {
    removeItem(chave); agendar(chave, null);
  };

  function locais() {
    var out = {};
    KEYS.forEach(function (k) {
      var v = localStorage.getItem(k);
      if (v !== null) out[k] = v;
    });
    return out;
  }
  var req = window.myraAuthFetch ? window.myraAuthFetch(API) : fetch(API);
  req.then(function (r) { return r.json(); }).then(function (d) {
    var remoto = (d && d.local) || {};
    var local = locais();
    if (!Object.keys(remoto).length) {
      // Migracao: primeira vez, sobe o que ja existe neste computador.
      if (Object.keys(local).length) {
        pendentes = local; enviar();
      }
      return;
    }
    var mudou = false;
    restaurando = true;
    KEYS.forEach(function (k) {
      if (remoto[k] !== undefined && remoto[k] !== local[k]) {
        setItem(k, remoto[k]); mudou = true;
      }
    });
    restaurando = false;
    if (mudou && !sessionStorage.getItem('myra-settings-restored')) {
      sessionStorage.setItem('myra-settings-restored', '1');
      location.reload();
    }
  }).catch(function () { /* sem backend: segue com o localStorage */ });
  window.myraWidgetSettingsSync = { keys: KEYS, flush: enviar };
})();
