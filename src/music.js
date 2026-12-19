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
  let historico = []; // faixas anteriores (botão voltar funciona mesmo sem fila)
  // Autoplay sem repetições: tudo o que já tocou nesta sessão fica
  // fora das próximas escolhas. Sem isto, no fim da fila a busca de
  // relacionadas devolvia a lista inicial da pesquisa e a sequência
  // recomeçava sempre nos mesmos vídeos (loop entre sugestões).
  const tocadas = new Set();
  const chaveFaixa = (i) => String(i?.video_id || i?.id || i?.uri
    || ((i?.titulo || '') + '|' + (i?.artista || ''))).toLowerCase();
  const marcarTocada = (i) => { if (i) tocadas.add(chaveFaixa(i)); };
  let capaAplicada = ''; // URL da capa já aplicada ao vidro (cache por faixa)
  // Reprodução automática (pedido do utilizador): ligada por padrão;
  // só '0' guardado desliga. Fim natural da faixa -> próxima da
  // fila ou relacionada (saltar). Pausa/paragem manual nunca avança.
  let autoplay = localStorage.getItem('myra-music-autoplay') !== '0';
  let pausaManual = false;
  let ytPosicaoSeg = 0; // posição real reportada pelo player oficial
  let fimTratado = '';
  const toggleAutoplay = document.getElementById('music-autoplay');
  const pintarAutoplay = () => {
    if (toggleAutoplay) toggleAutoplay.checked = autoplay;
    document.body.dataset.musicAutoplay = autoplay ? 'on' : 'off';
  };
  if (toggleAutoplay) toggleAutoplay.addEventListener('change', () => {
    autoplay = toggleAutoplay.checked;
    localStorage.setItem('myra-music-autoplay', autoplay ? '1' : '0');
    pintarAutoplay();
    feedback(autoplay ? 'Reprodução automática ligada.'
      : 'Reprodução automática desligada.');
  });
  pintarAutoplay();
  let feedbackTimer = null;
  // Feedback do player SEMPRE visível quando há mensagem: antes ia
  // para .music-state, que o expandido escondia com faixa a tocar —
  // clicar em próxima/anterior parecia não fazer nada.
  const feedback = (msg) => {
    if (!state) return;
    state.textContent = msg;
    document.body.dataset.musicFeedback = 'on';
    clearTimeout(feedbackTimer);
    feedbackTimer = setTimeout(() => {
      document.body.dataset.musicFeedback = 'off';
    }, 4500);
  };
  const rotuloFaixa = box.querySelector('.music-track-label');
  const tituloFaixa = box.querySelector('.music-track-title');
  const artistaFaixa = box.querySelector('.music-track-artist');
  const capaCompacta = box.querySelector('.music-cover');
  const progressoCompacto = box.querySelector('.music-progress i');
  const tempoAtualEl = box.querySelector('.music-time-atual');
  const tempoTotalEl = box.querySelector('.music-time-total');
  // Progresso real da faixa: duracao conhecida + tempo efetivamente
  // tocando (pausa congela). Sem duracao, barra a zero e total "—"
  // (nada inventado). Atualiza SÓ a barra (transform, composited,
  // sem layout) e os tempos quando o segundo muda — nunca força
  // re-render do widget nem resize da janela.
  let progressoBaseMs = 0, progressoDesde = 0, progressoChave = '';
  let progressoPintado = -1, tempoPintado = '';
  const fmtTempo = (ms) => {
    const s = Math.max(0, Math.floor(ms / 1000));
    const h = Math.floor(s / 3600);
    const m = Math.floor(s % 3600 / 60);
    const ss = String(s % 60).padStart(2, '0');
    return h ? h + ':' + String(m).padStart(2, '0') + ':' + ss : m + ':' + ss;
  };
  const pintarProgresso = () => {
    if (!faixaAtual || document.hidden) return;
    const dur = Number(faixaAtual?.duracao_seg || 0) * 1000;
    const chave = [faixaAtual?.video_id, faixaAtual?.id, faixaAtual?.uri,
      faixaAtual?.titulo].filter(Boolean).join('|');
    if (chave !== progressoChave) {
      progressoChave = chave; progressoBaseMs = 0;
      progressoDesde = document.body.dataset.musicPlaying === 'on' ? Date.now() : 0;
      progressoPintado = -1; tempoPintado = '';
    }
    const decorrido = progressoBaseMs +
      (progressoDesde ? Date.now() - progressoDesde : 0);
    const fracao = dur
      ? Math.min(1, Math.max(0, decorrido / dur)) : 0;
    if (progressoCompacto && Math.abs(fracao - progressoPintado) >= 0.001) {
      progressoPintado = fracao;
      progressoCompacto.style.transform = 'scaleX(' + fracao + ')';
    }
    const tempos = fmtTempo(decorrido) + '|' + (dur ? fmtTempo(dur) : '—');
    if (tempos !== tempoPintado) {
      tempoPintado = tempos;
      if (tempoAtualEl) tempoAtualEl.textContent = fmtTempo(decorrido);
      if (tempoTotalEl) tempoTotalEl.textContent = dur ? fmtTempo(dur) : '—';
    }
  };
  setInterval(pintarProgresso, 500);
  const selectCompacto = document.getElementById('music-compacto-modo');
  let compactoModo = localStorage.getItem('myra-music-compacto-modo');
  if (!['sempre','tocando','nunca'].includes(compactoModo)) compactoModo = 'sempre';
  // Pintura idempotente: atribuir dataset/evento a cada polling
  // disparava MutationObserver->resize e repaint (widget a piscar
  // com player ligado). Só escreve/dispara quando muda de verdade.
  const porDataset = (chave, valor) => {
    if (document.body.dataset[chave] !== valor)
      document.body.dataset[chave] = valor;
  };
  let visibilidadePintada = '';
  const pintarVisibilidadeCompacto = () => {
    const tem = !!(faixaAtual && (faixaAtual.titulo || faixaAtual.artista));
    const tocando = document.body.dataset.musicPlaying === 'on';
    const visivel = tem && !playerOculto && (compactoModo === 'sempre' ||
      (compactoModo === 'tocando' && tocando));
    porDataset('musicPlayerHidden', playerOculto ? 'on' : 'off');
    const mostrar=document.getElementById('music-show-player');
    if(mostrar && mostrar.hidden === (playerOculto&&tem))
      mostrar.hidden=!(playerOculto&&tem);
    porDataset('musicPlayerVisible', visivel ? 'on' : 'off');
    if (!visivel) porDataset('musicMore', 'off');
    porDataset('musicCompactMode', compactoModo);
    if (selectCompacto && selectCompacto.value !== compactoModo)
      selectCompacto.value = compactoModo;
    const assinatura = visivel + '|' + compactoModo + '|' + tem;
    if (assinatura !== visibilidadePintada) {
      visibilidadePintada = assinatura;
      window.dispatchEvent(new CustomEvent('myra-music-visibility',
        { detail: { visible: visivel, mode: compactoModo } }));
    }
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
    // Nao apagar --music-cover: a capa da faixa continua a ser o
    // vidro da pilula/expandido mesmo se a miniatura falhar a
    // carregar (apagar fazia as cores da capa sumirem ate a
    // proxima faixa, ex.: depois de configuracoes -> voltar).
    if (!faixaAtual) { capaAplicada = '';
      document.body.style.removeProperty('--music-cover'); }
  });
  // Titulo/artista completos: se nao couber, rola calmo em loop
  // (pausa no inicio/fim e no hover). Remede sempre que a largura
  // muda — antes media uma vez (muitas vezes ainda compacto a
  // redimensionar/oculto) e o nome ficava cortado para sempre.
  const medirMarquee = (el) => {
    const texto = el.dataset.marqueeTexto || '';
    const span = el.querySelector('.marquee-inner');
    if (!span || !texto || !el.clientWidth) return;
    // Remedir a cada pintura removia/repunha a classe e reiniciava
    // a animação (nome a piscar/saltar). Mesma assinatura = no-op.
    const assinatura = texto + '|' + el.clientWidth;
    if (el.dataset.marqueeMedido === assinatura) return;
    el.dataset.marqueeMedido = assinatura;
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
      delete el.dataset.marqueeMedido;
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
  // Estado honesto dos botões de salto: anterior desativado só
  // quando não há histórico nem fila atrás (e o dono é o widget);
  // próxima tem sempre caminho (fila, dono ou relacionadas).
  function pintarBotoesSalto() {
    const tem = !!(faixaAtual && (faixaAtual.titulo || faixaAtual.artista));
    const donoExterno = donoAtual && donoAtual !== 'widget';
    const anterior = box.querySelector('[data-music="anterior"]');
    const proxima = box.querySelector('[data-music="proxima"]');
    if (anterior) {
      const pode = tem && (donoExterno || historico.length > 0
        || filaIndice > 0 || tocandoFonte === 'spotify');
      anterior.disabled = !pode;
      anterior.setAttribute('aria-disabled', String(!pode));
      anterior.title = pode ? 'Anterior'
        : 'Sem faixa anterior nesta sessão';
    }
    if (proxima) {
      proxima.disabled = !tem;
      proxima.setAttribute('aria-disabled', String(!tem));
      proxima.title = tem ? 'Próxima' : 'Sem faixa a tocar';
    }
  }
  const pintarFaixa = () => {
    const tem = !!(faixaAtual && (faixaAtual.titulo || faixaAtual.artista));
    porDataset('musicTrack', tem ? 'on' : 'off');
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
      // Ideia 3: a capa real vira fundo de vidro desfocado (pilula,
      // compacto sem player e expandido). Extraída/aplicada UMA vez
      // por faixa (cache capaAplicada): pintarFaixa corre a cada
      // polling/estado e reaplicar a var forçava repaint do blur.
      // Troca de faixa: pré-carrega a capa nova e cruza com fade
      // curto da ilha, sem salto de cor nem flash vazio.
      const capaValida = capa && /^https?:\/\//.test(capa) ? capa : '';
      if (capaValida !== capaAplicada) {
        const anterior = capaAplicada;
        capaAplicada = capaValida;
        const aplicarCapa = () => {
          if (capaAplicada !== capaValida) return; // faixa já mudou
          if (capaValida)
            document.body.style.setProperty('--music-cover',
              'url("' + capaValida.replace(/"/g, '%22') + '")');
          else document.body.style.removeProperty('--music-cover');
          const island = document.getElementById('island');
          island?.classList.remove('capa-trocando');
        };
        if (capaValida && anterior) {
          document.getElementById('island')?.classList.add('capa-trocando');
          const pre = new Image();
          pre.referrerPolicy = 'no-referrer';
          pre.onload = () => setTimeout(aplicarCapa, 160);
          pre.onerror = aplicarCapa;
          pre.src = capaValida;
          setTimeout(aplicarCapa, 700); // nunca fica preso no fade
        } else aplicarCapa();
      }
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
    pintarBotoesSalto();
    if (typeof pintarTransferir === 'function') pintarTransferir();
    const btn = box.querySelector('.music-compact-bar [data-music="pause"]');
    const iconePausa = document.body.dataset.musicPlaying === 'on';
    if (btn && btn.dataset.iconePausa !== String(iconePausa)) {
      btn.dataset.iconePausa = String(iconePausa);
      btn.innerHTML = iconePausa
      ? '<svg class="music-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="6.5" y="5" width="3.6" height="14" rx="1.2" fill="currentColor" stroke="none"/><rect x="13.9" y="5" width="3.6" height="14" rx="1.2" fill="currentColor" stroke="none"/></svg>' : '<svg class="music-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M8 5.5v13l11-6.5Z" fill="currentColor"/></svg>';
    }
  };
  let cmdSeq = 0, estadoSeq = -1;
  const posicaoAtualSeg = () => Math.max(0, Math.floor(
    tocandoFonte === 'youtube' && ytPosicaoSeg ? ytPosicaoSeg
    : (progressoBaseMs + (progressoDesde ? Date.now() - progressoDesde : 0)) / 1000));
  const reportar = (item, playing, fonte, extra) => {
    donoAtual = 'widget'; faixaAtual = item || faixaAtual; pintarFaixa();
    return api('/music/state', { method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ playing, fonte: fonte || item?.fonte || tocandoFonte,
        titulo: item?.titulo || faixaAtual?.titulo || '',
        artista: item?.artista || faixaAtual?.artista || '',
        capa_url: item?.capa_url || faixaAtual?.capa_url || '',
        uri: item?.uri || faixaAtual?.uri || '',
        video_id: item?.video_id || item?.id || faixaAtual?.video_id || '',
        duracao_seg: item?.duracao_seg || faixaAtual?.duracao_seg || null,
        preview_url: item?.preview_url || '',
        posicao_seg: posicaoAtualSeg(),
        fila, fila_indice: filaIndice, autoplay,
        transferencia_para: '', origem: 'widget', ...(extra || {}) }) });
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

  async function tocarYouTube(urlOuId, titulo, item, startSeg) {
    const r = await api('/music/youtube/embed?autoplay=true&start=' +
      Math.max(0, Math.floor(startSeg || 0)) + '&url=' +
      encodeURIComponent(urlOuId));
    if (r.status === 'ok') {
      audio.pause();
      frame.src = r.embed_url; frame.hidden = false;
      tocandoFonte = 'youtube'; ytPosicaoSeg = Math.max(0, Math.floor(startSeg || 0)); setPlaying(true); expandir(true); reportar(item || {titulo: titulo || 'YouTube', video_id: r.video_id}, true, 'youtube');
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
    pausaManual = false; fimTratado = '';
    marcarTocada(item);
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
  // Pular/voltar de verdade. Causa de "não funciona": a fila local
  // só existia se a faixa tivesse vindo de uma busca NESTE widget;
  // faixa vinda da plataforma/voz/arranque tinha fila vazia, o
  // clique caía em "Fim da fila" num elemento escondido e nada
  // acontecia. Agora: dono externo recebe o comando (a plataforma
  // tem fila própria), fila local salta, sem fila a próxima vem de
  // relacionadas do artista/título e a anterior do histórico da
  // sessão. Feedback imediato e visível em todos os caminhos.
  let saltando = false;
  async function saltar(acao) {
    const btn = box.querySelector('[data-music="' + acao + '"]');
    if (!faixaAtual) { feedback('Sem faixa a tocar para saltar.'); return; }
    if (saltando) return;
    if (tocandoFonte === 'spotify') {
      feedback(acao === 'proxima' ? 'A pedir a próxima ao Spotify…'
        : 'A pedir a anterior ao Spotify…');
      const r = await controleSpotify(acao);
      if (r?.status !== 'ok')
        feedback(r?.result || 'O Spotify recusou o salto.');
      return;
    }
    if (donoAtual && donoAtual !== 'widget') {
      feedback(acao === 'proxima'
        ? 'A pedir a próxima a ' + donoAtual + '…'
        : 'A pedir a anterior a ' + donoAtual + '…');
      const r = await api('/music/command', { method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ acao, destino: donoAtual, origem: 'widget' }) });
      if (r?.status !== 'ok')
        feedback(r?.result || 'Não consegui pedir o salto a ' + donoAtual + '.');
      return;
    }
    const tocarSaltando = (item, novoIndice) => {
      // Só avançar empilha histórico; voltar pela fila não cria
      // um "anterior" que na verdade é a faixa seguinte.
      if (acao === 'proxima' && faixaAtual && faixaAtual !== item)
        historico.push(faixaAtual);
      if (novoIndice != null) filaIndice = novoIndice;
      feedback((acao === 'proxima' ? 'Próxima: ' : 'Anterior: ')
        + (item.titulo || 'faixa'));
      tocarResultado(item);
      pintarBotoesSalto();
    };
    if (acao === 'anterior') {
      if (filaIndice > 0 && fila[filaIndice - 1]) {
        const alvo = fila[filaIndice - 1];
        if (historico.length
            && (historico[historico.length - 1].titulo || '') === (alvo.titulo || ''))
          historico.pop();
        tocarSaltando(alvo, filaIndice - 1); return;
      }
      const anterior = historico.pop();
      if (anterior) {
        // voltar não empilha a atual outra vez no histórico
        feedback('Anterior: ' + (anterior.titulo || 'faixa'));
        tocarResultado(anterior);
        pintarBotoesSalto();
        return;
      }
      feedback('Sem faixa anterior nesta sessão.');
      pintarBotoesSalto();
      return;
    }
    marcarTocada(faixaAtual);
    // Avança pela sequência saltando o que já tocou (a fila pode
    // trazer repetições da pesquisa inicial mais à frente).
    for (let i = filaIndice + 1; i < fila.length; i++) {
      if (!tocadas.has(chaveFaixa(fila[i]))) {
        tocarSaltando(fila[i], i); return;
      }
    }
    // Fim da sequência: relacionadas NOVAS a partir da faixa atual
    // (título+artista primeiro), excluindo tudo o que já tocou;
    // anexa ao fim da fila em vez de recomeçar a lista inicial.
    saltando = true;
    btn?.classList.add('is-busy');
    btn?.setAttribute('aria-busy', 'true');
    feedback('A buscar a próxima faixa…');
    try {
      const termos = [...new Set([
        [faixaAtual.titulo, faixaAtual.artista].filter(Boolean).join(' '),
        faixaAtual.artista || '', faixaAtual.titulo || '',
      ].filter(Boolean))];
      let itens = [];
      for (const termo of termos) {
        const r = await api('/music/search?limit=20&fonte=youtube&q='
          + encodeURIComponent(termo));
        itens = (r?.resultados || []).filter((i) =>
          !tocadas.has(chaveFaixa(i)));
        if (itens.length) break;
      }
      if (!itens.length) {
        feedback('Não encontrei uma próxima faixa nova relacionada.');
        return;
      }
      const base = fila.length ? fila : [faixaAtual];
      fila = [...base, ...itens];
      tocarSaltando(itens[0], base.length);
    } finally {
      saltando = false;
      btn?.classList.remove('is-busy');
      btn?.removeAttribute('aria-busy');
    }
  }
  audio.addEventListener('ended', () => {
    if (autoplay && !pausaManual && donoAtual === 'widget' && faixaAtual) {
      feedback('Reprodução automática: próxima faixa…');
      saltar('proxima'); return;
    }
    setPlaying(false);
    // Player não some no fim: faixa fica p/ ▶ ouvir de novo.
    pintarFaixa();
    state.textContent = 'Terminou' + (faixaAtual?.titulo ? ': ' + faixaAtual.titulo : '') +
      ' — toque ▶ para ouvir de novo.';
    if (donoAtual === 'widget') reportar(faixaAtual, false, 'deezer'); });
  window.addEventListener('message', (ev) => {
    try { const d = typeof ev.data === 'string' ? JSON.parse(ev.data) : ev.data;
      if (d?.event === 'infoDelivery' && typeof d?.info?.currentTime === 'number')
        ytPosicaoSeg = d.info.currentTime;
      if (d?.event === 'onStateChange' && d?.info === 0 && tocandoFonte === 'youtube') {
        const chaveFim = faixaAtual?.video_id || faixaAtual?.id || faixaAtual?.titulo || '';
        if (autoplay && !pausaManual && donoAtual === 'widget'
            && faixaAtual && fimTratado !== chaveFim) {
          fimTratado = chaveFim;
          feedback('Reprodução automática: próxima faixa…');
          saltar('proxima'); return;
        }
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


  // Sem réplica "Explorar" (rejeitada): navegar é no próprio
  // YouTube, na plataforma. O widget pede para abrir essa vista.
  async function abrirYouTubeNaMyra() {
    feedback('A abrir o YouTube na Myra…');
    try {
      await window.__TAURI__?.core?.invoke('open_desktop');
    } catch (_) { /* plataforma pode já estar aberta */ }
    const r = await api('/music/command', { method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ acao: 'abrir-youtube',
        destino: 'plataforma', origem: 'widget' }) });
    feedback(r?.status === 'ok'
      ? 'YouTube aberto na plataforma Myra.'
      : 'Não consegui abrir a plataforma agora.');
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
    if (acao === 'abrir-youtube') { abrirYouTubeNaMyra(); return; }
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
      pausaManual = true;
      if (donoAtual && donoAtual !== 'widget' && tocandoFonte !== 'spotify') {
        api('/music/command', { method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ acao: 'encerrar', destino: donoAtual, origem: 'widget' }) });
      }
      if (tocandoFonte === 'spotify') controleSpotify('pause');
      audio.pause(); audio.removeAttribute('src');
      frame.hidden = true; frame.removeAttribute('src');
      faixaAtual = null; fila = []; filaIndice = -1; historico = []; donoAtual = ''; playerOculto=false;localStorage.removeItem('myra-music-player-hidden');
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
    if (acao === 'proxima' || acao === 'anterior') {
      saltar(acao);
      return;
    }
    if (acao === 'transferir') {
      transferirPara(donoAtual === 'plataforma' ? 'widget' : 'plataforma');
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
      pausaManual = true;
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
      pausaManual = false; fimTratado = '';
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
  let volumePintado = '';
  const pintarVolume = () => {
    if (volumeSistema == null) return;
    // Polling de 1,5s sem mudança não escreve no DOM (title/
    // aria-label a cada tick alimentavam observers e repaint).
    const chave = volumeSistema + '|' + mudoSistema + '|' + volumeMexendo;
    if (chave === volumePintado) return;
    volumePintado = chave;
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
      const mudou = r.volume !== volumeSistema
        || Boolean(r.muted) !== mudoSistema;
      volumeSistema = r.volume; mudoSistema = Boolean(r.muted);
      // setVolume/unMute ao iframe só quando algo muda (antes era
      // de 1,5 em 1,5s, a mexer no player do YouTube sem razão).
      if (mudou) {
        audio.volume = 1; audio.muted = false;
        frame.contentWindow?.postMessage(JSON.stringify(
          {event: 'command', func: 'setVolume', args: [100]}), '*');
        frame.contentWindow?.postMessage(JSON.stringify(
          {event: 'command', func: 'unMute', args: []}), '*');
      }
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
  setInterval(() => { if (!document.hidden && (faixaAtual || document.body.dataset.musicMore === 'on')) sincronizarVolumeSistema(); }, 2500);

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


  // Uma só reprodução ativa: transferir widget<->plataforma
  // continuando da mesma posição, com fila e autoplay preservados.
  function pintarTransferir() {
    const btn = box.querySelector('[data-music="transferir"]');
    const rotulo = document.getElementById('music-transfer-label');
    if (!btn) return;
    const tem = !!(faixaAtual && faixaAtual.titulo);
    btn.hidden = !tem;
    if (rotulo) rotulo.textContent = donoAtual === 'plataforma'
      ? 'Assistir aqui' : 'Continuar na Myra';
    btn.title = donoAtual === 'plataforma'
      ? 'Continuar aqui no widget, de onde parou'
      : 'Continuar na plataforma Myra, de onde parou';
  }
  function pausarLocal() {
    pausaManual = true;
    frame.contentWindow?.postMessage(JSON.stringify(
      {event: 'command', func: 'pauseVideo', args: []}), '*');
    audio.pause();
    setPlaying(false);
  }
  async function transferirPara(para) {
    if (!faixaAtual) { feedback('Sem faixa a tocar para transferir.'); return; }
    if (para === 'plataforma' && donoAtual === 'widget') {
      // Eu sou o dono: pauso, publico posição/fila e a plataforma
      // assume de onde parou (transferencia_para). Sem duplicar.
      const pos = posicaoAtualSeg();
      pausarLocal();
      feedback('A continuar na Myra, de onde parou…');
      await reportar(faixaAtual, false, tocandoFonte,
        { posicao_seg: pos, transferencia_para: 'plataforma' });
      donoAtual = 'plataforma';
      pintarTransferir();
      return;
    }
    if (para === 'widget' && donoAtual === 'plataforma') {
      feedback('A trazer para o widget, de onde parou…');
      const r = await api('/music/command', { method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ acao: 'transferir', destino: 'plataforma',
          para: 'widget', origem: 'widget' }) });
      if (r?.status !== 'ok')
        feedback(r?.result || 'Não consegui transferir agora.');
    }
  }
  async function assumirTransferencia(st) {
    // A plataforma pausou e passou a vez: começo na mesma posição,
    // com a mesma fila e o mesmo autoplay. Nada toca nos dois lados.
    fila = Array.isArray(st.fila) ? st.fila : [];
    filaIndice = typeof st.fila_indice === 'number' ? st.fila_indice : -1;
    if (typeof st.autoplay === 'boolean') {
      autoplay = st.autoplay;
      localStorage.setItem('myra-music-autoplay', autoplay ? '1' : '0');
      pintarAutoplay();
    }
    const item = { fonte: 'youtube', titulo: st.titulo, artista: st.artista,
      capa_url: st.capa_url, uri: st.uri, video_id: st.video_id,
      id: st.video_id, duracao_seg: st.duracao_seg };
    faixaAtual = item;
    feedback('A continuar aqui, de onde parou.');
    await tocarYouTube(st.video_id || st.uri, st.titulo, item,
      st.posicao_seg || 0);
    pintarTransferir();
  }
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
          else if (['proxima', 'anterior'].includes(cmd.acao))
            saltar(cmd.acao);
          else if (cmd.acao === 'transferir' && cmd.para) {
            transferirPara(cmd.para);
          }
          else if (cmd.acao === 'assistir' || cmd.acao === 'minimizar') {
            // Mostrar/esconder o vídeo do que toca aqui: mesmo
            // iframe, sem trocar src nem reiniciar a posição.
            const b = box.querySelector('[data-music="' + cmd.acao + '"]');
            if (b) b.click();
            else if (cmd.acao === 'assistir') expandir(true);
            else expandir(false);
          }
        }
      }
      if (st.transferencia_para === 'widget' && st.origem !== 'widget'
          && st.titulo) {
        estadoSeq = st.seq;
        await assumirTransferencia(st);
        return;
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
        (st.origem && st.origem !== 'widget'
          ? ' · a tocar na ' + st.origem : '');
      pintarTransferir();
    } catch (_) { /* próximo polling reconcilia */ }
  }
  sincronizarMusica();
  (function musicaPoll(){ setTimeout(async () => { if (!document.hidden) await sincronizarMusica(); musicaPoll(); }, faixaAtual ? 2000 : 6000); })();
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

  // Voltar das configuracoes repinta faixa/capa (vidro da capa
  // reaplicado sem esperar pelo proximo polling/faixa).
  window.addEventListener('myra-settings-closed', () => pintarFaixa());
  window.MyraMusic = { buscar, tocarYouTube, controleSpotify, pedirMusica,
                       musicCommand, definirPredominante, definirCompactoModo,
                       saltar, repintar: pintarFaixa };
})();
