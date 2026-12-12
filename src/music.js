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
  const FONTES = ['youtube']; // por hora só YouTube (decisão do usuário); backend Spotify/Deezer dormente
  const ROTULO = { youtube: 'YouTube' };
  let predominante = localStorage.getItem('myra-music-fonte-predominante');
  if (!FONTES.includes(predominante)) predominante = 'youtube';
  let fonteAtiva = predominante;
  let abaManual = false; // sem clique em aba, busca é "auto" (fallback)
  let tocandoFonte = '';
  let donoAtual = '';       // 'widget' | 'plataforma' | 'backend'
  let faixaAtual = null;
  let clipeAberto = false;
  let playerOculto = localStorage.getItem('myra-music-player-hidden')==='1';
  let fila = [], filaIndice = -1; // resultados p/ anterior/próxima local
  const rotuloFaixa = box.querySelector('.music-track-label');
  const tituloFaixa = box.querySelector('.music-track-title');
  const artistaFaixa = box.querySelector('.music-track-artist');
  const capaCompacta = box.querySelector('.music-cover');
  const progressoCompacto = box.querySelector('.music-progress i');
  // Progresso real da faixa: duracao conhecida + tempo efetivamente
  // tocando (pausa congela). Sem duracao, barra some (nada inventado).
  let progressoBaseMs = 0, progressoDesde = 0, progressoChave = '';
  const pintarProgresso = () => {
    const dur = Number(faixaAtual?.duracao_seg || 0) * 1000;
    const chave = [faixaAtual?.video_id, faixaAtual?.id, faixaAtual?.uri,
      faixaAtual?.titulo].filter(Boolean).join('|');
    if (chave !== progressoChave) {
      progressoChave = chave; progressoBaseMs = 0;
      progressoDesde = document.body.dataset.musicPlaying === 'on' ? Date.now() : 0;
    }
    if (!progressoCompacto) return;
    if (!dur) { progressoCompacto.style.width = '0%'; return; }
    const decorrido = progressoBaseMs +
      (progressoDesde ? Date.now() - progressoDesde : 0);
    progressoCompacto.style.width =
      Math.min(100, Math.max(0, decorrido / dur * 100)) + '%';
  };
  setInterval(pintarProgresso, 500);
  const selectCompacto = document.getElementById('music-compacto-modo');
  let compactoModo = localStorage.getItem('myra-music-compacto-modo');
  if (!['sempre','tocando','nunca'].includes(compactoModo)) compactoModo = 'sempre';
  const pintarVisibilidadeCompacto = () => {
    const tem = !!(faixaAtual && (faixaAtual.titulo || faixaAtual.artista));
    const tocando = document.body.dataset.musicPlaying === 'on';
    const visivel = tem && !playerOculto && (compactoModo === 'sempre' ||
      (compactoModo === 'tocando' && tocando));
    document.body.dataset.musicPlayerHidden = playerOculto ? 'on' : 'off';
    const mostrar=document.getElementById('music-show-player');
    if(mostrar) mostrar.hidden=!(playerOculto&&tem);
    document.body.dataset.musicPlayerVisible = visivel ? 'on' : 'off';
    if (!visivel) document.body.dataset.musicMore = 'off';
    document.body.dataset.musicCompactMode = compactoModo;
    if (selectCompacto) selectCompacto.value = compactoModo;
    window.dispatchEvent(new CustomEvent('myra-music-visibility',
      { detail: { visible: visivel, mode: compactoModo } }));
  };
  const definirCompactoModo = (modo) => {
    if (!['sempre','tocando','nunca'].includes(modo)) return;
    compactoModo = modo;
    localStorage.setItem('myra-music-compacto-modo', modo);
    pintarVisibilidadeCompacto();
  };
  if (selectCompacto) selectCompacto.addEventListener('change', () =>
    definirCompactoModo(selectCompacto.value));
  if (capaCompacta) capaCompacta.addEventListener('error', () => {
    // hq falhou: tenta mq oficial antes de esconder (nunca placeholder)
    if (/hqdefault\.jpg/.test(capaCompacta.src || '')) {
      capaCompacta.src = capaCompacta.src.replace('hqdefault', 'mqdefault');
      return;
    }
    capaCompacta.removeAttribute('src'); capaCompacta.hidden = true;
    document.body.style.removeProperty('--music-cover');
  });
  // Titulo/artista completos: se nao couber, rola calmo em loop
  // (pausa no inicio/fim e no hover). Remede sempre que a largura
  // muda — antes media uma vez (muitas vezes ainda compacto a
  // redimensionar/oculto) e o nome ficava cortado para sempre.
  const medirMarquee = (el) => {
    const texto = el.dataset.marqueeTexto || '';
    const span = el.querySelector('.marquee-inner');
    if (!span || !texto || !el.clientWidth) return;
    el.classList.remove('marquee');
    span.textContent = texto;
    const larguraTexto = span.scrollWidth;
    if (larguraTexto > el.clientWidth + 4) {
      span.textContent = texto + '   \u2022   ' + texto + '   \u2022   ';
      // ~22px/s na travessia (60% do ciclo; 20% pausa em cada ponta):
      // calmo mas chega ao fim do nome, sem parecer cortado/parado.
      const duracao = Math.max(12, larguraTexto / 22 / 0.6);
      el.style.setProperty('--marquee-duracao', duracao.toFixed(1) + 's');
      el.classList.add('marquee');
    }
  };
  const pintarTextoMarquee = (el, texto) => {
    if (!el) return;
    if (el.dataset.marqueeTexto !== (texto || '')) {
      el.dataset.marqueeTexto = texto || '';
      el.classList.remove('marquee');
      el.replaceChildren();
      const span = document.createElement('span');
      span.className = 'marquee-inner';
      span.textContent = texto || '';
      el.append(span);
      if (window.ResizeObserver && !el.dataset.marqueeObs) {
        el.dataset.marqueeObs = '1';
        let ultimaLargura = 0;
        new ResizeObserver(() => {
          if (Math.abs(el.clientWidth - ultimaLargura) < 2) return;
          ultimaLargura = el.clientWidth;
          medirMarquee(el);
        }).observe(el);
      }
    }
    requestAnimationFrame(() => medirMarquee(el));
    // Fontes/layout assentam depois do resize da janela: remedir.
    setTimeout(() => medirMarquee(el), 350);
  };
  const pintarFaixa = () => {
    const tem = !!(faixaAtual && (faixaAtual.titulo || faixaAtual.artista));
    document.body.dataset.musicTrack = tem ? 'on' : 'off';
    pintarVisibilidadeCompacto();
    pintarTextoMarquee(tituloFaixa, tem ? (faixaAtual.titulo || 'Música') : '');
    // Ideia 3: artista curto, sem sufixo da fonte (so "Rick Astley").
    pintarTextoMarquee(artistaFaixa, tem ? (faixaAtual.artista || '') : '');
    if (rotuloFaixa) rotuloFaixa.title = tem
      ? ((faixaAtual.titulo || 'Música') + (faixaAtual.artista ? ' — ' + faixaAtual.artista : '')) : 'Abrir player';
    if (capaCompacta) {
      let capa = faixaAtual && faixaAtual.capa_url;
      // ID do video tambem da uri/link/embed: sem ele a capa caia num
      // placeholder generico roxo (foto Bohemian). Com ID, a capa e
      // SEMPRE a miniatura oficial do YouTube, nunca generica.
      const fonteId = [faixaAtual?.video_id, faixaAtual?.id,
        faixaAtual?.uri, faixaAtual?.link, frame?.src]
        .filter(Boolean).join(' ');
      const mId = fonteId.match(/(?:v=|youtu\.be\/|embed\/)([\w-]{6,})/);
      const vid = (faixaAtual && (faixaAtual.video_id || faixaAtual.id))
        || (mId && mId[1]);
      if (/^[\w-]{6,}$/.test(vid || ''))
        capa = 'https://i.ytimg.com/vi/' + vid + '/hqdefault.jpg';
      capaCompacta.referrerPolicy = 'no-referrer';
      // Ideia 3: a capa real vira fundo de vidro desfocado da pilula.
      if (capa && /^https?:\/\//.test(capa))
        document.body.style.setProperty('--music-cover',
          'url("' + capa.replace(/"/g, '%22') + '")');
      else document.body.style.removeProperty('--music-cover');
      // Capa é sempre a da faixa. Sem capa real, o espaço some —
      // nunca entra a logo M como se fosse capa.
      if (capa && /^https?:\/\//.test(capa)) {
        if (capaCompacta.src !== capa) capaCompacta.src = capa;
        capaCompacta.hidden = false;
      } else {
        capaCompacta.removeAttribute('src');
        capaCompacta.hidden = true;
      }
    }
    pintarProgresso();
    const btn = box.querySelector('.music-compact-bar [data-music="pause"]');
    if (btn) btn.innerHTML = document.body.dataset.musicPlaying === 'on'
      ? '<svg class="music-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="6.5" y="5" width="3.6" height="14" rx="1.2" fill="currentColor" stroke="none"/><rect x="13.9" y="5" width="3.6" height="14" rx="1.2" fill="currentColor" stroke="none"/></svg>' : '<svg class="music-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M8 5.5v13l11-6.5Z" fill="currentColor"/></svg>';
  };
  let cmdSeq = 0, estadoSeq = -1;
  const reportar = (item, playing, fonte) => {
    donoAtual = 'widget'; faixaAtual = item || faixaAtual; pintarFaixa();
    return api('/music/state', { method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ playing, fonte: fonte || item?.fonte || tocandoFonte,
        titulo: item?.titulo || faixaAtual?.titulo || '',
        artista: item?.artista || faixaAtual?.artista || '',
        capa_url: item?.capa_url || '', uri: item?.uri || '',
        video_id: item?.video_id || item?.id || '',
        duracao_seg: item?.duracao_seg || faixaAtual?.duracao_seg || null,
        preview_url: item?.preview_url || '', origem: 'widget' }) });
  };

  const setPlaying = (on) => {
    const estava = document.body.dataset.musicPlaying === 'on';
    if (estava && !on && progressoDesde) {
      progressoBaseMs += Date.now() - progressoDesde; progressoDesde = 0;
    } else if (!estava && on && !progressoDesde) progressoDesde = Date.now();
    document.body.dataset.musicPlaying = on ? 'on' : 'off';
    pintarFaixa(); pintarProgresso();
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
    clipeAberto = !!on;
    document.body.dataset.musicOpen = on ? 'on' : 'off';
    document.body.dataset.musicClip = on && tocandoFonte==='youtube' && frame.src ? 'on':'off';
    const wrap=box.querySelector('.music-clip-wrap');
    const clipOn=!!(on&&tocandoFonte==='youtube'&&frame.src);
    if(wrap) wrap.hidden=!clipOn;
    const btnClipe=box.querySelector('[data-music="assistir"]');
    if(btnClipe){btnClipe.lastChild.textContent=clipOn?' Fechar clipe':' Clipe';
      btnClipe.setAttribute('aria-label',clipOn?'Fechar clipe e voltar ao miniplayer':'Assistir clipe');
      btnClipe.title=clipOn?'Fechar clipe — volta ao miniplayer sem reiniciar':'Assistir clipe';}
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

  async function tocarYouTube(urlOuId, titulo, item) {
    const r = await api('/music/youtube/embed?autoplay=true&url=' +
      encodeURIComponent(urlOuId));
    if (r.status === 'ok') {
      audio.pause();
      frame.src = r.embed_url; frame.hidden = false;
      tocandoFonte = 'youtube'; setPlaying(true); expandir(true); reportar(item || {titulo: titulo || 'YouTube', video_id: r.video_id}, true, 'youtube');
      state.textContent = '▶ ' + (titulo || 'YouTube') +
        ' (player oficial incorporado)';
    } else state.textContent = r.result || 'Não consegui tocar.';
  }
  async function controleSpotify(acao, extra) {
    const r = await api('/music/spotify/control', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ acao, origem: 'widget', titulo: extra?.titulo || faixaAtual?.titulo || '', artista: extra?.artista || faixaAtual?.artista || '', ...(extra || {}) }) });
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
      tocarYouTube(item.video_id || item.uri, item.titulo, item);
    } else if (item.fonte === 'spotify') {
      frame.hidden = true; frame.removeAttribute('src'); audio.pause();
      faixaAtual = item; controleSpotify('play', { uri: item.uri, titulo: item.titulo, artista: item.artista });
    } else if (item.fonte === 'deezer') {
      if (item.preview_url) {
        frame.hidden = true; frame.removeAttribute('src');
        audio.src = item.preview_url;
        audio.play().then(() => {
          tocandoFonte = 'deezer'; faixaAtual = item; setPlaying(true); reportar(item, true, 'deezer');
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
  audio.addEventListener('ended', () => { setPlaying(false);
    // Player não some no fim: faixa fica p/ ▶ ouvir de novo.
    pintarFaixa();
    state.textContent = 'Terminou' + (faixaAtual?.titulo ? ': ' + faixaAtual.titulo : '') +
      ' — toque ▶ para ouvir de novo.';
    if (donoAtual === 'widget') reportar(faixaAtual, false, 'deezer'); });
  window.addEventListener('message', (ev) => {
    try { const d = typeof ev.data === 'string' ? JSON.parse(ev.data) : ev.data;
      if (d?.event === 'onStateChange' && d?.info === 0 && tocandoFonte === 'youtube') {
        setPlaying(false); pintarFaixa();
        state.textContent = 'Terminou — toque ▶ para ouvir de novo.';
        if (donoAtual === 'widget') reportar(faixaAtual, false, 'youtube');
      } } catch (_) {}
  });
  audio.addEventListener('pause', () => {
    if (donoAtual === 'widget' && tocandoFonte === 'deezer' && !audio.ended) {
      setPlaying(false); reportar(faixaAtual, false, 'deezer'); } });

  function sincronizarAlturaResultados() {
    // Resultados mudam a altura real: pedir resize ja no proximo
    // frame (e de novo apos capas carregarem) p/ nada ficar cortado.
    requestAnimationFrame(() => {
      if (window.myraSyncWidgetSize) window.myraSyncWidgetSize();
      window.dispatchEvent(new CustomEvent('myra-music-open',
        { detail: { open: true, resultados: true } }));
    });
  }
  function mostrarResultados(resposta) {
    results.replaceChildren();
    const itens = resposta.resultados || [];
    if (resposta.fonte && FONTES.includes(resposta.fonte))
      fonteAtiva = resposta.fonte;
    marcarAbas(resposta.fontes);
    if (resposta.status !== 'ok') {
      state.textContent = resposta.result || resposta.erro ||
        'Busca indisponível agora.';
      sincronizarAlturaResultados();
      return;
    }
    if (!itens.length) {
      state.textContent = resposta.aviso ||
        'Nenhum resultado. Tente outro nome ou artista.';
      sincronizarAlturaResultados();
      return;
    }
    fila = itens; itens.forEach((item, idx) => {
      const li = document.createElement('li');
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'music-result';
      btn.dataset.fonte = item.fonte;
      if (item.capa_url && /^https?:\/\//.test(item.capa_url)) {
        const img = document.createElement('img');
        img.src = item.capa_url; img.alt = 'Capa de ' + (item.titulo || 'faixa');
        img.loading = 'lazy';
        img.addEventListener('error', () => img.replaceWith(
          Object.assign(document.createElement('span'),
            { className: 'music-result-sem-capa', textContent: '♪' })));
        btn.appendChild(img);
      } else {
        const sem = document.createElement('span');
        sem.className = 'music-result-sem-capa'; sem.textContent = '♪';
        btn.appendChild(sem);
      }
      const texto = document.createElement('span');
      texto.className = 'music-result-text';
      const titulo = document.createElement('strong');
      titulo.textContent = item.titulo || 'Sem título';
      const detalhe = document.createElement('small');
      detalhe.textContent = [item.artista, duracao(item.duracao_seg),
        'via ' + (ROTULO[item.fonte] || item.fonte)].filter(Boolean).join(' · ');
      texto.append(titulo, detalhe);
      btn.appendChild(texto);
      btn.addEventListener('click', () => { filaIndice = idx; tocarResultado(item); });
      li.appendChild(btn);
      results.appendChild(li);
    });
    state.textContent = resposta.aviso ||
      (itens.length + ' resultado(s) no ' +
       (ROTULO[resposta.fonte] || resposta.fonte) +
       ' — toque num resultado para ouvir.');
    results.scrollTop = 0;
    sincronizarAlturaResultados();
  }

  async function buscar(termo) {
    const q = (termo ?? input.value).trim();
    if (!q) {
      state.textContent = 'Digite o nome da música ou do artista.';
      expandir(true);
      return;
    }
    expandir(true);
    const fonte = 'youtube'; // só YouTube por hora
    state.textContent = 'Buscando “' + q + '” no YouTube…';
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
  document.addEventListener('click', (ev) => {
    if(!box.contains(ev.target)&&ev.target.closest?.('#music-show-player')==null)return;
    // closest: clique no SVG do olho (ou no titulo/marquee) cai no
    // filho, nao no botao — sem isto esconder player nao funcionava.
    const botao = ev.target.closest && ev.target.closest('[data-music]');
    let acao = botao && botao.dataset.music;
    if (acao === 'pause' && document.body.dataset.musicPlaying !== 'on' && donoAtual) acao = 'play';
    if (!acao || acao === 'buscar') return;
    const fecharMais = () => {
      document.body.dataset.musicMore = 'off';
      box.querySelector('[data-music="mais-compacto"]')
        ?.setAttribute('aria-expanded', 'false');
    };
    if (acao === 'mais-compacto') {
      const abrir = document.body.dataset.musicMore !== 'on';
      document.body.dataset.musicMore = abrir ? 'on' : 'off';
      botao.setAttribute('aria-expanded', abrir ? 'true' : 'false');
      return;
    }
    if (['buscar-compacto','assistir','ocultar-player','encerrar','configuracoes']
        .includes(acao)) fecharMais();
    if (acao === 'buscar-compacto') {
      // Do compacto direto para buscar/selecionar, sem parar a faixa.
      document.body.dataset.compact = 'off';
      localStorage.setItem('myra-compact', 'off');
      clipeAberto = true;
      if (window.myraSetCompact) window.myraSetCompact(false);
      expandir(true);
      setTimeout(() => input.focus(), 60);
      return;
    }
    if (acao === 'configuracoes') {
      // Engrenagem mora dentro do menu ⋯ (ideia 3 nao a mostra na pilula).
      document.getElementById('btn-open-settings')?.click(); return;
    }
    if (acao === 'fechar' || acao === 'fechar-clipe') { expandir(false); return; }
    if (acao === 'ocultar-player') {
      playerOculto=true;localStorage.setItem('myra-music-player-hidden','1');
      expandir(false);pintarVisibilidadeCompacto();
      document.body.dataset.compact='on';localStorage.setItem('myra-compact','on');
      if(window.myraSetCompact)window.myraSetCompact(true);
      state.textContent='Player oculto — música continua. Use Mostrar player para voltar.';
      return;
    }
    if (acao === 'mostrar-player' || acao === 'mostrar-compacto') {
      playerOculto=false;localStorage.removeItem('myra-music-player-hidden');
      definirCompactoModo('sempre');pintarVisibilidadeCompacto();
      state.textContent='Player visível.';return;
    }
    if (acao === 'encerrar') {
      if (donoAtual && donoAtual !== 'widget' && tocandoFonte !== 'spotify') {
        api('/music/command', { method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ acao: 'encerrar', destino: donoAtual, origem: 'widget' }) });
      }
      if (tocandoFonte === 'spotify') controleSpotify('pause');
      audio.pause(); audio.removeAttribute('src');
      frame.hidden = true; frame.removeAttribute('src');
      faixaAtual = null; fila = []; filaIndice = -1; donoAtual = ''; playerOculto=false;localStorage.removeItem('myra-music-player-hidden');
      setPlaying(false); expandir(false); pintarFaixa();
      api('/music/state', { method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ playing: false, fonte: '', titulo: '',
          artista: '', origem: 'widget' }) });
      state.textContent = 'Música encerrada. Busque outra para tocar.';
      return;
    }
    if (acao === 'assistir' && clipeAberto &&
        document.body.dataset.musicClip === 'on') { expandir(false); return; }
    if (acao === 'expandir' || acao === 'assistir') {
      // Assistir clipe: expande o vídeo SEM tocar no src do iframe — o
      // mesmo iframe oficial só muda de tamanho, a faixa não reinicia.
      if (donoAtual && donoAtual !== 'widget' && tocandoFonte === 'youtube') {
        // Vídeo vive na plataforma: ela expande o próprio iframe.
        api('/music/command', { method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ acao: 'assistir', destino: donoAtual, origem: 'widget' }) });
        state.textContent = 'Abrindo o clipe na plataforma…';
        return;
      }
      if(acao==='assistir'&&!(tocandoFonte==='youtube'&&frame.src)){state.textContent='Clipe disponível quando uma faixa do YouTube estiver tocando.';return;}
      document.body.dataset.compact = 'off';
      localStorage.setItem('myra-compact', 'off');
      clipeAberto = true;
      if (window.myraSetCompact) window.myraSetCompact(false);
      expandir(true); return;
    }
    if (acao === 'minimizar') {
      // Minimizar volta ao miniplayer; iframe fica vivo (1x1 oculto
      // no CSS compacto), música continua sem reiniciar.
      expandir(false);
      document.body.dataset.compact = 'on';
      localStorage.setItem('myra-compact', 'on');
      if (window.myraSetCompact) window.myraSetCompact(true);
      return;
    }
    if ((acao === 'proxima' || acao === 'anterior') &&
        (tocandoFonte === 'youtube' || tocandoFonte === 'deezer')) {
      const prox = filaIndice + (acao === 'proxima' ? 1 : -1);
      if (fila[prox]) { filaIndice = prox; tocarResultado(fila[prox]); }
      else state.textContent = acao === 'proxima'
        ? 'Fim da fila desta busca. Busque outra música.'
        : 'Início da fila desta busca.';
      return;
    }
    if (acao === 'youtube-link') {
      const url = box.querySelector('#music-link-input').value.trim();
      if (url) tocarYouTube(url);
      else state.textContent = 'Cole um link do YouTube ou busque pelo nome.';
      return;
    }
    if (donoAtual && donoAtual !== 'widget' && tocandoFonte !== 'spotify') {
      // Música toca na plataforma: comando pelo backend, dono confirma.
      api('/music/command', { method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ acao, destino: donoAtual, origem: 'widget' }) })
        .then(() => { state.textContent = 'Comando enviado: ' + acao + '.'; });
      return;
    }
    if (acao === 'pause' && tocandoFonte === 'youtube') {
      frame.contentWindow?.postMessage(JSON.stringify(
        {event: 'command', func: 'pauseVideo', args: []}), '*');
      setPlaying(false); reportar(faixaAtual, false, 'youtube');
      state.textContent = 'YouTube: pausado.';
      return;
    }
    if (acao === 'pause' && tocandoFonte === 'deezer' && !audio.paused) {
      audio.pause(); setPlaying(false);
      state.textContent = 'Deezer: pausado.';
      return;
    }
    if (acao === 'play' && tocandoFonte === 'youtube') {
      frame.contentWindow?.postMessage(JSON.stringify(
        {event: 'command', func: 'playVideo', args: []}), '*');
      setPlaying(true); reportar(faixaAtual, true, 'youtube'); return;
    }
    if (acao === 'play' && tocandoFonte === 'deezer' && audio.src) {
      if (audio.ended) audio.currentTime = 0;
      audio.play().then(() => { setPlaying(true);
        reportar(faixaAtual, true, 'deezer'); }); return;
    }
    controleSpotify(acao);
  });
  let volumeSistema = null, mudoSistema = false, volumeMexendo = false;
  let volumeTimer = null, volumePendente = null;
  const pintarVolume = () => {
    if (volumeSistema == null) return;
    box.querySelectorAll('.music-volume').forEach((o) => {
      if (!volumeMexendo) o.value = mudoSistema ? 0 : volumeSistema;
      o.title = 'Volume do computador: ' + (mudoSistema ? 'mudo' : volumeSistema + '%');
      o.setAttribute('aria-label', o.title);
    });
    const icone = box.querySelector('.music-volume-wrap span');
    if (icone) { icone.classList.toggle('muted', mudoSistema || volumeSistema === 0);
      icone.title = mudoSistema ? 'Ativar som do computador' : 'Silenciar o computador'; }
  };
  const aplicarVolumeSistema = async (vol) => {
    audio.volume = 1; audio.muted = false;
    frame.contentWindow?.postMessage(JSON.stringify(
      {event: 'command', func: 'setVolume', args: [100]}), '*');
    const r = await api('/system/volume', { method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ volume: vol, muted: vol === 0 }) });
    if (r && r.suportado) { volumeSistema = r.volume; mudoSistema = Boolean(r.muted); }
    else if (state) state.textContent = 'Não consegui mudar o volume do computador.';
    pintarVolume();
  };
  const sincronizarVolumeSistema = async () => {
    if (volumeMexendo) return;
    const r = await api('/system/volume');
    if (r && r.suportado && r.volume != null) {
      volumeSistema = r.volume; mudoSistema = Boolean(r.muted);
      audio.volume = 1; audio.muted = false;
      frame.contentWindow?.postMessage(JSON.stringify(
        {event: 'command', func: 'setVolume', args: [100]}), '*');
      frame.contentWindow?.postMessage(JSON.stringify(
        {event: 'command', func: 'unMute', args: []}), '*');
      pintarVolume();
    }
  };
  box.querySelectorAll('.music-volume').forEach((slider) => {
    // Aplica o volume REAL enquanto arrasta (não só ao soltar).
    slider.addEventListener('input', () => {
      volumeMexendo = true; volumePendente = Number(slider.value);
      volumeSistema = volumePendente; mudoSistema = volumePendente === 0;
      clearTimeout(volumeTimer);
      volumeTimer = setTimeout(() => aplicarVolumeSistema(volumePendente), 90);
    });
    slider.addEventListener('change', async () => {
      clearTimeout(volumeTimer);
      await aplicarVolumeSistema(Number(slider.value));
      volumeMexendo = false; pintarVolume();
    });
  });
  box.querySelector('.music-volume-wrap span')?.addEventListener('click', async () => {
    const r = await api('/system/volume', { method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ muted: !mudoSistema }) });
    if (r && r.suportado) { volumeSistema = r.volume; mudoSistema = Boolean(r.muted); pintarVolume(); }
  });
  sincronizarVolumeSistema();
  setInterval(sincronizarVolumeSistema, 1500);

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
      if (!faixaAtual) state.textContent = 'Busque pelo nome — YouTube pronto, sem conta.';
    }
  });

  async function sincronizarMusica() {
    try {
      const d = await api('/music/state?destino=widget&desde=' + cmdSeq);
      const st = d.tocando_agora || {};
      for (const cmd of d.comandos || []) {
        cmdSeq = Math.max(cmdSeq, cmd.seq);
        if (cmd.acao === 'tocar' && cmd.termo) pedirMusica(cmd.termo);
        else if (cmd.acao === 'timer' && window.myraTimer) {
          if (cmd.termo === 'cancelar') window.myraTimer.cancel();
          else if (cmd.termo === 'reiniciar') window.myraTimer.restart();
          else if (cmd.termo === 'pausar' || cmd.termo === 'continuar') window.myraTimer.pause();
          else window.myraTimer.start(parseInt(cmd.termo || '0', 10) || 0,
                                     parseInt(cmd.termo || '0', 10) ? 'Timer' : 'Cronômetro');
        }
        else if (donoAtual === 'widget') {
          const btn = box.querySelector('[data-music="pause"]');
          if (cmd.acao === 'pause' && document.body.dataset.musicPlaying === 'on') btn?.click();
          else if (cmd.acao === 'play' && document.body.dataset.musicPlaying !== 'on') btn?.click();
          else if (cmd.acao === 'encerrar')
            box.querySelector('[data-music="encerrar"]')?.click();
          else if (['proxima', 'anterior'].includes(cmd.acao) && tocandoFonte === 'spotify')
            controleSpotify(cmd.acao);
        }
      }
      if (st.seq === estadoSeq) return;
      estadoSeq = st.seq;
      if (st.fonte && st.fonte !== 'youtube') return; // só YouTube por hora
      if (!st.fonte && !st.titulo) {
        if (faixaAtual) { faixaAtual = null; donoAtual = '';
          setPlaying(false); pintarFaixa(); }
        return;
      }
      donoAtual = st.origem || donoAtual;
      tocandoFonte = st.fonte || tocandoFonte;
      fonteAtiva = tocandoFonte; marcarAbas();
      faixaAtual = { titulo: st.titulo, artista: st.artista,
                     fonte: st.fonte, capa_url: st.capa_url || '', uri: st.uri, video_id: st.video_id, duracao_seg: st.duracao_seg || null };
      faixaAtual = faixaAtual; setPlaying(!!st.playing); pintarFaixa();
      state.textContent = (st.playing ? '▶ ' : '⏸ ') +
        (st.titulo || 'Música') +
        (st.artista ? ' — ' + st.artista : '') +
        ' · ' + (ROTULO[st.fonte] || st.fonte) +
        (st.origem && st.origem !== 'widget' ? ' · via ' + st.origem : '');
    } catch (_) { /* próximo polling reconcilia */ }
  }
  sincronizarMusica();
  setInterval(sincronizarMusica, 2000);
  pintarVisibilidadeCompacto();

  // Pedir musica a Myra (texto no widget ou voz Hey Myra): pesquisa no
  // YouTube DO WIDGET e toca aqui no miniplayer, sem abrir a plataforma.
  function parseMusicCommand(texto){
    const bruto=(texto||'').trim(); if(!bruto) return null;
    const t=bruto.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'');
    const temFaixa=!!(faixaAtual&&faixaAtual.titulo);
    if(/^(pausa|pausar|para|parar) (a )?(musica|som)\b/.test(t)||t==='pausa a musica') return {acao:'pause'};
    if(/^(continua|continuar|retoma|volta) (a )?(musica|som)\b/.test(t)) return {acao:'play'};
    if(/^(proxima|seguinte|pula|passa) (a )?(musica|faixa)?\b/.test(t)&&temFaixa) return {acao:'proxima'};
    if(/^(anterior|volta) (a )?(musica|faixa)\b/.test(t)&&temFaixa) return {acao:'anterior'};
    if(/^(para|encerr\w*|desliga|fecha) (a )?(musica|som|player)\b/.test(t)) return {acao:'encerrar'};
    const m=t.match(/^(?:myra[, ]*)?(?:toca|toque|tocar|play|poe|põe|coloca|bota|quero ouvir|ouvir|pesquisa|pesquisar|procura|procurar|busca|buscar)\s+(.+)$/);
    if(!m) return null;
    let q=m[1].replace(/^(a musica|uma musica|musica|a cancao|cancao|o som|som)(\s+(de|do|da|dos|das))?\s+/,'')
      .replace(/\s+(no|na|pelo|pela)\s+(youtube|widget)\s*$/,'')
      .replace(/[.!?]+$/,'').trim();
    if(!q||/^(musica|som|youtube)$/.test(q)) return null;
    if(/^(o |a |um |uma )?(alarme|campainha|telefone|interfone|despertador|timer|cronometro|cronômetro|volume|lembrete|arquivo)\b/.test(q)) return null;
    // Nao roubar pedidos que nao sao musica (ex.: "toca o alarme", "busca o arquivo")
    if(!/(musica|youtube|som|cancao|album|playlist)/.test(t) &&
       !/^(toca|toque|tocar|play|poe|coloca|bota|quero ouvir|ouvir)\b/.test(t)) return null;
    return {acao:'tocar',termo:q};
  }
  async function pedirMusica(termo){
    const q=(termo||'').trim(); if(!q) return false;
    playerOculto=false; localStorage.removeItem('myra-music-player-hidden');
    expandir(true);
    state.textContent='Buscando “'+q+'” no YouTube do widget…';
    const r=await api('/music/search?limit=10&fonte=youtube&q='+encodeURIComponent(q));
    mostrarResultados(r);
    const itens=(r&&r.resultados)||[];
    if(r&&r.status==='ok'&&itens.length){
      filaIndice=0; tocarResultado(itens[0]);
      // Toca no miniplayer compacto: mascote dancando, capa e controles,
      // sem abrir a plataforma nem ocupar a conversa com o clipe.
      setTimeout(()=>{ expandir(false);
        document.body.dataset.compact='on'; localStorage.setItem('myra-compact','on');
        if(window.myraSetCompact) window.myraSetCompact(true);
        pintarVisibilidadeCompacto();
      },350);
    }
    return true;
  }
  function musicCommand(texto){
    const cmd=parseMusicCommand(texto||''); if(!cmd) return false;
    if(cmd.acao==='tocar') pedirMusica(cmd.termo);
    else { const b=box.querySelector('[data-music="'+cmd.acao+'"]');
      if(b) b.click(); else if(cmd.acao==='pause'&&faixaAtual) pedirMusica(faixaAtual.titulo); }
    return true;
  }
  document.getElementById('quick-ask')?.addEventListener('submit',e=>{
    const input=document.getElementById('quick-ask-input');
    if(!musicCommand(input?.value||'')) return;
    e.preventDefault(); e.stopImmediatePropagation();
    if(input) input.value='';
  },true);
  window.myraMusicCommand=musicCommand;
  window.myraMusicParse=parseMusicCommand;

  window.MyraMusic = { buscar, tocarYouTube, controleSpotify, pedirMusica,
                       musicCommand, definirPredominante, definirCompactoModo };
})();
