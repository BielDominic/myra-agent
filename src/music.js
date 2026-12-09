// Miniplayer unificado: busca por NOME/ARTISTA (sem pedir link).
// Fontes separadas em abas — Spotify (conta conectada), Deezer (busca
// pública + preview oficial de 30s) e YouTube (embed oficial
// youtube-nocookie, anúncios/regras do YouTube valem). A fonte
// predominante é configurada nas configurações do WIDGET e persistida
// (localStorage + backend /music/preferences); a busca inicial usa
// "auto" (predominante, com fallback avisado p/ YouTube se desconectada)
// e clicar numa aba busca só naquela fonte. Link do YouTube é só uma
// opção avançada recolhida. Compacto 84x44/152x44 não muda: abas,
// resultados e link só aparecem no completo expandido (ilha cresce).
(function () {
  const box = document.getElementById('music-miniplayer');
  if (!box) return;
  const frame = box.querySelector('iframe');
  const audio = box.querySelector('#music-audio');
  const state = box.querySelector('.music-state');
  const input = box.querySelector('#music-search-input');
  const results = box.querySelector('#music-results');
  const tabs = [...box.querySelectorAll('.music-tab')];
  const select = document.getElementById('music-fonte-predominante');
  const selectStatus = document.getElementById('music-fonte-status');
  const FONTES = ['spotify', 'deezer', 'youtube'];
  const ROTULO = { spotify: 'Spotify', deezer: 'Deezer', youtube: 'YouTube' };
  let predominante = localStorage.getItem('myra-music-fonte-predominante');
  if (!FONTES.includes(predominante)) predominante = 'youtube';
  let fonteAtiva = predominante;
  let abaManual = false; // sem clique em aba, busca é "auto" (fallback)
  let tocandoFonte = '';

  const setPlaying = (on) => {
    document.body.dataset.musicPlaying = on ? 'on' : 'off';
    window.dispatchEvent(new CustomEvent('myra-music-playing',
      { detail: { playing: !!on } }));
  };
  setPlaying(false);
  const api = (path, opts) => {
    const url = 'http://127.0.0.1:8000' + path;
    const req = window.myraAuthFetch
      ? window.myraAuthFetch(url, opts) : fetch(url, opts);
    return req.then(r => r.json())
      .catch(() => ({ status: 'erro', result: 'backend desligado' }));
  };
  const expandir = (on) => {
    document.body.dataset.musicOpen = on ? 'on' : 'off';
    window.dispatchEvent(new CustomEvent('myra-music-open',
      { detail: { open: !!on } }));
  };
  const duracao = (seg) => seg
    ? Math.floor(seg / 60) + ':' + String(Math.floor(seg % 60)).padStart(2, '0')
    : '';

  function marcarAbas(estados) {
    tabs.forEach((tab) => {
      const fonte = tab.dataset.fonte;
      tab.classList.toggle('active', fonte === fonteAtiva);
      tab.setAttribute('aria-selected', fonte === fonteAtiva ? 'true' : 'false');
      const info = estados && estados[fonte];
      const span = tab.querySelector('.music-tab-state');
      if (info && span) {
        span.textContent = fonte === 'youtube' ? 'pronto'
          : (info.conectado ? 'conectado' : 'desconectado');
        tab.title = ROTULO[fonte] + ': ' + span.textContent +
          (info.nota ? ' — ' + info.nota : '');
      }
    });
  }

  async function tocarYouTube(urlOuId, titulo) {
    const r = await api('/music/youtube/embed?autoplay=true&url=' +
      encodeURIComponent(urlOuId));
    if (r.status === 'ok') {
      audio.pause();
      frame.src = r.embed_url; frame.hidden = false;
      tocandoFonte = 'youtube'; setPlaying(true); expandir(true);
      state.textContent = '▶ ' + (titulo || 'YouTube') +
        ' (player oficial incorporado)';
    } else state.textContent = r.result || 'Não consegui tocar.';
  }
  async function controleSpotify(acao, extra) {
    const r = await api('/music/spotify/control', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ acao, ...(extra || {}) }) });
    if (r.status === 'ok') {
      if (acao === 'play') { tocandoFonte = 'spotify'; setPlaying(true); }
      if (acao === 'pause') setPlaying(false);
    }
    state.textContent = r.status === 'ok'
      ? 'Spotify: ' + (acao === 'play' && extra && extra.titulo
          ? '▶ ' + extra.titulo : acao)
      : (r.result || 'Spotify indisponível');
    return r;
  }
  function tocarResultado(item) {
    if (item.fonte === 'youtube') {
      tocarYouTube(item.video_id || item.uri, item.titulo);
    } else if (item.fonte === 'spotify') {
      frame.hidden = true; frame.removeAttribute('src'); audio.pause();
      controleSpotify('play', { uri: item.uri, titulo: item.titulo });
    } else if (item.fonte === 'deezer') {
      if (item.preview_url) {
        frame.hidden = true; frame.removeAttribute('src');
        audio.src = item.preview_url;
        audio.play().then(() => {
          tocandoFonte = 'deezer'; setPlaying(true);
          state.textContent = '▶ ' + item.titulo +
            ' (preview oficial Deezer, 30s)';
        }).catch(() => {
          state.textContent = 'Não consegui tocar o preview do Deezer.';
        });
      } else {
        state.textContent = 'Sem preview oficial desta faixa no Deezer.' +
          (item.link ? ' Abra na sua conta: ' + item.link : '');
      }
    }
  }
  audio.addEventListener('ended', () => setPlaying(false));

  function mostrarResultados(resposta) {
    results.replaceChildren();
    const itens = resposta.resultados || [];
    if (resposta.fonte && FONTES.includes(resposta.fonte))
      fonteAtiva = resposta.fonte;
    marcarAbas(resposta.fontes);
    if (resposta.status !== 'ok') {
      state.textContent = resposta.result || resposta.erro ||
        'Busca indisponível agora.';
      return;
    }
    if (!itens.length) {
      state.textContent = resposta.aviso ||
        'Nenhum resultado. Tente outro nome ou artista.';
      return;
    }
    itens.forEach((item) => {
      const li = document.createElement('li');
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'music-result';
      btn.dataset.fonte = item.fonte;
      if (item.capa_url && /^https?:\/\//.test(item.capa_url)) {
        const img = document.createElement('img');
        img.src = item.capa_url; img.alt = ''; img.loading = 'lazy';
        btn.appendChild(img);
      }
      const texto = document.createElement('span');
      texto.className = 'music-result-text';
      const titulo = document.createElement('strong');
      titulo.textContent = item.titulo || 'Sem título';
      const detalhe = document.createElement('small');
      detalhe.textContent = [item.artista, duracao(item.duracao_seg),
        ROTULO[item.fonte] || item.fonte].filter(Boolean).join(' · ');
      texto.append(titulo, detalhe);
      btn.appendChild(texto);
      btn.addEventListener('click', () => tocarResultado(item));
      li.appendChild(btn);
      results.appendChild(li);
    });
    state.textContent = resposta.aviso ||
      (itens.length + ' resultado(s) no ' +
       (ROTULO[resposta.fonte] || resposta.fonte) +
       ' — toque num resultado para ouvir.');
  }

  async function buscar(termo) {
    const q = (termo ?? input.value).trim();
    if (!q) {
      state.textContent = 'Digite o nome da música ou do artista.';
      expandir(true);
      return;
    }
    expandir(true);
    const fonte = abaManual ? fonteAtiva : 'auto';
    state.textContent = 'Buscando “' + q + '”' +
      (fonte === 'auto'
        ? ' no ' + ROTULO[predominante] + ' (fonte predominante)…'
        : ' no ' + ROTULO[fonte] + '…');
    const r = await api('/music/search?limit=10&fonte=' + fonte +
      '&q=' + encodeURIComponent(q));
    mostrarResultados(r);
  }

  async function definirPredominante(fonte, avisar) {
    if (!FONTES.includes(fonte)) return;
    predominante = fonte;
    fonteAtiva = fonte;
    abaManual = false;
    localStorage.setItem('myra-music-fonte-predominante', fonte);
    if (select) select.value = fonte;
    marcarAbas();
    const r = await api('/music/preferences', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ music_fonte_predominante: fonte }) });
    const msg = r.status === 'ok'
      ? 'Fonte predominante: ' + ROTULO[fonte] + ' (salva).'
      : 'Fonte predominante: ' + ROTULO[fonte] +
        ' (salva neste widget; backend não respondeu).';
    if (selectStatus) selectStatus.textContent = msg;
    if (avisar) state.textContent = msg;
  }

  box.querySelector('#music-search-form')
    .addEventListener('submit', (ev) => { ev.preventDefault(); buscar(); });
  tabs.forEach((tab) => tab.addEventListener('click', () => {
    fonteAtiva = tab.dataset.fonte;
    abaManual = true;
    marcarAbas();
    if (input.value.trim()) buscar();
    else state.textContent = 'Fonte: ' + ROTULO[fonteAtiva] +
      '. Busque pelo nome da música ou do artista.';
  }));
  if (select) select.addEventListener('change', () =>
    definirPredominante(select.value, true));
  box.addEventListener('click', (ev) => {
    const acao = ev.target.dataset && ev.target.dataset.music;
    if (!acao || acao === 'buscar') return;
    if (acao === 'fechar') { expandir(false); return; }
    if (acao === 'youtube-link') {
      const url = box.querySelector('#music-link-input').value.trim();
      if (url) tocarYouTube(url);
      else state.textContent = 'Cole um link do YouTube ou busque pelo nome.';
      return;
    }
    if (acao === 'pause' && tocandoFonte === 'deezer' && !audio.paused) {
      audio.pause(); setPlaying(false);
      state.textContent = 'Deezer: pausado.';
      return;
    }
    controleSpotify(acao);
  });
  box.querySelector('input[type=range]').addEventListener('change', (ev) => {
    audio.volume = Number(ev.target.value) / 100;
    controleSpotify('volume', { volume: Number(ev.target.value) });
  });

  if (select) select.value = predominante;
  marcarAbas();
  api('/music/preferences').then((r) => {
    if (r.status === 'ok' && FONTES.includes(r.music_fonte_predominante)
        && r.music_fonte_predominante !== predominante) {
      predominante = r.music_fonte_predominante;
      fonteAtiva = predominante;
      localStorage.setItem('myra-music-fonte-predominante', predominante);
      if (select) select.value = predominante;
      marcarAbas();
    }
  });
  api('/music/status').then((s) => {
    if (s && s.spotify) {
      marcarAbas(s);
      state.textContent = 'Busque pelo nome — predominante: ' +
        ROTULO[predominante] + ' · Spotify ' +
        (s.spotify.conectado ? 'conectado' : 'desconectado') +
        ' · Deezer ' + (s.deezer.conectado ? 'conectado' : 'desconectado') +
        ' · YouTube pronto';
    }
  });
  window.MyraMusic = { buscar, tocarYouTube, controleSpotify,
                       definirPredominante };
})();
