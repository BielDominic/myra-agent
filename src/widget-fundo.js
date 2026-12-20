// Fundo personalizável do widget: preto/branco/cor/gradiente/vidro
// (glassmorphism + blur)/textura/imagem, opacidade, contraste
// automático do texto e prévia ao vivo. Persiste neste widget.
(function () {
  const $ = (id) => document.getElementById(id);
  const island = document.getElementById('island');
  if (!island) return;
  const padrao = { tipo: 'preto', cor1: '#070708', cor2: '#3a3a40',
    textura: 'pontos', blur: 0, opacidade: 100, imagem: '' };
  let cfg = { ...padrao };
  try { cfg = { ...padrao, ...JSON.parse(localStorage.getItem('myra-fundo') || '{}') }; }
  catch (_) {}

  const hexRgb = (hex) => {
    const n = parseInt(String(hex).replace('#', ''), 16);
    return [n >> 16 & 255, n >> 8 & 255, n & 255];
  };
  const rgba = (hex, a) => {
    const [r, g, b] = hexRgb(hex);
    return `rgba(${r},${g},${b},${a})`;
  };
  const luminancia = (hex) => {
    const [r, g, b] = hexRgb(hex).map(v => {
      const s = v / 255;
      return s <= 0.03928 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4);
    });
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  };

  function fundoCss() {
    const a = cfg.opacidade / 100;
    switch (cfg.tipo) {
      case 'branco': return rgba('#fafafa', a);
      case 'cor': return rgba(cfg.cor1, a);
      case 'gradiente':
        return `linear-gradient(145deg, ${rgba(cfg.cor1, a)}, ${rgba(cfg.cor2, a)})`;
      case 'glass':
        return `linear-gradient(145deg, ${rgba(cfg.cor1, Math.min(a, 0.55))}, ${rgba(cfg.cor2, Math.min(a, 0.35))})`;
      case 'textura': {
        const base = rgba(cfg.cor1, a);
        const linha = rgba(cfg.cor2, 0.35);
        if (cfg.textura === 'grade')
          return `repeating-linear-gradient(0deg, ${linha} 0 1px, transparent 1px 14px), repeating-linear-gradient(90deg, ${linha} 0 1px, transparent 1px 14px), ${base}`;
        if (cfg.textura === 'diagonal')
          return `repeating-linear-gradient(45deg, ${linha} 0 2px, transparent 2px 12px), ${base}`;
        return `radial-gradient(${linha} 1.2px, transparent 1.3px) 0 0/14px 14px, ${base}`;
      }
      case 'imagem':
        return cfg.imagem
          ? `linear-gradient(${rgba(cfg.cor1, 1 - a * 0.7)}, ${rgba(cfg.cor1, 1 - a * 0.7)}), url(${cfg.imagem}) center/cover`
          : rgba(cfg.cor1, a);
      default: return rgba('#070708', a);
    }
  }

  function aplicar(salvar = true) {
    const fundo = fundoCss();
    island.style.background = fundo;
    // Base p/ o vidro da capa (CSS): sem capa real a ilha mantem o
    // fundo escolhido em vez de transparente/cinzento fixo.
    island.style.setProperty('--widget-fundo-bg', fundo);
    island.style.backdropFilter = cfg.blur
      ? `blur(${cfg.blur}px) saturate(1.2)` : '';
    island.style.webkitBackdropFilter = island.style.backdropFilter;
    // Contraste automático: texto preto em fundo claro, branco no escuro.
    const referencia = cfg.tipo === 'branco' ? '#fafafa' : cfg.cor1;
    const claro = luminancia(referencia) > 0.35;
    document.body.dataset.fundoClaro = claro ? 'on' : 'off';
    island.style.setProperty('--text-main', claro ? '#0a0a0a' : '#f5f5f4');
    island.style.setProperty('--text-dim', claro ? 'rgba(0,0,0,.62)' : 'rgba(245,245,244,.62)');
    island.style.setProperty('--text-soft', claro ? 'rgba(0,0,0,.78)' : 'rgba(245,245,244,.78)');
    const preview = $('fundo-preview');
    if (preview) {
      preview.style.background = fundo;
      preview.style.backdropFilter = island.style.backdropFilter;
      preview.style.color = claro ? '#0a0a0a' : '#f5f5f4';
    }
    if (salvar) localStorage.setItem('myra-fundo', JSON.stringify(cfg));
  }

  const ligar = (id, chave, transformar = v => v) => {
    const el = $(id);
    if (!el) return;
    el.value = cfg[chave];
    el.addEventListener('input', () => {
      cfg[chave] = transformar(el.value);
      aplicar();
    });
  };
  ligar('fundo-tipo', 'tipo');
  $('fundo-tipo')?.addEventListener('input', () => {
    if (cfg.tipo === 'glass') {
      if (!cfg.blur) { cfg.blur = 16; if ($('fundo-blur')) $('fundo-blur').value = 16; }
      if (cfg.opacidade > 78) { cfg.opacidade = 68; if ($('fundo-opacidade')) $('fundo-opacidade').value = 68; }
      aplicar();
    }
  });
  ligar('fundo-cor1', 'cor1');
  ligar('fundo-cor2', 'cor2');
  ligar('fundo-textura', 'textura');
  ligar('fundo-blur', 'blur', Number);
  ligar('fundo-opacidade', 'opacidade', Number);
  $('fundo-imagem')?.addEventListener('change', (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      const img = new Image();
      img.onload = () => {
        const max = 900, escala = Math.min(1, max / Math.max(img.width, img.height));
        const canvas = document.createElement('canvas');
        canvas.width = Math.round(img.width * escala);
        canvas.height = Math.round(img.height * escala);
        canvas.getContext('2d').drawImage(img, 0, 0, canvas.width, canvas.height);
        cfg.imagem = canvas.toDataURL('image/jpeg', 0.82);
        cfg.tipo = 'imagem';
        if ($('fundo-tipo')) $('fundo-tipo').value = 'imagem';
        aplicar();
      };
      img.src = reader.result;
    };
    reader.readAsDataURL(file);
  });
  aplicar(false);
  // Reaplica o guardado (relendo o localStorage, p/ o caso de a
  // sincronizacao ter restaurado valores) ao voltar das
  // configuracoes: as cores da capa/fundo nunca se perdem no voltar.
  function reaplicar() {
    try { cfg = { ...padrao, ...JSON.parse(localStorage.getItem('myra-fundo') || '{}') }; }
    catch (_) {}
    aplicar(false);
  }
  window.addEventListener('myra-settings-closed', reaplicar);
  window.myraFundo = { aplicar, reaplicar, get: () => ({ ...cfg }) };
})();
