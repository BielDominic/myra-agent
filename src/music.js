// Miniplayer unificado (YouTube oficial incorporado + Spotify/Deezer).
// Expandido: busca/fila/controles. Minimizado: só play-pause/próxima
// essenciais, sem quebrar mascote nem transparência da pílula.
(function () {
  const box = document.getElementById('music-miniplayer');
  if (!box) return;
  const frame = box.querySelector('iframe');
  const state = box.querySelector('.music-state');
  const setPlaying = (on) => {
    document.body.dataset.musicPlaying = on ? 'on' : 'off';
    window.dispatchEvent(new CustomEvent('myra-music-playing', { detail: { playing: !!on } }));
  };
  setPlaying(false);
  const api = (path, opts) => fetch('http://127.0.0.1:8000' + path, opts)
    .then(r => r.json()).catch(() => ({ status: 'erro', result: 'backend desligado' }));

  async function tocarYouTube(url) {
    const r = await api('/music/youtube/embed?autoplay=true&url=' +
      encodeURIComponent(url));
    if (r.status === 'ok') {
      frame.src = r.embed_url; frame.hidden = false; setPlaying(true);
      state.textContent = 'YouTube (player oficial incorporado)';
    } else state.textContent = r.result || 'Não consegui tocar.';
  }
  async function controleSpotify(acao, extra) {
    const r = await api('/music/spotify/control', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ acao, ...(extra || {}) }) });
    if (r.status === 'ok') setPlaying(acao !== 'pause');
    state.textContent = r.status === 'ok' ? 'Spotify: ' + acao
      : (r.result || 'Spotify indisponível');
  }
  box.addEventListener('click', (ev) => {
    const acao = ev.target.dataset && ev.target.dataset.music;
    if (!acao) return;
    if (acao === 'youtube') {
      const url = box.querySelector('input').value.trim();
      if (url) tocarYouTube(url);
    } else controleSpotify(acao);
  });
  box.querySelector('input[type=range]').addEventListener('change', (ev) =>
    controleSpotify('volume', { volume: Number(ev.target.value) }));
  api('/music/status').then((s) => {
    if (s && s.spotify) state.textContent =
      'Spotify ' + (s.spotify.conectado ? 'conectado' : 'desconectado') +
      ' · Deezer ' + (s.deezer.conectado ? 'conectado' : 'desconectado') +
      ' · YouTube incorporado';
  });
  window.MyraMusic = { tocarYouTube, controleSpotify };
})();
