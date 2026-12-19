// Logo oficial 192px (mesma imagem, reduzida p/ interface leve).
// Logo oficial da Myra (M prateado de fita dobrada sobre quadrado
// preto arredondado, imagem do fundador). Fonte unica:
// assets/brand/myra-logo-official.jpg.b64 (sha256 conferido na
// geracao deste arquivo). Embutida como texto porque o PNG binario
// nao viaja na publicacao e a interface mostrava logo quebrada
// ("MYF"). Nunca redesenhar nem substituir por M generico.
(function () {
  var LOGO = 'data:image/jpeg;base64,' +
    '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' +
    'N2pqXui5RN8lg+4cFrEIBCEIBCEIP//Z';
  window.myraLogoSrc = LOGO;
  function aplicar(raiz) {
    var imgs = raiz.tagName === 'IMG' ? [raiz] : (raiz.querySelectorAll ? raiz.querySelectorAll('img') : []);
    imgs.forEach(function (img) {
      var src = img.getAttribute('src') || '';
      if (src.indexOf('assets/myra-logo') !== -1 && img.src !== LOGO) img.src = LOGO;
    });
    (raiz.querySelectorAll ? raiz.querySelectorAll('link[rel="icon"]') : []).forEach(function (l) {
      if ((l.getAttribute('href') || '').indexOf('assets/favicon') !== -1) l.href = LOGO;
    });
  }
  function iniciar() {
    aplicar(document);
    new MutationObserver(function (muts) {
      muts.forEach(function (m) {
        m.addedNodes.forEach(function (n) {
          if (n.nodeType === 1) aplicar(n); // so o no novo, nunca o documento todo
        });
      });
    }).observe(document.documentElement, { childList: true, subtree: true });
  }
  aplicar(document); // sidebar ja nasce com a logo oficial, sem flash/falta
  if (document.readyState === 'loading')
    document.addEventListener('DOMContentLoaded', iniciar);
  else iniciar();
})();
